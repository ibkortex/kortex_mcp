# Continuidad del MCP instalado («kortex»)

Decisión del 21/12/2026: **no se crea un MCP nuevo ni se redistribuye**. Se conserva el MCP que tienen instalado los equipos (Redes y
el resto), con su actualización automática firmada, y evoluciona desde la última versión distribuida (`20261209.1344-8448f37b92af`)
hacia el servicio oficial mediante una **versión puente**. Este directorio es esa línea: misma estructura que la carpeta de
instalación (`KortexMCP\`), con el lanzador `mcp\kortex.py` y el paquete `mcp\kortex_mcp\`.

- `ORIGEN.md`: procedencia (commit `kortex-poc-hpum@8448f37`, huella de cada fichero del ZIP distribuido y valores parametrizados).
  `tools/verificar_origen.py` lo reproduce.
- Commits posteriores al literal: la versión puente (ver `git log -- continuidad`).

## Tres versiones, siempre por separado

| Versión | De dónde sale | Ejemplo |
|---|---|---|
| Cliente MCP (esta línea) | `VERSION.txt` de la instalación, `AAAAMMDD.HHMM-<commit12>` (fecha y hora UTC del commit). El antirretroceso compara fecha y hora | `20261209.1344-8448f37b92af` → la puente |
| Plataforma Kortex | Cabecera `X-Kortex-Release` del servicio oficial | `1.0.0` |
| Contrato API | `knowledge-api/1` (decide la compatibilidad) | `knowledge-api/1` |

`quien_soy` y `kortex.py estado` las muestran en líneas distintas. La versión del paquete `kortex-mcp` de `mcps/` (0.2.0) es otro
cliente y no interviene aquí.

## Qué conserva y qué cambia la versión puente

| Aspecto | Puente |
|---|---|
| Registro | Igual: `kortex` en Claude Desktop por stdio (`python mcp\kortex.py`) y en Claude Code por HTTP `http://localhost:8765/mcp` con la ficha local DPAPI `ficha_local_kortex.txt`. No se toca `claude_desktop_config.json` ni `~/.claude.json` |
| Rutas | Igual: `%USERPROFILE%\.kortex\` (sesión oficial en `.kortex\<entorno>\sesion.dpapi`, la misma ruta que el MCP oficial), `actualizaciones\`, registros |
| Dependencias | **Ninguna nueva**: solo lo que ya tiene la `.venv` instalada (`requests`, `pycognito`, `boto3`, `mcp` 2.3.0, `cryptography`); los `requirements*.txt` son idénticos byte a byte a los de la 20261209 (si cambiaran, las instalaciones no la aceptarían solas). Sin `httpx` |
| Endpoints | Del **servicio oficial** (`knowledge-api/1`: `/knowledge/v1`, `/kb/v1`), leídos de `mcp/kortex_mcp/distribucion.json`, que viaja **dentro del paquete firmado**. Nunca en el código, nunca por variables de entorno |
| Login | Pool oficial y cliente público `mcp-local`, SRP + TOTP (`kortex.py login`, en la terminal). La sesión de la PoC se reconoce por su emisor, **nunca se envía** al servicio oficial y, al completar el login oficial, se revoca en su emisor y se borra solo ese fichero |
| Herramientas | Las 14 del perfil consulta y los 2 prompts con los **mismos nombres y parámetros** (comprobado contra el literal), con adaptadores sobre `knowledge-api/1`; donde no hay equivalente, texto estable `NO_DISPONIBLE_EN_SERVICIO_OFICIAL` con la alternativa. Más las oficiales: `ver_evidencia`, `estructura`, `dudas`, `responder_duda`, `estado_documentos`, `estado_cargas` |
| Permisos | Los decide el servidor con el token; el cliente nunca envía identidad, rol, ámbitos ni permisos propios (se rechaza antes de tocar la red) |
| Perfil admin | **No se ofrece** contra el servicio oficial: las herramientas de administración de la KB de la PoC (decisiones, consolidación, KQE, fichas) no tienen equivalente con permisos oficiales por MCP; la gestión va por la web oficial. Sus módulos se retiran del paquete |
| Actualizaciones | Mismo formato de manifiesto (`kortex-mcp-manifest/2`) y mismo canal para el primer salto; desde la puente, anillo de claves por `kid` y canal configurables en la configuración firmada; se aplican **también en stdio** (corrige L1) |
| Recuperación | Respaldo de lo sustituido, prueba de arranque de la versión nueva en un proceso aparte (crea el servidor y comprueba las 14 herramientas y los 2 prompts) y vuelta atrás automática; cerrojo para que dos arranques no apliquen a la vez; `volver-atras` manual |
| Python | `instalar.ps1` (instalaciones nuevas) solo acepta 3.14+. Las `.venv` existentes no cambian (cambiarlas es cambiar dependencias, L5) |

## Confianza de las actualizaciones

- **Primer salto (20261209 → puente)**: las instalaciones solo confían en la clave pública que llevan
  (`clave_publica_mcp.pem`, clave KMS `ECC_NIST_P256` de la PoC) y solo leen el canal fijado en su código. La puente se publica en ese
  canal y se firma con esa clave; su manifiesto lleva además `kid`, que la 20261209 ignora. `tests/continuidad` comprueba con el
  verificador literal de la 20261209, sin cambios, que acepta el manifiesto y el paquete de la puente.
- **Desde la puente**: `distribucion.json` → `anillo`: claves P-256 por `kid` con estado `activa` (firman) o `prevista` (hueco para la
  clave oficial futura, no autoriza nada) y `revocadas` (por `kid` o por huella SPKI). La firma se comprueba primero, con las claves
  vigentes, sin mirar el contenido; después el `kid` firmado debe ser el de la clave que verificó. Nunca se acepta un manifiesto sin
  firma, con una clave fuera del anillo o revocada, ni una versión que no sea estrictamente posterior. El canal (`canal.manifiesto`,
  `canal.paquetes`, mismo host) también sale de la configuración firmada: moverlo al canal oficial es publicar una versión firmada.
- **Rotación a la clave oficial**: (1) publicar, firmada con la clave vigente, una versión con la clave oficial en el anillo como
  `activa` (y el canal oficial si ya existe); (2) cuando la adopción sea suficiente, publicar, firmada con la oficial, una versión que
  pasa la de la PoC a `revocadas`; (3) deshabilitar la clave de la PoC en KMS. Ninguna clave se descarga nunca del canal.

## Parametrización: qué no está en el repositorio

El repositorio es público. Los valores reales van en `continuidad/distribucion.local.json` (no versionado; plantilla:
`distribucion.ejemplo.json`):

- `literal`: los valores del entorno de la PoC que el commit literal sustituyó por marcadores (solo para `verificar_origen.py`).
- `distribucion`: el contenido de `distribucion.json` que viaja en el paquete: servicio oficial (`api_url`, prefijos, contrato,
  `web_url`), login (región, pool, cliente `mcp-local`), canal y anillo (PEM públicas). La construcción se niega si queda algún
  marcador.
- `publicacion`: URL base de los paquetes en el canal, bucket, alias KMS, distribución CloudFront y perfil AWS (solo para generar las
  instrucciones de firma y subida).

## Construir, firmar y publicar (no se ha ejecutado)

```powershell
python continuidad/tools/construir_puente.py --canal <canal> --kid <kid de la clave del canal> [--ref <commit>] [--novedad "…"]
python continuidad/tools/firmar_puente.py --canal <canal> [--version <versión>] [--pem-instalada <clave_publica_mcp.pem>] [--ejecutar]
```

**Por canal** (22/12/2026): cada canal tiene su configuración local no versionada `continuidad/canales/<canal>.local.json` (misma
forma que `distribucion.ejemplo.json`, más `publicacion.region_aws`): servicio, login, canal, anillo y clave KMS **propios**. Un
canal de validación (p. ej. `dev`) lleva en el anillo solo la clave de firma de ese canal, de modo que nada de lo que se construya
para él lo aceptaría una instalación real (que solo confía en la clave de su canal). `firmar_puente.py` sin `--ejecutar` solo
imprime las órdenes; con `--ejecutar` comprueba que la clave KMS de la configuración es exactamente la del `kid` del anillo del
paquete (huella SPKI), firma con `aws kms sign` y verifica con `verificar_firma.py` antes de dejar `manifest.json.sig`. Nunca sube
nada. `--config <fichero>` sigue valiendo sin canal.

Genera en `continuidad/_construccion/<canal>/<versión>/` (no versionado) el ZIP (todo bajo `KortexMCP/`, entradas ordenadas, fecha y permisos
fijos: mismo commit + misma configuración = mismo SHA-256), el `manifest.json` **sin firmar** (≤ 4096 B, límite de KMS Sign RAW),
`construccion.json` y `FIRMAR_Y_PUBLICAR.md` con las órdenes exactas: `aws kms sign --message-type RAW --signing-algorithm
ECDSA_SHA_256` con la clave vigente, `tools/verificar_firma.py` (también contra la `clave_publica_mcp.pem` de una instalación
20261209) y la subida (paquete e historial inmutables, firma, y el manifiesto lo último). Publicar exige: entorno oficial operativo y
validado, autorización expresa, y la E2E en verde con ese mismo commit.

## Prueba de extremo a extremo

```powershell
python continuidad/pruebas/e2e_continuidad.py --zip <KortexMCP_20261209.zip> --informe <fichero.md>
```

Parte del ZIP distribuido (comprueba su huella), crea la `.venv` con Python 3.14 y las dependencias fijadas por huella, sustituye
**solo en esas copias** la clave de confianza por una de prueba, redirige `%USERPROFILE%` a la carpeta de trabajo y pasa el tráfico
HTTPS por un proxy local con CA de prueba (`pruebas/simulador.py`) que simula el canal, Cognito (SRP real + TOTP) y `knowledge-api/1`,
y rechaza cualquier otro host. Recorre: arranque (stdio y HTTP), detección, actualización sin reinstalar (HTTP automática; stdio con la
acción manual de L1), login oficial con invalidación de la sesión de la PoC, uso de las herramientas, y actualizaciones futuras con el
anillo nuevo (y sus rechazos), versión rota con vuelta atrás automática y `volver-atras`. El diálogo de Windows lo pulsa la propia
prueba, como la persona.

## Prueba contra un entorno real, aislada

```powershell
py -3.14 continuidad/pruebas/instalacion_aislada.py preparar --zip <KortexMCP_20261209.zip> --destino <carpeta nueva> --canal-host <host del canal de validación> --pem <clave pública de firma de ese canal>
py -3.14 continuidad/pruebas/instalacion_aislada.py estado|herramientas|actualizar|aplicar|login|llamar|volver-atras|logout --destino <carpeta>
```

Una copia de la 20261209 en su propia carpeta, con su propio `%USERPROFILE%` (sesión, ficha local, actualizaciones y registros no
tocan los de la persona), el canal y la clave de confianza cambiados **solo en la copia**, el servidor HTTP de prueba en el puerto
8775 y sin registrarse en Claude Desktop ni en Claude Code: las herramientas se llaman desde el script por stdio, como Claude
Desktop. Recorre el mismo camino que una instalación real (aviso, `actualizar_mcp` con el diálogo de Windows, acción L1, login
oficial, herramientas) contra el servicio real del canal.

## Limitaciones para una transición automática segura

| Id | Limitación | Evidencia | Salida |
|---|---|---|---|
| L1 | En **stdio** (Claude Desktop, el registro del manual de Redes) la 20261209 descarga y deja aceptada la puente pero **no la aplica nunca**: su `kortex.py` solo aplica con `servir`/`serve`, y en stdio `reiniciar()` no hace nada. No existe otro camino seguro: el código instalado no ejecuta nada del paquete descargado (solo lo verifica y lo guarda), `volver-atras` solo restaura copias y la tarea programada «Kortex MCP» solo existe si se instaló el modo HTTP | E2E paso 3 (tras reiniciar por stdio sigue `20261209`) | **Acción manual mínima, una vez**, sin reinstalar ni tocar Claude Desktop, después de aceptar la actualización: `& "<instalación>\.venv\Scripts\python.exe" "<instalación>\mcp\kortex.py" serve` con la entrada cerrada (`$null \| & …` o `< NUL`): aplica (con todas las comprobaciones y vuelta atrás) y termina. Desde la puente ya no hace falta (aplica en stdio) |
| L2 | Las dependencias no pueden cambiar por el canal firmado | `REQUISITOS` en `actualizacion.py`; `construir_puente.py` lo comprueba | La puente usa solo lo instalado |
| L3 | Canal y clave del primer salto fijados en la 20261209: el CDN y la clave KMS de la cuenta de la PoC | `CDN_HOST` y `clave_publica_mcp.pem` del literal | Publicar la puente **antes** de retirar la infraestructura de la PoC y mantenerla hasta medir la adopción |
| L4 | Las sesiones de la PoC no valen en el pool oficial: cada persona repite el login, con su cuenta oficial y el TOTP dado de alta en la web oficial | E2E paso 4 | Mensaje claro con la orden exacta; altas en el pool oficial antes de publicar |
| L5 | `.venv` existentes en Python 3.13 o anteriores (el `instalar.ps1` de la 20261209 probaba primero 3.13) | `instalar.ps1` del literal | Pasar a 3.14 es cambiar dependencias: reinstalación planificada (el `instalar.ps1` de la puente ya solo admite 3.14+) |
| L6 | Instalaciones v1 (anteriores al 27/11/2026) sin clave de confianza | — | Solo reinstalación |
| L7 | La copia encima no borra ficheros que sobran; `volver-atras` a la 20261209 devuelve su clave, su canal y su login de la PoC | `_aplicar` / `volver_atras` | Aceptable: vuelve a un estado firmado y conocido |
