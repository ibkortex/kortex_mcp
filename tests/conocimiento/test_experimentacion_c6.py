"""S07 · (1) validación conceptual: con KORTEX_EXPERIMENTACION_CONCEPTUAL=0 (o en el entorno prod sin la variable) laboratorio, análisis
conceptual y experimentos se rechazan con un mensaje claro y SIN tocar la red; lo demás del Ontology Manager sigue funcionando.
(2) Observabilidad C6: un registro por llamada con el diccionario del contrato, sin contenido, y con las tres clases de calidad
separadas (conocimiento recuperado · respuesta de Kortex · respuesta externa no observable)."""
from __future__ import annotations

import asyncio
import json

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


EXPERIMENTALES = [
    ("laboratorio", {"accion": "conjuntos"}), ("laboratorio", {"accion": "kpis"}),
    ("laboratorio", {"accion": "crear_experimento", "conjunto": "CONJ-0123456789ab"}),
    ("laboratorio", {"accion": "ejecutar", "experimento": EXP}), ("laboratorio", {"accion": "resultados", "experimento": EXP}),
    ("propuestas", {"accion": "analizar", "documentos": ["doc_abc123"], "catalogos": ["ontologia"], "limite_usd": 1}),
    ("propuestas", {"accion": "analisis"}), ("propuestas", {"accion": "cancelar_analisis", "analisis": "AN-0123456789abcdef"}),
    ("publicacion", {"accion": "preparar", "propuesta": PRS, "experimento": EXP}),
]


# ---------------------------------------------------------------------- validación conceptual
@pytest.mark.parametrize("herramienta,args", EXPERIMENTALES)
def test_experimentacion_apagada_rechaza_sin_red(srv, backend, monkeypatch, herramienta, args):
    monkeypatch.setenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", "0")
    texto, error = _llamar(srv, herramienta, **args)
    assert error and "EXPERIMENTACION_DESACTIVADA" in texto and "solo se usa en DEV" in texto
    assert "No se ha hecho nada" in texto and not backend.peticiones


def test_lo_que_no_es_experimentacion_sigue_funcionando_con_ella_apagada(srv, backend, monkeypatch):
    monkeypatch.setenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", "0")
    backend.respuestas[("GET", f"{OM}/activos")] = _ok({"publicada": {"ontologia": {"version": "2.2.0"}}})
    assert not _llamar(srv, "catalogos", accion="activos")[1]
    backend.respuestas[("GET", f"{OM}/propuestas-conceptuales")] = _ok({"elementos": []})
    assert not _llamar(srv, "propuestas", accion="listar")[1]
    backend.respuestas[("GET", f"{OM}/propuestas/{PRS}")] = _ok({"id": PRS})
    assert not _llamar(srv, "publicacion", accion="estado", propuesta=PRS)[1]
    backend.respuestas[("GET", f"{OM}/biblioteca/documentos")] = _ok({"elementos": []})
    assert not _llamar(srv, "biblioteca", accion="buscar")[1]


def test_en_prod_sin_variable_se_rechaza_y_con_1_explicito_se_permite(srv, backend, monkeypatch):
    monkeypatch.delenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", raising=False)
    monkeypatch.setattr("mcps.kortex_mcp.conocimiento.config.entorno_nombre", lambda: "prod")
    texto, error = _llamar(srv, "laboratorio", accion="conjuntos")
    assert error and "EXPERIMENTACION_DESACTIVADA" in texto and not backend.peticiones
    monkeypatch.setenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", "1")
    backend.respuestas[("GET", f"{OM}/conjuntos")] = _ok({"elementos": []})
    assert not _llamar(srv, "laboratorio", accion="conjuntos")[1]


def test_en_dev_conserva_el_comportamiento_de_r0(srv, backend, monkeypatch):
    monkeypatch.delenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", raising=False)
    monkeypatch.setattr("mcps.kortex_mcp.conocimiento.config.entorno_nombre", lambda: "dev")
    backend.respuestas[("GET", f"{OM}/conjuntos")] = _ok({"elementos": []})
    assert not _llamar(srv, "laboratorio", accion="conjuntos")[1]


def test_funcion_de_decision():
    p = O.experimentacion_permitida
    assert p("dev", {}) and p("", {}) and p(None, {}) and not p("prod", {}) and not p("PROD", {})
    assert not p("dev", {"KORTEX_EXPERIMENTACION_CONCEPTUAL": "0"}) and p("prod", {"KORTEX_EXPERIMENTACION_CONCEPTUAL": "1"})
    assert not p("dev", {"KORTEX_EXPERIMENTACION_CONCEPTUAL": "nunca"})              # lo no reconocido no enciende


def test_las_herramientas_siguen_listadas_con_la_experimentacion_apagada(srv, monkeypatch):
    monkeypatch.setenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", "0")
    assert set(O.HERRAMIENTAS) <= {t.name for t in asyncio.run(srv.list_tools())}


# ---------------------------------------------------------------------- C6
def _registros(home):
    f = home / "kortex" / "observabilidad" / "mcp-c6.jsonl"
    return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []


