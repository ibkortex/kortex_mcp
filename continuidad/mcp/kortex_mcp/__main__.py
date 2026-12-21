"""MCP local de Kortex («kortex»). 21/12/2026 (versión puente): habla con el servicio OFICIAL (knowledge-api/1) y conserva lo que
tienen las instalaciones: el nombre «kortex», el lanzador mcp\\kortex.py, el registro en Claude Desktop (stdio) y en Claude Code
(HTTP 127.0.0.1:8765/mcp con la ficha local) y las rutas en %USERPROFILE%\\.kortex.
   python mcp\\kortex.py                     el MCP por stdio (lo que lanza Claude Desktop); también «serve»
   python mcp\\kortex.py servir              el MCP por HTTP local (lo lanza mcp\\arrancar.ps1)
   python mcp\\kortex.py login               login OFICIAL: usuario, contraseña y código TOTP (pool oficial, cliente mcp-local)
   python mcp\\kortex.py logout              revoca y borra la sesión oficial (y las de la PoC que queden)
   python mcp\\kortex.py estado              sesión, configuración y las tres versiones (cliente MCP, plataforma, contrato)
   python mcp\\kortex.py registro | registrar-escritorio | probar      registro y prueba de Claude Code (HTTP local)
   python mcp\\kortex.py volver-atras        restaura la versión anterior a la última actualización firmada
   --perfil consulta|admin                   se acepta por compatibilidad; contra el servicio oficial siempre es consulta
MFA obligatorio: la contraseña no se guarda; la sesión dura 30 días desde el login y después hay que repetirlo."""
import argparse
import datetime as dt
import getpass
import sys


def _login() -> int:
    from . import distribucion
    from .oficial import sesion
    try:
        dist = distribucion.cargar()
    except distribucion.Invalida as e:
        print(f"✗ Instalación incompleta: {e}")
        return 2
    if sys.platform != "win32":
        print("Aviso: fuera de Windows no hay DPAPI: el MCP no guarda la sesión.")
    print(f"Login del servicio oficial de Kortex ({dist.api_url}). Ten a mano tu aplicación de autenticación.")
    if sesion.sesiones_poc():
        print("Tu sesión anterior (servicio provisional) no vale en el servicio oficial: se invalidará al terminar este login.")
    u = input("Usuario del servicio oficial (correo): ").strip()
    if not u:
        print("Sin usuario: no se hace nada.")
        return 1
    clave = getpass.getpass(f"Contraseña de {u} (no se muestra): ")
    if not clave:
        print("Sin contraseña: no se hace nada.")
        return 1
    try:
        r = sesion.entrar(u, clave, lambda: input(f"Código de 6 dígitos de tu aplicación de autenticación para {u}: ").strip(), dist=dist)
    except sesion.ErrorKortex as e:
        print(f"✗ {e}")
        return 1
    finally:
        del clave
    print(f"✓ {r['usuario']} entra en el servicio oficial · sesión renovable hasta "
          f"{dt.datetime.fromtimestamp(r['renovable_hasta']):%d/%m %H:%M}")
    if r["invalidadas"]:
        print(f"  · invalidadas {r['invalidadas']} sesiones del servicio provisional (revocadas en origen: {r['revocadas']})")
    print("Listo. No hace falta reiniciar Claude: las herramientas usan la sesión nueva en la siguiente llamada.")
    return 0


def _logout() -> int:
    from .oficial import sesion
    r = sesion.cerrar()
    print(("Sesión oficial borrada" + (" y revocada en Cognito." if r["revocada"] else ".")) if r["oficial"] else "No había sesión oficial.")
    if r["invalidadas"]:
        print(f"Invalidadas {r['invalidadas']} sesiones del servicio provisional.")
    return 0


