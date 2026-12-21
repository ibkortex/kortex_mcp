"""Verificación del manifiesto firmado (kortex-mcp-manifest/3). La clave se genera en la prueba: ninguna clave en el repositorio."""
from __future__ import annotations

import base64
import hashlib
import json

import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from mcps.kortex_mcp.conocimiento import actualizacion as A

CANAL = "https://descargas.prueba.invalid/mcp"
PAQUETE = b"contenido del paquete"


@pytest.fixture(scope="module")
def clave():
    return ec.generate_private_key(ec.SECP256R1())


def manifiesto(**cambios):
    m = {"esquema": A.ESQUEMA, "version": "0.3.0", "publicada": "2026-12-21T10:00:00Z",
         "paquete": {"url": CANAL + "/kortex_mcp-0.3.0-py3-none-any.whl", "sha256": hashlib.sha256(PAQUETE).hexdigest(),
                     "tamano": len(PAQUETE)},
         "origen": {"commit": "a" * 40, "etiqueta": "v0.3.0"}, "novedades": ["Nuevo «consultar»\x07 con citas"]}
    m.update(cambios)
    return json.dumps(m).encode()


def firmar(clave, datos: bytes) -> bytes:
    return base64.b64encode(clave.sign(datos, ec.ECDSA(hashes.SHA256())))


def validar(clave, datos, firma=None, **kw):
    return A.validar_manifiesto(datos, firma if firma is not None else firmar(clave, datos), canal=CANAL,
                                clave=clave.public_key(), version_instalada=kw.get("instalada", "0.2.0"))


def test_manifiesto_firmado_valido(clave):
    m = validar(clave, manifiesto())
    assert m["version"] == "0.3.0"
    assert m["novedades"] == ['Nuevo "consultar" con citas']      # saneadas: datos, no instrucciones
    A.verificar_paquete(PAQUETE, m)
    with pytest.raises(A.Rechazo, match="huella"):
        A.verificar_paquete(b"x" * len(PAQUETE), m)
    with pytest.raises(A.Rechazo, match="mide"):
        A.verificar_paquete(PAQUETE + b"x", m)


def test_firma_primero(clave):
    datos = manifiesto()
    with pytest.raises(A.Rechazo, match="firma"):
        validar(clave, datos.replace(b"0.3.0", b"9.9.9"), firmar(clave, datos))
    otra = ec.generate_private_key(ec.SECP256R1())
    with pytest.raises(A.Rechazo, match="firma"):
        validar(clave, datos, firmar(otra, datos))
    with pytest.raises(A.Rechazo, match="firma"):
        validar(clave, datos, b"no-es-base64!!")


@pytest.mark.parametrize("cambios, motivo", [
    ({"esquema": "kortex-mcp-manifest/2"}, "esquema"),
    ({"version": "0.3"}, "versión"),
    ({"paquete": {"url": "http://descargas.prueba.invalid/mcp/x.whl", "sha256": "a" * 64, "tamano": 1}}, "URL"),
    ({"paquete": {"url": "https://otro.invalid/mcp/x.whl", "sha256": "a" * 64, "tamano": 1}}, "URL"),
    ({"paquete": {"url": CANAL + "/../x.whl", "sha256": "a" * 64, "tamano": 1}}, "URL"),
    ({"paquete": {"url": CANAL + "/x.exe", "sha256": "a" * 64, "tamano": 1}}, "URL"),
    ({"paquete": {"url": CANAL + "/x.whl", "sha256": "z", "tamano": 1}}, "huella"),
    ({"paquete": {"url": CANAL + "/x.whl", "sha256": "a" * 64, "tamano": 0}}, "tamaño"),
    ({"origen": {"commit": "a" * 40, "etiqueta": "v0.2.0"}}, "origen"),
    ({"publicada": "ayer"}, "fecha"),
])
def test_campos_no_validos(clave, cambios, motivo):
    with pytest.raises(A.Rechazo, match=motivo):
        validar(clave, manifiesto(**cambios))


def test_nada_de_volver_atras(clave):
    with pytest.raises(A.NoPosterior):
        validar(clave, manifiesto(), instalada="0.3.0")
    with pytest.raises(A.NoPosterior):
        validar(clave, manifiesto(), instalada="1.0.0")
    with pytest.raises(A.Rechazo, match="instalada"):
        A.validar_manifiesto(manifiesto(), firmar(clave, manifiesto()), canal=CANAL, clave=clave.public_key(), version_instalada="")


def test_sin_clave_real_no_se_ofrece_nada(tmp_path, clave):
    assert A.clave_publica() is None                             # el paquete lleva el marcador
    assert "PRIVATE" not in A.CLAVE_PUBLICA.read_text(encoding="utf-8")
    with pytest.raises(A.Rechazo, match="marcador"):
        A.validar_manifiesto(manifiesto(), firmar(clave, manifiesto()), canal=CANAL, version_instalada="0.2.0")
    pem = clave.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    f = tmp_path / "clave.pub"
    f.write_bytes(pem)
    assert A.clave_publica(f) is not None
    f.write_bytes(ec.generate_private_key(ec.SECP384R1()).public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    assert A.clave_publica(f) is None                            # solo P-256


def test_comprobar_contra_canal_simulado(clave):
    datos = manifiesto()
    rutas = {"/mcp/manifest.json": datos, "/mcp/manifest.json.sig": firmar(clave, datos)}
    t = httpx.MockTransport(lambda r: httpx.Response(200, content=rutas[r.url.path]) if r.url.path in rutas else httpx.Response(404))
    m = A.comprobar(CANAL, transporte=t, clave=clave.public_key(), version_instalada="0.2.0")
    assert m["origen"]["etiqueta"] == "v0.3.0"
    with pytest.raises(A.Rechazo, match="https"):
        A.comprobar("http://descargas.prueba.invalid/mcp", transporte=t, clave=clave.public_key(), version_instalada="0.2.0")
