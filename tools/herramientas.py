"""Lista OFICIAL de herramientas del MCP de Kortex por cliente y perfil: docs/herramientas.json (datos versionados que la web muestra
tal cual, sin inventar nada). Se GENERA desde el código registrado en los servidores, nunca a mano:

  python tools/herramientas.py              reescribe docs/herramientas.json
  python tools/herramientas.py --comprobar  falla (código 1) si docs/herramientas.json no coincide con el código (lo hace también
                                            tests/test_herramientas_json.py)

Clientes:
  - `kortex-mcp` (mcps/kortex_mcp, versión de version_cliente.py): plano de datos con la clave personal (list_collections, retrieve),
    estado_sesion siempre, y las de knowledge-api/1 con el login oficial (SRP + TOTP);
  - la línea instalada «kortex» a partir de la versión puente (continuidad/mcp): las herramientas y prompts de siempre con sus nombres,
    más las oficiales. `disponible_en_servicio_oficial: false` = la herramienta existe por compatibilidad y responde
    NO_DISPONIBLE_EN_SERVICIO_OFICIAL con la alternativa (se comprueba llamándola con todos sus parámetros, sin red ni sesión).
El perfil de administración de la PoC no se ofrece por MCP (la gestión va por la web oficial): figura en «no_ofrecido», igual que
publicar y activar versiones conceptuales (el Ontology Manager por MCP solo prepara la propuesta de publicación). Las herramientas
agrupadas (parámetro `accion`) llevan su lista de acciones en «acciones».
Sin red, sin sesión y sin fechas: mismo código = mismo fichero."""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "docs" / "herramientas.json"
ESQUEMA = "kortex-mcp-herramientas/1"


def _descripcion(texto: str | None) -> str:
    """Primer párrafo de la descripción registrada (sin «Args:»), en una línea."""
    t = (texto or "").strip()
    t = re.split(r"\n\s*\n|\n\s*Args:", t, maxsplit=1)[0]
    return re.sub(r"\s+", " ", t).strip()


def _parametros(t) -> list[dict]:
    esquema = getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {}
    req = set(esquema.get("required") or [])
    return [{"nombre": n, "obligatorio": n in req} for n in (esquema.get("properties") or {})]


def _solo_lectura(t) -> bool | None:
    a = getattr(t, "annotations", None)
    v = (getattr(a, "read_only_hint", None) if hasattr(a, "read_only_hint") else getattr(a, "readOnlyHint", None)) if a is not None else None
    return bool(v) if v is not None else None


def _acciones(t) -> list[str] | None:
    esquema = getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {}
    return ((esquema.get("properties") or {}).get("accion") or {}).get("enum")


def _herramienta(t, **extra) -> dict:
    d = {"nombre": t.name, "descripcion": _descripcion(t.description), "parametros": _parametros(t)}
    if _acciones(t):
        d["acciones"] = _acciones(t)
    lectura = _solo_lectura(t)
    if lectura is not None:
        d["solo_lectura"] = lectura
    d.update(extra)
    return d


def _con_interruptores(f):
    """Ejecuta `f` con TODOS los interruptores KORTEX_FEATURE_MCP_* encendidos (para listar lo que hay detrás de ellos) y los restaura."""
    sys.path.insert(0, str(RAIZ))
    from mcps.kortex_mcp.conocimiento import kb
    claves = ["KORTEX_FEATURE_" + n for n in kb.INTERRUPTORES]
    antes = {k: os.environ.get(k) for k in claves}
    os.environ.update({k: "1" for k in claves})
    try:
        return f()
    finally:
        for k, v in antes.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _ampliadas(todas_base: set, listar) -> list[dict]:
    """Herramientas que solo existen con su interruptor KORTEX_FEATURE_MCP_<X> (apagados por defecto), con el interruptor de cada
    una y, si una acción suelta tiene el suyo propio, cuál."""
    from mcps.kortex_mcp.conocimiento import kb
    out = []
    for t in _con_interruptores(listar):
        if t.name in todas_base or t.name not in kb.HERRAMIENTAS:
            continue  # (las de administración van en su propio perfil)
        sueltas = {a: n for (h, a), n in kb.ACCION_CON_INTERRUPTOR.items() if h == t.name}
        out.append(_herramienta(t, interruptor="KORTEX_FEATURE_" + kb.GRUPO[t.name],
                                **({"acciones_con_interruptor_propio": {a: "KORTEX_FEATURE_" + n for a, n in sueltas.items()}} if sueltas else {})))
    return out


def _administracion(todas_base: set, listar) -> list[dict]:
    """Herramientas de administración funcional (escriben; apagadas por defecto), cada una con su interruptor."""
    from mcps.kortex_mcp.conocimiento import administracion as adm
    return [_herramienta(t, interruptor="KORTEX_FEATURE_" + adm.GRUPO[t.name])
            for t in _con_interruptores(listar) if t.name not in todas_base and t.name in adm.HERRAMIENTAS]


