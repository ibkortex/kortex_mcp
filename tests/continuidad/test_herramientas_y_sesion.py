"""Versión puente: mismos nombres y parámetros que las 14 herramientas y los 2 prompts del perfil consulta instalado (comparado con el
código literal de la 20261209), adaptadores sobre knowledge-api/1 que no envían identidad, mensajes estables donde no hay equivalente,
las tres versiones por separado, login oficial y la invalidación segura de las sesiones de la PoC."""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time

import pytest

from conftest import API, CLIENTE, CONT, EMISOR, RAIZ, cifrar, jwt

from kortex_mcp import servidor
from kortex_mcp.oficial import cliente as C, formato, sesion as S, versiones

CONSULTA = ("quien_soy", "actualizar_mcp", "equipos_y_carpetas", "documentos", "consultar", "valorar_respuesta", "leer_documento",
            "preguntar_chat_web", "descargar_original", "revisar_ficha", "bloque_revision", "evidencia_revision", "guardar_revision",
            "exportar_revision")
VOLCAR = r"""
import asyncio, json, os, sys
os.environ["KORTEX_MCP_SIN_ACTUALIZAR"] = "1"
sys.path.insert(0, sys.argv[1])
from kortex_mcp import servidor
srv = servidor.crear("consulta", fabrica=lambda *a: None)
async def f():
    def esquema(x):
        return getattr(x, "input_schema", None) or getattr(x, "inputSchema", None) or {}
    t = {x.name: {"props": sorted(esquema(x).get("properties") or {}), "req": sorted(esquema(x).get("required") or [])}
         for x in await srv.list_tools()}
    p = {x.name: sorted(a.name for a in (x.arguments or [])) for x in await srv.list_prompts()}
    return {"herramientas": t, "prompts": p}
print(json.dumps(asyncio.run(f())))
"""


