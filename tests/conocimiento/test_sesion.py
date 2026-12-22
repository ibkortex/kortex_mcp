"""Login SRP + TOTP con dobles (sin Cognito real), almacén cifrado, refresco, logout y ausencia de secretos en la salida."""
from __future__ import annotations

import logging
import time

import pytest
from conftest import CLIENTE, POOL, CognitoFalso, cifrar, descifrar, jwt
from pycognito.exceptions import SoftwareTokenMFAChallengeException

from mcps.kortex_mcp import cli
from mcps.kortex_mcp.conocimiento import config, credenciales, sesion as S

CLAVE = "Contraseña-Secreta-123"
ACCESO = jwt(time.time() + 3600, sub="sub-ana")
REFRESCO = "REFRESCO-SECRETO-XYZ"


class IdpFalso:
    def __init__(self):
        self.llamadas = []

    def respond_to_auth_challenge(self, **kw):
        self.llamadas.append(("respond", kw))
        if kw["ChallengeResponses"]["SOFTWARE_TOKEN_MFA_CODE"] != "123456":
            e = Exception("x")
            e.response = {"Error": {"Code": "CodeMismatchException"}}
            raise e
        return {"AuthenticationResult": {"AccessToken": ACCESO, "IdToken": jwt(time.time() + 3600, email="ana@example.com"),
                                         "RefreshToken": REFRESCO}}

    def initiate_auth(self, **kw):
        self.llamadas.append(("refresh", kw))
        return {"AuthenticationResult": {"AccessToken": jwt(time.time() + 3600, sub="sub-ana", n=2)}}

    def revoke_token(self, **kw):
        self.llamadas.append(("revoke", kw))


def srp_con_mfa(registro):
    class SRP:
        def __init__(self, **kw):
            registro.append(kw)

        def authenticate_user(self):
            raise SoftwareTokenMFAChallengeException("mfa", {"ChallengeName": "SOFTWARE_TOKEN_MFA", "Session": "ses",
                                                             "ChallengeParameters": {"USER_ID_FOR_SRP": "ana"}})
    return SRP


def srp_mfa_setup():
    class SRP:
        def __init__(self, **kw):
            pass

        def authenticate_user(self):
            return {"ChallengeName": "MFA_SETUP"}
    return SRP


def test_login_srp_totp_guarda_tokens_cifrados_sin_contrasena(almacen):
    idp, reg = IdpFalso(), []
    r = S.entrar("ana", CLAVE, lambda: "123456", cfg=config.cargar(), cognito=S.Cognito(idp=idp, srp=srp_con_mfa(reg)),
                 almacen=almacen)
    assert r["usuario"] == "ana@example.com"
    assert reg[0]["pool_id"] == POOL and reg[0]["client_id"] == CLIENTE and reg[0]["client"] is idp
    (_, kw), = idp.llamadas
    assert kw["ClientId"] == CLIENTE and kw["ChallengeName"] == "SOFTWARE_TOKEN_MFA" and "SECRET_HASH" not in kw["ChallengeResponses"]
    crudo = almacen.fichero.read_bytes()
    assert crudo.startswith(b"PRUEBA:")                          # cifrado (doble), nunca en claro
    for secreto in (CLAVE, ACCESO, REFRESCO):
        assert secreto.encode() not in crudo
    t = almacen.leer()
    assert t["acceso"] == ACCESO and t["refresco"] == REFRESCO and CLAVE not in str(t)


def test_codigo_incorrecto_no_guarda_nada(almacen):
    with pytest.raises(S.ErrorKortex, match="Código incorrecto"):
        S.entrar("ana", CLAVE, lambda: "000000", cfg=config.cargar(), cognito=S.Cognito(idp=IdpFalso(), srp=srp_con_mfa([])),
                 almacen=almacen)
    assert not almacen.fichero.exists()


def test_codigo_mal_formado_y_alta_totp_pendiente(almacen):
    with pytest.raises(S.ErrorKortex, match="6 dígitos"):
        S.entrar("ana", CLAVE, lambda: "12ab", cfg=config.cargar(), cognito=S.Cognito(idp=IdpFalso(), srp=srp_con_mfa([])),
                 almacen=almacen)
    with pytest.raises(S.ErrorKortex, match="aplicación de autenticación"):
        S.entrar("ana", CLAVE, lambda: "123456", cfg=config.cargar(), cognito=S.Cognito(idp=IdpFalso(), srp=srp_mfa_setup()),
                 almacen=almacen)


def test_fuera_de_windows_falla_cerrado(home, monkeypatch):
    monkeypatch.setattr(credenciales, "disponible", lambda: False)
    llamado = []
    with pytest.raises(S.ErrorKortex, match="almacén seguro"):
        S.entrar("ana", CLAVE, lambda: llamado.append(1) or "123456", cfg=config.cargar(),
                 cognito=S.Cognito(idp=IdpFalso(), srp=srp_con_mfa([])))
    assert llamado == []                                          # ni siquiera se intenta el login
    with pytest.raises(credenciales.AlmacenNoDisponible):
        credenciales.cifrar(b"x")
    assert not (config.carpeta() / S.FICHERO_SESION).exists()


def test_refresco_y_caducidad_de_30_dias(almacen):
    reloj = [time.time()]
    almacen.guardar({"acceso": jwt(reloj[0] - 10), "refresco": REFRESCO, "entrada": int(reloj[0] - 86400)})
    idp = IdpFalso()
    s = S.Sesion(cfg=config.cargar(), cognito=S.Cognito(idp=idp), almacen=almacen, reloj=lambda: reloj[0])
    nuevo = s.token()
    assert idp.llamadas[0][0] == "refresh" and idp.llamadas[0][1]["ClientId"] == CLIENTE
    assert almacen.leer()["acceso"] == nuevo and almacen.leer()["refresco"] == REFRESCO
    reloj[0] += 31 * 86400                                        # pasado el refresco: hay que repetir el login
    with pytest.raises(S.SesionCaducada, match="kortex-mcp login"):
        s.token(forzar=True)


def test_logout_revoca_y_purga(almacen):
    almacen.guardar({"acceso": ACCESO, "refresco": REFRESCO, "entrada": int(time.time())})
    cog = CognitoFalso()
    assert S.cerrar(cfg=config.cargar(), cognito=cog, almacen=almacen) is True
    assert cog.revocados == [REFRESCO]
    assert not almacen.fichero.exists()
    assert S.cerrar(cfg=config.cargar(), cognito=cog, almacen=almacen) is False


def test_fichero_ilegible_equivale_a_sin_sesion(almacen):
    almacen.fichero.write_bytes(b"basura")
    assert almacen.leer() is None


def test_cli_login_no_imprime_ni_registra_secretos(home, monkeypatch, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    idp = IdpFalso()
    cognito, almacen = S.Cognito, S.Almacen
    monkeypatch.setattr(S, "Cognito", lambda: cognito(idp=idp, srp=srp_con_mfa([])))
    monkeypatch.setattr(S, "Almacen", lambda: almacen(cifrar=cifrar, descifrar=descifrar))
    respuestas = iter(["ana", "123456"])
    assert cli._login(entrada=lambda _p: next(respuestas), clave_oculta=lambda _p: CLAVE) == 0
    salida = capsys.readouterr()
    todo = salida.out + salida.err + caplog.text
    for secreto in (CLAVE, ACCESO, REFRESCO, "123456"):
        assert secreto not in todo
    assert "renovable hasta" in salida.out
