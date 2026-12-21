"""Línea de continuidad (continuidad/mcp, la versión puente del MCP instalado): dobles comunes. Ninguna prueba usa la red, Cognito,
DPAPI ni las carpetas reales del usuario (%USERPROFILE%\\.kortex): todo va a tmp_path. Ningún identificador real."""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

RAIZ = Path(__file__).resolve().parents[2]
CONT = RAIZ / "continuidad"
sys.path.insert(0, str(CONT / "mcp"))

REGION = "zz-prueba-1"
POOL = "zz-prueba-1_oficial"
CLIENTE = "clientemcplocalprueba"
EMISOR = f"https://cognito-idp.{REGION}.amazonaws.com/{POOL}"
API = "https://api.prueba.invalid"
CANAL = "https://canal.prueba.invalid"


def pem(clave) -> str:
    return clave.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def firmar(clave, datos: bytes) -> bytes:
    return base64.b64encode(clave.sign(datos, ec.ECDSA(hashes.SHA256())))


def jwt(exp: float, iss: str = EMISOR, client_id: str = CLIENTE, sub: str = "sub-prueba", **extra) -> str:
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return (f"{b64({'alg': 'none'})}.{b64({'exp': int(exp), 'iss': iss, 'client_id': client_id, 'sub': sub, 'token_use': 'access', **extra})}"
            ".firma")


def cifrar(b: bytes) -> bytes:                                    # «cifrado» reversible de prueba (no es DPAPI)
    return b"PRUEBA:" + base64.b64encode(b[::-1])


def descifrar(b: bytes) -> bytes:
    if not b.startswith(b"PRUEBA:"):
        raise ValueError("no es de prueba")
    return base64.b64decode(b[7:])[::-1]


@pytest.fixture
def claves():
    return {n: ec.generate_private_key(ec.SECP256R1()) for n in ("poc", "oficial", "revocada", "ajena")}


def distribucion_json(claves, **cambios) -> dict:
    d = {"esquema": "kortex-mcp-distribucion/1", "entorno": "prueba",
         "servicio": {"api_url": API, "knowledge_prefijo": "/knowledge/v1", "kb_prefijo": "/kb/v1", "contrato": "knowledge-api/1",
                      "web_url": "https://web.prueba.invalid"},
         "login": {"region": REGION, "pool_id": POOL, "cliente_id": CLIENTE},
         "canal": {"manifiesto": f"{CANAL}/mcp/v2/manifest.json", "paquetes": f"{CANAL}/mcp/"},
         "anillo": {"claves": [{"kid": "prueba-poc", "estado": "activa", "pem": pem(claves["poc"])},
                               {"kid": "prueba-oficial", "estado": "activa", "pem": pem(claves["oficial"])},
                               {"kid": "prueba-revocada", "estado": "activa", "pem": pem(claves["revocada"])},
                               {"kid": "prueba-futura", "estado": "prevista", "pem": "<PEM de la clave futura>"}],
                    "revocadas": [{"kid": "prueba-revocada", "motivo": "prueba"}]}}
    for k, v in cambios.items():
        d[k] = v
    return d


@pytest.fixture
def instalacion(tmp_path, monkeypatch, claves):
    """Una instalación del ZIP en tmp_path (VERSION.txt + .venv + mcp/) con su distribucion.json de prueba, y un %USERPROFILE%
    de prueba. Devuelve un objeto con las rutas y los módulos ya apuntando ahí."""
    from kortex_mcp import actualizacion, credenciales, distribucion
    inst, perfil = tmp_path / "KortexMCP", tmp_path / "usuario"
    (inst / ".venv").mkdir(parents=True)
    (inst / "mcp" / "kortex_mcp").mkdir(parents=True)
    for rel in actualizacion.REQUISITOS:
        (inst / rel).write_bytes((CONT / rel).read_bytes())
    (inst / "VERSION.txt").write_text("version: 20261221.1000-aaaaaaaaaaaa\ncommit: " + "a" * 40 + "\n", encoding="utf-8")
    f = inst / "mcp" / "kortex_mcp" / "distribucion.json"
    f.write_text(json.dumps(distribucion_json(claves)), encoding="utf-8")
    monkeypatch.setenv("USERPROFILE", str(perfil))
    monkeypatch.setenv("KORTEX_HOME", str(perfil / ".kortex"))
    monkeypatch.delenv("KORTEX_MCP_SIN_ACTUALIZAR", raising=False)
    monkeypatch.setattr(actualizacion, "RAIZ", inst)
    monkeypatch.setattr(actualizacion, "DIR", perfil / ".kortex" / "actualizaciones")
    monkeypatch.setattr(distribucion, "FICHERO", f)
    monkeypatch.setattr(credenciales, "dpapi_cifrar", cifrar)
    monkeypatch.setattr(credenciales, "dpapi_descifrar", descifrar)
    distribucion.olvidar()
    actualizacion._estado.update({"remota": None, "remota_bytes": None, "lista": None, "error": None, "avisado": {}, "codigo": None,
                                  "reinstalar": None, "http": None})
    yield type("Inst", (), {"raiz": inst, "perfil": perfil, "kortex": perfil / ".kortex", "dist": f, "claves": claves})
    distribucion.olvidar()
