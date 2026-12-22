"""Entorno simulado para la prueba de extremo a extremo de la continuidad (SOLO pruebas locales, nunca en una instalación real).

Un proxy HTTPS en 127.0.0.1 que termina TLS con una CA de PRUEBA generada al vuelo (los clientes la aceptan solo porque la prueba les
pasa REQUESTS_CA_BUNDLE / AWS_CA_BUNDLE): los procesos del MCP se lanzan con HTTPS_PROXY apuntando aquí, así que el código instalado no
se modifica (sus comprobaciones de https y de host siguen intactas). Solo atiende los hosts que se le dan; cualquier otro se rechaza
(403 al CONNECT): la prueba no puede salir a Internet ni tocar servicios reales.

  - canales de actualización: ficheros estáticos por host (manifiesto, firma y ZIP), cambiables durante la prueba;
  - Cognito (cognito-idp.<región>.amazonaws.com): USER_SRP_AUTH con verificación SRP real (la misma matemática que pycognito),
    reto SOFTWARE_TOKEN_MFA con TOTP (RFC 6238), REFRESH_TOKEN_AUTH y RevokeToken (que anota qué se revoca);
  - knowledge-api/1: /knowledge/v1/{me, consulta, documentos, documentos/{d}, documentos/{d}/segmentos, estructuras, dudas,
    dudas/{d}/respuesta, cargas}, con autorización por token (solo los que emitió el Cognito simulado para el pool y el cliente
    oficiales), rechazo de campos de identidad (400 IDENTIDAD_EN_PETICION) y la cabecera X-Kortex-Release."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import secrets
import socket
import ssl
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

RELEASE = "1.0.0"
IDENTIDAD = {"usuario", "lector", "rol", "roles", "permisos", "grupos", "nivel", "ambitos"}


# ====================================================================== CA de prueba
class CA:
    def __init__(self, carpeta: Path):
        self.carpeta = carpeta
        carpeta.mkdir(parents=True, exist_ok=True)
        self.clave = ec.generate_private_key(ec.SECP256R1())
        nombre = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "CA de PRUEBA de la E2E de Kortex (local)")])
        ahora = dt.datetime.now(dt.timezone.utc)
        self.cert = (x509.CertificateBuilder().subject_name(nombre).issuer_name(nombre).public_key(self.clave.public_key())
                     .serial_number(x509.random_serial_number()).not_valid_before(ahora - dt.timedelta(hours=1))
                     .not_valid_after(ahora + dt.timedelta(days=2))
                     .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                     .add_extension(x509.SubjectKeyIdentifier.from_public_key(self.clave.public_key()), critical=False)
                     .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, content_commitment=False,
                                                  key_encipherment=False, data_encipherment=False, key_agreement=False,
                                                  encipher_only=False, decipher_only=False), critical=True)
                     .sign(self.clave, hashes.SHA256()))
        self.fichero = carpeta / "ca_prueba.crt"
        self.fichero.write_bytes(self.cert.public_bytes(serialization.Encoding.PEM))
        self._contextos: dict[str, ssl.SSLContext] = {}
        self._lock = threading.Lock()

    def contexto(self, host: str) -> ssl.SSLContext:
        with self._lock:
            if host in self._contextos:
                return self._contextos[host]
            k = ec.generate_private_key(ec.SECP256R1())
            ahora = dt.datetime.now(dt.timezone.utc)
            c = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)]))
                 .issuer_name(self.cert.subject).public_key(k.public_key()).serial_number(x509.random_serial_number())
                 .not_valid_before(ahora - dt.timedelta(hours=1)).not_valid_after(ahora + dt.timedelta(days=1))
                 .add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), critical=False)
                 .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                 .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self.clave.public_key()), critical=False)
                 .add_extension(x509.SubjectKeyIdentifier.from_public_key(k.public_key()), critical=False)
                 .sign(self.clave, hashes.SHA256()))
            base = self.carpeta / ("tls_" + hashlib.sha256(host.encode()).hexdigest()[:12])
            (base.with_suffix(".crt")).write_bytes(c.public_bytes(serialization.Encoding.PEM))
            (base.with_suffix(".clave")).write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                                     serialization.NoEncryption()))
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(base.with_suffix(".crt"), base.with_suffix(".clave"))
            self._contextos[host] = ctx
            return ctx


# ====================================================================== TOTP (RFC 6238) y JWT sin firma de prueba
def totp(secreto: bytes, t: float | None = None, paso: int = 30) -> str:
    n = int((time.time() if t is None else t) // paso)
    h = hmac.new(secreto, struct.pack(">Q", n), hashlib.sha1).digest()
    o = h[-1] & 0x0F
    return f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def jwt(claims: dict) -> str:
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{b64({'alg': 'none', 'kid': 'prueba'})}.{b64(claims)}.{secrets.token_urlsafe(16)}"


def claims_de(token: str) -> dict:
    try:
        c = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(c + "=" * (-len(c) % 4)))
    except Exception:  # noqa: BLE001
        return {}


# ====================================================================== Cognito simulado (SRP real)
class Cognito:
    def __init__(self, region: str, pool_id: str, cliente_id: str):
        from pycognito import aws_srp as S
        self.S = S
        self.region, self.pool_id, self.cliente_id = region, pool_id, cliente_id
        self.N, self.g = S.hex_to_long(S.N_HEX), S.hex_to_long(S.G_HEX)
        self.k = S.hex_to_long(S.hex_hash("00" + S.N_HEX + "0" + S.G_HEX))
        self.usuarios: dict[str, dict] = {}
        self.retos: dict[str, dict] = {}
        self.sesiones: dict[str, dict] = {}
        self.refrescos: dict[str, str] = {}
        self.emitidos: set[str] = set()
        self.revocados: list[dict] = []
        self.registro: list[str] = []

    @property
    def emisor(self) -> str:
        return f"https://cognito-idp.{self.region}.amazonaws.com/{self.pool_id}"

    def alta(self, usuario: str, clave: str, totp_secreto: bytes, nombre: str) -> None:
        S = self.S
        sal = S.long_to_hex(S.get_random(16))
        x = S.hex_to_long(S.hex_hash(S.pad_hex(sal) + S.hash_sha256(f"{self.pool_id.split('_')[1]}{usuario}:{clave}".encode())))
        self.usuarios[usuario] = {"sal": sal, "v": pow(self.g, x, self.N), "totp": totp_secreto, "nombre": nombre,
                                  "sub": "sub-" + hashlib.sha256(usuario.encode()).hexdigest()[:12]}

    def _tokens(self, usuario: str) -> dict:
        u = self.usuarios[usuario]
        ahora = int(time.time())
        acceso = jwt({"iss": self.emisor, "client_id": self.cliente_id, "sub": u["sub"], "token_use": "access",
                      "username": usuario, "exp": ahora + 3600, "iat": ahora})
        ident = jwt({"iss": self.emisor, "aud": self.cliente_id, "sub": u["sub"], "token_use": "id", "email": usuario,
                     "exp": ahora + 3600})
        refresco = "ref-" + secrets.token_urlsafe(24)
        self.refrescos[refresco] = usuario
        self.emitidos.add(acceso)
        return {"AccessToken": acceso, "IdToken": ident, "RefreshToken": refresco, "ExpiresIn": 3600, "TokenType": "Bearer"}

    def atender(self, objetivo: str, cuerpo: dict) -> tuple[int, dict]:
        S = self.S
        op = objetivo.split(".")[-1]
        self.registro.append(op)
        cliente = cuerpo.get("ClientId")
        if op == "RevokeToken":
            self.revocados.append({"cliente": cliente, "token": cuerpo.get("Token")})
            self.refrescos.pop(cuerpo.get("Token"), None)
            return 200, {}
        if cliente != self.cliente_id:
            return 400, {"__type": "ResourceNotFoundException", "message": "cliente desconocido"}
        if op == "InitiateAuth" and cuerpo.get("AuthFlow") == "USER_SRP_AUTH":
            p = cuerpo.get("AuthParameters") or {}
            usuario, a_hex = p.get("USERNAME"), p.get("SRP_A")
            if usuario not in self.usuarios:
                return 400, {"__type": "NotAuthorizedException", "message": "Incorrect username or password."}
            u = self.usuarios[usuario]
            b = S.get_random(128)
            B = (self.k * u["v"] + pow(self.g, b, self.N)) % self.N
            secreto = base64.standard_b64encode(secrets.token_bytes(64)).decode()
            self.retos[secreto] = {"usuario": usuario, "A": S.hex_to_long(a_hex), "B": B, "b": b}
            return 200, {"ChallengeName": "PASSWORD_VERIFIER",
                         "ChallengeParameters": {"SALT": u["sal"], "SRP_B": S.long_to_hex(B), "SECRET_BLOCK": secreto,
                                                 "USER_ID_FOR_SRP": usuario, "USERNAME": usuario}}
        if op == "RespondToAuthChallenge" and cuerpo.get("ChallengeName") == "PASSWORD_VERIFIER":
            r = cuerpo.get("ChallengeResponses") or {}
            reto = self.retos.pop(r.get("PASSWORD_CLAIM_SECRET_BLOCK"), None)
            if not reto:
                return 400, {"__type": "NotAuthorizedException", "message": "reto desconocido"}
            u = self.usuarios[reto["usuario"]]
            uu = S.calculate_u(reto["A"], reto["B"])
            s = pow(reto["A"] * pow(u["v"], uu, self.N), reto["b"], self.N)
            hkdf = S.compute_hkdf(bytearray.fromhex(S.pad_hex(s)), bytearray.fromhex(S.pad_hex(S.long_to_hex(uu))))
            msg = (self.pool_id.split("_")[1] + reto["usuario"]).encode() + base64.standard_b64decode(r["PASSWORD_CLAIM_SECRET_BLOCK"]) \
                + r.get("TIMESTAMP", "").encode()
            esperada = base64.standard_b64encode(hmac.new(hkdf, msg, hashlib.sha256).digest()).decode()
            if not hmac.compare_digest(esperada, r.get("PASSWORD_CLAIM_SIGNATURE", "")):
                return 400, {"__type": "NotAuthorizedException", "message": "Incorrect username or password."}
            sesion = secrets.token_urlsafe(24)
            self.sesiones[sesion] = {"usuario": reto["usuario"]}
            return 200, {"ChallengeName": "SOFTWARE_TOKEN_MFA", "Session": sesion,
                         "ChallengeParameters": {"USER_ID_FOR_SRP": reto["usuario"]}}
        if op == "RespondToAuthChallenge" and cuerpo.get("ChallengeName") == "SOFTWARE_TOKEN_MFA":
            s = self.sesiones.pop(cuerpo.get("Session"), None)
            r = cuerpo.get("ChallengeResponses") or {}
            if not s:
                return 400, {"__type": "NotAuthorizedException", "message": "sesión no válida"}
            u = self.usuarios[s["usuario"]]
            validos = {totp(u["totp"], time.time() + d) for d in (-30, 0, 30)}
            if r.get("SOFTWARE_TOKEN_MFA_CODE") not in validos:
                return 400, {"__type": "CodeMismatchException", "message": "Invalid code received for user"}
            return 200, {"AuthenticationResult": self._tokens(s["usuario"]), "ChallengeParameters": {}}
        if op == "InitiateAuth" and cuerpo.get("AuthFlow") == "REFRESH_TOKEN_AUTH":
            usuario = self.refrescos.get((cuerpo.get("AuthParameters") or {}).get("REFRESH_TOKEN"))
            if not usuario:
                return 400, {"__type": "NotAuthorizedException", "message": "Refresh Token has been revoked"}
            t = self._tokens(usuario)
            t.pop("RefreshToken")
            return 200, {"AuthenticationResult": t}
        return 400, {"__type": "InvalidParameterException", "message": f"no simulado: {op}"}

    def usuario_de(self, token: str) -> dict | None:
        if token not in self.emitidos:
            return None
        c = claims_de(token)
        if c.get("iss") != self.emisor or c.get("client_id") != self.cliente_id or c.get("token_use") != "access":
            return None
        if int(c.get("exp") or 0) < time.time():
            return None
        return self.usuarios.get(c.get("username"))


# ====================================================================== knowledge-api/1 simulada
class Conocimiento:
    AMBITOS = [{"ambito": "C-EJEMPLO:T-REDES-PRUEBA", "rol": "contribuidor", "via": "EQUIPO"},
               {"ambito": "C-EJEMPLO:T-OTRO", "rol": "lector", "via": "AREA"}]

    def __init__(self, cognito: Cognito):
        self.cognito = cognito
        self.peticiones: list[dict] = []
        self.idempotencia: dict[str, dict] = {}
        self.docs = {
            "DOC-ALTA-0001": {"documento": "DOC-ALTA-0001", "nombre": "Procedimiento de alta de equipos de red", "estado": "PROCESADO",
                              "ambito": "C-EJEMPLO:T-REDES-PRUEBA", "version": 2},
            "DOC-OTRO-0002": {"documento": "DOC-OTRO-0002", "nombre": "Guía de otro equipo", "estado": "PROCESADO",
                              "ambito": "C-EJEMPLO:T-OTRO", "version": 1},
        }
        self.segmentos = {"DOC-ALTA-0001": [{"segmento": f"s-{i:04d}", "ruta_titulos": ["Alta", f"Paso {i}"],
                                             "literal": f"Paso {i} del alta" + (": validar la configuración del router" if i == 3 else "")}
                                            for i in range(1, 31)]}

    def atender(self, metodo: str, url: str, cabeceras: dict, cuerpo: bytes) -> tuple[int, dict]:
        u = urlsplit(url)
        params = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            datos = json.loads(cuerpo) if cuerpo else None
        except ValueError:
            datos = None
        self.peticiones.append({"metodo": metodo, "ruta": u.path, "params": params, "cuerpo": datos,
                                "autorizacion": cabeceras.get("authorization", "")[:7], "agente": cabeceras.get("user-agent")})
        trace = cabeceras.get("x-trace-id") or secrets.token_hex(8)
        token = cabeceras.get("authorization", "")[7:] if cabeceras.get("authorization", "").startswith("Bearer ") else ""
        usuario = self.cognito.usuario_de(token)
        if not usuario:
            return 401, {"error": "NO_AUTENTICADO", "mensaje": "token no válido para este servicio", "trace_id": trace}
        if IDENTIDAD & {k.lower() for k in params} or (isinstance(datos, dict) and IDENTIDAD & {k.lower() for k in datos}):
            return 400, {"error": "IDENTIDAD_EN_PETICION", "mensaje": "campos de identidad", "trace_id": trace}
        legibles = {a["ambito"] for a in self.AMBITOS}
        p = u.path
        if not p.startswith("/knowledge/v1/") and p != "/knowledge/v1":
            return 404, {"error": "NO_ENCONTRADO", "mensaje": "ruta", "trace_id": trace}
        r = p[len("/knowledge/v1"):]
        if metodo == "GET" and r == "/me":
            return 200, {"usuario": usuario["sub"], "nombre": usuario["nombre"], "ambitos": self.AMBITOS,
                         "capacidades": {"consultar": True, "cargar": True, "responder_dudas": True, "calidad": False},
                         "transversal": "deny", "version_motor": "kortex-knowledge-engine", "trace_id": trace}
        if metodo == "POST" and r == "/consulta":
            if not isinstance(datos, dict) or set(datos) - {"pregunta", "modo"} or not datos.get("pregunta"):
                return 400, {"error": "PETICION_INVALIDA", "mensaje": "pregunta", "trace_id": trace}
            return 200, {"respuesta": {"texto": "Para dar de alta un equipo de red se valida antes su configuración [DOC-ALTA-0001 s-0003].",
                                       "abstencion": False},
                         "contexto": {"afirmaciones": [{"citas": [{"documento": "DOC-ALTA-0001", "segmento": "s-0003",
                                                                    "literal": "Paso 3 del alta: validar la configuración del router"}]}]},
                         "version_kb": 1, "trace_id": trace}
        if metodo == "GET" and r == "/documentos":
            amb = params.get("ambito")
            if amb and amb not in legibles:
                return 404, {"error": "NO_ENCONTRADO", "mensaje": "ámbito", "trace_id": trace}
            els = [d for d in self.docs.values() if (not amb or d["ambito"] == amb) and (not params.get("estado") or d["estado"] == params["estado"])]
            return 200, {"elementos": els, "siguiente": None}
        if metodo == "GET" and r.startswith("/documentos/"):
            partes = r.split("/")
            d = self.docs.get(partes[2])
            if not d or d["ambito"] not in legibles:
                return 404, {"error": "NO_ENCONTRADO", "mensaje": "documento", "trace_id": trace}
            if len(partes) == 4 and partes[3] == "segmentos":
                segs = self.segmentos.get(d["documento"], [])
                if params.get("segmento"):
                    segs = [s for s in segs if s["segmento"] == params["segmento"]]
                return 200, {"documento": d["documento"], "segmentos": segs}
            return 200, {**d, "trace_id": trace}
        if metodo == "GET" and r == "/estructuras":
            return 200, {"estructuras": [{"titulo": "Alta de equipos de red", "elementos": [{"orden": i, "texto": f"Paso {i}"} for i in range(1, 4)]}]}
        if metodo == "GET" and r == "/dudas":
            return 200, {"elementos": [{"duda": "0a1b2c3d4e", "estado": "ABIERTA", "pregunta": "¿El paso 3 sigue siendo obligatorio?",
                                        "opciones": ["Sí", "No"]}], "siguiente": None}
        if metodo == "POST" and r.startswith("/dudas/") and r.endswith("/respuesta"):
            clave = cabeceras.get("idempotency-key")
            if not clave:
                return 400, {"error": "IDEMPOTENCIA_REQUERIDA", "mensaje": "falta Idempotency-Key", "trace_id": trace}
            if usuario and not any(a["rol"] in ("contribuidor", "curador", "aprobador", "admin") for a in self.AMBITOS):
                return 403, {"error": "NO_AUTORIZADO", "mensaje": "rol", "trace_id": trace}
            return 200, self.idempotencia.setdefault(clave, {"decision": "DEC-" + secrets.token_hex(4), "duda": r.split("/")[2],
                                                             "estado": "REGISTRADA", "trace_id": trace})
        if metodo == "GET" and r == "/cargas":
            return 200, {"elementos": [], "siguiente": None}
        return 404, {"error": "NO_ENCONTRADO", "mensaje": "ruta", "trace_id": trace}


# ====================================================================== proxy HTTPS con hosts simulados
class Simulador:
    def __init__(self, carpeta: Path, region: str, pool_id: str, cliente_id: str, api_host: str):
        self.ca = CA(carpeta)
        self.cognito = Cognito(region, pool_id, cliente_id)
        self.conocimiento = Conocimiento(self.cognito)
        self.cognito_host = f"cognito-idp.{region}.amazonaws.com"
        self.api_host = api_host
        self.estaticos: dict[str, dict[str, bytes]] = {}
        self.accesos: list[tuple[str, str, str, int]] = []
        self.rechazados: list[str] = []
        sim = self

        class Interno(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            host = ""

            def log_message(self, *a):
                pass

            def _responder(self, codigo, cuerpo: bytes, tipo="application/json", extra=None):
                self.send_response(codigo)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(cuerpo)))
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(cuerpo)

            def _atender(self, metodo):
                n = int(self.headers.get("Content-Length") or 0)
                cuerpo = self.rfile.read(n) if n else b""
                cab = {k.lower(): v for k, v in self.headers.items()}
                h = self.host
                if h in sim.estaticos:
                    ruta = urlsplit(self.path).path
                    datos = sim.estaticos[h].get(ruta)
                    sim.accesos.append((h, metodo, ruta, 200 if datos is not None else 404))
                    if datos is None:
                        return self._responder(404, b"<html>no existe</html>", "text/html")
                    return self._responder(200, datos, "application/octet-stream")
                if h == sim.cognito_host:
                    codigo, r = sim.cognito.atender(cab.get("x-amz-target", ""), json.loads(cuerpo or b"{}"))
                    sim.accesos.append((h, metodo, cab.get("x-amz-target", ""), codigo))
                    return self._responder(codigo, json.dumps(r).encode(), "application/x-amz-json-1.1")
                if h == sim.api_host:
                    codigo, r = sim.conocimiento.atender(metodo, self.path, cab, cuerpo)
                    sim.accesos.append((h, metodo, urlsplit(self.path).path, codigo))
                    return self._responder(codigo, json.dumps(r, ensure_ascii=False).encode("utf-8"),
                                           extra={"X-Kortex-Release": RELEASE, "X-Trace-Id": r.get("trace_id", "t")})
                return self._responder(502, b"host no simulado", "text/plain")

            def do_GET(self):
                self._atender("GET")

            def do_POST(self):
                self._atender("POST")

        class Proxy(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_CONNECT(self):
                host, _, puerto = self.path.partition(":")
                if host not in sim.hosts() or puerto not in ("443", ""):
                    sim.rechazados.append(self.path)
                    self.send_response(403)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    self.close_connection = True
                    return
                self.send_response(200, "Connection established")
                self.end_headers()
                self.close_connection = True
                try:
                    tls = sim.ca.contexto(host).wrap_socket(self.connection, server_side=True)
                except (ssl.SSLError, OSError):
                    return
                clase = type("InternoHost", (Interno,), {"host": host})
                try:
                    clase(tls, self.client_address, self.server)
                except (ssl.SSLError, OSError, ConnectionError):
                    pass
                finally:
                    try:
                        tls.close()
                    except OSError:
                        pass

            def finish(self):
                try:
                    super().finish()
                except OSError:                                # el socket pasó a TLS (CONNECT): ya está cerrado
                    pass

            def do_GET(self):
                sim.rechazados.append(self.path)
                self.send_response(403)
                self.send_header("Content-Length", "0")
                self.end_headers()

            do_POST = do_GET

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
        self.servidor.daemon_threads = True
        self.puerto = self.servidor.server_address[1]
        self.hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)

    def hosts(self) -> set[str]:
        return set(self.estaticos) | {self.cognito_host, self.api_host}

    def publicar(self, host: str, ficheros: dict[str, bytes | None]) -> None:
        """Sustituye el contenido de un canal simulado (None = el fichero no existe)."""
        self.estaticos[host] = {k: v for k, v in ficheros.items() if v is not None}

    def arrancar(self) -> "Simulador":
        self.hilo.start()
        return self

    def parar(self) -> None:
        self.servidor.shutdown()
        self.servidor.server_close()

    def entorno(self) -> dict:
        p = f"http://127.0.0.1:{self.puerto}"
        ca = str(self.ca.fichero)
        return {"HTTPS_PROXY": p, "HTTP_PROXY": p, "https_proxy": p, "http_proxy": p, "NO_PROXY": "127.0.0.1,localhost",
                "no_proxy": "127.0.0.1,localhost", "REQUESTS_CA_BUNDLE": ca, "AWS_CA_BUNDLE": ca, "SSL_CERT_FILE": ca}


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

