"""Comprobaciones del canal OFICIAL de PROD del MCP instalado, sin firmar ni subir nada y sin credenciales de AWS.

  separacion   la configuración del canal de PROD (continuidad/canales/prod.local.json) no reutiliza NADA del canal de DEV: clave de
               firma (kid y huella SPKI), pool y cliente de login, API, host del canal, bucket, alias KMS y distribución; y la clave de
               DEV figura como revocada en el anillo de PROD. Se ejecuta ANTES de construir y de firmar.
                 python continuidad/tools/verificar_canal.py separacion --prod continuidad/canales/prod.local.json
                        [--dev continuidad/canales/dev.local.json] [--fase puente|oficial] [--ejemplo] [--previa]
  solo-prod    el ZIP que se entrega a los equipos para REINSTALAR (D-039: nada se firma con la clave de la PoC) confía solo en la clave de
               PROD: una única clave vigente, ninguna de DEV activa, las claves ajenas que se indiquen (--ajena PoC=…pem) no valen, sin el
               ancla de la 20261209 y con la instalación completa.
                 python continuidad/tools/verificar_canal.py solo-prod --zip KortexMCP_<versión>.zip --ajena PoC=poc.pem --ajena DEV=dev.pem
  en-vivo      lo que sirve el canal DESPUÉS de que S00 lo publique (solo GET, sin autenticación, sin seguir redirecciones): manifiesto y
               firma con el anillo vigente de la configuración, host y ruta del paquete, huella y tamaño del ZIP, versión estrictamente
               posterior a la instalada, y que el paquete trae una configuración de distribución del MISMO entorno, API y canal.
                 python continuidad/tools/verificar_canal.py en-vivo --prod continuidad/canales/prod.local.json --instalada <AAAAMMDD.HHMM-commit>

Fases del anillo de PROD (README de continuidad, «Rotación a la clave oficial»):
  puente   primer salto: el paquete lo firma todavía la clave que ya tienen las instalaciones y lleva la de PROD como activa; el canal
           del paquete ya es el de PROD. La clave de DEV NO puede estar activa en ninguna fase.
  oficial  firma la clave de PROD y todas las demás claves están revocadas (también la de DEV).
`--ejemplo` acepta los marcadores `<…>` de la plantilla pública (continuidad/canales/prod.ejemplo.json) y solo comprueba su estructura.
Salida: una línea por comprobación («✓» o «✗»); código 1 si falla alguna."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "continuidad" / "mcp"))
from kortex_mcp import actualizacion as A, distribucion as D  # noqa: E402

MARCADOR = re.compile(r"[<>]")
HOST_DEV = re.compile(r"(^|[.-])(dev|test|pre|sandbox|local)([.-]|$)", re.I)
ESTADOS_FASE = ("puente", "oficial")


def _host(url) -> str:
    return urlsplit(str(url or "")).netloc.lower()


def _bucket(s3) -> str:
    return urlsplit(str(s3 or "")).netloc


def _spki(pem) -> str | None:
    try:
        return D._clave({"kid": "x" * 3, "estado": "activa", "pem": pem}).spki_sha256
    except D.Invalida:
        return None


def _claves(cfg) -> list[dict]:
    return [c for c in ((cfg.get("distribucion") or {}).get("anillo") or {}).get("claves") or [] if isinstance(c, dict)]


def _revocadas(cfg) -> list[dict]:
    return [c for c in ((cfg.get("distribucion") or {}).get("anillo") or {}).get("revocadas") or [] if isinstance(c, dict)]


def _g(cfg, *ruta):
    for k in ruta:
        cfg = cfg.get(k) if isinstance(cfg, dict) else None
    return cfg


# Lo único que NO existe hasta el apply del módulo mcp-canal y se admite como marcador en la fase previa (`previa=True`): la clave pública
# de la clave KMS de PROD, el cliente público `mcp-local` del pool de PROD, la distribución CloudFront y el sufijo de cuenta del bucket.
PENDIENTES_APPLY = (("distribucion", "login", "cliente_id"), ("publicacion", "cloudfront_distribucion"), ("publicacion", "s3_canal"))


def _marcadores_fuera_de_lo_pendiente(prod: dict) -> list[str]:
    """Rutas de los valores con marcador que NO son de lo pendiente del apply (la clave pública de PROD tampoco cuenta)."""
    fuera = []

    def rec(o, ruta):
        if isinstance(o, dict):
            for k, v in o.items():
                rec(v, ruta + (k,))
        elif isinstance(o, list):
            for i, v in enumerate(o):
                if isinstance(v, dict) and "pem" in v and "prod" in str(v.get("kid", "")).lower():
                    v = {k: x for k, x in v.items() if k != "pem"}
                rec(v, ruta + (i,))
        elif isinstance(o, str) and MARCADOR.search(o) and ruta not in PENDIENTES_APPLY and ruta[0] != "comentario":
            fuera.append(".".join(str(x) for x in ruta))
    rec(prod, ())
    return fuera


def separacion(prod: dict, dev: dict | None = None, fase: str = "puente", ejemplo: bool = False,
               previa: bool = False) -> list[tuple[bool, str]]:
    """Lista de (ok, mensaje). Nada de lo que devuelve incluye valores secretos: solo nombres, hosts y huellas públicas.

    `previa`: antes del apply del módulo mcp-canal en PROD. Se comprueba todo lo que ya existe o se conoce (dominio, API, web, pool, alias,
    clave de DEV revocada, nada de DEV reutilizado) y lo pendiente (clave pública de PROD, cliente mcp-local, distribución, bucket) se
    anota como «pendiente tras el apply» en vez de darlo por bueno. Cualquier otro marcador es un fallo."""
    r: list[tuple[bool, str]] = []

    def chk(ok: bool, texto: str):
        r.append((bool(ok), texto))

    def pendiente(valor) -> bool:
        return previa and bool(MARCADOR.search(str(valor or "")))

    if fase not in ESTADOS_FASE:
        raise ValueError(f"fase debe ser {' o '.join(ESTADOS_FASE)}")
    d = prod.get("distribucion") or {}
    pub = prod.get("publicacion") or {}
    chk(d.get("entorno") == "prod", "entorno = prod")
    texto = json.dumps(prod, ensure_ascii=False)
    if ejemplo:
        chk(bool(MARCADOR.search(texto)), "la plantilla pública lleva marcadores (ningún valor real en el repositorio)")
    elif previa:
        fuera = _marcadores_fuera_de_lo_pendiente(prod)
        chk(not fuera, "sin marcadores salvo lo que solo existe tras el apply" + (f" (sobran: {', '.join(fuera)})" if fuera else ""))
        r.append((True, "pendiente tras el apply: clave pública de PROD, cliente mcp-local, distribución CloudFront y bucket (se rellenan con las salidas de mcp-canal; "
                        "entonces se repite sin --previa)"))
    else:
        chk(not MARCADOR.search(texto), "sin marcadores «<…>» (configuración completa)")
        try:
            D.validar(d)
            chk(True, "distribucion.json válido (anillo con clave activa no revocada, canal https en un solo host)")
        except D.Invalida as e:
            chk(False, f"distribucion.json no válido: {e}")
    host_canal = _host(_g(d, "canal", "manifiesto"))
    chk(_host(_g(d, "canal", "paquetes")) == host_canal and bool(host_canal), "manifiesto y paquetes en el mismo host")
    chk(_host(pub.get("url_paquetes")) == host_canal, "publicacion.url_paquetes en el host del canal")
    if not ejemplo:
        for nombre, valor in (("canal", host_canal), ("api", _host(_g(d, "servicio", "api_url"))), ("web", _host(_g(d, "servicio", "web_url"))),
                              ("bucket", _bucket(pub.get("s3_canal"))), ("alias KMS", str(pub.get("kms_clave") or ""))):
            chk(bool(valor) and not HOST_DEV.search(valor), f"{nombre}: sin marca de DEV/pruebas en el nombre")
        chk("prod" in _bucket(pub.get("s3_canal")).lower(), "bucket del canal con «prod» en el nombre")
        chk("prod" in str(pub.get("kms_clave") or "").lower(), "alias KMS con «prod» en el nombre")
    kids = [c.get("kid") for c in _claves(prod)]
    activas = [c for c in _claves(prod) if c.get("estado") == "activa"]
    prod_kid = next((k for k in kids if k and "prod" in str(k).lower()), None)
    chk(prod_kid is not None, "el anillo tiene una clave de PROD (kid con «prod»)")
    chk(not any("dev" in str(k).lower() for k in (c.get("kid") for c in activas)), "ninguna clave de DEV activa en el anillo de PROD")
    if fase == "oficial":
        revocados = {c.get("kid") for c in _revocadas(prod)}
        chk(len(activas) == 1 and activas[0].get("kid") == prod_kid, "fase oficial: la clave de PROD es la única activa")
        chk(all(k in revocados for k in kids if k and k != prod_kid and not _prevista(prod, k)), "fase oficial: las demás claves, revocadas")
    if dev is not None:
        dd = dev.get("distribucion") or {}
        pubd = dev.get("publicacion") or {}
        chk(dd.get("entorno") == "dev", "la configuración de DEV es de entorno dev")
        dev_kids = [c.get("kid") for c in _claves(dev)]
        dev_spki = {_spki(c.get("pem")) for c in _claves(dev)} - {None}
        chk(not set(kids) & set(dev_kids), "ningún kid de DEV en el anillo de PROD")
        prod_spki = {_spki(c.get("pem")) for c in _claves(prod)} - {None}
        chk(not prod_spki & dev_spki, "ninguna huella SPKI de DEV en el anillo de PROD")
        rev_kid = {c.get("kid") for c in _revocadas(prod)}
        rev_spki = {c.get("spki_sha256") for c in _revocadas(prod)}
        chk(set(dev_kids) <= rev_kid, "los kid de DEV figuran como revocados en PROD")
        chk(dev_spki <= rev_spki, "las huellas SPKI de DEV figuran como revocadas en PROD")
        for nombre, a, b in (("canal", host_canal, _host(_g(dd, "canal", "manifiesto"))),
                             ("API", _host(_g(d, "servicio", "api_url")), _host(_g(dd, "servicio", "api_url"))),
                             ("pool de login", _g(d, "login", "pool_id"), _g(dd, "login", "pool_id")),
                             ("cliente de login", _g(d, "login", "cliente_id"), _g(dd, "login", "cliente_id")),
                             ("bucket", _bucket(pub.get("s3_canal")), _bucket(pubd.get("s3_canal"))),
                             ("alias KMS", pub.get("kms_clave"), pubd.get("kms_clave")),
                             ("distribución CloudFront", pub.get("cloudfront_distribucion"), pubd.get("cloudfront_distribucion"))):
            if pendiente(a):
                r.append((True, f"pendiente tras el apply: {nombre} distinto del de DEV"))
                continue
            chk(bool(a) and a != b, f"{nombre} distinto del de DEV")
    return r


def _prevista(cfg, kid) -> bool:
    return any(c.get("kid") == kid and c.get("estado") == "prevista" for c in _claves(cfg))


def _urllib_get(url: str, timeout: int = 15):
    """GET sin credenciales y sin seguir redirecciones: (código, bytes)."""
    class _SinRedireccion(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    abrir = urllib.request.build_opener(_SinRedireccion).open
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "kortex-verificar-canal"})
    try:
        with abrir(req, timeout=timeout) as resp:
            return resp.status, resp.read(A.MAX_ZIP + 1)
    except urllib.error.HTTPError as e:
        return e.code, b""


def en_vivo(dist, instalada: str, get=_urllib_get) -> list[tuple[bool, str]]:
    """Verifica lo que sirve el canal (`dist` = la distribución de PROD ya validada) como lo haría una instalación real."""
    r: list[tuple[bool, str]] = []

    def chk(ok, texto):
        r.append((bool(ok), texto))

    chk(dist.manifiesto.startswith("https://"), "el manifiesto se sirve por https")
    cod_m, manifiesto = get(dist.manifiesto)
    cod_f, firma = get(dist.firma)
    chk(cod_m == 200 and manifiesto.lstrip().startswith(b"{"), f"manifest.json responde 200 con JSON (código {cod_m})")
    chk(cod_f == 200 and bool(firma.strip()), f"manifest.json.sig responde 200 (código {cod_f})")
    if not (cod_m == 200 and cod_f == 200):
        return r
    try:
        m = A.validar_manifiesto(manifiesto, firma, dist, instalada)
    except A.NoPosterior as e:
        chk(False, f"versión: {e}")
        return r
    except A.Rechazo as e:
        chk(False, f"el manifiesto no pasa la validación de una instalación: {e}")
        return r
    chk(True, f"firma válida con la clave vigente {m['kid']} y versión {m['version']} posterior a la instalada ({instalada})")
    chk(m["kid"] in {c.kid for c in dist.vigentes()}, "el kid firmante está vigente en el anillo (no revocado)")
    chk(A.url_valida(m["url"], dist), "la URL del paquete es https, del mismo host del canal y bajo el prefijo de paquetes")
    cod_z, zip_bytes = get(m["url"])
    chk(cod_z == 200, f"el paquete responde 200 (código {cod_z})")
    if cod_z != 200:
        return r
    chk(len(zip_bytes) == m["tamano"] and hashlib.sha256(zip_bytes).hexdigest() == m["sha256"], "tamaño y SHA-256 del paquete = manifiesto")
    try:
        A.revisar_zip(zip_bytes, m, dependencias=False)
        chk(True, "el ZIP pasa la revisión de una instalación (rutas, versión, commit, sin código fuera de KortexMCP/)")
    except A.Rechazo as e:
        chk(False, f"el ZIP no pasa la revisión: {e}")
        return r
    import io
    import zipfile
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        try:
            nueva = D.validar(json.loads(z.read(A.DISTRIBUCION_ZIP).decode("utf-8")))
        except (KeyError, ValueError, D.Invalida) as e:
            chk(False, f"el paquete lleva una distribucion.json no válida: {e}")
            return r
    chk(nueva.entorno == dist.entorno, "el paquete es del mismo entorno")
    chk(nueva.api_url == dist.api_url and nueva.host_canal == dist.host_canal, "el paquete apunta a la misma API y al mismo canal")
    chk(not ({c.kid for c in nueva.vigentes()} & set(dist.revocadas_kid)), "el anillo del paquete no reactiva claves revocadas")
    chk(bool(nueva.vigentes()), "el anillo del paquete tiene al menos una clave activa (las siguientes actualizaciones seguirán verificándose)")
    return r


ARCHIVOS_INSTALACION = ("instalar.ps1", "INSTALAR_CON_CLAUDE_CODE.md", "VERSION.txt", "mcp/kortex.py", "mcp/requirements-hashes.txt",
                        "mcp/kortex_mcp/servidor.py", "mcp/kortex_mcp/oficial/kb.py")
RESTOS_DE_LA_POC = ("clave_publica_mcp.pem",)         # ancla de confianza de la 20261209: no debe viajar en un paquete de PROD


def solo_prod(zip_bytes: bytes, ajenas: dict[str, bytes] | None = None, kid: str | None = None,
              completo: bool = True) -> list[tuple[bool, str]]:
    """Reinstalación con la clave de PROD (D-039): comprueba, sobre el ZIP que se entrega a los equipos, que el cliente que instalará
    confía EXCLUSIVAMENTE en la clave de PROD. `ajenas`: {nombre: PEM pública} de claves que NO deben valer (la de la PoC, la de DEV).
    Es una comprobación estática del anillo firmado dentro del paquete (la firma ya está probada en las pruebas de verificación)."""
    import io
    import zipfile
    r: list[tuple[bool, str]] = []

    def chk(ok, texto):
        r.append((bool(ok), texto))

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        nombres = {n[len("KortexMCP/"):] for n in z.namelist() if n.startswith("KortexMCP/")}
        try:
            d = json.loads(z.read(A.DISTRIBUCION_ZIP).decode("utf-8"))
            dist = D.validar(d)
        except (KeyError, ValueError, D.Invalida) as e:
            chk(False, f"distribucion.json del paquete no válida: {e}")
            return r
    chk(dist.entorno == "prod", "el paquete es del entorno prod")
    vig = dist.vigentes()
    chk(len(vig) == 1, f"el cliente confía en UNA sola clave ({len(vig)} vigentes: {', '.join(c.kid for c in vig)})")
    chk(bool(vig) and "prod" in vig[0].kid.lower() and (kid is None or vig[0].kid == kid), "esa clave es la de PROD" + (f" ({kid})" if kid else ""))
    chk(not any(c.estado == "activa" and "dev" in c.kid.lower() for c in dist.claves), "ninguna clave de DEV activa")
    for nombre, pem in (ajenas or {}).items():
        s = _spki(pem.decode() if isinstance(pem, bytes) else pem)
        chk(s is not None, f"clave ajena «{nombre}»: PEM legible")
        chk(s is not None and s not in {c.spki_sha256 for c in vig}, f"la clave «{nombre}» NO está entre las que acepta el cliente")
    chk(not [n for n in nombres if n.rsplit("/", 1)[-1] in RESTOS_DE_LA_POC], "el paquete no lleva el ancla de confianza de la 20261209")
    if completo:
        faltan = [x for x in ARCHIVOS_INSTALACION if x not in nombres]
        chk(not faltan, "el ZIP es una instalación completa (instalar.ps1, instrucciones, lanzador, dependencias con huellas)" + (f"; faltan: {', '.join(faltan)}" if faltan else ""))
    return r


def _imprimir(res: list[tuple[bool, str]]) -> int:
    sys.stdout.reconfigure(errors="replace")
    for ok, t in res:
        print(("✓ " if ok else "✗ ") + t)
    return 0 if all(ok for ok, _ in res) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("separacion")
    s.add_argument("--prod", type=Path, required=True)
    s.add_argument("--dev", type=Path, default=None)
    s.add_argument("--fase", choices=ESTADOS_FASE, default="puente")
    s.add_argument("--ejemplo", action="store_true")
    s.add_argument("--previa", action="store_true", help="antes del apply: admite marcadores solo en lo que no existe hasta entonces")
    sp = sub.add_parser("solo-prod", help="el ZIP de reinstalación solo confía en la clave de PROD")
    sp.add_argument("--zip", type=Path, required=True)
    sp.add_argument("--ajena", action="append", default=[], metavar="NOMBRE=FICHERO.pem", help="clave pública que NO debe valer (PoC, DEV)")
    sp.add_argument("--kid", default=None)
    v = sub.add_parser("en-vivo")
    v.add_argument("--prod", type=Path, required=True)
    v.add_argument("--instalada", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "solo-prod":
            aj = {}
            for x in a.ajena:
                n, _, f = x.partition("=")
                aj[n] = Path(f).read_bytes()
            return _imprimir(solo_prod(a.zip.read_bytes(), aj, a.kid))
        prod = json.loads(a.prod.read_text(encoding="utf-8"))
        if a.cmd == "separacion":
            dev = json.loads(a.dev.read_text(encoding="utf-8")) if a.dev else None
            return _imprimir(separacion(prod, dev, a.fase, a.ejemplo, a.previa))
        return _imprimir(en_vivo(D.validar(prod["distribucion"]), a.instalada))
    except (OSError, ValueError, D.Invalida) as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
