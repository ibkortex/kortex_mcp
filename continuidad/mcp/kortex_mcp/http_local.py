r"""Servir el MCP por HTTP SOLO en este equipo (127.0.0.1), para Claude Code.

Por qué: la política de Claude Code de Accenture (allowedMcpServers) no deja registrar servidores MCP locales por stdio con un nombre
propio, pero sí admite expresamente los que se sirven en «http://localhost*». Esto no esquiva nada: es la vía que la política permite.

Protección: escucha solo en 127.0.0.1 (nunca en la red) y exige una ficha local (Authorization: Bearer …) que se pasa a Claude Code al
registrarlo (claude mcp add … --header). Sin la ficha, 401. La ficha solo protege el acceso desde otros programas del propio equipo; las
credenciales de Kortex siguen cifradas con DPAPI como en stdio.

27/11/2026 (v2): la ficha se guarda cifrada con DPAPI en %USERPROFILE%\.kortex\ficha_local_<perfil>.txt (la de antes, en claro, se
migra al leerla, con el mismo valor). NO rota sola ni toca la configuración de Claude Code (~/.claude.json, que Claude Code escribe a
la vez y donde la ficha ya figura en la cabecera registrada): renovarla es una acción explícita del usuario (borrar el fichero y volver
a ejecutar `kortex.py registro`). Al arrancar se migra también lo que quede en claro en .kortex (almacen.migrar).
"""
from __future__ import annotations

import hmac
import json
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from . import almacen, config

PUERTOS = {"admin": 8765, "consulta": 8766, "kortex": 8765}   # «kortex»: el MCP único (23/11/2026)


def _f(perfil: str) -> Path:
    return config.carpeta() / f"ficha_local_{perfil}.txt"


def ficha_local(perfil: str) -> str:
    """La ficha vigente de ese perfil (si no hay, o no se puede descifrar, se crea una)."""
    try:
        t = (almacen.leer_texto(_f(perfil)) or "").strip()
    except Exception:  # noqa: BLE001 — de otra cuenta de Windows o dañada: se crea otra
        t = ""
    return t or rotar_ficha(perfil)


def rotar_ficha(perfil: str) -> str:
    """Una ficha nueva (la anterior deja de valer en cuanto el servidor arranca con esta)."""
    t = secrets.token_urlsafe(32)
    almacen.escribir_texto(_f(perfil), t)
    return t


class _ExigeFicha:
    """Middleware ASGI: 401 si la petición HTTP no trae «Authorization: Bearer <ficha local>»."""

    def __init__(self, app, ficha: str):
        self.app, self.ficha = app, ficha.encode()

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            cab = dict(scope.get("headers") or [])
            dada = cab.get(b"authorization", b"")
            if not hmac.compare_digest(dada, b"Bearer " + self.ficha):
                await send({"type": "http.response.start", "status": 401, "headers": [(b"content-type", b"text/plain; charset=utf-8")]})
                await send({"type": "http.response.body", "body": "Falta la ficha local del MCP de Kortex".encode()})
                return
        await self.app(scope, receive, send)


def servir(perfil: str | None = None, puerto: int | None = None, conservar_ficha: bool = False) -> None:
    """Sin perfil: el MCP único «kortex» (puerto 8765, ficha local «kortex»); sus herramientas las decide el login (perfil_efectivo).
    conservar_ficha: se mantiene por compatibilidad con el relevo tras una actualización; la ficha ya no rota nunca sola."""
    import sys

    import uvicorn

    from . import actualizacion, credenciales
    from .servidor import crear
    clave = perfil or "kortex"
    puerto = puerto or PUERTOS[clave]
    credenciales.olvidar_claves()                                    # 23/11/2026: con MFA ya no se guardan contraseñas
    n = almacen.migrar()                                             # 27/11/2026 (v2): lo que quede en claro, cifrado
    if n:
        print(f"[almacén] {n} ficheros locales en claro cifrados con DPAPI", file=sys.stderr, flush=True)
    ficha = ficha_local(clave)                                       # v2: misma ficha (cifrada); sin tocar ~/.claude.json
    actualizacion.servidor_http(clave, puerto)                       # el reinicio tras actualizar sabe a qué puerto volver
    # 25/11/2026: SIN SESIÓN (cada petición vale sola): cuando el MCP se reinicia para actualizarse, Claude sigue sin reconectar
    app = crear(perfil or credenciales.perfil_efectivo()).streamable_http_app(host="127.0.0.1", stateless_http=True, json_response=True)
    uvicorn.run(_ExigeFicha(app, ficha), host="127.0.0.1", port=puerto, log_level="warning")
