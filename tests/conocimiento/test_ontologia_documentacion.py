"""Herramientas de documentación y laboratorio para el trabajo de ontología con Claude (sin web), contra un API simulado sin red:
nombres funcionales de los ámbitos, inventario paginado, carpetas (con y sin el endpoint), segmentos de varios documentos, descarga
de un conjunto con comprobación por documento (sha256 y denegados), conjuntos desde una selección comprobada, procedencia de los
esperados (PROPUESTA_IA frente a REVISADA, revisión en dos pasos), repetir, limpiar, evidencias y borradores."""
from __future__ import annotations

import asyncio
import hashlib
import json

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcps.kortex_mcp import server
from mcps.kortex_mcp.conocimiento import formato
from mcps.kortex_mcp.conocimiento import ontologia as O

from conftest import Backend

OM = "/kb/v1/ontologia"
K = "/knowledge/v1"
CONJ, EXP, BOR = "CONJ-0123456789ab", "EXP-0123456789ab", "BOR-0123456789ab"
CSC, REDES = "C-CSC:T-CSC-3", "C-RED:T-TRAM"
NOMBRES = {"elementos": [{"ambito": CSC, "etiqueta": "CSC", "contrato_nombre": "CSC", "equipo_nombre": "CSC"},
                         {"ambito": REDES, "etiqueta": "Redes / Tramitaciones", "contrato_nombre": "Redes", "equipo_nombre": "Tramitaciones"}]}


class BackendDinamico(Backend):
    """Como el doble común, pero una respuesta puede ser una función de la petición (paginación por cursor, filtros)."""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.peticiones.append(request)
        r = self.respuestas.get((request.method, request.url.path))
        if callable(r):
            return r(request)
        return r or httpx.Response(404, json={"error": "NO_ENCONTRADO", "mensaje": "no existe", "trace_id": "t-404"})


@pytest.fixture
def backend():
    return BackendDinamico()


@pytest.fixture
def srv(cliente):
    return server.crear_servidor(True, fabrica=lambda: cliente)


def _ok(cuerpo, codigo=200):
    return httpx.Response(codigo, json=cuerpo)


def _llamar(srv, nombre, /, **args):
    try:
        r = asyncio.run(srv.call_tool(nombre, args))
    except ToolError as e:
        return str(e), True
    return "".join(getattr(c, "text", "") for c in r.content), bool(getattr(r, "is_error", False) or getattr(r, "isError", False))


def _cuerpo(req):
    return json.loads(req.content) if req.content else None


def _codigo(texto):
    return texto.split('confirmar="')[1].split('"')[0]


def _doc(i, amb=CSC, carpeta="Procedimientos/Cierres", tipo="PROCEDIMIENTO", **extra):
    return {"doc": f"DOC-{i:04d}", "nombre": f"doc{i}.pdf", "ruta": f"{carpeta}/doc{i}.pdf", "ambito": amb, "contrato": amb.split(":")[0],
            "equipo": amb.split(":")[1], "tipologia": tipo, "extension": "pdf", "estado": "PROCESADO", **extra}


# ---------------------------------------------------------------------- nombres funcionales
def test_ambitos_con_nombre_funcional_y_respuestas_nombradas(srv, backend):
    backend.respuestas[("GET", f"{K}/ambitos/nombres")] = _ok(NOMBRES)
    texto, error = _llamar(srv, "biblioteca", accion="ambitos")
    assert not error and "Redes / Tramitaciones" in texto and '"ambito_nombre": "CSC"' in texto
    backend.respuestas[("GET", f"{OM}/biblioteca/documentos")] = _ok({"elementos": [_doc(1), _doc(2, REDES)], "siguiente": None})
    texto, _ = _llamar(srv, "biblioteca", accion="buscar")
    assert '"ambito_nombre": "CSC"' in texto and '"ambito_nombre": "Redes / Tramitaciones"' in texto
    assert '"ambito": "C-CSC:T-CSC-3"' in texto                                              # el id sigue como campo técnico
    n = sum(1 for r in backend.peticiones if r.url.path.endswith("/ambitos/nombres"))
    _llamar(srv, "biblioteca", accion="buscar")
    assert sum(1 for r in backend.peticiones if r.url.path.endswith("/ambitos/nombres")) == n          # caché


