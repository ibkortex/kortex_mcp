"""Lanzador para Claude Code: no hace falta instalar el paquete ni fijar la carpeta de trabajo.
   <repo>\\.venv\\Scripts\\python.exe <repo>\\mcp\\kortex.py --perfil admin        (y login / logout / estado igual que -m kortex_mcp)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# 25/11/2026: al arrancar el servidor, si hay una versión nueva ya descargada, comprobada y ACEPTADA, se aplica ANTES de cargar el resto
# del paquete (kortex_mcp/actualizacion.py; si falla, se queda la anterior). Después se descarga de memoria lo cargado para usar lo nuevo.
# 27/11/2026 (v2): con «--relevo» (el reinicio tras aceptar una actualización, sin PowerShell) primero se espera a que el servidor viejo
# libere el puerto.
if len(sys.argv) > 1 and sys.argv[1] in ("servir", "serve"):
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
