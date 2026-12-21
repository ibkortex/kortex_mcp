"""Versión puente: configuración de distribución firmada, anillo de claves por kid, canal configurable, antirretroceso, aplicación
también en stdio, prueba de arranque, cerrojo y vuelta atrás. Y compatibilidad del PRIMER salto: el verificador literal de la 20261209
(sin cambios) acepta el manifiesto de la puente."""
from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import zipfile

import pytest

from conftest import CANAL, CONT, RAIZ, distribucion_json, firmar

from kortex_mcp import actualizacion as A, distribucion as D


# ---------------------------------------------------------------------- configuración de distribución
def test_distribucion_valida_y_solo_firman_las_activas_no_revocadas(claves):
    d = D.validar(distribucion_json(claves))
    assert [c.kid for c in d.vigentes()] == ["prueba-poc", "prueba-oficial"]          # ni la revocada ni la prevista
    assert d.knowledge_url == "https://api.prueba.invalid/knowledge/v1" and d.kb_url.endswith("/kb/v1")
    assert d.firma == d.manifiesto + ".sig" and d.host_canal == "canal.prueba.invalid"


@pytest.mark.parametrize("cambio, motivo", [
    ({"esquema": "otro"}, "esquema"),
    ({"entorno": "actualizaciones"}, "entorno"),
    ({"servicio": {"api_url": "http://api.prueba.invalid", "knowledge_prefijo": "/knowledge/v1", "kb_prefijo": "/kb/v1",
                   "contrato": "knowledge-api/1"}}, "https"),
    ({"servicio": {"api_url": "https://api.prueba.invalid/x", "knowledge_prefijo": "/knowledge/v1", "kb_prefijo": "/kb/v1",
                   "contrato": "knowledge-api/1"}}, "solo esquema y host"),
    ({"servicio": {"api_url": "https://api.prueba.invalid", "knowledge_prefijo": "/../x", "kb_prefijo": "/kb/v1",
                   "contrato": "knowledge-api/1"}}, "knowledge_prefijo"),
    ({"servicio": {"api_url": "https://api.prueba.invalid", "knowledge_prefijo": "/knowledge/v1", "kb_prefijo": "/kb/v1",
                   "contrato": "knowledge-api/2"}}, "contrato"),
    ({"login": {"region": "zz-prueba-1", "pool_id": "zz-otra-2_x", "cliente_id": "clientemcplocalprueba"}}, "pool"),
    ({"canal": {"manifiesto": f"{CANAL}/mcp/v2/manifest.json", "paquetes": "https://otro.prueba.invalid/mcp/"}}, "MISMO host"),
    ({"canal": {"manifiesto": f"{CANAL}/mcp/v2/manifest.json?x=1", "paquetes": f"{CANAL}/mcp/"}}, "consulta"),
    ({"canal": {"manifiesto": "https://<host>/mcp/v2/manifest.json", "paquetes": f"{CANAL}/mcp/"}}, "canal.manifiesto"),
])
def test_distribucion_invalida_falla_cerrado(claves, cambio, motivo):
    with pytest.raises(D.Invalida, match=motivo):
        D.validar(distribucion_json(claves, **cambio))


def test_anillo_sin_clave_vigente_o_con_marcador_activo_no_vale(claves):
    solo_revocada = distribucion_json(claves)
    solo_revocada["anillo"]["claves"] = [solo_revocada["anillo"]["claves"][2]]
    with pytest.raises(D.Invalida, match="ninguna clave activa"):
        D.validar(solo_revocada)
    marcador = distribucion_json(claves)
    marcador["anillo"]["claves"][0]["pem"] = "<PEM>"
    with pytest.raises(D.Invalida, match="necesita su PEM"):
        D.validar(marcador)
    repetida = distribucion_json(claves)
    repetida["anillo"]["claves"][1]["pem"] = repetida["anillo"]["claves"][0]["pem"]
    with pytest.raises(D.Invalida, match="dos kid"):
        D.validar(repetida)


def test_revocacion_por_huella_aunque_cambie_el_kid(claves):
    d0 = D.validar(distribucion_json(claves))
    huella = next(c.spki_sha256 for c in d0.claves if c.kid == "prueba-oficial")
    j = distribucion_json(claves)
    j["anillo"]["revocadas"].append({"spki_sha256": huella})
    assert [c.kid for c in D.validar(j).vigentes()] == ["prueba-poc"]


def test_sin_distribucion_no_se_ofrece_nada(instalacion):
    instalacion.dist.unlink()
    D.olvidar()
    assert A.configuracion() is None and A.comprobar(http=object()) is None
    assert "configuración de distribución" in A.actualizar_ya()


