"""Las herramientas MCP de conocimiento, llamadas por el protocolo del SDK, contra un backend simulado (sin red)."""
from __future__ import annotations

import asyncio
import json
import logging
import time

import httpx
import pytest
from conftest import jwt

from mcp.server.mcpserver.exceptions import ToolError

from mcps.kortex_mcp import server
from mcps.kortex_mcp.conocimiento import herramientas as H
from mcps.kortex_mcp.conocimiento.cliente import Cliente, IDENTIDAD

OFICIALES = {"list_collections", "retrieve", "estado_sesion"}
CONOCIMIENTO = {"perfil", "consultar", "ver_evidencia", "estructura", "dudas", "responder_duda", "estado_documentos", "estado_cargas",
                "catalogos", "biblioteca", "propuestas", "laboratorio", "publicacion"}

CONSULTA_V1 = {
    "consulta": "¿Quién aprueba el cierre?", "lector": "sub-prueba", "version_kb": 7,
    "contexto": {"entidades": [], "afirmaciones": [
        {"afirmacion": "A1", "frase": "El jefe de turno aprueba el cierre", "estado_epistemico": "EXPLICITO", "servicio": "VIGENTE",
         "citas": [{"documento": "DOC-0001", "doc_corpus": "Manual-Cierre", "segmento": "s-0003",
                    "literal": "El cierre lo aprueba el jefe de turno."}]}]},
    "respuesta": {"texto": "Lo aprueba el jefe de turno [Manual-Cierre s-0003].", "abstencion": False, "motivo_abstencion": None,
                  "marcas_verificador": []},
}


def _nombres(srv):
    return {t.name for t in asyncio.run(srv.list_tools())}


def _llamar(srv, nombre, args=None):
    """(texto, es_error). call_tool lanza ToolError (el despachador del protocolo lo convierte en isError=True)."""
    try:
        r = asyncio.run(srv.call_tool(nombre, args or {}))
    except ToolError as e:
        return str(e), True
    return "".join(getattr(c, "text", "") for c in r.content), bool(getattr(r, "is_error", False) or getattr(r, "isError", False))


@pytest.fixture
def srv(cliente):
    return server.crear_servidor(True, fabrica=lambda: cliente)


def test_registro_con_y_sin_configuracion(home, sin_config):
    assert _nombres(server.crear_servidor(False)) == OFICIALES
    assert _nombres(server.crear_servidor(True)) == OFICIALES | CONOCIMIENTO


def test_configuracion_detectada_sin_red(home):
    assert _nombres(server.crear_servidor()) == OFICIALES | CONOCIMIENTO


def test_ninguna_herramienta_acepta_identidad(home):
    for t in asyncio.run(server.crear_servidor(True).list_tools()):
        props = set((t.input_schema or {}).get("properties", {}) if hasattr(t, "input_schema") else t.inputSchema.get("properties", {}))
        assert not props & IDENTIDAD, t.name
        assert "token" not in " ".join(props).lower()


def test_consultar_devuelve_respuesta_y_citas(srv, backend):
    backend.respuestas[("POST", "/knowledge/v1/consulta")] = httpx.Response(200, json=CONSULTA_V1)
    texto, error = _llamar(srv, "consultar", {"pregunta": "¿Quién aprueba el cierre?"})
    assert not error
    assert "jefe de turno [Manual-Cierre s-0003]" in texto
    assert "[Manual-Cierre s-0003] «El cierre lo aprueba el jefe de turno.»" in texto
    assert json.loads(backend.ultima.content) == {"pregunta": "¿Quién aprueba el cierre?", "alcance": {"modo": "MULTIAMBITO"}}


