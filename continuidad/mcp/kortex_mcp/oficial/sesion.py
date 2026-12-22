"""Login OFICIAL de Kortex desde la línea instalada (versión puente) e invalidación segura de las sesiones de la PoC.

Un solo login, como en el MCP oficial (mcps/kortex_mcp/conocimiento/sesion.py): SRP (USER_SRP_AUTH) + el código de 6 dígitos de la
aplicación de autenticación (reto SOFTWARE_TOKEN_MFA) contra el pool OFICIAL con el cliente PÚBLICO «mcp-local» (sin secreto, llamadas
sin firmar). Pool, cliente y región salen de la configuración de distribución firmada (distribucion.json), nunca del código.
- La contraseña NO se guarda: se pide en la terminal, se usa para SRP y se descarta.
- La sesión vive del token de refresco (30 días desde el login). Al caducar, hay que repetir el login.
- Si la cuenta aún no tiene el TOTP dado de alta (reto MFA_SETUP), se pide entrar antes en la web oficial (allí se da de alta).
- Los tokens se guardan cifrados con DPAPI en %USERPROFILE%\\.kortex\\<entorno>\\sesion.dpapi (la misma ruta que el MCP oficial).

Sesiones de la PoC (%USERPROFILE%\\.kortex\\sesion_<perfil>_<cuenta>.json, de las versiones anteriores a la puente): su emisor no es el
pool oficial, así que NUNCA se envían al servicio oficial; las herramientas piden un login nuevo. Al completar el login oficial se
invalidan de forma segura: se revoca su token de refresco en el Cognito que lo emitió (RevokeToken; región y cliente salen del propio
token, sin valores de la PoC en el código) y se sobrescribe y borra SOLO ese fichero de sesión. Nada más se borra (ni la ficha local, ni
las revisiones, ni la caché, ni el registro de usuario). Ningún token se imprime, se registra ni se devuelve a las herramientas."""
from __future__ import annotations

import base64
import json
import os
import re
import sys
import time
from pathlib import Path

from .. import config, credenciales, distribucion

REFRESCO_S = 30 * 86400
MARGEN_S = 60
FICHERO_SESION = "sesion.dpapi"
CODIGO = re.compile(r"\d{6}")
SESION_POC = re.compile(r"^sesion_(consulta|admin)_(ingesta|kb)\.json$")
EMISOR = re.compile(r"^https://cognito-idp\.([a-z]{2}-[a-z]+-\d)\.amazonaws\.com/[a-z]{2}-[a-z]+-\d_[A-Za-z0-9]+$")


class ErrorKortex(Exception):
    """Error con un mensaje en español listo para enseñar (sin secretos)."""

    def __init__(self, mensaje, estado=None, codigo=None, trace_id=None):
        super().__init__(mensaje)
        self.estado, self.codigo, self.trace_id = estado, codigo, trace_id


class SesionCaducada(ErrorKortex):
    pass


def orden_login() -> str:
    """La orden exacta de ESTA instalación (la persona la ejecuta en su terminal, nunca en el chat)."""
    raiz = Path(__file__).resolve().parents[3]
    py = raiz / ".venv" / "Scripts" / "python.exe"
    return f'& "{py if py.exists() else Path(sys.executable)}" "{raiz / "mcp" / "kortex.py"}" login'


def _web() -> str:
    try:
        w = distribucion.cargar().web_url
    except distribucion.Invalida:
        w = None
    return f"la web oficial de Kortex ({w})" if w else "la web oficial de Kortex"


def alta_totp() -> str:
    return (f"Tu cuenta todavía no tiene dada de alta la aplicación de autenticación. Entra primero en {_web()} con este usuario: allí "
            "se da de alta (código QR). Después repite el login aquí.")


