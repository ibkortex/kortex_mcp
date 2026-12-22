"""Prueba de extremo a extremo LOCAL de la continuidad del MCP instalado (Windows; nunca toca una instalación real).

Parte de una instalación equivalente a la de Redes: el ZIP distribuido 20261209 (se comprueba su huella) descomprimido en una carpeta
de trabajo, con su .venv creada con Python 3.14 y las dependencias fijadas con huellas (`pip --require-hashes`), registrada como la
usa Claude Desktop (stdio: `python mcp\\kortex.py`, sin argumentos) y, en otra copia, como la usa Claude Code (HTTP local con ficha).
En ESAS copias, y solo en ellas, la clave pública de confianza se sustituye por una de PRUEBA generada aquí (ancla de prueba). El
%USERPROFILE% de cada proceso apunta a la carpeta de trabajo, y todo el tráfico HTTPS pasa por el simulador local (continuidad/
pruebas/simulador.py), que solo atiende los hosts simulados: canal de actualizaciones, Cognito y knowledge-api/1.

Pasos (cada uno se registra en el informe):
  1. el MCP existente arranca (stdio y HTTP), con sus 14 herramientas y 2 prompts;
  2. detecta la actualización (versión puente firmada con la clave de prueba, publicada en el canal que lee la 20261209);
  3. se actualiza sin reinstalar: HTTP (se reinicia solo) y stdio (L1: la 20261209 no aplica en stdio; acción manual mínima
     `python mcp\\kortex.py serve` con la entrada cerrada);
  4. se autentica contra el servicio oficial simulado (SRP + TOTP), y la sesión de la PoC se invalida (revocada y borrada);
  5. sigue usando sus herramientas (las 14, con sus nombres, más las oficiales) con las tres versiones por separado;
  6. detecta una actualización futura firmada con la clave nueva del anillo y rechaza una sin firma, una con clave no autorizada, una
     con clave revocada, una con el kid cambiado y una versión anterior; la aplica en stdio al reiniciar; una versión que no arranca
     vuelve sola a la anterior; y `volver-atras` restaura la anterior.

  python continuidad/pruebas/e2e_continuidad.py --zip <KortexMCP_20261209.zip> [--trabajo <carpeta>] [--informe <fichero.md>]
         [--venv <.venv ya creada con 3.14 y requirements-hashes de la 20261209, se copia>]

Requisitos: Windows con escritorio (el diálogo de confirmación de Windows lo pulsa la propia prueba, como haría la persona) y acceso a
PyPI para crear la .venv (o --venv). Python 3.14 (`py -3.14`)."""
from __future__ import annotations

import argparse
import base64
import ctypes
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(RAIZ / "continuidad" / "tools"))
import simulador as SIM  # noqa: E402

ZIP_SHA256 = "8a21d325ada41c02c3b358c480157d6681e0d735900c041c50dc9664f51c158b"
VERSION_INSTALADA = "20261209.1344-8448f37b92af"
REGION, POOL, CLIENTE = "eu-west-1", "eu-west-1_OficialDePruebaE2E", "mcplocalpruebae2e"
API_HOST, CANAL_OFICIAL = "api.kortex.prueba.invalid", "canal-oficial.prueba.invalid"
USUARIO, CLAVE = "persona.redes@example.com", "Contraseña-de-prueba-E2E-1"
TOTP_SECRETO = b"secreto-totp-de-prueba-e2e"
POOL_POC, CLIENTE_POC = "eu-west-1_PocDePruebaE2E", "pocclientepruebae2e"
CONSULTA = ("quien_soy", "actualizar_mcp", "equipos_y_carpetas", "documentos", "consultar", "valorar_respuesta", "leer_documento",
            "preguntar_chat_web", "descargar_original", "revisar_ficha", "bloque_revision", "evidencia_revision", "guardar_revision",
            "exportar_revision")
OFICIALES = ("ver_evidencia", "estructura", "dudas", "responder_duda", "estado_documentos", "estado_cargas")
TITULO_DIALOGO = "Kortex · instalar actualización del MCP"


# ====================================================================== informe
class Informe:
    def __init__(self, trabajo: Path):
        self.trabajo, self.lineas, self.fallos = trabajo, [], 0

    def limpio(self, t: str) -> str:
        t = str(t).replace(str(self.trabajo), "<trabajo>").replace(str(self.trabajo).replace("\\", "\\\\"), "<trabajo>")
        t = t.replace(str(Path.home()), "<usuario>")
        for h in getattr(self, "ocultar", ()):
            t = t.replace(h, "<CDN de la PoC>")
        return t

    def paso(self, titulo: str):
        self.lineas.append(f"\n### {titulo}\n")

    def ok(self, cond: bool, texto: str, detalle: str = "") -> bool:
        self.lineas.append(f"- {'✅' if cond else '❌'} {self.limpio(texto)}" + (f" — {self.limpio(detalle)}" if detalle else ""))
        print(("OK   " if cond else "FALLO ") + self.limpio(texto), flush=True)
        if not cond:
            self.fallos += 1
        return cond

    def nota(self, texto: str):
        self.lineas.append(f"  - {self.limpio(texto)}")

    def cita(self, texto: str, max_lineas=12):
        ls = self.limpio(texto).splitlines()[:max_lineas]
        self.lineas.append("\n  ```\n" + "\n".join("  " + x for x in ls) + "\n  ```")


