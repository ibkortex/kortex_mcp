# Guía de configuración del MCP de Kortex

Complementa el [manual de instalación](MANUAL_INSTALACION.md). Marcadores que da la web de Kortex (sección MCP) o el equipo de
Kortex para cada entorno:

| Marcador | Qué es |
|---|---|
| `{{URL_WEB}}` | la web oficial de Kortex |
| `{{URL_API}}` | la API oficial del entorno (solo para el paquete `kortex-mcp`, apartado 7) |
| `{{URL_CANAL}}` | el canal de descarga y actualización del MCP |
| `{{REGION}}`, `{{POOL_ID}}`, `{{CLIENTE_MCP_LOCAL}}` | región, grupo de usuarios y cliente público `mcp-local` del login (solo para el apartado 7) |

## 1. Qué hay que saber

- **Un solo MCP, `kortex`, y un solo login**: tu cuenta de la web oficial con su aplicación de autenticación (SRP + código TOTP).
- **Los permisos los decide Kortex** con tu sesión en cada petición. El MCP no envía nunca identidad, rol ni ámbitos propios; ves lo
  mismo que verías en la web.
- **Tres versiones distintas**, que se enseñan siempre por separado (`kortex.py estado`, herramienta `quien_soy`):
  - la del **cliente MCP** que tienes instalado (`AAAAMMDD.HHMM-<commit>`);
  - la **release de la plataforma Kortex** con la que habla (la anuncia el servidor);
  - la del **contrato de la API** (`knowledge-api/1`), que es la que decide la compatibilidad.
- **El MCP no escribe conocimiento.** Lo único que registra es tu respuesta a una duda del equipo de Kortex, en dos pasos (vista
  previa y confirmación).
- **La administración de la base de conocimiento no se hace por MCP**, sino en la web oficial.

## 2. Sesión

| Orden (desde la carpeta de instalación) | Qué hace |
|---|---|
| `.\.venv\Scripts\python.exe .\mcp\kortex.py login` | Usuario, contraseña (no se muestra ni se guarda) y código de 6 dígitos |
| `.\.venv\Scripts\python.exe .\mcp\kortex.py estado` | Sesión, configuración y las tres versiones. Nunca imprime tokens |
| `.\.venv\Scripts\python.exe .\mcp\kortex.py logout` | Revoca la sesión en Kortex y la borra del equipo |

- La sesión se renueva sola durante **30 días** desde el login; después, repite el login. No hace falta reiniciar Claude.
- Se guarda cifrada con DPAPI (solo la puede leer tu usuario de Windows) en `%USERPROFILE%\.kortex\<entorno>\sesion.dpapi`. No la
  copies a otro equipo ni la compartas.
- Si tu cuenta aún no tiene la aplicación de autenticación, el login te pide que entres primero en `{{URL_WEB}}`.

## 3. Claude Code

- Registro: `instalar.ps1 -Paso activar` añade la entrada `kortex` (ámbito de usuario) con `http://localhost:8765/mcp` y la cabecera
  `Authorization: Bearer <ficha local>`. La ficha local solo sirve para hablar con tu propio servidor en 127.0.0.1; se guarda
  cifrada en `%USERPROFILE%\.kortex`. Sin la CLI `claude`, el script usa `kortex.py registrar-escritorio`, que solo toca la entrada
  `kortex` de `~/.claude.json` y deja una copia previa (`.claude.json.antes-kortex`).
- Arranque: `mcp\arrancar.ps1` arranca el servidor en segundo plano (y para antes el que hubiera, así que también sirve para
  reiniciarlo). Con `instalar.ps1 -Paso activar -AlIniciarWindows` se crea la tarea «Kortex MCP», que lo arranca al iniciar sesión.
- Comprobación: `kortex.py probar` lista las herramientas y llama a `quien_soy` como lo haría Claude Code.
- Registro de errores: `%USERPROFILE%\.kortex\mcp_kortex.log` (sin secretos).

## 4. Claude Desktop

Entrada `kortex` en `claude_desktop_config.json` (Configuración → Desarrollador → Editar configuración), por stdio:

```json
{
  "mcpServers": {
    "kortex": {
      "command": "<carpeta>\\.venv\\Scripts\\python.exe",
      "args": ["<carpeta>\\mcp\\kortex.py"]
    }
  }
}
```

No lleva variables de entorno ni claves: la configuración del servicio viaja dentro del paquete firmado y la sesión, en
`%USERPROFILE%\.kortex`. Tras cambiar el fichero, cierra Claude Desktop del todo y vuelve a abrirlo.

## 5. Actualizaciones

- El MCP comprueba al arrancar y cada 6 horas si hay una versión nueva en su canal (`{{URL_CANAL}}`). El canal, las claves de firma
  en las que confía y la dirección del servicio van **dentro del paquete firmado**: no se cambian con variables de entorno ni con
  ficheros descargados aparte.
- Una versión solo se ofrece si su manifiesto está firmado por una clave de confianza del paquete, es estrictamente posterior a la
  instalada, su paquete coincide en huella y tamaño, viene del mismo canal y no cambia las dependencias. Si cambiara las
  dependencias, la respuesta dice que requiere reinstalación y no se instala nada.