def _perfil_administracion(herramientas: list[dict]) -> dict:
    return {"id": "administracion_funcional", "nombre": "Administración funcional (escribe; apagado por defecto)",
            "requiere": ("Login oficial, el interruptor KORTEX_FEATURE_MCP_ADMIN_<X> de cada herramienta y los permisos del servidor "
                         "(grupo kb-ontologia o admin, rol por ámbito). Toda escritura va en dos pasos con previsualización; "
                         "el servidor decide permisos, segregación de funciones y auditoría"),
            "herramientas": herramientas}


def _oficial() -> dict:
    sys.path.insert(0, str(RAIZ))
    from mcps.kortex_mcp import server
    from mcps.kortex_mcp.version_cliente import __version__

    todas = {t.name: t for t in asyncio.run(server.crear_servidor(True).list_tools())}
    sin_login = {t.name for t in asyncio.run(server.crear_servidor(False).list_tools())}
    datos = [n for n in ("list_collections", "retrieve") if n in todas]
    siempre = [n for n in sin_login if n not in datos]
    login = [n for n in todas if n not in sin_login]
    return {
        "id": "kortex-mcp",
        "nombre": "Cliente MCP oficial (paquete kortex-mcp)",
        "version": __version__,
        "perfiles": [
            {"id": "clave_personal", "nombre": "Plano de datos",
             "requiere": "Clave personal generada en la web (Integraciones → Servidor MCP), en KORTEX_API_KEY",
             "herramientas": [_herramienta(todas[n]) for n in datos]},
            {"id": "siempre", "nombre": "Estado", "requiere": "Nada (sin red)",
             "herramientas": [_herramienta(todas[n]) for n in siempre]},
            {"id": "login_oficial", "nombre": "Conocimiento (knowledge-api/1)",
             "requiere": "Login oficial: kortex-mcp login (usuario, contraseña y código TOTP). Los permisos los decide el servidor con tu sesión",
             "herramientas": [_herramienta(todas[n]) for n in login]},
            _perfil_ampliado(_ampliadas(set(todas), lambda: asyncio.run(server.crear_servidor(True).list_tools()))),
            _perfil_administracion(_administracion(set(todas), lambda: asyncio.run(server.crear_servidor(True).list_tools()))),
        ],
    }


def _perfil_ampliado(herramientas: list[dict]) -> dict:
    return {"id": "conocimiento_ampliado", "nombre": "Conocimiento, KQE, calidad e impacto (apagado por defecto)",
            "requiere": ("Login oficial y el interruptor KORTEX_FEATURE_MCP_<X> de cada herramienta (variable de entorno o «funciones» "
                         "de la configuración). Todo es de solo lectura. Lo que depende de "
                         "SEE, CEE o las decisiones de KQE responde «no disponible» hasta que el servidor lo ofrezca"),
            "herramientas": herramientas}


class _SinServicio:
    """Cliente de servicio que no se puede usar: si una herramienta lo toca, existe en el servicio oficial."""

    def __getattr__(self, nombre):
        raise RuntimeError("SIN_SERVICIO")


def _relleno(p: dict):
    tipo = p.get("type") or next((x.get("type") for x in p.get("anyOf") or [] if x.get("type") != "null"), "string")
    return {"string": "x", "integer": 1, "number": 1, "boolean": True, "array": [], "object": {}}.get(tipo, "x")


