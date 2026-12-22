"""S07 · canal oficial de PROD (preparación; no se publica nada): la configuración de PROD no reutiliza nada de DEV (clave, huella,
host, bucket, alias, pool, cliente), la clave de DEV queda revocada, una sesión de DEV no vale con la distribución de PROD y
`verificar_canal en-vivo` acepta un canal bien publicado y rechaza el que no lo está (firma, origen, versión, huella, entorno).
Claves efímeras generadas en memoria; sin red ni AWS."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import zipfile

import pytest
from conftest import CONT, REGION, firmar, jwt, pem
from cryptography.hazmat.primitives.asymmetric import ec

from kortex_mcp import actualizacion as A, distribucion as D

_spec = importlib.util.spec_from_file_location("verificar_canal_s07", CONT / "tools" / "verificar_canal.py")
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)

HOST_PROD = "mcp.prod.invalid"
HOST_DEV = "mcp-dev.prod.invalid"


def _huella(clave) -> str:
    return D.huella_spki(clave.public_key())


def config(entorno: str, clave, kid: str, extra_anillo=(), revocadas=(), host=None, **cambios) -> dict:
    host = host or (HOST_PROD if entorno == "prod" else HOST_DEV)
    d = {"esquema": "kortex-mcp-distribucion/1", "entorno": entorno}
    d["servicio"] = {"api_url": f"https://api-{entorno}.prod.invalid", "knowledge_prefijo": "/knowledge/v1", "kb_prefijo": "/kb/v1",
                     "contrato": "knowledge-api/1", "web_url": f"https://app-{entorno}.prod.invalid"}
    d["login"] = {"region": REGION, "pool_id": f"{REGION}_{entorno}pool", "cliente_id": f"cliente{entorno}mcp"}
    d["canal"] = {"manifiesto": f"https://{host}/mcp/v2/manifest.json", "paquetes": f"https://{host}/mcp/"}
    d["anillo"] = {"claves": [{"kid": kid, "estado": "activa", "pem": pem(clave)}, *extra_anillo], "revocadas": list(revocadas)}
    d.update(cambios.pop("distribucion", {}))
    pub = {"url_paquetes": f"https://{host}/mcp/v2/", "s3_canal": f"s3://kortex-{entorno}-mcp-canal-1/mcp/v2/",
           "kms_clave": f"alias/kortex-{entorno}-mcp-firma", "cloudfront_distribucion": f"DIST{entorno.upper()}", "perfil_aws": entorno}
    pub.update(cambios.pop("publicacion", {}))
    return {"distribucion": d, "publicacion": pub}


@pytest.fixture
def k():
    return {"dev": ec.generate_private_key(ec.SECP256R1()), "prod": ec.generate_private_key(ec.SECP256R1()),
            "poc": ec.generate_private_key(ec.SECP256R1())}


@pytest.fixture
def dev(k):
    return config("dev", k["dev"], "kortex-dev-mcp-1")


@pytest.fixture
def prod(k, dev):
    rev = [{"kid": "kortex-dev-mcp-1", "spki_sha256": _huella(k["dev"]), "motivo": "clave de DEV"}]
    return config("prod", k["prod"], "kortex-prod-mcp-1", revocadas=rev)


def _fallos(res):
    return [t for ok, t in res if not ok]


# ---------------------------------------------------------------------- separación DEV / PROD
def test_prod_bien_separada_pasa(prod, dev):
    assert _fallos(V.separacion(prod, dev)) == []


def test_reutilizar_la_clave_de_dev_en_prod_se_detecta(k, dev):
    mala = config("prod", k["dev"], "kortex-prod-mcp-1")                       # PROD firmando con el material de DEV
    f = _fallos(V.separacion(mala, dev))
    assert any("huella SPKI de DEV" in t for t in f) and any("revocadas" in t for t in f)
    mala2 = config("prod", k["prod"], "kortex-dev-mcp-1")                       # el kid de DEV en el anillo de PROD
    assert any("kid de DEV" in t for t in _fallos(V.separacion(mala2, dev)))


def test_clave_de_dev_activa_en_prod_se_detecta(k, dev, prod):
    prod["distribucion"]["anillo"]["claves"].append({"kid": "kortex-dev-mcp-1", "estado": "activa", "pem": pem(k["dev"])})
    assert any("ninguna clave de DEV activa" in t for t in _fallos(V.separacion(prod, dev)))


@pytest.mark.parametrize("campo,valor,texto", [
    (("distribucion", "login", "pool_id"), f"{REGION}_devpool", "pool de login"),
    (("distribucion", "login", "cliente_id"), "clientedevmcp", "cliente de login"),
    (("distribucion", "servicio", "api_url"), "https://api-dev.prod.invalid", "API"),
    (("publicacion", "s3_canal"), "s3://kortex-dev-mcp-canal-1/mcp/v2/", "bucket"),
    (("publicacion", "kms_clave"), "alias/kortex-dev-mcp-firma", "alias KMS"),
    (("publicacion", "cloudfront_distribucion"), "DISTDEV", "CloudFront"),
])
def test_cada_identificador_reutilizado_de_dev_se_detecta(prod, dev, campo, valor, texto):
    d = prod
    for c in campo[:-1]:
        d = d[c]
    d[campo[-1]] = valor
    assert any(texto in t for t in _fallos(V.separacion(prod, dev))), texto


def test_el_canal_de_prod_no_puede_estar_en_el_host_de_dev(k, dev):
    mala = config("prod", k["prod"], "kortex-prod-mcp-1", host=HOST_DEV,
                  revocadas=[{"kid": "kortex-dev-mcp-1", "spki_sha256": _huella(k["dev"]), "motivo": "x"}])
    f = _fallos(V.separacion(mala, dev))
    assert any("canal distinto del de DEV" in t for t in f) and any("sin marca de DEV" in t for t in f)


def test_entorno_y_marcadores(prod, dev):
    prod["distribucion"]["entorno"] = "dev"
    assert any("entorno = prod" in t for t in _fallos(V.separacion(prod, dev)))
    prod["distribucion"]["entorno"] = "prod"
    prod["publicacion"]["perfil_aws"] = "<perfil>"
    assert any("sin marcadores" in t for t in _fallos(V.separacion(prod, dev)))


def test_fase_oficial_exige_solo_la_clave_de_prod_activa(k, dev, prod):
    prod["distribucion"]["anillo"]["claves"].append({"kid": "kortex-poc-mcp-2026-11", "estado": "activa", "pem": pem(k["poc"])})
    assert _fallos(V.separacion(prod, dev, "puente")) == []                     # primer salto: la de las instalaciones sigue
    f = _fallos(V.separacion(prod, dev, "oficial"))
    assert any("única activa" in t for t in f) and any("demás claves, revocadas" in t for t in f)
    prod["distribucion"]["anillo"]["revocadas"].append({"kid": "kortex-poc-mcp-2026-11", "motivo": "rotada"})
    prod["distribucion"]["anillo"]["claves"] = [c for c in prod["distribucion"]["anillo"]["claves"] if c["kid"] != "kortex-poc-mcp-2026-11"]
    assert _fallos(V.separacion(prod, dev, "oficial")) == []


def test_la_plantilla_publica_no_lleva_valores_reales():
    plantilla = json.loads((CONT / "canales" / "prod.ejemplo.json").read_text(encoding="utf-8"))
    assert _fallos(V.separacion(plantilla, None, "puente", ejemplo=True)) == []
    crudo = json.dumps(plantilla)
    import re
    for real in ("kortexplatform", "amazonaws", "cloudfront.net"):
        assert real not in crudo
    assert not re.search(r"\b\d{12}\b", crudo) and not re.search(r"[a-z]{2}-[a-z]+-\d_[A-Za-z0-9]{9}", crudo)     # cuenta o pool reales
    assert plantilla["distribucion"]["entorno"] == "prod" and plantilla["distribucion"]["funciones"] == []


def test_una_sesion_de_dev_no_vale_con_la_distribucion_de_prod(k, dev, prod):
    """El emisor de los tokens (pool) distingue las sesiones: la de DEV no se acepta en PROD ni viceversa."""
    from kortex_mcp.oficial.sesion import vigente
    import time
    dd, dp = D.validar(dev["distribucion"]) if False else None, None
    dev_d = dev["distribucion"]
    prod_d = prod["distribucion"]
    for d in (dev_d, prod_d):                                                   # PEM de prueba válidas en el anillo
        assert d["anillo"]["claves"][0]["pem"].startswith("-----BEGIN PUBLIC KEY-----")
    dist_dev, dist_prod = D.validar(dev_d), D.validar(prod_d)
    assert dist_dev.emisor != dist_prod.emisor
    iss_dev = dist_dev.emisor
    token = {"acceso": jwt(time.time() + 3600, iss=iss_dev, client_id=dev_d["login"]["cliente_id"]), "refresco": "R"}
    assert vigente(token, dist_dev) and not vigente(token, dist_prod)


# ---------------------------------------------------------------------- canal en vivo
VERSION_VIEJA = "20261221.1000-aaaaaaaaaaaa"
VERSION_NUEVA = "20261222.1500-bbbbbbbbbbbb"


def _paquete(dist_json: dict, version=VERSION_NUEVA) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("KortexMCP/VERSION.txt", f"version: {version}\ncommit: {version[14:] * 4}\n")
        z.writestr("KortexMCP/mcp/kortex_mcp/distribucion.json", json.dumps(dist_json))
        z.writestr("KortexMCP/mcp/kortex_mcp/__init__.py", "")
        for rel in A.REQUISITOS:
            z.writestr("KortexMCP/" + rel, (CONT / rel).read_bytes())
    return b.getvalue()


def _canal(prod, clave_firma, kid, *, version=VERSION_NUEVA, dist_paquete=None, host=HOST_PROD, tamano_mal=False, url=None):
    zbytes = _paquete(dist_paquete or prod["distribucion"], version)
    m = {"esquema": A.ESQUEMA, "kid": kid, "version": version, "publicada": "2026-12-22T15:00:00Z",
         "url": url or f"https://{host}/mcp/v2/KortexMCP_{version}.zip", "sha256": hashlib.sha256(zbytes).hexdigest(),
         "tamano": len(zbytes) + (1 if tamano_mal else 0), "origen": {"commit": version[14:]}, "novedades": ["prueba"]}
    mb = json.dumps(m, sort_keys=True).encode()
    fb = firmar(clave_firma, mb)
    return {f"https://{host}/mcp/v2/manifest.json": (200, mb), f"https://{host}/mcp/v2/manifest.json.sig": (200, fb),
            m["url"]: (200, zbytes)}


def _get(ficheros):
    return lambda url: ficheros.get(url, (404, b""))


def test_en_vivo_canal_correcto(k, prod):
    dist = D.validar(prod["distribucion"])
    res = V.en_vivo(dist, VERSION_VIEJA, _get(_canal(prod, k["prod"], "kortex-prod-mcp-1")))
    assert _fallos(res) == [] and len(res) >= 10


def test_en_vivo_firmado_con_la_clave_de_dev_se_rechaza(k, prod, dev):
    dist = D.validar(prod["distribucion"])
    res = V.en_vivo(dist, VERSION_VIEJA, _get(_canal(prod, k["dev"], "kortex-dev-mcp-1")))
    f = _fallos(res)
    assert f and "no pasa la validación" in f[0] and "clave no autorizada o revocada" in f[0]


def test_en_vivo_version_no_posterior(k, prod):
    dist = D.validar(prod["distribucion"])
    res = V.en_vivo(dist, VERSION_NUEVA, _get(_canal(prod, k["prod"], "kortex-prod-mcp-1")))
    assert any("no es posterior" in t for t in _fallos(res))


def test_en_vivo_paquete_en_otro_host(k, prod):
    dist = D.validar(prod["distribucion"])
    res = V.en_vivo(dist, VERSION_VIEJA, _get(_canal(prod, k["prod"], "kortex-prod-mcp-1", url="https://otro.invalid/mcp/v2/x.zip")))
    assert any("URL del paquete" in t for t in _fallos(res))


def test_en_vivo_huella_o_tamano_distintos(k, prod):
    dist = D.validar(prod["distribucion"])
    res = V.en_vivo(dist, VERSION_VIEJA, _get(_canal(prod, k["prod"], "kortex-prod-mcp-1", tamano_mal=True)))
    assert any("tamaño" in t.lower() or "huella" in t.lower() for t in _fallos(res))


def test_en_vivo_paquete_de_otro_entorno(k, prod, dev):
    dist = D.validar(prod["distribucion"])
    ajeno = dict(dev["distribucion"], anillo=prod["distribucion"]["anillo"], canal=prod["distribucion"]["canal"])
    res = V.en_vivo(dist, VERSION_VIEJA, _get(_canal(prod, k["prod"], "kortex-prod-mcp-1", dist_paquete=ajeno)))
    assert any("mismo entorno" in t or "misma API" in t for t in _fallos(res))


def test_en_vivo_sin_publicar(prod):
    dist = D.validar(prod["distribucion"])
    res = V.en_vivo(dist, VERSION_VIEJA, _get({}))
    assert any("manifest.json responde 200" in t for t in _fallos(res))


def test_en_vivo_paquete_que_reactiva_una_clave_revocada(k, prod):
    dist = D.validar(prod["distribucion"])
    d = json.loads(json.dumps(prod["distribucion"]))
    d["anillo"]["claves"].append({"kid": "kortex-dev-mcp-1", "estado": "activa", "pem": pem(k["dev"])})
    d["anillo"]["revocadas"] = []
    res = V.en_vivo(dist, VERSION_VIEJA, _get(_canal(prod, k["prod"], "kortex-prod-mcp-1", dist_paquete=d)))
    assert any("reactiva claves revocadas" in t for t in _fallos(res))


def test_la_herramienta_no_firma_ni_sube_nada():
    import ast
    arbol = ast.parse((CONT / "tools" / "verificar_canal.py").read_text(encoding="utf-8"))
    importados = {n.names[0].name.split(".")[0] for n in ast.walk(arbol) if isinstance(n, ast.Import)} | \
                 {n.module.split(".")[0] for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom) and n.module}
    assert not importados & {"boto3", "botocore", "subprocess", "requests", "http", "socket", "ssl"}, importados
    llamadas = {n.func.attr for n in ast.walk(arbol) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert not llamadas & {"sign", "put", "post", "upload_file", "put_object", "system", "run", "Popen"}, llamadas
    assert not [n for n in ast.walk(arbol) if isinstance(n, ast.keyword) and n.arg in ("data", "method")]     # solo GET


def test_cli_separacion_con_ejemplo(capsys):
    assert V.main(["separacion", "--prod", str(CONT / "canales" / "prod.ejemplo.json"), "--ejemplo"]) == 0
    assert "✓" in capsys.readouterr().out
    assert V.main(["separacion", "--prod", str(CONT / "canales" / "prod.ejemplo.json")]) == 1      # con marcadores no vale para publicar


# ---------------------------------------------------------------------- fase previa al apply
def _previa(prod):
    prod["distribucion"]["login"]["cliente_id"] = "<sale del apply>"
    prod["distribucion"]["anillo"]["claves"][0]["pem"] = "<PEM de PROD: sale del apply>"
    prod["publicacion"]["s3_canal"] = "s3://kortex-prod-mcp-canal-<cuenta>/mcp/v2/"
    prod["publicacion"]["cloudfront_distribucion"] = "<sale del apply>"
    return prod


def test_previa_admite_solo_lo_que_no_existe_hasta_el_apply(prod, dev):
    res = V.separacion(_previa(prod), dev, previa=True)
    assert _fallos(res) == []
    pendientes = [t for ok, t in res if t.startswith("pendiente tras el apply")]
    assert any("cliente mcp-local" in t for t in pendientes) and any("cliente de login distinto" in t for t in pendientes)
    sin = V.separacion(_previa(prod), dev)                                         # sin --previa, los marcadores son un fallo
    assert any("sin marcadores" in t for t in _fallos(sin))


def test_previa_no_perdona_otros_marcadores_ni_la_reutilizacion_de_dev(prod, dev, k):
    p = _previa(prod)
    p["distribucion"]["login"]["pool_id"] = "<pool>"
    assert any("sobran: distribucion.login.pool_id" in t for t in _fallos(V.separacion(p, dev, previa=True)))
    p = _previa(prod)
    p["distribucion"]["anillo"]["claves"][0]["pem"] = pem(k["dev"])                # la clave de DEV como clave de PROD
    p["distribucion"]["anillo"]["claves"][0]["kid"] = "kortex-prod-mcp-1"
    assert any("huella SPKI de DEV" in t for t in _fallos(V.separacion(p, dev, previa=True)))
    p = _previa(prod)
    p["publicacion"]["kms_clave"] = "alias/kortex-dev-mcp-firma"
    assert any("alias KMS" in t for t in _fallos(V.separacion(p, dev, previa=True)))
    p = _previa(prod)
    p["distribucion"]["anillo"]["revocadas"] = []
    assert any("revocados" in t or "revocadas" in t for t in _fallos(V.separacion(p, dev, previa=True)))


# ---------------------------------------------------------------------- reinstalación con la clave de PROD (D-039)
def _zip_instalacion(dist_json, extra=(), sin=()):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for n in V.ARCHIVOS_INSTALACION:
            if n not in sin:
                z.writestr("KortexMCP/" + n, "x")
        z.writestr("KortexMCP/mcp/kortex_mcp/distribucion.json", json.dumps(dist_json))
        for n in extra:
            z.writestr("KortexMCP/" + n, "x")
    return b.getvalue()


def test_solo_prod_acepta_un_paquete_con_solo_la_clave_de_prod(k, prod):
    ajenas = {"PoC": pem(k["poc"]).encode(), "DEV": pem(k["dev"]).encode()}
    res = V.solo_prod(_zip_instalacion(prod["distribucion"]), ajenas, "kortex-prod-mcp-1")
    assert _fallos(res) == [] and len(res) >= 8


def test_solo_prod_rechaza_la_clave_de_la_poc_activa(k, prod):
    d = json.loads(json.dumps(prod["distribucion"]))
    d["anillo"]["claves"].append({"kid": "kortex-poc-mcp-2026-11", "estado": "activa", "pem": pem(k["poc"])})
    f = _fallos(V.solo_prod(_zip_instalacion(d), {"PoC": pem(k["poc"]).encode()}))
    assert any("UNA sola clave" in t for t in f) and any("«PoC» NO está" in t for t in f)


def test_solo_prod_rechaza_dev_restos_de_la_poc_y_paquetes_incompletos(k, prod):
    d = json.loads(json.dumps(prod["distribucion"]))
    d["anillo"]["claves"].append({"kid": "kortex-dev-mcp-1", "estado": "activa", "pem": pem(k["dev"])})
    d["anillo"]["revocadas"] = []
    assert any("DEV activa" in t for t in _fallos(V.solo_prod(_zip_instalacion(d))))
    assert any("ancla de confianza" in t for t in _fallos(V.solo_prod(_zip_instalacion(prod["distribucion"], extra=("mcp/kortex_mcp/clave_publica_mcp.pem",)))))
    f = _fallos(V.solo_prod(_zip_instalacion(prod["distribucion"], sin=("instalar.ps1",))))
    assert any("instalación completa" in t and "instalar.ps1" in t for t in f)
    assert _fallos(V.solo_prod(_zip_instalacion(prod["distribucion"], sin=("instalar.ps1",)), completo=False)) == []


def test_solo_prod_rechaza_un_paquete_de_otro_entorno(k, dev):
    assert any("entorno prod" in t for t in _fallos(V.solo_prod(_zip_instalacion(dev["distribucion"]))))


def test_el_cliente_que_instala_ese_paquete_no_acepta_una_firma_ajena(k, prod):
    """Comportamiento, no solo anillo: lo firmado con la clave de la PoC o la de DEV lo rechaza el verificador del cliente."""
    dist = D.validar(prod["distribucion"])
    datos = b'{"esquema":"kortex-mcp-manifest/2"}'
    for ajena in (k["poc"], k["dev"]):
        with pytest.raises(A.Rechazo, match="no es válida para ninguna clave vigente"):
            A.firmante(datos, firmar(ajena, datos), dist)
    assert A.firmante(datos, firmar(k["prod"], datos), dist) == "kortex-prod-mcp-1"
