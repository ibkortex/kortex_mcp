"""Dobles comunes: configuración ficticia (ningún identificador real), JWT sintéticos, cifrado falso y transporte HTTP simulado.
Ninguna prueba usa la red, Cognito ni DPAPI reales."""
from __future__ import annotations

import base64
import json
import time

import httpx
import pytest

from mcps.kortex_mcp.conocimiento import config
from mcps.kortex_mcp.conocimiento.sesion import Almacen, Sesion

API = "https://api.prueba.invalid"
POOL = "zz-prueba-1_pool"
CLIENTE = "cliente-mcp-local-prueba"


def jwt(exp: float, sub: str = "sub-prueba", **extra) -> str:
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{b64({'alg': 'none'})}.{b64({'exp': int(exp), 'sub': sub, 'token_use': 'access', **extra})}.firma"


def cifrar(b: bytes) -> bytes:                                    # «cifrado» reversible de prueba (no es DPAPI)
    return b"PRUEBA:" + base64.b64encode(b[::-1])


def descifrar(b: bytes) -> bytes:
    assert b.startswith(b"PRUEBA:")
    return base64.b64decode(b[7:])[::-1]


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KORTEX_HOME", str(tmp_path / "kortex"))
    monkeypatch.delenv("KORTEX_CONFIG", raising=False)
    monkeypatch.delenv("KORTEX_ENTORNO", raising=False)
    monkeypatch.delenv("KORTEX_KNOWLEDGE_PREFIX", raising=False)
    monkeypatch.delenv("KORTEX_ACTUALIZACION_URL", raising=False)
    monkeypatch.setenv("KORTEX_API_URL", API)
    monkeypatch.setenv("KORTEX_COGNITO_POOL_ID", POOL)
    monkeypatch.setenv("KORTEX_COGNITO_CLIENT_ID", CLIENTE)
    monkeypatch.setenv("KORTEX_COGNITO_REGION", "zz-prueba-1")
    return tmp_path


@pytest.fixture
def sin_config(tmp_path, monkeypatch):
    monkeypatch.setenv("KORTEX_HOME", str(tmp_path / "kortex"))
    for v in ("KORTEX_CONFIG", "KORTEX_ENTORNO", "KORTEX_API_URL", "KORTEX_COGNITO_POOL_ID", "KORTEX_COGNITO_CLIENT_ID",
              "KORTEX_COGNITO_REGION"):
        monkeypatch.delenv(v, raising=False)
    return tmp_path


@pytest.fixture
def almacen(home):
    return Almacen(cifrar=cifrar, descifrar=descifrar)


class CognitoFalso:
    def __init__(self):
        self.refrescos, self.revocados = 0, []

    def refrescar(self, refresco, cfg):
        self.refrescos += 1
        return {"acceso": jwt(time.time() + 3600, n=self.refrescos), "id": None, "refresco": refresco}

    def revocar(self, refresco, cfg):
        self.revocados.append(refresco)


@pytest.fixture
def sesion(almacen):
    """Sesión con un token de acceso vigente y uno de refresco, guardados con el cifrado de prueba."""
    almacen.guardar({"acceso": jwt(time.time() + 3600), "id": None, "refresco": "REFRESCO-SECRETO", "entrada": int(time.time())})
    return Sesion(cfg=config.cargar(), cognito=CognitoFalso(), almacen=almacen)


class Backend:
    """Transporte httpx simulado: registra peticiones y responde con lo programado por ruta."""

    def __init__(self):
        self.peticiones: list[httpx.Request] = []
        self.respuestas: dict = {}
        self.cola: list = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.peticiones.append(request)
        if self.cola:
            r = self.cola.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return self.respuestas.get((request.method, request.url.path), httpx.Response(404, json={
            "error": "NO_ENCONTRADO", "mensaje": "no existe", "trace_id": "t-404"}))

    @property
    def transporte(self):
        return httpx.MockTransport(self)

    @property
    def ultima(self) -> httpx.Request:
        return self.peticiones[-1]


@pytest.fixture
def backend():
    return Backend()


@pytest.fixture
def cliente(sesion, backend):
    from mcps.kortex_mcp.conocimiento.cliente import Cliente
    return Cliente(sesion, transporte=backend.transporte, dormir=lambda s: None)
