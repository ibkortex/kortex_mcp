# Instalar el MCP de Kortex con Claude Code

> **¿Ya tienes el MCP de Kortex instalado?** No lo instales otra vez ni crees otra entrada en Claude: se actualiza solo, con tu
> confirmación, desde su propia carpeta (herramienta `actualizar_mcp`). Ver el manual de instalación de Kortex, «Si ya lo tenías
> instalado».

**Para la persona:** descomprime este ZIP en una carpeta tuya (por ejemplo `%USERPROFILE%\KortexMCP`). Abre la app de Claude de
escritorio, pestaña **Code**, elige esa carpeta como carpeta de trabajo y pégale esto:

> Lee `INSTALAR_CON_CLAUDE_CODE.md` de esta carpeta y sigue las instrucciones para Claude Code para instalarme el MCP de Kortex.

Necesitas tu usuario de la web oficial de Kortex (tu correo; te lo da el equipo de Kortex) y una **aplicación de autenticación** en
el móvil (Microsoft Authenticator, Google Authenticator…): Kortex tiene verificación en dos pasos obligatoria. **Antes de instalar,
entra una vez en la web oficial** con la contraseña temporal que te hayan dado: te pedirá una contraseña nueva y te enseñará un
código QR para dar de alta Kortex en la aplicación. La contraseña y los códigos los escribes tú en tu terminal: nunca se los des a
Claude Code ni los pegues en el chat.

---

## Instrucciones para Claude Code

Eres Claude Code (normalmente en la app de Claude de escritorio, pestaña Code) instalando en este equipo Windows el MCP local de
Kortex. Es **un único MCP, `kortex`**, con **un único login** (el usuario de la web oficial de Kortex). Los permisos los decide el
servicio de Kortex con la sesión de la persona: el MCP nunca envía identidad, rol ni ámbitos propios.
Sigue estos pasos en orden y no improvises otros. Ejecuta los scripts desde la carpeta donde está este fichero (la raíz del ZIP).

**Reglas**
- **Nunca pidas, leas ni escribas contraseñas ni códigos de verificación.** El login lo hace la persona en su propia terminal. No
  leas ni muestres el contenido de `%USERPROFILE%\.kortex\` (sesión cifrada, fichas locales).
- No edites `~/.claude.json` ni ficheros de configuración a mano: el registro lo hace el script (con `claude mcp add` si está la
  CLI; si no, `kortex.py registrar-escritorio`, que solo toca la entrada `kortex` y guarda una copia previa).
- No instales nada más que lo que hace `instalar.ps1`. Si algo falla, explica el error a la persona y para.
- El MCP se sirve por HTTP **solo en 127.0.0.1** (`http://localhost:8765/mcp`, con una ficha local). No intentes registrarlo por
  stdio en Claude Code.

**Paso 1 · Preparar** (entorno de Python y dependencias fijadas por huella; tarda uno o dos minutos):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1 -Paso preparar
```

Si sale `FALTA_PYTHON`, dile a la persona que instale **Python 3.14 o superior** desde el Portal de empresa o python.org (marcando
«Add python.exe to PATH») y que te avise. Si falla `pip`, suele ser el proxy o la red: díselo tal cual.

**Paso 2 · Login (lo hace la persona).** Primero confirma que ya ha entrado una vez en la web oficial y ha dado de alta la
aplicación de autenticación (si no, el login responde que entre primero en la web). El paso 1 imprime la orden exacta. Pídele que
abra **una ventana de PowerShell aparte** (no en este chat), que la pegue y que escriba su usuario, su contraseña y el código de 6
dígitos que le muestre la aplicación. Espera a que te diga que ha salido «✓ … entra en el servicio oficial».

**Paso 3 · Activar** (arranca el servidor local, lo registra en Claude Code y lo prueba):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1 -Paso activar
```

Pregunta antes si quiere que arranque solo al iniciar Windows; si dice que sí, añade `-AlIniciarWindows`. Si no, tendrá que lanzar
`mcp\arrancar.ps1` después de cada reinicio.

Resultado esperado: «✓ http://127.0.0.1:8765/mcp: N herramientas», seguido de `quien_soy` con su usuario, sus ámbitos y las tres
versiones (cliente MCP, plataforma Kortex y contrato), y «LISTO». Errores:
- `FALTA_LOGIN`: el paso 2 no se hizo o no terminó bien; que lo repita.
- Otro error: muéstrale las últimas líneas de `%USERPROFILE%\.kortex\mcp_kortex.log` (no contienen secretos).

**Paso 4 · Cierre.** Dile que abra una **sesión nueva** de Claude Code (en esta no aparecerán las herramientas) y que pruebe, por
ejemplo: «Con kortex, ¿qué documentos tengo y de qué tratan?». Explícale en dos líneas:
- `consultar` responde con citas literales de la documentación que puede leer; si la documentación no lo respalda, se abstiene;
- la sesión se renueva sola durante 30 días desde el login: cuando caduque, la herramienta lo dirá; que repita el paso 2 en su
  terminal con un código nuevo (no hace falta reiniciar el servidor).

## Si no eres Claude Code (Kiro o VS Code)

Haz los pasos 1 y 2 igual. **No** ejecutes el paso 3 (`-Paso activar` registra el MCP en Claude Code). En su lugar, registra el MCP
por stdio en tu propia configuración de usuario, con las rutas reales de esta carpeta (en JSON, las barras invertidas van dobles), y
solo con la entrada `kortex` (no toques las demás):

- **Kiro**: `%USERPROFILE%\.kiro\settings\mcp.json` →
  `{"mcpServers": {"kortex": {"command": "<carpeta>\\.venv\\Scripts\\python.exe", "args": ["<carpeta>\\mcp\\kortex.py"], "disabled": false}}}`
- **VS Code**: el `mcp.json` de usuario (paleta → «MCP: Open User Configuration») →
  `{"servers": {"kortex": {"type": "stdio", "command": "<carpeta>\\.venv\\Scripts\\python.exe", "args": ["<carpeta>\\mcp\\kortex.py"]}}}`

Si el fichero ya existe, añade la entrada sin borrar el resto y enséñale a la persona el cambio antes de guardarlo. Después, que
reinicie el servidor MCP desde su cliente y pruebe `quien_soy`.

## Desinstalar

```powershell
claude mcp remove kortex --scope user
```

```powershell
schtasks /Delete /TN "Kortex MCP" /F
```

Antes de borrar nada, `& .\.venv\Scripts\python.exe .\mcp\kortex.py logout` (revoca la sesión). Después, borrar esta carpeta y
`%USERPROFILE%\.kortex`.
