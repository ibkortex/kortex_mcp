"""docs/herramientas.json (lista oficial de herramientas por cliente y perfil que muestra la web) coincide con el código registrado."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def _modulo():
    spec = importlib.util.spec_from_file_location("herramientas_doc", RAIZ / "tools" / "herramientas.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


H = _modulo()


def test_el_fichero_versionado_coincide_con_el_codigo():
    assert json.loads((RAIZ / "docs" / "herramientas.json").read_text(encoding="utf-8")) == H.generar(), \
        "docs/herramientas.json desactualizado: python tools/herramientas.py"


def test_contenido_minimo_sin_admin():
    d = H.generar()
    assert d["esquema"] == "kortex-mcp-herramientas/1"
    oficial, linea = d["clientes"]
    nombres = {p["id"]: [h["nombre"] for h in p["herramientas"]] for p in oficial["perfiles"]}
    assert nombres["clave_personal"] == ["list_collections", "retrieve"] and nombres["siempre"] == ["estado_sesion"]
    assert {"perfil", "consultar", "responder_duda"} <= set(nombres["login_oficial"])
    consulta = linea["perfiles"][0]
    assert len(consulta["herramientas"]) == 14 and [p["nombre"] for p in consulta["prompts"]] == ["revisar_mi_ficha",
                                                                                                    "contrastar_con_mi_contexto"]
    no_disp = {h["nombre"] for h in consulta["herramientas"] if not h["disponible_en_servicio_oficial"]}
    assert "valorar_respuesta" in no_disp and "consultar" not in no_disp and "evidencia_revision" not in no_disp
    assert [x["perfil"] for x in d["no_ofrecido"]] == ["admin", "ontology_manager_publicacion"]
    om = {h["nombre"]: h for h in oficial["perfiles"][2]["herramientas"] if "acciones" in h}
    assert set(om) == {"catalogos", "biblioteca", "propuestas", "laboratorio", "publicacion"}
    assert om["publicacion"]["acciones"] == ["listar", "estado", "preparar"]
    assert not {"publicar", "activar"} & {a for h in om.values() for a in h["acciones"]}
    texto = json.dumps(d, ensure_ascii=False)
    assert "kb-admin" not in texto and "cloudfront" not in texto.lower()
