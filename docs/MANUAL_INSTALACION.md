# Manual de instalación del MCP de Kortex

Este manual explica cómo instalar el MCP de Kortex («kortex», versión 1.0.0 en PROD) en un equipo Windows para usarlo desde
**Claude Code**, **Claude Desktop**, **Kiro** o **VS Code**, y qué hacer si ya lo tenías instalado. Debian (Linux): próximamente. La configuración detallada está en la
[guía de configuración](GUIA_CONFIGURACION.md).

Las direcciones dependen del entorno y las da la web de Kortex (sección MCP) o el equipo de Kortex. En este documento aparecen como
marcadores:

| Marcador | Qué es |
|---|---|
| `{{URL_WEB}}` | la web oficial de Kortex |
| `{{URL_CANAL}}` | el canal de descarga del MCP (donde están `manifest.json` y el paquete `KortexMCP_<versión>.zip`) |

## 1. Antes de empezar

- **Windows 10 u 11.** La sesión se guarda cifrada con DPAPI, que solo existe en Windows; en otros sistemas el login no se completa.
- **Python 3.14 o superior** (Portal de empresa o python.org, marcando «Add python.exe to PATH»). Las versiones anteriores no se
  admiten.
- **Tu cuenta de Kortex** (tu correo) y una **aplicación de autenticación** en el móvil (Microsoft Authenticator, Google
  Authenticator…). La verificación en dos pasos es obligatoria.
- **Entra una vez en `{{URL_WEB}}`** antes de instalar: con la contraseña temporal te pedirá una nueva y te enseñará un código QR para
  dar de alta Kortex en la aplicación de autenticación. Sin ese paso, el login del MCP te pedirá que entres primero en la web.
- **Claude Code** (CLI o la pestaña Code de la app de Claude de escritorio) o **Claude Desktop**.

Tu contraseña y los códigos de 6 dígitos los escribes tú, en tu terminal. No se los des nunca a Claude ni los pegues en un chat.

## 2. Descargar y comprobar el paquete

1. En `{{URL_WEB}}`, sección **MCP**, aparece la versión vigente con su huella SHA-256 y el enlace de descarga. Si la web dice
   «Descarga no disponible todavía», el canal de este entorno aún no está publicado: no instales desde otro sitio.
2. Descarga `KortexMCP_<versión>.zip` desde el enlace de la web (está en `{{URL_CANAL}}`).
3. Comprueba la huella antes de descomprimir; tiene que coincidir con la que muestra la web:

   ```powershell
   Get-FileHash .\KortexMCP_<versión>.zip -Algorithm SHA256
   ```

4. Descomprime el ZIP en una carpeta tuya, por ejemplo `%USERPROFILE%\KortexMCP`. Dentro verás `instalar.ps1`, `VERSION.txt` y la
   carpeta `mcp`.

## 3. Instalar para Claude Code (recomendado)

Claude Code usa el MCP por HTTP local (`http://localhost:8765/mcp`, solo en tu equipo y con una ficha local).

**Opción A · Que lo instale Claude Code.** Abre Claude Code con la carpeta del paquete como carpeta de trabajo y pídele:

> Lee `INSTALAR_CON_CLAUDE_CODE.md` de esta carpeta y sigue las instrucciones para Claude Code para instalarme el MCP de Kortex.

Te pedirá que hagas tú el login en una ventana de PowerShell aparte.

**Opción A2 · Sin descargar nada antes.** En Claude Code (o en el chat de agente de Kiro), con cualquier carpeta de trabajo, pega el
texto de instalación que da la web de Kortex (sección MCP, «Instalar con un prompt»). Es este, con la dirección del canal de tu
entorno:

> Instálame el MCP de Kortex en este equipo Windows. 1) Descarga `{{URL_CANAL}}/manifest.json` y toma de él `url` y `sha256`.
> 2) Descarga el ZIP de esa `url` a `%USERPROFILE%\Downloads` y comprueba con `Get-FileHash -Algorithm SHA256` que la huella es
> exactamente `sha256`; si no coincide, para y avísame. 3) Descomprímelo en `%USERPROFILE%` (crea `%USERPROFILE%\KortexMCP`).
> 4) Lee `%USERPROFILE%\KortexMCP\INSTALAR_CON_CLAUDE_CODE.md` y sigue sus instrucciones para tu cliente. No me pidas la contraseña
> ni los códigos: el login lo hago yo en mi terminal.

**Opción B · A mano**, desde la carpeta del paquete en PowerShell:

1. Preparar el entorno de Python y las dependencias (fijadas por huella):

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1 -Paso preparar
   ```

2. Login (usuario, contraseña y código de 6 dígitos):

   ```powershell
   & .\.venv\Scripts\python.exe .\mcp\kortex.py login
   ```

   Resultado esperado: «✓ <tu usuario> entra en el servicio oficial».

3. Activar: arranca el servidor local, lo registra en Claude Code como `kortex` y lo prueba. Con `-AlIniciarWindows` arranca solo
   al iniciar sesión en Windows (si no, lanza `mcp\arrancar.ps1` después de cada reinicio):

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1 -Paso activar -AlIniciarWindows
   ```

4. Abre una **sesión nueva** de Claude Code y prueba: «Con kortex, ¿qué documentos tengo y de qué tratan?».