def _linea_instalada() -> dict:
    os.environ["KORTEX_MCP_SIN_ACTUALIZAR"] = "1"
    sys.path.insert(0, str(RAIZ / "continuidad" / "mcp"))
    from kortex_mcp import servidor

    srv = servidor.crear("consulta", fabrica=_SinServicio)
    herramientas = asyncio.run(srv.list_tools())
    prompts = asyncio.run(srv.list_prompts())
    oficiales = []
    lista = []
    for t in herramientas:
        esquema = getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {}
        args = {n: _relleno(p) for n, p in (esquema.get("properties") or {}).items()}
        try:
            with contextlib.redirect_stderr(io.StringIO()):         # las trazas de _seguro (esperadas: sin servicio) no interesan
                r = asyncio.run(srv.call_tool(t.name, args))
            contenido = r.content if hasattr(r, "content") else r[0]
            texto = "".join(getattr(c, "text", "") for c in contenido)
        except Exception as e:  # noqa: BLE001 — la herramienta usa el servicio (o la sesión): existe en el oficial
            texto = str(e)
        disponible = not texto.startswith(servidor.NO_DISPONIBLE)
        (lista if t.name in _NOMBRES_20261209 else oficiales).append(_herramienta(t, disponible_en_servicio_oficial=disponible))
    ampliadas = _ampliadas({t.name for t in herramientas}, lambda: asyncio.run(servidor.crear("consulta", fabrica=_SinServicio).list_tools()))
    return {
        "id": "kortex-linea-instalada",
        "nombre": "MCP «kortex» instalado por los equipos (desde la versión puente)",
        "version": "posterior a 20261209.1344-8448f37b92af (esquema AAAAMMDD.HHMM-commit12)",
        "perfiles": [
            {"id": "consulta", "nombre": "Consulta (nombres y parámetros de siempre)",
             "requiere": "Login oficial: kortex.py login (usuario, contraseña y código TOTP). Los permisos los decide el servidor",
             "herramientas": lista,
             "prompts": [{"nombre": p.name, "descripcion": _descripcion(p.description),
                          "parametros": [{"nombre": a.name, "obligatorio": bool(a.required)} for a in (p.arguments or [])]}
                         for p in prompts]},
            {"id": "oficiales", "nombre": "Herramientas del servicio oficial",
             "requiere": "Login oficial (el mismo)", "herramientas": oficiales},
            _perfil_ampliado(ampliadas),
            _perfil_administracion(_administracion({t.name for t in herramientas}, lambda: asyncio.run(servidor.crear("consulta", fabrica=_SinServicio).list_tools()))),
        ],
    }


# Las 14 del perfil consulta de la 20261209 (la prueba tests/continuidad comprueba nombres y parámetros contra el literal)
_NOMBRES_20261209 = ("quien_soy", "actualizar_mcp", "equipos_y_carpetas", "documentos", "consultar", "valorar_respuesta", "leer_documento",
                     "preguntar_chat_web", "descargar_original", "revisar_ficha", "bloque_revision", "evidencia_revision",
                     "guardar_revision", "exportar_revision")


def generar() -> dict:
    with tempfile.TemporaryDirectory(prefix="kortex_herramientas_") as tmp:     # nunca la carpeta .kortex ni la sesión reales
        antes = {k: os.environ.get(k) for k in ("KORTEX_HOME", "USERPROFILE", "HOME")}
        os.environ.update({"KORTEX_HOME": str(Path(tmp) / ".kortex"), "USERPROFILE": tmp, "HOME": tmp})
        try:
            return _generar()
        finally:
            for k, v in antes.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


def _generar() -> dict:
    return {
        "esquema": ESQUEMA,
        "nota": ("Generado desde el código con tools/herramientas.py; no se edita a mano. En el servicio oficial no hay perfiles de "
                 "permisos en el cliente: la API decide con el token de la persona en cada petición."),
        "interruptores": {
            "nota": ("Cada capacidad nueva entra apagada (C8). Variable de entorno KORTEX_FEATURE_<NOMBRE>=1, o el nombre en la lista "
                     "«funciones» de config.json (cliente oficial) o de la configuración firmada de distribución (línea instalada)."),
            "herramientas": ["KORTEX_FEATURE_" + n for n in _interruptores()],
            "validacion_conceptual": ("KORTEX_EXPERIMENTACION_CONCEPTUAL=0 rechaza laboratorio, el análisis conceptual y la publicación "
                                      "con experimento; en el entorno prod sin la variable también se rechaza"),
            "observabilidad": "KORTEX_FEATURE_MCP_OBSERVABILIDAD escribe un registro C6 local por llamada, sin contenido"},
        "clientes": [_oficial(), _linea_instalada()],
        "no_ofrecido": [{"perfil": "admin",
                         "motivo": "La administración de la base de conocimiento no se ofrece por MCP: se hace en la web oficial."},
                        {"perfil": "ontology_manager_publicacion",
                         "acciones": ["definir KPIs"],
                         "motivo": ("Aprobar, rechazar, publicar, activar y revertir existen en la herramienta ontologia_admin (apagada por "
                                    "defecto, en dos pasos y con la segregación del servidor). Definir KPIs sigue sin ofrecerse (en PROD "
                                    "el catálogo es de solo lectura).")}],
    }


def _interruptores() -> list[str]:
    sys.path.insert(0, str(RAIZ))
    from mcps.kortex_mcp.conocimiento import kb
    return list(kb.INTERRUPTORES)


def texto(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False, indent=1) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--comprobar", action="store_true")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
    nuevo = generar()
    if a.comprobar:
        actual = json.loads(DESTINO.read_text(encoding="utf-8")) if DESTINO.is_file() else None
        if actual != nuevo:
            print("✗ docs/herramientas.json no coincide con el código: python tools/herramientas.py", file=sys.stderr)
            return 1
        print("✓ docs/herramientas.json coincide con el código")
        return 0
    DESTINO.write_bytes(texto(nuevo).encode("utf-8"))
    print(f"✓ {DESTINO.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
