r"""Actualizador IN SITU del MCP de Kortex (30/11/2026, cierre v2.1 · F7): pasa la instalación EXISTENTE (v1 o v2) a la versión firmada
de este paquete en la MISMA carpeta. No instala otro MCP, no crea otro servidor y no escribe la configuración de Claude.

Lo ejecuta la persona en SU terminal, con el Python de su instalación (sin PowerShell ni -ExecutionPolicy), desde el paquete inicial
cuya huella SHA-256 ha comprobado por el canal corporativo y que ha descomprimido junto a su manifiesto:

  & "<instalación>\.venv\Scripts\python.exe" -I .\KortexMCP\actualizar_in_situ.py --instalacion "<instalación>"
  02/12/2026: «--instalacion auto» (el valor por defecto) busca la instalación sola (descubrir_instalacion.py, solo lectura): proceso en
  marcha, configuración de Claude Code, .kortex, carpetas KortexMCP*. Una sola: sigue; varias: las lista y pide la ruta (código 8);
  ninguna: lo dice (código 9). Si no se ejecuta con el Python de esa instalación, se vuelve a lanzar solo con él.
      --comprobar       solo inventario y verificación (no cambia nada)
      --dependencias    si cambian las dependencias fijadas: entorno nuevo con pip --require-hashes --only-binary=:all: (lo pide la persona)
      --volver-atras    deshace la última actualización in situ (también: mcp\kortex.py volver-atras)

Qué hace, en orden (si algo falla antes de cambiar nada, no toca nada; si falla después, lo deshace todo y vuelve a la versión anterior):
 1. Inventario (solo lectura): versión, ficheros, .venv y lo instalado, %USERPROFILE%\.kortex (qué sigue en claro, claves HMAC, sesiones),
    entrada «kortex» de ~/.claude.json (sin leer ni enseñar secretos: solo si la cabecera coincide con la ficha local) y el servidor.
 2. Verificación con la clave pública que trae el paquete (y, si la instalación ya es v2, también con la SUYA): firma del manifiesto,
    esquema, origen (CDN fijo de Kortex), commit, versión ESTRICTAMENTE posterior a la instalada (nada de volver atrás), tamaño y huella
    del ZIP, rutas, VERSION.txt, que la carpeta descomprimida es ese ZIP. Dependencias: si los ficheros fijados son los mismos o lo
    instalado es exactamente lo fijado en requirements-hashes.txt, se conserva la .venv; si no, solo con --dependencias.
 3. Diálogo nativo de Windows con el resumen: solo con «Sí» se sigue (parar y volver a arrancar el MCP incluido).
 4. Copia protegida: lo que se va a tocar de .kortex, cifrado con DPAPI (actualizaciones\in_situ\<id>\datos.kdp); el código anterior se
    aparta entero (<instalación>\.actualizacion_in_situ\<id>\anterior) y un diario registra cada paso antes de darlo.
 5. Para el MCP de ESTA instalación, sustituye cada componente con un renombrado (mcp, kbweb, ficheros de la raíz; VERSION.txt el
    último) y comprueba que la versión nueva carga con el Python de la instalación.
 6. Cifra con DPAPI lo que la v1 dejaba en claro (caché, fotos, revisiones, registro de fichas e importaciones, ficha local y clave
    HMAC): el VALOR no cambia, así que los sellos, lo importado y la cabecera registrada en Claude siguen valiendo. Las sesiones (ya
    cifradas) no se tocan: si no valen, se pide repetir el login; nunca se copian en claro.
 7. Vuelve a arrancar el MCP si estaba en marcha y comprueba que responde con la ficha local de siempre.
Si las dependencias cambian y se ejecuta con el Python de la propia .venv (que no se puede apartar mientras se usa), la sustitución
sigue en una ventana nueva con el Python base del entorno; al terminar enseña el resultado en un diálogo.

Las actualizaciones posteriores siguen por el canal firmado mcp/v2/ (kortex_mcp/actualizacion.py). Nunca reabre el canal v1."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ESQUEMA_DIARIO = "kortex-in-situ/1"
TRABAJO = ".actualizacion_in_situ"                 # dentro de la instalación (mismo volumen: los renombrados son atómicos)
SENTINELA = "00000000.0000-0000000"
NOMBRE = "actualizar_in_situ.py"
PROHIBIDOS_RAIZ = {".venv", ".git", TRABAJO}
FINALES = {"completada", "revertida", "revertida_con_problemas", "vuelta_atras", "abandonada"}
PUERTO = 8765
DEPS_MINIMAS = "import mcp, pycognito, requests, uvicorn, cryptography"
CREATE_NEW_CONSOLE = 0x10
# códigos de salida
OK, RECHAZO, REVERTIDA, A_MANO, DEPENDENCIAS, CANCELADA, USO, VARIAS, NINGUNA, TRASPASO = 0, 2, 3, 4, 5, 6, 7, 8, 9, 10


class Rechazo(Exception):
    """El paquete o la instalación no se aceptan: no se ha tocado nada."""


class Uso(Exception):
    """Mal invocado (carpeta que no es una instalación, el paquete es la propia instalación…): no se ha tocado nada."""


# ====================================================================== utilidades
def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _ahora() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _norm(nombre: str) -> str:
    return re.sub(r"[-_.]+", "-", str(nombre)).lower()


def _sin_cr(b):
    return None if b is None else b.replace(b"\r", b"")


def _escribir_atomico(f: Path, datos: bytes) -> None:
    f = Path(f)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_bytes(datos)
    for intento in range(10):
        try:
            os.replace(tmp, f)
            return
        except PermissionError:
            if intento == 9:
                raise
            time.sleep(0.1 * (intento + 1))


def _mover(a: Path, b: Path, intentos: int = 40) -> None:
    """Renombrado (atómico en el mismo volumen). En Windows, un antivirus o el lanzador de la .venv que acaba de terminar pueden tener
    algo abierto un instante: se reintenta unos segundos antes de rendirse."""
    Path(b).parent.mkdir(parents=True, exist_ok=True)
    for intento in range(intentos):
        try:
            os.rename(a, b)
            return
        except PermissionError:
            if intento == intentos - 1:
                raise
            time.sleep(0.25)


def _ficheros(base: Path, excluir=(".venv", TRABAJO, ".git")) -> dict:
    """{ruta relativa (con /): sha256} de una carpeta, sin la .venv, el trabajo del actualizador ni __pycache__."""
    out = {}
    if not base.is_dir():
        return out
    for p in base.rglob("*"):
        rel = p.relative_to(base)
        if not p.is_file() or "__pycache__" in rel.parts or (rel.parts and rel.parts[0] in excluir):
            continue
        out[rel.as_posix()] = _sha(p.read_bytes())
    return out


def _leer_dato(f: Path, almacen) -> bytes | None:
    """El contenido de un fichero de .kortex SIN migrarlo (almacen.leer lo cifraría al leerlo): en claro o descifrado."""
    try:
        crudo = Path(f).read_bytes()
    except FileNotFoundError:
        return None
    if crudo.startswith(almacen.CABECERA):
        return almacen._descifrar(crudo[len(almacen.CABECERA):])
    return crudo


def _modulos(paq: Path):
    """Los módulos de la versión NUEVA (los del paquete verificado), no los de la instalación."""
    raiz = str(Path(paq) / "mcp")
    if raiz not in sys.path:
        sys.path.insert(0, raiz)
    from kortex_mcp import actualizacion as A
    from kortex_mcp import almacen, confirmacion, credenciales  # noqa: F401 — todos ya, antes de apartar ninguna carpeta
    return A, almacen


def _clave_de(pem: bytes):
    if b"-----BEGIN PUBLIC KEY-----" not in (pem or b""):
        raise Rechazo("la clave pública de confianza es el MARCADOR: este paquete no se puede verificar (no es un paquete distribuible)")
    try:
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
    except ImportError:
        raise Rechazo("este Python no tiene «cryptography»: ejecuta el actualizador con el Python de tu instalación "
                      "(<instalación>\\.venv\\Scripts\\python.exe)") from None
    try:
        k = load_pem_public_key(pem)
    except Exception:  # noqa: BLE001
        raise Rechazo("la clave pública de confianza no se puede leer") from None
    if not isinstance(k, ec.EllipticCurvePublicKey) or k.curve.name != "secp256r1":
        raise Rechazo("la clave pública de confianza no es EC P-256")
    return k


# ====================================================================== contexto (todo lo que toca el sistema, sustituible en pruebas)
def _procesos_windows(*insts: Path) -> list[int]:
    """Los servidores de ESTA instalación (los que lanza «kortex.py servir», también el cmd.exe de arrancar.ps1). Sin -ExecutionPolicy:
    una orden -Command no es un script."""
    if os.name != "nt":
        return []
    orden = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-CimInstance Win32_Process -Filter \"Name = 'python.exe' OR Name = "
             "'pythonw.exe' OR Name = 'cmd.exe'\" | Select-Object ProcessId, CommandLine | ConvertTo-Json -Compress")
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", orden], capture_output=True, timeout=90)
        datos = json.loads((r.stdout or b"[]").decode("utf-8", "replace") or "[]")
    except Exception:  # noqa: BLE001
        return []
    datos = [datos] if isinstance(datos, dict) else (datos or [])
    lanzadores = {str(Path(i) / "mcp" / "kortex.py").lower() for i in insts}
    return sorted(int(p["ProcessId"]) for p in datos if isinstance(p, dict) and p.get("CommandLine") and int(p["ProcessId"]) != os.getpid()
                  and any(x in p["CommandLine"].lower() for x in lanzadores) and re.search(r"\sserv(ir|e)\b", p["CommandLine"]))


def _matar(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(int(pid)), "/T", "/F"], capture_output=True, timeout=60)
    else:
        try:
            os.kill(int(pid), 15)
        except OSError:
            pass


def _puerto_libre(p: int) -> bool:
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", int(p)))
            return True
        except OSError:
            return False


def _responde(puerto: int, ficha: str, espera_s: float = 40) -> bool:
    """¿El MCP local contesta a «initialize» con la ficha local de siempre? (Lo que hará Claude con su cabecera registrada.)"""
    import urllib.request
    cuerpo = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "kortex-in-situ", "version": "1"}}}).encode()
    abre = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    fin = time.time() + espera_s
    while time.time() < fin:
        req = urllib.request.Request(f"http://127.0.0.1:{int(puerto)}/mcp", data=cuerpo, method="POST", headers={
            "Authorization": f"Bearer {ficha}", "Accept": "application/json, text/event-stream", "Content-Type": "application/json"})
        try:
            with abre.open(req, timeout=10) as r:
                if r.status == 200:
                    return True
        except Exception:  # noqa: BLE001 — aún arrancando
            pass
        time.sleep(1)
    return False


def _vivo(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x00100000, False, int(pid))         # SYNCHRONIZE
        if not h:
            return False
        try:
            return ctypes.windll.kernel32.WaitForSingleObject(h, 0) == 0x102          # WAIT_TIMEOUT: sigue vivo
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def _dialogo_nativo(titulo: str, texto: str) -> str:
    from kortex_mcp import confirmacion                                              # el del paquete (sustituible en pruebas)
    return confirmacion.dialogo(titulo, texto)


def _aviso_nativo(titulo: str, texto: str) -> None:
    """Diálogo informativo (Aceptar) con el resultado, para la fase que sigue en otra ventana."""
    try:
        from kortex_mcp import confirmacion
        if not confirmacion.escritorio_interactivo():
            return
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, confirmacion.texto_corto(texto), str(titulo)[:120], 0x40 | 0x1000 | 0x10000)
    except Exception:  # noqa: BLE001
        pass


class Ctx:
    """Rutas y todo lo que toca el sistema (procesos, diálogo, ejecución, arranque), sustituible en las pruebas."""

    def __init__(self, inst, paq, paquete=None, kortex=None, claude_json=None, puerto=None, dialogo=None, aviso=None, ejecutar=None,
                 procesos=None, matar=None, lanzar=None, puerto_libre=None, responde=None, vivo=None, punto=None, salida=None,
                 desde_venv=None, espera_s=15):
        dado = Path(inst).absolute()                            # tal cual (puede ser un nombre corto 8.3) y resuelta
        self.inst, self.paq = Path(inst).resolve(), Path(paq).resolve()   # paq: la carpeta KortexMCP descomprimida (la de este fichero)
        self.paquete = Path(paquete) if paquete else None      # carpeta con KortexMCP_<versión>.zip, manifest.json y manifest.json.sig
        self.kortex = Path(kortex or os.environ.get("KORTEX_HOME") or (Path.home() / ".kortex"))
        self.claude_json = Path(claude_json or (Path.home() / ".claude.json"))
        self.puerto = puerto
        self.dialogo, self.aviso = dialogo or _dialogo_nativo, aviso or _aviso_nativo
        self.ejecutar, self.lanzar = ejecutar or subprocess.run, lanzar or subprocess.Popen
        self.procesos = procesos or (lambda: _procesos_windows(self.inst, dado))
        self.matar, self.puerto_libre, self.responde, self.vivo = matar or _matar, puerto_libre or _puerto_libre, responde or _responde, vivo or _vivo
        self.punto = punto or (lambda nombre: None)            # pruebas: cortes simulados en un paso concreto
        self.salida = salida or print
        self.espera_s = espera_s
        if desde_venv is None:                                 # ¿este proceso usa la .venv de la instalación?
            try:
                desde_venv = Path(sys.prefix).resolve() == (self.inst / ".venv").resolve()
            except OSError:
                desde_venv = False
        self.desde_venv = desde_venv

    @property
    def trabajo(self) -> Path:
        return self.inst / TRABAJO

    def py(self) -> Path:
        return self.inst / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def decir(self, txt: str) -> None:
        self.salida(txt)


# ====================================================================== 1. inventario (solo lectura)
def _entradas_claude(ctx: Ctx) -> dict:
    """Las entradas de Kortex en ~/.claude.json (usuario y proyectos), SIN tokens: nombre, ámbito, URL y la huella de la entrada."""
    try:
        datos = json.loads(ctx.claude_json.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"fichero": None, "entradas": []}
    except (OSError, ValueError):
        return {"fichero": str(ctx.claude_json), "entradas": [], "ilegible": True}
    out = []

    def ver(srv, donde):
        for nombre, e in (srv or {}).items() if isinstance(srv, dict) else ():
            if not isinstance(e, dict):
                continue
            url = str(e.get("url") or "")
            if nombre in ("kortex", "kortex-consulta") or nombre.startswith("kortex-poc") or re.match(r"https?://(localhost|127\.0\.0\.1):(8765|8766)/mcp", url):
                cab = str(((e.get("headers") or {}).get("Authorization")) or "")
                out.append({"nombre": nombre, "ambito": donde, "url": url, "huella": _sha(json.dumps(e, sort_keys=True).encode())[:16],
                            "_token": cab[7:] if cab.startswith("Bearer ") else None})
    ver(datos.get("mcpServers"), "usuario")
    for p, cfg in (datos.get("projects") or {}).items():
        if isinstance(cfg, dict):
            ver(cfg.get("mcpServers"), "proyecto")
    return {"fichero": str(ctx.claude_json), "entradas": out}


def _ficha_local(ctx: Ctx, almacen) -> str | None:
    try:
        b = _leer_dato(ctx.kortex / "ficha_local_kortex.txt", almacen)
    except Exception:  # noqa: BLE001 — de otra cuenta o dañada
        return None
    return b.decode("utf-8").strip() if b else None


def _en_claro(ctx: Ctx, almacen) -> list[Path]:
    out = set()
    for patron in almacen.PATRONES:
        for f in ctx.kortex.glob(patron):
            if f.is_file() and not almacen.cifrado(f):
                out.add(f)
    return sorted(out)


def _lista_v1(ctx: Ctx) -> Path | None:
    """Una versión preparada por el actualizador v1 (sin manifiesto firmado): se retira para que nadie la aplique."""
    f = ctx.kortex / "actualizaciones" / "lista.json"
    try:
        v = json.loads(f.read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError, AttributeError):
        return f if f.is_file() else None
    d = ctx.kortex / "actualizaciones" / str(v)
    return None if (d / "manifest.json").is_file() and (d / "manifest.json.sig").is_file() else f


def _sesiones(ctx: Ctx) -> list[dict]:
    """Estado de las sesiones guardadas (cifradas con DPAPI; no se tocan nunca). Sin tokens."""
    from kortex_mcp import credenciales
    out = []
    for f in sorted(ctx.kortex.glob("sesion_*_*.json")):
        try:
            t = json.loads(credenciales.dpapi_descifrar(f.read_bytes()).decode("utf-8"))
        except Exception:  # noqa: BLE001
            out.append({"fichero": f.name, "estado": "ilegible (otra cuenta de Windows o dañada): repite el login"})
            continue
        hasta = int(t.get("entrada") or 0) + 30 * 86400
        if t.get("via") != "srp" or not t.get("entrada") or hasta < time.time():
            out.append({"fichero": f.name, "estado": "caducada o antigua: repite el login"})
        else:
            out.append({"fichero": f.name, "estado": f"vigente (renovable hasta {time.strftime('%d/%m %H:%M', time.localtime(hasta))})"})
    return out


def inventario(ctx: Ctx) -> dict:
    A, almacen = _modulos(ctx.paq)
    inst = ctx.inst
    try:
        version = A.version_de_texto((inst / "VERSION.txt").read_text(encoding="utf-8"))
    except OSError:
        version = None
    pem0 = inst / "mcp" / "kortex_mcp" / "clave_publica_mcp.pem"
    clave0 = pem0.read_bytes() if pem0.is_file() else b""
    claude = _entradas_claude(ctx)
    ficha = _ficha_local(ctx, almacen)
    kortex_ = [e for e in claude["entradas"] if e["nombre"] == "kortex" and e["ambito"] == "usuario"]
    coincide = None
    if kortex_ and kortex_[0]["_token"] is not None and ficha is not None:
        coincide = hmac.compare_digest(kortex_[0]["_token"].encode(), ficha.encode())
    puerto = ctx.puerto
    if puerto is None and kortex_:
        m = re.match(r"https?://(?:localhost|127\.0\.0\.1):(\d+)/", kortex_[0]["url"])
        puerto = int(m.group(1)) if m else None
    claro = _en_claro(ctx, almacen)
    return {
        "instalacion": str(inst), "version": version, "clave_instalada": b"-----BEGIN PUBLIC KEY-----" in clave0,
        "almacen_previo": (inst / "mcp" / "kortex_mcp" / "almacen.py").is_file(), "ficheros": _ficheros(inst),
        "kortex": {"carpeta": str(ctx.kortex), "en_claro": [f.relative_to(ctx.kortex).as_posix() for f in claro],
                   "claves_hmac": len(list(ctx.kortex.glob("fichas_revision/*/clave.bin"))), "sesiones": _sesiones(ctx),
                   "lista_v1": bool(_lista_v1(ctx))},
        "claude": {"fichero": claude["fichero"], "entradas": [{k: v for k, v in e.items() if k != "_token"} for e in claude["entradas"]],
                   "cabecera_coincide": coincide},
        "ficha_huella": _sha(ficha.encode())[:16] if ficha else None,
        "puerto": puerto or PUERTO, "servidor": ctx.procesos(),
    }


# ====================================================================== 2. verificación (solo lectura)
def _buscar_paquete(ctx: Ctx) -> Path:
    for d in [p for p in (ctx.paquete, ctx.paq.parent, ctx.paq.parent.parent) if p]:
        if (Path(d) / "manifest.json").is_file() and (Path(d) / "manifest.json.sig").is_file():
            return Path(d)
    raise Rechazo("no encuentro manifest.json y manifest.json.sig del paquete (pásalos con --paquete <carpeta del paquete>)")


def verificar(ctx: Ctx, inv: dict) -> dict:
    """Todo lo que se comprueba ANTES de cambiar nada. Devuelve el plan; lanza Rechazo (no se toca nada)."""
    A, _ = _modulos(ctx.paq)
    try:
        pem = (ctx.paq / "mcp" / "kortex_mcp" / "clave_publica_mcp.pem").read_bytes()
    except OSError:
        raise Rechazo("el paquete no trae la clave pública de confianza") from None
    clave = _clave_de(pem)
    paquete = _buscar_paquete(ctx)
    man, firma = (paquete / "manifest.json").read_bytes(), (paquete / "manifest.json.sig").read_bytes()
    try:
        m = A.validar_manifiesto(man, firma, clave=clave, instalada=SENTINELA)   # firma primero; después formato, origen y commit
    except A.Rechazo as e:
        raise Rechazo(str(e)) from None
    if inv["clave_instalada"]:                                                   # v2: la raíz de confianza que YA tiene el cliente
        clave0 = _clave_de((ctx.inst / "mcp" / "kortex_mcp" / "clave_publica_mcp.pem").read_bytes())
        if not A.verificar_firma(man, firma, clave0):
            raise Rechazo("el manifiesto no está firmado con la clave de confianza de tu instalación (no se admite cambiar de clave así)")
    zp = paquete / f"KortexMCP_{m['version']}.zip"
    try:
        datos = zp.read_bytes()
    except OSError:
        raise Rechazo(f"falta {zp.name} junto al manifiesto") from None
    try:
        A.revisar_zip(datos, m, raiz=ctx.inst, dependencias=False)              # tamaño, huella, rutas, VERSION.txt
    except A.Rechazo as e:
        raise Rechazo(str(e)) from None
    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        nombres = [n for n in z.namelist() if not n.endswith("/")]
        if z.read(A.ZIP_RAIZ + "mcp/kortex_mcp/clave_publica_mcp.pem") != pem:
            raise Rechazo("la clave pública del ZIP no es la del paquete descomprimido")
        raiz = {n[len(A.ZIP_RAIZ):].split("/")[0] for n in nombres}
        if raiz & PROHIBIDOS_RAIZ or NOMBRE not in raiz or "mcp" not in raiz:
            raise Rechazo("el ZIP no tiene la forma de un paquete del MCP de Kortex")
        for n in nombres:                                                        # lo que se está ejecutando es lo firmado
            f = ctx.paq / n[len(A.ZIP_RAIZ):]
            if not f.is_file() or f.read_bytes() != z.read(n):
                raise Rechazo(f"la carpeta descomprimida no es la de este ZIP ({n[len(A.ZIP_RAIZ):]}): vuelve a descomprimirlo")
        ficheros_zip = {n[len(A.ZIP_RAIZ):]: _sha(z.read(n)) for n in nombres}
        reqs = {rel: z.read(A.ZIP_RAIZ + rel) if A.ZIP_RAIZ + rel in nombres else None for rel in A.REQUISITOS}
    v, vi = m["version"], inv["version"]
    if not vi:
        raise Rechazo("no se sabe qué versión hay instalada (VERSION.txt): no se puede garantizar que no se vuelve atrás")
    if v == vi:
        cambiados = sorted(r for r, h in ficheros_zip.items() if inv["ficheros"].get(r) != h)
        if cambiados:
            raise Rechazo(f"ya está instalada la {v}, pero {len(cambiados)} ficheros no son los firmados ({', '.join(cambiados[:5])}): no se "
                          "tocan; avisa al equipo Kortex")
        estado = "al_dia"
    elif A.mas_nueva(v, vi):
        estado = "actualizar"
    else:
        raise Rechazo(f"la versión del paquete ({v}) no es posterior a la instalada ({vi}): no se vuelve atrás")
    return {"estado": estado, "de": vi, "a": v, "commit": m["origen"]["commit"], "zip": str(zp), "sha256": m["sha256"], "tamano": m["tamano"],
            "manifiesto_sha256": _sha(man), "clave_sha256": _sha(pem), "ficheros_zip": ficheros_zip, "reqs": {k: (None if b is None else b.decode("utf-8", "replace")) for k, b in reqs.items()},
            "novedades": m.get("novedades") or [], "puerto": inv["puerto"]}


def _instalados(ctx: Ctx) -> dict | None:
    orden = [str(ctx.py()), "-I", "-c", "import importlib.metadata as m, json; print(json.dumps({d.metadata['Name']: d.version "
                                          "for d in m.distributions() if d.metadata['Name']}))"]
    try:
        r = ctx.ejecutar(orden, capture_output=True, text=True, timeout=120)
        return {_norm(k): v for k, v in json.loads(r.stdout).items()} if r.returncode == 0 else None
    except Exception:  # noqa: BLE001
        return None


def dependencias(ctx: Ctx, plan: dict) -> dict:
    """¿Se conserva la .venv? Sí si los ficheros de dependencias son los mismos (sin \\r) o si lo instalado es EXACTAMENTE lo fijado."""
    viejos = {rel: (ctx.inst / rel).read_bytes() if (ctx.inst / rel).is_file() else None for rel in plan["reqs"]}
    if all(_sin_cr(None if plan["reqs"][r] is None else plan["reqs"][r].encode()) == _sin_cr(viejos[r]) for r in plan["reqs"]):
        return {"cambian": False, "motivo": "los mismos ficheros de dependencias fijadas"}
    hashes = plan["reqs"].get("mcp/requirements-hashes.txt") is not None
    lock = plan["reqs"].get("mcp/requirements-hashes.txt") or plan["reqs"].get("mcp/requirements-fijas.txt") or ""
    fijadas = {_norm(n): v for n, v in re.findall(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\;]+)", lock, re.M)}
    if not fijadas:
        return {"cambian": True, "motivo": "el paquete no trae dependencias fijadas", "diferencias": [], "hashes": hashes}
    inst = _instalados(ctx)
    if inst is None:
        return {"cambian": True, "motivo": "no se puede leer lo instalado en la .venv", "diferencias": [], "hashes": hashes}
    dif = sorted((n, v, inst.get(n)) for n, v in fijadas.items() if inst.get(n) != v)
    if not dif:
        return {"cambian": False, "motivo": f"lo instalado ya es exactamente lo fijado ({len(fijadas)} paquetes)"}
    return {"cambian": True, "motivo": f"{len(dif)} de {len(fijadas)} paquetes fijados no están instalados en esa versión", "diferencias": dif,
            "hashes": hashes}


# ====================================================================== diario
class Diario(dict):
    def __init__(self, f: Path, datos: dict):
        super().__init__(datos)
        self.f = Path(f)

    @classmethod
    def nuevo(cls, ctx: Ctx, plan: dict, inv: dict, deps: dict) -> "Diario":
        t = time.time()
        while True:                                                  # único y ordenable (dos intentos en el mismo segundo)
            id_ = f"{time.strftime('%Y%m%dT%H%M%S', time.localtime(t))}{int(t * 1000) % 1000:03d}_{plan['de']}_a_{plan['a']}"
            if not (ctx.trabajo / id_).exists():
                break
            t += 0.001
        d = cls(ctx.trabajo / id_ / "diario.json", {
            "esquema": ESQUEMA_DIARIO, "id": id_, "de": plan["de"], "a": plan["a"], "instalacion": str(ctx.inst), "kortex": str(ctx.kortex),
            "fase": "inicio", "empezada": _ahora(), "ops": [], "plan": {k: v for k, v in plan.items() if k != "reqs"},
            "venv": "reconstruir" if deps["cambian"] else "conservar", "almacen_previo": inv["almacen_previo"],
            "servidor": {"estaba": bool(inv["servidor"]), "puerto": inv["puerto"]}, "claude": inv["claude"], "ficha_huella": inv["ficha_huella"],
            "datos": None, "datos_ficheros": []})
        d.guardar()
        return d

    @classmethod
    def cargar(cls, f: Path) -> "Diario":
        return cls(f, json.loads(Path(f).read_text(encoding="utf-8")))

    @property
    def dir(self) -> Path:
        return self.f.parent

    def guardar(self) -> None:
        _escribir_atomico(self.f, json.dumps(dict(self), ensure_ascii=False, indent=1).encode("utf-8"))

    def op(self, **o) -> None:
        self["ops"].append(o)
        self.guardar()

    def poner(self, **k) -> None:
        self.update(k)
        self.guardar()


class _Reserva:
    """Una sola actualización a la vez en una instalación (p. ej. la segunda fase en otra ventana y alguien que vuelve a lanzarla)."""

    def __init__(self, ctx: Ctx):
        self.ctx, self.f = ctx, ctx.trabajo / "en_curso.pid"

    def __enter__(self):
        self.f.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(3):
            try:
                fd = os.open(self.f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    pid = int(self.f.read_text(encoding="ascii").strip() or 0)
                except (OSError, ValueError):
                    pid = 0
                if pid and pid != os.getpid() and self.ctx.vivo(pid):
                    raise Uso(f"hay otra actualización del MCP en curso en esta carpeta (proceso {pid}): espera a que termine") from None
                self.f.unlink(missing_ok=True)                  # de un proceso que ya no existe
        raise Uso("no se puede reservar la instalación para actualizarla")

    def __exit__(self, *a):
        try:
            if self.f.read_text(encoding="ascii").strip() == str(os.getpid()):
                self.f.unlink()
        except OSError:
            pass
        return False


def _diarios(ctx: Ctx) -> list[Diario]:
    out = []
    for f in sorted(ctx.trabajo.glob("*/diario.json")):
        try:
            d = Diario.cargar(f)
        except (OSError, ValueError):
            continue
        if d.get("esquema") == ESQUEMA_DIARIO:
            out.append(d)
    return out


# ====================================================================== 3. aplicar
def _respaldar_datos(ctx: Ctx, d: Diario, almacen) -> dict:
    """La copia protegida de lo que se va a tocar en .kortex: un ZIP en memoria, guardado cifrado con DPAPI. Devuelve {rel: bytes}."""
    rels = [f.relative_to(ctx.kortex).as_posix() for f in _en_claro(ctx, almacen)]
    for f in ctx.kortex.glob("credenciales_*.json"):
        if b"clave_dpapi" in f.read_bytes():
            rels.append(f.name)
    v1 = _lista_v1(ctx)
    if v1:
        rels.append(v1.relative_to(ctx.kortex).as_posix())
    originales = {rel: (ctx.kortex / rel).read_bytes() for rel in sorted(set(rels))}
    if originales:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for rel, b in originales.items():
                z.writestr(rel, b)
        archivo = ctx.kortex / "actualizaciones" / "in_situ" / d["id"] / "datos.kdp"
        almacen.escribir(archivo, buf.getvalue())
        if _leer_dato(archivo, almacen) != buf.getvalue():
            raise RuntimeError("la copia protegida de .kortex no se lee igual que se escribió")
        d.poner(datos=str(archivo), datos_ficheros=sorted(originales))
    d.poner(fase="respaldo")
    return originales


def _leer_respaldo(d: Diario, almacen) -> dict:
    if not d.get("datos"):
        return {}
    b = _leer_dato(Path(d["datos"]), almacen)
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        return {n: z.read(n) for n in z.namelist()}


def _preparar(ctx: Ctx, d: Diario, plan: dict) -> Path:
    """Extrae el ZIP verificado (comprobando otra vez su huella) junto a la instalación y le añade los ficheros propios de la persona
    que hubiera dentro de mcp/ o kbweb/ (nunca módulos .py viejos del paquete)."""
    datos = Path(plan["zip"]).read_bytes()
    if _sha(datos) != plan["sha256"] or len(datos) != plan["tamano"]:
        raise RuntimeError("el ZIP ha cambiado desde que se verificó")
    dest = d.dir / "nuevo"
    shutil.rmtree(dest, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        z.extractall(dest)
    nuevo = dest / "KortexMCP"
    conservados = []
    for c in sorted({r.split("/")[0] for r in plan["ficheros_zip"] if "/" in r}):
        base = ctx.inst / c
        for p in base.rglob("*") if base.is_dir() else ():
            rel = p.relative_to(ctx.inst)
            r = rel.as_posix()
            if not p.is_file() or "__pycache__" in rel.parts or r in plan["ficheros_zip"]:
                continue
            if r.startswith("mcp/kortex_mcp/") and p.suffix in (".py", ".pem"):
                continue                                                          # código viejo: se queda solo en la copia
            (nuevo / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, nuevo / rel)
            conservados.append(r)
    d.poner(fase="preparada", conservados=conservados)
    return nuevo


def _parar(ctx: Ctx, d: Diario) -> None:
    pids = ctx.procesos()
    for pid in pids:
        ctx.matar(pid)
    fin = time.time() + ctx.espera_s
    while time.time() < fin and (ctx.procesos() if pids else []):
        time.sleep(0.5)
    if pids:
        p = d["servidor"]["puerto"]
        while time.time() < fin and not ctx.puerto_libre(p):
            time.sleep(0.5)
        d["servidor"]["estaba"] = True
        d["servidor"].setdefault("parados", []).extend(pids)
        d.guardar()


def _python_base(ctx: Ctx) -> Path:
    try:
        cfg = (ctx.inst / ".venv" / "pyvenv.cfg").read_text(encoding="utf-8")
        home = re.search(r"^home\s*=\s*(.+)$", cfg, re.M).group(1).strip()
        p = Path(home) / ("python.exe" if os.name == "nt" else "python3")
        if p.is_file():
            return p
    except (OSError, AttributeError):
        pass
    b = Path(getattr(sys, "_base_executable", "") or sys.executable)
    if b.is_file() and (ctx.inst / ".venv") not in b.parents:
        return b
    raise RuntimeError("no encuentro el Python base del entorno (.venv\\pyvenv.cfg)")


def _venv(ctx: Ctx, d: Diario, nuevo: Path) -> None:
    """Dependencias cambiadas (con --dependencias): la .venv anterior se aparta entera (vuelta atrás) y se crea otra con el procedimiento
    verificable que ya existía (pip --require-hashes --only-binary=:all: con requirements-hashes.txt del paquete verificado)."""
    base = _python_base(ctx)
    req = nuevo / "mcp" / "requirements-hashes.txt"
    if not req.is_file():
        raise RuntimeError("el paquete no trae mcp/requirements-hashes.txt: no se instalan dependencias sin huellas")
    venv, anterior = ctx.inst / ".venv", d.dir / "anterior" / ".venv"
    d.op(op="mover", de=str(venv), a=str(anterior))
    _mover(venv, anterior)
    d.op(op="venv_nuevo", ruta=str(venv))
    ctx.punto("venv")
    for orden, que in (([str(base), "-m", "venv", str(venv)], "crear el entorno"),
                       ([str(ctx.py()), "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "-q", "--require-hashes",
                         "--only-binary=:all:", "-r", str(req)], "instalar las dependencias con sus huellas"),
                       ([str(ctx.py()), "-I", "-c", DEPS_MINIMAS], "comprobar las dependencias")):
        r = ctx.ejecutar(orden, capture_output=True, text=True, timeout=1800)
        if r.returncode != 0:
            raise RuntimeError(f"no se pudo {que}: {(r.stderr or r.stdout or '')[-400:]}")
    d.poner(fase="venv")


def _sustituir(ctx: Ctx, d: Diario, nuevo: Path) -> None:
    comps = sorted((p.name for p in nuevo.iterdir()), key=lambda n: (n == "VERSION.txt", n))      # VERSION.txt, el último
    anterior = d.dir / "anterior"
    for c in comps:
        ctx.punto(f"sustituir:{c}")
        dst = ctx.inst / c
        if dst.exists():
            d.op(op="mover", de=str(dst), a=str(anterior / c))
            _mover(dst, anterior / c)
        d.op(op="mover", de=str(nuevo / c), a=str(dst))
        _mover(nuevo / c, dst)
    d.poner(fase="sustituida")


def _comprobar_arranque(ctx: Ctx) -> None:
    orden = [str(ctx.py()), "-I", "-c", f"import sys; sys.path.insert(0, {str(ctx.inst / 'mcp')!r}); import kortex_mcp.servidor"]
    try:
        r = ctx.ejecutar(orden, capture_output=True, text=True, timeout=180, cwd=str(ctx.inst))
    except (OSError, subprocess.SubprocessError) as e:
        raise RuntimeError(f"no se puede ejecutar el Python de la instalación: {type(e).__name__}") from None
    if r.returncode != 0:
        raise RuntimeError("la versión instalada no carga: " + (r.stderr or "")[-400:])


def _migrar(ctx: Ctx, d: Diario, originales: dict, almacen) -> dict:
    """DPAPI para lo que queda en claro, comprobando que se lee IGUAL (la clave HMAC conserva su valor). Contraseñas de versiones
    anteriores al MFA fuera; la versión v1 preparada, retirada."""
    cifrados, claves = 0, 0
    for f in _en_claro(ctx, almacen):
        rel = f.relative_to(ctx.kortex).as_posix()
        orig = f.read_bytes()
        originales.setdefault(rel, orig)
        d.op(op="cifrado", f=rel)
        almacen.escribir(f, orig)
        if _leer_dato(f, almacen) != orig:
            raise RuntimeError(f"{rel} no se lee igual después de cifrarlo")
        cifrados += almacen.cifrado(f)
        claves += rel.endswith("/clave.bin")
    for f in sorted(ctx.kortex.glob("credenciales_*.json")):
        try:
            datos = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if any(isinstance(v, dict) and "clave_dpapi" in v for v in datos.values()):
            originales.setdefault(f.name, f.read_bytes())
            d.op(op="credenciales", f=f.name)
            for v in datos.values():
                if isinstance(v, dict):
                    v.pop("clave_dpapi", None)
            _escribir_atomico(f, json.dumps(datos, indent=1).encode("utf-8"))
    v1 = _lista_v1(ctx)
    if v1:
        rel = v1.relative_to(ctx.kortex).as_posix()
        originales.setdefault(rel, v1.read_bytes())
        d.op(op="retirado", f=rel)
        v1.unlink()
    d.poner(fase="migrada", migracion={"cifrados": cifrados, "claves_hmac": claves})
    return {"cifrados": cifrados, "claves_hmac": claves}


def _comprobaciones(ctx: Ctx, d: Diario, almacen) -> dict:
    """Solo lectura: la entrada de Claude sigue igual (una, misma URL y cabecera), la ficha local tiene el mismo valor, sesiones."""
    claude = _entradas_claude(ctx)
    antes = {(e["nombre"], e["ambito"]): e["huella"] for e in d["claude"]["entradas"]}
    ahora = {(e["nombre"], e["ambito"]): e["huella"] for e in claude["entradas"]}
    ficha = _ficha_local(ctx, almacen)
    misma_ficha = d.get("ficha_huella") is None or (ficha is not None and _sha(ficha.encode())[:16] == d["ficha_huella"])
    if not misma_ficha:
        raise RuntimeError("la ficha local no tiene el mismo valor que antes (la cabecera registrada en Claude dejaría de valer)")
    return {"claude_igual": antes == ahora, "entradas_kortex": sum(1 for (n, a) in ahora if n == "kortex"),
            "misma_ficha_local": misma_ficha, "sesiones": _sesiones(ctx)}


def _deshacer(ctx: Ctx, d: Diario, originales: dict | None, almacen, modo: str) -> list[str]:
    """Deshace el diario al revés. modo «fallo»/«recuperar»: deja todo como estaba (los ficheros de .kortex, byte a byte, desde la copia).
    modo «volver» (vuelta atrás manual de una actualización terminada): el código y la .venv anteriores vuelven a su sitio; lo nuevo se
    aparta (no se borra) y, si la versión anterior no sabe leer DPAPI (v1), se descifra en su sitio TODO lo cifrado de .kortex, también
    lo escrito después de actualizar (así no se pierde nada)."""
    problemas = []
    copia = originales if originales else None
    for op in reversed(d["ops"]):
        try:
            if op["op"] == "mover":
                a, b = Path(op["de"]), Path(op["a"])
                if b.exists() and not a.exists():
                    _mover(b, a)
                elif b.exists() and a.exists():
                    problemas.append(f"no se puede devolver {b} a {a}: los dos existen")
            elif op["op"] == "venv_nuevo":
                p = Path(op["ruta"])
                if p.exists():
                    if modo == "volver":
                        _mover(p, d.dir / "descartado" / ".venv")
                    else:
                        shutil.rmtree(p)
            elif modo != "volver" and op["op"] in ("cifrado", "credenciales", "retirado"):
                if copia is None:
                    copia = _leer_respaldo(d, almacen)
                if op["f"] in copia:
                    _escribir_atomico(ctx.kortex / op["f"], copia[op["f"]])
                else:
                    problemas.append(f"{op['f']}: no está en la copia protegida")
        except Exception as e:  # noqa: BLE001
            problemas.append(f"{op['op']} {op.get('f') or op.get('a') or op.get('ruta')}: {type(e).__name__}: {e}")
    if modo == "volver" and not d.get("almacen_previo"):
        for patron in almacen.PATRONES:
            for f in ctx.kortex.glob(patron):
                try:
                    if f.is_file() and almacen.cifrado(f):
                        _escribir_atomico(f, _leer_dato(f, almacen))
                except Exception as e:  # noqa: BLE001
                    problemas.append(f"descifrar {f.name}: {type(e).__name__}")
    return problemas


def _arrancar(ctx: Ctx, d: Diario) -> dict:
    """Como mcp\\arrancar.ps1, sin PowerShell: «kortex.py servir» con el Python del entorno, oculto y desvinculado, registro en .kortex."""
    p = int(d["servidor"]["puerto"] or PUERTO)
    if not ctx.puerto_libre(p):
        return {"arrancado": False, "motivo": f"el puerto {p} lo usa otro programa"}
    orden = [str(ctx.py()), str(ctx.inst / "mcp" / "kortex.py"), "servir", "--puerto", str(p)]
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    ctx.kortex.mkdir(parents=True, exist_ok=True)
    with open(ctx.kortex / "mcp_kortex.log.out", "ab") as out, open(ctx.kortex / "mcp_kortex.log", "ab") as err:
        proc = ctx.lanzar(orden, cwd=str(ctx.inst), creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
    _, almacen = _modulos(ctx.paq)
    ficha = _ficha_local(ctx, almacen)
    ok = bool(ficha) and ctx.responde(p, ficha)
    return {"arrancado": True, "pid": getattr(proc, "pid", None), "responde": ok, "puerto": p}


def aplicar(ctx: Ctx, d: Diario) -> int:
    _, almacen = _modulos(ctx.paq)
    plan = d["plan"]
    originales: dict = {}
    try:
        ctx.punto("inicio")
        originales = _respaldar_datos(ctx, d, almacen)
        nuevo = _preparar(ctx, d, plan)
        _parar(ctx, d)
        if d["venv"] == "reconstruir":
            _venv(ctx, d, nuevo)
        _parar(ctx, d)                                         # por si alguien lo arrancó mientras tanto
        _sustituir(ctx, d, nuevo)
        ctx.punto("arranque")
        _comprobar_arranque(ctx)
        mig = _migrar(ctx, d, originales, almacen)
        ctx.punto("comprobaciones")
        post = _comprobaciones(ctx, d, almacen)
    except BaseException as e:  # noqa: BLE001 — también Ctrl+C: se deshace todo
        if getattr(e, "sin_deshacer", False):                  # (pruebas: simula un corte de luz a mitad)
            raise
        problemas = _deshacer(ctx, d, originales, almacen, "fallo")
        d.poner(fase="revertida" if not problemas else "revertida_con_problemas", terminada=_ahora(), error=f"{type(e).__name__}: {e}"[:600],
                problemas=problemas)
        arr = _arrancar(ctx, d) if d["servidor"]["estaba"] and not problemas else None
        ctx.decir(f"✗ No se ha podido actualizar: {type(e).__name__}: {e}")
        ctx.decir("  Se ha deshecho todo: sigue la versión " + str(d["de"]) + (" (y el MCP vuelve a estar en marcha)." if arr and arr.get("responde") else "."))
        for p in problemas:
            ctx.decir(f"  ⚠ {p}")
        if problemas:
            ctx.decir(f"  ⚠ Quedan pasos por deshacer a mano: diario {d.f}. Avisa al equipo Kortex; no borres esa carpeta.")
        return A_MANO if problemas else REVERTIDA
    shutil.rmtree(d.dir / "nuevo", ignore_errors=True)
    d.poner(fase="completada", terminada=_ahora(), post=post, migracion=mig)
    _escribir_atomico(ctx.trabajo / "ultima.json", json.dumps({"id": d["id"], "de": d["de"], "a": d["a"], "en": d["terminada"]}).encode())
    arr = _arrancar(ctx, d) if d["servidor"]["estaba"] else None
    d.poner(arranque=arr)
    ctx.decir(f"✓ MCP de Kortex actualizado en {ctx.inst}: {d['de']} → {d['a']}")
    ctx.decir(f"  · Dependencias: {'reinstaladas con huellas (la .venv anterior queda en la copia)' if d['venv'] == 'reconstruir' else 'se conserva la .venv'}")
    ctx.decir(f"  · Datos locales: {mig['cifrados']} ficheros cifrados con DPAPI; claves de fichas: {mig['claves_hmac']} cifradas con el MISMO valor")
    ctx.decir(f"  · Claude: {'la entrada «kortex» sigue igual (misma URL y cabecera)' if post['claude_igual'] else 'la configuración de Claude cambió durante la actualización (no la ha tocado el actualizador)'}"
              f"; entradas «kortex»: {post['entradas_kortex']}")
    for s in post["sesiones"]:
        ctx.decir(f"  · Sesión {s['fichero']}: {s['estado']}")
    if arr is None:
        ctx.decir("  · El MCP no estaba en marcha: arráncalo como siempre (mcp\\arrancar.ps1 o la tarea «Kortex MCP»).")
    elif not arr.get("arrancado"):
        ctx.decir(f"  ⚠ No se ha vuelto a arrancar: {arr.get('motivo')}.")
    else:
        ctx.decir("  · MCP arrancado: " + ("responde con la ficha local de siempre." if arr.get("responde") else
                                          "no responde todavía (mira %USERPROFILE%\\.kortex\\mcp_kortex.log)."))
    ctx.decir(f"  · Vuelta atrás: {ctx.py()} {ctx.inst / 'mcp' / 'kortex.py'} volver-atras  (copia en {d.dir})")
    ctx.decir("  · Las próximas versiones llegan firmadas por el canal mcp/v2/ y cada una la aceptas tú en un diálogo.")
    return OK


# ====================================================================== órdenes
def _resumen(plan: dict, inv: dict, deps: dict) -> str:
    claro = len(inv["kortex"]["en_claro"])
    entradas = [e for e in inv["claude"]["entradas"] if e["nombre"] == "kortex"]
    return (f"¿Actualizar el MCP de Kortex en esta carpeta?\n{inv['instalacion']}\n\n"
            f"De {plan['de']} a {plan['a']} (commit {plan['commit'][:12]}).\n"
            "Comprobado: firma del equipo Kortex, origen, versión posterior, huella y tamaño del ZIP.\n"
            + texto_confianza(plan, inv) + "\n"
            + ("Se para el MCP y se vuelve a arrancar.\n" if inv["servidor"] else "El MCP no está en marcha.\n")
            + ("Dependencias: se conserva la .venv.\n" if not deps["cambian"] else
               "Dependencias: se instalan en un entorno nuevo con pip --require-hashes (huellas del paquete); el anterior queda de vuelta atrás.\n")
            + f"Datos locales: {claro} ficheros pasan a cifrarse con DPAPI; la clave de las fichas conserva su valor.\n"
            + f"Claude: {'se conserva la entrada «kortex» tal cual' if entradas else 'no hay entrada «kortex» (no se crea ninguna)'}.\n\n"
            "Se guarda una copia y, si algo falla, se vuelve sola a la versión anterior.")


def texto_confianza(plan: dict, inv: dict) -> str:
    """Qué prueba cada comprobación y qué NO prueba (para el diálogo): la firma se verifica con la clave que trae el propio paquete, así que
    la confianza la da que las huellas coincidan con las que el equipo Kortex publica por el canal corporativo (y tu «Sí»)."""
    if inv["clave_instalada"]:
        base = "Tu instalación ya conoce la clave del equipo Kortex: el manifiesto también está firmado con ella.\n"
    else:
        base = ("Tu instalación (v1) NO conoce la clave del equipo Kortex: la firma solo prueba que el paquete es coherente. Lo que da "
                "confianza es que estas huellas coincidan con las del canal corporativo.\n")
    return (f"Huella del ZIP: {plan['sha256']}\nHuella de la clave de confianza: {plan['clave_sha256']}\n" + base
            + "Si no coinciden con las que publica el equipo Kortex, pulsa No.\n")


def _recuperar(ctx: Ctx, comprobar: bool) -> int | None:
    """Si una actualización anterior quedó a medias (corte), se deshace antes de nada (con el permiso de la persona)."""
    _, almacen = _modulos(ctx.paq)
    pend = [d for d in _diarios(ctx) if d.get("fase") not in FINALES]
    for d in pend:
        if not d["ops"]:
            if not comprobar:
                d.poner(fase="abandonada", terminada=_ahora())
            continue
        ctx.decir(f"Hay una actualización in situ a medias ({d['id']}, fase {d['fase']}).")
        if comprobar:
            ctx.decir("  (--comprobar no la toca; ejecútalo sin --comprobar para deshacerla)")
            return A_MANO
        r = ctx.dialogo("Kortex · actualización a medias", f"Una actualización del MCP de Kortex quedó a medias ({d['de']} → {d['a']}).\n\n"
                        "¿Deshacerla ahora para volver a dejarlo todo como estaba? Se para el MCP si está en marcha.")
        if r != "SI":
            ctx.decir("  No se ha tocado nada.")
            return CANCELADA
        with _Reserva(ctx):
            _parar(ctx, d)
            problemas = _deshacer(ctx, d, None, almacen, "recuperar")
            d.poner(fase="revertida" if not problemas else "revertida_con_problemas", terminada=_ahora(), problemas=problemas)
        if problemas:
            for p in problemas:
                ctx.decir(f"  ⚠ {p}")
            return A_MANO
        ctx.decir(f"  Deshecha: vuelve a estar la versión {d['de']}.")
    return None


def actualizar(ctx: Ctx, con_dependencias=False, comprobar=False) -> int:
    inst = ctx.inst
    if not ((inst / "mcp" / "kortex.py").is_file() and (inst / ".venv").is_dir()):
        raise Uso(f"{inst} no es una instalación del MCP de Kortex (faltan mcp\\kortex.py o .venv)")
    if (inst / ".git").exists():
        raise Uso(f"{inst} es un repositorio de desarrollo: se actualiza con git, no con este actualizador")
    if ctx.paq == inst or inst in ctx.paq.parents:
        raise Uso("ejecuta el actualizador desde el paquete nuevo descomprimido (fuera de la instalación), no desde la propia instalación")
    r = _recuperar(ctx, comprobar)
    if r is not None:
        return r
    inv = inventario(ctx)
    plan = verificar(ctx, inv)
    ctx.decir(f"Paquete verificado: {plan['a']} · firma y huella correctas · huella de la clave de confianza {plan['clave_sha256']}")
    ctx.decir(f"Instalación: {inst} · versión {inv['version']} · {'v2' if inv['clave_instalada'] else 'v1 (sin raíz de confianza)'}")
    if plan["estado"] == "al_dia":
        ctx.decir("Ya está en esta versión y sus ficheros son los firmados: no hay nada que hacer.")
        return OK
    deps = dependencias(ctx, plan)
    ctx.decir(f"Dependencias: {'cambian' if deps['cambian'] else 'se conserva la .venv'} ({deps['motivo']})")
    for n, v, i in (deps.get("diferencias") or [])[:12]:
        ctx.decir(f"  · {n}: fijada {v}, instalada {i or '—'}")
    ctx.decir(f"Datos locales en claro que se cifrarán: {len(inv['kortex']['en_claro'])} · claves de fichas: {inv['kortex']['claves_hmac']}")
    ent = [e for e in inv["claude"]["entradas"] if e["nombre"] == "kortex"]
    ctx.decir(f"Claude: {len(ent)} entrada(s) «kortex»" + (f" ({ent[0]['url']}; cabecera {'coincide' if inv['claude']['cabecera_coincide'] else 'NO coincide'} con la ficha local)" if ent else "")
              + " · no se modifica")
    if len(ent) > 1 or inv["claude"]["cabecera_coincide"] is False:
        ctx.decir("  ⚠ Esto ya era así antes de actualizar; el actualizador no lo cambia (no escribe la configuración de Claude).")
    if comprobar:
        return OK
    if deps["cambian"] and not con_dependencias:
        ctx.decir("No se ha tocado nada. Las dependencias fijadas cambian: repite la orden añadiendo --dependencias para instalarlas en un "
                  "entorno nuevo con pip --require-hashes --only-binary=:all: (huellas del paquete verificado); el actual se conserva para volver atrás.")
        return DEPENDENCIAS
    if deps["cambian"] and not deps.get("hashes"):
        raise Rechazo("las dependencias cambian y el paquete no trae requirements-hashes.txt: no se instalan dependencias sin huellas")
    r = ctx.dialogo("Kortex · actualizar el MCP", _resumen(plan, inv, deps))
    if r != "SI":
        ctx.decir("No se ha tocado nada (" + ("la persona ha dicho que no" if r == "NO" else "no hay escritorio para confirmarlo") + ").")
        return CANCELADA
    with _Reserva(ctx):
        d = Diario.nuevo(ctx, plan, inv, deps)
        if deps["cambian"] and ctx.desde_venv:
            return _traspasar(ctx, d, "actualizar")
        return aplicar(ctx, d)


def _traspasar(ctx: Ctx, d: Diario, accion: str) -> int:
    """La .venv no se puede apartar mientras este proceso la usa: sigue en una ventana nueva con el Python base."""
    base = _python_base(ctx)
    if accion == "volver":
        d.poner(traspaso_volver=_ahora())                    # la actualización sigue «completada» hasta que la otra fase la deshaga
    else:
        d.poner(fase="traspaso")
    orden = [str(base), "-I", str(ctx.paq / NOMBRE), "--continuar", str(d.f), "--esperar-pid", str(os.getpid()), "--instalacion", str(ctx.inst),
             "--kortex-home", str(ctx.kortex), "--claude-json", str(ctx.claude_json)]
    ctx.lanzar(orden, cwd=str(ctx.paq.parent), creationflags=CREATE_NEW_CONSOLE if os.name == "nt" else 0)
    ctx.decir("La actualización sigue en una ventana nueva (hay que apartar la .venv que usa esta). Al terminar verás un diálogo con el resultado.")
    return TRASPASO


def continuar(ctx: Ctx, f: Path, esperar_pid: int | None = None) -> int:
    d = Diario.cargar(f)
    volver = d.get("fase") == "completada" and bool(d.get("traspaso_volver"))
    if (d.get("fase") != "traspaso" and not volver) or Path(d["instalacion"]).resolve() != ctx.inst:
        raise Uso("ese diario no está esperando a continuar en esta instalación")
    fin = time.time() + 60
    while esperar_pid and ctx.vivo(esperar_pid) and time.time() < fin:
        time.sleep(0.2)
    lineas = []
    salida = ctx.salida
    ctx.salida = lambda t: (lineas.append(t), salida(t))
    try:
        with _Reserva(ctx):
            if volver:
                r = _volver(ctx, d)
            else:
                d.poner(fase="inicio")
                r = aplicar(ctx, d)
    finally:
        ctx.salida = salida
    ctx.aviso("Kortex · actualización del MCP", "\n".join(lineas[:25]))
    return r


def _volver(ctx: Ctx, d: Diario) -> int:
    _, almacen = _modulos(ctx.paq)
    _parar(ctx, d)
    problemas = _deshacer(ctx, d, None, almacen, "volver")
    if not problemas:
        try:
            _comprobar_arranque(ctx)
        except RuntimeError as e:
            problemas.append(str(e))
    d.poner(fase="vuelta_atras" if not problemas else "revertida_con_problemas", vuelta_atras=_ahora(), problemas=problemas)
    (ctx.trabajo / "ultima.json").unlink(missing_ok=True)
    for p in problemas:
        ctx.decir(f"⚠ {p}")
    if problemas:
        ctx.decir(f"⚠ La vuelta atrás no se ha completado: diario {d.f}. Avisa al equipo Kortex; no borres esa carpeta.")
        return A_MANO
    arr = _arrancar(ctx, d) if d["servidor"]["estaba"] else None
    ctx.decir(f"✓ Vuelta atrás hecha: vuelve a estar la versión {d['de']} en {ctx.inst}"
              + (" y el MCP responde." if arr and arr.get("responde") else "."))
    if not d.get("almacen_previo"):
        ctx.decir("  · Esa versión no sabe leer los datos cifrados: se han dejado en claro como estaban (y lo escrito después, también).")
    ctx.decir(f"  · Lo de la versión {d['a']} queda apartado en {d.dir} (no se ha borrado). El canal v1 sigue cerrado.")
    return OK


def volver_atras(ctx: Ctx) -> int:
    _modulos(ctx.paq)
    try:
        u = json.loads((ctx.trabajo / "ultima.json").read_text(encoding="utf-8"))
        d = Diario.cargar(ctx.trabajo / u["id"] / "diario.json")
    except (OSError, ValueError, KeyError):
        ctx.decir("No hay ninguna actualización in situ que deshacer.")
        return OK
    A, _ = _modulos(ctx.paq)
    try:
        actual = A.version_de_texto((ctx.inst / "VERSION.txt").read_text(encoding="utf-8"))
    except OSError:
        actual = None
    if d.get("fase") != "completada" or actual != d["a"]:
        raise Uso(f"la versión instalada ({actual}) no es la que dejó la actualización in situ ({d['a']}): si después hubo una actualización "
                  "firmada, deshaz primero esa (kortex.py volver-atras)")
    r = ctx.dialogo("Kortex · volver a la versión anterior", f"¿Volver el MCP de Kortex de {d['a']} a {d['de']}?\n{ctx.inst}\n\n"
                    "Se para el MCP y se vuelve a arrancar. Lo de la versión nueva se aparta (no se borra)."
                    + ("" if d.get("almacen_previo") else "\nLa versión anterior no lee datos cifrados: los datos locales vuelven a quedar en claro."))
    if r != "SI":
        ctx.decir("No se ha tocado nada.")
        return CANCELADA
    with _Reserva(ctx):
        if d.get("venv") == "reconstruir" and ctx.desde_venv:
            return _traspasar(ctx, d, "volver")
        return _volver(ctx, d)


def volver_atras_texto(inst) -> str:
    """Para «kortex.py volver-atras» (kortex_mcp/actualizacion.volver_atras) cuando lo último fue una actualización in situ."""
    lineas = []
    ctx = Ctx(inst=Path(inst), paq=Path(__file__).resolve().parent, salida=lineas.append)
    try:
        volver_atras(ctx)
    except (Uso, Rechazo) as e:
        lineas.append(str(e))
    return "\n".join(lineas)


def _argv_explicito(a, inst: Path) -> list[str]:
    out = ["--instalacion", str(inst)]
    for flag, v in (("--paquete", a.paquete), ("--puerto", a.puerto), ("--kortex-home", a.kortex_home), ("--claude-json", a.claude_json)):
        if v is not None:
            out += [flag, str(v)]
    return out + [f for f, on in (("--comprobar", a.comprobar), ("--dependencias", a.dependencias), ("--volver-atras", a.volver_atras)) if on]


def _cargar_descubrir():
    """descubrir_instalacion.py (solo biblioteca estándar), junto a este fichero. Con -I el directorio del script no está en sys.path."""
    import importlib.util
    f = Path(__file__).resolve().parent / "descubrir_instalacion.py"
    if not f.is_file():
        return None
    spec = importlib.util.spec_from_file_location("descubrir_instalacion_kortex", f)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _reejecutar_real(orden) -> int:
    return subprocess.run(orden).returncode


def main(argv=None, **inyectar) -> int:
    ap = argparse.ArgumentParser(prog=NOMBRE, description="Actualiza IN SITU el MCP de Kortex instalado (v1 o v2) a la versión firmada de este paquete")
    ap.add_argument("--instalacion", default="auto", help="carpeta del MCP instalado, o «auto» (por defecto): la busca sola (proceso en marcha, "
                    "configuración de Claude Code, .kortex, carpetas KortexMCP*); si hay varias, las lista y pide la ruta")
    ap.add_argument("--paquete", help="carpeta con KortexMCP_<versión>.zip, manifest.json y manifest.json.sig (por defecto, junto a KortexMCP)")
    ap.add_argument("--comprobar", action="store_true", help="solo inventario y verificación: no cambia nada")
    ap.add_argument("--dependencias", action="store_true", help="si cambian, instalarlas con pip --require-hashes en un entorno nuevo")
    ap.add_argument("--volver-atras", action="store_true", help="deshace la última actualización in situ")
    ap.add_argument("--puerto", type=int, default=None, help="puerto del MCP (por defecto, el de la entrada «kortex» de Claude o 8765)")
    ap.add_argument("--kortex-home", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--claude-json", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--continuar", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--esperar-pid", type=int, default=None, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    paq = Path(inyectar.pop("paq", Path(__file__).resolve().parent))
    descubrir, reejecutar = inyectar.pop("descubrir", None), inyectar.pop("reejecutar", None)
    inst = a.instalacion
    if str(inst or "").strip().lower() in ("", "auto"):
        D = _cargar_descubrir()
        if D is None:
            print("Este paquete no trae descubrir_instalacion.py: indica la carpeta de tu instalación con --instalacion \"C:\\...\\KortexMCP\"")
            return USO
        res = descubrir() if descubrir else D.descubrir(prefijo=sys.prefix, excluir=[paq], kortex=a.kortex_home, claude_json=a.claude_json)
        print(D.texto_resultado(res))
        if res["estado"] != "una":
            return VARIAS if res["estado"] == "varias" else NINGUNA
        inst = res["instalaciones"][0]["ruta"]
        py = Path(inst) / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        try:
            en_su_venv = Path(sys.prefix).resolve() == (Path(inst) / ".venv").resolve()
        except OSError:
            en_su_venv = False
        if not en_su_venv and not a.continuar and reejecutar is not False and py.is_file():
            return (reejecutar or _reejecutar_real)([str(py), "-I", str(Path(__file__).resolve()), *_argv_explicito(a, Path(inst))])
    ctx = Ctx(inst=Path(inst), paq=paq, paquete=Path(a.paquete) if a.paquete else None,
              kortex=Path(a.kortex_home) if a.kortex_home else None, claude_json=Path(a.claude_json) if a.claude_json else None,
              puerto=a.puerto, **inyectar)
    try:
        if a.continuar:
            return continuar(ctx, Path(a.continuar), a.esperar_pid)
        if a.volver_atras:
            return volver_atras(ctx)
        return actualizar(ctx, con_dependencias=a.dependencias, comprobar=a.comprobar)
    except Rechazo as e:
        ctx.decir(f"✗ Paquete o instalación rechazados: {e}. No se ha tocado nada.")
        return RECHAZO
    except Uso as e:
        ctx.decir(f"✗ {e}. No se ha tocado nada.")
        return USO


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
