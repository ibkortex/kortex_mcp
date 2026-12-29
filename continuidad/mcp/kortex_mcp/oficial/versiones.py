"""Las tres versiones, siempre por separado (decisión del 21/12/2026):
  - versión del CLIENTE MCP: la de esta instalación, VERSION.txt, esquema AAAAMMDD.HHMM-<commit> (sigue desde la 20261209.1344);
  - release de la PLATAFORMA Kortex: la que anuncia la API oficial en la cabecera X-Kortex-Release (p. ej. 1.0.0);
  - versión del CONTRATO API: knowledge-api/1 (la que decide la compatibilidad)."""
from __future__ import annotations

import re

CABECERA = "X-Kortex-Release"
CONTRATO = "knowledge-api/1"
RX = re.compile(r"^\d{1,4}\.\d{1,4}\.\d{1,4}$")

_plataforma: str | None = None


def cliente() -> str:
    from .. import actualizacion
    v = actualizacion.local()
    if not v:
        return "repositorio de desarrollo (sin VERSION.txt)"
    e = actualizacion.etiqueta_local()
    return (f"{e} · " if e else "") + f"{actualizacion.texto_version(v)} [{v}]"


def anotar_plataforma(valor) -> None:
    """Solo valores con forma X.Y.Z (cualquier otra cosa se ignora: es una cabecera de la red)."""
    global _plataforma
    v = str(valor or "").strip()
    if RX.match(v):
        _plataforma = v


def plataforma() -> str | None:
    return _plataforma


def olvidar() -> None:
    global _plataforma
    _plataforma = None


def texto() -> str:
    return "\n".join([f"Versión del cliente MCP: {cliente()}",
                      f"Release de la plataforma Kortex ({CABECERA}): {_plataforma or '— (aún no informada por el servicio oficial)'}",
                      f"Contrato API: {CONTRATO}"])