- Instalar siempre lo decides tú: `actualizar_mcp` enseña el resumen y, si dices que sí, Windows muestra el diálogo «Kortex · instalar
  actualización del MCP». Antes de sustituir nada se hace una copia; si la versión nueva no arranca, se vuelve sola a la anterior.
- `kortex.py volver-atras` restaura la versión anterior a la última actualización.
- Lo descargado y las copias están en `%USERPROFILE%\.kortex\actualizaciones\`.

## 6. Herramientas

La lista oficial, con su descripción y parámetros, está en [`docs/herramientas.json`](herramientas.json): se genera desde el
código, así que es exactamente lo que ofrece cada versión. Resumen del MCP `kortex`:

| Grupo | Herramientas |
|---|---|
| Identidad y versión | `quien_soy`, `actualizar_mcp` |
| Consultar la documentación que puedes leer | `consultar` (respuesta con citas literales; si la documentación no lo respalda, se abstiene), `equipos_y_carpetas`, `documentos`, `leer_documento`, `ver_evidencia`, `evidencia_revision`, `estructura` |
| Dudas del equipo de Kortex a tu equipo | `dudas`, `responder_duda` (dos pasos: vista previa y `confirmar=<código>`) |
| Estado | `estado_documentos`, `estado_cargas` |
| Prompts | `revisar_mi_ficha`, `contrastar_con_mi_contexto` |

Algunas herramientas de versiones anteriores se conservan con su nombre para que nada se rompa, pero el servicio oficial no las
ofrece por MCP (`valorar_respuesta`, `preguntar_chat_web`, `descargar_original`, `revisar_ficha`, `bloque_revision`,
`guardar_revision`, `exportar_revision`): responden `NO_DISPONIBLE_EN_SERVICIO_OFICIAL` con la alternativa (por ejemplo, abrir el
documento en la web o usar `dudas`). No es un error: no hay que reintentar.

## 7. Paquete `kortex-mcp` (Cursor, VS Code y otros clientes)

Además del MCP `kortex`, existe el paquete `kortex-mcp` de este repositorio, con su propia versión (ver
[`CHANGELOG.md`](../CHANGELOG.md)). Sirve para clientes que lanzan servidores con `uvx`:

- **Plano de datos** (`list_collections`, `retrieve`): con una **clave personal** que generas en `{{URL_WEB}}` → Integraciones →
  Servidor MCP. Actúa en tu nombre y ve solo las colecciones a las que tienes acceso. Se muestra una sola vez: cópiala directamente
  a la configuración de tu cliente, no la subas a ningún repositorio y revócala en la misma página si se expone.
- **Conocimiento** (`perfil`, `consultar`, `ver_evidencia`, `estructura`, `dudas`, `responder_duda`, `estado_documentos`,
  `estado_cargas`): con el login oficial (`kortex-mcp login`) y este `%USERPROFILE%\.kortex\config.json`:

  ```json
  {"api_url": "{{URL_API}}", "cognito_region": "{{REGION}}", "cognito_pool_id": "{{POOL_ID}}", "cognito_client_id": "{{CLIENTE_MCP_LOCAL}}"}
  ```

- `estado_sesion` siempre: dice si hay sesión y cómo configurarla.

Ejemplo para VS Code (`.vscode/mcp.json`); en Cursor la clave raíz es `mcpServers` y no lleva `type`:

```json
{
  "inputs": [{"id": "kortex-clave", "type": "promptString", "description": "Clave personal de Kortex", "password": true}],
  "servers": {
    "kortex": {
      "type": "stdio",
      "command": "uvx",
      "args": ["--from", "https://github.com/ibkortex/kortex_mcp/archive/refs/tags/v<versión>.zip", "kortex-mcp"],
      "env": {"KORTEX_API_URL": "{{URL_API}}", "KORTEX_API_KEY": "${input:kortex-clave}"}
    }
  }
}
```

Usa la etiqueta de la versión publicada que indique la web; mientras una etiqueta no exista, ese enlace no funciona.

## 8. Problemas frecuentes

| Síntoma | Qué hacer |
|---|---|
| «No hay sesión» o «la sesión ha caducado» | `kortex.py login` en tu terminal |
| El login dice que entres primero en la web | Entra en `{{URL_WEB}}` y da de alta la aplicación de autenticación |
| Claude Code no ve las herramientas | `mcp\arrancar.ps1`, después `kortex.py probar`, y abre una sesión nueva de Claude Code |
| `instalar.ps1` dice `FALTA_PYTHON` | Instala Python 3.14 o superior y repite el paso |
| `instalar.ps1` dice `FALTA_LOGIN` | Haz `kortex.py login` y repite `-Paso activar` |
| Una actualización «no se acepta» | No instales nada a mano; avisa al equipo de Kortex con el texto exacto del mensaje |
| Una herramienta responde `NO_DISPONIBLE_EN_SERVICIO_OFICIAL` | Es lo esperado: sigue la alternativa que indica |