def _registrar_escritorio(puerto=None, fichero=None) -> int:
    """24/11/2026 · Claude Code de escritorio (pestaña Code de la app de Claude) sin la CLI en el PATH: escribe la MISMA entrada que
    `claude mcp add --transport http kortex … --scope user` en ~/.claude.json (mcpServers.kortex), con copia previa, y quita los
    nombres antiguos (kortex-poc, kortex-poc-consulta). Solo toca esas claves."""
    import json
    from pathlib import Path
    from .http_local import PUERTOS, ficha_local
    f = Path(fichero) if fichero else Path.home() / ".claude.json"
    datos = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    if f.exists():                                                   # 27/11/2026 (v2): la copia previa, sin la ficha local de Kortex
        copia = json.loads(json.dumps(datos))
        for n in ("kortex", "kortex-poc", "kortex-poc-consulta", "kortex-consulta"):
            h = ((copia.get("mcpServers") or {}).get(n) or {}).get("headers")
            if isinstance(h, dict) and "Authorization" in h:
                h["Authorization"] = "Bearer <retirada: la ficha local rota al arrancar>"
        f.with_name(f.name + ".antes-kortex").write_text(json.dumps(copia, ensure_ascii=False, indent=2), encoding="utf-8")
    srv = datos.setdefault("mcpServers", {})
    for viejo in ("kortex-poc", "kortex-poc-consulta"):
        srv.pop(viejo, None)
    srv["kortex"] = {"type": "http", "url": f"http://localhost:{puerto or PUERTOS['kortex']}/mcp",
                     "headers": {"Authorization": f"Bearer {ficha_local('kortex')}"}}
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(f)
    print(f"✓ MCP «kortex» registrado para Claude Code en {f} (copia previa: {f.name}.antes-kortex)")
    return 0


def _probar(perfil, puerto=None) -> int:
    """Habla con el servidor local por el protocolo MCP (HTTP + ficha local), como Claude Code: lista las herramientas y llama a
    quien_soy. Sin secretos en la salida."""
    import json

    import requests

    from .http_local import PUERTOS, ficha_local
    url = f"http://127.0.0.1:{puerto or PUERTOS[perfil]}/mcp"
    h = {"Authorization": f"Bearer {ficha_local(perfil)}", "Accept": "application/json, text/event-stream", "Content-Type": "application/json"}

    def rpc(cuerpo, sid=None):
        r = requests.post(url, headers={**h, **({"mcp-session-id": sid} if sid else {})}, json=cuerpo, timeout=120)
        r.encoding = "utf-8"
        r.raise_for_status()
        t = r.text
        if "text/event-stream" in r.headers.get("content-type", ""):
            t = ([x[5:].strip() for x in t.splitlines() if x.startswith("data:")] or [""])[-1]
        return (json.loads(t) if t else None), r.headers.get("mcp-session-id", sid)

    try:
        _, sid = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                      "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "kortex-probar", "version": "1"}}})
        rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
        lista, _ = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, sid)
        yo, _ = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "quien_soy", "arguments": {}}}, sid)
    except requests.RequestException as e:
        print(f"✗ el servidor del perfil {perfil} no responde en {url} ({type(e).__name__}). Arráncalo con mcp\\arrancar.ps1")
        return 2
    res = (yo or {}).get("result") or {}
    texto = "".join(c.get("text", "") for c in res.get("content") or [])
    print(f"✓ {url}: {len((lista or {}).get('result', {}).get('tools') or [])} herramientas")
    print(("✗ " if res.get("isError") else "") + texto)
    return 1 if res.get("isError") else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kortex_mcp", description="MCP local de Kortex (servicio oficial)")
    ap.add_argument("orden", nargs="?", default="serve",
                    choices=["serve", "servir", "login", "logout", "estado", "registro", "registrar-escritorio", "probar", "volver-atras"])
    ap.add_argument("--perfil", choices=["consulta", "admin"], default=None, help="compatibilidad: siempre consulta")
    ap.add_argument("--puerto", type=int, default=None, help="servir: puerto local (8765)")
    ap.add_argument("--relevo", action="store_true", help="servir: reinicio tras aceptar una actualización (conserva la ficha local)")
    a = ap.parse_args(argv)
    if a.orden == "estado":
        from .servidor import estado_texto
        print(estado_texto())
        return 0
    if a.orden == "login":
        return _login()
    if a.orden == "logout":
        return _logout()
    if a.orden == "volver-atras":
        from . import actualizacion
        print(actualizacion.volver_atras())
        return 0
    if a.orden == "servir":                                          # HTTP solo en 127.0.0.1 (la política admite http://localhost*)
        from .http_local import servir
        servir(None, a.puerto, conservar_ficha=a.relevo)
        return 0
    if a.orden == "registro":                                        # la orden para registrarlo en Claude Code (con su ficha local)
        from .http_local import PUERTOS, ficha_local
        print(f'claude mcp add --transport http kortex http://localhost:{a.puerto or PUERTOS["kortex"]}/mcp --scope user '
              f'--header "Authorization: Bearer {ficha_local("kortex")}"')
        return 0
    if a.orden == "registrar-escritorio":
        return _registrar_escritorio(a.puerto)
    if a.orden == "probar":
        return _probar("kortex", a.puerto)
    from .servidor import crear                                      # el SDK solo se carga al servir
    crear("consulta").run(transport="stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
