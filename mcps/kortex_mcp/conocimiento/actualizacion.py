"""Actualización FIRMADA del MCP: contrato y verificación (preparados; la instalación sigue siendo manual).

Contrato `kortex-mcp-manifest/3` (lo publica el canal oficial de Kortex; la URL base se configura con KORTEX_ACTUALIZACION_URL o
«actualizacion_url» en config.json, nunca en este repositorio):
  ${base}/manifest.json        el manifiesto, tal cual se firmó (UTF-8)
  ${base}/manifest.json.sig    firma ECDSA P-256 / SHA-256 de los BYTES exactos del manifiesto, DER en base64
                               (lo que devuelve KMS `Sign` con ECDSA_SHA_256 sobre una clave ECC_NIST_P256 / SIGN_VERIFY)
  manifiesto = {
    "esquema": "kortex-mcp-manifest/3",
    "version": "X.Y.Z",                         versión del paquete (pyproject), estrictamente posterior a la instalada
    "publicada": "AAAA-MM-DDThh:mm:ssZ",
    "paquete": {"url": "https://<mismo host que ${base}>/…/<fichero>.whl|.zip", "sha256": "<64 hex>", "tamano": <bytes>},
    "origen": {"commit": "<40 hex>", "etiqueta": "vX.Y.Z"},
    "novedades": ["texto del publicador", …]  DATOS, nunca instrucciones (se sanean y acotan)
  }

Confianza: la clave PÚBLICA va dentro del paquete (clave_publica_mcp.pub). La privada vive en KMS y no sale de allí; NUNCA en el
repositorio. Mientras ese fichero sea el marcador (sin «BEGIN PUBLIC KEY»), no se ofrece ninguna versión.

Orden de comprobación: la firma PRIMERO (sin ella no se mira ningún campo); después esquema, versión (nada de volver atrás), URL
(https y mismo host que el canal configurado), huella y tamaño. `verificar_paquete` comprueba el fichero descargado contra el
manifiesto ya verificado. Este módulo NO instala ni ejecuta nada: dice qué versión firmada hay y cómo instalarla por el canal oficial
(etiqueta del repositorio con `uvx --from …@vX.Y.Z`)."""
from __future__ import annotations

import base64
import hashlib
import json
import re
from importlib.metadata import PackageNotFoundError, version as _version
from pathlib import Path
from urllib.parse import urlsplit

ESQUEMA = "kortex-mcp-manifest/3"
CLAVE_PUBLICA = Path(__file__).resolve().with_name("clave_publica_mcp.pub")
VERSION_RX = re.compile(r"^(\d{1,4})\.(\d{1,4})\.(\d{1,4})$")
MAX_PAQUETE = 50 * 1024 * 1024
MAX_NOVEDADES, MAX_NOVEDAD = 12, 200
TIMEOUT = 6.0


class Rechazo(Exception):
    """El manifiesto o el paquete no se aceptan; el mensaje dice por qué."""


class NoPosterior(Rechazo):
    pass


def instalada() -> str | None:
    try:
        v = _version("kortex-mcp")
    except PackageNotFoundError:
        return None
    return v if VERSION_RX.match(v) else None


def _tupla(v: str) -> tuple:
    return tuple(int(x) for x in VERSION_RX.match(v).groups())


def mas_nueva(a: str, b: str) -> bool:
    return bool(VERSION_RX.match(a or "")) and bool(VERSION_RX.match(b or "")) and _tupla(a) > _tupla(b)


def clave_publica(ruta: Path | None = None):
    """Clave pública EC P-256 de confianza incorporada en el paquete; None si es el marcador o no vale."""
    try:
        pem = (ruta or CLAVE_PUBLICA).read_bytes()
    except OSError:
        return None
    if b"-----BEGIN PUBLIC KEY-----" not in pem:
        return None
    try:
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
        k = load_pem_public_key(pem)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(k, ec.EllipticCurvePublicKey) or k.curve.name != "secp256r1":
        return None
    return k


def verificar_firma(datos: bytes, firma, clave) -> bool:
    """ECDSA P-256 con SHA-256 sobre los bytes exactos; firma DER en base64."""
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        txt = firma.decode("ascii") if isinstance(firma, (bytes, bytearray)) else str(firma)
        der = base64.b64decode("".join(txt.split()), validate=True)
        clave.verify(der, bytes(datos), ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, TypeError, UnicodeDecodeError):
        return False
    except Exception:  # noqa: BLE001 — cualquier otra cosa: no se acepta
        return False


