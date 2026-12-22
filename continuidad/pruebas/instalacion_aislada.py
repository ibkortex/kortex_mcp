r"""Instalación de PRUEBA aislada de la línea instalada (20261209) para validar la versión puente contra un entorno REAL (p. ej. DEV)
sin tocar la instalación ni la sesión de la persona. Windows; solo biblioteca estándar (vale con `py -3.14`).

Qué aísla:
  - una carpeta propia: <destino>\KortexMCP (el ZIP distribuido 20261209, comprobada su huella) y <destino>\usuario, que hace de
    %USERPROFILE% (y de KORTEX_HOME) en todos los procesos que lanza este script: sesión, ficha local, actualizaciones y registros
    quedan ahí; nunca en el %USERPROFILE%\.kortex real;
  - SOLO en esa copia: el host del canal (`CDN_HOST` de mcp\kortex_mcp\actualizacion.py) pasa a ser el del canal de prueba y la clave
    de confianza (`clave_publica_mcp.pem`) pasa a ser la de la clave de firma de ese canal. La instalación real sigue leyendo su canal
    y confiando solo en su clave: nada de lo que se publique en el canal de prueba le sirve (firma de otra clave, otro host);
  - el servidor HTTP local de prueba usa el puerto 8775 (la instalación real usa 8765), y nunca se registra en Claude Desktop ni en
    Claude Code (no se toca claude_desktop_config.json ni ~/.claude.json): las herramientas se llaman desde aquí por stdio, como las
    llama Claude Desktop;
  - sin variables KORTEX_* ni AWS_* heredadas, y sin la configuración ni las credenciales de la AWS CLI (el MCP no las usa: Cognito
    con el cliente público, llamadas sin firmar).

  py -3.14 continuidad/pruebas/instalacion_aislada.py preparar --zip <KortexMCP_20261209.zip> --destino <carpeta nueva>
            --canal-host <host del canal de prueba> --pem <clave pública de firma del canal de prueba (PEM)> [--venv <.venv 3.14>]
  py -3.14 continuidad/pruebas/instalacion_aislada.py <orden> --destino <carpeta>
     estado          VERSION.txt, versión del canal y `kortex.py estado` de la copia
     herramientas    lista de herramientas y prompts (stdio, como Claude Desktop)
     actualizar      actualizar_mcp() → enseña el resumen → si escribes «si», actualizar_mcp(confirmar=…) → diálogo de Windows (pulsa tú)
     aplicar         `kortex.py serve` con la entrada cerrada: aplica lo aceptado (acción manual L1 de la 20261209 en stdio)
     login | logout  `kortex.py login|logout` de la copia, en esta terminal (SRP + TOTP de la cuenta de PRUEBA)
     llamar <herramienta> [clave=valor …]   una herramienta por stdio (valores JSON o texto)
     volver-atras    `kortex.py volver-atras` de la copia
     servir | probar servidor HTTP local de prueba en 8775 (en primer plano) | `kortex.py probar --puerto 8775`
Nada se borra solo: al terminar, borra <destino> a mano (y, si hiciste login, `logout` antes para revocar la sesión de prueba)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

ZIP_SHA256 = "8a21d325ada41c02c3b358c480157d6681e0d735900c041c50dc9664f51c158b"     # KortexMCP_20261209.zip distribuido
VERSION_INSTALADA = "20261209.1344-8448f37b92af"
PUERTO_PRUEBA = 8775
HOST = re.compile(r"^(?=.{4,253}$)[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")
CDN_RX = re.compile(r'^CDN_HOST = "[^"]*"', re.M)


class Error(Exception):
    pass


# ---------------------------------------------------------------------- rutas y entorno
def rutas(destino: Path) -> dict:
    d = Path(destino).resolve()
    return {"destino": d, "inst": d / "KortexMCP", "usuario": d / "usuario", "py": d / "KortexMCP" / ".venv" / "Scripts" / "python.exe",
            "lanzador": d / "KortexMCP" / "mcp" / "kortex.py", "ficha": d / "prueba.json"}


def entorno(r: dict) -> dict:
    home = r["usuario"]
    e = {k: v for k, v in os.environ.items() if not k.upper().startswith(("KORTEX_", "AWS_", "PYTHON"))}
    (home / ".aws").mkdir(parents=True, exist_ok=True)
    e.update({"USERPROFILE": str(home), "HOME": str(home), "HOMEDRIVE": str(home)[:2], "HOMEPATH": str(home)[2:],
              "KORTEX_HOME": str(home / ".kortex"), "KORTEX_DESCARGAS": str(home / "Descargas"),
              "AWS_CONFIG_FILE": str(home / ".aws" / "no-config"), "AWS_SHARED_CREDENTIALS_FILE": str(home / ".aws" / "no-credenciales"),
              "AWS_EC2_METADATA_DISABLED": "true", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "KORTEX_CONFIRMACION": "dialogo"})
    return e


def _comprobar_aislada(r: dict) -> None:
    if not r["ficha"].is_file() or not r["py"].is_file():
        raise Error(f"{r['destino']} no es una instalación de prueba preparada con este script (falta prueba.json o la .venv)")
    real = Path(os.environ.get("USERPROFILE") or Path.home()).resolve() / ".kortex"
    if r["usuario"].resolve() == real.parent or str(r["destino"]).lower().startswith(str(real).lower()):
        raise Error("el destino no puede ser el %USERPROFILE% real ni estar dentro de su .kortex")


def version_de(inst: Path) -> str | None:
    try:
        m = re.search(r"^version:\s*(\S+)", (inst / "VERSION.txt").read_text(encoding="utf-8"), re.M)
    except OSError:
        return None
    return m.group(1) if m else None


# ---------------------------------------------------------------------- preparar
def parchear(inst: Path, host: str, pem: bytes) -> None:
    """SOLO en la copia: canal y clave de confianza del canal de prueba."""
    if not HOST.match(host):
        raise Error("--canal-host: solo el nombre del host (sin https:// ni ruta)")
    if b"-----BEGIN PUBLIC KEY-----" not in pem or b"PRIVATE" in pem:
        raise Error("--pem: tiene que ser una clave PÚBLICA en PEM (BEGIN PUBLIC KEY)")
    act = inst / "mcp" / "kortex_mcp" / "actualizacion.py"
    texto = act.read_bytes().decode("utf-8")
    if len(CDN_RX.findall(texto)) != 1:
        raise Error("la copia no tiene exactamente una línea CDN_HOST: no es la 20261209")
    act.write_bytes(CDN_RX.sub(f'CDN_HOST = "{host}"', texto, count=1).encode("utf-8"))
    (inst / "mcp" / "kortex_mcp" / "clave_publica_mcp.pem").write_bytes(pem.strip() + b"\n")


def preparar(zip_ruta: Path, destino: Path, host: str, pem_ruta: Path, venv: Path | None = None, crear_venv=True) -> dict:
    r = rutas(destino)
    if r["destino"].exists() and any(r["destino"].iterdir()):
        raise Error(f"{r['destino']} ya existe y no está vacía: usa una carpeta nueva")
    datos = Path(zip_ruta).read_bytes()
    if hashlib.sha256(datos).hexdigest() != ZIP_SHA256:
        raise Error("el ZIP no es el distribuido 20261209 (huella distinta)")
    r["destino"].mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_ruta) as z:
        z.extractall(r["destino"])
    if version_de(r["inst"]) != VERSION_INSTALADA:
        raise Error("tras descomprimir, VERSION.txt no es la 20261209")
    parchear(r["inst"], host, Path(pem_ruta).read_bytes())
    r["usuario"].mkdir(parents=True, exist_ok=True)
    if crear_venv:
        v = r["inst"] / ".venv"
        if venv:
            shutil.copytree(venv, v, symlinks=False)
        else:
            subprocess.run(["py", "-3.14", "-m", "venv", str(v)], check=True)
            subprocess.run([str(v / "Scripts" / "python.exe"), "-m", "pip", "install", "--disable-pip-version-check", "-q", "--require-hashes",
                            "--only-binary=:all:", "-r", str(r["inst"] / "mcp" / "requirements-hashes.txt")], check=True)
    ficha = {"version_inicial": VERSION_INSTALADA, "canal_host": host, "puerto": PUERTO_PRUEBA,
             "pem_sha256": hashlib.sha256(Path(pem_ruta).read_bytes().strip()).hexdigest(), "preparada": time.strftime("%Y-%m-%dT%H:%M:%S")}
    r["ficha"].write_text(json.dumps(ficha, indent=1), encoding="utf-8")
    return ficha


# ---------------------------------------------------------------------- cliente MCP mínimo por stdio (como Claude Desktop)
class Stdio:
    def __init__(self, r: dict, registro: Path):
        self.err = open(registro, "ab")
        self.p = subprocess.Popen([str(r["py"]), str(r["lanzador"])], cwd=str(r["inst"]), env=entorno(r), stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=self.err)
        self.id, self.resp, self.cv = 0, {}, threading.Condition()
        threading.Thread(target=self._leer, daemon=True).start()
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "kortex-prueba-aislada", "version": "1"}})
        self._enviar({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _leer(self):
        for linea in self.p.stdout:
            try:
                m = json.loads(linea)
            except ValueError:
                continue
            with self.cv:
                if "id" in m:
                    self.resp[m["id"]] = m
                    self.cv.notify_all()

    def _enviar(self, d):
        self.p.stdin.write((json.dumps(d) + "\n").encode())
        self.p.stdin.flush()

    def rpc(self, metodo, params=None, timeout=300):
        self.id += 1
        i = self.id
        self._enviar({"jsonrpc": "2.0", "id": i, "method": metodo, "params": params or {}})
        fin = time.time() + timeout
        with self.cv:
            while i not in self.resp:
                if time.time() > fin or self.p.poll() is not None:
                    raise Error(f"el MCP de prueba no responde a {metodo} (registro: {self.err.name})")
                self.cv.wait(0.5)
            return self.resp.pop(i)

    def llamar(self, nombre, **args) -> tuple[str, bool]:
        r = self.rpc("tools/call", {"name": nombre, "arguments": args})
        if "error" in r:
            return json.dumps(r["error"], ensure_ascii=False), True
        res = r.get("result") or {}
        return "".join(x.get("text", "") for x in res.get("content") or []), bool(res.get("isError"))

    def cerrar(self):
        try:
            self.p.stdin.close()
            self.p.wait(30)
        except Exception:  # noqa: BLE001
            self.p.kill()
        self.err.close()


def _valor(v: str):
    try:
        return json.loads(v)
    except ValueError:
        return v


def _kortex(r: dict, *args, entrada=None) -> int:
    return subprocess.run([str(r["py"]), str(r["lanzador"]), *args], cwd=str(r["inst"]), env=entorno(r), stdin=entrada).returncode


# ---------------------------------------------------------------------- órdenes
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("orden", choices=["preparar", "estado", "herramientas", "actualizar", "aplicar", "login", "logout", "llamar",
                                      "volver-atras", "servir", "probar"])
    ap.add_argument("resto", nargs="*", help="llamar: <herramienta> [clave=valor …]")
    ap.add_argument("--destino", type=Path, required=True)
    ap.add_argument("--zip", type=Path)
    ap.add_argument("--canal-host")
    ap.add_argument("--pem", type=Path)
    ap.add_argument("--venv", type=Path, default=None)
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
    r = rutas(a.destino)
    try:
        if a.orden == "preparar":
            if not (a.zip and a.canal_host and a.pem):
                raise Error("preparar necesita --zip, --canal-host y --pem")
            f = preparar(a.zip, a.destino, a.canal_host, a.pem, a.venv)
            print(f"✓ instalación de prueba {f['version_inicial']} en {r['inst']}; %USERPROFILE% de prueba {r['usuario']}; "
                  f"canal {f['canal_host']}; puerto HTTP {f['puerto']}")
            return 0
        _comprobar_aislada(r)
        registro = r["usuario"] / "prueba_stdio.log"
        if a.orden == "estado":
            print(f"VERSION.txt: {version_de(r['inst'])} · canal de prueba: {json.loads(r['ficha'].read_text())['canal_host']}")
            return _kortex(r, "estado")
        if a.orden in ("login", "logout", "volver-atras"):
            return _kortex(r, a.orden)
        if a.orden == "aplicar":
            return _kortex(r, "serve", entrada=subprocess.DEVNULL)
        if a.orden == "servir":
            return _kortex(r, "servir", "--puerto", str(PUERTO_PRUEBA))
        if a.orden == "probar":
            return _kortex(r, "probar", "--puerto", str(PUERTO_PRUEBA))
        c = Stdio(r, registro)
        try:
            if a.orden == "herramientas":
                t = [x["name"] for x in c.rpc("tools/list")["result"]["tools"]]
                p = [x["name"] for x in c.rpc("prompts/list")["result"]["prompts"]]
                print(f"{len(t)} herramientas: {', '.join(t)}\n{len(p)} prompts: {', '.join(p)}")
                return 0
            if a.orden == "llamar":
                if not a.resto:
                    raise Error("llamar <herramienta> [clave=valor …]")
                args = dict(x.split("=", 1) for x in a.resto[1:])
                texto, error = c.llamar(a.resto[0], **{k: _valor(v) for k, v in args.items()})
                print(texto)
                return 1 if error else 0
            if a.orden == "actualizar":
                texto, error = c.llamar("actualizar_mcp")
                print(texto)
                cod = re.search(r'confirmar="([0-9a-f]{6})"', texto or "")
                if error or not cod:
                    return 1 if error else 0
                if input("\n¿Instalar esta versión en la copia de PRUEBA? Escribe «si» para seguir: ").strip().lower() not in ("si", "sí"):
                    print("No se instala nada.")
                    return 0
                print("Se abrirá el diálogo de Windows «Kortex · instalar actualización del MCP»: pulsa Sí.")
                texto, error = c.llamar("actualizar_mcp", confirmar=cod.group(1))
                print(texto)
                return 1 if error else 0
        finally:
            c.cerrar()
    except (Error, OSError, zipfile.BadZipFile, subprocess.CalledProcessError) as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
