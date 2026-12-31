"""S07 · la línea instalada (versión puente) ofrece lo mismo que el cliente oficial (kb.py, c6.py y el bloqueo de la validación
conceptual son los MISMOS módulos), con los interruptores de la configuración FIRMADA (`funciones` de distribucion.json) o de la
variable de entorno, apagados por defecto; sin red."""
from __future__ import annotations

import asyncio
import json

import pytest
from conftest import API, RAIZ, distribucion_json

from test_ontologia_puente import Resp, _servidor

from kortex_mcp import distribucion
from kortex_mcp.oficial import c6, kb

KB = API + "/kb/v1"
OM = KB + "/ontologia"
AMB = "c1:eq1"
PRS = "PRS-0123456789ab"
FLAGS = ["KORTEX_FEATURE_" + n for n in kb.INTERRUPTORES] + ["KORTEX_EXPERIMENTACION_CONCEPTUAL"]


@pytest.fixture(autouse=True)
def _sin_interruptores(monkeypatch):
    for v in FLAGS:
        monkeypatch.delenv(v, raising=False)


def _igual(nombre_oficial: str, nombre_puente: str):
    a = (RAIZ / "mcps" / "kortex_mcp" / "conocimiento" / nombre_oficial).read_bytes().replace(b"\r\n", b"\n")
    b = (RAIZ / "continuidad" / "mcp" / "kortex_mcp" / "oficial" / nombre_puente).read_bytes().replace(b"\r\n", b"\n")
    return a == b


def test_los_modulos_comunes_son_identicos():
    for f in ("kb.py", "c6.py", "ontologia.py", "administracion.py"):
        assert _igual(f, f), f"{f} debe ser idéntico en mcps/…/conocimiento y continuidad/…/oficial"


def _nombres(instalacion, monkeypatch=None):
    from kortex_mcp import servidor
    return {t.name for t in asyncio.run(servidor.crear("consulta", fabrica=lambda: object()).list_tools())}


def test_apagado_por_defecto_la_lista_no_cambia(instalacion):
    n = _nombres(instalacion)
    assert not n & set(kb.HERRAMIENTAS) and {"quien_soy", "consultar", "catalogos", "laboratorio"} <= n


def test_la_administracion_funcional_nace_apagada_y_la_enciende_la_configuracion_firmada(instalacion, claves, monkeypatch):
    from kortex_mcp.oficial import administracion
    assert not _nombres(instalacion) & set(administracion.HERRAMIENTAS)
    monkeypatch.setenv("KORTEX_FEATURE_MCP_ADMIN_ONTOLOGIA", "1")
    assert _nombres(instalacion) & set(administracion.HERRAMIENTAS) == {"ontologia_admin"}
    monkeypatch.delenv("KORTEX_FEATURE_MCP_ADMIN_ONTOLOGIA")
    d = distribucion_json(claves, funciones=["MCP_ADMIN_DOCUMENTOS"])
    instalacion.dist.write_text(json.dumps(d), encoding="utf-8")
    distribucion.olvidar()
    assert _nombres(instalacion) & set(administracion.HERRAMIENTAS) == {"cargas"}


def test_la_configuracion_firmada_enciende_interruptores(instalacion, claves):
    d = distribucion_json(claves, funciones=["MCP_CONOCIMIENTO", "MCP_CALIDAD"])
    instalacion.dist.write_text(json.dumps(d), encoding="utf-8")
    distribucion.olvidar()
    assert _nombres(instalacion) & set(kb.HERRAMIENTAS) == {"conocimiento", "kqe", "calidad"}


def test_funciones_mal_formadas_hacen_la_instalacion_incompleta(instalacion, claves):
    for malo in (["mcp_calidad"], "MCP_CALIDAD", [3], ["X"]):
        instalacion.dist.write_text(json.dumps(distribucion_json(claves, funciones=malo)), encoding="utf-8")
        distribucion.olvidar()
        with pytest.raises(distribucion.Invalida, match="funciones"):
            distribucion.cargar()


def test_sin_funciones_el_campo_es_opcional(instalacion):
    assert distribucion.cargar().funciones == frozenset()


