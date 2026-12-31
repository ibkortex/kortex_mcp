"""Administración funcional por MCP (ontologia_admin y cargas) en el cliente oficial, llamada por el protocolo del SDK contra un servicio
simulado (sin red): nacen apagadas, toda escritura va en dos pasos (la previsualización no escribe), el código solo vale para esa
petición, los errores del servidor (403/409) llegan tal cual y ninguna petición lleva identidad propia."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from mcp.server.mcpserver.exceptions import ToolError

from mcps.kortex_mcp import server
from mcps.kortex_mcp.conocimiento import administracion as A

OM = "/kb/v1/ontologia"
K = "/knowledge/v1"
PRS = "PRS-0123456789ab"
CG, FI = "CG-0123456789abcdef", "FI-0123456789abcdef"
VISTOS = [{"tipo": "VERSION_CANDIDATA", "id": PRS, "huella": "h" * 16}, {"tipo": "VALIDACION", "id": "VAL-1", "huella": "v" * 16}]
FICHA = {"propuesta": {"id": PRS, "activo": "ontologia", "titulo": "Ajuste ZZTEST", "estado": "VALIDADA", "autor": {"identidad": "sub-otra"}},
         "estado": {"estado": "VALIDADA", "grupos": []}, "objetos_para_aprobar": VISTOS, "huella_version_candidata": "h" * 16,
         "validacion": {"valida": True}, "grupos_que_puede_cubrir": ["G-ONT"], "autor_es_la_persona": False}


def _ok(cuerpo, codigo=200):
    return httpx.Response(codigo, json=cuerpo, headers={"X-Kortex-Release": "1.0.0"})


def _err(codigo, error, mensaje="x"):
    return httpx.Response(codigo, json={"error": error, "mensaje": mensaje, "trace_id": f"t-{codigo}"})


def _llamar(srv, nombre, /, **args):
    try:
        r = asyncio.run(srv.call_tool(nombre, args))
    except ToolError as e:
        return str(e), True
    return "".join(getattr(c, "text", "") for c in r.content), bool(getattr(r, "is_error", False) or getattr(r, "isError", False))


def _cuerpo(req):
    return json.loads(req.content) if req.content else None


def _codigo(texto: str) -> str:
    return texto.split('confirmar="')[1].split('"')[0]


def _escrituras(backend):
    return [p for p in backend.peticiones if p.method != "GET"]


@pytest.fixture
def srv(cliente, monkeypatch):
    for n in A.INTERRUPTORES:
        monkeypatch.setenv("KORTEX_FEATURE_" + n, "1")
    return server.crear_servidor(True, fabrica=lambda: cliente)


# ---------------------------------------------------------------------- registro: apagadas por defecto
def test_nacen_apagadas(home, sin_config, monkeypatch):
    for n in A.INTERRUPTORES:
        monkeypatch.delenv("KORTEX_FEATURE_" + n, raising=False)
    assert not {t.name for t in asyncio.run(server.crear_servidor(True).list_tools())} & set(A.HERRAMIENTAS)


def test_cada_interruptor_enciende_solo_su_herramienta(home, sin_config, monkeypatch):
    for n in A.INTERRUPTORES:
        monkeypatch.delenv("KORTEX_FEATURE_" + n, raising=False)
    monkeypatch.setenv("KORTEX_FEATURE_MCP_ADMIN_ONTOLOGIA", "1")
    assert {t.name for t in asyncio.run(server.crear_servidor(True).list_tools())} & set(A.HERRAMIENTAS) == {"ontologia_admin"}
    monkeypatch.delenv("KORTEX_FEATURE_MCP_ADMIN_ONTOLOGIA")
    monkeypatch.setenv("KORTEX_FEATURE_MCP_ADMIN_DOCUMENTOS", "1")
    assert {t.name for t in asyncio.run(server.crear_servidor(True).list_tools())} & set(A.HERRAMIENTAS) == {"cargas"}


def test_sin_login_no_hay_administracion(home, sin_config, monkeypatch):
    for n in A.INTERRUPTORES:
        monkeypatch.setenv("KORTEX_FEATURE_" + n, "1")
    assert not {t.name for t in asyncio.run(server.crear_servidor(False).list_tools())} & set(A.HERRAMIENTAS)


def test_las_escrituras_no_se_anuncian_como_solo_lectura(srv):
    for t in asyncio.run(srv.list_tools()):
        if t.name in A.HERRAMIENTAS:
            assert t.annotations.read_only_hint is False


# ---------------------------------------------------------------------- aprobar / rechazar / publicar
def test_aprobar_en_dos_pasos_con_lo_visto_y_su_huella(srv, backend):
    backend.respuestas[("GET", f"{OM}/propuestas/{PRS}")] = _ok(FICHA)
    backend.respuestas[("POST", f"{OM}/propuestas/{PRS}/aprobar")] = _ok({"estado": "APROBADA"})
    texto, error = _llamar(srv, "ontologia_admin", accion="aprobar", propuesta=PRS, comentario="Revisado")
    assert not error and "Previsualización" in texto and not _escrituras(backend)
    codigo = _codigo(texto)
    texto, error = _llamar(srv, "ontologia_admin", accion="aprobar", propuesta=PRS, comentario="Revisado", confirmar=codigo)
    assert not error and "Hecho: aprobar" in texto
    esc = _escrituras(backend)
    assert len(esc) == 1 and esc[0].url.path == f"{OM}/propuestas/{PRS}/aprobar" and esc[0].headers["Idempotency-Key"]
    assert _cuerpo(esc[0]) == {"objetos_vistos": VISTOS, "comentario": "Revisado", "huella_version_aprobada": "h" * 16}


def test_el_codigo_solo_vale_para_esos_datos(srv, backend):
    backend.respuestas[("GET", f"{OM}/propuestas/{PRS}")] = _ok(FICHA)
    codigo = _codigo(_llamar(srv, "ontologia_admin", accion="aprobar", propuesta=PRS, comentario="uno")[0])
    texto, error = _llamar(srv, "ontologia_admin", accion="aprobar", propuesta=PRS, comentario="otro", confirmar=codigo)
    assert error and "no corresponde" in texto and not _escrituras(backend)


def test_rechazar_exige_comentario_y_no_envia_huella_de_aprobacion(srv, backend):
    backend.respuestas[("GET", f"{OM}/propuestas/{PRS}")] = _ok(FICHA)
    backend.respuestas[("POST", f"{OM}/propuestas/{PRS}/rechazar")] = _ok({"estado": "RECHAZADA"})
    texto, error = _llamar(srv, "ontologia_admin", accion="rechazar", propuesta=PRS)
    assert error and "comentario" in texto
    codigo = _codigo(_llamar(srv, "ontologia_admin", accion="rechazar", propuesta=PRS, comentario="No procede")[0])
    _llamar(srv, "ontologia_admin", accion="rechazar", propuesta=PRS, comentario="No procede", confirmar=codigo)
    assert "huella_version_aprobada" not in _cuerpo(_escrituras(backend)[0])


def test_aprobar_sin_objetos_que_ver_no_pide_confirmacion(srv, backend):
    backend.respuestas[("GET", f"{OM}/propuestas/{PRS}")] = _ok(dict(FICHA, objetos_para_aprobar=[]))
    texto, error = _llamar(srv, "ontologia_admin", accion="aprobar", propuesta=PRS, comentario="x")
    assert error and "objetos" in texto


def test_el_servidor_manda_403_autor_y_no_admin(srv, backend):
    backend.respuestas[("GET", f"{OM}/propuestas/{PRS}")] = _ok(dict(FICHA, autor_es_la_persona=True))
    backend.respuestas[("POST", f"{OM}/propuestas/{PRS}/aprobar")] = _err(403, "NO_AUTORIZADO", "el autor no decide su propia propuesta")
    codigo = _codigo(_llamar(srv, "ontologia_admin", accion="aprobar", propuesta=PRS, comentario="yo")[0])
    texto, error = _llamar(srv, "ontologia_admin", accion="aprobar", propuesta=PRS, comentario="yo", confirmar=codigo)
    assert error and "NO_AUTORIZADO" in texto and "no tiene permiso" in texto


def test_publicar_no_activa_y_va_en_dos_pasos(srv, backend):
    backend.respuestas[("GET", f"{OM}/propuestas/{PRS}")] = _ok(FICHA)
    backend.respuestas[("POST", f"{OM}/propuestas/{PRS}/publicar")] = _ok({"publicacion": {"id": "PUB-1"}, "activa": False})
    texto, _ = _llamar(srv, "ontologia_admin", accion="publicar", propuesta=PRS)
    assert "NO la activa" in texto and not _escrituras(backend)
    texto, error = _llamar(srv, "ontologia_admin", accion="publicar", propuesta=PRS, confirmar=_codigo(texto))
    assert not error and "NO está activa" in texto and _cuerpo(_escrituras(backend)[0]) == {}


# ---------------------------------------------------------------------- activar / revertir
ACTIVOS = {"activa": {"entorno": {"estado": "ACTIVA", "versiones": {"ontologia": "2.2.0", "semantica": "1.1.0", "activacion": "1.0.0"}}},
           "paquete": {}}


def test_activar_enseña_impacto_y_no_escribe_sin_codigo(srv, backend):
    backend.respuestas[("GET", f"{OM}/activos")] = _ok(ACTIVOS)
    backend.respuestas[("GET", f"{OM}/impacto")] = _ok({"contrato": "see-impacto/1", "documentos": 12})
    backend.respuestas[("POST", f"{OM}/activacion")] = _ok({"activacion": {"n": 4}})
    args = dict(accion="activar", versiones={"ontologia": "2.3.0"}, alcance="ambito", ambito="C-ZZ:PRUEBA", motivo="prueba")
    texto, error = _llamar(srv, "ontologia_admin", **args)
    assert not error and "see-impacto/1" in texto and "NO lanza reanálisis" in texto and not _escrituras(backend)
    imp = next(p for p in backend.peticiones if p.url.path == f"{OM}/impacto")
    assert dict(imp.url.params) == {"ambito": "C-ZZ:PRUEBA", "ref": "ontologia:2.2.0,semantica:1.1.0,activacion:1.0.0", "cand": "ontologia:2.3.0"}
    texto, error = _llamar(srv, "ontologia_admin", confirmar=_codigo(texto), **args)
    assert not error and _cuerpo(_escrituras(backend)[0]) == {"alcance": "ambito", "ambito": "C-ZZ:PRUEBA",
                                                              "versiones": {"ontologia": "2.3.0"}, "motivo": "prueba"}


def test_activar_valida_antes_de_la_red(srv, backend):
    for args in (dict(versiones={"otro": "1.0"}, alcance="entorno", motivo="m"), dict(versiones={"ontologia": "2.3.0"}, alcance="ambito", motivo="m"),
                 dict(versiones={"ontologia": "2.3.0"}, alcance="entorno", ambito="C-ZZ:P", motivo="m"),
                 dict(versiones={"ontologia": "2.3.0"}, alcance="entorno")):
        _, error = _llamar(srv, "ontologia_admin", accion="activar", **args)
        assert error
    assert backend.peticiones == []


def test_activacion_bloqueada_por_el_plan_de_impacto_llega_tal_cual(srv, backend):
    backend.respuestas[("GET", f"{OM}/activos")] = _ok(ACTIVOS)
    backend.respuestas[("POST", f"{OM}/activacion")] = _err(409, "ESTADO_INVALIDO", "activación bloqueada por el plan de impacto")
    args = dict(accion="activar", versiones={"ontologia": "2.3.0"}, alcance="entorno", motivo="m")
    codigo = _codigo(_llamar(srv, "ontologia_admin", **args)[0])
    texto, error = _llamar(srv, "ontologia_admin", confirmar=codigo, **args)
    assert error and "plan de impacto" in texto and "Conflicto" in texto


def test_revertir_en_dos_pasos(srv, backend):
    backend.respuestas[("GET", f"{OM}/activos")] = _ok(ACTIVOS)
    backend.respuestas[("POST", f"{OM}/activacion/revertir")] = _ok({"activacion": {"n": 5, "operacion": "REVERTIR"}})
    args = dict(accion="revertir_activacion", alcance="entorno", motivo="vuelta atrás de prueba")
    texto, _ = _llamar(srv, "ontologia_admin", **args)
    assert "Previsualización" in texto and not _escrituras(backend)
    texto, error = _llamar(srv, "ontologia_admin", confirmar=_codigo(texto), **args)
    assert not error and _cuerpo(_escrituras(backend)[0]) == {"alcance": "entorno", "motivo": "vuelta atrás de prueba"}


def test_estado_e_historial_son_lecturas(srv, backend):
    backend.respuestas[("GET", f"{OM}/activos")] = _ok(dict(ACTIVOS, capacidades={"editar": True, "publicar_y_activar": False}))
    backend.respuestas[("GET", f"{OM}/historial")] = _ok({"transiciones": [], "activaciones": []})
    assert not _llamar(srv, "ontologia_admin", accion="estado")[1]
    assert not _llamar(srv, "ontologia_admin", accion="historial", objeto=PRS, limite=5)[1]
    assert not _escrituras(backend)


# ---------------------------------------------------------------------- cargas
def test_crear_carga_en_dos_pasos(srv, backend):
    backend.respuestas[("POST", f"{K}/cargas")] = _ok({"carga": CG, "estado": "ABIERTA"}, 201)
    args = dict(accion="crear", ambito="C-ZZ:PRUEBA", tipo="INDIVIDUAL", ficheros_previstos=2, descripcion="ZZTEST")
    texto, _ = _llamar(srv, "cargas", **args)
    assert "Previsualización" in texto and not _escrituras(backend)
    texto, error = _llamar(srv, "cargas", confirmar=_codigo(texto), **args)
    assert not error and _cuerpo(_escrituras(backend)[0]) == {"ambito": "C-ZZ:PRUEBA", "tipo": "INDIVIDUAL", "ficheros_previstos": 2,
                                                              "descripcion": "ZZTEST"}
    _, error = _llamar(srv, "cargas", accion="crear", ambito="C-ZZ:PRUEBA", tipo="OTRO")
    assert error


def test_cerrar_enseña_coste_y_no_escribe_sin_codigo(srv, backend):
    backend.respuestas[("GET", f"{K}/cargas/{CG}")] = _ok({"carga": CG, "estado": "ABIERTA", "ficheros": {"previstos": 3, "confirmados": 3}})
    backend.respuestas[("POST", f"{K}/cargas/{CG}/cerrar")] = _ok({"carga": CG, "estado": "EN_PROCESO"})
    texto, _ = _llamar(srv, "cargas", accion="cerrar", carga=CG)
    assert "USD" in texto and "modelo" in texto and not _escrituras(backend)
    texto, error = _llamar(srv, "cargas", accion="cerrar", carga=CG, confirmar=_codigo(texto))
    assert not error and _escrituras(backend)[0].url.path == f"{K}/cargas/{CG}/cerrar"


@pytest.mark.parametrize("accion", ["cancelar", "reintentar"])
def test_cancelar_y_reintentar_carga(srv, backend, accion):
    backend.respuestas[("GET", f"{K}/cargas/{CG}")] = _ok({"carga": CG, "estado": "ABIERTA", "ficheros": {"confirmados": 1}})
    backend.respuestas[("POST", f"{K}/cargas/{CG}/{accion}")] = _ok({"carga": CG})
    texto, _ = _llamar(srv, "cargas", accion=accion, carga=CG)
    assert not _escrituras(backend)
    assert not _llamar(srv, "cargas", accion=accion, carga=CG, confirmar=_codigo(texto))[1]
    assert _escrituras(backend)[0].url.path == f"{K}/cargas/{CG}/{accion}"


def test_reintentar_documento_y_descartar(srv, backend):
    backend.respuestas[("GET", f"{K}/documentos/doc_abc12345")] = _ok({"id": "doc_abc12345", "estado": "FALLIDO"})
    backend.respuestas[("POST", f"{K}/documentos/doc_abc12345/reintentar")] = _ok({"estado": "EN_COLA"})
    backend.respuestas[("GET", f"{K}/cargas/{CG}")] = _ok({"carga": CG, "estado": "ABIERTA"})
    backend.respuestas[("POST", f"{K}/cargas/{CG}/ficheros/{FI}/descartar")] = _ok({"fichero": FI})
    texto, _ = _llamar(srv, "cargas", accion="reintentar_documento", documento="doc_abc12345")
    assert not _llamar(srv, "cargas", accion="reintentar_documento", documento="doc_abc12345", confirmar=_codigo(texto))[1]
    texto, _ = _llamar(srv, "cargas", accion="descartar", carga=CG, fichero=FI)
    assert not _llamar(srv, "cargas", accion="descartar", carga=CG, fichero=FI, confirmar=_codigo(texto))[1]
    assert [p.url.path.rsplit("/", 1)[-1] for p in _escrituras(backend)] == ["reintentar", "descartar"]


def test_ids_mal_formados_no_tocan_la_red(srv, backend):
    for args in (dict(accion="cerrar", carga="../x"), dict(accion="descartar", carga=CG, fichero="x"),
                 dict(accion="reintentar_documento", documento="a/b")):
        assert _llamar(srv, "cargas", **args)[1]
    assert backend.peticiones == []


def test_subir_lee_local_solo_tras_confirmar_y_verifica(srv, backend, tmp_path, monkeypatch):
    f = tmp_path / "ZZTEST - Procedimiento.txt"
    f.write_text("contenido de prueba", encoding="utf-8")
    subidos = []
    monkeypatch.setattr(A, "_subir_url", lambda url, cab, datos: subidos.append((url, datos)))
    backend.respuestas[("GET", f"{K}/cargas/{CG}")] = _ok({"carga": CG, "estado": "ABIERTA"})
    backend.respuestas[("POST", f"{K}/cargas/{CG}/ficheros")] = _ok({"fichero": FI, "metodo": "PUT", "url": "https://s3.invalid/x",
                                                                       "cabeceras": {"Content-Length": "19"}})
    backend.respuestas[("POST", f"{K}/cargas/{CG}/ficheros/{FI}/confirmar")] = _ok({"fichero": FI, "estado": "CONFIRMADO"})
    texto, error = _llamar(srv, "cargas", accion="subir", carga=CG, rutas=[str(f)], carpeta_destino="Pruebas/ZZ")
    assert not error and "Previsualización" in texto and "NO procesa" in texto and not _escrituras(backend) and not subidos
    texto, error = _llamar(srv, "cargas", accion="subir", carga=CG, rutas=[str(f)], carpeta_destino="Pruebas/ZZ", confirmar=_codigo(texto))
    assert not error and "1 confirmados, 0 con error" in texto and subidos == [("https://s3.invalid/x", b"contenido de prueba")]
    reg = _cuerpo(_escrituras(backend)[0])
    assert reg["nombre"] == f.name and reg["bytes"] == 19 and len(reg["sha256"]) == 64 and reg["ruta"] == "Pruebas/ZZ/" + f.name


def test_subir_rechaza_ficheros_inexistentes_y_listas_vacias(srv, backend, tmp_path):
    assert _llamar(srv, "cargas", accion="subir", carga=CG, rutas=[str(tmp_path / "no.txt")])[1]
    assert _llamar(srv, "cargas", accion="subir", carga=CG, rutas=[])[1]
    assert backend.peticiones == []


def test_subir_url_solo_https():
    with pytest.raises(ValueError):
        A._subir_url("http://x.invalid/a", {}, b"x")


def test_ninguna_peticion_lleva_identidad_propia(srv, backend):
    backend.respuestas[("GET", f"{OM}/propuestas/{PRS}")] = _ok(FICHA)
    backend.respuestas[("POST", f"{OM}/propuestas/{PRS}/publicar")] = _ok({"publicacion": {"id": "PUB-1"}})
    texto, _ = _llamar(srv, "ontologia_admin", accion="publicar", propuesta=PRS)
    _llamar(srv, "ontologia_admin", accion="publicar", propuesta=PRS, confirmar=_codigo(texto))
    for p in backend.peticiones:
        assert p.headers["Authorization"].startswith("Bearer ")
        assert b"sub" not in (p.content or b"") and not {"usuario", "rol", "ambitos", "sub"} & set(dict(p.url.params))


def test_las_instrucciones_al_modelo_cambian_solo_con_la_administracion_activa(monkeypatch):
    from mcps.kortex_mcp.conocimiento import herramientas as H
    for n in A.INTERRUPTORES:
        monkeypatch.delenv("KORTEX_FEATURE_" + n, raising=False)
    sin = H.instrucciones()
    assert "Administración funcional ACTIVADA" not in sin
    monkeypatch.setenv("KORTEX_FEATURE_MCP_ADMIN_ONTOLOGIA", "1")
    assert "Administración funcional ACTIVADA" in H.instrucciones() and "dos pasos" in H.instrucciones()