def test_consultar_con_alcance_d11_y_ambito_efectivo_en_la_respuesta(srv, backend):
    r = {**CONSULTA_V1, "alcance": {"version": "d11-alcance/1", "modo": "AMBITOS", "solicitado": ["c1:e1", "c9:e9"], "agente": None,
                                    "efectivo": ["c1:e1"], "excluidos": ["c9:e9"]}, "en_actualizacion": ["c1:e2"]}
    backend.respuestas[("POST", "/knowledge/v1/consulta")] = httpx.Response(200, json=r)
    texto, error = _llamar(srv, "consultar", {"pregunta": "x", "alcance": ["c9:e9", "c1:e1"]})
    assert not error
    assert json.loads(backend.ultima.content) == {"pregunta": "x", "alcance": {"modo": "AMBITOS", "ambitos": ["c1:e1", "c9:e9"]}}
    assert "Ámbitos consultados: c1:e1" in texto and "sin permiso o inexistentes: c9:e9" in texto
    assert "en actualización, no consultados: c1:e2" in texto


def test_consultar_alcance_mal_formado_no_toca_la_red(srv, backend):
    _, error = _llamar(srv, "consultar", {"pregunta": "x", "alcance": ["todo"]})
    assert error and backend.peticiones == []


def test_consultar_alcance_requerido_se_explica(srv, backend):
    backend.respuestas[("POST", "/knowledge/v1/consulta")] = httpx.Response(
        400, json={"error": "ALCANCE_REQUERIDO", "mensaje": "indica el ámbito de trabajo"})
    texto, error = _llamar(srv, "consultar", {"pregunta": "x"})
    assert "ALCANCE_REQUERIDO" in texto


def test_consultar_abstencion(srv, backend):
    r = {**CONSULTA_V1, "respuesta": {"texto": "", "abstencion": True, "motivo_abstencion": "SIN_PERMISO"}}
    backend.respuestas[("POST", "/knowledge/v1/consulta")] = httpx.Response(200, json=r)
    texto, _ = _llamar(srv, "consultar", {"pregunta": "x"})
    assert "no responde" in texto and "SIN_PERMISO" in texto and "conocimiento propio" in texto


def test_perfil_evidencia_estructura_dudas_documentos_cargas(srv, backend):
    backend.respuestas.update({
        ("GET", "/knowledge/v1/me"): httpx.Response(200, json={"usuario": "sub-prueba", "nombre": "Ana", "ambitos": [
            {"ambito": "c1:e1", "rol": "lector", "via": "EQUIPO"}], "capacidades": {"consultar": True, "cargar": False},
            "transversal": "deny", "trace_id": "t"}),
        ("GET", "/knowledge/v1/documentos/DOC-0001/segmentos"): httpx.Response(200, json={"documento": "DOC-0001", "segmentos": [
            {"segmento": "s-0003", "ruta_titulos": ["Cierre", "Aprobación"], "literal": "El cierre lo aprueba el jefe de turno."}]}),
        ("GET", "/knowledge/v1/estructuras"): httpx.Response(200, json={"estructuras": [
            {"titulo": "Cierre de aviso", "n_elementos": 2, "elementos": [{"orden": 1, "texto": "Revisar"}, {"orden": 2, "texto": "Cerrar"}]}]}),
        ("GET", "/knowledge/v1/dudas"): httpx.Response(200, json={"elementos": [
            {"duda": "0123abcd", "estado": "ABIERTA", "pregunta": "¿Sigue vigente el anexo B?"}], "siguiente": "c2"}),
        ("GET", "/knowledge/v1/documentos"): httpx.Response(200, json={"elementos": [
            {"documento": "DOC-0001", "nombre": "Manual.docx", "estado": "FALLIDO", "ambito": "c1:e1",
             "errores": [{"codigo": "LECTURA", "recuperable": True}]}], "siguiente": None}),
        ("GET", "/knowledge/v1/cargas/CG-0123456789abcdef"): httpx.Response(200, json={
            "carga": "CG-0123456789abcdef", "ambito": "c1:e1", "tipo": "MASIVA", "estado": "EN_PROCESO", "creada_por": "sub-prueba",
            "creada_en": "2026-12-21T10:00:00Z", "ficheros": {"previstos": 3, "confirmados": 2}}),
    })
    assert "(c1:e1): lector" in _llamar(srv, "perfil")[0]
    assert "Cierre > Aprobación" in _llamar(srv, "ver_evidencia", {"documento": "DOC-0001", "segmento": "s-0003"})[0]
    assert "2. Cerrar" in _llamar(srv, "estructura", {"id": "EST-1"})[0]
    t = _llamar(srv, "dudas")[0]
    assert "anexo B" in t and "cursor=c2" in t
    assert "LECTURA (recuperable)" in _llamar(srv, "estado_documentos", {"estado": "FALLIDO"})[0]
    assert "2/3 confirmados" in _llamar(srv, "estado_cargas", {"carga": "CG-0123456789abcdef"})[0]
    assert all(r.method == "GET" for r in backend.peticiones)


