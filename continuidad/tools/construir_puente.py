"""Construcción REPRODUCIBLE de una versión de la línea instalada (la versión puente y las siguientes): ZIP con el mismo formato que la
20261209 (todo bajo KortexMCP/, VERSION.txt, mismas dependencias), la configuración de distribución dentro del paquete y el manifiesto
SIN FIRMAR, con las instrucciones exactas para firmarlo con la clave KMS existente en el momento de publicar. NO firma ni publica nada.

  python continuidad/tools/construir_puente.py --canal <canal> --kid <kid que firmará>
         [--ref HEAD] [--fecha AAAAMMDD.HHMM] [--novedad "…"]… [--salida continuidad/_construccion]
  python continuidad/tools/construir_puente.py --config <fichero.json> --kid <kid>        (configuración explícita, sin canal)

Canal (22/12/2026): `--canal <nombre>` lee `continuidad/canales/<nombre>.local.json` (no versionado; plantilla
`continuidad/distribucion.ejemplo.json`) y deja la salida en `<salida>/<nombre>/<versión>/`. Cada canal (p. ej. `dev` para la
validación aislada, el del canal vigente para publicar) tiene su servicio, su login, su canal y su anillo, y su clave de firma: una
versión construida para un canal no sirve en otro (la firma la hace la clave de SU canal; ver firmar_puente.py).

Entrada (no versionada, la prepara quien publica; plantilla en continuidad/distribucion.ejemplo.json):
  {"distribucion": {…contenido de mcp/kortex_mcp/distribucion.json, ver kortex_mcp/distribucion.py…},
   "publicacion": {"url_paquetes": "https://<host>/<prefijo>/", "s3_canal": "s3://<bucket>/<prefijo>/",
                   "kms_clave": "alias/<alias>", "cloudfront_distribucion": "<id>", "perfil_aws": "<perfil>"}}
Reproducible: el código sale del commit --ref (árbol limpio de continuidad/), la fecha por defecto es la del commit (UTC), las entradas
del ZIP van ordenadas con fecha y permisos fijos: mismo commit + misma configuración + misma fecha = mismo SHA-256.
Comprobaciones (si falla alguna, no se genera nada): sin marcadores en la configuración, anillo válido con el kid firmante activo,
URL de paquetes en el mismo host que el canal del paquete, dependencias idénticas a las de la 20261209 (si no, las instalaciones no lo
aceptarían solas), manifiesto ≤ 4096 B (límite de KMS Sign con MessageType RAW)."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "continuidad" / "mcp"))
from kortex_mcp import distribucion as D  # noqa: E402

ZIP_RAIZ = "KortexMCP/"
# Lo que NO forma parte de la instalación (documentación del repositorio, herramientas y pruebas de construcción)
EXCLUIR = re.compile(r"^(ORIGEN\.md|README\.md|distribucion\.[a-z.]+\.json|canales/.*|tools/.*|pruebas/.*)$")
REQUISITOS_20261209 = {        # SHA-256 de los ficheros de dependencias instalados (continuidad/ORIGEN.md): sin cambios = sin pip
    "mcp/requirements-fijas.txt": "77b9ffab134a55460315a68da5380bde3597cacad49e02a344df053651db5738",
    "mcp/requirements-hashes.txt": "8b948814fd08dcd0d400ef1004ae87c37779a5da513c621f59a3bcc52b6b952e",
    "mcp/requirements.txt": "e834035fe8acaf2a0345f69d033612d3ddf745bcf8a0cb4300d3d5a8c3e6bc14",
}
MARCADOR = re.compile(r"[<>]")                             # marcadores de plantilla: «<…>» o «<<…>>»
MAX_MANIFIESTO = 4096
CANAL = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
CANALES = RAIZ / "continuidad" / "canales"


class Error(Exception):
    pass


def git(*args, binario=False):
    r = subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, check=True)
    return r.stdout if binario else r.stdout.decode("utf-8").strip()


def ficheros_de(ref: str | None) -> dict[str, bytes]:
    """continuidad/ del commit `ref` (rutas relativas). Con ref=None, el árbol de trabajo (solo pruebas locales)."""
    out = {}
    if ref is None:
        lista = git("ls-files", "--cached", "--others", "--exclude-standard", "continuidad").splitlines()
        for n in lista:
            rel = n[len("continuidad/"):]
            if not EXCLUIR.match(rel) and (RAIZ / n).is_file():
                out[rel] = (RAIZ / n).read_bytes()
        return out
    for n in git("ls-tree", "-r", "--name-only", ref, "continuidad").splitlines():
        rel = n[len("continuidad/"):]
        if not EXCLUIR.match(rel):
            out[rel] = git("show", f"{ref}:{n}", binario=True)
    return out


def _sin_marcadores(x, donde="configuración") -> None:
    if isinstance(x, dict):
        for k, v in x.items():
            _sin_marcadores(v, f"{donde}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            _sin_marcadores(v, f"{donde}[{i}]")
    elif isinstance(x, str) and MARCADOR.search(x) and "BEGIN PUBLIC KEY" not in x:
        raise Error(f"{donde}: todavía tiene un marcador; pon el valor real en la configuración local")


def comprobar_config(cfg: dict, kid: str) -> tuple[dict, D.Distribucion, dict]:
    dist_json, pub = cfg.get("distribucion"), cfg.get("publicacion") or {}
    if not isinstance(dist_json, dict):
        raise Error("falta «distribucion» en la configuración local")
    activas = [c for c in (dist_json.get("anillo") or {}).get("claves") or [] if c.get("estado") == "activa"]
    _sin_marcadores({k: v for k, v in dist_json.items() if k != "anillo"}, "distribucion")
    _sin_marcadores(activas, "distribucion.anillo.claves(activas)")
    try:
        dist = D.validar(dist_json)
    except D.Invalida as e:
        raise Error(f"distribucion: {e}") from None
    if kid not in [c.kid for c in dist.vigentes()]:
        raise Error(f"el kid firmante «{kid}» no es una clave activa y no revocada del anillo del paquete")
    url = str(pub.get("url_paquetes") or "")
    _sin_marcadores(url, "publicacion.url_paquetes")
    u = urlsplit(url)
    if u.scheme != "https" or not url.endswith("/"):
        raise Error("publicacion.url_paquetes: https y terminada en /")
    return dist_json, dist, pub


def fecha_de(ref: str | None, fecha: str | None) -> dt.datetime:
    if fecha:
        if not re.fullmatch(r"\d{8}\.\d{4}", fecha):
            raise Error("--fecha: AAAAMMDD.HHMM")
        return dt.datetime.strptime(fecha, "%Y%m%d.%H%M").replace(tzinfo=dt.timezone.utc)
    marca = int(git("log", "-1", "--format=%ct", ref or "HEAD"))
    return dt.datetime.fromtimestamp(marca, dt.timezone.utc)


ETIQUETA_RX = re.compile(r"^\d{1,4}\.\d{1,4}\.\d{1,4}$")


def version_txt(version: str, commit: str, cuando: dt.datetime, etiqueta: str | None = None) -> bytes:
    """`version` (AAAAMMDD.HHMM-<commit>) sigue decidiendo el antirretroceso; `etiqueta` (X.Y.Z) es solo el nombre que ve la persona."""
    return (f"Kortex MCP · commit {commit[:12]} · empaquetado {cuando:%d/%m/%Y %H:%M} UTC (fecha del commit)\n"
            f"version: {version}\ncommit: {commit}\n" + (f"etiqueta: {etiqueta}\n" if etiqueta else "")).encode("utf-8")


def zip_reproducible(ficheros: dict[str, bytes], cuando: dt.datetime) -> bytes:
    buf = io.BytesIO()
    fecha = (max(cuando.year, 1980), cuando.month, cuando.day, cuando.hour, cuando.minute, 0)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in sorted(ficheros):
            info = zipfile.ZipInfo(ZIP_RAIZ + rel, date_time=fecha)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            info.create_system = 0
            z.writestr(info, ficheros[rel], compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return buf.getvalue()


def config_de_canal(canal: str, canales: Path = CANALES) -> Path:
    """continuidad/canales/<canal>.local.json (no versionado)."""
    if not CANAL.match(str(canal or "")):
        raise Error("--canal: minúsculas, dígitos y guiones (p. ej. dev)")
    f = canales / f"{canal}.local.json"
    if not f.is_file():
        raise Error(f"no existe la configuración del canal «{canal}» ({f.name} en continuidad/canales/; plantilla: "
                    "continuidad/distribucion.ejemplo.json)")
    return f


def construir(cfg: dict, kid: str, ref: str | None = "HEAD", fecha: str | None = None, novedades=(), salida: Path | None = None,
              commit: str | None = None, canal: str | None = None, etiqueta: str | None = None) -> dict:
    if etiqueta is not None and not ETIQUETA_RX.fullmatch(etiqueta):
        raise Error(f"etiqueta con formato no válido (X.Y.Z): «{etiqueta}»")
    dist_json, dist, pub = comprobar_config(cfg, kid)
    if ref is not None:
        commit = git("rev-parse", ref)                # el código sale del commit, no del árbol: los cambios locales no entran
    else:
        commit = commit or git("rev-parse", "HEAD")
    ficheros = ficheros_de(ref)
    for rel, h in REQUISITOS_20261209.items():
        if hashlib.sha256(ficheros.get(rel, b"").replace(b"\r", b"")).hexdigest() != h:
            raise Error(f"{rel} cambia respecto a la 20261209: las instalaciones la rechazarían (REQUIERE_REINSTALACION)")
    if "mcp/kortex.py" not in ficheros or "mcp/kortex_mcp/servidor.py" not in ficheros:
        raise Error("falta el lanzador mcp/kortex.py o el paquete mcp/kortex_mcp")
    cuando = fecha_de(ref, fecha)
    version = f"{cuando:%Y%m%d.%H%M}-{commit[:12]}"
    ficheros["VERSION.txt"] = version_txt(version, commit, cuando, etiqueta)
    ficheros["mcp/kortex_mcp/distribucion.json"] = (json.dumps(dist_json, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode()
    datos = zip_reproducible(ficheros, cuando)
    nombre = f"KortexMCP_{version}.zip"
    url = str(pub["url_paquetes"]) + nombre
    nov = [str(x).strip()[:160] for x in novedades if str(x).strip()][:5]
    manifiesto = {"esquema": "kortex-mcp-manifest/2", "kid": kid, "version": version, "publicada": f"{cuando:%Y-%m-%dT%H:%M:%SZ}",
                  "url": url, "sha256": hashlib.sha256(datos).hexdigest(), "tamano": len(datos), "origen": {"commit": commit, **({"etiqueta": etiqueta} if etiqueta else {})},
                  "novedades": nov}
    m_bytes = json.dumps(manifiesto, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(m_bytes) > MAX_MANIFIESTO:
        raise Error("el manifiesto supera 4096 B (KMS Sign RAW): acorta las novedades")
    out = {"version": version, "commit": commit, "zip": nombre, "zip_sha256": manifiesto["sha256"], "tamano": len(datos), "url": url,
           "kid": kid, "manifiesto_sha256": hashlib.sha256(m_bytes).hexdigest(), "canal_del_paquete": dist.manifiesto,
           "canal": canal, "entorno": dist.entorno}
    if salida is not None:
        d = Path(salida) / (canal or "") / version
        d.mkdir(parents=True, exist_ok=True)
        (d / nombre).write_bytes(datos)
        (d / "manifest.json").write_bytes(m_bytes)
        (d / "construccion.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
        (d / "FIRMAR_Y_PUBLICAR.md").write_text(instrucciones(out, pub), encoding="utf-8")
        out["carpeta"] = str(d)
    out["_zip"], out["_manifiesto"] = datos, m_bytes
    return out


def instrucciones(o: dict, pub: dict) -> str:
    clave = pub.get("kms_clave") or "alias/<clave de firma del canal vigente>"
    s3 = (pub.get("s3_canal") or "s3://<bucket>/<prefijo>/").rstrip("/") + "/"
    perfil = (f" --profile {pub['perfil_aws']}" if pub.get("perfil_aws") else "") + (f" --region {pub['region_aws']}" if pub.get("region_aws") else "")
    cf = pub.get("cloudfront_distribucion") or "<id de la distribución>"
    return f"""# Firmar y publicar {o['version']} (NO ejecutar sin autorización expresa)

