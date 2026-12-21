# Firma y publicación del MCP de Kortex (`kortex-mcp`)

Estado: **preparación documental**. No se ha generado, publicado ni revocado ninguna clave. Este repositorio es **público**: aquí solo
hay marcadores (`<…>`); los valores reales (cuenta, región, ARN, alias, bucket, URL del canal) viven en la IaC privada del entorno y
en el `config.json` que entrega el equipo de Kortex, nunca en este repositorio.

Contrato técnico de lo que se firma y cómo se verifica: `mcps/kortex_mcp/conocimiento/actualizacion.py`
(`kortex-mcp-manifest/3`, ECDSA P-256 / SHA-256, firma DER en base64 sobre los bytes exactos de `manifest.json`).

## 1. Clave privada: dónde vive

| Aspecto | Valor |
|---|---|
| Tipo | Clave KMS **asimétrica**, `KeySpec = ECC_NIST_P256`, `KeyUsage = SIGN_VERIFY`, algoritmo de firma `ECDSA_SHA_256` |
| Ubicación | Cuenta AWS **del entorno que publica** (`<cuenta-del-entorno>`), región `<region>`, alias `alias/<alias-firma-mcp>` |
| Material | Generado dentro de KMS (`Origin = AWS_KMS`); **no exportable**. Nunca existe fuera de KMS: ni en disco, ni en CI, ni en este repo |
| Creación | Por IaC privada (Terraform del entorno), con `deletion_window_in_days` máximo y protección frente a borrado accidental |
| Política de la clave | Administración: solo el rol de administración de claves de la plataforma (`<rol-admin-claves>`), sin permiso de uso. **`kms:Sign`**: solo el rol de publicación (`<rol-publicacion-mcp>`), con condición `kms:SigningAlgorithm = ECDSA_SHA_256`. **`kms:GetPublicKey`** y **`kms:Verify`**: rol de publicación y rol de verificación/auditoría (`<rol-verificacion>`). Ningún otro principal (ni `kms:*` a la cuenta salvo el mínimo que exige KMS para la administración) |
| Uso | El rol de publicación solo se asume desde el flujo de publicación aprobado (pipeline del repositorio privado de publicación, con aprobación manual) |
| Auditoría | CloudTrail registra cada `Sign`/`GetPublicKey`; alarma sobre `Sign` fuera de una ventana de publicación aprobada y sobre cambios de política o `ScheduleKeyDeletion` |

## 2. Clave pública: cómo se distribuye

- Se obtiene con `aws kms get-public-key --key-id alias/<alias-firma-mcp>` (DER) y se convierte a PEM (`BEGIN PUBLIC KEY`).
- Va **embebida en el paquete** del MCP, identificada por un `kid` estable (p. ej. `mcp-<aaaammdd>`), dentro de
  `mcps/kortex_mcp/conocimiento/`. Hoy `clave_publica_mcp.pub` es un **marcador**: mientras lo sea, el MCP no ofrece ninguna
  actualización (fallo cerrado).
- Diseño objetivo para la rotación (pendiente de implementar en `actualizacion.py`; hoy admite una sola clave sin `kid`):
  - un anillo de claves públicas de confianza `{kid: PEM}` embebido en el paquete, con como mucho la clave **activa** y la
    **siguiente** (pre-distribuida antes de rotar);
  - una **lista de revocados** (`kid` revocados) embebida en el paquete; una clave revocada no verifica nada aunque siga en el anillo;
  - el manifiesto declara el `kid` con el que se firmó (cabecera de la firma o campo `kid` del manifiesto, dentro de lo firmado);
  - el verificador elige la clave por `kid`, rechaza `kid` desconocidos o revocados y no prueba claves «a ver cuál funciona».
- La confianza viaja con el paquete instalado por el canal oficial (etiqueta del repositorio). Nunca se descarga una clave pública
  desde el propio canal de actualizaciones.

## 3. Canal oficial de publicación

Un artefacto firmado + su manifiesto, en **una** de estas dos ubicaciones (decisión del propietario del producto):

| Opción | Detalle |
|---|---|
| A. Bucket privado del entorno | `s3://<bucket-publicacion-mcp>/mcp/<canal>/` servido por https (`<url-canal>`), lectura solo para quien debe instalar; escritura solo para `<rol-publicacion-mcp>`; versionado y bloqueo de objeto en los manifiestos publicados |
| B. GitHub Releases del repositorio **privado** de publicación | `<organizacion>/<repo-privado-publicacion>`, release `vX.Y.Z` con `paquete`, `manifest.json` y `manifest.json.sig` |

