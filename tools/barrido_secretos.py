"""Barrido de secretos e identificadores reales para este repositorio PÚBLICO.

Falla (código 1) si algún fichero versionado contiene:
  - claves personales `kx_live_` reales, claves de acceso AWS (AKIA/ASIA…), claves privadas PEM;
  - ids de user pool de Cognito (`<región>_<9 caracteres>`), ARN o registros ECR con número de cuenta;
  - dominios de CloudFront (`*.cloudfront.net`) o de API Gateway (`*.execute-api.*`);
  - endpoints de Cognito (`cognito-idp.<región>.amazonaws.com`), números de cuenta AWS junto a «account/cuenta»;
  - rutas de perfiles de usuario de Windows (`C:\\Users\\<nombre>`);
  - direcciones de correo (salvo dominios de ejemplo).
Uso: `python tools/barrido_secretos.py [ruta…]` (sin rutas: `git ls-files`), o `--historial <rango>` para barrer las líneas añadidas
en `git log -p <rango>` (lo que se va a subir, p. ej. `origin/develop..HEAD`). Lo ejecuta también tests/test_barrido_secretos.py."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PATRONES = {
    "clave kx_live_": re.compile(r"kx_live_[A-Za-z0-9]{12,}"),
    "clave de acceso AWS": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "clave privada": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
    "user pool de Cognito": re.compile(r"\b[a-z]{2}-[a-z]+-\d_[A-Za-z0-9]{9}\b"),
    "ARN con cuenta": re.compile(r"arn:aws[a-z-]*:[a-z0-9-]+:[a-z0-9-]*:\d{12}:"),
    "registro ECR": re.compile(r"\b\d{12}\.dkr\.ecr\."),
    "dominio CloudFront": re.compile(r"\b[a-z0-9]{8,}\.cloudfront\.net\b"),
    "dominio API Gateway": re.compile(r"\b[a-z0-9]{6,}\.execute-api\.[a-z0-9-]+\.amazonaws\.com\b"),
    "endpoint Cognito": re.compile(r"\bcognito-idp\.[a-z0-9-]+\.amazonaws\.com\b"),
    "cuenta AWS": re.compile(r"(?i)(?:account|cuenta)(?:[ _-]?id)?\W{0,6}\d{12}\b"),
    "ruta de usuario Windows": re.compile(r"(?i)\b[a-z]:[\\/]{1,2}users[\\/]{1,2}(?![<%$])[a-z0-9._-]+"),
    "correo": re.compile(r"\b[A-Za-z0-9._%+-]+@(?!example\.(?:com|org)\b|users\.noreply\.github\.com\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
}
OMITIR_SUFIJOS = (".lock", ".zip", ".png", ".jpg", ".ico", ".pyc")


def ficheros(rutas: list[str] | None = None) -> list[Path]:
    if rutas:
        return [Path(r) for r in rutas]
    salida = subprocess.run(["git", "ls-files", "-z"], cwd=RAIZ, capture_output=True, check=True).stdout
    return [RAIZ / n for n in salida.decode("utf-8").split("\0") if n]


def hallazgos_en_texto(texto: str) -> list[tuple[str, int]]:
    out = []
    for n, linea in enumerate(texto.splitlines(), 1):
        for nombre, rx in PATRONES.items():
            if rx.search(linea):
                out.append((nombre, n))
    return out


def barrer(rutas: list[str] | None = None) -> list[str]:
    out = []
    for f in ficheros(rutas):
        if f.suffix.lower() in OMITIR_SUFIJOS or not f.is_file():
            continue
        try:
            texto = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for nombre, n in hallazgos_en_texto(texto):
            rel = f.relative_to(RAIZ) if f.is_relative_to(RAIZ) else f
            out.append(f"{rel}:{n}: {nombre}")                    # nunca se imprime el valor encontrado
    return out


def barrer_historial(rango: str) -> list[str]:
    """Líneas AÑADIDAS en `git log -p <rango>` (todas las ramas del rango, ficheros de texto), sin imprimir el valor."""
    salida = subprocess.run(["git", "log", "-p", "--no-color", "--format=commit %h", rango], cwd=RAIZ, capture_output=True,
                            check=True).stdout.decode("utf-8", "replace")
    out, commit, fichero = [], "?", "?"
    for linea in salida.splitlines():
        if linea.startswith("commit "):
            commit = linea.split()[1]
        elif linea.startswith("+++ "):
            fichero = linea[6:] if linea.startswith("+++ b/") else linea[4:]
        elif linea.startswith("+") and not fichero.endswith(OMITIR_SUFIJOS):
            for nombre, _ in hallazgos_en_texto(linea[1:]):
                out.append(f"{commit} {fichero}: {nombre}")
    return out


def main(argv=None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    h = barrer_historial(args[1]) if args[:1] == ["--historial"] and len(args) == 2 else barrer(args)
    for x in h:
        print(x)
    print(f"barrido de secretos: {len(h)} hallazgo(s)", file=sys.stderr)
    return 1 if h else 0


if __name__ == "__main__":
    sys.exit(main())
