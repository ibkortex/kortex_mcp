"""Release de Kortex v1.0.0 en el MCP: fuente única (VERSION), coherencia del paquete y release del servidor (X-Kortex-Release)
en `estado` y `estado_sesion`, con aviso (sin bloqueo) si la versión mayor difiere. Sin red."""
from __future__ import annotations

import tomllib
from pathlib import Path

import httpx
import pytest

from mcps.kortex_mcp import cli, release

RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _limpia():
    release.olvidar_servidor()
    yield
    release.olvidar_servidor()


def test_version_fichero_unico_y_exacto():
    assert (RAIZ / "VERSION").read_bytes() == b"1.0.0\n"
    py = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    assert "version" not in py["project"] and py["project"]["dynamic"] == ["version"]
    assert py["tool"]["hatch"]["version"]["path"] == "VERSION"


def test_release_paquete_y_componente_coherentes():
    from importlib.metadata import version

    import mcps.kortex_mcp as paquete
    from mcps.kortex_mcp import server
    assert release.COMPONENTE == "kortex-mcp"
    assert release.release() == "1.0.0" == paquete.__version__ == server.__version__
    assert version("kortex-mcp") == "1.0.0"                     # metadatos generados desde VERSION
    assert server._USER_AGENT == "kortex-mcp/1.0.0"
    assert server.crear_servidor(False).version == "1.0.0"      # serverInfo.version del protocolo MCP


def test_cliente_anota_release_del_servidor_y_envia_la_suya(cliente, backend):
    backend.respuestas[("GET", "/knowledge/v1/me")] = httpx.Response(200, json={"ambitos": []},
                                                                      headers={"X-Kortex-Release": "1.0.0"})
    cliente.perfil()
    assert release.servidor() == "1.0.0"
    assert backend.ultima.headers["User-Agent"] == "kortex-mcp/1.0.0"


def test_cabecera_mal_formada_se_ignora(cliente, backend):
    backend.respuestas[("GET", "/knowledge/v1/me")] = httpx.Response(200, json={}, headers={"X-Kortex-Release": "<script>"})
    cliente.perfil()
    assert release.servidor() is None


def test_aviso_solo_si_difiere_la_mayor():
    assert release.aviso_incoherencia("1.0.0", "1.4.2") is None
    assert release.aviso_incoherencia("1.0.0", None) is None
    aviso = release.aviso_incoherencia("1.0.0", "2.0.0")
    assert aviso and "1.0.0" in aviso and "2.0.0" in aviso


def test_estado_sesion_muestra_las_dos_releases(home):
    from mcps.kortex_mcp.conocimiento import herramientas
    t = herramientas.estado_sesion_texto()
    assert "Release del MCP: kortex-mcp 1.0.0" in t and "aún no informada" in t
    release.anotar_servidor("2.1.0")
    t = herramientas.estado_sesion_texto()
    assert "Release del servidor: 2.1.0" in t and "versiones mayores distintas" in t


class _ClienteFalso:
    def __init__(self, cabecera=None, falla=False):
        self.cabecera, self.falla = cabecera, falla

    def __call__(self):
        return self

    def perfil(self):
        if self.falla:
            raise RuntimeError("sin red")
        release.anotar_servidor(self.cabecera)
        return {}


def _con_sesion(monkeypatch, vigente=True):
    from mcps.kortex_mcp.conocimiento import sesion
    monkeypatch.setattr(sesion.Almacen, "leer", lambda self: {"x": 1})
    monkeypatch.setattr(sesion, "vigente", lambda d: vigente)


def test_orden_estado_con_servidor_de_otra_mayor_avisa_sin_bloquear(home, monkeypatch, capsys):
    _con_sesion(monkeypatch)
    assert cli._estado(_ClienteFalso("2.0.0")) == 0
    out = capsys.readouterr().out
    assert "Release del MCP: kortex-mcp 1.0.0" in out
    assert "Release del servidor: 2.0.0" in out and "versiones mayores distintas" in out


def test_orden_estado_misma_release(home, monkeypatch, capsys):
    _con_sesion(monkeypatch)
    assert cli._estado(_ClienteFalso("1.0.0")) == 0
    out = capsys.readouterr().out
    assert "Release del servidor: 1.0.0" in out and "Aviso" not in out


def test_orden_estado_sin_sesion_o_sin_red_no_falla(home, monkeypatch, capsys):
    _con_sesion(monkeypatch, vigente=False)
    llamado = _ClienteFalso("9.9.9")
    assert cli._estado(llamado) == 0 and release.servidor() is None
    _con_sesion(monkeypatch)
    assert cli._estado(_ClienteFalso(falla=True)) == 0
    assert "aún no informada" in capsys.readouterr().out


def test_opcion_version(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--version"])
    assert e.value.code == 0 and capsys.readouterr().out.strip() == "kortex-mcp 1.0.0"
