"""Herramientas del Ontology Manager (OM-12) en el cliente oficial, llamadas por el protocolo del SDK contra un servicio simulado
(sin red): rutas y cuerpos del contrato, paginación y salida acotada, dos pasos con código, estimación y límite de coste
obligatorios, errores 403/404/409 y ausencia de publicar/activar."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from mcp.server.mcpserver.exceptions import ToolError

from mcps.kortex_mcp import server
from mcps.kortex_mcp.conocimiento import ontologia as O

OM = "/kb/v1/ontologia"
K = "/knowledge/v1"
PRS, BOR, PC, AN = "PRS-0123456789ab", "BOR-0123456789ab", "PC-0123456789ab", "AN-0123456789abcdef"
CONJ, EXP = "CONJ-0123456789ab", "EXP-0123456789ab"


def _llamar(srv, nombre, /, **args):
    try:
        r = asyncio.run(srv.call_tool(nombre, args))
    except ToolError as e:
        return str(e), True
    return "".join(getattr(c, "text", "") for c in r.content), bool(getattr(r, "is_error", False) or getattr(r, "isError", False))


def _ok(cuerpo, codigo=200):
    return httpx.Response(codigo, json=cuerpo, headers={"X-Kortex-Release": "1.0.0"})


def _err(codigo, error, mensaje="x", detalle=None):
    return httpx.Response(codigo, json={"error": error, "mensaje": mensaje, "trace_id": f"t-{codigo}",
                                        **({"detalle": detalle} if detalle else {})})


@pytest.fixture
def srv(cliente):
    return server.crear_servidor(True, fabrica=lambda: cliente)


def _cuerpo(req: httpx.Request):
    return json.loads(req.content) if req.content else None


# ---------------------------------------------------------------------- registro y alcance
def test_cinco_herramientas_solo_con_login(home, sin_config):
    con = {t.name for t in asyncio.run(server.crear_servidor(True).list_tools())}
    sin = {t.name for t in asyncio.run(server.crear_servidor(False).list_tools())}
    assert set(O.HERRAMIENTAS) <= con and not set(O.HERRAMIENTAS) & sin


def test_publicar_y_activar_no_se_exponen(home):
    for t in asyncio.run(server.crear_servidor(True).list_tools()):
        assert t.name not in ("publicar", "activar", "aprobar", "activacion", "revertir")
        if t.name in O.HERRAMIENTAS:
            acciones = set(t.input_schema["properties"]["accion"]["enum"])
            assert not acciones & set(O.NO_EXPUESTAS), t.name
    pub = next(t for t in asyncio.run(server.crear_servidor(True).list_tools()) if t.name == "publicacion")
    assert pub.input_schema["properties"]["accion"]["enum"] == ["listar", "estado", "preparar"]


def test_ruta_del_studio_validada_antes_de_la_red(cliente, backend):
    from mcps.kortex_mcp.conocimiento.cliente import PeticionInvalida
    for mala in ("/activos", "/ontologia/../knowledge/v1/me", "/ontologia//x"):
        with pytest.raises(PeticionInvalida):
            cliente.ontologia("GET", mala)
    assert backend.peticiones == []


# ---------------------------------------------------------------------- catalogos
def test_catalogos_activos_y_versiones(srv, backend):
    backend.respuestas[("GET", f"{OM}/activos")] = _ok({"publicada": {"ontologia": {"version": "2.2.0"}}, "capacidades": {"editar": True}})
    backend.respuestas[("GET", f"{OM}/activos/activacion/versiones")] = _ok({"activo": "activacion", "versiones": [{"version": "1.0.0"}]})
    texto, error = _llamar(srv, "catalogos", accion="activos")
    assert not error and "2.2.0" in texto
    assert backend.ultima.headers["Authorization"].startswith("Bearer ") and str(backend.ultima.url).startswith("https://api.prueba.invalid/kb/v1/")
    texto, _ = _llamar(srv, "catalogos", accion="versiones", catalogo="politicas")       # políticas = activo «activacion»
    assert backend.ultima.url.path == f"{OM}/activos/activacion/versiones" and "1.0.0" in texto


def test_catalogos_ver_pagina_y_filtra(srv, backend):
    elems = [{"id": f"T{i:03d}"} for i in range(120)]
    backend.respuestas[("GET", f"{OM}/catalogo/ontologia/tipos")] = _ok({"activo": "ontologia", "version": "2.2.0", "seccion": "tipos",
                                                                         "total": 120, "elementos": elems})
    texto, error = _llamar(srv, "catalogos", accion="ver", catalogo="ontologia", seccion="tipos", texto="sistema", desde=5, limite=10)
    assert not error and dict(backend.ultima.url.params) == {"q": "sistema"}
    assert '"T005"' in texto and '"T014"' in texto and '"T015"' not in texto and "desde=15" in texto
    texto, error = _llamar(srv, "catalogos", accion="ver", catalogo="ontologia", seccion="tipos", limite=500)
    assert error and "limite" in texto


def test_catalogos_exportar_a_fichero_sin_volcar(srv, backend, home):
    contenido = {"tipos": {"T1": {"nombre": "CONTENIDO-PRIVADO-DE-PRUEBA"}}}
    backend.respuestas[("GET", f"{OM}/exportar")] = _ok({"activo": "semantica", "version": "1.1.0", "huella": "h1", "sha256": "s" * 64,
                                                         "contenido": contenido})
    texto, error = _llamar(srv, "catalogos", accion="exportar", catalogo="semantica", version="1.1.0")
    assert not error and dict(backend.ultima.url.params) == {"activo": "semantica", "version": "1.1.0"}
    assert "CONTENIDO-PRIVADO-DE-PRUEBA" not in texto and "semantica_1.1.0.json" in texto
    f = home / "kortex" / "ontologia" / "semantica_1.1.0.json"
    assert json.loads(f.read_text(encoding="utf-8")) == contenido


def test_catalogos_importar_crea_borrador_idempotente(srv, backend, tmp_path):
    f = tmp_path / "ontologia_mia.json"
    f.write_text(json.dumps({"activo": "ontologia", "version": "2.2.0", "contenido": {"tipos": {}}}), encoding="utf-8")
    backend.respuestas[("POST", f"{OM}/borradores")] = _ok({"borrador": {"id": BOR}, "conversion": {"operaciones": 3}}, 201)
    texto, error = _llamar(srv, "catalogos", accion="importar", catalogo="ontologia", fichero=str(f), titulo="Ajustes v2.3")
    assert not error and BOR in texto and "BORRADOR" in texto
    cuerpo = _cuerpo(backend.ultima)
    assert cuerpo == {"activo": "ontologia", "titulo": "Ajustes v2.3", "ambito": O.AMBITO_BORRADOR, "fichero": {"tipos": {}}}
    clave = backend.ultima.headers["Idempotency-Key"]
    _llamar(srv, "catalogos", accion="importar", catalogo="ontologia", fichero=str(f), titulo="Ajustes v2.3")
    assert backend.ultima.headers["Idempotency-Key"] == clave                                 # un reintento no duplica
    texto, error = _llamar(srv, "catalogos", accion="importar", catalogo="ontologia", fichero=str(tmp_path / "no.txt"), titulo="xyz")
    assert error and ".json" in texto


def test_catalogos_diferencias(srv, backend):
    texto, error = _llamar(srv, "catalogos", accion="diferencias")
    assert error and "laboratorio" in texto and backend.peticiones == []
    backend.respuestas[("GET", f"{OM}/propuestas/{PRS}/diferencias")] = _ok({"propuesta": PRS, "activo": "ontologia",
                                                                              "elementos": [{"op": "AÑADIR", "id": "T9"}]})
    texto, error = _llamar(srv, "catalogos", accion="diferencias", propuesta=PRS, contra="2.1.0")
    assert not error and dict(backend.ultima.url.params) == {"contra": "2.1.0"} and "T9" in texto


# ---------------------------------------------------------------------- biblioteca
def test_biblioteca_buscar_ficha_segmentos_evidencia(srv, backend):
    backend.respuestas[("GET", f"{OM}/biblioteca/documentos")] = _ok({"elementos": [{"doc": "DOC-0001"}], "siguiente": "c2"})
    texto, error = _llamar(srv, "biblioteca", accion="buscar", ambito="C-EJ:T-UNO", texto="cierre", fecha_desde="2026-01-01",
                           formato=".PDF", limite=5)
    assert not error and 'cursor="c2"' in texto
    assert dict(backend.ultima.url.params) == {"ambito": "C-EJ:T-UNO", "q": "cierre", "desde": "2026-01-01", "formato": "pdf",
                                               "limite": "5"}
    backend.respuestas[("GET", f"{OM}/biblioteca/documentos/DOC-0001")] = _ok({"doc": "DOC-0001", "tipologia": "MANUAL"})
    assert "MANUAL" in _llamar(srv, "biblioteca", accion="documento", documento="DOC-0001")[0]
    backend.respuestas[("GET", f"{K}/documentos/DOC-0001/segmentos")] = _ok(
        {"documento": "DOC-0001", "segmentos": [{"segmento": f"s-{i:04d}", "literal": f"lit {i}"} for i in range(1, 61)]})
    texto, _ = _llamar(srv, "biblioteca", accion="segmentos", documento="DOC-0001")
    assert "s-0020" in texto and "s-0021" not in texto and "desde=20" in texto              # 20 por defecto, nunca el documento entero
    backend.respuestas[("GET", f"{K}/documentos/DOC-0001/evidencias/EV-1")] = _ok({"literal": "texto literal"})
    assert "texto literal" in _llamar(srv, "biblioteca", accion="evidencia", documento="DOC-0001", evidencia="EV-1")[0]
    n = len(backend.peticiones)
    texto, error = _llamar(srv, "biblioteca", accion="documento", documento="../x")
    assert error and len(backend.peticiones) == n                                            # validado antes de la red


# ---------------------------------------------------------------------- propuestas
def test_propuestas_listar_crear_importar(srv, backend):
    backend.respuestas[("GET", f"{OM}/propuestas-conceptuales")] = _ok({"elementos": [{"id": PC}], "siguiente": None, "total": 1})
    texto, _ = _llamar(srv, "propuestas", accion="listar", catalogo="politicas", origen="KQE")
    assert dict(backend.ultima.url.params) == {"catalogo": "politicas", "estado": "PENDIENTE", "origen": "KQE", "limite": "50"} and PC in texto
    backend.respuestas[("POST", f"{OM}/propuestas-conceptuales")] = _ok({"propuesta": {"id": PC, "estado": "PENDIENTE"}}, 201)
    _llamar(srv, "propuestas", accion="crear", catalogo="ontologia", operacion="AÑADIR", motivo="Falta el tipo Entorno",
            evidencias=[{"doc": "DOC-0001", "segmento": "s-0001", "literal": "entorno de integración"}])
    assert _cuerpo(backend.ultima) == {"catalogo": "ontologia", "operacion": "AÑADIR", "motivo": "Falta el tipo Entorno",
                                       "evidencias": [{"doc": "DOC-0001", "segmento": "s-0001", "literal": "entorno de integración"}]}
    assert backend.ultima.headers["Idempotency-Key"].startswith("mcp-om-")
    texto, error = _llamar(srv, "propuestas", accion="importar", lote=[{"catalogo": "ontologia"}] * 51)
    assert error and "50" in texto
    backend.respuestas[("POST", f"{OM}/propuestas-conceptuales")] = _ok({"importadas": 2, "propuestas": [{"id": PC}, {"id": PC}]}, 201)
    texto, error = _llamar(srv, "propuestas", accion="importar", lote=[{"catalogo": "ontologia"}, {"catalogo": "semantica"}])
    assert not error and "Importadas 2" in texto and len(_cuerpo(backend.ultima)["propuestas"]) == 2


def test_propuestas_decidir_en_dos_pasos(srv, backend):
    backend.respuestas[("GET", f"{OM}/propuestas-conceptuales/{PC}")] = _ok({"id": PC, "catalogo": "ontologia", "estado": "PENDIENTE"})
    backend.respuestas[("POST", f"{OM}/propuestas-conceptuales/{PC}/aceptar")] = _ok({"propuesta": {"estado": "ACEPTADA"}, "borrador": BOR})
    texto, error = _llamar(srv, "propuestas", accion="decidir", propuesta=PC, decision="aceptar", comentario="ok")
    assert not error and "no se ha decidido nada" in texto and "BORRADOR" in texto
    assert all(r.method == "GET" for r in backend.peticiones)
    codigo = texto.split('confirmar="')[1].split('"')[0]
    texto, error = _llamar(srv, "propuestas", accion="decidir", propuesta=PC, decision="aceptar", comentario="otro", confirmar=codigo)
    assert error and "no corresponde" in texto                                                # otro cuerpo, otro código
    texto, error = _llamar(srv, "propuestas", accion="decidir", propuesta=PC, decision="aceptar", comentario="ok", confirmar=codigo)
    assert not error and backend.ultima.method == "POST" and backend.ultima.url.path.endswith("/aceptar")
    assert _cuerpo(backend.ultima) == {"comentario": "ok"} and BOR in texto
    texto, error = _llamar(srv, "propuestas", accion="decidir", propuesta=PC, decision="rechazar")
    assert error and "comentario" in texto


def test_propuestas_analizar_estimacion_y_limite_obligatorios(srv, backend):
    texto, error = _llamar(srv, "propuestas", accion="analizar", documentos=["DOC-0001"], catalogos=["ontologia"])
    assert error and "limite_usd" in texto and backend.peticiones == []
    backend.respuestas[("POST", f"{OM}/analisis")] = _ok({"estimacion": {"usd_max": 0.4}, "solo_estimacion": True})
    args = {"accion": "analizar", "documentos": ["DOC-0001", "DOC-0002"], "catalogos": ["ontologia", "semantica"], "limite_usd": 1.5}
    texto, error = _llamar(srv, "propuestas", **args)
    assert not error and "no se ha lanzado nada" in texto and _cuerpo(backend.ultima)["solo_estimar"] is True
    codigo = texto.split('confirmar="')[1].split('"')[0]
    backend.respuestas[("POST", f"{OM}/analisis")] = _ok({"run": AN, "estado": "EN_COLA"}, 202)
    texto, error = _llamar(srv, "propuestas", **args, confirmar=codigo)
    assert not error and AN in texto and "cancelar_analisis" in texto
    assert _cuerpo(backend.ultima) == {"documentos": ["DOC-0001", "DOC-0002"], "catalogos": ["ontologia", "semantica"], "limite_usd": 1.5}
    backend.respuestas[("POST", f"{OM}/analisis")] = _err(409, "LIMITE_EXCEDIDO", "la cota supera el límite", {"estimacion": {"usd_max": 3.2}})
    texto, error = _llamar(srv, "propuestas", **args, confirmar=codigo)
    assert error and "Conflicto" in texto and "LIMITE_EXCEDIDO" in texto and "3.2" in texto


def test_propuestas_analisis_estado_y_cancelar(srv, backend):
    backend.respuestas[("GET", f"{OM}/analisis/{AN}")] = _ok({"run": AN, "estado": "EN_CURSO", "coste_usd": 0.1})
    backend.respuestas[("POST", f"{OM}/analisis/{AN}/cancelar")] = _ok({"run": AN, "estado": "CANCELADO"})
    assert "EN_CURSO" in _llamar(srv, "propuestas", accion="analisis", analisis=AN)[0]
    texto, _ = _llamar(srv, "propuestas", accion="cancelar_analisis", analisis=AN)
    assert "CANCELADO" in texto and "Idempotency-Key" in backend.ultima.headers


# ---------------------------------------------------------------------- laboratorio
def test_laboratorio_conjuntos_y_esperados(srv, backend, tmp_path):
    backend.respuestas[("POST", f"{OM}/conjuntos")] = _ok({"conjunto": {"id": CONJ}, "documentos": [{"ref": "R001"}]}, 201)
    backend.respuestas[("GET", f"{OM}/biblioteca/documentos/DOC-0001")] = _ok({"doc": "DOC-0001", "ambito": "C-EJ:T-UNO"})
    texto, error = _llamar(srv, "laboratorio", accion="crear_conjunto", nombre="Cierres",
                           documentos=[{"ambito": "C-EJ:T-UNO", "doc": "DOC-0001", "usuario": "otro"}])
    assert not error and CONJ in texto
    assert _cuerpo(backend.ultima) == {"nombre": "Cierres", "documentos": [{"ambito": "C-EJ:T-UNO", "doc": "DOC-0001"}]}
    backend.respuestas[("POST", f"{OM}/conjuntos/{CONJ}/retirar")] = _ok({"retirados": ["R001"]})
    texto, error = _llamar(srv, "laboratorio", accion="retirar_documentos", conjunto=CONJ)
    assert error and "refs" in texto                                                          # nunca el conjunto entero por MCP
    assert "R001" in _llamar(srv, "laboratorio", accion="retirar_documentos", conjunto=CONJ, refs=["R001"])[0]
    f = tmp_path / "esperados.json"
    f.write_text(json.dumps({"entidades": [{"nombre": "Control-M"}]}), encoding="utf-8")
    backend.respuestas[("POST", f"{OM}/conjuntos/{CONJ}/esperados")] = _ok({"version": 1, "estado": "REVISADO"}, 201)
    texto, _ = _llamar(srv, "laboratorio", accion="definir_esperados", conjunto=CONJ, fichero=str(f))
    assert _cuerpo(backend.ultima) == {"esperados": {"entidades": [{"nombre": "Control-M"}]}, "origen": "PROPUESTA_IA",
                                       "agente": "claude-mcp"} and "PROPUESTA_IA" in texto
    backend.respuestas[("GET", f"{OM}/conjuntos/{CONJ}/esperados")] = _ok({"actual": 1})
    _llamar(srv, "laboratorio", accion="esperados", conjunto=CONJ, version=1)
    assert dict(backend.ultima.url.params) == {"version": "1"}
    n = len(backend.peticiones)
    texto, _ = _llamar(srv, "laboratorio", accion="proponer_esperados_ia", conjunto=CONJ, limite_usd=2)
    assert "no se ha lanzado nada" in texto and len(backend.peticiones) == n
    codigo = texto.split('confirmar="')[1].split('"')[0]
    backend.respuestas[("POST", f"{OM}/conjuntos/{CONJ}/esperados/proponer-ia")] = _ok({"id": "TAR-1", "estado": "ENCOLADA"}, 202)
    texto, _ = _llamar(srv, "laboratorio", accion="proponer_esperados_ia", conjunto=CONJ, limite_usd=2, confirmar=codigo)
    assert "ENCOLADA" in texto and _cuerpo(backend.ultima) == {"limite_usd": 2.0}
    texto, error = _llamar(srv, "laboratorio", accion="proponer_esperados_ia", conjunto=CONJ, limite_usd=9)
    assert error and "limite_usd" in texto


def test_laboratorio_experimento_estimar_ejecutar_y_consultar(srv, backend):
    backend.respuestas[("POST", f"{OM}/experimentos")] = _ok({"experimento": {"id": EXP, "limite_origen": "AUTOMATICO"},
                                                              "estimacion": {"usd": 1.2, "huella": "abcdef0123456789"}}, 201)
    texto, error = _llamar(srv, "laboratorio", accion="crear_experimento", conjunto=CONJ, modalidades=["A"])
    assert not error and "limite_usd" not in _cuerpo(backend.ultima) and "AUTOMATICO" in texto     # límite opcional (tope del servicio)
    texto, error = _llamar(srv, "laboratorio", accion="crear_experimento", conjunto=CONJ, modalidades=["Z"], limite_usd=3)
    assert error and "modalidades" in texto
    backend.respuestas[("POST", f"{OM}/experimentos")] = _ok({"experimento": {"id": EXP, "estado": "ESTIMADO"},
                                                              "estimacion": {"usd": 1.2, "huella": "abcdef0123456789"}, "aviso": None}, 201)
    texto, error = _llamar(srv, "laboratorio", accion="crear_experimento", conjunto=CONJ, modalidades=["b", "A"], limite_usd=3,
                           esperados_version=2, version_ref={"ontologia": "2.2.0"}, version_cand={"politicas": "1.1.0"}, kpis=["K1"])
    assert not error and 'aceptar_estimacion="abcdef0123456789"' in texto and "no se ha ejecutado nada" in texto
    assert _cuerpo(backend.ultima) == {"conjunto": CONJ, "modalidades": ["A", "B"], "limite_usd": 3.0, "esperados": 2,
                                       "version_ref": {"ontologia": "2.2.0"}, "version_cand": {"activacion": "1.1.0"}, "kpis": ["K1"]}
    backend.respuestas[("POST", f"{OM}/experimentos/{EXP}/ejecutar")] = _ok({"experimento": EXP, "estado": "EJECUTANDO", "siguiente": "esperar"})
    _llamar(srv, "laboratorio", accion="ejecutar", experimento=EXP, aceptar_estimacion="abcdef0123456789")
    k1 = backend.ultima.headers["Idempotency-Key"]
    assert _cuerpo(backend.ultima) == {"aceptar_estimacion": "abcdef0123456789"}
    _llamar(srv, "laboratorio", accion="ejecutar", experimento=EXP)
    assert backend.ultima.headers["Idempotency-Key"] != k1 and _cuerpo(backend.ultima) == {}      # cada llamada avanza
    for accion, ruta in (("estado", ""), ("resultados", "/resultados"), ("comparar", "/comparacion")):
        backend.respuestas[("GET", f"{OM}/experimentos/{EXP}{ruta}")] = _ok({"kpis": {"DETERMINISTA": []}, "accion": accion})
        texto, error = _llamar(srv, "laboratorio", accion=accion, experimento=EXP)
        assert not error and backend.ultima.url.path == f"{OM}/experimentos/{EXP}{ruta}" and accion in texto
    backend.respuestas[("POST", f"{OM}/experimentos/{EXP}/cancelar")] = _ok({"experimento": EXP, "estado": "CANCELADO"})
    assert "CANCELADO" in _llamar(srv, "laboratorio", accion="cancelar", experimento=EXP)[0]
    backend.respuestas[("GET", f"{OM}/kpis/catalogo")] = _ok({"formato": "kortex-kpi/1", "base": []})
    assert "kortex-kpi/1" in _llamar(srv, "laboratorio", accion="kpis")[0]


# ---------------------------------------------------------------------- publicacion
def test_publicacion_prepara_y_no_publica(srv, backend, home):
    backend.respuestas[("GET", f"{OM}/borradores/{BOR}")] = _ok({"borrador": {"id": BOR, "activo": "ontologia", "titulo": "v2.3",
                                                                               "operaciones": [{}, {}]}, "propuesta": None})
    texto, error = _llamar(srv, "publicacion", accion="preparar", borrador=BOR, experimento=EXP)
    assert not error and "no se ha cambiado nada" in texto and all(r.method == "GET" for r in backend.peticiones)
    codigo = texto.split('confirmar="')[1].split('"')[0]
    backend.respuestas[("POST", f"{OM}/borradores/{BOR}/proponer")] = _ok({"propuesta": {"id": PRS}}, 201)
    backend.respuestas[("POST", f"{OM}/propuestas/{PRS}/validar")] = _ok({"valida": True, "impacto": {"afirmaciones": 12}})
    backend.respuestas[("GET", f"{OM}/propuestas/{PRS}/diferencias")] = _ok({"activo": "ontologia", "elementos": [{"id": f"T{i}"} for i in range(30)]})
    backend.respuestas[("GET", f"{OM}/experimentos/{EXP}/comparacion")] = _ok({"mejoras": ["K1"], "regresiones": []})
    texto, error = _llamar(srv, "publicacion", accion="preparar", borrador=BOR, experimento=EXP, confirmar=codigo)
    assert not error and "PREPARADA (no publicada ni activada)" in texto and "web oficial" in texto and "K1" in texto
    rutas = [(r.method, r.url.path) for r in backend.peticiones]
    assert ("POST", f"{OM}/borradores/{BOR}/proponer") in rutas and ("POST", f"{OM}/propuestas/{PRS}/validar") in rutas
    assert not [p for _, p in rutas if p.endswith(("/publicar", "/aprobar", "/rechazar")) or "/activacion" in p]
    paquete = json.loads((home / "kortex" / "ontologia" / f"preparacion_{PRS}.json").read_text(encoding="utf-8"))
    assert paquete["diferencias"]["total"] == 30 and paquete["resultados"] == {"mejoras": ["K1"], "regresiones": []}
    texto, error = _llamar(srv, "publicacion", accion="publicar", propuesta=PRS)
    assert error                                                                              # no existe esa acción


def test_publicacion_listar_y_estado(srv, backend):
    backend.respuestas[("GET", f"{OM}/propuestas")] = _ok({"elementos": [{"id": PRS, "estado": "VALIDADA"}]})
    texto, _ = _llamar(srv, "publicacion", accion="listar", catalogo="semantica")
    assert dict(backend.ultima.url.params) == {"activo": "semantica", "limite": "50"} and PRS in texto
    backend.respuestas[("GET", f"{OM}/propuestas/{PRS}")] = _ok({"id": PRS, "grupos": []})
    assert PRS in _llamar(srv, "publicacion", accion="estado", propuesta=PRS)[0]


# ---------------------------------------------------------------------- errores del servicio (los permisos los decide el servidor)
@pytest.mark.parametrize("codigo,error,texto", [(403, "NO_AUTORIZADO", "no tiene permiso"), (404, "NO_ENCONTRADO", "No existe"),
                                                (409, "ESTADO_INVALIDO", "Conflicto")])
def test_errores_tipados(srv, backend, codigo, error, texto):
    backend.respuestas[("GET", f"{OM}/experimentos/{EXP}")] = _err(codigo, error, "detalle del servidor")
    t, es_error = _llamar(srv, "laboratorio", accion="estado", experimento=EXP)
    assert es_error and texto in t and error in t and f"t-{codigo}" in t
    backend.respuestas[("GET", f"{OM}/activos")] = _err(codigo, error)
    assert _llamar(srv, "catalogos", accion="activos")[1]


def test_salida_acotada(srv, backend):
    backend.respuestas[("GET", f"{OM}/activos")] = _ok({"grande": "x" * (O.MAX_TEXTO * 2)})
    texto, _ = _llamar(srv, "catalogos", accion="activos")
    assert len(texto) < O.MAX_TEXTO + 300 and "recortada" in texto
