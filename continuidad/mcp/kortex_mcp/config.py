"""Rutas locales del MCP. 21/12/2026 (versión puente): los endpoints, el pool y el cliente del servicio OFICIAL ya no están aquí ni se
cambian por variables de entorno: vienen de la configuración de distribución firmada (distribucion.py, dentro del paquete). Los de la
PoC han desaparecido del código; las sesiones que queden de ella se reconocen por su emisor y se invalidan (oficial/sesion.py)."""
import os
from pathlib import Path

# Ficheros de la PoC que pueden quedar en %USERPROFILE%\.kortex (para reconocerlos e invalidarlos, nunca para usarlos)
PERFILES = {"consulta": ("ingesta",), "admin": ("kb", "ingesta")}


def carpeta() -> Path:
    """%USERPROFILE%\\.kortex (fuera del repositorio): sesión cifrada, ficha local, actualizaciones y registros."""
    p = Path(os.environ.get("KORTEX_HOME") or (Path.home() / ".kortex"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def descargas() -> Path:
    p = Path(os.environ.get("KORTEX_DESCARGAS") or (Path.home() / "Downloads" / "kortex"))
    p.mkdir(parents=True, exist_ok=True)
    return p
