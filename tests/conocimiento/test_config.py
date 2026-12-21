"""Configuración por variables o fichero de usuario; nada codificado."""
from __future__ import annotations

import json

import pytest

from mcps.kortex_mcp.conocimiento import config


def test_fichero_con_entornos(sin_config, tmp_path, monkeypatch):
    f = tmp_path / "config.json"
    f.write_text(json.dumps({"entorno": "dev", "entornos": {
        "dev": {"api_url": "https://api-dev.prueba.invalid", "cognito_pool_id": "zz-prueba-1_dev", "cognito_client_id": "c-dev"},
        "prod": {"api_url": "https://api.prueba.invalid", "cognito_pool_id": "zz-prueba-1_prod", "cognito_client_id": "c-prod"}}}))
    monkeypatch.setenv("KORTEX_CONFIG", str(f))
    c = config.cargar().exigir()
    assert (c.entorno, c.region, c.knowledge_url) == ("dev", "zz-prueba-1", "https://api-dev.prueba.invalid/knowledge/v1")
    monkeypatch.setenv("KORTEX_ENTORNO", "prod")
    assert config.cargar().cliente == "c-prod"
    monkeypatch.setenv("KORTEX_ENTORNO", "../otro")
    with pytest.raises(config.ConfigIncompleta):
        config.cargar()


def test_exige_https_salvo_localhost(home, monkeypatch):
    monkeypatch.setenv("KORTEX_API_URL", "http://api.prueba.invalid")
    with pytest.raises(config.ConfigIncompleta, match="https"):
        config.cargar().exigir()
    monkeypatch.setenv("KORTEX_API_URL", "http://127.0.0.1:8080")
    assert config.cargar().exigir().knowledge_url == "http://127.0.0.1:8080/knowledge/v1"


def test_sin_configuracion_dice_que_falta(sin_config):
    assert not config.configurado()
    with pytest.raises(config.ConfigIncompleta, match="KORTEX_COGNITO_POOL_ID"):
        config.cargar().exigir()