def test_conocimiento_kqe_y_calidad_por_la_puente(instalacion, claves, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_CONOCIMIENTO", "1")
    monkeypatch.setenv("KORTEX_FEATURE_MCP_CALIDAD", "1")
    llamar, http = _servidor(instalacion, {
        ("GET", KB + "/entidades"): Resp(200, {"elementos": [{"id": "EN-0123456789ab", "nombre": "Sistema A"}]}),
        ("GET", KB + "/kqe/estado"): Resp(403, {"error": "NO_AUTORIZADO", "mensaje": "falta rol curador", "trace_id": "t-403"}),
        ("GET", KB + "/calidad"): Resp(200, {"ambito": AMB, "estado": "SIN_VERIFICACION"}),
        ("GET", API + "/knowledge/v1/documentos/doc_abc123/versiones"): Resp(200, {"versiones": [{"version_id": "v1"}]}),
    })
    texto, error = llamar("conocimiento", accion="entidades", ambito=AMB, texto="sist")
    assert not error and "Sistema A" in texto
    metodo, url, kw = [p for p in http.peticiones if p[1] == KB + "/entidades"][-1]
    assert metodo == "GET" and kw["params"] == {"ambito": AMB, "q": "sist", "limite": 50} and kw["allow_redirects"] is False
    texto, error = llamar("kqe", accion="estado", ambito=AMB)
    assert error and "no tiene permiso" in texto
    texto, error = llamar("calidad", accion="diagnostico", ambito=AMB)
    assert not error and "SIN_VERIFICACION" in texto and "asistente externo" in texto
    texto, error = llamar("conocimiento", accion="versiones_documento", documento="doc_abc123")
    assert not error and "v1" in texto
    texto, error = llamar("kqe", accion="decisiones", ambito=AMB)               # su interruptor sigue apagado
    assert not error and "no está activada" in texto


def test_see_sin_reanalisis_por_la_puente(instalacion, monkeypatch):
    monkeypatch.setenv("KORTEX_FEATURE_MCP_SEE", "1")
    llamar, http = _servidor(instalacion, {})
    texto, error = llamar("see", accion="reanalisis", propuesta=PRS, ambito=AMB)
    assert error and not [p for p in http.peticiones if not p[1].endswith(("/ambitos/nombres", "/me"))]


@pytest.mark.parametrize("herramienta,args", [("laboratorio", {"accion": "ejecutar", "experimento": "EXP-0123456789ab"}),
                                              ("laboratorio", {"accion": "crear_experimento", "conjunto": "CONJ-0123456789ab"}),
                                              ("laboratorio", {"accion": "repetir", "experimento": "EXP-0123456789ab"})])
def test_experimentacion_apagada_por_la_puente(instalacion, monkeypatch, herramienta, args):
    monkeypatch.setenv("KORTEX_EXPERIMENTACION_CONCEPTUAL", "0")
    llamar, http = _servidor(instalacion, {})
    texto, error = llamar(herramienta, **args)
    assert error and "EXPERIMENTACION_DESACTIVADA" in texto and not http.peticiones


def test_el_entorno_prod_de_la_distribucion_firmada_bloquea_la_experimentacion(instalacion, claves):
    instalacion.dist.write_text(json.dumps(distribucion_json(claves, entorno="prod")), encoding="utf-8")
    distribucion.olvidar()
    llamar, http = _servidor(instalacion, {})
    texto, error = llamar("laboratorio", accion="ejecutar", experimento="EXP-0123456789ab")
    assert error and "EXPERIMENTACION_DESACTIVADA" in texto and not http.peticiones
    instalacion.dist.write_text(json.dumps(distribucion_json(claves, entorno="dev")), encoding="utf-8")
    distribucion.olvidar()
    llamar, http = _servidor(instalacion, {("POST", OM + "/experimentos/EXP-0123456789ab/ejecutar"): Resp(202, {"experimento": {}})})
    assert not llamar("laboratorio", accion="ejecutar", experimento="EXP-0123456789ab")[1]


def test_c6_por_la_puente(instalacion, monkeypatch):
    import jsonschema
    esquema = json.loads((RAIZ / "tests" / "datos" / "c6-v1.schema.json").read_text(encoding="utf-8"))
    monkeypatch.setenv("KORTEX_FEATURE_MCP_OBSERVABILIDAD", "1")
    llamar, http = _servidor(instalacion, {("POST", API + "/knowledge/v1/consulta"): Resp(200, {"respuesta": {"texto": "DATO-PRIVADO"}}),
                                           ("GET", API + "/knowledge/v1/dudas"): Resp(200, {"dudas": []})})
    assert not llamar("consultar", pregunta="pregunta privada")[1]
    assert not llamar("dudas")[1]                                  # gestión: no emite
    f = instalacion.kortex / "observabilidad" / "mcp-c6.jsonl"
    (r,) = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
    jsonschema.Draft202012Validator(esquema).validate(r)
    assert r["motor"] == "kortex-mcp-instalado" and r["etapa"] == "RESPUESTA_MCP" and r["canal"] == "MCP" and r["entorno"] == "prueba"
    assert r["tipo_consulta"] == "CONSULTAR" and r["trace_id"] == [p for p in http.peticiones if p[1].endswith("/consulta")][-1][2]["headers"]["X-Trace-Id"]
    texto = f.read_text(encoding="utf-8")
    assert "PRIVADO" not in texto.upper().replace("PRIVADA", "") and "pregunta" not in texto