Generado por `continuidad/tools/construir_puente.py` (commit `{o['commit']}`, canal `{o.get('canal') or '—'}`, entorno
`{o.get('entorno')}`). Nada de esto se ha ejecutado. La firma y su comprobación también las hace
`continuidad/tools/firmar_puente.py --canal {o.get('canal') or '<canal>'} --version {o['version']} [--ejecutar]`.

| Dato | Valor |
|---|---|
| Paquete | `{o['zip']}` · {o['tamano']} B · SHA-256 `{o['zip_sha256']}` |
| Manifiesto (sin firmar) | `manifest.json` · SHA-256 `{o['manifiesto_sha256']}` |
| kid firmante | `{o['kid']}` |
| URL del paquete | `{o['url']}` |
| Canal que lee la versión nueva | `{o['canal_del_paquete']}` |

Requisitos previos: entorno oficial operativo y validado; autorización de publicación; la E2E (`continuidad/pruebas/e2e_continuidad.py`)
en verde con este mismo commit. Para el PRIMER salto (instalaciones 20261209) la firma tiene que ser de la clave en la que confían
ellas: su huella SPKI debe coincidir con la del kid `{o['kid']}` del anillo del paquete.

1. Firmar los BYTES exactos del manifiesto con KMS (ECDSA_SHA_256, mensaje RAW; la salida ya es la firma DER en base64):

       aws kms sign{perfil} --key-id {clave} --message fileb://manifest.json --message-type RAW --signing-algorithm ECDSA_SHA_256 --query Signature --output text > manifest.json.sig

