"""Comprueba que la importación literal de continuidad/ reproduce el MCP distribuido 20261209.1344-8448f37b92af (ver ORIGEN.md).

Reconstruye cada fichero tal como quedó en el commit que AÑADIÓ continuidad/ORIGEN.md (la importación literal; los commits
posteriores son la versión puente), sustituye los marcadores <<KORTEX_LITERAL:NOMBRE>> por los valores de la configuración local no
versionada (clave «literal») y compara el SHA-256 con la tabla de ORIGEN.md. Nunca imprime valores reales.

  python continuidad/tools/verificar_origen.py [--config continuidad/distribucion.local.json] [--zip <ZIP distribuido>] [--ref <commit>]

Salida: una línea por fichero (OK / DIFIERE / SIN_VALORES / NO_COMPROBADO) y código 0 solo si no hay ninguna DIFIERE."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ORIGEN = RAIZ / "continuidad" / "ORIGEN.md"
FILA = re.compile(r"^\| `([^`]+)` \| `[^`]+` \| \d+ \| `([0-9a-f]{64})` \|")
MARCADOR = re.compile(rb"<<KORTEX_LITERAL:([A-Z0-9_]+)>>")
PEM = "mcp/kortex_mcp/clave_publica_mcp.pem"


def tabla(texto: str) -> dict[str, str]:
    return {m.group(1): m.group(2) for m in map(FILA.match, texto.splitlines()) if m}


def commit_literal() -> str:
    r = subprocess.run(["git", "log", "--diff-filter=A", "--format=%H", "--", "continuidad/ORIGEN.md"], cwd=RAIZ, capture_output=True,
                       text=True, check=True)
    hashes = r.stdout.split()
    if not hashes:
        raise SystemExit("No se encuentra el commit que añadió continuidad/ORIGEN.md")
    return hashes[-1]


def mostrar(ref: str, rel: str) -> bytes | None:
    r = subprocess.run(["git", "show", f"{ref}:continuidad/{rel}"], cwd=RAIZ, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def verificar(ref: str, valores: dict[str, str], zip_ruta: Path | None) -> tuple[list[str], int]:
    filas = tabla(mostrar(ref, "ORIGEN.md").decode("utf-8"))
    out, fallos = [], 0
    zf = zipfile.ZipFile(zip_ruta) if zip_ruta else None
    for rel, esperado in sorted(filas.items()):
        if zf is not None:
            if hashlib.sha256(zf.read("KortexMCP/" + rel)).hexdigest() != esperado:
                out.append(f"DIFIERE (ZIP) {rel}")
                fallos += 1
                continue
        if rel == "VERSION.txt":
            out.append(f"{'OK (ZIP)' if zf else 'NO_COMPROBADO'} {rel} (lo genera el empaquetado)")
            continue
        datos = mostrar(ref, rel)
        if datos is None:
            out.append(f"DIFIERE {rel} (no está en {ref[:12]})")
            fallos += 1
            continue
        if rel == PEM:
            out.append(f"{'OK (ZIP, por huella)' if zf else 'NO_COMPROBADO'} {rel} (clave pública: se inyecta en la construcción)")
            continue
        faltan = sorted({m.decode() for m in MARCADOR.findall(datos)} - set(valores))
        if faltan:
            out.append(f"SIN_VALORES {rel} ({', '.join(faltan)})")
            continue
        recon = MARCADOR.sub(lambda m: valores[m.group(1).decode()].encode(), datos)
        if hashlib.sha256(recon).hexdigest() == esperado:
            out.append(f"OK {rel}")
        else:
            out.append(f"DIFIERE {rel}")
            fallos += 1
    return out, fallos


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", type=Path, default=RAIZ / "continuidad" / "distribucion.local.json")
    ap.add_argument("--zip", type=Path, default=None)
    ap.add_argument("--ref", default=None)
    a = ap.parse_args(argv)
    valores = {}
    if a.config.is_file():
        valores = (json.loads(a.config.read_text(encoding="utf-8")).get("literal") or {})
    lineas, fallos = verificar(a.ref or commit_literal(), valores, a.zip)
    for x in lineas:
        print(x)
    print(f"verificar_origen: {sum(1 for x in lineas if x.startswith('OK'))} OK, {fallos} DIFIERE, "
          f"{sum(1 for x in lineas if x.startswith(('SIN_VALORES', 'NO_COMPROBADO')))} sin comprobar", file=sys.stderr)
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