def test_nombres_sin_endpoint_usan_el_perfil_y_nunca_solo_el_id(srv, backend):
    backend.respuestas[("GET", f"{K}/me")] = _ok({"ambitos": [{"ambito": CSC, "rol": "lector", "etiqueta": "CSC"}]})
    backend.respuestas[("GET", f"{OM}/biblioteca/documentos")] = _ok({"elementos": [_doc(1), _doc(2, REDES)]})
    texto, _ = _llamar(srv, "biblioteca", accion="buscar")
    assert '"ambito_nombre": "CSC"' in texto and '"ambito_nombre": "Ámbito sin nombre"' in texto
    texto, _ = _llamar(srv, "biblioteca", accion="ambitos")
    assert "salen de tu perfil" in texto


def test_perfil_con_transversal_y_nombres():
    p = {"nombre": "Ana", "plataforma_admin": True, "comparticion": "deny",
         "ambitos": [{"ambito": CSC, "rol": "lector", "via": "TRANSVERSAL", "etiqueta": "CSC"}, {"ambito": REDES, "rol": "lector"}],
         "transversal": {"activo": True, "desde": "2026-12-22T10:00:00Z", "hasta": None, "motivo": "Ontología", "alcance": "LECTURA",
                         "excluidos": [{"ambito": "C-X:T-PRIV", "etiqueta": "Sintético B (privado)"}]}}
    t = formato.perfil(p)
    assert "CSC (C-CSC:T-CSC-3): lector (vía lectura transversal)" in t and "Ámbito sin nombre (C-RED:T-TRAM)" in t
    assert "Lectura transversal: activa desde 2026-12-22" in t and "Excluidos: Sintético B (privado)." in t
    assert "administrador de la plataforma" in t and "Compartición de conocimiento entre equipos: deny" in t
    assert "Lectura transversal: no activa" in formato.perfil({"transversal": {"activo": False}})
    assert "Compartición de conocimiento entre equipos: deny" in formato.perfil({"transversal": "deny"})    # contrato anterior


# ---------------------------------------------------------------------- inventario y carpetas
def _paginado(docs, tam=200):
    def responder(req):
        n = int(req.url.params.get("cursor") or 0)
        sig = str(n + tam) if n + tam < len(docs) else None
        return _ok({"elementos": docs[n:n + tam], "siguiente": sig, "total": len(docs)})
    return responder


def test_inventario_recorre_paginas_filtra_carpeta_y_escribe_ficheros(srv, backend, home):
    docs = [_doc(i, carpeta="Procedimientos/Cierres" if i % 2 else "Plantillas") for i in range(450)]
    backend.respuestas[("GET", f"{K}/ambitos/nombres")] = _ok(NOMBRES)
    backend.respuestas[("GET", f"{OM}/biblioteca/documentos")] = _paginado(docs)
    texto, error = _llamar(srv, "biblioteca", accion="inventario", contrato="C-CSC", carpeta="Procedimientos", tipo="PROCEDIMIENTO")
    assert not error, texto
    pags = [r for r in backend.peticiones if r.url.path.endswith("/biblioteca/documentos")]
    assert len(pags) == 3 and all(r.url.params["limite"] == "200" and r.url.params["contrato"] == "C-CSC" for r in pags)
    datos = json.loads(texto.split("\n", 1)[1])
    assert datos["documentos"] == 225 and datos["completo"] is True and datos["inventario"].startswith("INV-")
    assert {"valor": "CSC", "documentos": 225} in datos["resumen"]["por_contrato"]
    assert {"valor": "Procedimientos", "documentos": 225} in datos["resumen"]["por_carpeta"]
    inv = json.loads((home / "kortex" / "ontologia" / f"inventario_{datos['inventario']}.json").read_text(encoding="utf-8"))
    assert len(inv["documentos"]) == 225 and inv["documentos"][0]["ambito_nombre"] == "CSC"
    csv = (home / "kortex" / "ontologia" / f"inventario_{datos['inventario']}.csv").read_text(encoding="utf-8-sig")
    assert csv.splitlines()[0].startswith("doc,nombre,ambito_nombre") and len(csv.splitlines()) == 226
    # parcial: con paginas=1 devuelve el cursor para seguir
    texto, _ = _llamar(srv, "biblioteca", accion="inventario", paginas=1)
    assert "PARCIAL" in texto and 'cursor="200"' in texto