def test_responder_duda_en_dos_pasos_e_idempotente(srv, backend, cliente):
    backend.respuestas[("POST", "/knowledge/v1/dudas/0123abcd/respuesta")] = httpx.Response(
        201, json={"decision": "DEC-1", "duda": "0123abcd", "estado": "REGISTRADA"})
    texto, _ = _llamar(srv, "responder_duda", {"duda": "0123abcd", "opcion": "Sí"})
    assert "no se ha enviado nada" in texto and backend.peticiones == []
    codigo = texto.split('confirmar="')[1].split('"')[0]
    _, error = _llamar(srv, "responder_duda", {"duda": "0123abcd", "opcion": "No", "confirmar": codigo})
    assert error and backend.peticiones == []                     # otro contenido: el código no vale
    texto, error = _llamar(srv, "responder_duda", {"duda": "0123abcd", "opcion": "Sí", "confirmar": codigo})
    assert not error and "DEC-1" in texto
    _llamar(srv, "responder_duda", {"duda": "0123abcd", "opcion": "Sí", "confirmar": codigo})
    a, b = backend.peticiones
    assert a.headers["idempotency-key"] == b.headers["idempotency-key"]
    assert a.headers["idempotency-key"] == H.clave_idempotencia(cliente.sesion.sub(), "0123abcd", {"opcion": "Sí"})
    assert json.loads(a.content) == {"opcion": "Sí"}


def test_errores_llegan_como_texto_sin_secretos(srv, backend, sesion, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    backend.respuestas[("GET", "/knowledge/v1/me")] = httpx.Response(403, json={
        "error": "NO_AUTORIZADO", "mensaje": "sin grants", "trace_id": "tr-abcdef12"})
    texto, error = _llamar(srv, "perfil")
    assert error and "NO_AUTORIZADO" in texto and "tr-abcdef12" in texto
    token = sesion.token()
    salida = capsys.readouterr()
    for t in (texto, caplog.text, salida.out, salida.err):
        assert token not in t and "REFRESCO-SECRETO" not in t


def test_sin_sesion_pide_login_en_la_terminal(home, backend):
    from mcps.kortex_mcp.conocimiento.sesion import Almacen, Sesion
    from conftest import cifrar, descifrar
    srv = server.crear_servidor(True, fabrica=lambda: Cliente(Sesion(almacen=Almacen(cifrar=cifrar, descifrar=descifrar)),
                                                               transporte=backend.transporte))
    texto, error = _llamar(srv, "perfil")
    assert error and "kortex-mcp login" in texto and backend.peticiones == []
    assert "kortex-mcp login" in _llamar(srv, "estado_sesion")[0]


def test_estado_sesion_sin_configuracion(sin_config):
    texto, _ = _llamar(server.crear_servidor(False), "estado_sesion")
    assert "KORTEX_COGNITO_POOL_ID" in texto


def test_herramienta_con_argumento_de_identidad_se_rechaza(srv, backend):
    _, error = _llamar(srv, "consultar", {"pregunta": "x", "usuario": "otro"})
    assert error or backend.peticiones == [] or "usuario" not in backend.ultima.content.decode()
    for r in backend.peticiones:
        assert not set(json.loads(r.content or b"{}")) & IDENTIDAD
