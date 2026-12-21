"""El repositorio es PÚBLICO: ningún secreto ni identificador real. Las muestras se construyen en tiempo de ejecución para que este
fichero no contenga los patrones."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("barrido_secretos", RAIZ / "tools" / "barrido_secretos.py")
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)


def test_repositorio_limpio():
    assert B.barrer() == []


def test_ficheros_nuevos_sin_versionar_tambien_limpios():
    nuevos = [str(p) for p in (RAIZ / "mcps").rglob("*.py")] + [str(p) for p in (RAIZ / "tests").rglob("*.py")]
    nuevos += [str(p) for p in (RAIZ / "continuidad").rglob("*")                      # la línea de continuidad (salvo lo local)
               if p.is_file() and p.name != "distribucion.local.json" and "_construccion" not in p.parts
               and "__pycache__" not in p.parts and p.name != "distribucion.json"]
    assert B.barrer(nuevos) == []


def test_sin_bytecode_versionado():
    assert not [f for f in B.ficheros() if f.suffix == ".pyc" or "__pycache__" in f.parts]


@pytest.mark.parametrize("muestra, tipo", [
    ("kx_live_" + "Ab3" * 6, "clave kx_live_"),
    ("AK" + "IA" + "ABCDEFGHIJKLMNOP", "clave de acceso AWS"),
    ("-----BEGIN " + "PRIVATE KEY-----", "clave privada"),
    ("eu-west-1" + "_" + "AbCdEf123", "user pool de Cognito"),
    ("arn:aws:iam::" + "1" * 12 + ":role/x", "ARN con cuenta"),
    ("1" * 12 + ".dkr" + ".ecr.eu-west-1.amazonaws.com", "registro ECR"),
    ("d1a2b3c4d5e6" + ".cloud" + "front.net", "dominio CloudFront"),
    ("abc123def4" + ".execute" + "-api.eu-west-1.amazonaws.com", "dominio API Gateway"),
    ("persona" + "@" + "empresa.es", "correo"),
    ("https://cognito" + "-idp.eu-west-1.amazonaws.com/", "endpoint Cognito"),
    ("AWS_ACCOUNT=" + "1" * 12, "cuenta AWS"),
    ("C:" + "\\Users\\" + "nombre.apellido\\git", "ruta de usuario Windows"),
])
def test_detecta_cada_patron(muestra, tipo):
    assert (tipo, 1) in B.hallazgos_en_texto(f"x = '{muestra}'")


@pytest.mark.parametrize("muestra", ["kx_live_<id>_<secret>", "ana" + "@example.com", "https://api.prueba.invalid",
                                     "zz-prueba-1_pool", "%USERPROFILE%\\.kortex", "C:\\Users\\<usuario>",
                                     "sha256 " + "1" * 64])
def test_no_marca_marcadores(muestra):
    assert B.hallazgos_en_texto(muestra) == []


def test_historial_de_la_rama_barrible():
    """El modo --historial funciona sobre el propio repositorio (el resultado del rango a subir se revisa aparte)."""
    assert isinstance(B.barrer_historial("HEAD~1..HEAD"), list)
