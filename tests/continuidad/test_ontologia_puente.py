"""Ontology Manager en la línea instalada (versión puente): el MISMO módulo que el cliente oficial, sobre el cliente `requests` de la
puente y la base `kb_prefijo` de la distribución firmada; sin red."""
from __future__ import annotations

import asyncio
import json

from conftest import API, RAIZ

from kortex_mcp import servidor
from kortex_mcp.oficial import cliente as C

OM = API + "/kb/v1/ontologia"


class Resp:
    def __init__(self, codigo=200, cuerpo=None):
        self.status_code, self._c = codigo, cuerpo
        self.content = b"" if cuerpo is None else json.dumps(cuerpo).encode()
        self.headers = {"X-Kortex-Release": "1.0.0"}

    def json(self):
        return self._c


class Http:
    def __init__(self, respuestas):
        self.respuestas, self.peticiones = respuestas, []

    def request(self, metodo, url, **kw):
        self.peticiones.append((metodo, url, kw))
        return self.respuestas.get((metodo, url)) or Resp(404, {"error": "NO_ENCONTRADO", "mensaje": "no", "trace_id": "t"})


class SesionFalsa:
    def __init__(self, dist):
        self.dist = dist

    def token(self, forzar=False):
        return "token-oficial"

    def sub(self):
        return "sub-prueba"


def _servidor(instalacion, respuestas):
    from kortex_mcp import distribucion
    http = Http(respuestas)
    cli = C.Cliente(SesionFalsa(distribucion.cargar()), http=http, dormir=lambda s: None)
    srv = servidor.crear("consulta", fabrica=lambda: cli)

    def llamar(nombre, /, **args):
        try:
            r = asyncio.run(srv.call_tool(nombre, args))
        except Exception as e:  # noqa: BLE001 — ToolError
            return str(e), True
        contenido = r.content if hasattr(r, "content") else r[0]
        return "".join(getattr(c, "text", "") for c in contenido), bool(getattr(r, "is_error", False))
    return llamar, http


def test_mismo_modulo_en_los_dos_clientes():
    a = (RAIZ / "mcps" / "kortex_mcp" / "conocimiento" / "ontologia.py").read_bytes().replace(b"\r\n", b"\n")
    b = (RAIZ / "continuidad" / "mcp" / "kortex_mcp" / "oficial" / "ontologia.py").read_bytes().replace(b"\r\n", b"\n")
    assert a == b, "ontologia.py debe ser idéntico en mcps/…/conocimiento y continuidad/…/oficial"


def test_catalogos_y_laboratorio_por_la_puente(instalacion):
    llamar, http = _servidor(instalacion, {
        ("GET", OM + "/activos"): Resp(200, {"publicada": {"ontologia": {"version": "2.2.0"}}}),
        ("GET", OM + "/experimentos/EXP-0123456789ab"): Resp(403, {"error": "NO_AUTORIZADO", "mensaje": "falta el grupo",
                                                                   "trace_id": "t-403"}),
        ("POST", OM + "/conjuntos"): Resp(201, {"conjunto": {"id": "CONJ-0123456789ab"}}),
        ("GET", OM + "/biblioteca/documentos/DOC-0001"): Resp(200, {"doc": "DOC-0001", "ambito": "C-EJ:T-UNO"}),
    })
    texto, error = llamar("catalogos", accion="activos")
    assert not error and "2.2.0" in texto
    metodo, url, kw = http.peticiones[-1]
    assert (metodo, url) == ("GET", OM + "/activos") and kw["allow_redirects"] is False
    texto, error = llamar("laboratorio", accion="estado", experimento="EXP-0123456789ab")
    assert error and "no tiene permiso" in texto and "NO_AUTORIZADO" in texto
    texto, error = llamar("laboratorio", accion="crear_conjunto", nombre="Prueba", documentos=[{"ambito": "C-EJ:T-UNO", "doc": "DOC-0001"}])
    metodo, url, kw = http.peticiones[-1]
    assert not error and kw["headers"]["Idempotency-Key"].startswith("mcp-om-") and kw["json"]["nombre"] == "Prueba"
    texto, error = llamar("publicacion", accion="publicar", propuesta="PRS-0123456789ab")
    assert error and not [u for _, u, _ in http.peticiones if u.endswith("/publicar") or "/activacion" in u]
