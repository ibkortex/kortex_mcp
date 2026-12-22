# Manual de instalación del MCP de Kortex

Este manual explica cómo instalar el MCP de Kortex («kortex») en un equipo Windows para usarlo desde **Claude Code** o **Claude
Desktop**, y qué hacer si ya lo tenías instalado. La configuración detallada está en la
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

## 5. Comprobar la instalación

```powershell
& .\.venv\Scripts\python.exe .\mcp\kortex.py estado
```

Muestra la sesión y, en líneas separadas, las tres versiones: la del **cliente MCP** (`AAAAMMDD.HHMM-<commit>`), la de la
**plataforma Kortex** y la del **contrato** (`knowledge-api/1`). En Claude, la herramienta `quien_soy` enseña lo mismo con tus
ámbitos. Con Claude Code, `kortex.py probar` comprueba además que el servidor local responde.

## 6. Si ya lo tenías instalado

**No lo instales otra vez ni crees otra entrada en Claude.** El MCP que ya tienes se actualiza solo desde su carpeta, por su canal
firmado, y conserva su nombre (`kortex`), su registro en Claude y sus rutas.

1. **Aviso.** Cuando hay una versión firmada nueva, las respuestas de Kortex lo indican. Pide a Claude «actualiza el MCP de Kortex»:
   la herramienta `actualizar_mcp` comprueba la firma, la huella y que las dependencias no cambian, te enseña el resumen y, si dices
   que sí, Windows te muestra un diálogo «Kortex · instalar actualización del MCP». Nada se instala sin ese «Sí».
2. **Aplicarla.**
   - Claude Code (HTTP local): el MCP se reinicia solo. Si la siguiente llamada falla por conexión, abre una sesión nueva.
   - Claude Desktop (stdio), **solo la primera vez** que pasas al servicio oficial: tras aceptar, ejecuta una vez en PowerShell
     (aplica la versión aceptada, con todas sus comprobaciones, y termina) y reinicia Claude Desktop:

     ```powershell
     $null | & "<carpeta>\.venv\Scripts\python.exe" "<carpeta>\mcp\kortex.py" serve
     ```

     Las versiones siguientes se aplican solas al arrancar.
3. **Login oficial.** Tu sesión anterior no vale en el servicio oficial: el MCP te lo dirá con la orden exacta. Haz el login con tu
   cuenta oficial (la de `{{URL_WEB}}`, con su aplicación de autenticación):

   ```powershell
   & "<carpeta>\.venv\Scripts\python.exe" "<carpeta>\mcp\kortex.py" login
   ```

   Al terminar, la sesión anterior se revoca y se borra. No hace falta reiniciar Claude.
4. **Si algo va mal**, la actualización vuelve sola a la versión anterior. También puedes volver tú:

   ```powershell
   & "<carpeta>\.venv\Scripts\python.exe" "<carpeta>\mcp\kortex.py" volver-atras
   ```

Las instalaciones cuyo entorno de Python es anterior a 3.14 siguen funcionando con la actualización; pasar a 3.14 requiere una
reinstalación planificada con el equipo de Kortex.

## 7. Desinstalar

```powershell
& "<carpeta>\.venv\Scripts\python.exe" "<carpeta>\mcp\kortex.py" logout     # revoca la sesión
claude mcp remove kortex --scope user                                         # Claude Code
schtasks /Delete /TN "Kortex MCP" /F                                          # si se creó la tarea de inicio
```

En Claude Desktop, quita la entrada `kortex` de `claude_desktop_config.json`. Después, borra la carpeta del paquete y
`%USERPROFILE%\.kortex`.