# ====================================================================== cliente MCP mínimo (stdio y HTTP local)
class MCPStdio:
    def __init__(self, orden: list[str], entorno: dict, cwd: Path, registro: Path):
        self.err = open(registro, "ab")
        self.p = subprocess.Popen(orden, cwd=str(cwd), env=entorno, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err)
        self.id = 0
        self.respuestas: dict = {}
        self.cv = threading.Condition()
        threading.Thread(target=self._leer, daemon=True).start()

    def _leer(self):
        for linea in self.p.stdout:
            try:
                m = json.loads(linea)
            except ValueError:
                continue
            with self.cv:
                if "id" in m:
                    self.respuestas[m["id"]] = m
                    self.cv.notify_all()

    def rpc(self, metodo: str, params: dict | None = None, timeout=180) -> dict:
        self.id += 1
        i = self.id
        self.p.stdin.write((json.dumps({"jsonrpc": "2.0", "id": i, "method": metodo, "params": params or {}}) + "\n").encode())
        self.p.stdin.flush()
        fin = time.time() + timeout
        with self.cv:
            while i not in self.respuestas:
                if time.time() > fin or self.p.poll() is not None:
                    raise RuntimeError(f"sin respuesta a {metodo} (proceso {'vivo' if self.p.poll() is None else 'terminado'})")
                self.cv.wait(0.5)
            return self.respuestas.pop(i)

    def avisar(self, metodo: str):
        self.p.stdin.write((json.dumps({"jsonrpc": "2.0", "method": metodo}) + "\n").encode())
        self.p.stdin.flush()

    def iniciar(self) -> dict:
        r = self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "e2e-continuidad", "version": "1"}})
        self.avisar("notifications/initialized")
        return r["result"]

    def cerrar(self):
        try:
            self.p.stdin.close()
            self.p.wait(30)
        except Exception:  # noqa: BLE001
            self.p.kill()
        self.err.close()


class MCPHttp:
    def __init__(self, puerto: int, ficha: str):
        self.url, self.ficha, self.id = f"http://127.0.0.1:{puerto}/mcp", ficha, 0

    def rpc(self, metodo: str, params: dict | None = None, timeout=180) -> dict:
        import requests
        self.id += 1
        r = requests.post(self.url, json={"jsonrpc": "2.0", "id": self.id, "method": metodo, "params": params or {}}, timeout=timeout,
                          headers={"Authorization": f"Bearer {self.ficha}", "Accept": "application/json, text/event-stream",
                                   "Content-Type": "application/json"}, proxies={"http": None, "https": None})
        r.raise_for_status()
        r.encoding = "utf-8"
        t = r.text
        if "text/event-stream" in r.headers.get("content-type", ""):
            t = ([x[5:].strip() for x in t.splitlines() if x.startswith("data:")] or [""])[-1]
        return json.loads(t)

    def iniciar(self) -> dict:
        return self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "e2e", "version": "1"}})["result"]


def herramientas(c) -> list[str]:
    return [t["name"] for t in c.rpc("tools/list")["result"]["tools"]]


def prompts(c) -> list[str]:
    return [p["name"] for p in c.rpc("prompts/list")["result"]["prompts"]]


def llamar(c, nombre: str, **args) -> tuple[str, bool]:
    r = c.rpc("tools/call", {"name": nombre, "arguments": args})
    res = r.get("result") or {}
    texto = "".join(x.get("text", "") for x in res.get("content") or [])
    if "error" in r:
        texto, res = json.dumps(r["error"], ensure_ascii=False), {"isError": True}
    return texto, bool(res.get("isError"))


# ====================================================================== el diálogo de Windows: lo pulsa la prueba, como la persona
class Pulsador:
    """Busca el diálogo de confirmación de la actualización y pulsa «Sí» (IDYES), como haría la persona. Solo esa ventana."""

    def __init__(self, titulo=TITULO_DIALOGO, respuesta=6):
        self.titulo, self.respuesta, self.pulsado, self._fin = titulo, respuesta, 0, threading.Event()
        self.hilo = threading.Thread(target=self._bucle, daemon=True)

    def _bucle(self):
        u = ctypes.windll.user32
        while not self._fin.is_set():
            h = u.FindWindowW(None, self.titulo)
            if h:
                time.sleep(0.5)
                u.PostMessageW(h, 0x0111, self.respuesta, 0)              # WM_COMMAND, IDYES
                self.pulsado += 1
                time.sleep(1.5)
            time.sleep(0.2)

    def __enter__(self):
        self.hilo.start()
        return self

    def __exit__(self, *a):
        self._fin.set()


# ====================================================================== preparación
def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def pem(clave) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return clave.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)