Contenido de cada publicación (`${KORTEX_ACTUALIZACION_URL}` apunta a la base del canal y se entrega por `config.json`):

```
${base}/manifest.json         kortex-mcp-manifest/3 (versión, fecha, paquete {url, sha256, tamano}, origen {commit, etiqueta}, novedades)
${base}/manifest.json.sig     firma KMS ECDSA_SHA_256 de los bytes exactos de manifest.json, DER en base64
${base}/<paquete>.whl|.zip    el artefacto, en el MISMO host que el canal (el verificador lo exige)
```

Reglas:
- `kortex_mcp` es público: en este repositorio no figuran URLs internas, cuentas, ARNs ni nombres de bucket reales del canal.
- La versión publicada es la del CLIENTE MCP (`mcps/kortex_mcp/version_cliente.py`, semver propio) y la etiqueta `vX.Y.Z` del
  repositorio debe coincidir con ella y con `origen.etiqueta` del manifiesto. No es la release de la plataforma Kortex (`VERSION`,
  cabecera `X-Kortex-Release`) ni la del contrato (`knowledge-api/1`).
- El MCP no instala nada por sí mismo: `kortex-mcp actualizacion` solo informa de una versión firmada posterior.

## 4. Procedimiento de publicación

| Paso | Quién | Qué |
|---|---|---|
| 1 | Desarrollo | Sube `version_cliente.py`, etiqueta `vX.Y.Z` tras revisión y merge a la rama de release |
| 2 | Pipeline de publicación | Construye el paquete desde la etiqueta (reproducible), calcula `sha256` y `tamano`, compone `manifest.json` |
| 3 | Propietario del producto | Aprueba la publicación (aprobación manual del pipeline) |
| 4 | Pipeline (asume `<rol-publicacion-mcp>`) | `kms:Sign` con `MessageType = RAW`, `ECDSA_SHA_256` sobre los bytes exactos del manifiesto; guarda la firma en base64 |
| 5 | Pipeline | Verifica la firma con la clave pública embebida en el paquete que va a publicar (misma prueba que el cliente) antes de subir |
| 6 | Pipeline | Sube paquete, `manifest.json` y `manifest.json.sig` al canal; registra commit, etiqueta, `kid`, hash y fecha |

## 5. Rotación planificada

1. Crear la clave nueva en KMS por IaC (misma política; `kid` nuevo). Autoriza: propietario de la plataforma.
2. Publicar una release del MCP que **añade** la clave pública nueva al anillo como «siguiente» (firmada todavía con la activa).
3. Esperar a que la adopción de esa release sea suficiente (criterio del propietario del producto).
4. Firmar las publicaciones siguientes con la clave nueva (pasa a activa).
5. Publicar una release que marca el `kid` antiguo como revocado y lo saca del anillo.
6. Deshabilitar la clave antigua en KMS y programar su borrado con la ventana máxima, una vez comprobado que nada la usa
   (CloudTrail sin `Sign`). Autoriza: propietario de la plataforma.

## 6. Compromiso de la clave (o sospecha)

1. **Contener**: deshabilitar inmediatamente la clave en KMS (`DisableKey`) y retirar `kms:Sign` al rol de publicación.
   Autoriza: responsable de seguridad o propietario de la plataforma (cualquiera de los dos, sin esperar).
2. **Retirar** del canal los manifiestos firmados después del instante de compromiso estimado (CloudTrail `Sign`), conservando copia
   forense fuera del canal.
3. **Clave nueva** por IaC con `kid` nuevo.
4. **Release de emergencia** del MCP (distribuida por el canal de instalación por etiqueta, no por el canal de actualización
   comprometido) con el anillo nuevo y el `kid` comprometido en la lista de revocados.
5. **Comunicar** a los usuarios que instalen esa release por la etiqueta oficial e ignoren avisos de actualización previos.
6. **Investigar** con CloudTrail (quién firmó qué y cuándo) y registrar el incidente según el procedimiento de seguridad.
7. Programar el borrado de la clave comprometida cuando la investigación lo permita.

## 7. Prohibiciones

- Ninguna clave privada en este repositorio, en el paquete, en CI ni en disco de desarrolladores.
- Ningún valor real (cuenta, ARN, alias, bucket, dominio, URL del canal) en este repositorio público: solo marcadores.
- Nada de firmar en local «para probar»: las pruebas usan claves efímeras generadas en memoria (`tests/conocimiento/test_actualizacion.py`).
