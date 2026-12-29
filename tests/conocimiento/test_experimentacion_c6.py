"""S07 · (1) validación conceptual: con KORTEX_EXPERIMENTACION_CONCEPTUAL=0 (o en el entorno prod sin la variable) laboratorio, análisis
conceptual y experimentos se rechazan con un mensaje claro y SIN tocar la red; lo demás del Ontology Manager sigue funcionando.
(2) Observabilidad C6: un registro por llamada con el diccionario del contrato, sin contenido, y con las tres clases de calidad
separadas (conocimiento recuperado · respuesta de Kortex · respuesta externa no observable)."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from mcp.server.mcpserver.exceptions import ToolError

from mcps.kortex_mcp import server
from mcps.kortex_mcp.conocimiento import c6, ontologia as O

OM = "/kb/v1/ontologia"
K = "/knowledge/v1"
PRS, EXP = "PRS-0123456789ab", "EXP-0123456789ab"


def _llamar(srv, nombre, /, **args):
    try:
        r = asyncio.run(srv.call_tool(nombre, args))
    except ToolError as e:
        return str(e), True
    return "".join(getattr(c, "text", "") for c in r.content), bool(getattr(r, "is_error", False) or getattr(r, "isError", False))


def _ok(cuerpo, codigo=200):
    return httpx.Response(codigo, json=cuerpo, headers={"X-Kortex-Release": "1.0.0"})


@pytest.fixture
def srv(cliente):
    return server.crear_servidor(True, fabrica=lambda: cliente)


def _datos(backend):
    return [r for r in backend.peticiones if not r.url.path.endswith(("/ambitos/nombres", "/knowledge/v1/me"))]


EXPERIMENTALES = [                       # lo que crea o lanza validación conceptual
    ("laboratorio", {"accion": "crear_conjunto", "nombre": "x", "documentos": []}),
    ("laboratorio", {"accion": "crear_experimento", "conjunto": "CONJ-0123456789ab"}),
    ("laboratorio", {"accion": "ejecutar", "experimento": EXP}), ("laboratorio", {"accion": "repetir", "experimento": EXP}),
    ("laboratorio", {"accion": "proponer_esperados_ia", "conjunto": "CONJ-0123456789ab"}),
    ("laboratorio", {"accion": "revisar_esperados", "conjunto": "CONJ-0123456789ab", "version": 1}),
    ("laboratorio", {"accion": "definir_esperados", "conjunto": "CONJ-0123456789ab", "esperados": {}}),
]
# con el corte siguen disponibles (igual que en el servidor, S06): lo ya registrado, KPIs, cancelar y limpiar, análisis conceptual
PERMITIDAS = [
    ("laboratorio", {"accion": "conjuntos"}, "GET", f"{OM}/conjuntos"), ("laboratorio", {"accion": "kpis"}, "GET", f"{OM}/kpis/catalogo"),
    ("laboratorio", {"accion": "experimentos"}, "GET", f"{OM}/experimentos"),
    ("laboratorio", {"accion": "estado", "experimento": EXP}, "GET", f"{OM}/experimentos/{EXP}"),
    ("laboratorio", {"accion": "resultados", "experimento": EXP}, "GET", f"{OM}/experimentos/{EXP}/resultados"),
    ("laboratorio", {"accion": "comparar", "experimento": EXP}, "GET", f"{OM}/experimentos/{EXP}/comparacion"),
    ("propuestas", {"accion": "analisis"}, "GET", f"{OM}/analisis"),
    ("publicacion", {"accion": "estado", "propuesta": PRS}, "GET", f"{OM}/propuestas/{PRS}"),
]


# ---------------------------------------------------------------------- validación conceptual
@pytest.mark.parametrize("herramienta,args", EXPERIMENTALES)
def test_experimentacion_apagada_rechaza_sin_red(srv, backend, monkeypatch, herramienta, args):
    monkeypatch.setenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", "0")
    texto, error = _llamar(srv, herramienta, **args)
    assert error and "EXPERIMENTACION_DESACTIVADA" in texto and "solo se usa en DEV" in texto
    assert "No se ha hecho nada" in texto and not backend.peticiones


@pytest.mark.parametrize("herramienta,args,metodo,ruta", PERMITIDAS)
def test_con_el_corte_siguen_disponibles_las_lecturas_y_el_analisis(srv, backend, monkeypatch, herramienta, args, metodo, ruta):
    monkeypatch.setenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", "0")
    backend.respuestas[(metodo, ruta)] = _ok({"elementos": [], "experimento": {}, "conjuntos": []})
    texto, error = _llamar(srv, herramienta, **args)
    assert not error and "EXPERIMENTACION_DESACTIVADA" not in texto, texto
    assert any(r.url.path == ruta for r in backend.peticiones)


def test_el_servidor_dice_que_esta_apagada_aunque_el_cliente_crea_que_no(srv, backend, monkeypatch):
    monkeypatch.setenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", "1")
    backend.respuestas[("GET", f"{OM}/validacion-conceptual")] = _ok({
        "formato": "kortex-validacion-conceptual-estado/1", "experimentacion": False, "entorno": "prod", "origen": "entorno"})
    texto, error = _llamar(srv, "laboratorio", accion="ejecutar", experimento=EXP)
    assert error and "EXPERIMENTACION_DESACTIVADA" in texto and "el servidor la tiene desactivada" in texto and "prod" in texto
    assert all(r.method == "GET" for r in backend.peticiones)                              # nada de escritura


def test_estado_del_servidor_en_cache_y_fallo_abierto(srv, cliente, backend, monkeypatch):
    monkeypatch.delenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", raising=False)
    backend.respuestas[("GET", f"{OM}/validacion-conceptual")] = _ok({"experimentacion": True, "entorno": "dev"})
    backend.respuestas[("POST", f"{OM}/experimentos/{EXP}/ejecutar")] = _ok({"experimento": {"estado": "EN_COLA"}}, 202)
    for _ in range(2):
        assert not _llamar(srv, "laboratorio", accion="ejecutar", experimento=EXP)[1]
    assert len([r for r in backend.peticiones if r.url.path.endswith("/validacion-conceptual")]) == 1       # caché
    # sin permiso o sin la ruta: no se bloquea desde el cliente; decide el servidor al escribir
    backend.peticiones.clear()
    backend.respuestas[("GET", f"{OM}/validacion-conceptual")] = httpx.Response(403, json={"error": "NO_AUTORIZADO", "mensaje": "x", "trace_id": "t"})
    from mcps.kortex_mcp import server as _s
    srv2 = _s.crear_servidor(True, fabrica=lambda: cliente)
    assert not _llamar(srv2, "laboratorio", accion="ejecutar", experimento=EXP)[1]


def test_textos_con_validacion_conceptual(srv):
    lab = next(t for t in asyncio.run(srv.list_tools()) if t.name == "laboratorio")
    assert lab.description.startswith("Validación conceptual") and "laboratorio" in lab.description.lower()
    assert "Validación conceptual" in O.INSTRUCCIONES and O.HERRAMIENTAS.count("laboratorio") == 1      # mismo nombre: sin alias ni duplicado


def test_en_prod_sin_variable_se_rechaza_y_con_1_explicito_se_permite(srv, backend, monkeypatch):
    monkeypatch.delenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", raising=False)
    monkeypatch.setattr("mcps.kortex_mcp.conocimiento.config.entorno_nombre", lambda: "prod")
    texto, error = _llamar(srv, "laboratorio", accion="ejecutar", experimento=EXP)
    assert error and "EXPERIMENTACION_DESACTIVADA" in texto and not backend.peticiones
    monkeypatch.setenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", "1")
    backend.respuestas[("POST", f"{OM}/experimentos/{EXP}/ejecutar")] = _ok({"experimento": {"estado": "EN_COLA"}}, 202)
    assert not _llamar(srv, "laboratorio", accion="ejecutar", experimento=EXP)[1]


def test_en_dev_conserva_el_comportamiento_de_r0(srv, backend, monkeypatch):
    monkeypatch.delenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", raising=False)
    monkeypatch.setattr("mcps.kortex_mcp.conocimiento.config.entorno_nombre", lambda: "dev")
    backend.respuestas[("POST", f"{OM}/experimentos/{EXP}/ejecutar")] = _ok({"experimento": {"estado": "EN_COLA"}}, 202)
    assert not _llamar(srv, "laboratorio", accion="ejecutar", experimento=EXP)[1]


def test_funcion_de_decision():
    p = O.experimentacion_permitida
    assert p("dev", {}) and p("", {}) and p(None, {}) and not p("prod", {}) and not p("PROD", {})
    assert not p("dev", {"KORTEX_EXPERIMENTACION_CONCEPTUAL": "0"}) and p("prod", {"KORTEX_EXPERIMENTACION_CONCEPTUAL": "1"})
    assert not p("dev", {"KORTEX_EXPERIMENTACION_CONCEPTUAL": "nunca"})              # lo no reconocido no enciende


def test_las_herramientas_siguen_listadas_con_la_experimentacion_apagada(srv, monkeypatch):
    monkeypatch.setenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", "0")
    assert set(O.HERRAMIENTAS) <= {t.name for t in asyncio.run(srv.list_tools())}


# ---------------------------------------------------------------------- C6 (kortex-obs/1 de S04: esquema cerrado)
ESQUEMA = json.loads((Path(__file__).resolve().parents[1] / "datos" / "c6-v1.schema.json").read_text(encoding="utf-8"))


def _valido(r: dict):
    import jsonschema
    jsonschema.Draft202012Validator(ESQUEMA).validate(r)


def _registros(home):
    f = home / "kortex" / "observabilidad" / "mcp-c6.jsonl"
    return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []


def test_c6_apagado_no_escribe_nada(srv, backend, home, monkeypatch):
    monkeypatch.delenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", raising=False)
    backend.respuestas[("POST", f"{K}/consulta")] = _ok({"respuesta": {"texto": "x"}, "contexto": {"afirmaciones": []}})
    assert not _llamar(srv, "consultar", pregunta="algo")[1]
    assert not (home / "kortex" / "observabilidad").exists()


def test_c6_registro_valido_contra_el_esquema_de_s04_y_sin_contenido(srv, backend, home, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", "1")
    backend.respuestas[("POST", f"{K}/consulta")] = _ok({"respuesta": {"texto": "SECRETO-DE-NEGOCIO [doc_1 s-0001]"}, "contexto": {"afirmaciones": []}})
    assert not _llamar(srv, "consultar", pregunta="¿Cuál es la clave SECRETA de la integración?")[1]
    (r,) = _registros(home)
    _valido(r)
    assert r["formato"] == "kortex-obs/1" and r["etapa"] == "RESPUESTA_MCP" and r["canal"] == "MCP" and r["tipo_consulta"] == "CONSULTAR"
    assert r["resultado"] == "OK" and r["tipo_evaluacion"] == "determinista" and r["muestra"] == "TELEMETRIA" and r["duracion_ms"] >= 0
    assert r["trace_id"] == backend.peticiones[-1].headers["X-Trace-Id"]            # se une con el registro del servidor
    assert r["causa"] == {"grado": "no_determinada", "clase": "NO_DETERMINADA"} and r["evidencias_ref"] == []
    # lo que el MCP no puede conocer queda sin rellenar (y llamadas_modelo ausente: no se afirma «0 llamadas»)
    for campo in ("contrato", "equipo", "doc_id", "carga_id", "ontologia", "semantica", "kb_version", "tokens_in", "tokens_out", "coste_usd"):
        assert r[campo] is None, campo
    assert "llamadas_modelo" not in r
    crudo = (home / "kortex" / "observabilidad" / "mcp-c6.jsonl").read_text(encoding="utf-8")
    assert "SECRET" not in crudo and "clave" not in crudo.lower() and "integraci" not in crudo.lower()


def test_c6_tres_clases_separadas(srv, backend, home, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", "1")
    backend.respuestas[("GET", f"{K}/documentos/doc_abc123/segmentos")] = _ok({"segmentos": [{"id": "s-0001", "texto": "literal"}]})
    backend.respuestas[("GET", f"{K}/dudas")] = _ok({"dudas": []})
    backend.respuestas[("POST", f"{K}/consulta")] = _ok({"respuesta": {"texto": "", "abstencion": True, "motivo_abstencion": "SIN_COBERTURA"}})
    _llamar(srv, "ver_evidencia", documento="doc_abc123")
    _llamar(srv, "dudas")                                    # gestión: ni conocimiento recuperado ni respuesta: no emite
    _llamar(srv, "consultar", pregunta="algo")
    regs = _registros(home)
    assert [(r["etapa"], r["tipo_consulta"], r["resultado"]) for r in regs] == [
        ("RECUPERACION", "VER_EVIDENCIA", "OK"), ("RESPUESTA_MCP", "CONSULTAR", "ABSTENCION")]
    for r in regs:
        _valido(r)
    assert c6.clase_calidad("ver_evidencia") == "CONOCIMIENTO_RECUPERADO" and c6.clase_calidad("consultar") == "RESPUESTA_KORTEX"
    assert c6.clase_calidad("dudas") == "NO_APLICA"
    # la respuesta externa no se registra ni se atribuye: ninguna herramienta la produce
    assert "RESPUESTA_EXTERNA_NO_OBSERVABLE" in c6.CLASES_CALIDAD
    assert all(c6.clase_calidad(h) != "RESPUESTA_EXTERNA_NO_OBSERVABLE" for h in list(c6.SERVICIO) + ["dudas", "x"])
    assert "EXTERNA" not in json.dumps(regs)


def test_c6_error_con_codigo_estable_y_sin_texto_del_error(srv, backend, home, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", "1")
    backend.respuestas[("GET", f"{K}/documentos/doc_abc123/segmentos")] = httpx.Response(
        403, json={"error": "NO_AUTORIZADO", "mensaje": "texto interno", "trace_id": "t"})
    backend.respuestas[("GET", f"{K}/documentos/doc_otro123/segmentos")] = httpx.Response(
        503, json={"error": "NO_DISPONIBLE", "mensaje": "otro texto", "trace_id": "t"})
    assert _llamar(srv, "ver_evidencia", documento="doc_abc123")[1] and _llamar(srv, "ver_evidencia", documento="doc_otro123")[1]
    a, b = _registros(home)
    for r in (a, b):
        _valido(r)
        assert r["resultado"] == "ERROR" and "texto" not in json.dumps(r)
    assert a["error_tipo"] == "NO_AUTORIZADO" and a["causa"] == {"grado": "no_determinada", "clase": "NO_DETERMINADA"}
    assert b["causa"] == {"grado": "probable", "clase": "FALLO_TECNICO"}                 # un fallo técnico del servicio es «probable»


def test_c6_la_accion_forma_parte_del_tipo_pero_no_los_argumentos(cliente, backend, home, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", "1")
    monkeypatch.setenv("KORTEX_FEATURE_MCP_CONOCIMIENTO", "1")
    backend.respuestas[("GET", "/kb/v1/entidades")] = _ok({"elementos": []})
    s = server.crear_servidor(True, fabrica=lambda: cliente)
    _llamar(s, "conocimiento", accion="entidades", texto="SECRETO")
    (r,) = _registros(home)
    _valido(r)
    assert r["etapa"] == "RECUPERACION" and r["tipo_consulta"] == "CONOCIMIENTO_ENTIDADES" and "SECRETO" not in json.dumps(r)


def test_c6_una_averia_del_registro_no_rompe_la_herramienta(srv, backend, home, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", "1")
    (home / "kortex").mkdir(parents=True, exist_ok=True)
    (home / "kortex" / "observabilidad").write_text("soy un fichero, no una carpeta", encoding="utf-8")
    backend.respuestas[("POST", f"{K}/consulta")] = _ok({"respuesta": {"texto": "x"}, "contexto": {"afirmaciones": []}})
    assert not _llamar(srv, "consultar", pregunta="algo")[1]


def test_c6_rotacion(tmp_path):
    esc = c6.Escritor(lambda: tmp_path)
    reg = c6.registro("consultar", "OK", 1.0)
    d = tmp_path / "observabilidad"
    d.mkdir()
    (d / "mcp-c6.jsonl").write_bytes(b"x" * c6.MAX_BYTES)
    esc.escribir(reg)
    assert (d / "mcp-c6.jsonl.1").stat().st_size == c6.MAX_BYTES and json.loads((d / "mcp-c6.jsonl").read_text()) == reg


def test_c6_data_plane_tambien_se_mide(home, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", "1")
    monkeypatch.setenv("KORTEX_API_KEY", "kx_live_x_y")
    srv = server.crear_servidor(True)
    _llamar(srv, "retrieve", query="algo")            # sin red real: falla, y se registra como ERROR de recuperación
    regs = _registros(home)
    assert regs and regs[0]["tipo_consulta"] == "RETRIEVE" and regs[0]["etapa"] == "RECUPERACION" and regs[0]["resultado"] == "ERROR"
    _valido(regs[0])


@pytest.mark.parametrize("texto,esperado", [("Kortex no responde a esta pregunta: x", "ABSTENCION"),
                                            ("NO_DISPONIBLE_EN_SERVICIO_OFICIAL: …", "OMITIDO"),
                                            ("La acción «x» de «kqe» no está activada en este equipo (…)", "OMITIDO"),
                                            ("Previsualización (no se ha enviado nada)", "OMITIDO"), ("respuesta normal", "OK")])
def test_c6_resultado_de_lo_devuelto(texto, esperado):
    assert c6.resultado_de(texto) == esperado and esperado in c6.RESULTADOS


# ---------------------------------------------------------------------- canal para la muestra de evaluación (S04) y /me aditivo
def test_el_canal_solo_viaja_con_su_interruptor_y_solo_el_nombre(srv, cliente, backend, monkeypatch):
    backend.respuestas[("POST", f"{K}/consulta")] = _ok({"respuesta": {"texto": "x"}, "contexto": {"afirmaciones": []}})
    monkeypatch.delenv("KORTEX_FEATURE_MCP_EVALUACION_CONSULTAS", raising=False)
    _llamar(srv, "consultar", pregunta="algo privado")
    assert "x-kortex-canal" not in backend.peticiones[-1].headers
    monkeypatch.setenv("KORTEX_FEATURE_MCP_EVALUACION_CONSULTAS", "1")
    srv2 = server.crear_servidor(True, fabrica=lambda: cliente)
    _llamar(srv2, "consultar", pregunta="algo privado")
    req = [r for r in backend.peticiones if r.url.path.endswith("/consulta")][-1]
    assert req.headers["x-kortex-canal"] == "MCP" and json.loads(req.content) == {"pregunta": "algo privado", "alcance": {"modo": "MULTIAMBITO"}}
    backend.respuestas[("GET", f"{K}/dudas")] = _ok({"dudas": []})
    _llamar(srv2, "dudas")
    assert "x-kortex-canal" not in backend.peticiones[-1].headers                      # solo en la consulta


def test_me_con_campos_nuevos_se_tolera(srv, backend):
    backend.respuestas[("GET", f"{K}/me")] = _ok({"usuario": "s", "ambitos": [], "capacidades": {"consultar": True, "centro_calidad": True},
                                                  "campo_futuro": {"x": 1}})
    texto, error = _llamar(srv, "perfil")
    assert not error and "centro calidad" in texto
