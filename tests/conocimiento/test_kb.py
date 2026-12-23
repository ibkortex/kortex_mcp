"""S07 · conocimiento, KQE, calidad e impacto por MCP (kb.py), llamados por el protocolo del SDK contra un servicio simulado (sin red):
interruptores apagados por defecto (la lista de herramientas no cambia), rutas y parámetros del contrato, solo lectura, dos pasos y
límite de coste en el reanálisis, decisiones C3 y evaluación CEE apagadas hasta que la API exista, y la nota de alcance C6."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from mcp.server.mcpserver.exceptions import ToolError

from mcps.kortex_mcp import server
from mcps.kortex_mcp.conocimiento import kb as K

KB = "/kb/v1"
AMB = "c1:eq1"
PRS = "PRS-0123456789ab"


def _llamar(srv, nombre, /, **args):
    try:
        r = asyncio.run(srv.call_tool(nombre, args))
    except ToolError as e:
        return str(e), True
    return "".join(getattr(c, "text", "") for c in r.content), bool(getattr(r, "is_error", False) or getattr(r, "isError", False))


def _ok(cuerpo, codigo=200):
    return httpx.Response(codigo, json=cuerpo, headers={"X-Kortex-Release": "1.0.0"})


def _err(codigo, error, mensaje="x"):
    return httpx.Response(codigo, json={"error": error, "mensaje": mensaje, "trace_id": f"t-{codigo}"})


def _datos(backend):
    """Peticiones de datos (la consulta de nombres funcionales de ámbito —/ambitos/nombres y, sin ella, /me— va aparte)."""
    return [r for r in backend.peticiones if not r.url.path.endswith(("/ambitos/nombres", "/knowledge/v1/me"))]


def _ult(backend):
    return _datos(backend)[-1]


def _nombres(srv):
    return {t.name for t in asyncio.run(srv.list_tools())}


@pytest.fixture
def activar(monkeypatch):
    def _a(*nombres):
        for n in nombres:
            monkeypatch.setenv(f"KORTEX_FEATURE_{n}", "1")
    return _a


@pytest.fixture
def srv(cliente, activar):
    activar("MCP_CONOCIMIENTO", "MCP_CALIDAD", "MCP_SEE", "MCP_KQE_DECISIONES", "MCP_CEE")
    return server.crear_servidor(True, fabrica=lambda: cliente)


# ---------------------------------------------------------------------- interruptores
def test_apagado_por_defecto_no_cambia_la_lista(home, monkeypatch):
    for n in K.INTERRUPTORES:
        monkeypatch.delenv(f"KORTEX_FEATURE_{n}", raising=False)
    nombres = _nombres(server.crear_servidor(True))
    assert not nombres & set(K.HERRAMIENTAS)
    assert {"perfil", "consultar", "catalogos", "biblioteca", "laboratorio"} <= nombres


def test_cada_interruptor_registra_solo_lo_suyo(home, monkeypatch, activar):
    for n in K.INTERRUPTORES:
        monkeypatch.delenv(f"KORTEX_FEATURE_{n}", raising=False)
    activar("MCP_CALIDAD")
    assert _nombres(server.crear_servidor(True)) & set(K.HERRAMIENTAS) == {"calidad"}
    activar("MCP_CONOCIMIENTO")
    assert _nombres(server.crear_servidor(True)) & set(K.HERRAMIENTAS) == {"calidad", "conocimiento", "kqe"}
    activar("MCP_SEE")
    assert _nombres(server.crear_servidor(True)) & set(K.HERRAMIENTAS) == set(K.HERRAMIENTAS)


def test_interruptor_desde_la_configuracion(home, monkeypatch):
    for n in K.INTERRUPTORES:
        monkeypatch.delenv(f"KORTEX_FEATURE_{n}", raising=False)
    (home / "kortex").mkdir(parents=True, exist_ok=True)
    (home / "kortex" / "config.json").write_text(json.dumps({"funciones": ["MCP_CONOCIMIENTO", 7, "x"]}), encoding="utf-8")
    assert _nombres(server.crear_servidor(True)) & set(K.HERRAMIENTAS) == {"conocimiento", "kqe"}


def test_valores_falsos_no_activan(home, monkeypatch):
    for v in ("0", "", "no", "false", "off"):
        monkeypatch.setenv("KORTEX_FEATURE_MCP_CALIDAD", v)
        assert not K.interruptor_activo("MCP_CALIDAD")


def test_las_instrucciones_de_calidad_solo_con_interruptor(home, monkeypatch, activar):
    from mcps.kortex_mcp.conocimiento import herramientas
    for n in K.INTERRUPTORES:
        monkeypatch.delenv(f"KORTEX_FEATURE_{n}", raising=False)
    assert "no la evalúa" not in herramientas.instrucciones()
    activar("MCP_CALIDAD")
    assert "no la evalúa" in herramientas.instrucciones()


# ---------------------------------------------------------------------- conocimiento
def test_entidades_y_ficha(srv, backend):
    backend.respuestas[("GET", f"{KB}/entidades")] = _ok({"elementos": [{"id": "EN-0123456789ab", "nombre": "Sistema A", "ambito": AMB}]})
    texto, error = _llamar(srv, "conocimiento", accion="entidades", ambito=AMB, texto="sist", tipo="SISTEMA", limite=10)
    assert not error and "Sistema A" in texto and "ambito_nombre" in texto
    q = dict(_ult(backend).url.params)
    assert q == {"ambito": AMB, "q": "sist", "tipo": "SISTEMA", "limite": "10"} and _ult(backend).method == "GET"
    backend.respuestas[("GET", f"{KB}/entidades/EN-0123456789ab")] = _ok({"id": "EN-0123456789ab", "alias": ["SA"]})
    texto, error = _llamar(srv, "conocimiento", accion="entidad", entidad="EN-0123456789ab")
    assert not error and "SA" in texto


def test_grafo_profundidad_1_y_2(srv, backend):
    backend.respuestas[("GET", f"{KB}/grafo/entidad/EN-1")] = _ok({"nodos": [], "aristas": []})
    backend.respuestas[("GET", f"{KB}/grafo/vecindario/EN-1")] = _ok({"nodos": [], "truncado": False})
    _llamar(srv, "conocimiento", accion="grafo", entidad="EN-1")
    assert _ult(backend).url.path == f"{KB}/grafo/entidad/EN-1"
    _llamar(srv, "conocimiento", accion="grafo", entidad="EN-1", profundidad=2)
    assert _ult(backend).url.path == f"{KB}/grafo/vecindario/EN-1" and _ult(backend).url.params["profundidad"] == "2"
    texto, error = _llamar(srv, "conocimiento", accion="grafo", entidad="EN-1", profundidad=3)
    assert error and "profundidad" in texto


def test_afirmaciones_con_filtros_y_cursor(srv, backend):
    backend.respuestas[("GET", f"{KB}/afirmaciones")] = _ok({"elementos": [{"af": "AF-1", "estado": "CORROBORADO"}], "cursor": "abc"})
    texto, error = _llamar(srv, "conocimiento", accion="afirmaciones", ambito=AMB, entidad="EN-1", estado="CORROBORADO")
    assert not error and 'cursor="abc"' in texto
    assert dict(_ult(backend).url.params) == {"ambito": AMB, "entidad": "EN-1", "estado": "CORROBORADO", "limite": "50"}
    _llamar(srv, "conocimiento", accion="afirmaciones", cursor="abc", limite=5)
    assert _ult(backend).url.params["cursor"] == "abc" and _ult(backend).url.params["limite"] == "5"
    backend.respuestas[("GET", f"{KB}/afirmaciones/AF-1")] = _ok({"af": "AF-1", "citas": [{"documento": "doc_1", "segmento": "s-0001"}]})
    texto, _ = _llamar(srv, "conocimiento", accion="afirmacion", afirmacion="AF-1")
    assert "s-0001" in texto


def test_publicaciones_exigen_ambito(srv, backend):
    texto, error = _llamar(srv, "conocimiento", accion="publicaciones")
    assert error and "ambito" in texto and not _datos(backend)
    backend.respuestas[("GET", f"{KB}/publicaciones/actual")] = _ok({"version": 4})
    texto, error = _llamar(srv, "conocimiento", accion="publicacion_actual", ambito=AMB)
    assert not error and '"version": 4' in texto


def test_versiones_de_documento_usa_knowledge_api(srv, backend):
    backend.respuestas[("GET", "/knowledge/v1/documentos/doc_abc123/versiones")] = _ok({"versiones": [{"version_id": "v1"}]})
    texto, error = _llamar(srv, "conocimiento", accion="versiones_documento", documento="doc_abc123")
    assert not error and "v1" in texto


def test_identificadores_inyectados_se_rechazan_antes_de_la_red(srv, backend):
    for args in ({"accion": "entidad", "entidad": "../../x"}, {"accion": "entidad", "entidad": "EN-1/../me"},
                 {"accion": "afirmaciones", "ambito": "sin-dos-puntos"}, {"accion": "entidades", "tipo": "minusculas"}):
        texto, error = _llamar(srv, "conocimiento", **args)
        assert error and "formato" in texto
    assert not _datos(backend)


def test_la_identidad_no_es_un_parametro(srv):
    for t in asyncio.run(srv.list_tools()):
        if t.name in K.HERRAMIENTAS:
            props = set(t.input_schema["properties"])
            assert not props & {"usuario", "rol", "roles", "permisos", "grupos", "nivel", "ambitos", "lector"}, t.name


# ---------------------------------------------------------------------- KQE
def test_kqe_exige_ambito_y_lee(srv, backend):
    texto, error = _llamar(srv, "kqe", accion="estado")
    assert error and "ambito" in texto
    backend.respuestas[("GET", f"{KB}/kqe/estado")] = _ok({"ambito": AMB, "modo": "OBSERVE", "hallazgos": [{"dimension": "IDENTIDAD", "estado": "ABIERTO", "n": 3}]})
    texto, error = _llamar(srv, "kqe", accion="estado", ambito=AMB)
    assert not error and "OBSERVE" in texto
    backend.respuestas[("GET", f"{KB}/kqe/hallazgos")] = _ok({"elementos": [{"id": "H1"}]})
    _llamar(srv, "kqe", accion="hallazgos", ambito=AMB, dimension="IDENTIDAD", estado="ABIERTO")
    assert dict(_ult(backend).url.params) == {"ambito": AMB, "dim": "IDENTIDAD", "estado": "ABIERTO", "limite": "50"}
    for ruta, accion in (("correcciones", "correcciones"), ("ejecuciones", "ejecuciones")):
        backend.respuestas[("GET", f"{KB}/kqe/{ruta}")] = _ok({"elementos": []})
        _, error = _llamar(srv, "kqe", accion=accion, ambito=AMB)
        assert not error and _ult(backend).url.path == f"{KB}/kqe/{ruta}"


def test_kqe_sin_permiso_de_curacion_es_un_error_claro(srv, backend):
    backend.respuestas[("GET", f"{KB}/kqe/estado")] = _err(403, "NO_AUTORIZADO", "se necesita rol curador")
    texto, error = _llamar(srv, "kqe", accion="estado", ambito=AMB)
    assert error and "no tiene permiso" in texto and "t-403" in texto


def test_decisiones_c3_contra_el_contrato_de_s02(srv, backend):
    backend.respuestas[("GET", "/knowledge/v1/kqe/decisiones")] = _ok({"elementos": [{"id": "DK-1", "resultado": "REAFIRMADO", "modo": "OBSERVE"}]})
    texto, error = _llamar(srv, "kqe", accion="decisiones", ambito=AMB, resultado="REAFIRMADO")
    assert not error and "DK-1" in texto
    assert dict(_ult(backend).url.params) == {"ambito": AMB, "resultado": "REAFIRMADO", "limite": "50"}
    texto, error = _llamar(srv, "kqe", accion="decisiones", ambito=AMB, resultado="INVENTADO")
    assert error and "resultado" in texto
    assert set(K.RESULTADOS_KQE) == {"REAFIRMADO", "CORRECCION_ACREDITADA", "HIPOTESIS", "INFORMACION_INSUFICIENTE", "CONFLICTO",
                                     "DUDA_FUNCIONAL", "PROPUESTA_ONTOLOGICA", "PROPUESTA_SEMANTICA", "DEFECTO_TECNICO",
                                     "POSIBLE_PROBLEMA_GOBIERNO"}


def test_decisiones_apagadas_sin_su_interruptor_no_tocan_la_red(cliente, backend, activar, monkeypatch):
    monkeypatch.delenv("KORTEX_FEATURE_MCP_KQE_DECISIONES", raising=False)
    activar("MCP_CONOCIMIENTO")
    srv = server.crear_servidor(True, fabrica=lambda: cliente)
    texto, error = _llamar(srv, "kqe", accion="decisiones", ambito=AMB)
    assert not error and "no está activada" in texto and "MCP_KQE_DECISIONES" in texto and not _datos(backend)


def test_decisiones_cuando_el_servidor_aun_no_las_tiene(srv, backend):
    backend.respuestas[("GET", "/knowledge/v1/kqe/decisiones")] = _err(404, "NO_ENCONTRADO", "ruta desconocida")
    texto, error = _llamar(srv, "kqe", accion="decisiones", ambito=AMB)
    assert error and "No existe o no lo puedes ver" in texto


# ---------------------------------------------------------------------- calidad
def test_calidad_lectura_con_nota_de_alcance(srv, backend):
    backend.respuestas[("GET", f"{KB}/metricas")] = _ok({"clase": "OBSERVADA", "series": {}})
    texto, error = _llamar(srv, "calidad", accion="metricas", ambito=AMB, desde="2026-12-01T00:00:00Z")
    assert not error and "no es observable" in texto or "no es observable" in texto.replace("\n", " ")
    assert "respuesta que redacta un asistente externo" in texto
    backend.respuestas[("GET", f"{KB}/calidad")] = _ok({"ambito": AMB, "estado": "SIN_VERIFICACION"})
    texto, error = _llamar(srv, "calidad", accion="diagnostico", ambito=AMB)
    assert not error and "SIN_VERIFICACION" in texto and "asistente externo" in texto
    assert _llamar(srv, "calidad", accion="diagnostico")[1]


def test_gasto_y_errores(srv, backend):
    backend.respuestas[("GET", f"{KB}/gasto")] = _ok({"total_usd": 1.5})
    texto, error = _llamar(srv, "calidad", accion="gasto", dias=7)
    assert not error and _ult(backend).url.params["dias"] == "7"
    assert _llamar(srv, "calidad", accion="gasto", dias=0)[1]
    backend.respuestas[("GET", f"{KB}/operacion/errores")] = _ok({"elementos": []})
    assert not _llamar(srv, "calidad", accion="errores", ambito=AMB)[1]
    backend.respuestas[("GET", f"{KB}/gasto")] = _err(403, "NO_AUTORIZADO")
    assert _llamar(srv, "calidad", accion="gasto")[1]


def test_evaluacion_cee_501_hoy_y_apagada_sin_interruptor(srv, backend, cliente, activar, monkeypatch):
    backend.respuestas[("GET", f"{KB}/evaluacion")] = _err(501, "PENDIENTE", "función con contrato fijado y aún no operativa")
    texto, error = _llamar(srv, "calidad", accion="evaluacion", ambito=AMB)
    assert error and "aún no disponible" in texto and "PENDIENTE" in texto
    backend.peticiones.clear()
    monkeypatch.delenv("KORTEX_FEATURE_MCP_CEE", raising=False)
    srv2 = server.crear_servidor(True, fabrica=lambda: cliente)
    texto, error = _llamar(srv2, "calidad", accion="evaluacion")
    assert not error and "no está activada" in texto and not _datos(backend)


# ---------------------------------------------------------------------- SEE
VISTA = {"contrato": "see-impacto/1", "plan_id": "P1", "huella": "abc", "ambito": AMB,
         "clases": [{"clase": "REINTERPRETACION", "documentos": 3, "acciones": []}, {"clase": "INCIERTO", "documentos": 1, "acciones": []}],
         "objetos_afectados": {"documentos": [{"doc": f"doc_{i:04d}", "clase": "REINTERPRETACION", "certeza": "EXACTA"} for i in range(45)],
                               "documentos_total": 45, "truncado": False, "entidades": 7},
         "incertidumbre": {"requiere_decision": True, "documentos_inciertos": 1, "elementos": [{"elemento": "T9", "motivo": "sin ancla"}]},
         "conceptos_nuevos": [], "reproceso": {"llamadas_modelo_deterministas": 0, "coste_estimado": {"estado": "NO_EVALUADO", "usd": None}},
         "resumen": {"universo": 238, "sin_impacto": 193, "fraccion_afectada": 0.19, "masivo": False}, "autorizable": False}


def test_impacto_entre_versiones_contrato_see_impacto_1(srv, backend):
    backend.respuestas[("GET", f"{KB}/ontologia/impacto")] = _ok(VISTA)
    texto, error = _llamar(srv, "see", accion="impacto", ambito=AMB, ref="ontologia:2.2.0,semantica:1.1.1", cand="semantica:1.2.0")
    assert not error and "see-impacto/1" in texto and "REINTERPRETACION" in texto
    req = _ult(backend)
    assert req.method == "GET" and dict(req.url.params) == {"ambito": AMB, "ref": "ontologia:2.2.0,semantica:1.1.1", "cand": "semantica:1.2.0"}
    assert "doc_0029" in texto and "doc_0030" not in texto                           # solo los primeros 30
    assert "Se enseñan 30 de 45" in texto and "INCIERTOS" in texto and "No evaluado" in texto
    assert "sin ancla" in texto


def test_impacto_valida_antes_de_la_red(srv, backend):
    for args in ({"ambito": AMB, "cand": "otra:1.0"}, {"ambito": AMB, "cand": "semantica:1.2.0", "ref": "../x"},
                 {"cand": "semantica:1.2.0"}, {"ambito": "sin-dos-puntos", "cand": "semantica:1.2.0"}):
        texto, error = _llamar(srv, "see", accion="impacto", **args)
        assert error, args
    assert not _datos(backend)


@pytest.mark.parametrize("codigo", [404, 501])
def test_impacto_no_disponible_no_rompe(srv, backend, codigo):
    backend.respuestas[("GET", f"{KB}/ontologia/impacto")] = _err(codigo, "NO_ENCONTRADO" if codigo == 404 else "PENDIENTE")
    texto, error = _llamar(srv, "see", accion="impacto", ambito=AMB, cand="semantica:1.2.0")
    assert not error and texto.startswith("No disponible") and "no hay que inventar el impacto" in texto


def test_impacto_otros_errores_si_son_errores(srv, backend):
    backend.respuestas[("GET", f"{KB}/ontologia/impacto")] = _err(403, "NO_AUTORIZADO")
    texto, error = _llamar(srv, "see", accion="impacto", ambito=AMB, cand="semantica:1.2.0")
    assert error and "no tiene permiso" in texto


def test_impacto_de_una_propuesta_sigue_siendo_solo_lectura(srv, backend):
    backend.respuestas[("GET", f"{KB}/ontologia/propuestas/{PRS}/impacto")] = _ok({"propuesta": PRS, "plan": {"afirmaciones": 12}})
    for accion in ("impacto_propuesta", "impacto"):                                    # «impacto» con solo propuesta equivale
        texto, error = _llamar(srv, "see", accion=accion, propuesta=PRS, ambito=AMB)
        assert not error and "12" in texto and "nada se ha ejecutado" in texto
        assert _ult(backend).method == "GET" and _ult(backend).url.params["ambito"] == AMB
    assert _llamar(srv, "see", accion="impacto_propuesta", propuesta="PRS-malo")[1]


ESTADO_SEE = {"ambito": AMB, "puntero": {"ontologia": "2.2.0", "semantica": "1.1.1"}, "planes": [{"plan_id": "P1-r2", "estado": "CALCULADO"}],
              "pendientes": {"s01": 0, "kqe": 2}}


def test_see_estado_es_get_de_solo_lectura_con_ambito(srv, backend):
    backend.respuestas[("GET", f"{KB}/see/estado")] = _ok(ESTADO_SEE)
    texto, error = _llamar(srv, "see", accion="estado", ambito=AMB)
    assert not error and "P1-r2" in texto and "2.2.0" in texto and "Solo lectura" in texto
    req = _ult(backend)
    assert req.method == "GET" and req.url.path == f"{KB}/see/estado" and dict(req.url.params) == {"ambito": AMB}
    assert not req.content and "idempotency-key" not in {k.lower() for k in req.headers}


def test_see_plan_pide_el_plan_del_ambito(srv, backend):
    backend.respuestas[("GET", f"{KB}/see/planes/P1-r2")] = _ok({"plan_id": "P1-r2", "huella_plan": "abc", "estado": "CALCULADO"})
    texto, error = _llamar(srv, "see", accion="plan", ambito=AMB, plan_id="P1-r2")
    assert not error and "huella_plan" in texto and "Plan P1-r2" in texto
    req = _ult(backend)
    assert req.method == "GET" and req.url.path == f"{KB}/see/planes/P1-r2" and dict(req.url.params) == {"ambito": AMB}


def test_see_estado_y_plan_validan_antes_de_la_red(srv, backend):
    for args in ({"accion": "estado"}, {"accion": "estado", "ambito": "sin-dos-puntos"}, {"accion": "plan", "ambito": AMB},
                 {"accion": "plan", "ambito": AMB, "plan_id": "../x"}, {"accion": "plan", "ambito": AMB, "plan_id": "a/b"},
                 {"accion": "plan", "plan_id": "P1"}):
        assert _llamar(srv, "see", **args)[1], args
    assert not _datos(backend)


@pytest.mark.parametrize("accion,args,ruta", [("estado", {}, f"{KB}/see/estado"), ("plan", {"plan_id": "P1"}, f"{KB}/see/planes/P1")])
@pytest.mark.parametrize("codigo", [404, 501])
def test_see_lectura_no_disponible_no_rompe(srv, backend, accion, args, ruta, codigo):
    backend.respuestas[("GET", ruta)] = _err(codigo, "NO_ENCONTRADO" if codigo == 404 else "PENDIENTE")
    texto, error = _llamar(srv, "see", accion=accion, ambito=AMB, **args)
    assert not error and texto.startswith("No disponible") and "no hay que suponerlo" in texto


def test_see_lectura_permisos_los_decide_el_servidor(srv, backend):
    backend.respuestas[("GET", f"{KB}/see/estado")] = _err(403, "NO_AUTORIZADO")
    texto, error = _llamar(srv, "see", accion="estado", ambito=AMB)
    assert error and "no tiene permiso" in texto
    req = _ult(backend)
    assert not {"identidad", "rol", "roles", "usuario", "user"} & set(dict(req.url.params))        # el cliente no manda identidad


def test_see_no_ofrece_importar_activar_publicar_ni_revertir(srv):
    esquema = next(t for t in asyncio.run(srv.list_tools()) if t.name == "see").input_schema
    acciones = set(esquema["properties"]["accion"]["enum"])
    assert {"estado", "plan"} <= acciones
    for prohibida in ("importar", "importar_version", "activar", "publicar", "revertir", "reanalizar"):
        assert prohibida not in acciones
    assert not [k for k in K.OPERACIONES if k[0] == "see" and k[1] in ("importar", "activar", "publicar", "revertir")]


def test_reanalisis_dos_pasos_con_limite_de_coste(srv, backend):
    ruta = f"{KB}/ontologia/propuestas/{PRS}/reanalisis"
    backend.respuestas[("POST", ruta)] = _ok({"estado": "SOLICITADO"}, 202)
    texto, error = _llamar(srv, "see", accion="reanalisis", propuesta=PRS, ambito=AMB)
    assert error and "limite_usd" in texto and not _datos(backend)
    texto, error = _llamar(srv, "see", accion="reanalisis", propuesta=PRS, ambito=AMB, limite_usd=2.5)
    assert not error and "Previsualización" in texto and not _datos(backend)
    codigo = texto.split('confirmar="')[1].split('"')[0]
    texto, error = _llamar(srv, "see", accion="reanalisis", propuesta=PRS, ambito=AMB, limite_usd=2.5, confirmar="00000000")
    assert error and "no corresponde" in texto and not _datos(backend)
    texto, error = _llamar(srv, "see", accion="reanalisis", propuesta=PRS, ambito=AMB, limite_usd=2.5, confirmar=codigo)
    assert not error and "SOLICITADO" in texto
    req = _ult(backend)
    assert req.method == "POST" and json.loads(req.content) == {"ambito": AMB, "limite_usd": 2.5}
    clave = req.headers["Idempotency-Key"]
    _llamar(srv, "see", accion="reanalisis", propuesta=PRS, ambito=AMB, limite_usd=2.5, confirmar=codigo)
    assert _ult(backend).headers["Idempotency-Key"] == clave            # un reintento no duplica


def test_reanalisis_aun_no_disponible(srv, backend):
    ruta = f"{KB}/ontologia/propuestas/{PRS}/reanalisis"
    backend.respuestas[("POST", ruta)] = _err(501, "PENDIENTE", "preparado")
    previa, _ = _llamar(srv, "see", accion="reanalisis", propuesta=PRS, ambito=AMB, limite_usd=1)
    codigo = previa.split('confirmar="')[1].split('"')[0]
    texto, error = _llamar(srv, "see", accion="reanalisis", propuesta=PRS, ambito=AMB, limite_usd=1, confirmar=codigo)
    assert error and "aún no disponible" in texto


def test_no_se_expone_publicar_ni_activar_en_ninguna_herramienta_nueva(srv):
    for t in asyncio.run(srv.list_tools()):
        if t.name in K.HERRAMIENTAS:
            acciones = set(t.input_schema["properties"]["accion"]["enum"])
            assert not acciones & {"aprobar", "rechazar_version", "publicar", "activar", "revertir", "definir_kpi"}, t.name


def test_el_cliente_acota_las_rutas_de_kb(cliente):
    for mala in ("/me", "/kb/v1/../x", "/kb/v1//x", "/otra/v1/x", "kb/v1/x"):
        with pytest.raises(Exception):
            cliente.kb("GET", mala)
