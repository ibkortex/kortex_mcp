"""Cliente de knowledge-api/1 contra un backend simulado (sin red)."""
from __future__ import annotations

import json
import re

import httpx
import pytest

from mcps.kortex_mcp.conocimiento import cliente as C
from mcps.kortex_mcp.conocimiento.sesion import ErrorKortex, SesionCaducada

PREFIJO = "/knowledge/v1"


def _cuerpo(req):
    return json.loads(req.content) if req.content else None


def _comunes(req):
    assert req.headers["authorization"].startswith("Bearer ")
    assert re.fullmatch(r"[A-Za-z0-9-]{8,64}", req.headers["x-trace-id"])
    assert req.url.host == "api.prueba.invalid" and req.url.scheme == "https"


@pytest.mark.parametrize("llamada, metodo, ruta, params, cuerpo", [
    (lambda c: c.perfil(), "GET", "/me", {}, None),
    (lambda c: c.consultar("¿Cómo se cierra un aviso?"), "POST", "/consulta", {}, {"pregunta": "¿Cómo se cierra un aviso?", "alcance": {"modo": "MULTIAMBITO"}}),
    (lambda c: c.consultar("x", "control"), "POST", "/consulta", {}, {"pregunta": "x", "modo": "control", "alcance": {"modo": "MULTIAMBITO"}}),
    # D-11: alcance explícito; lista ordenada y sin repetidos, también desde «a,b»; vacío = MULTIAMBITO declarado
    (lambda c: c.consultar("x", ambitos=["C-B:T-2", "C-A:T-1", "C-B:T-2"]), "POST", "/consulta", {},
     {"pregunta": "x", "alcance": {"modo": "AMBITOS", "ambitos": ["C-A:T-1", "C-B:T-2"]}}),
    (lambda c: c.consultar("x", ambitos=" C-REDES:EVAL.1 , "), "POST", "/consulta", {},
     {"pregunta": "x", "alcance": {"modo": "AMBITOS", "ambitos": ["C-REDES:EVAL.1"]}}),
    (lambda c: c.consultar("x", ambitos=[]), "POST", "/consulta", {}, {"pregunta": "x", "alcance": {"modo": "MULTIAMBITO"}}),
    (lambda c: c.evidencias("DOC-0001", "s-0007"), "GET", "/documentos/DOC-0001/segmentos", {"segmento": "s-0007"}, None),
    (lambda c: c.estructuras(entidad="EN-0123abcd"), "GET", "/estructuras", {"entidad": "EN-0123abcd"}, None),
    (lambda c: c.estructuras(id="EST-1"), "GET", "/estructuras", {"id": "EST-1"}, None),
    (lambda c: c.dudas("c1:e1", 20), "GET", "/dudas", {"ambito": "c1:e1", "limite": "20"}, None),
    (lambda c: c.documentos(), "GET", "/documentos", {}, None),
    (lambda c: c.documentos(estado="FALLIDO", cursor="abc"), "GET", "/documentos", {"estado": "FALLIDO", "cursor": "abc"}, None),
    (lambda c: c.documentos("DOC-0001"), "GET", "/documentos/DOC-0001", {}, None),
    (lambda c: c.cargas(), "GET", "/cargas", {}, None),
    (lambda c: c.cargas("CG-0123456789abcdef"), "GET", "/cargas/CG-0123456789abcdef", {}, None),
])
def test_cada_operacion_llama_a_su_ruta_del_contrato(cliente, backend, llamada, metodo, ruta, params, cuerpo):
    backend.cola.append(httpx.Response(200, json={"ok": True}))
    assert llamada(cliente) == {"ok": True}
    req = backend.ultima
    _comunes(req)
    assert req.method == metodo and req.url.path == PREFIJO + ruta
    assert dict(req.url.params) == params
    assert _cuerpo(req) == cuerpo
    assert "idempotency-key" not in req.headers


def test_responder_duda_lleva_idempotency_key(cliente, backend):
    backend.cola.append(httpx.Response(201, json={"decision": "D1", "estado": "REGISTRADA"}))
    cliente.responder_duda("0123abcd", "mcp-clave-123456", opcion="Sí", texto="matiz")
    req = backend.ultima
    assert req.method == "POST" and req.url.path == PREFIJO + "/dudas/0123abcd/respuesta"
    assert req.headers["idempotency-key"] == "mcp-clave-123456"
    assert _cuerpo(req) == {"opcion": "Sí", "texto": "matiz"}