def test_carpetas_con_endpoint_y_degradadas_sin_el(srv, backend):
    backend.respuestas[("GET", f"{K}/ambitos/nombres")] = _ok(NOMBRES)
    backend.respuestas[("GET", f"{OM}/biblioteca/documentos")] = _ok({"elementos": [
        _doc(1), _doc(2, carpeta="Procedimientos/Altas"), _doc(3, carpeta="Plantillas"), _doc(4, REDES, carpeta="Procedimientos")]})
    texto, error = _llamar(srv, "biblioteca", accion="carpetas", carpeta="Procedimientos")
    assert not error and "aún no ofrece GET /knowledge/v1/carpetas" in texto
    datos = json.loads(texto.split("\n", 1)[1].rsplit("\n", 1)[0])
    csc = next(x for x in datos if x["ambito"] == CSC)
    assert [c["ruta"] for c in csc["carpetas"]] == ["Procedimientos/Altas", "Procedimientos/Cierres"] and csc["ambito_nombre"] == "CSC"
    assert next(x for x in datos if x["ambito"] == REDES)["documentos_aqui"] == 1
    backend.respuestas[("GET", f"{K}/carpetas")] = _ok({"ambito": CSC, "prefijo": "Procedimientos", "carpetas": [
        {"nombre": "Cierres", "ruta": "Procedimientos/Cierres", "documentos": 7}], "elementos": [], "siguiente": "c9"})
    texto, _ = _llamar(srv, "biblioteca", accion="carpetas", ambito=CSC, carpeta="Procedimientos", limite=20)
    assert dict(backend.ultima.url.params) == {"ambito": CSC, "prefijo": "Procedimientos", "limite": "20"} or \
        dict(backend.peticiones[-1].url.params).get("prefijo") == "Procedimientos"
    assert "Carpetas de CSC" in texto and 'cursor="c9"' in texto
    texto, error = _llamar(srv, "biblioteca", accion="carpetas", carpeta="Procedimientos")
    assert not error and "Carpetas por ámbito" in texto                                      # sin ámbito: uno por ámbito legible


# ---------------------------------------------------------------------- segmentos de varios documentos
def test_segmentos_varios_con_denegados_y_filtro(srv, backend):
    backend.respuestas[("GET", f"{K}/documentos/DOC-0001/segmentos")] = _ok({"ambito": CSC, "segmentos": [
        {"segmento": f"s-{i:04d}", "literal": ("cierre diario " if i % 3 == 0 else "otra cosa ") + str(i)} for i in range(1, 31)]})
    backend.respuestas[("GET", f"{K}/documentos/DOC-0002/segmentos")] = httpx.Response(403, json={"error": "NO_AUTORIZADO", "trace_id": "t"})
    texto, error = _llamar(srv, "biblioteca", accion="segmentos_varios", documentos=["DOC-0001", "DOC-0002", "DOC-0003"],
                           texto="cierre", limite=3)
    assert not error, texto
    datos = json.loads(texto.split("\n", 1)[1].rsplit("\n", 1)[0])
    d1 = datos["documentos"][0]
    assert (d1["total"], d1["mostrados"], [s["segmento"] for s in d1["segmentos"]]) == (10, 3, ["s-0003", "s-0006", "s-0009"])
    assert {x["doc"] for x in datos["denegados"]} == {"DOC-0002", "DOC-0003"}
    texto, error = _llamar(srv, "biblioteca", accion="segmentos_varios", documentos=[f"DOC-{i:04d}" for i in range(21)])
    assert error and "20" in texto


# ---------------------------------------------------------------------- descarga de un conjunto
def _detalle(sha):
    return lambda req: _ok({"doc": req.url.path.split("/")[-2], "ambito": CSC, "ruta": "Procedimientos/Cierres/x.pdf", "sha256": sha})


