"""Construcción por canal (construir_puente.py --canal) y firma con KMS por canal (firmar_puente.py), sin red ni AWS: la AWS CLI se
sustituye por un doble que usa una clave generada aquí."""
from __future__ import annotations

import base64
import importlib.util
import json
import sys
import types

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from conftest import CONT, distribucion_json, pem


def _modulo(nombre):
    sys.path.insert(0, str(CONT / "tools"))
    spec = importlib.util.spec_from_file_location(nombre, CONT / "tools" / f"{nombre}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


B = _modulo("construir_puente")
F = _modulo("firmar_puente")


def _canal(tmp_path, claves, nombre="dev"):
    canales = tmp_path / "canales"
    canales.mkdir(exist_ok=True)
    cfg = {"distribucion": distribucion_json(claves, entorno="dev"),
           "publicacion": {"url_paquetes": "https://canal.prueba.invalid/mcp/v2/", "s3_canal": "s3://cubo-prueba/mcp/v2/",
                           "kms_clave": "alias/firma-prueba", "perfil_aws": "perfil-prueba", "region_aws": "zz-prueba-1"}}
    (canales / f"{nombre}.local.json").write_text(json.dumps(cfg), encoding="utf-8")
    return canales, cfg


class AwsFalsa:
    """Doble de la AWS CLI: get-public-key y sign con una clave local."""

    def __init__(self, clave):
        self.clave, self.ordenes = clave, []

    def __call__(self, orden, **kw):
        self.ordenes.append(orden)
        if "get-public-key" in orden:
            der = self.clave.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
            return types.SimpleNamespace(returncode=0, stdout=base64.b64encode(der).decode() + "\n", stderr="")
        if "sign" in orden:
            ruta = orden[orden.index("--message") + 1].removeprefix("fileb://")
            datos = open(ruta, "rb").read()
            return types.SimpleNamespace(returncode=0, stdout=base64.b64encode(self.clave.sign(datos, ec.ECDSA(hashes.SHA256()))).decode(),
                                         stderr="")
        return types.SimpleNamespace(returncode=1, stdout="", stderr="orden inesperada")


def test_canal_lee_su_configuracion_y_separa_la_salida(tmp_path, claves):
    canales, cfg = _canal(tmp_path, claves)
    assert B.config_de_canal("dev", canales).name == "dev.local.json"
    with pytest.raises(B.Error, match="no existe la configuración del canal"):
        B.config_de_canal("prod", canales)
    with pytest.raises(B.Error, match="minúsculas"):
        B.config_de_canal("../dev", canales)
    o = B.construir(cfg, "prueba-poc", ref="HEAD", fecha="20261222.0900", salida=tmp_path / "salida", canal="dev")
    d = tmp_path / "salida" / "dev" / o["version"]
    assert (d / "construccion.json").is_file() and json.loads((d / "construccion.json").read_text(encoding="utf-8"))["canal"] == "dev"
    instr = (d / "FIRMAR_Y_PUBLICAR.md").read_text(encoding="utf-8")
    assert "--profile perfil-prueba --region zz-prueba-1" in instr and "firmar_puente.py --canal dev" in instr


def test_firma_solo_con_la_clave_kms_del_kid_y_verifica_antes_de_guardar(tmp_path, claves):
    canales, cfg = _canal(tmp_path, claves)
    o = B.construir(cfg, "prueba-poc", ref="HEAD", fecha="20261222.0900", salida=tmp_path / "salida", canal="dev")
    p = F.preparar("dev", None, tmp_path / "salida", canales)
    assert p["kid"] == "prueba-poc" and p["construccion"]["version"] == o["version"]
    ordenes = F.ordenes(p)
    assert ordenes["firmar"][1:5] == ["--profile", "perfil-prueba", "--region", "zz-prueba-1"]
    assert "ECDSA_SHA_256" in ordenes["firmar"] and "RAW" in ordenes["firmar"]
    with pytest.raises(F.Error, match="NO es la del kid"):                          # KMS de otro canal: no se firma
        F.firmar(p, ejecutar=AwsFalsa(claves["ajena"]))
    assert not (p["carpeta"] / "manifest.json.sig").exists()
    salida = F.firmar(p, pem(claves["poc"]).encode(), ejecutar=AwsFalsa(claves["poc"]))
    assert "primer salto" in " ".join(salida) and (p["carpeta"] / "manifest.json.sig").is_file()


def test_no_firma_una_construccion_de_otro_canal(tmp_path, claves):
    canales, cfg = _canal(tmp_path, claves)
    _canal(tmp_path, claves, "otro")
    B.construir(cfg, "prueba-poc", ref="HEAD", fecha="20261222.0900", salida=tmp_path / "salida", canal="dev")
    with pytest.raises(F.Error, match="no hay ninguna construcción"):
        F.preparar("otro", None, tmp_path / "salida", canales)