def reclamaciones(jwt: str) -> dict:
    """Claims del JWT SIN verificar: solo para caducidad, emisor y `sub` locales. Quien valida es el autorizador de la API."""
    try:
        cuerpo = jwt.split(".")[1]
        datos = json.loads(base64.urlsafe_b64decode(cuerpo + "=" * (-len(cuerpo) % 4)))
        return datos if isinstance(datos, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def caducidad(jwt: str) -> int:
    try:
        return int(reclamaciones(jwt).get("exp") or 0)
    except (TypeError, ValueError):
        return 0


def usuario_visible(t: dict | None) -> str | None:
    t = t or {}
    c = reclamaciones(t.get("id") or "") or reclamaciones(t.get("acceso") or "")
    return c.get("email") or c.get("cognito:username") or c.get("username")


def _motivo_cognito(e) -> str:
    cod = getattr(e, "response", {}).get("Error", {}).get("Code") if hasattr(e, "response") else type(e).__name__
    return {"NotAuthorizedException": "Usuario o contraseña incorrectos, o la sesión ya no vale.",
            "UserNotFoundException": "Usuario o contraseña incorrectos.",
            "PasswordResetRequiredException": "La cuenta tiene que restablecer la contraseña desde la web oficial.",
            "TooManyRequestsException": "Cognito pide esperar: demasiados intentos seguidos."}.get(
        cod, f"Cognito ha respondido con un error ({cod}).")


def _idp(region: str):
    import boto3
    from botocore import UNSIGNED
    from botocore.config import Config
    return boto3.client("cognito-idp", region_name=region, config=Config(signature_version=UNSIGNED, retries={"max_attempts": 3}))


# ====================================================================== Cognito oficial (SRP + TOTP, cliente público)
class Cognito:
    def __init__(self, idp=None):
        self._fijo = idp

    def idp(self, region):
        return self._fijo if self._fijo is not None else _idp(region)

    def entrar(self, usuario: str, clave: str, dist, pedir_codigo=None) -> dict:
        from pycognito.aws_srp import AWSSRP, ForceChangePasswordException
        from pycognito.exceptions import SMSMFAChallengeException, SoftwareTokenMFAChallengeException
        idp = self.idp(dist.region)
        try:
            r = AWSSRP(username=usuario, password=clave, pool_id=dist.pool_id, client_id=dist.cliente_id, client=idp).authenticate_user()
        except ForceChangePasswordException:
            raise ErrorKortex(f"La cuenta tiene que cambiar la contraseña temporal: entra una vez en {_web()} y vuelve a hacer login "
                              "aquí.") from None
        except SoftwareTokenMFAChallengeException as e:
            r = self._codigo_totp(idp, usuario, dist, e.get_tokens(), pedir_codigo)
        except SMSMFAChallengeException:
            raise ErrorKortex("Cognito pide un código por SMS, que Kortex no usa: avisa al equipo de Kortex.") from None
        except ErrorKortex:
            raise
        except Exception as e:  # noqa: BLE001
            raise ErrorKortex(_motivo_cognito(e)) from None
        if r.get("ChallengeName") == "MFA_SETUP":
            raise ErrorKortex(alta_totp())
        a = r.get("AuthenticationResult") or {}
        if not a.get("AccessToken"):
            raise ErrorKortex(f"Cognito pide un paso extra ({r.get('ChallengeName')}); entra una vez en {_web()} y repite el login.")
        return {"acceso": a["AccessToken"], "id": a.get("IdToken"), "refresco": a.get("RefreshToken")}

    @staticmethod
    def _codigo_totp(idp, usuario, dist, reto, pedir_codigo) -> dict:
        if pedir_codigo is None:
            raise ErrorKortex("Cognito pide el código de tu aplicación de autenticación: haz el login en tu terminal: " + orden_login())
        codigo = str(pedir_codigo() or "").strip().replace(" ", "")
        if not CODIGO.fullmatch(codigo):
            raise ErrorKortex("El código son 6 dígitos de tu aplicación de autenticación.")
        nombre = (reto.get("ChallengeParameters") or {}).get("USER_ID_FOR_SRP") or usuario
        try:
            return idp.respond_to_auth_challenge(ClientId=dist.cliente_id, ChallengeName="SOFTWARE_TOKEN_MFA", Session=reto.get("Session"),
                                                 ChallengeResponses={"USERNAME": nombre, "SOFTWARE_TOKEN_MFA_CODE": codigo})
        except Exception as e:  # noqa: BLE001
            cod = getattr(e, "response", {}).get("Error", {}).get("Code") if hasattr(e, "response") else type(e).__name__
            if cod in ("CodeMismatchException", "ExpiredCodeException", "NotAuthorizedException"):
                raise ErrorKortex("Código incorrecto o caducado: espera al siguiente código y repite el login.") from None
            raise ErrorKortex(_motivo_cognito(e)) from None

    def refrescar(self, refresco: str, dist) -> dict:
        try:
            a = self.idp(dist.region).initiate_auth(AuthFlow="REFRESH_TOKEN_AUTH", ClientId=dist.cliente_id,
                                                    AuthParameters={"REFRESH_TOKEN": refresco})["AuthenticationResult"]
        except Exception as e:  # noqa: BLE001
            raise SesionCaducada(_motivo_cognito(e)) from None
        return {"acceso": a["AccessToken"], "id": a.get("IdToken"), "refresco": a.get("RefreshToken") or refresco}

    def revocar(self, refresco: str, cliente_id: str, region: str) -> None:
        self.idp(region).revoke_token(Token=refresco, ClientId=cliente_id)


# ====================================================================== almacén cifrado (uno por entorno)
class Almacen:
    def __init__(self, fichero=None, cifrar=None, descifrar=None):
        self._fichero = fichero
        self.cifrar = cifrar or credenciales.dpapi_cifrar
        self.descifrar = descifrar or credenciales.dpapi_descifrar

    @property
    def fichero(self) -> Path:
        if self._fichero:
            return Path(self._fichero)
        d = config.carpeta() / distribucion.cargar().entorno
        d.mkdir(parents=True, exist_ok=True)
        return d / FICHERO_SESION

    def guardar(self, t: dict) -> None:
        datos = self.cifrar(json.dumps(t).encode("utf-8"))
        tmp = self.fichero.with_name(self.fichero.name + ".tmp")
        tmp.write_bytes(datos)
        tmp.replace(self.fichero)

    def leer(self) -> dict | None:
        try:
            f = self.fichero
            if not f.exists():
                return None
            t = json.loads(self.descifrar(f.read_bytes()).decode("utf-8"))
        except Exception:  # noqa: BLE001 — otra cuenta, fuera de Windows, sin configuración o dañado: hay que repetir el login
            return None
        return t if isinstance(t, dict) and t.get("acceso") else None

    def purgar(self) -> bool:
        return _purgar(self.fichero)


def _purgar(f: Path) -> bool:
    """Sobrescribe y borra un fichero de sesión. Devuelve si había algo."""
    if not f.exists():
        return False
    try:
        f.write_bytes(os.urandom(max(64, f.stat().st_size)))
    except OSError:
        pass
    f.unlink(missing_ok=True)
    return True


def renovable_hasta(t) -> int:
    return int((t or {}).get("entrada") or 0) + REFRESCO_S


def es_oficial(t: dict | None, dist) -> bool:
    """El token de acceso lo emitió el pool OFICIAL para el cliente oficial (comprobación local; quien valida es la API)."""
    c = reclamaciones((t or {}).get("acceso") or "")
    return c.get("iss") == dist.emisor and c.get("client_id") == dist.cliente_id


def vigente(t, dist, ahora=None) -> bool:
    if not t or not t.get("acceso") or not es_oficial(t, dist):
        return False
    ahora = time.time() if ahora is None else ahora
    return caducidad(t["acceso"]) > ahora or bool(t.get("refresco") and renovable_hasta(t) > ahora)


# ====================================================================== sesiones de la PoC
def sesiones_poc() -> list[Path]:
    """Ficheros de sesión de las versiones anteriores a la puente (formato de la PoC). Nunca se usan contra el servicio oficial."""
    try:
        return sorted(f for f in config.carpeta().iterdir() if f.is_file() and SESION_POC.match(f.name))
    except OSError:
        return []


def invalidar_poc(cognito: Cognito | None = None) -> dict:
    """Revoca (si se puede) el refresco de cada sesión de la PoC en el Cognito que lo emitió y borra SOLO esos ficheros. El emisor y el
    cliente salen del propio token (validados con un patrón estricto: solo cognito-idp de AWS). Sin red: se borra igual (el refresco
    caduca solo a los 30 días). Devuelve {"invalidadas": n, "revocadas": m}."""
    cognito = cognito or Cognito()
    n = rev = 0
    for f in sesiones_poc():
        try:
            t = json.loads(credenciales.dpapi_descifrar(f.read_bytes()).decode("utf-8"))
        except Exception:  # noqa: BLE001 — ilegible: solo se borra
            t = {}
        c = reclamaciones((t or {}).get("acceso") or "")
        m = EMISOR.match(str(c.get("iss") or ""))
        cliente = str(c.get("client_id") or "")
        if t.get("refresco") and m and re.fullmatch(r"[A-Za-z0-9]{8,128}", cliente):
            try:
                cognito.revocar(t["refresco"], cliente, m.group(1))
                rev += 1
            except Exception:  # noqa: BLE001
                pass
        if _purgar(f):
            n += 1
    return {"invalidadas": n, "revocadas": rev}


def mensaje_sin_sesion() -> str:
    previa = (" Tu sesión anterior era del servicio provisional de Kortex y no vale en el servicio oficial: no se usa y se invalidará "
              "al hacer el login nuevo." if sesiones_poc() else "")
    return ("No hay sesión del servicio oficial de Kortex en este equipo (o ha caducado: dura 30 días desde el login)." + previa +
            f" La persona debe ejecutar en SU terminal (PowerShell): {orden_login()}  — usuario, contraseña y el código de 6 dígitos de "
            "su aplicación de autenticación, con su cuenta del servicio oficial. No pidas ni escribas contraseñas ni códigos en el chat. "
            "No hace falta reinstalar nada ni tocar la configuración de Claude.")


# ====================================================================== operaciones de sesión
def entrar(usuario: str, clave: str, pedir_codigo=None, *, dist=None, cognito=None, almacen=None, reloj=time.time) -> dict:
    """Login SRP + TOTP contra el pool oficial. Guarda los tokens cifrados (sin DPAPI no se guarda nada y se falla cerrado) y, con el
    login oficial ya guardado, invalida las sesiones de la PoC."""
    dist = dist or distribucion.cargar()
    almacen = almacen or Almacen()
    if almacen.cifrar is credenciales.dpapi_cifrar and sys.platform != "win32":
        raise ErrorKortex("Este sistema no tiene DPAPI (Windows): el MCP no guarda sesiones sin cifrar, así que no se hace el login.")
    cognito = cognito or Cognito()
    t = cognito.entrar(usuario, clave, dist, pedir_codigo)
    if not es_oficial(t, dist):
        raise ErrorKortex("El login no ha devuelto un token del servicio oficial (emisor o cliente inesperados): no se guarda.")
    t["entrada"] = int(reloj())
    try:
        almacen.guardar(t)
    except credenciales.SinCredenciales as e:
        raise ErrorKortex(str(e)) from None
    poc = invalidar_poc(cognito)
    return {"usuario": usuario_visible(t) or usuario, "renovable_hasta": renovable_hasta(t), **poc}


def cerrar(*, dist=None, cognito=None, almacen=None) -> dict:
    """logout: revoca el refresco oficial (si se puede), purga la sesión oficial e invalida las de la PoC que queden."""
    almacen = almacen or Almacen()
    cognito = cognito or Cognito()
    t = almacen.leer()
    revocada = False
    if t and t.get("refresco"):
        try:
            d = dist or distribucion.cargar()
            cognito.revocar(t["refresco"], d.cliente_id, d.region)
            revocada = True
        except Exception:  # noqa: BLE001 — sin red o sin configuración: se purga igual
            pass
    return {"oficial": almacen.purgar(), "revocada": revocada, **invalidar_poc(cognito)}


class Sesion:
    """Token de acceso vigente del usuario en el servicio oficial, renovado con el de refresco cuando hace falta."""

    def __init__(self, *, dist=None, cognito=None, almacen=None, reloj=time.time):
        self.dist = dist or distribucion.cargar()
        self.cognito = cognito or Cognito()
        self.almacen = almacen or Almacen()
        self.reloj = reloj
        self._t = None

    def tokens(self, releer=False) -> dict | None:
        if self._t is None or releer:
            t = self.almacen.leer()
            self._t = t if t and es_oficial(t, self.dist) else None
        return self._t

    def token(self, forzar=False) -> str:
        t = self.tokens()
        if t and not forzar and caducidad(t["acceso"]) - MARGEN_S > self.reloj():
            return t["acceso"]
        if not forzar:                                            # otro proceso (un login nuevo) puede haberlo renovado
            n = self.tokens(releer=True)
            if n and caducidad(n["acceso"]) - MARGEN_S > self.reloj():
                return n["acceso"]
            t = n or t
        if t and t.get("refresco") and renovable_hasta(t) > self.reloj():
            try:
                n = self.cognito.refrescar(t["refresco"], self.dist)
            except ErrorKortex:
                n = None
            if n and es_oficial(n, self.dist):
                n["entrada"] = t.get("entrada")
                try:
                    self.almacen.guardar(n)
                except credenciales.SinCredenciales:
                    pass
                self._t = n
                return n["acceso"]
        raise SesionCaducada(mensaje_sin_sesion())

    def sub(self) -> str:
        return str(reclamaciones((self.tokens() or {}).get("acceso") or "").get("sub") or "")
