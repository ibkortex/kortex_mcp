# Canal oficial de PROD del MCP instalado («kortex»)

Estado: **preparado, no publicado** (22/12/2026). Este repositorio es público: aquí solo hay marcadores. Los valores reales (cuenta,
ARN, bucket, distribución, pool, cliente) viven en la IaC privada y en `continuidad/canales/prod.local.json` (no versionado). **Publicar
el canal lo decide la orquestación del programa (D5 de `PROMOCION_PROD_1.0.0.md`); S07 no sube, no firma y no publica nada.**

## Regla de oro
El canal de DEV (`mcp-dev…`, clave `kortex-dev-mcp-1`) es de validación aislada. El de PROD tiene **su propia** clave KMS, bucket,
distribución, dominio (`mcp.<zona>`), pool y cliente de login. Nada se copia de uno a otro, y la clave de DEV figura como **revocada**
en el anillo de PROD. `continuidad/tools/verificar_canal.py separacion` lo comprueba mecánicamente antes de construir y de firmar.

## Lo que ya existe y se reutiliza (no se construye nada nuevo)
| Pieza | Dónde |
|---|---|
| Recursos del canal (clave KMS `ECC_NIST_P256`, bucket privado versionado, CloudFront con OAC, dominio, política de `kms:Sign` solo para los roles firmantes) | `kortex-iac/modules/mcp-canal` (variable `mcp_canal_enabled`; en PROD está en `false`) |
| Construcción reproducible, firma y comprobación por canal | `continuidad/tools/construir_puente.py --canal`, `firmar_puente.py --canal`, `verificar_firma.py` |
| Verificación de lo que sirve el canal | `continuidad/tools/verificar_canal.py en-vivo` (nuevo, solo GET) |
| Manifiesto `kortex-mcp-manifest/2` con `kid`, anillo de claves y revocadas dentro del paquete firmado | `continuidad/mcp/kortex_mcp/actualizacion.py`, `distribucion.py` |

## Petición de IaC (a S10, a través de S00)
En `kortex-iac` (`environments/prod`), con su propio GO: `mcp_canal_enabled = true`, `mcp_canal_roles_firmantes = [<rol de publicación de
PROD>]` (el único con `kms:Sign`, con `SigningAlgorithm=ECDSA_SHA_256` y `MessageType=RAW`) y la zona/dominio `mcp.<zona>` ya prevista
por el módulo. Salidas que necesito de vuelta: alias y ARN de la clave, bucket, id de la distribución, host del canal y la clave
pública (la del `data.aws_kms_public_key`). Nada de esto se aplica desde aquí.

## Procedimiento (de preparado a publicado; cada paso lo ejecuta quien se indica)
| # | Quién | Paso |
|---|---|---|
| 1 | S10 / S00 | Aplica el módulo `mcp-canal` en PROD (D5). Se obtiene la clave pública PEM con `aws kms get-public-key` |
| 2 | S07 | Rellena `continuidad/canales/prod.local.json` desde `prod.ejemplo.json`: anillo con `kortex-prod-mcp-1` (activa, PEM de PROD) y la clave de DEV revocada por `kid` y huella SPKI |
| 3 | S07 | `python continuidad/tools/verificar_canal.py separacion --prod continuidad/canales/prod.local.json --dev continuidad/canales/dev.local.json --fase oficial` (antes del apply, con `--previa`) → todo «✓» |
| 4 | S07 | `python continuidad/tools/construir_puente.py --canal prod --kid kortex-prod-mcp-1` (reproducible; sin firmar). Luego `verificar_canal.py solo-prod --zip …` (ver `REINSTALACION_PROD.md`) |
| 5 | S07 | `python continuidad/tools/firmar_puente.py --canal prod` imprime las órdenes; con `--ejecutar` firma con la clave KMS cuyo SPKI coincide con el `kid` del anillo (nunca con la de otro canal) y comprueba la firma antes de dejarla |
| 6 | **S00** (decisión D5) | Sube ZIP, `manifest.json` y `manifest.json.sig` al canal de PROD y registra el despliegue en `DESPLIEGUES.json` |
| 7 | S07 | `python continuidad/tools/verificar_canal.py en-vivo --prod continuidad/canales/prod.local.json --instalada <versión instalada>` |
| 8 | S07 + persona de prueba | Reinstalación y actualización real en una instalación aislada (ver abajo) |
| 9 | S00 | Comunica a los equipos la **reinstalación** (`REINSTALACION_PROD.md`); el MCP antiguo no recibe nada de PROD |