# ---------------------------------------------------------------------- manifiesto y anillo
def manifiesto(version="20261222.0900-bbbbbbbbbbbb", kid="prueba-oficial", url=None, **extra) -> bytes:
    m = {"esquema": "kortex-mcp-manifest/2", "kid": kid, "version": version, "publicada": "2026-12-22T09:00:00Z",
         "url": url or f"{CANAL}/mcp/v2/KortexMCP_{version}.zip", "sha256": "c" * 64, "tamano": 1000,
         "origen": {"commit": version[14:] + "0" * 28}, "novedades": ["Servicio oficial"], **extra}
    return json.dumps(m, sort_keys=True, separators=(",", ":")).encode()


def test_firma_valida_de_cualquier_clave_vigente(instalacion, claves):
    for nombre, kid in (("poc", "prueba-poc"), ("oficial", "prueba-oficial")):
        m = manifiesto(kid=kid)
        assert A.validar_manifiesto(m, firmar(claves[nombre], m))["kid"] == kid


@pytest.mark.parametrize("caso, motivo", [
    ("sin_firma", "no trae firma"),
    ("basura", "ninguna clave vigente"),
    ("ajena", "ninguna clave vigente"),
    ("revocada", "ninguna clave vigente"),
    ("kid_cambiado", "kid del manifiesto"),
    ("sin_kid", "kid del manifiesto"),
    ("otro_host", "canal de Kortex"),
    ("fuera_de_prefijo", "canal de Kortex"),
    ("enorme", "demasiado grande"),
])
def test_rechazos(instalacion, claves, caso, motivo):
    m = manifiesto()
    firma = firmar(claves["oficial"], m)
    if caso == "sin_firma":
        firma = b""
    elif caso == "basura":
        firma = b"QUJD"
    elif caso == "ajena":
        firma = firmar(claves["ajena"], m)
    elif caso == "revocada":
        m = manifiesto(kid="prueba-revocada")
        firma = firmar(claves["revocada"], m)
    elif caso == "kid_cambiado":
        m = manifiesto(kid="prueba-poc")                      # firmado con la oficial pero dice ser de la PoC
        firma = firmar(claves["oficial"], m)
    elif caso == "sin_kid":
        d = json.loads(m)
        del d["kid"]
        m = json.dumps(d).encode()
        firma = firmar(claves["oficial"], m)
    elif caso == "otro_host":
        m = manifiesto(url="https://otro.prueba.invalid/mcp/v2/x.zip")
        firma = firmar(claves["oficial"], m)
    elif caso == "fuera_de_prefijo":
        m = manifiesto(url=f"{CANAL}/otra/x.zip")
        firma = firmar(claves["oficial"], m)
    elif caso == "enorme":
        m = manifiesto(relleno="x" * 5000)
        firma = firmar(claves["oficial"], m)
    with pytest.raises(A.Rechazo, match=motivo):
        A.validar_manifiesto(m, firma)


@pytest.mark.parametrize("version", ["20261221.1000-bbbbbbbbbbbb", "20261209.1344-8448f37b92af"])
def test_nunca_se_baja_ni_se_repite_version(instalacion, claves, version):
    m = manifiesto(version=version)
    with pytest.raises(A.NoPosterior):
        A.validar_manifiesto(m, firmar(claves["oficial"], m))


class _R:
    def __init__(self, codigo, contenido=b""):
        self.status_code, self.content = codigo, contenido


class _Canal:
    def __init__(self, rutas):
        self.rutas, self.pedidas = rutas, []

    def get(self, url, **kw):
        self.pedidas.append(url)
        return self.rutas.get(url, _R(404))


def test_comprobar_lee_el_canal_de_la_configuracion_firmada(instalacion, claves):
    m = manifiesto()
    canal = _Canal({f"{CANAL}/mcp/v2/manifest.json": _R(200, m), f"{CANAL}/mcp/v2/manifest.json.sig": _R(200, firmar(claves["oficial"], m))})
    assert A.comprobar(canal)["version"] == "20261222.0900-bbbbbbbbbbbb"
    assert canal.pedidas == [f"{CANAL}/mcp/v2/manifest.json", f"{CANAL}/mcp/v2/manifest.json.sig"]


def test_manifiesto_sin_firma_publicada_se_rechaza(instalacion, claves):
    canal = _Canal({f"{CANAL}/mcp/v2/manifest.json": _R(200, manifiesto())})
    assert A.comprobar(canal) is None and "no trae firma" in A._estado["error"]


