"""Firma con KMS y comprobación de una versión ya construida por construir_puente.py, para UN canal. Por defecto NO ejecuta nada:
imprime las órdenes exactas. Con --ejecutar las lanza (AWS CLI con el perfil y la región de la configuración del canal) y no deja
la firma si alguna comprobación falla. Nunca sube nada al canal: la publicación sigue en FIRMAR_Y_PUBLICAR.md.

  python continuidad/tools/firmar_puente.py --canal <canal> [--version <AAAAMMDD.HHMM-commit12>] [--ejecutar]
         [--pem-instalada <instalación>\\mcp\\kortex_mcp\\clave_publica_mcp.pem]

Comprobaciones, en este orden (si falla una, se para):
  1. la configuración del canal (continuidad/canales/<canal>.local.json) y la construcción (<salida>/<canal>/<versión>/, con
     construccion.json, el ZIP y manifest.json) existen y son del mismo canal y del mismo kid;
  2. la clave pública de KMS (`aws kms get-public-key` de publicacion.kms_clave) es EXACTAMENTE la del kid firmante en el anillo
     del paquete (misma huella SPKI): así nunca se firma una versión de un canal con la clave de otro;
  3. `aws kms sign` (ECDSA_SHA_256, MessageType RAW) sobre los bytes exactos de manifest.json → manifest.json.sig;
  4. verificar_firma.py: firma con el anillo del paquete, kid, huella y tamaño del ZIP y, con --pem-instalada, también con la clave
     de una instalación (primer salto).
Sin --ejecutar no se llama a AWS: se imprimen 2 y 3 como órdenes y 4 como comprobación posterior."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(RAIZ / "continuidad" / "mcp"))
import construir_puente as B  # noqa: E402
import verificar_firma as V  # noqa: E402
from kortex_mcp import distribucion as D  # noqa: E402


class Error(Exception):
    pass


def _aws(pub: dict) -> list[str]:
    orden = [shutil.which("aws") or "aws"]
    if pub.get("perfil_aws"):
        orden += ["--profile", str(pub["perfil_aws"])]
    if pub.get("region_aws"):
        orden += ["--region", str(pub["region_aws"])]
    return orden


def carpeta_de(salida: Path, canal: str, version: str | None) -> Path:
    base = Path(salida) / canal
    if version:
        d = base / version
    else:
        candidatas = sorted(p for p in base.iterdir() if p.is_dir() and (p / "construccion.json").is_file()) if base.is_dir() else []
        if not candidatas:
            raise Error(f"no hay ninguna construcción del canal «{canal}» en {base} (ejecuta construir_puente.py --canal {canal})")
        d = candidatas[-1]
    if not (d / "construccion.json").is_file():
        raise Error(f"no existe la construcción {d.name} del canal «{canal}»")
    return d


def preparar(canal: str, version: str | None, salida: Path, canales: Path = B.CANALES) -> dict:
    cfg = json.loads(B.config_de_canal(canal, canales).read_text(encoding="utf-8"))
    pub = cfg.get("publicacion") or {}
    if not pub.get("kms_clave") or B.MARCADOR.search(str(pub.get("kms_clave"))):
        raise Error("publicacion.kms_clave: falta la clave KMS del canal (alias/… o ARN)")
    d = carpeta_de(salida, canal, version)
    o = json.loads((d / "construccion.json").read_text(encoding="utf-8"))
    if o.get("canal") != canal:
        raise Error(f"la construcción {d.name} es del canal «{o.get('canal')}», no de «{canal}»")
    zip_ruta, manifiesto = d / o["zip"], (d / "manifest.json").read_bytes()
    if hashlib.sha256(manifiesto).hexdigest() != o["manifiesto_sha256"]:
        raise Error("manifest.json no es el que se construyó (huella distinta)")
    m = json.loads(manifiesto.decode("utf-8"))
    if m.get("kid") != o["kid"]:
        raise Error("el kid del manifiesto no es el de la construcción")
    import zipfile
    with zipfile.ZipFile(zip_ruta) as z:
        dist = D.validar(json.loads(z.read("KortexMCP/mcp/kortex_mcp/distribucion.json").decode("utf-8")))
    clave = next((c for c in dist.vigentes() if c.kid == o["kid"]), None)
    if clave is None:
        raise Error(f"el kid {o['kid']} no es una clave activa del anillo del paquete")
    return {"carpeta": d, "construccion": o, "pub": pub, "zip": zip_ruta, "manifiesto": manifiesto, "spki": clave.spki_sha256,
            "kid": o["kid"]}


def ordenes(p: dict) -> dict[str, list[str]]:
    aws, d = _aws(p["pub"]), p["carpeta"]
    return {
        "clave_publica": aws + ["kms", "get-public-key", "--key-id", str(p["pub"]["kms_clave"]), "--query", "PublicKey", "--output", "text"],
        "firmar": aws + ["kms", "sign", "--key-id", str(p["pub"]["kms_clave"]), "--message", f"fileb://{d / 'manifest.json'}",
                         "--message-type", "RAW", "--signing-algorithm", "ECDSA_SHA_256", "--query", "Signature", "--output", "text"],
    }


def spki_de_kms(der_b64: str) -> str:
    """Huella SHA-256 del SubjectPublicKeyInfo que devuelve KMS (DER en base64), la misma que calcula distribucion.huella_spki."""
    return hashlib.sha256(base64.b64decode("".join(der_b64.split()), validate=True)).hexdigest()


def _ejecutar(orden: list[str], ejecutar) -> str:
    r = ejecutar(orden, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise Error(f"{' '.join(orden[1:4])}… falló: {(r.stderr or '').strip()[-300:]}")
    return (r.stdout or "").strip()


def firmar(p: dict, pem_instalada: bytes | None = None, ejecutar=subprocess.run) -> list[str]:
    o = ordenes(p)
    spki = spki_de_kms(_ejecutar(o["clave_publica"], ejecutar))
    if spki != p["spki"]:
        raise Error(f"la clave KMS {p['pub']['kms_clave']} (SPKI {spki[:16]}…) NO es la del kid {p['kid']} del anillo del paquete "
                    f"(SPKI {p['spki'][:16]}…): no se firma")
    firma = _ejecutar(o["firmar"], ejecutar)
    out = V.verificar(p["zip"], p["manifiesto"], firma.encode("ascii"), pem_instalada)     # Rechazo si no vale: no se guarda
    (p["carpeta"] / "manifest.json.sig").write_text(firma + "\n", encoding="ascii", newline="\n")
    return [f"clave KMS = kid {p['kid']} (SPKI {spki})", *out, f"firma guardada en {p['carpeta'] / 'manifest.json.sig'}"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--canal", required=True)
    ap.add_argument("--version", default=None, help="por defecto, la última construcción del canal")
    ap.add_argument("--salida", type=Path, default=RAIZ / "continuidad" / "_construccion")
    ap.add_argument("--pem-instalada", type=Path, default=None)
    ap.add_argument("--ejecutar", action="store_true", help="llama a AWS (get-public-key y sign); sin esto solo imprime las órdenes")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
    try:
        p = preparar(a.canal, a.version, a.salida)
        if not a.ejecutar:
            o = ordenes(p)
            print(f"# {p['construccion']['version']} · canal {a.canal} · kid {p['kid']} (SPKI esperada {p['spki']})")
            print("# 1. la clave KMS debe tener esa huella SPKI (sha256 del DER que devuelve):")
            print(subprocess.list2cmdline(o["clave_publica"]))
            print("# 2. firma de los bytes exactos del manifiesto:")
            print(subprocess.list2cmdline(o["firmar"]) + " > manifest.json.sig")
            print("# 3. comprobación antes de subir nada:")
            print(f"python continuidad/tools/verificar_firma.py --zip {p['zip']} --manifiesto {p['carpeta'] / 'manifest.json'} "
                  f"--firma {p['carpeta'] / 'manifest.json.sig'}" + (f" --pem-instalada {a.pem_instalada}" if a.pem_instalada else ""))
            print("# (o: este mismo script con --ejecutar, que hace 1–3 y no guarda la firma si algo falla)")
            return 0
        for x in firmar(p, a.pem_instalada.read_bytes() if a.pem_instalada else None):
            print("✓ " + x)
    except (Error, B.Error, V.A.Rechazo, D.Invalida, OSError, ValueError, KeyError) as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
