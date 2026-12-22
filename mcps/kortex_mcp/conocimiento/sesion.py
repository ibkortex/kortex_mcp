"""Login oficial de Kortex y sesión cifrada del MCP.

Un solo login: SRP (USER_SRP_AUTH) + el código de 6 dígitos de la aplicación de autenticación (reto SOFTWARE_TOKEN_MFA) contra el
pool OFICIAL del entorno con el cliente PÚBLICO «mcp-local» (sin secreto de cliente, sin OAuth/PKCE, llamadas sin firmar).
- La contraseña NO se guarda: se pide en la terminal, se usa para SRP y se descarta.
- La sesión vive del token de refresco (30 días desde el login, lo fija el cliente de Cognito). Al caducar, hay que repetir el login.
- Si la cuenta aún no tiene dado de alta el TOTP (reto MFA_SETUP), se pide entrar antes en la web oficial (allí Cognito enseña el QR).
- Los tokens se guardan cifrados (credenciales.py: DPAPI; fuera de Windows se falla cerrado) en ~/.kortex/<entorno>/sesion.dpapi.
- `logout` revoca el token de refresco en Cognito y purga el fichero.
Ningún token se imprime, se registra ni se devuelve a las herramientas."""
from __future__ import annotations

import base64
import json
import os
import re
import time

from . import config, credenciales

REFRESCO_S = 30 * 86400               # vida del token de refresco del cliente «mcp-local» (30 días)
MARGEN_S = 60                         # se renueva el token de acceso 1 min antes de caducar
FICHERO_SESION = "sesion.dpapi"
ORDEN_LOGIN = "kortex-mcp login"
CODIGO = re.compile(r"\d{6}")
ALTA_TOTP = ("Tu cuenta todavía no tiene dada de alta la aplicación de autenticación. Entra primero en la web oficial de Kortex con "
             "este usuario: allí se da de alta (código QR). Después repite el login aquí.")


class ErrorKortex(Exception):
    """Error con un mensaje en español listo para enseñar (sin secretos)."""

    def __init__(self, mensaje, estado=None, codigo=None, trace_id=None):
        super().__init__(mensaje)
        self.estado, self.codigo, self.trace_id = estado, codigo, trace_id


class SesionCaducada(ErrorKortex):
    pass