def test_c6_apagado_no_escribe_nada(srv, backend, home, monkeypatch):
    monkeypatch.delenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", raising=False)
    backend.respuestas[("GET", f"{K}/me")] = _ok({"usuario": "sub-prueba", "ambitos": []})
    assert not _llamar(srv, "perfil")[1]
    assert not (home / "kortex" / "observabilidad").exists()


def test_c6_registro_por_llamada_con_el_diccionario_completo(srv, backend, home, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", "1")
    backend.respuestas[("POST", f"{K}/consulta")] = _ok({"respuesta": {"texto": "SECRETO-DE-NEGOCIO [doc_1 s-0001]"}, "contexto": {"afirmaciones": []}})
    assert not _llamar(srv, "consultar", pregunta="¿Cuál es la clave SECRETA de la integración?")[1]
    (r,) = _registros(home)
    assert set(c6.CAMPOS) <= set(r) and r["esquema"] == "kortex-c6/1"
    assert r["etapa"] == "RESPUESTA_MCP" and r["clase_calidad"] == "RESPUESTA_KORTEX" and r["respuesta_externa"] == "NO_OBSERVABLE"
    assert r["resultado"] == "OK" and r["tipo_evaluacion"] == "determinista" and r["duracion_ms"] >= 0
    assert r["trace_id"] == backend.peticiones[-1].headers["X-Trace-Id"]            # se une con el registro del servidor
    # lo que el MCP no puede conocer queda sin rellenar
    for campo in ("contrato", "equipo", "doc_id", "carga_id", "kb_version", "llamadas_modelo", "tokens_in", "tokens_out", "coste_usd"):
        assert r[campo] is None, campo
    # nada de contenido: ni la pregunta ni la respuesta
    crudo = (home / "kortex" / "observabilidad" / "mcp-c6.jsonl").read_text(encoding="utf-8")
    assert "SECRET" not in crudo and "clave" not in crudo.lower().replace("claves", "")


def test_c6_tres_clases_separadas(srv, backend, home, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", "1")
    backend.respuestas[("GET", f"{K}/documentos/doc_abc123/segmentos")] = _ok({"segmentos": [{"id": "s-0001", "texto": "literal"}]})
    backend.respuestas[("GET", f"{K}/dudas")] = _ok({"dudas": []})
    backend.respuestas[("POST", f"{K}/consulta")] = _ok({"respuesta": {"texto": "", "abstencion": True, "motivo_abstencion": "SIN_COBERTURA"}})
    _llamar(srv, "ver_evidencia", documento="doc_abc123")
    _llamar(srv, "dudas")
    _llamar(srv, "consultar", pregunta="algo")
    por = {r["herramienta"]: r for r in _registros(home)}
    assert por["ver_evidencia"]["clase_calidad"] == "CONOCIMIENTO_RECUPERADO" and por["ver_evidencia"]["etapa"] == "RECUPERACION"
    assert por["dudas"]["clase_calidad"] == "NO_APLICA"
    assert por["consultar"]["clase_calidad"] == "RESPUESTA_KORTEX" and por["consultar"]["resultado"] == "ABSTENCION"
    assert all(r["respuesta_externa"] == "NO_OBSERVABLE" for r in por.values())
    assert "RESPUESTA_EXTERNA_NO_OBSERVABLE" in c6.CLASES_CALIDAD
    assert not any(r["clase_calidad"] == "RESPUESTA_EXTERNA_NO_OBSERVABLE" for r in por.values())   # nunca se atribuye una


def test_c6_error_con_causa_y_sin_texto_del_error(srv, backend, home, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", "1")
    backend.respuestas[("GET", f"{K}/dudas")] = httpx.Response(403, json={"error": "NO_AUTORIZADO", "mensaje": "texto interno", "trace_id": "t"})
    assert _llamar(srv, "dudas")[1]
    (r,) = _registros(home)
    assert r["resultado"] == "ERROR" and r["error_tipo"] == "ErrorKortex" and r["causa"] == "acreditada"
    assert "texto interno" not in json.dumps(r)


def test_c6_la_accion_se_registra_pero_no_los_argumentos(srv, backend, home, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", "1")
    backend.respuestas[("GET", f"{OM}/activos")] = _ok({"publicada": {}})
    _llamar(srv, "catalogos", accion="activos")
    (r,) = _registros(home)
    assert r["herramienta"] == "catalogos" and r["accion"] == "activos"


def test_c6_una_averia_del_registro_no_rompe_la_herramienta(srv, backend, home, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", "1")
    (home / "kortex").mkdir(parents=True, exist_ok=True)
    (home / "kortex" / "observabilidad").write_text("soy un fichero, no una carpeta", encoding="utf-8")
    backend.respuestas[("GET", f"{K}/dudas")] = _ok({"dudas": []})
    assert not _llamar(srv, "dudas")[1]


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
    assert regs and regs[0]["herramienta"] == "retrieve" and regs[0]["clase_calidad"] == "CONOCIMIENTO_RECUPERADO"
    assert regs[0]["etapa"] == "RECUPERACION"
