"""Tres versiones separadas en el MCP (decisión del 21/12/2026): la del CLIENTE (paquete kortex-mcp, semver propio, 0.2.0), la release
de la PLATAFORMA Kortex (VERSION = sello común de los cinco repositorios; el servidor la anuncia en X-Kortex-Release) y el CONTRATO
(knowledge-api/1). Ningún sitio presenta la release de la plataforma como versión del cliente. Sin red."""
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


def test_sello_de_plataforma_y_version_del_cliente_separados():
    assert (RAIZ / "VERSION").read_bytes() == b"1.0.0\n"                       # sello de la plataforma (comprobar_release.py)
    assert release.plataforma_validada() == release.PLATAFORMA_VALIDADA == "1.0.0"
    py = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    assert py["project"]["dynamic"] == ["version"] and "version" not in py["project"]
    assert py["tool"]["hatch"]["version"]["path"] == "mcps/kortex_mcp/version_cliente.py"   # el paquete NO sale de VERSION
    assert release.version_cliente() == "0.2.0"
    assert release.version_cliente() != release.plataforma_validada()


def test_el_cliente_se_identifica_con_su_version_nunca_con_la_de_la_plataforma():
    import mcps.kortex_mcp as paquete
    from mcps.kortex_mcp import server
    from mcps.kortex_mcp.conocimiento import actualizacion
    assert release.COMPONENTE == "kortex-mcp" and release.CONTRATO == "knowledge-api/1"
    assert release.release() == "0.2.0" == paquete.__version__ == server.__version__ == actualizacion.instalada()
    assert server._USER_AGENT == "kortex-mcp/0.2.0"
    assert server.crear_servidor(False).version == "0.2.0"      # serverInfo.version del protocolo MCP
    assert release.identificacion_larga() == "kortex-mcp 0.2.0 (plataforma Kortex 1.0.0, contrato knowledge-api/1)"


def test_ningun_fichero_presenta_la_plataforma_como_version_del_cliente():
    textos = [(RAIZ / f).read_text(encoding="utf-8") for f in ("README.md", "mcps/kortex_mcp/server.py")]
    for t in textos:
        assert "tags/v1.0.0" not in t and "kortex-mcp/1.0.0" not in t and "kortex-mcp 1.0.0" not in t


def test_cliente_anota_release_del_servidor_y_envia_la_suya(cliente, backend):
    backend.respuestas[("GET", "/knowledge/v1/me")] = httpx.Response(200, json={"ambitos": []},
                                                                      headers={"X-Kortex-Release": "1.0.0"})
    cliente.perfil()
    assert release.servidor() == "1.0.0"
    assert backend.ultima.headers["User-Agent"] == "kortex-mcp/0.2.0"


def test_cabecera_mal_formada_se_ignora(cliente, backend):
    backend.respuestas[("GET", "/knowledge/v1/me")] = httpx.Response(200, json={}, headers={"X-Kortex-Release": "<script>"})
    cliente.perfil()
    assert release.servidor() is None


def test_aviso_solo_si_difiere_la_mayor_de_la_plataforma():
    assert release.aviso_incoherencia("1.0.0", "1.4.2") is None
    assert release.aviso_incoherencia("1.0.0", None) is None
    aviso = release.aviso_incoherencia("1.0.0", "2.0.0")
    assert aviso and "1.0.0" in aviso and "2.0.0" in aviso and "kortex-mcp 0.2.0" in aviso
    assert release.aviso_incoherencia() is None                                      # sin servidor anotado


def test_estado_sesion_muestra_las_tres_versiones(home):
    from mcps.kortex_mcp.conocimiento import herramientas
    t = herramientas.estado_sesion_texto()
    assert "Versión del cliente MCP: kortex-mcp 0.2.0" in t and "aún no informada" in t and "Contrato API: knowledge-api/1" in t
    release.anotar_servidor("2.1.0")
    t = herramientas.estado_sesion_texto()
    assert "Release de la plataforma Kortex (servidor, X-Kortex-Release): 2.1.0" in t and "otra versión mayor" in t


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
    assert "Versión del cliente MCP: kortex-mcp 0.2.0" in out
    assert "X-Kortex-Release): 2.0.0" in out and "otra versión mayor" in out


def test_orden_estado_misma_release(home, monkeypatch, capsys):
    _con_sesion(monkeypatch)
    assert cli._estado(_ClienteFalso("1.0.0")) == 0
    out = capsys.readouterr().out
    assert "X-Kortex-Release): 1.0.0" in out and "Aviso" not in out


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
    assert e.value.code == 0
    assert capsys.readouterr().out.strip() == "kortex-mcp 0.2.0 (plataforma Kortex 1.0.0, contrato knowledge-api/1)"
