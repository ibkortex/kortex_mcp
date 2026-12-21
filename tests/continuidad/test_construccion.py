"""Construcción reproducible de la versión puente (continuidad/tools/construir_puente.py) y verificación de la firma antes de publicar.
Sin red, sin KMS: la firma de prueba la hace una clave generada aquí."""
from __future__ import annotations

import importlib.util
import io
import json
import zipfile

import pytest

from conftest import CONT, distribucion_json, firmar, pem


def _modulo(nombre):
    spec = importlib.util.spec_from_file_location(nombre, CONT / "tools" / f"{nombre}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


B = _modulo("construir_puente")
V = _modulo("verificar_firma")


def config(claves, **pub):
    return {"distribucion": distribucion_json(claves),
            "publicacion": {"url_paquetes": "https://canal.prueba.invalid/mcp/v2/", **pub}}


def test_reproducible_y_con_el_formato_de_la_20261209(claves):
    a = B.construir(config(claves), "prueba-poc", ref="HEAD", fecha="20261222.0900")
    b = B.construir(config(claves), "prueba-poc", ref="HEAD", fecha="20261222.0900")
    assert a["_zip"] == b["_zip"] and a["zip_sha256"] == b["zip_sha256"] and a["_manifiesto"] == b["_manifiesto"]
    nombres = zipfile.ZipFile(io.BytesIO(a["_zip"])).namelist()
    assert all(n.startswith("KortexMCP/") for n in nombres)
    for imprescindible in ("VERSION.txt", "mcp/kortex.py", "mcp/kortex_mcp/servidor.py", "mcp/kortex_mcp/distribucion.json",
                           "mcp/requirements-hashes.txt", "instalar.ps1", "mcp/arrancar.ps1"):
        assert "KortexMCP/" + imprescindible in nombres
    assert not [n for n in nombres if n.endswith(("ORIGEN.md", ".local.json", ".ejemplo.json")) or "/tools/" in n or "/pruebas/" in n]
    m = json.loads(a["_manifiesto"])
    assert m["esquema"] == "kortex-mcp-manifest/2" and m["kid"] == "prueba-poc" and m["version"].startswith("20261222.0900-")
    assert m["url"] == "https://canal.prueba.invalid/mcp/v2/KortexMCP_" + m["version"] + ".zip" and len(a["_manifiesto"]) <= 4096
    z = zipfile.ZipFile(io.BytesIO(a["_zip"]))
    assert f"version: {m['version']}" in z.read("KortexMCP/VERSION.txt").decode()


def test_firma_de_prueba_verificada_con_el_anillo_del_paquete_y_la_clave_instalada(claves, tmp_path):
    o = B.construir(config(claves), "prueba-poc", ref="HEAD", fecha="20261222.0900", salida=tmp_path)
    d = tmp_path / o["version"]
    (d / "manifest.json.sig").write_bytes(firmar(claves["poc"], o["_manifiesto"]))
    (d / "poc.pem").write_text(pem(claves["poc"]))
    salida = V.verificar(d / o["zip"], o["_manifiesto"], (d / "manifest.json.sig").read_bytes(), (d / "poc.pem").read_bytes())
    assert "prueba-poc" in salida[0] and "primer salto" in salida[-1]
    assert "aws kms sign" in (d / "FIRMAR_Y_PUBLICAR.md").read_text(encoding="utf-8")
    with pytest.raises(Exception, match="ninguna clave vigente"):
        V.verificar(d / o["zip"], o["_manifiesto"], firmar(claves["ajena"], o["_manifiesto"]))
    with pytest.raises(Exception, match="kid del manifiesto"):                  # firmada con otra clave del anillo que la anunciada
        V.verificar(d / o["zip"], o["_manifiesto"], firmar(claves["oficial"], o["_manifiesto"]))
    o2 = B.construir(config(claves), "prueba-oficial", ref="HEAD", fecha="20261222.0900", salida=tmp_path / "b")
    with pytest.raises(Exception, match="instalaciones 20261209"):                # válida para el anillo nuevo, no para la 20261209
        V.verificar(tmp_path / "b" / o2["version"] / o2["zip"], o2["_manifiesto"], firmar(claves["oficial"], o2["_manifiesto"]),
                    (d / "poc.pem").read_bytes())


@pytest.mark.parametrize("cambio, motivo", [
    ({"kid": "prueba-revocada"}, "no es una clave activa"),
    ({"kid": "prueba-futura"}, "no es una clave activa"),
    ({"url_paquetes": "https://<host>/mcp/v2/"}, "marcador"),
    ({"api_url": "https://<api oficial>"}, "marcador"),
])
def test_no_construye_con_marcadores_ni_con_un_kid_que_no_firma(claves, cambio, motivo):
    cfg, kid = config(claves), cambio.get("kid", "prueba-poc")
    if "url_paquetes" in cambio:
        cfg["publicacion"]["url_paquetes"] = cambio["url_paquetes"]
    if "api_url" in cambio:
        cfg["distribucion"]["servicio"]["api_url"] = cambio["api_url"]
    with pytest.raises((B.Error, Exception), match=motivo):
        B.construir(cfg, kid, ref="HEAD", fecha="20261222.0900")


def test_no_construye_si_cambian_las_dependencias(claves, monkeypatch):
    original = B.ficheros_de

    def con_cambio(ref):
        f = original(ref)
        f["mcp/requirements.txt"] += b"httpx\n"
        return f
    monkeypatch.setattr(B, "ficheros_de", con_cambio)
    with pytest.raises(B.Error, match="REQUIERE_REINSTALACION"):
        B.construir(config(claves), "prueba-poc", ref="HEAD", fecha="20261222.0900")