@pytest.mark.parametrize("campo", sorted(C.IDENTIDAD))
def test_rechaza_campos_de_identidad_antes_de_la_red(cliente, backend, campo):
    with pytest.raises(C.PeticionInvalida, match="IDENTIDAD_EN_PETICION"):
        cliente.pedir("POST", "/consulta", cuerpo={"pregunta": "x", campo: "admin"})
    with pytest.raises(C.PeticionInvalida, match="IDENTIDAD_EN_PETICION"):
        cliente.pedir("GET", "/documentos", params={campo.upper(): "x"})
    assert backend.peticiones == []


@pytest.mark.parametrize("llamada", [
    lambda c: c.evidencias("../me"),
    lambda c: c.evidencias("DOC-0001", "s-1/../x"),
    lambda c: c.documentos("a/b"),
    lambda c: c.cargas("CG-XYZ"),
    lambda c: c.responder_duda("../../cargas", "mcp-clave-123456", texto="x"),
    lambda c: c.dudas("sin-dos-puntos"),
    lambda c: c.dudas(limite=0),
    lambda c: c.documentos(estado="INVENTADO"),
    lambda c: c.consultar(""),
    lambda c: c.consultar("x" * 4001),
    lambda c: c.consultar("x", "otro"),
    lambda c: c.consultar("x", ambitos=["sin-dos-puntos"]),                 # D-11: nunca se interpreta como «todos»
    lambda c: c.consultar("x", ambitos=["C-A:T-1", "C-A:../x"]),
    lambda c: c.consultar("x", ambitos=[f"C-A:T-{i}" for i in range(51)]),
    lambda c: c.consultar("x", ambitos={"modo": "MULTIAMBITO"}),
    lambda c: c.estructuras(),
    lambda c: c.responder_duda("0123abcd", "corta", texto="x"),
    lambda c: c.responder_duda("0123abcd", "mcp-clave-123456"),
])
def test_valida_argumentos_con_los_patrones_del_contrato(cliente, backend, llamada):
    with pytest.raises(C.PeticionInvalida):
        llamada(cliente)
    assert backend.peticiones == []


def test_401_renueva_el_token_una_vez(cliente, backend, sesion):
    antes = sesion.token()
    backend.cola += [httpx.Response(401, json={"error": "NO_AUTENTICADO", "mensaje": "x", "trace_id": "t"}),
                     httpx.Response(200, json={"usuario": "u"})]
    assert cliente.perfil() == {"usuario": "u"}
    a, b = backend.peticiones
    assert a.headers["authorization"] == "Bearer " + antes
    assert b.headers["authorization"] != a.headers["authorization"]
    assert sesion.cognito.refrescos == 1


def test_401_persistente_pide_login(cliente, backend):
    backend.cola += [httpx.Response(401, json={})] * 3
    with pytest.raises(SesionCaducada, match="kortex-mcp login"):
        cliente.perfil()


def test_get_se_reintenta_ante_503_y_sin_conexion(cliente, backend):
    backend.cola += [httpx.Response(503, json={}), httpx.ConnectError("x"), httpx.Response(200, json={"elementos": []})]
    assert cliente.documentos() == {"elementos": []}
    assert len(backend.peticiones) == 3
    assert len({r.headers["x-trace-id"] for r in backend.peticiones}) == 1


def test_consulta_no_se_repite_a_ciegas(cliente, backend):
    backend.cola += [httpx.ReadTimeout("x"), httpx.Response(200, json={})]
    with pytest.raises(ErrorKortex, match="no ha respondido a tiempo"):
        cliente.consultar("x")
    assert len(backend.peticiones) == 1


def test_error_tipado_con_trace(cliente, backend):
    backend.cola.append(httpx.Response(400, json={"error": "IDENTIDAD_EN_PETICION", "mensaje": "campo usuario", "trace_id": "tr-123456"}))
    with pytest.raises(ErrorKortex) as e:
        cliente.consultar("x")
    assert e.value.codigo == "IDENTIDAD_EN_PETICION" and e.value.estado == 400
    assert "tr-123456" in str(e.value) and "campo usuario" in str(e.value)


def test_sin_redirecciones(cliente, backend):
    backend.cola.append(httpx.Response(302, headers={"location": "https://otro.invalid/"}))
    with pytest.raises(ErrorKortex, match="redirección"):          # 3xx no se sigue: el token no viaja a otro host
        cliente.perfil()
    assert len(backend.peticiones) == 1