# ---------------------------------------------------------------------- aplicar: stdio, prueba de arranque, cerrojo, vuelta atrás
def paquete(version: str, dist: dict, extra: dict | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("KortexMCP/VERSION.txt", f"version: {version}\ncommit: {version[14:]}{'0' * 28}\n")
        if "mcp/kortex_mcp/distribucion.json" not in (extra or {}):
            z.writestr("KortexMCP/mcp/kortex_mcp/distribucion.json", json.dumps(dist))
        z.writestr("KortexMCP/mcp/kortex_mcp/nuevo.py", "X = 1\n")
        for rel in A.REQUISITOS:
            z.writestr("KortexMCP/" + rel, (CONT / rel).read_bytes())
        for k, v in (extra or {}).items():
            z.writestr("KortexMCP/" + k, v)
    return buf.getvalue()


def preparar(instalacion, claves, version="20261222.0900-bbbbbbbbbbbb", aceptada=True, extra=None):
    import hashlib
    datos = paquete(version, distribucion_json(claves), extra)
    m = json.loads(manifiesto(version=version))
    m.update(sha256=hashlib.sha256(datos).hexdigest(), tamano=len(datos))
    mb = json.dumps(m, sort_keys=True, separators=(",", ":")).encode()
    d = A.DIR / version
    d.mkdir(parents=True)
    (d / f"KortexMCP_{version}.zip").write_bytes(datos)
    (d / "manifest.json").write_bytes(mb)
    (d / "manifest.json.sig").write_bytes(firmar(claves["oficial"], mb))
    lista = {"version": version, "sha256": m["sha256"], "tamano": m["tamano"], "kid": "prueba-oficial"}
    if aceptada:
        lista["aceptada"] = "2026-12-22T09:00:00"
    (A.DIR / "lista.json").write_text(json.dumps(lista), encoding="utf-8")


def _ok(*a, **k):
    return subprocess.CompletedProcess(a, 0, "arranque OK", "")


def _falla(*a, **k):
    return subprocess.CompletedProcess(a, 1, "", "faltan herramientas o prompts: consultar")


def test_aplica_lo_aceptado_con_respaldo(instalacion, claves):
    (instalacion.raiz / "mcp" / "kortex_mcp" / "distribucion.json").write_text(json.dumps(distribucion_json(claves)), encoding="utf-8")
    preparar(instalacion, claves)
    assert A.aplicar_pendiente(python="py", ejecutar=_ok) == "20261222.0900-bbbbbbbbbbbb"
    assert A.local() == "20261222.0900-bbbbbbbbbbbb" and (instalacion.raiz / "mcp" / "kortex_mcp" / "nuevo.py").exists()
    u = json.loads((A.DIR / "ultima.json").read_text(encoding="utf-8"))
    assert u["de"] == "20261221.1000-aaaaaaaaaaaa" and u["kid"] == "prueba-oficial"
    assert (A.DIR / "respaldo_20261221.1000-aaaaaaaaaaaa" / "VERSION.txt").exists()
    assert "Restaurada la versión 20261221.1000" in A.volver_atras() and A.local() == "20261221.1000-aaaaaaaaaaaa"


def test_no_aplica_lo_no_aceptado(instalacion, claves):
    preparar(instalacion, claves, aceptada=False)
    assert A.aplicar_pendiente(python="py", ejecutar=_ok) is None and A.local() == "20261221.1000-aaaaaaaaaaaa"


def test_si_la_version_nueva_no_arranca_vuelve_sola_a_la_anterior(instalacion, claves):
    preparar(instalacion, claves)
    assert A.aplicar_pendiente(python="py", ejecutar=_falla) is None
    assert A.local() == "20261221.1000-aaaaaaaaaaaa" and not (instalacion.raiz / "mcp" / "kortex_mcp" / "nuevo.py").exists()
    u = json.loads((A.DIR / "ultimo_fallo.json").read_text(encoding="utf-8"))
    assert "no arranca" in u["error"] and u["se_mantiene"] == "20261221.1000-aaaaaaaaaaaa"
    assert not (A.DIR / "ultima.json").exists()                     # la última actualización BUENA no se pisa


def test_paquete_con_distribucion_invalida_no_se_aplica(instalacion, claves):
    preparar(instalacion, claves, extra={"mcp/kortex_mcp/distribucion.json": "{}"})
    assert A.aplicar_pendiente(python="py", ejecutar=_ok) is None and A.local() == "20261221.1000-aaaaaaaaaaaa"


def test_cerrojo_un_solo_arranque_aplica(instalacion, claves):
    preparar(instalacion, claves)
    A.DIR.mkdir(parents=True, exist_ok=True)
    (A.DIR / "aplicando.lock").write_text("123")
    assert A.aplicar_pendiente(python="py", ejecutar=_ok) is None and A.local() == "20261221.1000-aaaaaaaaaaaa"


def test_en_stdio_la_aceptacion_dice_que_se_instala_al_reiniciar(instalacion, claves, monkeypatch):
    from kortex_mcp import confirmacion
    preparar(instalacion, claves, aceptada=False)
    A._estado["codigo"] = {"codigo": "abc123", "version": "20261222.0900-bbbbbbbbbbbb",
                           "sha256": json.loads((A.DIR / "lista.json").read_text())["sha256"], "hasta": 9e12}
    monkeypatch.setattr(confirmacion, "dialogo", lambda t, x: confirmacion.SI)
    r = A.actualizar_ya("abc123")
    assert "se instalará sola la próxima vez que arranque" in r and json.loads((A.DIR / "lista.json").read_text())["aceptada"]


@pytest.mark.parametrize("argv, arranca", [
    (["kortex.py"], True), (["kortex.py", "serve"], True), (["kortex.py", "servir", "--puerto", "8765"], True),
    (["kortex.py", "--perfil", "admin"], True), (["kortex.py", "login"], False), (["kortex.py", "estado"], False),
    (["kortex.py", "volver-atras"], False)])
def test_l1_el_lanzador_aplica_tambien_en_stdio(argv, arranca):
    spec = importlib.util.spec_from_file_location("lanzador_prueba", CONT / "mcp" / "kortex.py")
    texto = (CONT / "mcp" / "kortex.py").read_text(encoding="utf-8")
    codigo = texto.split("if _arranca_servidor(sys.argv):")[0]          # solo la decisión, sin arrancar nada
    ns = {"__file__": str(CONT / "mcp" / "kortex.py")}
    exec(compile(codigo, str(spec.origin), "exec"), ns)
    assert ns["_arranca_servidor"](argv) is arranca


# ---------------------------------------------------------------------- primer salto: el verificador INSTALADO (literal 20261209)
def verificador_20261209(tmp_path):
    """El actualizacion.py de la 20261209 tal cual se importó (commit literal), con el host del canal de prueba en su marcador."""
    r = subprocess.run(["git", "log", "--diff-filter=A", "--format=%H", "--", "continuidad/ORIGEN.md"], cwd=RAIZ, capture_output=True,
                       text=True, check=True)
    literal = r.stdout.split()[-1]
    fuente = subprocess.run(["git", "show", f"{literal}:continuidad/mcp/kortex_mcp/actualizacion.py"], cwd=RAIZ, capture_output=True,
                            check=True).stdout.decode("utf-8")
    fuente = fuente.replace("<<KORTEX_LITERAL:CDN_HOST_POC>>", "canal.prueba.invalid")
    f = tmp_path / "actualizacion_20261209.py"
    f.write_text(fuente, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("actualizacion_20261209", f)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["actualizacion_20261209"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_la_20261209_sin_cambios_acepta_el_manifiesto_y_el_paquete_de_la_puente(tmp_path, claves):
    import hashlib
    viejo = verificador_20261209(tmp_path)
    version = "20261222.0900-bbbbbbbbbbbb"
    datos = paquete(version, distribucion_json(claves))
    m = json.loads(manifiesto(version=version, kid="prueba-poc"))
    m.update(sha256=hashlib.sha256(datos).hexdigest(), tamano=len(datos))
    mb = json.dumps(m, sort_keys=True, separators=(",", ":")).encode()
    inst = tmp_path / "inst"
    for rel in viejo.REQUISITOS:
        (inst / rel).parent.mkdir(parents=True, exist_ok=True)
        (inst / rel).write_bytes((CONT / rel).read_bytes())
    ok = viejo.validar_manifiesto(mb, firmar(claves["poc"], mb), clave=claves["poc"].public_key(), instalada="20261209.1344-8448f37b92af")
    assert ok["version"] == version
    viejo.revisar_zip(datos, ok, raiz=inst)                         # rutas, VERSION.txt y dependencias idénticas: se instala sola
    with pytest.raises(viejo.Rechazo):                               # y sigue sin aceptar una firma de otra clave
        viejo.validar_manifiesto(mb, firmar(claves["oficial"], mb), clave=claves["poc"].public_key(), instalada="20261209.1344-8448f37b92af")
