"""Comprueba una publicación ANTES de subirla (o lo descargado del canal después): la firma del manifiesto con el anillo del propio
paquete (y, para el primer salto, con la clave de una instalación 20261209), el kid, la huella y el tamaño del ZIP, y que el ZIP trae la
misma configuración de distribución que se construyó. No firma ni publica nada; no necesita credenciales.

  python continuidad/tools/verificar_firma.py --zip <KortexMCP_…zip> --manifiesto manifest.json --firma manifest.json.sig
         [--pem-instalada <instalación 20261209>\\mcp\\kortex_mcp\\clave_publica_mcp.pem]"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "continuidad" / "mcp"))
from kortex_mcp import actualizacion as A, distribucion as D  # noqa: E402


def verificar(zip_ruta: Path, manifiesto: bytes, firma: bytes, pem_instalada: bytes | None = None) -> list[str]:
    datos = zip_ruta.read_bytes()
    with zipfile.ZipFile(zip_ruta) as z:
        dist = D.validar(json.loads(z.read(A.DISTRIBUCION_ZIP).decode("utf-8")))
    kid = A.firmante(manifiesto, firma, dist)                     # Rechazo si ninguna clave vigente la verifica
    m = json.loads(manifiesto.decode("utf-8"))
    if m.get("kid") != kid:
        raise A.Rechazo("el kid del manifiesto no es el de la clave que lo firma")
    if m.get("sha256") != hashlib.sha256(datos).hexdigest() or m.get("tamano") != len(datos):
        raise A.Rechazo("la huella o el tamaño del ZIP no coinciden con el manifiesto")
    A.revisar_zip(datos, m, dependencias=False)
    out = [f"firma válida con {kid} (SPKI {next(c.spki_sha256 for c in dist.claves if c.kid == kid)})",
           f"versión {m['version']} · ZIP {len(datos)} B · SHA-256 {m['sha256']}"]
    if pem_instalada is not None:
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
        if not A.verificar_firma(manifiesto, firma, load_pem_public_key(pem_instalada)):
            raise A.Rechazo("la firma NO es válida para la clave de las instalaciones 20261209: no la aceptarían")
        out.append("firma válida también para la clave de las instalaciones 20261209 (primer salto)")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--zip", type=Path, required=True)
    ap.add_argument("--manifiesto", type=Path, required=True)
    ap.add_argument("--firma", type=Path, required=True)
    ap.add_argument("--pem-instalada", type=Path, default=None)
    a = ap.parse_args(argv)
    try:
        for x in verificar(a.zip, a.manifiesto.read_bytes(), a.firma.read_bytes(),
                           a.pem_instalada.read_bytes() if a.pem_instalada else None):
            print("✓ " + x)
    except (A.Rechazo, D.Invalida, OSError, ValueError, KeyError) as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