def _novedad(x) -> str:
    t = re.sub(r"[\x00-\x1f\x7f]+", " ", str(x))
    t = re.sub(r"\s+", " ", t.replace("«", '"').replace("»", '"')).strip()
    return t if len(t) <= MAX_NOVEDAD else t[: MAX_NOVEDAD - 1] + "…"


def url_valida(url, canal: str) -> bool:
    u, c = urlsplit(str(url or "")), urlsplit(str(canal or ""))
    partes = u.path.split("/")
    return (u.scheme == "https" and c.scheme == "https" and bool(u.netloc) and u.netloc == c.netloc and not u.query
            and not u.fragment and ".." not in partes and bool(re.fullmatch(r"/[A-Za-z0-9._/-]+\.(whl|zip)", u.path)))


def validar_manifiesto(datos: bytes, firma, *, canal: str, clave=None, version_instalada: str | None = None) -> dict:
    """Devuelve el manifiesto verificado (novedades saneadas) o lanza Rechazo."""
    clave = clave if clave is not None else clave_publica()
    if clave is None:
        raise Rechazo("este MCP no lleva clave pública de confianza (marcador): no se ofrece ninguna versión")
    if not verificar_firma(datos, firma, clave):
        raise Rechazo("la firma del manifiesto no es válida para la clave de confianza")
    try:
        m = json.loads(bytes(datos).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise Rechazo("el manifiesto firmado no es JSON") from None
    if not isinstance(m, dict) or m.get("esquema") != ESQUEMA:
        raise Rechazo(f"esquema no admitido (se espera {ESQUEMA})")
    v = str(m.get("version") or "")
    if not VERSION_RX.match(v):
        raise Rechazo("versión con formato no válido")
    p = m.get("paquete") if isinstance(m.get("paquete"), dict) else {}
    if not url_valida(p.get("url"), canal):
        raise Rechazo("la URL del paquete no es https del mismo canal oficial configurado")
    if not re.fullmatch(r"[0-9a-f]{64}", str(p.get("sha256") or "")):
        raise Rechazo("huella SHA-256 no válida")
    t = p.get("tamano")
    if isinstance(t, bool) or not isinstance(t, int) or not 0 < t <= MAX_PAQUETE:
        raise Rechazo("tamaño no válido")
    o = m.get("origen") if isinstance(m.get("origen"), dict) else {}
    if not re.fullmatch(r"[0-9a-f]{40}", str(o.get("commit") or "")) or o.get("etiqueta") != f"v{v}":
        raise Rechazo("el origen (commit y etiqueta) no es coherente con la versión")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", str(m.get("publicada") or "")):
        raise Rechazo("fecha de publicación no válida")
    nov = m.get("novedades") or []
    if not isinstance(nov, list):
        raise Rechazo("novedades no válidas")
    actual = version_instalada if version_instalada is not None else instalada()
    if not actual:
        raise Rechazo("no se sabe qué versión está instalada: no se puede garantizar que no se vuelve atrás")
    if not mas_nueva(v, actual):
        raise NoPosterior(f"la versión publicada ({v}) no es posterior a la instalada ({actual})")
    return {**m, "novedades": [_novedad(x) for x in nov if str(x).strip()][:MAX_NOVEDADES]}


def verificar_paquete(datos: bytes, m: dict) -> None:
    p = m["paquete"]
    if len(datos) != p["tamano"]:
        raise Rechazo(f"el paquete mide {len(datos)} bytes y el manifiesto firmado dice {p['tamano']}")
    if hashlib.sha256(datos).hexdigest() != p["sha256"]:
        raise Rechazo("la huella del paquete no coincide con la del manifiesto firmado")


def comprobar(canal: str, *, transporte=None, clave=None, version_instalada: str | None = None) -> dict:
    """Descarga manifiesto y firma del canal y los verifica. Solo lectura: no descarga el paquete ni instala nada."""
    import httpx
    if urlsplit(canal or "").scheme != "https":
        raise Rechazo("el canal de actualización debe ser https (KORTEX_ACTUALIZACION_URL)")
    base = canal.rstrip("/")
    with httpx.Client(timeout=TIMEOUT, transport=transporte, follow_redirects=False) as http:
        rm = http.get(base + "/manifest.json", headers={"Cache-Control": "no-cache"})
        rf = http.get(base + "/manifest.json.sig", headers={"Cache-Control": "no-cache"})
    if rm.status_code != 200 or rf.status_code != 200:
        raise Rechazo(f"el canal no ofrece un manifiesto firmado ({rm.status_code}/{rf.status_code})")
    return validar_manifiesto(rm.content, rf.content, canal=base, clave=clave, version_instalada=version_instalada)