def _reclamaciones(jwt: str) -> dict:
    """Claims del JWT SIN verificar: solo para saber la caducidad y el `sub` localmente. Quien valida es el autorizador de la API."""
    try:
        cuerpo = jwt.split(".")[1]
        datos = json.loads(base64.urlsafe_b64decode(cuerpo + "=" * (-len(cuerpo) % 4)))
        return datos if isinstance(datos, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def caducidad(jwt: str) -> int:
    try:
        return int(_reclamaciones(jwt).get("exp") or 0)
    except (TypeError, ValueError):
        return 0


def sujeto(t: dict | None) -> str:
    """`sub` del token de acceso (solo para derivar claves de idempotencia; nunca se envía como campo)."""
    return str(_reclamaciones((t or {}).get("acceso") or "").get("sub") or "")


def usuario_visible(t: dict | None) -> str | None:
    t = t or {}
    c = _reclamaciones(t.get("id") or "") or _reclamaciones(t.get("acceso") or "")
    return c.get("email") or c.get("cognito:username") or c.get("username")


def _motivo_cognito(e) -> str:
    cod = getattr(e, "response", {}).get("Error", {}).get("Code") if hasattr(e, "response") else type(e).__name__
    return {"NotAuthorizedException": "Usuario o contraseña incorrectos, o la sesión ya no vale.",
            "UserNotFoundException": "Usuario o contraseña incorrectos.",
            "PasswordResetRequiredException": "La cuenta tiene que restablecer la contraseña desde la web oficial.",
            "TooManyRequestsException": "Cognito pide esperar: demasiados intentos seguidos."}.get(
        cod, f"Cognito ha respondido con un error ({cod}).")


# ====================================================================== Cognito (SRP + TOTP, cliente público)
class Cognito:
    """SRP + TOTP contra el pool oficial con el cliente público (sin secreto, llamadas sin firmar). En las pruebas se pasa `idp`
    (un doble de cognito-idp) y, si se quiere, `srp` (un doble de pycognito.aws_srp.AWSSRP)."""

    def __init__(self, idp=None, srp=None):
        self._idp_fijo, self._srp = idp, srp

    def _idp(self, region):
        if self._idp_fijo is not None:
            return self._idp_fijo
        import boto3
        from botocore import UNSIGNED
        from botocore.config import Config
        return boto3.client("cognito-idp", region_name=region,
                            config=Config(signature_version=UNSIGNED, retries={"max_attempts": 3}))

    def entrar(self, usuario: str, clave: str, cfg, pedir_codigo=None) -> dict:
        """pedir_codigo(): devuelve el código de 6 dígitos; se llama solo si Cognito lo pide (siempre, con MFA obligatorio)."""
        from pycognito.aws_srp import AWSSRP, ForceChangePasswordException
        from pycognito.exceptions import SMSMFAChallengeException, SoftwareTokenMFAChallengeException
        idp = self._idp(cfg.region)
        fabrica = self._srp or AWSSRP
        try:
            r = fabrica(username=usuario, password=clave, pool_id=cfg.pool, client_id=cfg.cliente, client=idp).authenticate_user()
        except ForceChangePasswordException:
            raise ErrorKortex("La cuenta tiene que cambiar la contraseña temporal: entra una vez en la web oficial y vuelve a hacer "
                              "login aquí.") from None
        except SoftwareTokenMFAChallengeException as e:
            r = self._codigo_totp(idp, usuario, cfg, e.get_tokens(), pedir_codigo)
        except SMSMFAChallengeException:
            raise ErrorKortex("Cognito pide un código por SMS, que Kortex no usa: avisa al equipo de Kortex.") from None
        except ErrorKortex:
            raise
        except Exception as e:  # noqa: BLE001
            raise ErrorKortex(_motivo_cognito(e)) from None
        if r.get("ChallengeName") == "MFA_SETUP":
            raise ErrorKortex(ALTA_TOTP)
        a = r.get("AuthenticationResult") or {}
        if not a.get("AccessToken"):
            raise ErrorKortex(f"Cognito pide un paso extra ({r.get('ChallengeName')}); entra una vez en la web oficial y repite el login.")
        return {"acceso": a["AccessToken"], "id": a.get("IdToken"), "refresco": a.get("RefreshToken")}

    @staticmethod
    def _codigo_totp(idp, usuario, cfg, reto, pedir_codigo) -> dict:
        if pedir_codigo is None:
            raise ErrorKortex("Cognito pide el código de tu aplicación de autenticación: haz el login en tu terminal: " + ORDEN_LOGIN)
        codigo = str(pedir_codigo() or "").strip().replace(" ", "")
        if not CODIGO.fullmatch(codigo):
            raise ErrorKortex("El código son 6 dígitos de tu aplicación de autenticación.")
        nombre = (reto.get("ChallengeParameters") or {}).get("USER_ID_FOR_SRP") or usuario
        try:
            return idp.respond_to_auth_challenge(ClientId=cfg.cliente, ChallengeName="SOFTWARE_TOKEN_MFA", Session=reto.get("Session"),
                                                 ChallengeResponses={"USERNAME": nombre, "SOFTWARE_TOKEN_MFA_CODE": codigo})
        except Exception as e:  # noqa: BLE001
            cod = getattr(e, "response", {}).get("Error", {}).get("Code") if hasattr(e, "response") else type(e).__name__
            if cod in ("CodeMismatchException", "ExpiredCodeException", "NotAuthorizedException"):
                raise ErrorKortex("Código incorrecto o caducado: espera al siguiente código y repite el login.") from None
            raise ErrorKortex(_motivo_cognito(e)) from None

    def refrescar(self, refresco: str, cfg) -> dict:
        try:
            a = self._idp(cfg.region).initiate_auth(AuthFlow="REFRESH_TOKEN_AUTH", ClientId=cfg.cliente,
                                                    AuthParameters={"REFRESH_TOKEN": refresco})["AuthenticationResult"]
        except Exception as e:  # noqa: BLE001
            raise SesionCaducada(_motivo_cognito(e)) from None
        return {"acceso": a["AccessToken"], "id": a.get("IdToken"), "refresco": a.get("RefreshToken") or refresco}

    def revocar(self, refresco: str, cfg) -> None:
        """Revoca el token de refresco (logout). Cliente público: sin secreto y sin firma."""
        self._idp(cfg.region).revoke_token(Token=refresco, ClientId=cfg.cliente)


# ====================================================================== almacén cifrado (uno por entorno)
class Almacen:
    def __init__(self, fichero=None, cifrar=None, descifrar=None):
        self._fichero = fichero
        self.cifrar = cifrar or credenciales.cifrar
        self.descifrar = descifrar or credenciales.descifrar

    @property
    def fichero(self):
        return self._fichero or (config.carpeta() / FICHERO_SESION)

    def guardar(self, t: dict) -> None:
        """Cifra y escribe de forma atómica. Sin almacén seguro → AlmacenNoDisponible (no se escribe nada)."""
        datos = self.cifrar(json.dumps(t).encode("utf-8"))
        tmp = self.fichero.with_name(self.fichero.name + ".tmp")
        tmp.write_bytes(datos)
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.fichero)

    def leer(self) -> dict | None:
        f = self.fichero
        if not f.exists():
            return None
        try:
            t = json.loads(self.descifrar(f.read_bytes()).decode("utf-8"))
        except Exception:  # noqa: BLE001 — otra cuenta, fuera de Windows o fichero dañado: hay que repetir el login
            return None
        return t if isinstance(t, dict) and t.get("acceso") else None

    def purgar(self) -> bool:
        """Sobrescribe y borra el fichero de sesión. Devuelve si había algo."""
        f = self.fichero
        if not f.exists():
            return False
        try:
            f.write_bytes(os.urandom(max(64, f.stat().st_size)))
        except OSError:
            pass
        f.unlink()
        return True