def _volcar(raiz_mcp) -> dict:
    r = subprocess.run([sys.executable, "-c", VOLCAR, str(raiz_mcp)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="module")
def literal(tmp_path_factory):
    """El paquete mcp/ de la 20261209 tal cual se importó (commit literal), en una carpeta temporal."""
    destino = tmp_path_factory.mktemp("literal")
    ref = subprocess.run(["git", "log", "--diff-filter=A", "--format=%H", "--", "continuidad/ORIGEN.md"], cwd=RAIZ, capture_output=True,
                         text=True, check=True).stdout.split()[-1]
    for n in subprocess.run(["git", "ls-tree", "-r", "--name-only", ref, "continuidad/mcp"], cwd=RAIZ, capture_output=True, text=True,
                            check=True).stdout.splitlines():
        f = destino / n
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(subprocess.run(["git", "show", f"{ref}:{n}"], cwd=RAIZ, capture_output=True, check=True).stdout)
    return _volcar(destino / "continuidad" / "mcp")


def test_mismos_nombres_y_parametros_que_la_20261209(literal, instalacion):
    puente = _volcar(CONT / "mcp")
    assert sorted(literal["herramientas"]) == sorted(CONSULTA)                       # el perfil consulta instalado: 14
    for nombre in CONSULTA:
        antes, ahora = literal["herramientas"][nombre], puente["herramientas"][nombre]
        assert set(antes["props"]) <= set(ahora["props"]), nombre                       # ningún parámetro desaparece
        assert ahora["req"] == antes["req"], nombre                                      # ni se exige ninguno nuevo
    assert puente["prompts"] == literal["prompts"]
    nuevas = set(puente["herramientas"]) - set(CONSULTA)
    assert nuevas == {"ver_evidencia", "estructura", "dudas", "responder_duda", "estado_documentos", "estado_cargas",
                      "catalogos", "biblioteca", "propuestas", "laboratorio", "publicacion"}


# ---------------------------------------------------------------------- dobles
class Resp:
    def __init__(self, codigo=200, cuerpo=None, cabeceras=None):
        self.status_code = codigo
        self._c = cuerpo
        self.content = b"" if cuerpo is None else json.dumps(cuerpo).encode()
        self.headers = {"X-Kortex-Release": "1.0.0", **(cabeceras or {})}

    def json(self):
        if self._c is None:
            raise ValueError
        return self._c


class Http:
    def __init__(self, respuestas):
        self.respuestas, self.peticiones = respuestas, []

    def request(self, metodo, url, **kw):
        self.peticiones.append((metodo, url, kw))
        r = self.respuestas.get((metodo, url.split("?")[0]))
        if callable(r):
            r = r(kw)
        return r or Resp(404, {"error": "NO_ENCONTRADO", "mensaje": "no", "trace_id": "t"})


class SesionFalsa:
    def __init__(self, dist):
        self.dist, self.renovadas = dist, 0

    def token(self, forzar=False):
        self.renovadas += bool(forzar)
        return "token-oficial"

    def sub(self):
        return "sub-prueba"


K = API + "/knowledge/v1"
PERFIL = {"usuario": "sub-prueba", "nombre": "Persona de prueba", "ambitos": [{"ambito": "C-EJ:T-UNO", "rol": "lector", "via": "EQUIPO"},
                                                                             {"ambito": "C-EJ:T-DOS", "rol": "contribuidor"}],
          "capacidades": {"consultar": True, "responder_dudas": True}, "transversal": "deny", "trace_id": "t"}


@pytest.fixture
def herramientas(instalacion):
    from kortex_mcp import distribucion
    dist = distribucion.cargar()
    http = Http({
        ("GET", K + "/me"): Resp(200, PERFIL),
        ("POST", K + "/consulta"): Resp(200, {"respuesta": {"texto": "Se hace así [DOC-0001 s-0001]."},
                                              "contexto": {"afirmaciones": [{"citas": [{"documento": "DOC-0001", "segmento": "s-0001",
                                                                                         "literal": "Paso uno"}]}]}}),
        ("GET", K + "/documentos"): lambda kw: Resp(200, {"elementos": [{"documento": "DOC-0001", "nombre": "Manual de alta",
                                                                          "estado": "PROCESADO", "ambito": "C-EJ:T-UNO"},
                                                                         {"documento": "DOC-0002", "nombre": "Otro",
                                                                          "estado": "PROCESADO", "ambito": "C-EJ:T-UNO"}],
                                                          "siguiente": None, "_params": kw.get("params")}),
        ("GET", K + "/documentos/DOC-0001/segmentos"): Resp(200, {"documento": "DOC-0001", "segmentos": [
            {"segmento": f"s-{i:04d}", "literal": f"texto {i}" + (" alta de usuario" if i == 3 else ""), "ruta_titulos": ["Cap"]}
            for i in range(1, 46)]}),
        ("GET", K + "/dudas"): Resp(200, {"elementos": [{"duda": "abcdef12", "estado": "ABIERTA", "pregunta": "¿Sigue vigente?"}]}),
        ("POST", K + "/dudas/abcdef12/respuesta"): Resp(200, {"decision": "D-1", "estado": "REGISTRADA"}),
    })
    cli = C.Cliente(SesionFalsa(dist), http=http, dormir=lambda s: None)
    t = cli.sesion.token
    srv = servidor.crear("consulta", fabrica=lambda: cli)

    def llamar(nombre, **args):
        r = asyncio.run(srv.call_tool(nombre, args))
        contenido = r.content if hasattr(r, "content") else r[0]
        return "".join(getattr(c, "text", "") for c in contenido), bool(getattr(r, "is_error", False))
    versiones.olvidar()
    _ = t
    return type("H", (), {"llamar": staticmethod(llamar), "http": http, "cli": cli})


def test_consultar_conserva_parametros_y_usa_el_contrato(herramientas):
    texto, error = herramientas.llamar("consultar", pregunta="¿Cómo se da de alta?", colecciones=["c1"], k=5, kb=False)
    assert not error and "[DOC-0001 s-0001]" in texto and "Paso uno" in texto and "no usa: colecciones, k, kb=false" in texto
    metodo, url, kw = herramientas.http.peticiones[-1]
    assert (metodo, url) == ("POST", K + "/consulta") and kw["json"] == {"pregunta": "¿Cómo se da de alta?", "alcance": {"modo": "MULTIAMBITO"}}
    assert kw["headers"]["Authorization"] == "Bearer token-oficial" and kw["allow_redirects"] is False
    assert versiones.plataforma() == "1.0.0"


def test_consultar_alcance_d11_equipo_a_ambito(herramientas):
    texto, error = herramientas.llamar("consultar", pregunta="x", alcance=["T-UNO", "C-EJ:T-DOS"])
    assert not error
    metodo, url, kw = herramientas.http.peticiones[-1]
    assert (metodo, url) == ("POST", K + "/consulta")
    assert kw["json"] == {"pregunta": "x", "alcance": {"modo": "AMBITOS", "ambitos": ["C-EJ:T-DOS", "C-EJ:T-UNO"]}}


def test_consultar_alcance_d11_equipo_ajeno_no_amplia_a_todos(herramientas):
    antes = len(herramientas.http.peticiones)
    texto, _ = herramientas.llamar("consultar", pregunta="x", alcance=["T-NINGUNO"])
    assert texto.startswith("No se ha consultado nada") and "T-NINGUNO" in texto
    assert not [p for p in herramientas.http.peticiones[antes:] if p[0] == "POST"]


def test_documentos_equipo_a_ambito_y_filtros(herramientas):
    texto, _ = herramientas.llamar("documentos", equipo="T-UNO", carpeta="col-1", texto="alta", estado="raro")
    _, url, kw = herramientas.http.peticiones[-1]
    assert kw["params"] == {"ambito": "C-EJ:T-UNO", "limite": 50}                       # el estado desconocido no viaja
    assert "Manual de alta" in texto and "Otro" not in texto and "«carpeta» no existe" in texto and "Estado «raro»" in texto


def test_equipos_y_carpetas_lista_ambitos(herramientas):
    texto, _ = herramientas.llamar("equipos_y_carpetas")
    assert "C-EJ:T-UNO: lector" in texto and "C-EJ:T-DOS: contribuidor" in texto and "no tiene árbol de carpetas" in texto


def test_leer_documento_pagina_segmentos(herramientas):
    texto, _ = herramientas.llamar("leer_documento", doc_id="DOC-0001", desde=20, max=10)
    assert "[DOC-0001 s-0021]" in texto and "[DOC-0001 s-0030]" in texto and "desde=30" in texto and "s-0031" not in texto


def test_evidencia_revision_con_documento_y_busqueda(herramientas):
    texto, _ = herramientas.llamar("evidencia_revision", ficha_id="FR-1", afirmacion="AF-1", documento="DOC-0001", buscar="alta usuario")
    assert "[DOC-0001 s-0003]" in texto and "s-0004" not in texto
    texto, _ = herramientas.llamar("evidencia_revision", ficha_id="FR-1", afirmacion="AF-1")
    assert texto.startswith(servidor.NO_DISPONIBLE)


@pytest.mark.parametrize("nombre, args", [
    ("valorar_respuesta", {"respuesta_id": "r1", "valoracion": "util"}),
    ("preguntar_chat_web", {"pregunta": "hola"}),
    ("descargar_original", {"doc_id": "DOC-0001"}),
    ("revisar_ficha", {}),
    ("bloque_revision", {"ficha_id": "FR-1"}),
    ("guardar_revision", {"ficha_id": "FR-1", "respuestas": [{"afirmacion": "AF-1"}]}),
    ("exportar_revision", {"ficha_id": "FR-1"}),
])
def test_sin_equivalente_mensaje_estable_y_sin_red(herramientas, nombre, args):
    antes = len(herramientas.http.peticiones)
    texto, error = herramientas.llamar(nombre, **args)
    assert not error and texto.startswith(servidor.NO_DISPONIBLE) and len(herramientas.http.peticiones) == antes


def test_responder_duda_dos_pasos_con_idempotencia(herramientas):
    prev, _ = herramientas.llamar("responder_duda", duda="abcdef12", opcion="Sí")
    assert "no se ha enviado nada" in prev and not any(m == "POST" and "dudas" in u for m, u, _ in herramientas.http.peticiones)
    codigo = prev.split('confirmar="')[1].split('"')[0]
    ok, _ = herramientas.llamar("responder_duda", duda="abcdef12", opcion="Sí", confirmar=codigo)
    assert "REGISTRADA" in ok
    _, _, kw = herramientas.http.peticiones[-1]
    assert kw["headers"]["Idempotency-Key"].startswith("mcp-") and kw["json"] == {"opcion": "Sí"}


def test_quien_soy_tres_versiones_por_separado_y_sin_sesion_pide_login(herramientas):
    texto, error = herramientas.llamar("quien_soy")
    assert not error
    assert "No hay sesión del servicio oficial" in texto and "kortex.py" in texto and " login" in texto
    assert "Versión del cliente MCP: 21/12/2026 10:00 (aaaaaaa) [20261221.1000-aaaaaaaaaaaa]" in texto
    assert "Release de la plataforma Kortex (X-Kortex-Release):" in texto and "Contrato API: knowledge-api/1" in texto
    assert "1.0.0" not in texto.split("Versión del cliente MCP:")[1].splitlines()[0]


def test_el_cliente_nunca_envia_identidad(instalacion):
    from kortex_mcp import distribucion
    http = Http({})
    cli = C.Cliente(SesionFalsa(distribucion.cargar()), http=http)
    for datos in ({"ambitos": ["x"]}, {"rol": "admin"}, {"Usuario": "otro"}):
        with pytest.raises(C.PeticionInvalida, match="IDENTIDAD_EN_PETICION"):
            cli.pedir("POST", "/consulta", cuerpo={"pregunta": "x", **datos})
    assert http.peticiones == []


def test_cliente_reglas_de_red(instalacion):
    from kortex_mcp import distribucion
    ses = SesionFalsa(distribucion.cargar())
    llamadas = {"n": 0}

    def primero_401(kw):
        llamadas["n"] += 1
        return Resp(401, {"error": "NO_AUTENTICADO", "mensaje": "x", "trace_id": "t"}) if llamadas["n"] == 1 else Resp(200, PERFIL)
    cli = C.Cliente(ses, http=Http({("GET", K + "/me"): primero_401}), dormir=lambda s: None)
    assert cli.perfil()["nombre"] == "Persona de prueba" and ses.renovadas == 1
    cli = C.Cliente(ses, http=Http({("GET", K + "/me"): Resp(302, {}, {"Location": "https://otro.invalid"})}))
    with pytest.raises(S.ErrorKortex, match="redirección"):
        cli.perfil()
    http = Http({("POST", K + "/consulta"): Resp(503, {"error": "NO_DISPONIBLE", "mensaje": "x", "trace_id": "t"})})
    with pytest.raises(S.ErrorKortex):
        C.Cliente(ses, http=http, dormir=lambda s: None).consultar("x")
    assert len(http.peticiones) == 1                                                    # un POST sin idempotencia no se repite


def test_formato_es_copia_literal_del_oficial():
    assert (CONT / "mcp/kortex_mcp/oficial/formato.py").read_bytes().replace(b"\r", b"") == \
           (RAIZ / "mcps/kortex_mcp/conocimiento/formato.py").read_bytes().replace(b"\r", b"")
    assert formato.MOTIVOS


# ---------------------------------------------------------------------- sesión oficial y sesiones de la PoC
class CognitoFalso:
    def __init__(self, tokens=None):
        self.tokens, self.revocados = tokens, []

    def entrar(self, usuario, clave, dist, pedir_codigo=None):
        assert pedir_codigo() == "123456"
        return dict(self.tokens)

    def revocar(self, refresco, cliente_id, region):
        self.revocados.append((refresco, cliente_id, region))

    def refrescar(self, refresco, dist):
        return {"acceso": jwt(time.time() + 3600), "refresco": refresco}


def _sesion_poc(instalacion, nombre="sesion_consulta_ingesta.json", iss=EMISOR.replace("_oficial", "_poc")):
    instalacion.kortex.mkdir(parents=True, exist_ok=True)
    t = {"acceso": jwt(time.time() + 3600, iss=iss, client_id="clientepocprueba"), "refresco": "refresco-poc", "via": "srp"}
    (instalacion.kortex / nombre).write_bytes(cifrar(json.dumps(t).encode()))
    return instalacion.kortex / nombre


def test_la_sesion_de_la_poc_no_vale_ni_se_envia(instalacion):
    from kortex_mcp import distribucion
    _sesion_poc(instalacion)
    assert S.sesiones_poc() and S.Almacen().leer() is None
    with pytest.raises(S.SesionCaducada, match="servicio provisional"):
        S.Sesion(dist=distribucion.cargar(), cognito=CognitoFalso()).token()


def test_login_oficial_guarda_y_luego_invalida_solo_las_sesiones_de_la_poc(instalacion):
    poc = _sesion_poc(instalacion)
    mala = _sesion_poc(instalacion, "sesion_admin_kb.json", iss="https://atacante.invalid/x")
    otros = {n: instalacion.kortex / n for n in ("credenciales_consulta.json", "ficha_local_kortex.txt", "revisiones.json")}
    for f in otros.values():
        f.write_text("conservar", encoding="utf-8")
    cog = CognitoFalso({"acceso": jwt(time.time() + 3600, email="persona@example.com"), "id": jwt(time.time() + 3600),
                        "refresco": "refresco-oficial"})
    r = S.entrar("persona@example.com", "x", lambda: "123456", cognito=cog)
    assert r["invalidadas"] == 2 and r["revocadas"] == 1
    assert cog.revocados == [("refresco-poc", "clientepocprueba", "zz-prueba-1")]          # región y cliente, del propio token
    assert not poc.exists() and not mala.exists() and all(f.read_text(encoding="utf-8") == "conservar" for f in otros.values())
    t = S.Almacen().leer()
    assert t["refresco"] == "refresco-oficial" and (instalacion.kortex / "prueba" / "sesion.dpapi").exists()


def test_login_que_no_devuelve_token_oficial_no_se_guarda(instalacion):
    cog = CognitoFalso({"acceso": jwt(time.time() + 3600, iss=EMISOR.replace("_oficial", "_otro")),
                        "refresco": "r"})
    with pytest.raises(S.ErrorKortex, match="emisor o cliente inesperados"):
        S.entrar("p@example.com", "x", lambda: "123456", cognito=cog)
    assert S.Almacen().leer() is None


def test_emisor_y_cliente_oficiales():
    assert EMISOR.endswith("/zz-prueba-1_oficial") and CLIENTE