## 4. Instalar para Claude Desktop

Claude Desktop lanza el MCP por stdio.

1. Haz los pasos 1 y 2 de la opción B (preparar y login).
2. En Claude Desktop: **Configuración → Desarrollador → Editar configuración** (`claude_desktop_config.json`) y añade la entrada
   `kortex` (con la ruta real de tu carpeta; en JSON las barras invertidas van dobles):

   ```json
   {
     "mcpServers": {
       "kortex": {
         "command": "C:\\Users\\<tu usuario>\\KortexMCP\\.venv\\Scripts\\python.exe",
         "args": ["C:\\Users\\<tu usuario>\\KortexMCP\\mcp\\kortex.py"]
       }
     }
   }
   ```

3. Cierra Claude Desktop del todo (también desde el icono de la bandeja) y vuelve a abrirlo. Las herramientas de Kortex aparecen en
   el selector de herramientas.

## 4b. Instalar para Kiro

Kiro lanza el MCP por stdio, igual que Claude Desktop.

1. Haz los pasos 1 y 2 de la opción B (preparar y login).
2. Abre (o crea) `%USERPROFILE%\.kiro\settings\mcp.json` —en Kiro: panel **MCP Servers → Open MCP Config (User)**— y añade:

   ```json
   {
     "mcpServers": {
       "kortex": {
         "command": "C:\\Users\\<tu usuario>\\KortexMCP\\.venv\\Scripts\\python.exe",
         "args": ["C:\\Users\\<tu usuario>\\KortexMCP\\mcp\\kortex.py"],
         "disabled": false
       }
     }
   }
   ```

3. Kiro reconecta solo al guardar; si no, **Retry** en el panel MCP Servers.

## 4c. Instalar para VS Code (GitHub Copilot, modo agente)

1. Haz los pasos 1 y 2 de la opción B (preparar y login).
2. Paleta de comandos → **MCP: Open User Configuration** (`mcp.json`) y añade:

   ```json
   {
     "servers": {
       "kortex": {
         "type": "stdio",
         "command": "C:\\Users\\<tu usuario>\\KortexMCP\\.venv\\Scripts\\python.exe",
         "args": ["C:\\Users\\<tu usuario>\\KortexMCP\\mcp\\kortex.py"]
       }
     }
   }
   ```

3. Arráncalo con **Start** sobre la entrada `kortex` y elige sus herramientas en el modo agente de Copilot.

## 4d. Debian (Linux): próximamente

El MCP guarda la sesión cifrada con DPAPI, que solo existe en Windows. La versión para Debian (sesión cifrada con el llavero del
sistema) está prevista; hasta entonces no lo instales en Linux.

## 5. Comprobar la instalación

```powershell
& .\.venv\Scripts\python.exe .\mcp\kortex.py estado
```

Muestra la sesión y, en líneas separadas, las tres versiones: la del **cliente MCP** (`1.0.0 · <fecha> [AAAAMMDD.HHMM-<commit>]`),
la de la
**plataforma Kortex** y la del **contrato** (`knowledge-api/1`). En Claude, la herramienta `quien_soy` enseña lo mismo con tus
ámbitos. Con Claude Code, `kortex.py probar` comprueba además que el servidor local responde.

## 6. Si ya lo tenías instalado

**La instalación de la PoC no se actualiza a PROD: se reinstala** (decisión D-039). Tu MCP anterior solo confía en la clave de
firma y en el canal de la PoC, y el de PROD solo en la clave de PROD. Sigue `docs/REINSTALACION_PROD.md`; en resumen:

1. `logout` en la instalación anterior y renómbrala (por ejemplo, `KortexMCP_anterior`) para poder volver.
2. Descarga el ZIP de PROD desde `{{URL_WEB}}` (sección MCP), comprueba su SHA-256 y descomprímelo en la misma ruta de antes.
3. Pasos 1 y 2 de la opción B (preparar y login con tu cuenta de PROD y su aplicación de autenticación).
4. Claude Code: `instalar.ps1 -Paso activar`. Claude Desktop, Kiro o VS Code: la entrada `kortex` que ya tenías sigue valiendo si la
   ruta es la misma.
5. `kortex.py estado`: en «claves» debe aparecer **solo** `kortex-prod-mcp-1`.

**Desde la 1.0.0, las versiones nuevas llegan solas**: las respuestas avisan, pides «actualiza el MCP de Kortex», `actualizar_mcp`
comprueba firma, huella y dependencias, y nada se instala sin tu «Sí» en el diálogo de Windows. Si algo falla, vuelve sola a la
anterior; también puedes volver tú con `kortex.py volver-atras`.

## 7. Desinstalar

```powershell
& "<carpeta>\.venv\Scripts\python.exe" "<carpeta>\mcp\kortex.py" logout     # revoca la sesión
claude mcp remove kortex --scope user                                         # Claude Code
schtasks /Delete /TN "Kortex MCP" /F                                          # si se creó la tarea de inicio
```

En Claude Desktop, Kiro o VS Code, quita la entrada `kortex` de su configuración (`claude_desktop_config.json`,
`.kiro\settings\mcp.json` o el `mcp.json` de usuario). Después, borra la carpeta del paquete y
`%USERPROFILE%\.kortex`.
