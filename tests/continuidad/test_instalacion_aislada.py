"""Instalación de prueba aislada (continuidad/pruebas/instalacion_aislada.py): solo la COPIA cambia de canal y de clave de confianza,
y el entorno de sus procesos nunca es el del usuario real."""
from __future__ import annotations

import importlib.util
import subprocess

import pytest

from conftest import CONT, RAIZ


def _modulo():
    spec = importlib.util.spec_from_file_location("instalacion_aislada", CONT / "pruebas" / "instalacion_aislada.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


IA = _modulo()
PEM = b"-----BEGIN PUBLIC KEY-----\nMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEprueba\n-----END PUBLIC KEY-----\n"


@pytest.fixture
def copia_literal(tmp_path):
    """mcp/kortex_mcp/actualizacion.py y la clave tal cual los trae la 20261209 (commit literal)."""
    ref = subprocess.run(["git", "log", "--diff-filter=A", "--format=%H", "--", "continuidad/ORIGEN.md"], cwd=RAIZ, capture_output=True,
                         text=True, check=True).stdout.split()[-1]
    inst = tmp_path / "KortexMCP"
    for rel in ("mcp/kortex_mcp/actualizacion.py", "mcp/kortex_mcp/clave_publica_mcp.pem"):
        f = inst / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(subprocess.run(["git", "show", f"{ref}:continuidad/{rel}"], cwd=RAIZ, capture_output=True, check=True).stdout)
    return inst


def test_parchea_solo_canal_y_clave_de_la_copia(copia_literal):
    IA.parchear(copia_literal, "canal-dev.prueba.invalid", PEM)
    texto = (copia_literal / "mcp/kortex_mcp/actualizacion.py").read_text(encoding="utf-8")
    assert 'CDN_HOST = "canal-dev.prueba.invalid"' in texto and texto.count("CDN_HOST = ") == 1
    assert (copia_literal / "mcp/kortex_mcp/clave_publica_mcp.pem").read_bytes() == PEM


@pytest.mark.parametrize("host, pem, motivo", [
    ("https://canal.prueba.invalid/mcp", PEM, "solo el nombre del host"),
    ("canal.prueba.invalid", b"-----BEGIN CERTIFICATE-----", "clave PÚBLICA"),
])
def test_rechaza_host_o_clave_no_validos(copia_literal, host, pem, motivo):
    with pytest.raises(IA.Error, match=motivo):
        IA.parchear(copia_literal, host, pem)


def test_entorno_aislado_sin_variables_heredadas(tmp_path, monkeypatch):
    monkeypatch.setenv("KORTEX_API_URL", "https://no-debe-pasar.invalid")
    monkeypatch.setenv("AWS_PROFILE", "no-debe-pasar")
    r = IA.rutas(tmp_path / "prueba")
    e = IA.entorno(r)
    assert e["USERPROFILE"] == str(r["usuario"]) and e["KORTEX_HOME"] == str(r["usuario"] / ".kortex")
    assert "KORTEX_API_URL" not in e and "AWS_PROFILE" not in e and e["AWS_CONFIG_FILE"].endswith("no-config")
    assert IA.PUERTO_PRUEBA != 8765


def test_preparar_exige_el_zip_distribuido(tmp_path):
    z = tmp_path / "otro.zip"
    z.write_bytes(b"PK\x05\x06" + b"\0" * 18)
    (tmp_path / "pem").write_bytes(PEM)
    with pytest.raises(IA.Error, match="huella distinta"):
        IA.preparar(z, tmp_path / "dest", "canal.prueba.invalid", tmp_path / "pem", crear_venv=False)
