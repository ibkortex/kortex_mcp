"""Configuración de DISTRIBUCIÓN de la versión puente (21/12/2026): viaja DENTRO del paquete firmado.

`mcp/kortex_mcp/distribucion.json` lo genera la construcción (continuidad/tools/construir_puente.py) a partir de la configuración local
no versionada del publicador; el repositorio es público y solo tiene la plantilla con marcadores (distribucion.ejemplo.json). Como va
dentro del ZIP cuya huella fija el manifiesto firmado, cambiarla exige publicar una versión firmada: nunca se descarga aparte ni se
puede cambiar por variables de entorno.

  {
    "esquema": "kortex-mcp-distribucion/1",
    "entorno": "prod",                                          carpeta de la sesión oficial: %USERPROFILE%\\.kortex\\<entorno>\\
    "servicio": {"api_url": "https://<api oficial>",            knowledge-api/1 (contrato), sin barra final
                 "knowledge_prefijo": "/knowledge/v1", "kb_prefijo": "/kb/v1", "contrato": "knowledge-api/1",
                 "web_url": "https://<web oficial>"},            para los mensajes («entra en la web oficial»)
    "login": {"region": "<región>", "pool_id": "<región>_<id>", "cliente_id": "<cliente público mcp-local>"},
    "canal": {"manifiesto": "https://<host>/<ruta>/manifest.json",  la firma, en la misma URL + ".sig"
              "paquetes": "https://<host>/<prefijo>/"},             el ZIP del manifiesto: MISMO host y bajo ese prefijo
    "anillo": {"claves": [{"kid": "<id>", "estado": "activa", "pem": "-----BEGIN PUBLIC KEY-----…"}, …],
               "revocadas": [{"kid": "<id>", "spki_sha256": "<64 hex>", "motivo": "…"}]},
    "funciones": ["MCP_CONOCIMIENTO", …]                         opcional: interruptores KORTEX_FEATURE_<NOMBRE> encendidos (C8)
  }

Fallo cerrado: si falta o no es válido, el MCP no ofrece actualizaciones (no hay alternativa sin firma) y las herramientas dicen que
la instalación está incompleta. Solo cuentan las claves «activa» (P-256); las «prevista» (hueco para la clave oficial futura) no
autorizan nada hasta que una versión firmada las active. Una clave revocada por kid o por huella SPKI nunca vale."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

FICHERO = Path(__file__).resolve().with_name("distribucion.json")
ESQUEMA = "kortex-mcp-distribucion/1"
CONTRATO = "knowledge-api/1"
KID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$")
ENTORNO = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
POOL = re.compile(r"^([a-z]{2}-[a-z]+-\d)_[A-Za-z0-9]+$")
REGION = re.compile(r"^[a-z]{2}-[a-z]+-\d$")
CLIENTE = re.compile(r"^[A-Za-z0-9]{8,128}$")
PREFIJO = re.compile(r"^/[A-Za-z0-9._/-]*[A-Za-z0-9]$")
HUELLA = re.compile(r"^[0-9a-f]{64}$")
FUNCION = re.compile(r"^[A-Z][A-Z0-9_]{2,40}$")
ESTADOS = ("activa", "prevista")


class Invalida(Exception):
    """La configuración de distribución falta o no es válida (el mensaje dice qué, sin valores)."""


@dataclass(frozen=True)
class Clave:
    kid: str
    estado: str
    spki_sha256: str
    clave: object = field(repr=False, compare=False)


@dataclass(frozen=True)
class Distribucion:
    entorno: str
    api_url: str
    knowledge_prefijo: str
    kb_prefijo: str
    contrato: str
    web_url: str | None
    region: str
    pool_id: str
    cliente_id: str
    manifiesto: str
    firma: str
    paquetes: str
    claves: tuple[Clave, ...]
    revocadas_kid: frozenset[str]
    revocadas_spki: frozenset[str]
    funciones: frozenset[str] = frozenset()      # interruptores KORTEX_FEATURE_<NOMBRE> activados por la configuración firmada (C8)

    @property
    def knowledge_url(self) -> str:
        return self.api_url + self.knowledge_prefijo

    @property
    def kb_url(self) -> str:
        return self.api_url + self.kb_prefijo

    @property
    def host_canal(self) -> str:
        return urlsplit(self.manifiesto).netloc

    @property
    def emisor(self) -> str:
        """`iss` de los tokens del pool oficial: lo que distingue una sesión oficial de una de la PoC."""
        return f"https://cognito-idp.{self.region}.amazonaws.com/{self.pool_id}"

    def vigentes(self) -> list[Clave]:
        """Claves que pueden firmar: activas y no revocadas (por kid ni por huella)."""
        return [c for c in self.claves if c.estado == "activa" and c.kid not in self.revocadas_kid
                and c.spki_sha256 not in self.revocadas_spki]


def huella_spki(clave) -> str:
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    return hashlib.sha256(clave.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)).hexdigest()


def _url_https(valor, nombre: str, raiz_ok: bool = True) -> str:
    v = str(valor or "").strip()
    u = urlsplit(v)
    if (u.scheme != "https" or not u.hostname or u.username or u.password or u.query or u.fragment or "<" in v or ">" in v
            or ".." in u.path.split("/")):
        raise Invalida(f"{nombre}: debe ser una URL https sin credenciales, consulta ni fragmento")
    if not raiz_ok and not u.path.strip("/"):
        raise Invalida(f"{nombre}: falta la ruta")
    return v


def _clave(d: dict) -> Clave:
    if not isinstance(d, dict):
        raise Invalida("anillo.claves: cada clave es un objeto")
    kid, estado, pem = str(d.get("kid") or ""), str(d.get("estado") or ""), str(d.get("pem") or "")
    if not KID.fullmatch(kid):
        raise Invalida("anillo.claves: kid no válido")
    if estado not in ESTADOS:
        raise Invalida(f"anillo.claves[{kid}]: estado debe ser {' o '.join(ESTADOS)}")
    if "-----BEGIN PUBLIC KEY-----" not in pem:
        if estado == "activa":
            raise Invalida(f"anillo.claves[{kid}]: una clave activa necesita su PEM pública")
        return Clave(kid, estado, "", None)                         # hueco previsto (marcador): no autoriza nada
    try:
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
        k = load_pem_public_key(pem.encode("ascii"))
    except Exception:  # noqa: BLE001
        raise Invalida(f"anillo.claves[{kid}]: PEM no válida") from None
    if not isinstance(k, ec.EllipticCurvePublicKey) or k.curve.name != "secp256r1":
        raise Invalida(f"anillo.claves[{kid}]: solo se admiten claves EC P-256")
    return Clave(kid, estado, huella_spki(k), k)


def validar(d: dict) -> Distribucion:
    if not isinstance(d, dict) or d.get("esquema") != ESQUEMA:
        raise Invalida(f"esquema no admitido (se espera {ESQUEMA})")
    s, lg, cn, an = (d.get(k) if isinstance(d.get(k), dict) else {} for k in ("servicio", "login", "canal", "anillo"))
    entorno = str(d.get("entorno") or "")
    if not ENTORNO.fullmatch(entorno) or entorno in ("cache", "actualizaciones", "revisiones", "fichas_revision"):
        raise Invalida("entorno no válido")
    api = _url_https(s.get("api_url"), "servicio.api_url").rstrip("/")
    if urlsplit(api).path.strip("/"):
        raise Invalida("servicio.api_url: solo esquema y host (las rutas las fija el contrato)")
    prefijos = []
    for k in ("knowledge_prefijo", "kb_prefijo"):
        p = str(s.get(k) or "")
        if not PREFIJO.fullmatch(p) or ".." in p:
            raise Invalida(f"servicio.{k} no válido")
        prefijos.append(p)
    if s.get("contrato") != CONTRATO:
        raise Invalida(f"servicio.contrato: este cliente habla {CONTRATO}")
    web = _url_https(s["web_url"], "servicio.web_url") if s.get("web_url") else None
    region, pool, cliente = str(lg.get("region") or ""), str(lg.get("pool_id") or ""), str(lg.get("cliente_id") or "")
    m = POOL.fullmatch(pool)
    if not REGION.fullmatch(region) or not m or m.group(1) != region:
        raise Invalida("login: región o pool no válidos (el pool es «<región>_<id>» de la misma región)")
    if not CLIENTE.fullmatch(cliente):
        raise Invalida("login.cliente_id no válido")
    manifiesto = _url_https(cn.get("manifiesto"), "canal.manifiesto", raiz_ok=False)
    if not urlsplit(manifiesto).path.endswith(".json"):
        raise Invalida("canal.manifiesto: debe terminar en .json")
    paquetes = _url_https(cn.get("paquetes"), "canal.paquetes", raiz_ok=False)
    if not paquetes.endswith("/"):
        raise Invalida("canal.paquetes: debe terminar en /")
    if urlsplit(paquetes).netloc != urlsplit(manifiesto).netloc:
        raise Invalida("canal: el manifiesto y los paquetes deben estar en el MISMO host")
    claves = tuple(_clave(c) for c in (an.get("claves") or []))
    kids = [c.kid for c in claves]
    if len(set(kids)) != len(kids):
        raise Invalida("anillo.claves: kid repetido")
    activas = [c.spki_sha256 for c in claves if c.clave is not None]
    if len(set(activas)) != len(activas):
        raise Invalida("anillo.claves: la misma clave con dos kid")
    rev_kid, rev_spki = set(), set()
    for r in an.get("revocadas") or []:
        if not isinstance(r, dict) or not (r.get("kid") or r.get("spki_sha256")):
            raise Invalida("anillo.revocadas: cada entrada necesita kid o spki_sha256")
        if r.get("kid"):
            if not KID.fullmatch(str(r["kid"])):
                raise Invalida("anillo.revocadas: kid no válido")
            rev_kid.add(str(r["kid"]))
        if r.get("spki_sha256"):
            if not HUELLA.fullmatch(str(r["spki_sha256"])):
                raise Invalida("anillo.revocadas: huella no válida")
            rev_spki.add(str(r["spki_sha256"]))
    funciones = d.get("funciones") if d.get("funciones") is not None else []
    if not isinstance(funciones, list) or not all(isinstance(x, str) and FUNCION.fullmatch(x) for x in funciones):
        raise Invalida("funciones: lista de nombres de interruptor en mayúsculas (p. ej. MCP_CONOCIMIENTO)")
    dist = Distribucion(entorno, api, prefijos[0], prefijos[1], CONTRATO, web, region, pool, cliente, manifiesto, manifiesto + ".sig",
                        paquetes, claves, frozenset(rev_kid), frozenset(rev_spki), frozenset(funciones))
    if not dist.vigentes():
        raise Invalida("anillo: ninguna clave activa y no revocada (sin ella no se aceptaría ninguna actualización)")
    return dist


_cache: dict = {}


def cargar(fichero: Path | None = None) -> Distribucion:
    """La configuración de distribución del paquete instalado (Invalida si falta o no vale). Se lee una vez por proceso."""
    f = Path(fichero or FICHERO)
    if f in _cache:
        return _cache[f]
    try:
        datos = json.loads(f.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Invalida("falta mcp/kortex_mcp/distribucion.json: paquete incompleto (lo genera la construcción)") from None
    except (OSError, ValueError, UnicodeDecodeError):
        raise Invalida("mcp/kortex_mcp/distribucion.json no es JSON válido") from None
    _cache[f] = validar(datos)
    return _cache[f]


def olvidar() -> None:
    _cache.clear()
