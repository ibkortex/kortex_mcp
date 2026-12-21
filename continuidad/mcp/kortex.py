"""Lanzador del MCP de Kortex: no hace falta instalar el paquete ni fijar la carpeta de trabajo. Es lo que registran Claude Desktop
(stdio: «<instalación>\\.venv\\Scripts\\python.exe mcp\\kortex.py», sin argumentos) y Claude Code (HTTP local: «kortex.py servir»).
   <instalación>\\.venv\\Scripts\\python.exe <instalación>\\mcp\\kortex.py [serve | servir | login | logout | estado | volver-atras …]

Al arrancar el SERVIDOR, si hay una versión nueva ya descargada, comprobada y ACEPTADA por la persona, se aplica ANTES de cargar el
resto del paquete (kortex_mcp/actualizacion.py; si falla, se queda la anterior). Después se descarga de memoria lo cargado para usar lo
nuevo. 21/12/2026 (versión puente): también en stdio (sin argumentos o «serve»), que es como lo registra Claude Desktop; hasta la
20261209 solo se aplicaba con «servir»/«serve» y en stdio las actualizaciones aceptadas no llegaban a instalarse. Con «--relevo» (el
reinicio del servidor HTTP tras aceptar una actualización) primero se espera a que el servidor viejo libere el puerto."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _arranca_servidor(argv) -> bool:
    """Sin argumentos (stdio, Claude Desktop), «serve» (stdio), «servir» (HTTP local) o solo opciones («--perfil …»): es un arranque
    del servidor. Las órdenes de terminal (login, estado, volver-atras…) no aplican nada."""
    return len(argv) <= 1 or argv[1] in ("servir", "serve") or argv[1].startswith("-")


if _arranca_servidor(sys.argv):
    try:
        from kortex_mcp import actualizacion
        if "--relevo" in sys.argv:
            _p = sys.argv[sys.argv.index("--puerto") + 1] if "--puerto" in sys.argv[:-1] else "8765"
            actualizacion.esperar_relevo(int(_p))
        actualizacion.aplicar_pendiente()
    except Exception as e:  # noqa: BLE001 — una actualización nunca impide arrancar
        print(f"[actualización] {type(e).__name__}: {e}", file=sys.stderr)
    for _m in [m for m in sys.modules if m == "kortex_mcp" or m.startswith("kortex_mcp.")]:
        del sys.modules[_m]

from kortex_mcp.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