def test_descargar_conjunto_comprueba_sha256_e_informa_denegados(srv, backend, tmp_path, monkeypatch):
    bueno, malo = b"%PDF-1 bueno", b"%PDF-1 cambiado"
    backend.respuestas[("GET", f"{K}/documentos/originales")] = _ok({
        "enlaces": [{"doc": "DOC-0001", "url": "https://s3.invalid/1", "nombre": "Cierre diario.pdf"},
                    {"doc": "DOC-0002", "url": "https://s3.invalid/2", "nombre": "Otro.pdf"}],
        "no_disponibles": [{"doc": "DOC-0003", "error": "NO_ENCONTRADO"}]})
    backend.respuestas[("GET", f"{K}/documentos/DOC-0001/detalle")] = _detalle(hashlib.sha256(bueno).hexdigest())
    backend.respuestas[("GET", f"{K}/documentos/DOC-0002/detalle")] = _detalle(hashlib.sha256(b"otro").hexdigest())
    pedidos = []
    monkeypatch.setattr(O, "_descargar_url", lambda url, maximo=O.MAX_DESCARGA: pedidos.append(url) or (bueno if url.endswith("1") else malo))
    texto, error = _llamar(srv, "biblioteca", accion="descargar", documentos=["DOC-0001", "DOC-0002", "DOC-0003"], destino=str(tmp_path))
    assert not error, texto
    assert dict(next(r for r in backend.peticiones if r.url.path.endswith("/originales")).url.params) == {"docs": "DOC-0001,DOC-0002,DOC-0003"}
    assert all("Authorization" in r.headers for r in backend.peticiones) and pedidos == ["https://s3.invalid/1", "https://s3.invalid/2"]
    carpeta = next(tmp_path.glob("descarga_DES-*"))
    assert (carpeta / "DOC-0001__Cierre diario.pdf").read_bytes() == bueno
    assert not list(carpeta.glob("DOC-0002*"))                                                # sha256 distinto: no se guarda
    informe = json.loads((carpeta / "informe.json").read_text(encoding="utf-8"))
    assert [d["doc"] for d in informe["descargados"]] == ["DOC-0001"] and informe["descargados"][0]["verificado_sha256"] is True
    assert informe["denegados"] == [{"doc": "DOC-0003", "motivo": "NO_ENCONTRADO"}]
    assert informe["errores"][0]["motivo"] == "SHA256_DISTINTO" and informe["descargados"][0]["ambito_nombre"]


def test_descargar_sin_endpoint_de_lote_va_documento_a_documento(srv, backend, tmp_path, monkeypatch):
    backend.respuestas[("GET", f"{OM}/conjuntos/{CONJ}")] = _ok({"documentos": [
        {"ref": "R001", "tipo": "OFICIAL", "estado": "ACTIVO", "doc": "DOC-0001"},
        {"ref": "R002", "tipo": "PRUEBA", "estado": "ACTIVO", "doc": None},
        {"ref": "R003", "tipo": "OFICIAL", "estado": "RETIRADO", "doc": "DOC-0009"}]})
    backend.respuestas[("GET", f"{K}/documentos/DOC-0001/original")] = _ok({"doc": "DOC-0001", "url": "https://s3.invalid/1", "nombre": "a.pdf"})
    backend.respuestas[("GET", f"{K}/documentos/DOC-0001/detalle")] = _ok({"doc": "DOC-0001", "ambito": CSC})       # sin sha256
    monkeypatch.setattr(O, "_descargar_url", lambda url, maximo=O.MAX_DESCARGA: b"datos")
    texto, error = _llamar(srv, "biblioteca", accion="descargar", conjunto=CONJ, destino=str(tmp_path))
    assert not error and "documento a documento" in texto and "sin sha256" in texto and "1 de 1" in texto


def test_descargar_url_solo_https():
    with pytest.raises(ValueError):
        O._descargar_url("http://inseguro.invalid/x")


