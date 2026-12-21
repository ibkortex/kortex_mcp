"""Release del MCP de Kortex y coherencia con la del servidor.

Fuente única: el fichero `VERSION` de la raíz del repositorio (contenido exacto `X.Y.Z\\n`). El empaquetado lo lee
(`[tool.hatch.version]` en pyproject.toml), así que la versión instalada del paquete es la misma. En tiempo de ejecución:
  1. desde el árbol de fuentes, el propio `VERSION` (manda sobre unos metadatos de instalación editable desactualizados);
  2. instalado, los metadatos del paquete `kortex-mcp` (generados desde `VERSION`).

La API de conocimiento (`knowledge-api/1`) devuelve su release en la cabecera `X-Kortex-Release`. El cliente la anota aquí cuando
llega; `estado` y `estado_sesion` la muestran junto a la del MCP. Si la versión mayor difiere se avisa, sin bloquear: el contrato
`knowledge-api/1` se versiona aparte y es el que decide la compatibilidad."""
from __future__ import annotations

import re
from importlib.metadata import PackageNotFoundError, version as _version
from pathlib import Path

COMPONENTE = "kortex-mcp"
CABECERA = "X-Kortex-Release"
RX = re.compile(r"^(\d{1,4})\.(\d{1,4})\.(\d{1,4})$")
_FICHERO = Path(__file__).resolve().parents[2] / "VERSION"

_servidor: str | None = None


def release() -> str:
    """Release de este MCP («1.0.0»). Nunca lanza: si no se puede determinar devuelve «desconocida»."""
    try:
        v = _FICHERO.read_text(encoding="utf-8").strip()
        if RX.match(v):
            return v
    except OSError:
        pass
    try:
        return _version(COMPONENTE)
    except PackageNotFoundError:
        return "desconocida"


def identificacion() -> str:
    return f"{COMPONENTE} {release()}"


def anotar_servidor(valor) -> str | None:
    """Guarda la release que anuncia el servidor (solo si tiene la forma X.Y.Z; cualquier otra cosa se ignora)."""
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


def aviso_incoherencia(mcp: str | None = None, srv: str | None = None) -> str | None:
    """Texto de aviso si las versiones mayores difieren; None si coinciden o falta alguna."""
    mcp = mcp if mcp is not None else release()
    srv = srv if srv is not None else _servidor
    if not (mcp and srv and RX.match(mcp) and RX.match(srv)):
        return None
    if RX.match(mcp).group(1) != RX.match(srv).group(1):
        return (f"Aviso: el MCP ({COMPONENTE} {mcp}) y el servidor de Kortex ({srv}) son de versiones mayores distintas; "
                "puede que alguna función no esté disponible. Actualiza el MCP por el canal oficial.")
    return None


def texto() -> str:
    """Líneas de release para `estado` y `estado_sesion`."""
    lineas = [f"Release del MCP: {identificacion()}",
              f"Release del servidor: {_servidor or '— (aún no informada por la API de conocimiento)'}"]
    aviso = aviso_incoherencia()
    if aviso:
        lineas.append(aviso)
    return "\n".join(lineas)
