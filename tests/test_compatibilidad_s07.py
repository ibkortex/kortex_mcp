"""S07 · compatibilidad con lo que ya está instalado y acreditado (R0 = 831ee5f): los cambios son ADITIVOS.

- Todas las herramientas de R0 (con sus acciones y parámetros, y la obligatoriedad de cada uno) siguen ahí, en los dos clientes.
- Una operación, una herramienta: ninguna ruta de las herramientas nuevas repite la de otra.
- Ninguna herramienta, vieja o nueva, acepta identidad, rol, permisos ni ámbitos de lectura propios.
- El contrato `/me` de R0 (transversal como objeto, `comparticion` aparte) se sigue pintando igual.
- Con todo apagado (el estado de fábrica), las dos listas de herramientas son exactamente las de R0."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
R0 = json.loads((RAIZ / "tests" / "datos" / "herramientas_r0.json").read_text(encoding="utf-8"))
IDENTIDAD = {"usuario", "lector", "rol", "roles", "permisos", "grupos", "nivel", "ambitos"}


def _generador():
    spec = importlib.util.spec_from_file_location("herramientas_doc_s07", RAIZ / "tools" / "herramientas.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _herramientas(d: dict) -> dict:
    """cliente → {nombre: {parametro: obligatorio}, acciones}, SIN los perfiles de interruptor (lo de fábrica)."""
    out = {}
    for c in d["clientes"]:
        for p in c["perfiles"]:
            if p["id"] in ("conocimiento_ampliado", "administracion_funcional"):
                continue
            for h in p["herramientas"]:
                out[(c["id"], h["nombre"])] = ({x["nombre"]: x["obligatorio"] for x in h["parametros"]}, tuple(h.get("acciones") or ()))
    return out


@pytest.fixture(scope="module")
def actual():
    return _generador().generar()


def test_todo_lo_de_r0_sigue_igual_o_ampliado(actual):
    antes, ahora = _herramientas(R0), _herramientas(actual)
    for clave, (params, acciones) in antes.items():
        assert clave in ahora, f"desaparece {clave}"
        p2, a2 = ahora[clave]
        for nombre, obligatorio in params.items():
            assert nombre in p2, f"{clave}: desaparece el parámetro {nombre}"
            assert p2[nombre] == obligatorio or not p2[nombre], f"{clave}: «{nombre}» pasa a ser obligatorio"
        assert set(acciones) <= set(a2), f"{clave}: desaparecen acciones {set(acciones) - set(a2)}"
        assert {n for n, o in p2.items() if o} <= {n for n, o in params.items() if o}, f"{clave}: nuevo parámetro obligatorio"


def test_de_fabrica_las_listas_son_las_de_r0(actual):
    assert set(_herramientas(actual)) == set(_herramientas(R0))


def test_las_nuevas_herramientas_solo_estan_tras_su_interruptor(actual):
    for c in actual["clientes"]:
        amp = next(p for p in c["perfiles"] if p["id"] == "conocimiento_ampliado")
        assert {h["nombre"] for h in amp["herramientas"]} == {"conocimiento", "kqe", "calidad", "see"}
        assert all(h["interruptor"].startswith("KORTEX_FEATURE_MCP_") for h in amp["herramientas"])
    assert "KORTEX_FEATURE_MCP_OBSERVABILIDAD" in actual["interruptores"]["herramientas"]
    for c in actual["clientes"]:                                       # la administración funcional escribe: perfil propio y apagada
        adm = next(p for p in c["perfiles"] if p["id"] == "administracion_funcional")
        assert {h["nombre"] for h in adm["herramientas"]} == {"ontologia_admin", "cargas"}
        assert all(h["interruptor"].startswith("KORTEX_FEATURE_MCP_ADMIN_") and h["solo_lectura"] is False for h in adm["herramientas"])
    assert "KORTEX_EXPERIMENTACION_CONCEPTUAL=0" in actual["interruptores"]["validacion_conceptual"]


def test_ninguna_herramienta_acepta_identidad(actual):
    for c in actual["clientes"]:
        for p in c["perfiles"]:
            for h in p["herramientas"]:
                assert not IDENTIDAD & {x["nombre"] for x in h["parametros"]}, (c["id"], h["nombre"])


def _norm(ruta: str) -> str:
    return re.sub(r"\{[^}]*\}", "{}", ruta)


def _rutas_existentes() -> set[str]:
    """Rutas (método implícito: GET salvo lo que se vea) que ya usaban las herramientas de R0, sacadas del código de ontologia.py y de
    las ocho herramientas de conocimiento."""
    from mcps.kortex_mcp.conocimiento import cliente as C
    fuente = (RAIZ / "mcps" / "kortex_mcp" / "conocimiento" / "ontologia.py").read_text(encoding="utf-8")
    rutas = {"/kb/v1/ontologia" + _norm(m) for m in re.findall(r'\{PREFIJO\}(/[A-Za-z0-9_\-/{}.\']+)', fuente)}
    rutas |= {"/knowledge/v1" + _norm(m) for m in re.findall(r'(?:knowledge|pedir)\((?:"GET", )?f?"(/[A-Za-z0-9_\-/{}.\']+)"', fuente)}
    cli = (RAIZ / "mcps" / "kortex_mcp" / "conocimiento" / "cliente.py").read_text(encoding="utf-8")
    rutas |= {"/knowledge/v1" + _norm(m) for m in re.findall(r'self\.pedir\("(?:GET|POST)", f?"(/[A-Za-z0-9_\-/{}.\']+)"', cli)}
    assert C is not None and len(rutas) > 30, rutas
    return {r.rstrip("/") for r in rutas}


def test_una_operacion_una_herramienta():
    from mcps.kortex_mcp.conocimiento import kb
    nuevas = [(k, m, _norm(r)) for k, (m, r) in kb.OPERACIONES.items()]
    assert len({(m, r) for _, m, r in nuevas}) == len(nuevas), "dos acciones nuevas llaman a la misma ruta"
    viejas = _rutas_existentes()
    repetidas = [(k, r) for k, _, r in nuevas if r in viejas]
    assert not repetidas, f"ya existía una herramienta para estas rutas: {repetidas}"


def test_la_tabla_de_operaciones_es_la_verdad(monkeypatch, tmp_path):
    """Cada acción nueva llama a la ruta que dice kb.OPERACIONES (y no a otra)."""
    import httpx
    from mcps.kortex_mcp import server
    from mcps.kortex_mcp.conocimiento import config, kb
    from mcps.kortex_mcp.conocimiento.cliente import Cliente
    from mcps.kortex_mcp.conocimiento.sesion import Almacen, Sesion
    import time
    spec = importlib.util.spec_from_file_location("conftest_conocimiento_s07", RAIZ / "tests" / "conocimiento" / "conftest.py")
    cf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cf)
    API, CognitoFalso, cifrar, descifrar, jwt = cf.API, cf.CognitoFalso, cf.cifrar, cf.descifrar, cf.jwt
    monkeypatch.setenv("KORTEX_HOME", str(tmp_path / "kortex"))
    monkeypatch.setenv("KORTEX_API_URL", API)
    monkeypatch.setenv("KORTEX_COGNITO_POOL_ID", "zz-prueba-1_pool")
    monkeypatch.setenv("KORTEX_COGNITO_CLIENT_ID", "cliente")
    monkeypatch.setenv("KORTEX_COGNITO_REGION", "zz-prueba-1")
    for n in kb.INTERRUPTORES:
        monkeypatch.setenv("KORTEX_FEATURE_" + n, "1")
    almacen = Almacen(cifrar=cifrar, descifrar=descifrar)
    almacen.guardar({"acceso": jwt(time.time() + 3600), "id": None, "refresco": "R", "entrada": int(time.time())})
    vistas = []

    def responder(req: httpx.Request):
        vistas.append((req.method, req.url.path))
        return httpx.Response(200, json={"elementos": []})

    cli = Cliente(Sesion(cfg=config.cargar(), cognito=CognitoFalso(), almacen=almacen), transporte=httpx.MockTransport(responder),
                  dormir=lambda s: None)
    srv = server.crear_servidor(True, fabrica=lambda: cli)
    base = {"ambito": "c1:eq1", "cand": "semantica:1.2.0", "entidad": "EN-1", "afirmacion": "AF-1", "documento": "doc_abc123", "propuesta": "PRS-0123456789ab",
            "plan_id": "P1-r2", "limite_usd": 1.0}
    for (herr, accion), (metodo, ruta) in kb.OPERACIONES.items():
        vistas.clear()
        args = dict(base, accion=accion)
        if (herr, accion) == ("conocimiento", "grafo"):
            args["profundidad"] = 1
        asyncio.run(srv.call_tool(herr, args))
        datos = [v for v in vistas if not v[1].endswith(("/ambitos/nombres", "/knowledge/v1/me"))]
        esperada = re.sub(r"\{id\}", "[^/]+", ruta)
        assert datos and any(m == metodo and re.fullmatch(esperada, p) for m, p in datos), (herr, accion, datos, ruta)


R0_ME = {
    "usuario": "sub-1", "nombre": "Ana", "plataforma_admin": False,
    "ambitos": [{"ambito": "c1:eq1", "rol": "contribuidor", "via": "GRANT", "privado": False, "etiqueta": "CSC / Redes"},
                {"ambito": "c1:eq2", "rol": "lector", "via": "TRANSVERSAL", "privado": False, "etiqueta": "CSC / Otro"}],
    "capacidades": {"consultar": True, "cargar": True, "responder_dudas": True, "calidad": False, "gestionar_org": False},
    "transversal": {"activo": True, "alcance": "TRANSVERSAL_GOBIERNO", "desde": "2026-12-01", "hasta": None, "motivo": "gobierno",
                    "excluidos": [{"contrato": "c9", "equipo": "priv", "ambito": "c9:priv", "etiqueta": "Equipo privado"}],
                    "comparticion": "deny"},
    "comparticion": "deny", "release": "1.0.0", "componente": "kortex-knowledge-api", "version_api": "knowledge-api/1",
}


def test_me_de_r0_transversal_objeto_y_comparticion_aparte():
    from mcps.kortex_mcp.conocimiento import formato
    texto = formato.perfil(R0_ME)
    assert "Lectura transversal: activa desde 2026-12-01" in texto and "CSC / Redes" in texto
    assert "Equipo privado" in texto                                           # los excluidos se muestran como excluidos
    assert "deny" in texto.lower() or "compart" in texto.lower()
    antiguo = dict(R0_ME, transversal="deny")                                  # el contrato anterior (cadena) sigue entendiéndose
    antiguo.pop("comparticion")
    assert "Lectura transversal" not in formato.perfil(antiguo) or "no activa" in formato.perfil(antiguo)
    sin = dict(R0_ME, transversal={"activo": False, "excluidos": []})
    assert "no activa" in formato.perfil(sin)


def test_me_de_r0_en_la_linea_instalada():
    sys.path.insert(0, str(RAIZ / "continuidad" / "mcp"))
    from kortex_mcp.oficial import formato as F2
    from mcps.kortex_mcp.conocimiento import formato as F1
    assert F2.perfil(R0_ME) == F1.perfil(R0_ME)