# ---------------------------------------------------------------------- laboratorio
def test_conjunto_desde_seleccion_comprobada_por_documento(srv, backend):
    backend.respuestas[("GET", f"{OM}/biblioteca/documentos/DOC-0001")] = _ok({"doc": "DOC-0001", "ambito": CSC})
    backend.respuestas[("GET", f"{OM}/biblioteca/documentos/DOC-0002")] = _ok({"doc": "DOC-0002", "ambito": REDES})
    backend.respuestas[("POST", f"{OM}/conjuntos")] = lambda req: _ok({"conjunto": {"id": CONJ},
                                                                       "documentos": [dict(d, ref="R001", ambito_origen=d["ambito"])
                                                                                      for d in _cuerpo(req)["documentos"]]}, 201)
    texto, error = _llamar(srv, "laboratorio", accion="crear_conjunto", nombre="Boslan",
                           documentos=["DOC-0001", {"ambito": CSC, "doc": "DOC-0002"}, "DOC-0404"])
    assert not error, texto
    post = next(r for r in backend.peticiones if r.method == "POST")
    assert _cuerpo(post)["documentos"] == [{"ambito": CSC, "doc": "DOC-0001"}]
    assert "AMBITO_DISTINTO" in texto and "DOC-0404" in texto and CONJ in texto
    n = len(backend.peticiones)
    texto, error = _llamar(srv, "laboratorio", accion="crear_conjunto", nombre="x", documentos=["DOC-0404"])
    assert error and "Ningún documento" in texto and not [r for r in backend.peticiones[n:] if r.method == "POST"]


def test_incorporar_esperados_conserva_lo_revisado_y_declara_propuesta_ia(srv, backend):
    backend.respuestas[("GET", f"{OM}/conjuntos/{CONJ}/esperados")] = _ok({"actual": 2, "esperados": {
        "version": 2, "estado": "PROPUESTO_IA", "autor": "x",
        "entidades": [{"id": "E1", "nombre": "HVSB00", "alias": [], "origen": "REVISADA", "revision": {"por": "s", "t": "t"}}]}})
    backend.respuestas[("POST", f"{OM}/conjuntos/{CONJ}/esperados")] = _ok({"version": 3, "estado": "PROPUESTO_IA", "procedencia": {
        "total": {"PROPUESTA_IA": 2, "REVISADA": 1, "PERSONA": 0}, "medicion": "MIXTA"}}, 201)
    texto, error = _llamar(srv, "laboratorio", accion="incorporar_esperados", conjunto=CONJ, esperados={
        "entidades": [{"nombre": "Control-M", "origen": "REVISADA"}], "relaciones": [{"sujeto": "HVSB00", "predicado": "se ejecuta en",
                                                                                     "objeto": "jbatch01prod"}]})
    assert not error, texto
    c = _cuerpo(backend.ultima)
    assert c["origen"] == "PROPUESTA_IA" and c["agente"] == "claude-mcp"
    assert c["esperados"]["entidades"] == [{"id": "E1", "nombre": "HVSB00", "alias": []}, {"nombre": "Control-M", "id": "E2"}]
    assert c["esperados"]["relaciones"][0]["id"] == "R1" and "revision" not in json.dumps(c)       # nunca se envía una revisión
    assert "MIXTA" in texto and "revisar_esperados" in texto


def test_revisar_esperados_en_dos_pasos_por_elementos(srv, backend):
    backend.respuestas[("GET", f"{OM}/conjuntos/{CONJ}/esperados")] = _ok({"version": 3, "estado": "PROPUESTO_IA", "entidades": [
        {"id": "E1", "nombre": "HVSB00", "origen": "REVISADA"}, {"id": "E2", "nombre": "Control-M", "origen": "PROPUESTA_IA"}],
        "relaciones": [{"id": "R1", "sujeto": "a", "predicado": "b", "objeto": "c", "origen": "PROPUESTA_IA"}]})
    backend.respuestas[("POST", f"{OM}/conjuntos/{CONJ}/esperados/3/revisar")] = _ok({
        "version": 3, "estado": "PROPUESTO_IA", "revisados": ["entidades:E2"], "revision": {"por": "sofia", "t": "2026-12-22T10:00:00Z"}})
    args = {"accion": "revisar_esperados", "conjunto": CONJ, "version": 3, "elementos": ["entidades:E2"], "comentario": "visto"}
    texto, error = _llamar(srv, "laboratorio", **args)
    assert not error and "no se ha revisado nada" in texto and "Control-M" in texto and "HVSB00" not in texto
    assert all(r.method == "GET" for r in backend.peticiones)
    codigo = _codigo(texto)
    texto, error = _llamar(srv, "laboratorio", **{**args, "elementos": ["entidades:E1"], "confirmar": codigo})
    assert error and "no corresponde" in texto                                                # otro conjunto de elementos, otro código
    texto, error = _llamar(srv, "laboratorio", **args, confirmar=codigo)
    assert not error and _cuerpo(backend.ultima) == {"elementos": [{"categoria": "entidades", "id": "E2"}], "comentario": "visto"}
    assert "sofia" in texto
    texto, error = _llamar(srv, "laboratorio", accion="revisar_esperados", conjunto=CONJ, version=3, elementos=["otra:X"])
    assert error and "no válido" in texto