2. Comprobar la firma ANTES de subir nada (con el anillo del propio paquete y, para el primer salto, con la clave de una instalación
   20261209: `<instalación>\\mcp\\kortex_mcp\\clave_publica_mcp.pem`):

       python continuidad/tools/verificar_firma.py --zip {o['zip']} --manifiesto manifest.json --firma manifest.json.sig [--pem-instalada <clave_publica_mcp.pem>]

3. Subir en este orden (el paquete y el historial como inmutables; manifest.json, lo último):

       aws s3 cp{perfil} {o['zip']} {s3}{o['zip']} --cache-control "public, max-age=31536000, immutable"
       aws s3 cp{perfil} manifest.json {s3}historial/{o['version']}.json
       aws s3 cp{perfil} manifest.json.sig {s3}historial/{o['version']}.json.sig
       aws s3 cp{perfil} manifest.json.sig {s3}manifest.json.sig --cache-control no-cache
       aws s3 cp{perfil} manifest.json {s3}manifest.json --cache-control no-cache --content-type application/json
       aws cloudfront create-invalidation{perfil} --distribution-id {cf} --paths "/{urlsplit(o['url']).path.strip('/').rsplit('/', 1)[0]}/manifest.json*"

4. Comprobar desde fuera (sin credenciales): GET del manifiesto y su firma, y `verificar_firma.py` sobre lo descargado.
"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--canal", default=None, help="canal: lee continuidad/canales/<canal>.local.json")
    ap.add_argument("--config", type=Path, default=None, help="configuración explícita (por defecto, la del canal o "
                    "continuidad/distribucion.local.json)")
    ap.add_argument("--kid", required=True, help="kid de la clave que firmará (activa en el anillo del paquete)")
    ap.add_argument("--ref", default="HEAD", help="commit del que sale el código (por defecto HEAD)")
    ap.add_argument("--arbol", action="store_true", help="SOLO pruebas locales: el código del árbol de trabajo, no de un commit")
    ap.add_argument("--fecha", default=None, help="AAAAMMDD.HHMM (por defecto, la del commit en UTC)")
    ap.add_argument("--novedad", action="append", default=[])
    ap.add_argument("--etiqueta", default=None, help="versión visible X.Y.Z (p. ej. 1.0.0); el antirretroceso sigue por fecha y hora")
    ap.add_argument("--salida", type=Path, default=RAIZ / "continuidad" / "_construccion")
    a = ap.parse_args(argv)
    try:
        if a.config is not None:
            fichero = a.config
        elif a.canal:
            fichero = config_de_canal(a.canal)
        else:
            fichero = RAIZ / "continuidad" / "distribucion.local.json"
        cfg = json.loads(fichero.read_text(encoding="utf-8"))
        o = construir(cfg, a.kid, None if a.arbol else a.ref, a.fecha, a.novedad, a.salida, canal=a.canal, etiqueta=a.etiqueta)
    except (Error, OSError, ValueError) as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1
    print(f"✓ {o['version']}: {o['carpeta']}")
    print(f"  ZIP {o['zip']} ({o['tamano']} B, SHA-256 {o['zip_sha256']})")
    print(f"  manifest.json SIN FIRMAR (SHA-256 {o['manifiesto_sha256']}); siguiente paso: FIRMAR_Y_PUBLICAR.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
