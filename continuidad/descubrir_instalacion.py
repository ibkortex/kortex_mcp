r"""Descubrimiento de la instalación del MCP de Kortex (02/12/2026): ¿qué carpeta hay que actualizar? SOLO LECTURA: no escribe nada,
no arranca ni para nada, no lee tokens ni credenciales. Solo biblioteca estándar (vale con cualquier Python 3.9 o superior).

Una instalación es una carpeta con `mcp\kortex.py` y `.venv` (y sin `.git`: un repositorio de desarrollo se actualiza con git). Se busca,
por este orden, y la primera fuente que da algo es la que decide:

  0. (solo si se pasa `prefijo`) el Python con que se ejecuta, si es la `.venv` de una instalación;
  1. un proceso `python` en marcha cuya línea de comandos tenga `kortex.py servir` (como mcp\arrancar.ps1);
  2. la configuración de Claude Code (`~/.claude.json`): solo `command`, `args` y `cwd` de las entradas de Kortex, nunca las cabeceras;
  3. `%USERPROFILE%\.kortex` (o KORTEX_HOME) si guarda la ruta (instalacion.json / instalacion.txt / ruta_instalacion.txt);
  4. las carpetas `KortexMCP*` de Descargas, Escritorio, Documentos, OneDrive y %USERPROFILE% (la propia, o con una carpeta `KortexMCP`
     dentro: el ZIP descomprimido «aquí» o con «Extraer todo», que añade un nivel);
  5. la tarea programada «Kortex MCP» de Windows (la que crea instalar.ps1 -AlIniciarWindows).

Una sola instalación: sigue. Varias en la fuente que decide: NO elige, las lista con versión y fecha y pide la ruta. Ninguna: lo dice.
Las instalaciones que aparecen en fuentes posteriores y no se eligen se enseñan aparte («otras»), para que se vean y no se toquen.
Todo texto que viene de la instalación, de procesos o de ficheros es DATO: solo se usa para formar una ruta que luego se comprueba en
disco (que tenga mcp\kortex.py y .venv), y lo que se enseña se limpia de caracteres de control."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

OK, VARIAS, NINGUNA = 0, 8, 9                         # códigos de salida (los mismos que actualizar_in_situ.py)
TRABAJO = ".actualizacion_in_situ"
EXCLUIR_DIRS = {".venv", ".git", TRABAJO, "__pycache__", "node_modules", "site-packages"}
NOMBRES_RUTA = ("instalacion.json", "instalacion.txt", "ruta_instalacion.txt")
SUBCARPETAS = ("Desktop", "Escritorio", "Documents", "Documentos", "Downloads", "Descargas")
_RE_SUFIJO = re.compile(r"[\\/](?:mcp[\\/](?:kortex\.py|arrancar\.ps1)|\.venv[\\/])", re.I)
_RE_UNIDAD = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]")
_RE_SERVIR = re.compile(r"kortex\.py\"?\s+serv(?:ir|e)\b", re.I)
_RE_VERSION = re.compile(r"^version:\s*(\S+)", re.M)
_RE_FECHA = re.compile(r"(20\d{2})(\d{2})(\d{2})")


# ====================================================================== utilidades
def limpiar(txt, n: int = 90) -> str:
    """Un texto que viene de fuera, listo para enseñarlo: sin caracteres de control ni saltos de línea, y corto."""
    t = re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]", " ", str(txt))
    return (t[: n - 1] + "…") if len(t) > n else t


def _canon(p) -> str:
    try:
        return os.path.normcase(os.path.realpath(p))
    except OSError:
        return os.path.normcase(str(p))


def es_instalacion(p) -> bool:
    try:
        p = Path(p)
        return (p / "mcp" / "kortex.py").is_file() and (p / ".venv").is_dir()
    except OSError:
        return False


def _es_repositorio(p) -> bool:
    return (Path(p) / ".git").exists()


def rutas_en_texto(texto: str, por_linea: bool = False) -> list[Path]:
    """Las carpetas candidatas que nombra un texto: lo que precede a `\\mcp\\kortex.py`, `\\mcp\\arrancar.ps1` o `\\.venv\\`, desde la
    última unidad de disco que hay antes. No se fía de nada: solo forma rutas; después se comprueban en disco. Con `por_linea`, también
    cada línea que sea una ruta tal cual (ficheros que guardan solo la ruta)."""
    texto = str(texto or "")[:200_000]
    out, vistos = [], set()

    def anadir(r):
        k = _canon(r)
        if k not in vistos:
            vistos.add(k)
            out.append(Path(r))
    for m in _RE_SUFIJO.finditer(texto):
        izq = texto[: m.start()]
        unidades = list(_RE_UNIDAD.finditer(izq))
        if not unidades:
            continue
        ruta = izq[unidades[-1].start():]
        if len(ruta) <= 260 and not re.search(r"[\"'<>|*?\r\n\x00]", ruta):
            anadir(ruta)
    for linea in (texto.splitlines() if por_linea else ()):
        t = linea.strip().strip("\"'").strip()
        if 3 <= len(t) <= 260 and _RE_UNIDAD.match(t) and not re.search(r"[<>|*?\x00]", t):
            anadir(t)
    return out


def _version_y_fecha(inst: Path) -> tuple[str, str]:
    """(versión, fecha) para enseñar. La versión sale de VERSION.txt (`version: …`); la fecha, de ella o del propio fichero."""
    f = Path(inst) / "VERSION.txt"
    try:
        txt = f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "desconocida", ""
    m = _RE_VERSION.search(txt)
    version = limpiar(m.group(1), 60) if m else limpiar((txt.strip().splitlines() or ["desconocida"])[0], 60)
    d = _RE_FECHA.search(m.group(1)) if m else None
    if d and 1 <= int(d.group(2)) <= 12 and 1 <= int(d.group(3)) <= 31:
        return version, f"{d.group(1)}-{d.group(2)}-{d.group(3)}"
    try:
        import time
        return version, time.strftime("%Y-%m-%d", time.localtime(f.stat().st_mtime))
    except OSError:
        return version, ""


def _info(p: Path, fuente: str, detalle: str = "") -> dict:
    version, fecha = _version_y_fecha(p)
    return {"ruta": str(p), "version": version, "fecha": fecha, "fuente": fuente, "detalle": detalle}


# ====================================================================== fuentes (todas devuelven rutas candidatas)
def _procesos_windows() -> list[str]:
    """Las líneas de comandos de los python.exe / cmd.exe en marcha. Solo lectura (CIM); sin -ExecutionPolicy: una orden no es un script."""
    if os.name != "nt":
        return []
    orden = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-CimInstance Win32_Process -Filter \"Name = 'python.exe' OR Name = "
             "'pythonw.exe' OR Name = 'cmd.exe'\" | Select-Object -ExpandProperty CommandLine | ConvertTo-Json -Compress")
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", orden], capture_output=True, timeout=90)
        datos = json.loads((r.stdout or b"[]").decode("utf-8", "replace").strip() or "[]")
    except Exception:  # noqa: BLE001
        return []
    datos = [datos] if isinstance(datos, str) else (datos or [])
    return [d for d in datos if isinstance(d, str)]


def _tarea_windows() -> str:
    if os.name != "nt":
        return ""
    try:
        r = subprocess.run(["schtasks", "/Query", "/TN", "Kortex MCP", "/XML"], capture_output=True, timeout=60)
        return (r.stdout or b"").decode("utf-8", "replace") if r.returncode == 0 else ""
    except Exception:  # noqa: BLE001
        return ""


def _de_procesos(procesos) -> list[Path]:
    out = []
    for linea in (procesos() if callable(procesos) else procesos) or []:
        if isinstance(linea, str) and _RE_SERVIR.search(linea):
            out += rutas_en_texto(linea)
    return out


def _de_claude(claude_json) -> list[Path]:
    """Solo `command`, `args` y `cwd` de las entradas de Kortex (usuario y proyectos). Las cabeceras (el token) ni se miran."""
    try:
        datos = json.loads(Path(claude_json).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []

    def ver(srv):
        for nombre, e in (srv.items() if isinstance(srv, dict) else ()):
            if not isinstance(e, dict) or not (str(nombre).lower().startswith("kortex")):
                continue
            partes = [e.get("command"), e.get("cwd")] + (e.get("args") if isinstance(e.get("args"), list) else [])
            for t in partes:
                if isinstance(t, str):
                    out.extend(rutas_en_texto(t))
    if isinstance(datos, dict):
        ver(datos.get("mcpServers"))
        for cfg in (datos.get("projects") or {}).values() if isinstance(datos.get("projects"), dict) else ():
            if isinstance(cfg, dict):
                ver(cfg.get("mcpServers"))
    return out


def _cadenas(o, n: int = 0) -> list[str]:
    if n > 6:
        return []
    if isinstance(o, str):
        return [o]
    if isinstance(o, dict):
        o = list(o.values())
    return [c for x in o for c in _cadenas(x, n + 1)] if isinstance(o, list) else []


def _de_kortex(kortex) -> list[Path]:
    out = []
    for n in NOMBRES_RUTA:
        f = Path(kortex) / n
        try:
            if f.is_file() and f.stat().st_size < 20_000:
                txt = f.read_text(encoding="utf-8", errors="replace")
                if f.suffix == ".json":                                  # las barras salen duplicadas en el texto: se leen los valores
                    try:
                        txt = "\n".join(_cadenas(json.loads(txt)))
                    except ValueError:
                        pass
                out += rutas_en_texto(txt, por_linea=True)
        except OSError:
            pass
    return out


def _subdirs(p: Path):
    try:
        with os.scandir(p) as it:
            return sorted((Path(e.path) for e in it if e.is_dir(follow_symlinks=False)), key=lambda x: x.name.lower())
    except OSError:
        return []


def carpetas_habituales(home=None) -> list[Path]:
    """Donde se suele dejar un ZIP descomprimido: el perfil, Descargas, Escritorio, Documentos y OneDrive (con sus carpetas conocidas)."""
    home = Path(home or os.environ.get("USERPROFILE") or Path.home())
    bases = [home] + [home / s for s in SUBCARPETAS]
    nubes = [d for d in _subdirs(home) if d.name.lower().startswith("onedrive")]
    for v in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        if os.environ.get(v):
            nubes.append(Path(os.environ[v]))
    for n in nubes:
        bases += [n] + [n / s for s in SUBCARPETAS]
    out, vistos = [], set()
    for b in bases:
        if b.is_dir() and _canon(b) not in vistos:
            vistos.add(_canon(b))
            out.append(b)
    return out


def _dentro(raiz: Path, nivel: int = 2) -> list[Path]:
    """La carpeta KortexMCP* y, hasta `nivel` subcarpetas por debajo, las que son una instalación (forma plana o con carpeta KortexMCP dentro)."""
    out = [raiz] if es_instalacion(raiz) else []
    if nivel > 0:
        for d in _subdirs(raiz):
            if d.name.lower() not in EXCLUIR_DIRS:
                out += _dentro(d, nivel - 1)
    return out


def _de_carpetas(carpetas) -> list[Path]:
    out = []
    for base in carpetas:
        for d in _subdirs(Path(base)):
            n = d.name.lower()
            if n.startswith("kortexmcp"):
                out += _dentro(d)
            elif "kortex" in n and n not in EXCLUIR_DIRS:                 # p. ej. Descargas\kortex\KortexMCP_20261125_…
                out += [x for h in _subdirs(d) if h.name.lower().startswith("kortexmcp") for x in _dentro(h)]
    return out


def _de_prefijo(prefijo) -> list[Path]:
    p = Path(prefijo)
    return [p.parent] if p.name == ".venv" else []


# ====================================================================== descubrir
def descubrir(*, prefijo=None, procesos=None, claude_json=None, kortex=None, carpetas=None, tarea=None, excluir=(), home=None) -> dict:
    """{estado: una|varias|ninguna, instalaciones: [...] (las de la fuente que decide), otras: [...], descartadas: [...], fuente}.
    Todo es inyectable (pruebas); por omisión, lo del sistema. No escribe nada."""
    home = Path(home or os.environ.get("USERPROFILE") or Path.home())
    claude_json = claude_json if claude_json is not None else home / ".claude.json"
    kortex = kortex if kortex is not None else (os.environ.get("KORTEX_HOME") or home / ".kortex")
    carpetas = carpetas if carpetas is not None else carpetas_habituales(home)
    procesos = procesos if procesos is not None else _procesos_windows
    tarea = tarea if tarea is not None else _tarea_windows
    excl = [_canon(x) for x in excluir]
    fuentes = ([("este Python", "el Python con que se ejecuta", lambda: _de_prefijo(prefijo))] if prefijo else []) + [
        ("proceso", "MCP en marcha (kortex.py servir)", lambda: _de_procesos(procesos)),
        ("claude", "configuración de Claude Code", lambda: _de_claude(claude_json)),
        ("kortex", "carpeta .kortex", lambda: _de_kortex(kortex)),
        ("carpeta", "carpeta KortexMCP* habitual", lambda: _de_carpetas(carpetas)),
        ("tarea", "tarea programada «Kortex MCP»", lambda: _de_procesos_texto(tarea))]
    descartadas, vistos, por_fuente = [], {}, []
    for nombre, detalle, f in fuentes:
        try:
            cand = f()
        except Exception:  # noqa: BLE001 — una fuente rota no impide mirar las demás
            cand = []
        buenas = []
        for c in cand:
            k = _canon(c)
            if any(k == e or k.startswith(e + os.sep) for e in excl):
                continue
            if es_instalacion(c) and not _es_repositorio(c):
                if k in vistos:
                    continue
                vistos[k] = nombre
                buenas.append(_info(Path(os.path.realpath(c)), nombre, detalle))
            elif k not in {d["k"] for d in descartadas} and k not in vistos:
                motivo = ("es un repositorio de desarrollo (se actualiza con git)" if es_instalacion(c) and _es_repositorio(c)
                          else "no tiene mcp\\kortex.py y .venv")
                descartadas.append({"k": k, "ruta": str(c), "motivo": motivo, "fuente": nombre})
        por_fuente.append((nombre, buenas))
    decide = next(((n, b) for n, b in por_fuente if b), None)
    if decide is None:
        return {"estado": "ninguna", "instalaciones": [], "otras": [], "fuente": None,
                "descartadas": [{k: v for k, v in d.items() if k != "k"} for d in descartadas]}
    otras = [i for n, b in por_fuente if n != decide[0] for i in b]
    return {"estado": "una" if len(decide[1]) == 1 else "varias", "instalaciones": decide[1], "otras": otras, "fuente": decide[0],
            "descartadas": [{k: v for k, v in d.items() if k != "k"} for d in descartadas]}


def _de_procesos_texto(tarea) -> list[Path]:
    return rutas_en_texto(tarea() if callable(tarea) else tarea)


def _linea(i: dict) -> str:
    return f"{limpiar(i['ruta'], 200)} · versión {limpiar(i['version'], 60)}" + (f" · del {i['fecha']}" if i["fecha"] else "") + f" · hallada por: {limpiar(i['detalle'])}"


def texto_resultado(res: dict) -> str:
    """Lo que se enseña a la persona (y a Claude Code) del descubrimiento."""
    if res["estado"] == "ninguna":
        t = ["No he encontrado ninguna instalación del MCP de Kortex en este equipo (una carpeta con mcp\\kortex.py y .venv).",
             "Busqué: el MCP en marcha, la configuración de Claude Code, la carpeta .kortex, las carpetas KortexMCP* de Descargas, Escritorio,",
             "Documentos, OneDrive y el perfil, y la tarea «Kortex MCP». No se ha tocado nada."]
        for d in res["descartadas"][:5]:
            t.append(f"  · descartada: {limpiar(d['ruta'], 200)} ({d['motivo']})")
        t.append("Si la tienes en otra carpeta, indícala con --instalacion \"C:\\...\\KortexMCP\". Si nunca instalaste el MCP, esto no es para ti: "
                 "pide el paquete de instalación al equipo Kortex.")
        return "\n".join(t)
    if res["estado"] == "varias":
        t = [f"He encontrado {len(res['instalaciones'])} instalaciones del MCP de Kortex y no elijo yo cuál actualizar:"]
        t += [f"  {n}) {_linea(i)}" for n, i in enumerate(res["instalaciones"], 1)]
        t.append("Dime cuál (la que Claude Code usa, normalmente la más reciente) y repite con --instalacion \"<ruta>\". No se ha tocado nada.")
    else:
        t = [f"Instalación encontrada: {_linea(res['instalaciones'][0])}"]
    if res["otras"]:
        t.append("Otras carpetas con el MCP que NO se tocan: " + "; ".join(limpiar(i["ruta"], 200) for i in res["otras"][:6]))
    return "\n".join(t)


def codigo(res: dict) -> int:
    return {"una": OK, "varias": VARIAS, "ninguna": NINGUNA}[res["estado"]]


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Busca (solo lectura) la instalación del MCP de Kortex en este equipo")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    res = descubrir()
    print(json.dumps(res, ensure_ascii=False, indent=1) if a.json else texto_resultado(res))
    return codigo(res)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