def test_repetir_y_limpiar_en_dos_pasos_y_evidencias_paginadas(srv, backend):
    backend.respuestas[("GET", f"{OM}/experimentos/{EXP}")] = _ok({"experimento": {"id": EXP, "estado": "COMPLETADO", "ejecucion": 1}})
    backend.respuestas[("POST", f"{OM}/experimentos/{EXP}/repetir")] = _ok({"experimento": EXP, "estado": "EJECUTANDO"})
    backend.respuestas[("POST", f"{OM}/experimentos/{EXP}/limpiar")] = _ok({"experimento": EXP, "estado": "LIMPIANDO"}, 202)
    texto, _ = _llamar(srv, "laboratorio", accion="repetir", experimento=EXP, modalidades=["a"])
    assert "no se ha lanzado nada" in texto and not [r for r in backend.peticiones if r.method == "POST"]
    texto, _ = _llamar(srv, "laboratorio", accion="repetir", experimento=EXP, modalidades=["a"], confirmar=_codigo(texto))
    assert "EJECUTANDO" in texto and _cuerpo(backend.ultima) == {"modalidades": ["A"]}
    texto, _ = _llamar(srv, "laboratorio", accion="limpiar", experimento=EXP)
    assert "no se ha borrado nada" in texto and "LAB:" in texto and backend.ultima.method == "POST"   # el último POST es el de repetir
    texto, _ = _llamar(srv, "laboratorio", accion="limpiar", experimento=EXP, confirmar=_codigo(texto))
    assert "LIMPIANDO" in texto and backend.ultima.url.path.endswith("/limpiar")
    backend.respuestas[("GET", f"{OM}/experimentos/{EXP}/resultados")] = _ok({
        "esperados_procedencia": {"medicion": "CONTRA_REVISADOS"}, "variantes": {
            "REF": {"kpis": {"DETERMINISTA": [{"kpi": "entidades_recall", "numerador": 1, "denominador": 2,
                                               "evidencias": [{"esperado": f"E{i}"} for i in range(60)]}]}},
            "CAND": {"kpis": {"DETERMINISTA": [{"kpi": "entidades_recall", "numerador": 2, "denominador": 2, "evidencias": []}]}}}})
    texto, _ = _llamar(srv, "laboratorio", accion="evidencias", experimento=EXP)
    assert '"evidencias": 60' in texto
    texto, _ = _llamar(srv, "laboratorio", accion="evidencias", experimento=EXP, kpi="entidades_recall", variante="REF", desde=50, limite=20)
    assert '"E59"' in texto and '"E49"' not in texto and "CONTRA_REVISADOS" in texto


def test_crear_y_modificar_borrador(srv, backend):
    backend.respuestas[("POST", f"{OM}/borradores")] = _ok({"borrador": {"id": BOR}}, 201)
    ops = [{"op": "AÑADIR", "tipo": "entidad", "id": "T-ENTORNO"}]
    texto, error = _llamar(srv, "catalogos", accion="crear_borrador", catalogo="ontologia", titulo="Entorno", operaciones=ops)
    assert not error and BOR in texto and _cuerpo(backend.ultima)["operaciones"] == ops
    backend.respuestas[("PUT", f"{OM}/borradores/{BOR}")] = _ok({"borrador": {"id": BOR, "estado": "BORRADOR", "operaciones": ops * 2}})
    texto, error = _llamar(srv, "catalogos", accion="modificar_borrador", borrador=BOR, operaciones=ops * 2)
    assert not error and backend.ultima.method == "PUT" and "Idempotency-Key" in backend.ultima.headers and '"operaciones": 2' in texto
    texto, error = _llamar(srv, "catalogos", accion="modificar_borrador", borrador=BOR)
    assert error


def test_limpiar_se_expone_y_publicar_no():
    assert "limpiar" not in O.NO_EXPUESTAS and {"publicar", "activar", "aprobar"} <= set(O.NO_EXPUESTAS)