def renovable_hasta(t) -> int:
    return int((t or {}).get("entrada") or 0) + REFRESCO_S


def vigente(t, ahora=None) -> bool:
    """Sesión usable: token de acceso en vigor o token de refresco dentro de sus 30 días."""
    if not t or not t.get("acceso"):
        return False
    ahora = time.time() if ahora is None else ahora
    return caducidad(t["acceso"]) > ahora or bool(t.get("refresco") and renovable_hasta(t) > ahora)


# ====================================================================== operaciones de sesión
def entrar(usuario: str, clave: str, pedir_codigo=None, *, cfg=None, cognito=None, almacen=None, reloj=time.time) -> dict:
    """Login SRP + TOTP. Guarda los tokens cifrados; si no hay almacén seguro, falla cerrado SIN guardar nada."""
    cfg = (cfg or config.cargar()).exigir()
    almacen = almacen or Almacen()
    if almacen.cifrar is credenciales.cifrar and not credenciales.disponible():
        raise ErrorKortex("Este sistema no tiene un almacén seguro compatible (DPAPI de Windows): el MCP no guarda sesiones sin "
                          "cifrar, así que no se hace el login.")
    t = (cognito or Cognito()).entrar(usuario, clave, cfg, pedir_codigo)
    t["entrada"] = int(reloj())                                  # el token de refresco dura 30 días desde aquí
    try:
        almacen.guardar(t)
    except credenciales.AlmacenNoDisponible as e:
        raise ErrorKortex(str(e)) from None
    return {"usuario": usuario_visible(t) or usuario, "renovable_hasta": renovable_hasta(t)}


def cerrar(*, cfg=None, cognito=None, almacen=None) -> bool:
    """logout: revoca el token de refresco en Cognito (si se puede) y purga la sesión local del entorno."""
    almacen = almacen or Almacen()
    t = almacen.leer()
    if t and t.get("refresco"):
        try:
            (cognito or Cognito()).revocar(t["refresco"], (cfg or config.cargar()).exigir())
        except Exception:  # noqa: BLE001 — sin red o sin configuración: se purga igual (el refresco caduca solo)
            pass
    return almacen.purgar()


class Sesion:
    """Token de acceso vigente del usuario, renovado con el de refresco cuando hace falta."""

    def __init__(self, *, cfg=None, cognito=None, almacen=None, reloj=time.time):
        self.cfg = (cfg or config.cargar()).exigir()
        self.cognito = cognito or Cognito()
        self.almacen = almacen or Almacen()
        self.reloj = reloj
        self._t = None

    def tokens(self, releer=False) -> dict | None:
        if self._t is None or releer:
            self._t = self.almacen.leer()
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
                n = self.cognito.refrescar(t["refresco"], self.cfg)
            except ErrorKortex:
                n = None
            if n:
                n["entrada"] = t.get("entrada")
                try:
                    self.almacen.guardar(n)
                except credenciales.AlmacenNoDisponible:
                    pass                                          # se usa en memoria; el siguiente arranque pedirá login
                self._t = n
                return n["acceso"]
        raise SesionCaducada("La sesión de Kortex ha caducado o no existe (dura 30 días desde el login). La persona debe ejecutar "
                             f"en SU terminal: {ORDEN_LOGIN}")

    def sub(self) -> str:
        return sujeto(self.tokens())
