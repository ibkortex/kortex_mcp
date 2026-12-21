# MCP local de Kortex («kortex»)

Es el MCP que ya tienes instalado. Desde la versión puente (diciembre de 2026) habla con el **servicio oficial de Kortex**
(contrato `knowledge-api/1`) en lugar del servicio provisional. No hay que reinstalarlo ni tocar la configuración de Claude: se
conservan el nombre `kortex`, el lanzador `mcp\kortex.py`, la entrada de Claude Desktop (stdio) y la de Claude Code
(`http://localhost:8765/mcp` con su ficha local), y tus datos en `%USERPROFILE%\.kortex\`.

## Lo único que cambia para ti: un login nuevo

Tu sesión anterior era del servicio provisional y no vale en el oficial. Cuando una herramienta te lo pida, en **tu** terminal
(PowerShell), con la carpeta de tu instalación:

```powershell
& "<instalación>\.venv\Scripts\python.exe" "<instalación>\mcp\kortex.py" login
```

Pide tu usuario del servicio oficial, la contraseña (no se muestra ni se guarda) y el código de 6 dígitos de tu aplicación de
autenticación. Si tu cuenta aún no tiene la aplicación de autenticación, entra antes una vez en la web oficial de Kortex. Al terminar,
la sesión anterior se invalida (se revoca y se borra solo ese fichero). La sesión dura 30 días; después, repite el login.

## Herramientas

Las 14 de siempre, con los mismos nombres y parámetros, y los 2 prompts (`revisar_mi_ficha`, `contrastar_con_mi_contexto`):

| Herramienta | En el servicio oficial |
|---|---|
| `quien_soy` | Tus ámbitos (contrato:equipo) y tu rol, y por separado la versión de este MCP, la release de la plataforma Kortex y el contrato API |
| `actualizar_mcp` | Igual: actualizaciones firmadas, con tu «Sí» en un diálogo de Windows |
| `consultar` | Respuesta con citas literales de la documentación que puedes leer (o abstención). `colecciones`, `k` y `kb` se aceptan y no se usan |
| `equipos_y_carpetas`, `documentos` | Por ámbito («contrato:equipo»); el servicio oficial no tiene árbol de carpetas |
| `leer_documento`, `evidencia_revision` (con `documento`) | Texto literal por segmentos |
| `valorar_respuesta`, `preguntar_chat_web`, `descargar_original`, `revisar_ficha`, `bloque_revision`, `guardar_revision`, `exportar_revision` | Responden `NO_DISPONIBLE_EN_SERVICIO_OFICIAL` con la alternativa (las fichas pasan a ser «dudas») |

Y las oficiales: `ver_evidencia`, `estructura`, `dudas`, `responder_duda` (dos pasos, con tu confirmación), `estado_documentos` y
`estado_cargas`. Los permisos los decide el servicio oficial con tu login; el MCP nunca envía identidad ni rol propios. Las
herramientas de administración de la versión anterior no se ofrecen: la gestión va por la web oficial.

## Actualizaciones

Llegan firmadas por el canal de Kortex y cada una la aceptas tú (`actualizar_mcp`, diálogo de Windows). Se instalan al siguiente
arranque del MCP, **también en Claude Desktop** (cierra y abre Claude Desktop). Si la versión nueva no arranca, vuelve sola a la
anterior. Para volver atrás a mano: `& "<instalación>\.venv\Scripts\python.exe" "<instalación>\mcp\kortex.py" volver-atras`.

## Otras órdenes

`estado` (sesión, configuración y versiones, sin secretos), `logout`, `servir` (HTTP local, lo lanza `mcp\arrancar.ps1`), `registro`,
`registrar-escritorio` y `probar` (Claude Code por HTTP local).