def firmar(clave, datos: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    return base64.b64encode(clave.sign(datos, ec.ECDSA(hashes.SHA256())))


def crear_venv(destino: Path, requisitos: Path, existente: Path | None) -> None:
    if existente:
        shutil.copytree(existente, destino, symlinks=False)
        return
    subprocess.run(["py", "-3.14", "-m", "venv", str(destino)], check=True)
    subprocess.run([str(destino / "Scripts" / "python.exe"), "-m", "pip", "install", "--disable-pip-version-check", "-q", "--require-hashes",
                    "--only-binary=:all:", "-r", str(requisitos)], check=True)


def entorno_base(home: Path, sim) -> dict:
    e = {k: v for k, v in os.environ.items() if not k.upper().startswith(("KORTEX_", "AWS_", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
                                                                            "REQUESTS_CA", "SSL_CERT", "CURL_CA", "PYTHON"))}
    (home / ".aws").mkdir(parents=True, exist_ok=True)
    e.update({"USERPROFILE": str(home), "HOME": str(home), "HOMEDRIVE": str(home)[:2], "HOMEPATH": str(home)[2:],
              "AWS_CONFIG_FILE": str(home / ".aws" / "no-config"), "AWS_SHARED_CREDENTIALS_FILE": str(home / ".aws" / "no-credenciales"),
              "AWS_EC2_METADATA_DISABLED": "true", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "KORTEX_CONFIRMACION": "dialogo",
              "KORTEX_DESCARGAS": str(home / "Descargas")})
    e.update(sim.entorno())
    return e


def version_txt(inst: Path) -> str | None:
    m = re.search(r"^version:\s*(\S+)", (inst / "VERSION.txt").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else None


def sesion_poc(inst: Path, entorno: dict) -> None:
    """Una sesión del servicio provisional, como la que tienen hoy las instalaciones (cifrada con DPAPI de esta cuenta)."""
    ahora = int(time.time())
    acceso = SIM.jwt({"iss": f"https://cognito-idp.{REGION}.amazonaws.com/{POOL_POC}", "client_id": CLIENTE_POC, "sub": "sub-poc",
                      "token_use": "access", "exp": ahora + 3 * 3600, "cognito:groups": []})
    t = json.dumps({"acceso": acceso, "refresco": "refresco-poc-prueba", "via": "srp", "entrada": ahora})
    codigo = ("import json, sys; sys.path.insert(0, sys.argv[1]); from kortex_mcp import credenciales, config; "
              "d = config.carpeta(); (d / 'sesion_consulta_ingesta.json').write_bytes(credenciales.dpapi_cifrar(sys.argv[2].encode())); "
              "(d / 'credenciales_consulta.json').write_text(json.dumps({'ingesta': {'usuario': 'persona.redes@example.com'}}))")
    subprocess.run([str(inst / ".venv" / "Scripts" / "python.exe"), "-I", "-c", codigo, str(inst / "mcp"), t], env=entorno, check=True,
                   capture_output=True)


def esperar_puerto(puerto: int, segundos=60) -> bool:
    import socket
    fin = time.time() + segundos
    while time.time() < fin:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", puerto)) == 0:
                return True
        time.sleep(0.5)
    return False


def pid_en_puerto(puerto: int) -> int | None:
    r = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True)
    for linea in r.stdout.splitlines():
        p = linea.split()
        if len(p) >= 5 and p[1].endswith(f":{puerto}") and p[3] == "LISTENING":
            return int(p[4])
    return None


def matar_si_es_de_la_prueba(pid: int | None, trabajo: Path) -> None:
    """Solo procesos cuya línea de órdenes está en la carpeta de trabajo de la prueba."""
    if not pid:
        return
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"], capture_output=True, text=True)
    if str(trabajo).lower() in (r.stdout or "").lower():
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)


def ficha(inst: Path, entorno: dict) -> str:
    r = subprocess.run([str(inst / ".venv" / "Scripts" / "python.exe"), str(inst / "mcp" / "kortex.py"), "registro"], env=entorno,
                       capture_output=True, text=True, encoding="utf-8")
    return re.search(r"Bearer ([A-Za-z0-9_\-]+)", r.stdout).group(1)


def zip_modificado(datos: bytes, version: str, cambios: dict[str, bytes]) -> bytes:
    """Un paquete derivado (otra versión y ficheros cambiados) para las variantes de la prueba."""
    src = zipfile.ZipFile(io.BytesIO(datos))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i in src.infolist():
            rel = i.filename[len("KortexMCP/"):]
            contenido = cambios.get(rel, src.read(i))
            if rel == "VERSION.txt":
                contenido = f"version: {version}\ncommit: {version[14:]}{'0' * 28}\n".encode()
            z.writestr(i.filename, contenido)
    return buf.getvalue()


def manifiesto(version: str, kid: str, datos: bytes, host: str, novedades=("Prueba",)) -> bytes:
    m = {"esquema": "kortex-mcp-manifest/2", "kid": kid, "version": version, "publicada": "2026-12-22T09:00:00Z",
         "url": f"https://{host}/mcp/v2/KortexMCP_{version}.zip", "sha256": sha256(datos), "tamano": len(datos),
         "origen": {"commit": version[14:] + "0" * (40 - len(version[14:]))}, "novedades": list(novedades)}
    return json.dumps(m, sort_keys=True, separators=(",", ":")).encode()


def mas_una_hora(v: str) -> str:
    import calendar
    return time.strftime("%Y%m%d.%H%M", time.gmtime(calendar.timegm(time.strptime(v[:13], "%Y%m%d.%H%M")) + 3600))


def canal(host: str, version: str, datos: bytes | None, m: bytes | None, firma: bytes | None) -> dict:
    out = {"/mcp/v2/manifest.json": m, "/mcp/v2/manifest.json.sig": firma}
    if datos is not None:
        out[f"/mcp/v2/KortexMCP_{version}.zip"] = datos
    return out


