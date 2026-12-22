# Reinstalar el MCP de Kortex con la clave de PROD

Decisión D-039: **nada se firma con la clave de la PoC**. Los equipos que tienen el MCP instalado de antes (20261209 o una versión
puente de la PoC) **reinstalan** el paquete de PROD, que solo confía en la clave de firma de PROD. Esto no se hace hasta que se publique el
canal de PROD (GO propio del usuario): mientras la web diga «Descarga no disponible todavía», no hay nada que reinstalar.
Estado: **procedimiento preparado; no ejecutado**. La prueba en instalación aislada (B8 de `evidencias\s07\canal_prod_00_COMPROBACIONES.md`)
se hace cuando exista el canal.

## A. Para quien prepara el paquete (equipo Kortex)
1. Con la clave KMS de PROD ya creada (módulo `mcp-canal`) y `continuidad/canales/prod.local.json` completo:
   `python continuidad/tools/verificar_canal.py separacion --prod continuidad/canales/prod.local.json --dev continuidad/canales/dev.local.json --fase oficial`
   → todo «✓». En esta reinstalación el anillo lleva **solo** la clave de PROD (fase oficial: no hay primer salto que firmar con otra clave).
2. `python continuidad/tools/construir_puente.py --canal prod --kid kortex-prod-mcp-1` y `python continuidad/tools/firmar_puente.py --canal prod`
   (sin `--pem-instalada`: no hay que satisfacer a ninguna instalación antigua).
3. **Comprobar que el ZIP solo confía en la clave de PROD**, con las claves que no deben valer (la de la PoC está en `clave_publica_mcp.pem`
   del ZIP 20261209; la de DEV, en `dev.local.json`):
   `python continuidad/tools/verificar_canal.py solo-prod --zip KortexMCP_<versión>.zip --kid kortex-prod-mcp-1 --ajena PoC=<clave_publica_mcp.pem> --ajena DEV=<dev.pem>`
   → una sola clave vigente (la de PROD), ninguna de DEV activa, las ajenas no valen, el ZIP no lleva el ancla de la 20261209 y es una
   instalación completa (`instalar.ps1`, instrucciones, lanzador, dependencias con huellas).
4. Publicación y aviso: los decide S00 con el GO del usuario. La web (sección MCP) enseña la versión, su SHA-256 y el enlace.

## B. Para cada persona (instrucciones de usuario)
Tienes el MCP «kortex» instalado desde antes y vas a **sustituirlo** por el de PROD. Tardas unos 10 minutos. Tu contraseña y los códigos
los escribes tú, en tu terminal; nunca se los des a Claude.

1. **Antes de empezar**: Python 3.14 o superior; tu cuenta de Kortex (la misma de la web de PROD) con su aplicación de autenticación. Si
   nunca has entrado en la web de PROD, entra una vez.
2. **Cierra** Claude Desktop y las sesiones de Claude Code que usen Kortex.
3. **Retira la instalación anterior sin borrarla** (por si hay que volver):
   ```powershell
   & "$env:USERPROFILE\KortexMCP\.venv\Scripts\python.exe" "$env:USERPROFILE\KortexMCP\mcp\kortex.py" logout
   Rename-Item "$env:USERPROFILE\KortexMCP" KortexMCP_anterior
   ```
   (Si la tienes en otra carpeta, usa esa. `logout` revoca la sesión antigua.)
4. **Descarga** `KortexMCP_<versión>.zip` de la sección **MCP** de la web de PROD y **comprueba su huella** con la que muestra la web:
   ```powershell
   Get-FileHash .\KortexMCP_<versión>.zip -Algorithm SHA256
   ```
   Si no coincide, no sigas y avisa al equipo de Kortex.
5. **Descomprime en la misma ruta de antes** (`%USERPROFILE%\KortexMCP`). Así el registro que ya tenías en Claude Desktop / Claude Code
   sigue apuntando al sitio correcto.
6. **Prepara** el entorno (un par de minutos; las dependencias llevan huella):
   ```powershell
   cd "$env:USERPROFILE\KortexMCP"
   powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1 -Paso preparar
   ```
7. **Login** en tu terminal (usuario, contraseña y código de 6 dígitos):
   ```powershell
   & .\.venv\Scripts\python.exe .\mcp\kortex.py login
   ```
8. **Activa**: con Claude Code, `powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1 -Paso activar` (añade
   `-AlIniciarWindows` si quieres que arranque con Windows). Con Claude Desktop, `& .\.venv\Scripts\python.exe .\mcp\kortex.py registrar-escritorio`
   y reinicia la aplicación.
9. **Comprueba que el cliente solo confía en la clave de PROD**:
   ```powershell
   & .\.venv\Scripts\python.exe .\mcp\kortex.py estado
   ```
   Debe decir que el servicio es el de **PROD**, que la sesión es tuya y, en «claves», **solo `kortex-prod-mcp-1`**. En Claude, `quien_soy`
   te enseña tus ámbitos y las tres versiones (cliente MCP, plataforma y contrato). Si «claves» enseña otra o varias, para y avisa.
10. **Cuando todo funcione** (por ejemplo, tras una semana) borra `KortexMCP_anterior`.

### Si algo va mal
Cierra Claude, haz `logout` en la carpeta nueva, borra `%USERPROFILE%\KortexMCP` y devuelve la anterior a su nombre:
`Rename-Item "$env:USERPROFILE\KortexMCP_anterior" KortexMCP`. La instalación antigua seguirá como estaba, pero ya no recibe versiones de PROD.
Después, avisa al equipo de Kortex con las últimas líneas de `%USERPROFILE%\.kortex\mcp_kortex.log` (no contienen secretos).

### Qué cambia para ti
Mismo nombre (`kortex`), mismas herramientas y mismos permisos (los decide el servidor con tu sesión). Cambian: el servicio (PROD), la clave que
verifica las actualizaciones (solo la de PROD) y tu sesión (hay que hacer login de nuevo). Las actualizaciones futuras siguen pidiendo tu
confirmación; nada se instala sin ese «Sí».
