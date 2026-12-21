"""Tres versiones independientes que el MCP muestra por separado (decisión del 21/12/2026):

  1. Versión del CLIENTE MCP: el paquete `kortex-mcp` (version_cliente.py, semver propio: 0.2.0). Es la que identifica a este
     cliente (`kortex-mcp --version`, `User-Agent: kortex-mcp/<versión>`, `serverInfo.version` del protocolo MCP) y la que compara el
     verificador de actualizaciones firmadas.
  2. Release de la PLATAFORMA Kortex: la anuncia la API de conocimiento en la cabecera `X-Kortex-Release` (p. ej. 1.0.0). El fichero
     VERSION de la raíz de este repositorio es el sello común de los cinco repositorios (kortex-iac/scripts/comprobar_release.py):
     dice para qué release de la plataforma se ha validado este cliente, NO es la versión del cliente.
  3. Versión del CONTRATO API: `knowledge-api/1`. Es la que decide la compatibilidad.

Si la versión mayor de la plataforma en servicio difiere de la plataforma para la que se validó el cliente, se avisa sin bloquear."""
from __future__ import annotations

import re
from pathlib import Path

from .version_cliente import __version__ as _CLIENTE

COMPONENTE = "kortex-mcp"
CABECERA = "X-Kortex-Release"
CONTRATO = "knowledge-api/1"
RX = re.compile(r"^(\d{1,4})\.(\d{1,4})\.(\d{1,4})$")
_FICHERO_PLATAFORMA = Path(__file__).resolve().parents[2] / "VERSION"
# Plataforma para la que se valida esta versión del cliente (la misma que el sello VERSION de los cinco repositorios).
PLATAFORMA_VALIDADA = "1.0.0"

_servidor: str | None = None


def version_cliente() -> str:
    """Versión del cliente MCP (paquete kortex-mcp), p. ej. «0.2.0»."""
    return _CLIENTE


def release() -> str:
    """Compatibilidad con el código anterior: es la versión del CLIENTE (nunca la release de la plataforma)."""
    return version_cliente()


def plataforma_validada() -> str:
    """Release de la plataforma para la que se ha validado este cliente. Desde el árbol de fuentes, el sello VERSION (debe coincidir
    con PLATAFORMA_VALIDADA; lo comprueba la prueba); instalado, la constante."""
    try:
        v = _FICHERO_PLATAFORMA.read_text(encoding="utf-8").strip()
        if RX.match(v):
            return v
    except OSError:
        pass
    return PLATAFORMA_VALIDADA


def identificacion() -> str:
    return f"{COMPONENTE} {version_cliente()}"


def identificacion_larga() -> str:
    return f"{identificacion()} (plataforma Kortex {plataforma_validada()}, contrato {CONTRATO})"


def anotar_servidor(valor) -> str | None:
    """Guarda la release de la plataforma que anuncia el servidor (solo si tiene la forma X.Y.Z; cualquier otra cosa se ignora)."""
    global _servidor
    v = str(valor or "").strip()
    if RX.match(v):
        _servidor = v
    return _servidor


def servidor() -> str | None:
    return _servidor


def olvidar_servidor() -> None:
    global _servidor
    _servidor = None


def aviso_incoherencia(validada: str | None = None, srv: str | None = None) -> str | None:
    """Aviso si la versión mayor de la plataforma en servicio difiere de la validada para este cliente; None si coinciden o falta."""
    validada = validada if validada is not None else plataforma_validada()
    srv = srv if srv is not None else _servidor
    if not (validada and srv and RX.match(validada) and RX.match(srv)):
        return None
    if RX.match(validada).group(1) != RX.match(srv).group(1):
        return (f"Aviso: este cliente MCP ({identificacion()}) se validó con la plataforma Kortex {validada} y el servidor está en "
                f"{srv} (otra versión mayor); puede que alguna función no esté disponible. Actualiza el MCP por el canal oficial.")
    return None


def texto() -> str:
    """Las tres versiones, por separado, para `estado` y `estado_sesion`."""
    lineas = [f"Versión del cliente MCP: {identificacion()}",
              f"Release de la plataforma Kortex (servidor, {CABECERA}): "
              f"{_servidor or '— (aún no informada por la API de conocimiento)'}",
              f"Contrato API: {CONTRATO}"]
    aviso = aviso_incoherencia()
    if aviso:
        lineas.append(aviso)
    return "\n".join(lineas)
