"""Línea de órdenes del MCP de Kortex (`kortex-mcp`).

   kortex-mcp                              servir por stdio (lo que lanzan uvx y los clientes MCP; como hasta ahora)
   kortex-mcp serve [--http-local] [--port 8765]
                                           stdio, o HTTP solo en 127.0.0.1 con ficha local (para políticas que no admiten stdio)
   kortex-mcp login | logout | estado      sesión de conocimiento: usuario, contraseña y código TOTP; la contraseña no se guarda.
                                           «estado» muestra por separado la versión del cliente MCP, la release de la
                                           plataforma Kortex (X-Kortex-Release) y el contrato API (knowledge-api/1)
   kortex-mcp registro [--port 8765]       la orden «claude mcp add» para el modo HTTP local (con su ficha)
   kortex-mcp --version                    versión del cliente MCP (y la plataforma y el contrato validados)
   kortex-mcp actualizacion                comprueba si el canal oficial ofrece una versión FIRMADA posterior (no instala nada)
   --entorno <nombre>                      entorno de ~/.kortex/config.json (dev, prod…); también KORTEX_ENTORNO

stdout es del protocolo MCP cuando se sirve por stdio: los avisos van a stderr. Nunca se imprime un token."""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import os
import sys

ORDENES = ["serve", "login", "logout", "estado", "registro", "actualizacion"]


def _aviso(texto):
    print(f"[kortex-mcp] {texto}", file=sys.stderr)


def _login(entrada=input, clave_oculta=getpass.getpass) -> int:
    from .conocimiento import config, sesion
    try:
        cfg = config.cargar().exigir()
    except config.ConfigIncompleta as e:
        print(f"✗ {e}")
        return 2
    print(f"Login de Kortex (entorno «{cfg.entorno}»): ten a mano tu aplicación de autenticación.")
    u = entrada("Usuario (correo): ").strip()
    if not u:
        print("Sin usuario: no se hace nada.")
        return 1
    clave = clave_oculta(f"Contraseña de {u} (no se muestra ni se guarda): ")
    if not clave:
        print("Sin contraseña: no se hace nada.")
        return 1
    try:
        r = sesion.entrar(u, clave, lambda: entrada("Código de 6 dígitos de tu aplicación de autenticación: ").strip(), cfg=cfg)
    except sesion.ErrorKortex as e:
        print(f"✗ {e}")
        return 1
    finally:
        del clave
    print(f"✓ {r['usuario']} · sesión renovable hasta {dt.datetime.fromtimestamp(r['renovable_hasta']):%d/%m/%Y %H:%M}")
    print(f"Sesión cifrada en {config.carpeta()} (la contraseña no se guarda). Dura 30 días: después, repite el login.")
    return 0


def _logout() -> int:
    from .conocimiento import sesion
    print("Sesión revocada y purgada de este equipo." if sesion.cerrar() else "No había sesión guardada en este entorno.")
    return 0


def _sondear_servidor(cfg, fabrica=None) -> None:
    """Con sesión vigente, una lectura de GET /me para conocer la release del servidor (cabecera X-Kortex-Release).
    Solo informativa: cualquier fallo se ignora y `estado` sigue (nunca bloquea ni imprime el error con datos de sesión)."""
    from .conocimiento import cliente, sesion
    if cfg.faltan() or not sesion.vigente(sesion.Almacen().leer()):
        return
    try:
        (fabrica or cliente.Cliente)().perfil()
    except Exception:  # noqa: BLE001 — informativo
        pass


def _estado(fabrica=None) -> int:
    from .conocimiento import config, herramientas
    try:
        cfg = config.cargar()
    except config.ConfigIncompleta as e:
        print(f"✗ {e}")
        return 2
    print(f"Entorno: {cfg.entorno} · configuración: "
          f"{config.fichero_config() if config.fichero_config().exists() else 'solo variables de entorno'}")
    print(f"API de conocimiento: {cfg.knowledge_url if cfg.api_url else '— (falta KORTEX_API_URL)'}")
    print("Clave personal (list_collections, retrieve): " + ("definida" if os.environ.get("KORTEX_API_KEY") else "no definida"))
    _sondear_servidor(cfg, fabrica)
    print(herramientas.estado_sesion_texto())
    return 0