# ====================================================================== la prueba
def ejecutar(a) -> int:
    from cryptography.hazmat.primitives.asymmetric import ec
    import construir_puente as B

    trabajo = Path(a.trabajo or tempfile.mkdtemp(prefix="kortex_e2e_")).resolve()
    trabajo.mkdir(parents=True, exist_ok=True)
    inf = Informe(trabajo)
    zdatos = Path(a.zip).read_bytes()
    if sha256(zdatos) != ZIP_SHA256:
        print("El ZIP no es el distribuido 20261209 (huella distinta)", file=sys.stderr)
        return 2
    claves = {n: ec.generate_private_key(ec.SECP256R1()) for n in ("poc", "oficial", "revocada", "ajena")}

    # ---------------------------------------------------------------- 0. instalaciones equivalentes a la de Redes
    inf.paso("0. Preparación: instalación equivalente a la de Redes")
    inst = {}
    for nombre in ("stdio", "http"):
        d = trabajo / f"instalacion_{nombre}"
        shutil.rmtree(d, ignore_errors=True)
        zipfile.ZipFile(io.BytesIO(zdatos)).extractall(d)
        inst[nombre] = d / "KortexMCP"
    crear_venv(inst["stdio"] / ".venv", inst["stdio"] / "mcp" / "requirements-hashes.txt", Path(a.venv) if a.venv else None)
    shutil.copytree(inst["stdio"] / ".venv", inst["http"] / ".venv")
    py = {n: inst[n] / ".venv" / "Scripts" / "python.exe" for n in inst}
    ver_py = subprocess.run([str(py["stdio"]), "-c", "import sys, mcp, importlib.metadata as m; print(sys.version.split()[0], m.version('mcp'))"],
                            capture_output=True, text=True).stdout.strip()
    httpx = subprocess.run([str(py["stdio"]), "-c", "import importlib.util as u; print(u.find_spec('httpx') is None)"],
                           capture_output=True, text=True).stdout.strip()
    inf.ok(version_txt(inst["stdio"]) == VERSION_INSTALADA, f"ZIP distribuido (SHA-256 {ZIP_SHA256[:16]}…) descomprimido: {VERSION_INSTALADA}")
    inf.ok(ver_py.startswith("3.14"), f".venv con las dependencias fijadas por huella de la 20261209: Python y mcp = {ver_py}")
    inf.ok(httpx == "True", "la .venv instalada NO tiene httpx (la puente no puede depender de él)")
    cdn = re.search(r'^CDN_HOST = "([^"]+)"', (inst["stdio"] / "mcp/kortex_mcp/actualizacion.py").read_text(encoding="utf-8"), re.M).group(1)
    inf.ocultar = (cdn,)
    for n in inst:
        (inst[n] / "mcp/kortex_mcp/clave_publica_mcp.pem").write_bytes(pem(claves["poc"]))
    inf.ok(True, "ancla de confianza de PRUEBA puesta SOLO en estas copias (clave_publica_mcp.pem), generada en la prueba")

    sim = SIM.Simulador(trabajo / "sim", REGION, POOL, CLIENTE, API_HOST).arrancar()
    puerto = SIM.puerto_libre()
    try:
        return _pasos(a, inf, trabajo, zdatos, claves, inst, py, ver_py, cdn, sim, puerto, B)
    finally:
        matar_si_es_de_la_prueba(pid_en_puerto(puerto), trabajo)
        sim.parar()