### Anillo y reinstalación (D-039)
**Nada se firma con la clave de la PoC.** Las instalaciones de hoy solo confían en la clave de la PoC y en su canal, así que no pueden recibir
el paquete de PROD por actualización: **se reinstalan** con el ZIP de PROD (procedimiento y comprobación en `docs/REINSTALACION_PROD.md`). Por eso
el anillo de PROD lleva desde el principio **solo** la clave de PROD (`--fase oficial`); la clave de DEV figura como revocada. El soporte de
`--fase puente` sigue en el verificador por si alguna vez hiciera falta un primer salto, pero no se usa.

## Qué comprueba cada verificación
**`separacion`** (sin red, sobre la configuración): entorno `prod`; ningún `kid` ni huella SPKI de DEV en el anillo de PROD y la clave de
DEV revocada; canal, API, pool y cliente de login, bucket, alias KMS y distribución CloudFront distintos de DEV; ningún host ni
nombre con marca `dev`/`test`/`pre`; bucket y alias con `prod`; sin marcadores; `distribucion.json` válido.

**`en-vivo`** (solo GET, sin credenciales, sin seguir redirecciones; lo mismo que haría una instalación):
1. `manifest.json` y `manifest.json.sig` responden 200 por https y el manifiesto es JSON.
2. **Firma** válida con una clave vigente del anillo (no revocada) y `kid` coincidente; esquema, versión, commit y fecha válidos.
3. **Origen**: la URL del paquete es https, del mismo host del canal y bajo su prefijo; huella SHA-256 y tamaño = manifiesto.
4. **Actualización**: la versión es estrictamente posterior a la instalada; el ZIP pasa la revisión de una instalación; su
   `distribucion.json` es del mismo entorno, misma API y mismo canal, y no reactiva claves revocadas.

**Autenticación** (paso 8, con una cuenta de PRUEBA de PROD, en la terminal de la persona): `kortex.py login` contra el pool de PROD
con SRP + TOTP; `quien_soy` enseña la release de la plataforma de PROD; y una sesión de DEV no se acepta con la distribución de PROD
(el emisor `iss` del token es el del pool; lo cubre `tests/continuidad/test_canal_prod.py`).

### Actualización real en instalación aislada (paso 8)
`continuidad/pruebas/instalacion_aislada.py preparar --zip <KortexMCP_20261209.zip> --destino <carpeta nueva> --canal-host <host de PROD>
--pem <PEM de la clave de la fase>` y después `actualizar` → resumen → `si` → diálogo de Windows → `aplicar` → `estado`. Debe terminar con
la versión nueva, la prueba de arranque en verde y, sin la confirmación, sin cambios. `volver-atras` debe devolver a la anterior. No se
toca la instalación ni la sesión de nadie: todo va a `<destino>`; al terminar, `logout` y borrar la carpeta.

## Revocación inmediata y vuelta atrás
- **Retirar una versión publicada**: borrar `manifest.json` del canal (o publicar otro posterior); las instalaciones dejan de verla
  (el manifiesto no se cachea: la distribución lo sirve sin caché). Las ya actualizadas vuelven con `volver-atras`.
- **Clave sospechosa**: `DisableKey` en KMS y retirar `kms:Sign` al rol (cualquiera de seguridad o de plataforma, sin esperar); publicar,
  por el canal de instalación, una versión con el `kid` en `revocadas`. Detalle en `docs/FIRMA_Y_PUBLICACION.md` §6.
- **Interruptores**: nada de esta entrega cambia el comportamiento de las instalaciones con todo apagado; las herramientas nuevas y el
  registro C6 se encienden con `funciones` en la distribución firmada (`MCP_CONOCIMIENTO`, `MCP_CALIDAD`, `MCP_SEE`,
  `MCP_KQE_DECISIONES`, `MCP_CEE`, `MCP_OBSERVABILIDAD`) y se apagan quitándolas en la siguiente versión firmada.
- **En PROD** la validación conceptual está apagada (`KORTEX_EXPERIMENTACION_CONCEPTUAL=0`, D-005): el MCP del entorno `prod` rechaza
  laboratorio, análisis conceptual y experimentos aunque el servidor tampoco los sirva.

## Qué no hace nada de esto
No crea recursos de AWS, no firma, no sube, no cambia la configuración del canal de DEV y no toca las instalaciones existentes.