def _actualizacion() -> int:
    from .conocimiento import actualizacion, config
    try:
        canal = config.cargar().actualizacion_url
    except config.ConfigIncompleta as e:
        print(f"✗ {e}")
        return 2
    if not canal:
        print("No hay canal de actualización configurado (KORTEX_ACTUALIZACION_URL). Las versiones se instalan con la etiqueta "
              "oficial del repositorio.")
        return 0
    try:
        m = actualizacion.comprobar(canal)
    except actualizacion.NoPosterior as e:
        print(f"Al día: {e}.")
        return 0
    except actualizacion.Rechazo as e:
        print(f"✗ No se ofrece ninguna versión: {e}.")
        return 1
    except Exception as e:  # noqa: BLE001 — red, etc.
        print(f"✗ No se pudo comprobar ({type(e).__name__}).")
        return 1
    print(f"Hay una versión FIRMADA posterior: {m['version']} ({m['origen']['etiqueta']}, commit {m['origen']['commit'][:12]}).")
    for n in m["novedades"]:
        print(f"  - (texto del publicador) {n}")
    print("Instálala por el canal oficial (no se instala sola).")
    return 0


def _servir(http_local: bool, puerto) -> int:
    from .conocimiento import config
    from .server import _DEFAULT_API_URL, crear_servidor
    try:
        conocimiento = not config.cargar().faltan()
    except config.ConfigIncompleta as e:
        _aviso(str(e))
        conocimiento = False
    if not os.environ.get("KORTEX_API_KEY"):
        if not conocimiento:
            _aviso("KORTEX_API_KEY is not set — exiting.")
            _aviso("Generate a personal key in Kortex → Integraciones → Servidor MCP and pass it in the \"env\" block of your MCP "
                   "client config, or configure the knowledge login (see the README) and run «kortex-mcp login».")
            return 1
        _aviso("KORTEX_API_KEY no está definida: list_collections y retrieve fallarán (las de conocimiento usan el login).")
    if not config.api_url_configurada():
        _aviso(f"KORTEX_API_URL is not set — defaulting to {_DEFAULT_API_URL}")
    srv = crear_servidor(conocimiento)
    if http_local:
        from .conocimiento.http_local import PUERTO, servir
        _aviso(f"Sirviendo en http://127.0.0.1:{puerto or PUERTO}/mcp (solo este equipo; ficha local obligatoria)")
        servir(srv, puerto)
    else:
        srv.run()
    return 0


def _registro(puerto) -> int:
    from .conocimiento.http_local import PUERTO, ficha_local
    print(f'claude mcp add --transport http kortex http://localhost:{puerto or PUERTO}/mcp --scope user '
          f'--header "Authorization: Bearer {ficha_local()}"')
    return 0


def main(argv=None) -> int:
    from . import release
    ap = argparse.ArgumentParser(prog="kortex-mcp", description="Servidor MCP de Kortex (plano de datos y conocimiento)")
    ap.add_argument("orden", nargs="?", default="serve", choices=ORDENES)
    ap.add_argument("--version", action="version", version=release.identificacion_larga())
    ap.add_argument("--http-local", action="store_true", help="serve: HTTP solo en 127.0.0.1 con ficha local, en vez de stdio")
    ap.add_argument("--port", "--puerto", dest="puerto", type=int, default=None, help="puerto local del modo HTTP (8765)")
    ap.add_argument("--entorno", default=None, help="entorno de config.json (dev, prod…)")
    a = ap.parse_args(argv)
    if a.entorno:
        os.environ["KORTEX_ENTORNO"] = a.entorno
    acciones = {"login": _login, "logout": _logout, "estado": _estado, "actualizacion": _actualizacion,
                "registro": lambda: _registro(a.puerto)}
    if a.orden in acciones:
        return acciones[a.orden]()
    return _servir(a.http_local, a.puerto)


if __name__ == "__main__":
    sys.exit(main())