def _pasos(a, inf, trabajo, zdatos, claves, inst, py, ver_py, cdn, sim, puerto, B) -> int:
    sim.cognito.alta(USUARIO, CLAVE, TOTP_SECRETO, "Persona de Redes (prueba)")
    home = {n: trabajo / f"usuario_{n}" for n in inst}
    env = {n: entorno_base(home[n], sim) for n in inst}
    sesion_poc(inst["stdio"], env["stdio"])
    inf.ok((home["stdio"] / ".kortex" / "sesion_consulta_ingesta.json").exists(),
           "sesión del servicio provisional (PoC) cifrada con DPAPI en el %USERPROFILE% de prueba, como la de los usuarios")

    # ---------------------------------------------------------------- versión puente (construida del commit) firmada con el ancla de prueba
    ring = {"claves": [{"kid": "prueba-poc", "estado": "activa", "pem": pem(claves["poc"]).decode()},
                       {"kid": "prueba-oficial", "estado": "activa", "pem": pem(claves["oficial"]).decode()},
                       {"kid": "prueba-revocada", "estado": "activa", "pem": pem(claves["revocada"]).decode()},
                       {"kid": "prueba-futura", "estado": "prevista", "pem": "<pendiente>"}],
            "revocadas": [{"kid": "prueba-revocada", "motivo": "prueba de revocación"}]}
    cfg = {"distribucion": {"esquema": "kortex-mcp-distribucion/1", "entorno": "prueba",
                            "servicio": {"api_url": f"https://{API_HOST}", "knowledge_prefijo": "/knowledge/v1", "kb_prefijo": "/kb/v1",
                                         "contrato": "knowledge-api/1", "web_url": "https://web.kortex.prueba.invalid"},
                            "login": {"region": REGION, "pool_id": POOL, "cliente_id": CLIENTE},
                            "canal": {"manifiesto": f"https://{CANAL_OFICIAL}/mcp/v2/manifest.json", "paquetes": f"https://{CANAL_OFICIAL}/mcp/"},
                            "anillo": ring},
           "publicacion": {"url_paquetes": f"https://{cdn}/mcp/v2/"}}
    puente = B.construir(cfg, "prueba-poc", ref=None if a.arbol else a.ref)
    vp = puente["version"]
    sim.publicar(cdn, canal(cdn, vp, puente["_zip"], puente["_manifiesto"], firmar(claves["poc"], puente["_manifiesto"])))
    sim.publicar(CANAL_OFICIAL, {})                                  # el canal nuevo existe, todavía sin nada publicado
    inf.ok(True, f"versión puente {vp} construida de {a.ref} ({puente['commit'][:12]}) con construir_puente.py y firmada con el ancla de "
                 f"prueba; publicada en el canal que lee la 20261209 (simulado)", f"ZIP {puente['tamano']} B")

    # ---------------------------------------------------------------- 1. el MCP existente arranca
    inf.paso("1. El MCP existente arranca")
    s = MCPStdio([str(py["stdio"]), str(inst["stdio"] / "mcp" / "kortex.py")], env["stdio"], inst["stdio"], trabajo / "stdio_1.log")
    info = s.iniciar()
    hs, ps = herramientas(s), prompts(s)
    inf.ok(info["serverInfo"]["name"] == "kortex", "Claude Desktop (stdio, «python mcp\\kortex.py» sin argumentos): servidor «kortex» inicializado")
    inf.ok(sorted(hs) == sorted(CONSULTA) and sorted(ps) == ["contrastar_con_mi_contexto", "revisar_mi_ficha"],
           f"{len(hs)} herramientas del perfil consulta y {len(ps)} prompts", ", ".join(hs))

    # ---------------------------------------------------------------- 2. detecta la actualización
    inf.paso("2. Detecta la actualización")
    texto, err = llamar(s, "actualizar_mcp")
    cod = re.search(r'confirmar="([0-9a-f]+)"', texto)
    inf.ok(not err and cod is not None, "actualizar_mcp() (20261209) comprueba la firma "
           "con su clave y descarga la puente; da el resumen y el código", texto.splitlines()[0][:200])
    inf.ok(any(x[0] == cdn and x[2].endswith(".zip") for x in sim.accesos), "el paquete se descargó del canal que la 20261209 tiene fijado")

    # ---------------------------------------------------------------- 3. se actualiza sin reinstalar (stdio: L1)
    inf.paso("3. Se actualiza sin reinstalar")
    with Pulsador() as pul:
        texto, err = llamar(s, "actualizar_mcp", confirmar=cod.group(1))
    inf.ok(pul.pulsado >= 1 and "aceptada" in texto, "stdio: la persona dice «Sí» en el diálogo de Windows (lo pulsa la prueba)", texto[:160])
    s.cerrar()
    s = MCPStdio([str(py["stdio"]), str(inst["stdio"] / "mcp" / "kortex.py")], env["stdio"], inst["stdio"], trabajo / "stdio_2.log")
    s.iniciar()
    s.cerrar()
    inf.ok(version_txt(inst["stdio"]) == VERSION_INSTALADA,
           "L1 confirmada: al volver a arrancar por stdio (como Claude Desktop) la 20261209 NO aplica lo aceptado",
           f"VERSION.txt sigue en {version_txt(inst['stdio'])}")
    t0 = time.time()
    r = subprocess.run([str(py["stdio"]), str(inst["stdio"] / "mcp" / "kortex.py"), "serve"], env=env["stdio"], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, encoding="utf-8", timeout=300)
    inf.ok(version_txt(inst["stdio"]) == vp, "acción manual mínima (una orden, sin reinstalar ni tocar Claude Desktop): "
           "«<instalación>\\.venv\\Scripts\\python.exe <instalación>\\mcp\\kortex.py serve» con la entrada cerrada → aplica y termina",
           f"{time.time() - t0:.0f} s; VERSION.txt = {version_txt(inst['stdio'])}; código {r.returncode}")
    u = json.loads((home["stdio"] / ".kortex" / "actualizaciones" / "ultima.json").read_text(encoding="utf-8"))
    inf.ok(u.get("de") == VERSION_INSTALADA and Path(u["respaldo"]).is_dir(), "respaldo previo de lo sustituido",
           f"ultima.json: de {u.get('de')} a {u.get('a')}")

    # HTTP (Claude Code): se reinicia solo
    srv_http = subprocess.Popen([str(py["http"]), str(inst["http"] / "mcp" / "kortex.py"), "servir", "--puerto", str(puerto)],
                                env=env["http"], cwd=str(inst["http"]), stdout=open(trabajo / "http_1.out", "ab"),
                                stderr=open(trabajo / "http_1.log", "ab"), stdin=subprocess.DEVNULL)
    esperar_puerto(puerto)
    f0 = ficha(inst["http"], env["http"])
    h = MCPHttp(puerto, f0)
    h.iniciar()
    inf.ok(sorted(herramientas(h)) == sorted(CONSULTA), "Claude Code (HTTP local 127.0.0.1, ficha local): la 20261209 arranca con sus 14 herramientas")
    texto, _ = llamar(h, "actualizar_mcp")
    cod = re.search(r'confirmar="([0-9a-f]+)"', texto)
    with Pulsador() as pul:
        texto, _ = llamar(h, "actualizar_mcp", confirmar=cod.group(1))
    inf.ok("se reinicia" in texto, "HTTP: «Sí» en el diálogo y la 20261209 se reinicia sola para aplicarla", texto[:120])
    try:
        srv_http.wait(30)
    except subprocess.TimeoutExpired:
        srv_http.kill()
    fin = time.time() + 120
    while time.time() < fin and version_txt(inst["http"]) != vp:
        time.sleep(1)
    esperar_puerto(puerto, 90)
    time.sleep(2)
    h = MCPHttp(puerto, ficha(inst["http"], env["http"]))
    try:
        h.iniciar()
        hs_http = herramientas(h)
    except Exception as e:  # noqa: BLE001
        hs_http = [f"error {e}"]
    inf.ok(version_txt(inst["http"]) == vp and set(CONSULTA) <= set(hs_http) and h.ficha == f0,
           "HTTP: la puente aplicada al reiniciar, misma URL y misma ficha local (la entrada de ~/.claude.json no cambia)",
           f"{len(hs_http)} herramientas")

    # ---------------------------------------------------------------- 4. autenticación oficial
    inf.paso("4. Se autentica contra el servicio oficial (simulado)")
    s = MCPStdio([str(py["stdio"]), str(inst["stdio"] / "mcp" / "kortex.py")], env["stdio"], inst["stdio"], trabajo / "stdio_3.log")
    s.iniciar()
    texto, err = llamar(s, "quien_soy")
    inf.ok(not err and "No hay sesión del servicio oficial" in texto and "servicio provisional" in texto and "kortex.py\" login" in texto,
           "sin login oficial, quien_soy lo dice claro (la sesión de la PoC no se usa) y da la orden exacta", texto.splitlines()[0][:150])
    inf.ok(not any(x[0] == API_HOST for x in sim.accesos), "la sesión de la PoC nunca se ha enviado al servicio oficial")
    s.cerrar()
    lanzar_login = ("import getpass, runpy, sys; getpass.getpass = lambda p='': sys.stdin.readline().rstrip('\\n'); "
                    "sys.argv = [sys.argv[1], 'login']; runpy.run_path(sys.argv[0], run_name='__main__')")
    r = subprocess.run([str(py["stdio"]), "-c", lanzar_login, str(inst["stdio"] / "mcp" / "kortex.py")], env=env["stdio"],
                       input=f"{USUARIO}\n{CLAVE}\n{SIM.totp(TOTP_SECRETO)}\n", capture_output=True, text=True, encoding="utf-8", timeout=120)
    inf.ok(r.returncode == 0 and "entra en el servicio oficial" in r.stdout, "login oficial en la terminal: usuario, contraseña (SRP, "
           "verificada por el Cognito simulado) y código TOTP", r.stdout.strip().splitlines()[-2] if r.stdout.strip() else r.stderr[-200:])
    inf.cita(r.stdout)
    inf.ok(any(x["cliente"] == CLIENTE_POC for x in sim.cognito.revocados) and
           not (home["stdio"] / ".kortex" / "sesion_consulta_ingesta.json").exists() and
           (home["stdio"] / ".kortex" / "credenciales_consulta.json").exists() and
           (home["stdio"] / ".kortex" / "prueba" / "sesion.dpapi").exists(),
           "sesión de la PoC invalidada (RevokeToken a su emisor y borrado SOLO de ese fichero); se conserva lo demás; sesión oficial cifrada")

    # ---------------------------------------------------------------- 5. sigue usando sus herramientas
    inf.paso("5. Sigue usando sus herramientas")
    s = MCPStdio([str(py["stdio"]), str(inst["stdio"] / "mcp" / "kortex.py")], env["stdio"], inst["stdio"], trabajo / "stdio_4.log")
    s.iniciar()
    hs, ps = herramientas(s), prompts(s)
    inf.ok(set(CONSULTA) <= set(hs) and set(OFICIALES) <= set(hs) and sorted(ps) == ["contrastar_con_mi_contexto", "revisar_mi_ficha"],
           f"las 14 herramientas con sus nombres + {len(OFICIALES)} oficiales y los 2 prompts", ", ".join(hs))
    texto, err = llamar(s, "quien_soy")
    inf.ok(not err and "Persona de Redes" in texto and f"Versión del cliente MCP:" in texto and f"[{vp}]" in texto
           and "Release de la plataforma Kortex (X-Kortex-Release): 1.0.0" in texto and "Contrato API: knowledge-api/1" in texto,
           "quien_soy: perfil oficial y, por separado, versión del cliente MCP, release de la plataforma y contrato")
    inf.cita(texto, 14)
    llamadas = [("equipos_y_carpetas", {}, "C-EJEMPLO:T-REDES-PRUEBA"), ("documentos", {"equipo": "T-REDES-PRUEBA", "texto": "alta"}, "Procedimiento de alta"),
                ("consultar", {"pregunta": "¿Cómo se da de alta un equipo de red?"}, "[DOC-ALTA-0001 s-0003]"),
                ("leer_documento", {"doc_id": "DOC-ALTA-0001", "desde": 0, "max": 5}, "desde=5"),
                ("evidencia_revision", {"ficha_id": "FR-1", "afirmacion": "AF-1", "documento": "DOC-ALTA-0001", "buscar": "router"}, "s-0003"),
                ("valorar_respuesta", {"respuesta_id": "r1", "valoracion": "util"}, "NO_DISPONIBLE_EN_SERVICIO_OFICIAL"),
                ("preguntar_chat_web", {"pregunta": "hola"}, "NO_DISPONIBLE_EN_SERVICIO_OFICIAL"),
                ("descargar_original", {"doc_id": "DOC-ALTA-0001"}, "NO_DISPONIBLE_EN_SERVICIO_OFICIAL"),
                ("revisar_ficha", {}, "dudas"), ("bloque_revision", {"ficha_id": "FR-1"}, "dudas"),
                ("guardar_revision", {"ficha_id": "FR-1", "respuestas": []}, "dudas"), ("exportar_revision", {"ficha_id": "FR-1"}, "dudas"),
                ("ver_evidencia", {"documento": "DOC-ALTA-0001", "segmento": "s-0003"}, "router"), ("estructura", {"id": "E-1"}, "Paso 1"),
                ("dudas", {}, "0a1b2c3d4e"), ("estado_documentos", {}, "DOC-ALTA-0001"), ("estado_cargas", {}, "No hay cargas")]
    for nombre, args, esperado in llamadas:
        texto, err = llamar(s, nombre, **args)
        inf.ok(not err and esperado in texto, f"{nombre}", texto.replace("\n", " ")[:110])
    prev, _ = llamar(s, "responder_duda", duda="0a1b2c3d4e", opcion="Sí")
    cod = re.search(r'confirmar="([0-9a-f]+)"', prev)
    texto, err = llamar(s, "responder_duda", duda="0a1b2c3d4e", opcion="Sí", confirmar=cod.group(1) if cod else "x")
    inf.ok(not err and "REGISTRADA" in texto, "responder_duda en dos pasos (previsualización + confirmación) con Idempotency-Key")
    pets = sim.conocimiento.peticiones
    inf.ok(bool(pets) and all(p["autorizacion"] == "Bearer " for p in pets) and
           not any(SIM.IDENTIDAD & set((p["cuerpo"] or {}) if isinstance(p["cuerpo"], dict) else {}) | (SIM.IDENTIDAD & set(p["params"]))
                   for p in pets),
           f"{len(pets)} peticiones a knowledge-api/1, todas con el token oficial y sin campos de identidad, rol ni permisos propios")
    texto, _ = llamar(h, "quien_soy")
    inf.ok("Contrato API: knowledge-api/1" in texto and f"[{vp}]" in texto, "HTTP local (Claude Code) con la misma ficha: quien_soy de la puente")

    # ---------------------------------------------------------------- 6. futuras actualizaciones con el anillo nuevo
    inf.paso("6. Futuras actualizaciones firmadas (anillo nuevo, canal de la configuración firmada)")
    v3 = mas_una_hora(vp) + "-" + "c" * 12
    z3 = zip_modificado(puente["_zip"], v3, {})
    m3 = manifiesto(v3, "prueba-oficial", z3, CANAL_OFICIAL)
    vieja = "20261215.0900-" + "d" * 12
    zv = zip_modificado(puente["_zip"], vieja, {})
    mv = manifiesto(vieja, "prueba-oficial", zv, CANAL_OFICIAL)
    mr = manifiesto(v3, "prueba-revocada", z3, CANAL_OFICIAL)
    ma = manifiesto(v3, "prueba-ajena", z3, CANAL_OFICIAL)
    mk = manifiesto(v3, "prueba-poc", z3, CANAL_OFICIAL)
    casos = [("sin firma", canal(CANAL_OFICIAL, v3, z3, m3, None), "no trae firma"),
             ("firma con una clave no autorizada (fuera del anillo)", canal(CANAL_OFICIAL, v3, z3, ma, firmar(claves["ajena"], ma)),
              "ninguna clave vigente"),
             ("firma con una clave revocada", canal(CANAL_OFICIAL, v3, z3, mr, firmar(claves["revocada"], mr)), "ninguna clave vigente"),
             ("kid cambiado (firmada con la oficial, dice ser de otra)", canal(CANAL_OFICIAL, v3, z3, mk, firmar(claves["oficial"], mk)), "kid"),
             ("versión anterior a la instalada, bien firmada", canal(CANAL_OFICIAL, vieja, zv, mv, firmar(claves["oficial"], mv)),
              "No hay ninguna versión firmada posterior")]
    for nombre, ficheros, esperado in casos:
        sim.publicar(CANAL_OFICIAL, ficheros)
        texto, _ = llamar(s, "actualizar_mcp")
        inf.ok(esperado in texto and "confirmar=" not in texto, f"rechaza: {nombre}", texto[:160])
    inf.ok(not any(x[0] == cdn for x in sim.accesos[-20:]), "la puente ya lee el canal de su configuración firmada (no el de la PoC)")
    sim.publicar(CANAL_OFICIAL, canal(CANAL_OFICIAL, v3, z3, m3, firmar(claves["oficial"], m3)))
    texto, err = llamar(s, "actualizar_mcp")
    cod = re.search(r'confirmar="([0-9a-f]+)"', texto)
    inf.ok(cod is not None and "prueba-oficial" in texto, f"detecta {v3}, firmada con la clave NUEVA del anillo", texto[:160])
    with Pulsador():
        texto, _ = llamar(s, "actualizar_mcp", confirmar=cod.group(1))
    inf.ok("se instalará sola la próxima vez que arranque" in texto, "aceptada en stdio", texto[:120])
    s.cerrar()
    s = MCPStdio([str(py["stdio"]), str(inst["stdio"] / "mcp" / "kortex.py")], env["stdio"], inst["stdio"], trabajo / "stdio_5.log")
    s.iniciar()
    inf.ok(version_txt(inst["stdio"]) == v3 and set(CONSULTA) <= set(herramientas(s)),
           "L1 corregido: al reiniciar por stdio (como Claude Desktop) la puente la aplica sola", f"VERSION.txt = {version_txt(inst['stdio'])}")
    # una versión que no arranca: vuelta atrás automática
    v4 = mas_una_hora(v3) + "-" + "e" * 12
    z4 = zip_modificado(z3, v4, {"mcp/kortex_mcp/servidor.py": b"raise SystemExit('version rota a proposito')\n"})
    m4 = manifiesto(v4, "prueba-oficial", z4, CANAL_OFICIAL, ("Versión rota a propósito",))
    sim.publicar(CANAL_OFICIAL, canal(CANAL_OFICIAL, v4, z4, m4, firmar(claves["oficial"], m4)))
    texto, _ = llamar(s, "actualizar_mcp")
    cod = re.search(r'confirmar="([0-9a-f]+)"', texto)
    with Pulsador():
        llamar(s, "actualizar_mcp", confirmar=cod.group(1))
    s.cerrar()
    s = MCPStdio([str(py["stdio"]), str(inst["stdio"] / "mcp" / "kortex.py")], env["stdio"], inst["stdio"], trabajo / "stdio_6.log")
    s.iniciar()
    fallo = json.loads((home["stdio"] / ".kortex" / "actualizaciones" / "ultimo_fallo.json").read_text(encoding="utf-8"))
    inf.ok(version_txt(inst["stdio"]) == v3 and "no arranca" in fallo["error"] and set(CONSULTA) <= set(herramientas(s)),
           "una versión firmada que no arranca vuelve sola a la anterior (prueba de arranque en un proceso aparte)",
           f"sigue {version_txt(inst['stdio'])}; motivo: {fallo['error'][:90]}")
    s.cerrar()
    r = subprocess.run([str(py["stdio"]), str(inst["stdio"] / "mcp" / "kortex.py"), "volver-atras"], env=env["stdio"], capture_output=True,
                       text=True, encoding="utf-8")
    inf.ok(version_txt(inst["stdio"]) == vp, "volver-atras manual restaura la versión anterior a la última actualización buena",
           r.stdout.strip()[:140])

    # ---------------------------------------------------------------- cierre
    inf.paso("Aislamiento")
    inf.ok(not sim.rechazados, "ningún intento de salir a hosts no simulados", ", ".join(sim.rechazados[:5]))
    cabecera = [f"# E2E de continuidad del MCP instalado ({time.strftime('%d/%m/%Y %H:%M')})", "",
                f"Instalación de partida: `{VERSION_INSTALADA}` (ZIP distribuido, SHA-256 `{ZIP_SHA256}`). Versión puente: `{vp}` "
                f"(commit `{puente['commit']}`). Futuras: `{v3}` (válida) y `{v4}` (rota a propósito). Python/mcp de la .venv: {ver_py}.",
                f"Resultado: **{'SUPERADA' if not inf.fallos else f'{inf.fallos} FALLO(S)'}**.",
                "", "Todo es local: instalaciones y %USERPROFILE% en una carpeta de trabajo, ancla de confianza de prueba solo en esas copias, "
                "servicio oficial, Cognito y canales simulados detrás de un proxy local con CA de prueba. No se ha publicado ni firmado nada "
                "con claves reales ni se ha tocado ninguna instalación real."]
    texto = "\n".join(cabecera + inf.lineas) + "\n"
    if a.informe:
        Path(a.informe).write_text(texto, encoding="utf-8")
    (trabajo / "INFORME_E2E.md").write_text(texto, encoding="utf-8")
    print(f"\nE2E: {'SUPERADA' if not inf.fallos else f'{inf.fallos} fallo(s)'} · informe en {a.informe or trabajo / 'INFORME_E2E.md'}")
    return 0 if not inf.fallos else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--zip", required=True, help="KortexMCP_20261209.zip distribuido (se comprueba su huella)")
    ap.add_argument("--trabajo", default=None)
    ap.add_argument("--informe", default=None)
    ap.add_argument("--venv", default=None)
    ap.add_argument("--ref", default="HEAD", help="commit del que se construye la puente")
    ap.add_argument("--arbol", action="store_true", help="solo desarrollo: construir la puente del árbol de trabajo")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.platform != "win32":
        print("La E2E necesita Windows (DPAPI y el diálogo de confirmación).", file=sys.stderr)
        return 2
    try:
        return ejecutar(a)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
