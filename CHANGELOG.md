# Historial de versiones

Este repositorio tiene **dos clientes MCP con versiones independientes**, y ninguna de las dos es la release de la plataforma
Kortex (fichero `VERSION`, cabecera `X-Kortex-Release`) ni la del contrato de la API (`knowledge-api/1`):

| Cliente | Esquema de versión | Fuente |
|---|---|---|
| Paquete `kortex-mcp` (`mcps/kortex_mcp`) | semver propio | `mcps/kortex_mcp/version_cliente.py` |
| MCP «kortex» instalado por los equipos (`continuidad/`) | `AAAAMMDD.HHMM-<commit12>` (fecha y hora UTC del commit) | `VERSION.txt` de la instalación |

Las fechas y los commits salen del historial de git (`git log`, `git tag`). «Sin publicar» significa que existe en el repositorio
pero no se ha distribuido a nadie.

## Administración funcional por MCP (rama `admin/mcp-administracion-funcional`, sobre PROD 1.0.0) — afecta a los dos clientes, sin publicar

Dos herramientas NUEVAS, **apagadas por defecto** (con todo apagado las listas son las de R0: `tests/test_compatibilidad_s07.py`), que solo
llaman a rutas que el backend de PROD (`cd9ab2a`) ya tiene. No hay lógica de negocio ni API nuevas: el servidor decide permisos,
segregación de funciones, auditoría y huellas; el interruptor del cliente es una capa más, no la barrera.

| Herramienta | Interruptor (`KORTEX_FEATURE_<X>`) | Acciones |
|---|---|---|
| `ontologia_admin` | `MCP_ADMIN_ONTOLOGIA` | `estado`, `historial`, `aprobar`, `rechazar`, `publicar`, `activar`, `revertir_activacion` |
| `cargas` | `MCP_ADMIN_DOCUMENTOS` | `crear`, `subir`, `cerrar`, `cancelar`, `descartar`, `reintentar`, `reintentar_documento` |

- Toda escritura va en **dos pasos** (previsualización sin escribir → `confirmar=<código>` ligado a esa petición exacta y a ese día) y con
  `Idempotency-Key`. Cerrar o reintentar una carga enseña antes el coste (envía documentos al procesamiento con modelo). Activar enseña las
  versiones actuales y, con ámbito, el impacto `see-impacto/1` (solo lectura) y recuerda que no lanza reanálisis.
- `aprobar`/`rechazar` envían `objetos_vistos` y `huella_version_aprobada` leídos de la ficha de la propuesta (lo mismo que hace la web). Publicar no activa.
- Lo que sigue **sin** ofrecerse: definir KPIs (en PROD el catálogo es de solo lectura). Los tests de `NO_EXPUESTAS` de `publicacion` no cambian: aprobar,
  publicar y activar viven en la herramienta nueva, no en `publicacion`.
- `docs/herramientas.json` (perfil `administracion_funcional`) y `tools/herramientas.py` regenerados. Módulo nuevo `administracion.py`, idéntico en los dos
  clientes (lo comprueba `tests/continuidad/test_kb_puente.py`). Sin dependencias nuevas.
- Validado: 25 pruebas nuevas (`tests/conocimiento/test_administracion.py`) y E2E real contra PROD solo con borradores, ámbito de prueba y negativas
  (`_cierre_e2e/evidencias/admin_mcp/`): el estado activo de PROD quedó idéntico.

## PROD 1.0.0 · etiqueta visible y manual (rama `evo/s07-mcp-prod-1.0.0`, sobre la de D-11) — línea instalada, sin publicar

- `construir_puente.py --etiqueta 1.0.0`: la versión visible viaja en `VERSION.txt` (`etiqueta: 1.0.0`) y en `origen.etiqueta` del
  manifiesto. El antirretroceso **no cambia**: sigue comparando `AAAAMMDD.HHMM-<commit>`. `quien_soy` y `estado` muestran
  «1.0.0 · <fecha> [<versión>]». Sin `--etiqueta`, el formato de siempre.
- `docs/MANUAL_INSTALACION.md`: Kiro y VS Code (stdio), Debian «próximamente», instalación pegando un prompt (descarga del canal y
  comprobación de la huella) y reinstalación desde la PoC (D-039) en lugar de la actualización in situ.
- `INSTALAR_CON_CLAUDE_CODE.md` (viaja en el ZIP): qué hacer si quien instala es Kiro o VS Code.

## D-11 · alcance en `consultar` (rama `evo/s07-alcance-d11`) — afecta a los dos clientes, sin publicar

PROD tiene `KORTEX_FEATURE_ALCANCE_OBLIGATORIO=1` en la función `api` (GO 27/12/2026). Sin este cambio, `POST /knowledge/v1/consulta`
sin `alcance` responde 400 `ALCANCE_REQUERIDO` a quien lee más de un ámbito, y `consultar` falla.

- El cliente envía **siempre** un `alcance` explícito: `{"modo": "AMBITOS", "ambitos": [...]}` si se indican ámbitos y
  `{"modo": "MULTIAMBITO"}` (todos los legibles, declarado) si no. El servidor lo interseca con los permisos del token: nunca amplía.
- `consultar` gana el parámetro opcional `alcance` (lista de «contrato:equipo»). En la línea instalada también vale el equipo, que se
  resuelve con `/me`; un equipo ajeno o ambiguo **no** se consulta (nunca cae a «todos»).
- Validación local con el patrón y el tope del contrato (≤ 50); un ámbito mal formado no toca la red.
- La respuesta enseña el ámbito efectivo, los excluidos y los que están en actualización (CR-2).
- Sin interruptor: el cuerpo nuevo es el del contrato `knowledge-api/1` actual y vale con y sin `ALCANCE_OBLIGATORIO` en un servidor
  que ya trae D-11 (PROD sí). No se ha probado contra un servidor anterior a D-11.

## Programa de evolución (rama `evo/s07-mcp-agentcore`, S07) — afecta a los dos clientes, sin publicar

Todo es **aditivo y entra apagado** (C8). Con todo apagado, las dos listas de herramientas son exactamente las de R0
(`tests/test_compatibilidad_s07.py`). Los módulos `kb.py`, `c6.py` y `ontologia.py` son idénticos en los dos clientes.

| Capacidad | Interruptor (`KORTEX_FEATURE_<X>`; variable de entorno, `funciones` de `config.json` o de la distribución firmada) | Vuelta atrás |
|---|---|---|
| Herramientas `conocimiento` (entidades, afirmaciones, grafo, publicaciones, versiones de documento) y `kqe` (estado, hallazgos, correcciones, ejecuciones) | `MCP_CONOCIMIENTO` | quitar el interruptor: las herramientas desaparecen de la lista |
| `kqe` · `decisiones` (C3, S02: `GET /knowledge/v1/kqe/decisiones`) | `MCP_KQE_DECISIONES` | quitarlo: responde «no activada» sin red |
| Herramienta `calidad` (métricas, diagnóstico, errores, gasto) | `MCP_CALIDAD` | ídem |
| `calidad` · `evaluacion` (CEE, S04; hoy 501) | `MCP_CEE` | ídem |
| Herramienta `see`: `estado` (`GET /kb/v1/see/estado?ambito=`) y `plan` (`GET /kb/v1/see/planes/{plan_id}?ambito=`), SOLO lectura sobre la operativa de SEE de S03 (D-033; `kb-ontologia` o administración y ámbito legible, lo decide el servidor; 404/501 → «No disponible»); importar, activar, publicar y revertir no existen por MCP. Además: `impacto` entre versiones (`GET /kb/v1/ontologia/impacto?ambito=&ref=&cand=`, contrato `see-impacto/1` de S03, solo lectura; 404/501 → «No disponible»), `impacto_propuesta`. Todo es de solo lectura: el reanálisis en dos pasos (POST, hoy 501) se retiró por decisión de S00/S03 («sin escritura por MCP») | `MCP_SEE` | ídem |
| Registro C6 `kortex-obs/1` por llamada (conocimiento recuperado y respuestas de Kortex; sin contenido) en `~/.kortex/observabilidad/mcp-c6.jsonl` | `MCP_OBSERVABILIDAD` | quitarlo: deja de escribir (el fichero se puede borrar) |

- **Validación conceptual solo en DEV** («Laboratorio» pasa a llamarse así en textos y descripciones; la herramienta sigue siendo
  `laboratorio`, sin alias). Con `KORTEX_EXPERIMENTACION_CONCEPTUAL=0`, en el entorno `prod` sin la variable, o si
  `GET /kb/v1/ontologia/validacion-conceptual` (S06) dice que está apagada, las acciones que crean o lanzan experimentación
  (`crear_conjunto`, `anadir_documentos`, `retirar_documentos`, `definir_esperados`, `incorporar_esperados`, `proponer_esperados_ia`,
  `revisar_esperados`, `crear_experimento`, `ejecutar`, `repetir`) responden `EXPERIMENTACION_DESACTIVADA` sin escribir nada. Siguen
  disponibles, como en el servidor: lo ya registrado, los KPIs, cancelar y limpiar, la biblioteca, las propuestas y el análisis
  conceptual. El servidor lo bloquea además en su API, colas y permisos; si la consulta de estado falla, el cliente no bloquea.
- `MCP_EVALUACION_CONSULTAS`: `consultar` envía la cabecera `X-Kortex-Canal: MCP` (solo el nombre del canal) para que el servidor
  atribuya la consulta al canal al decidir la muestra de evaluación (S04). El MCP no envía texto de evaluación: el servidor ya tiene
  pregunta, pasajes y respuesta.
- Calidad (C6): el MCP distingue el conocimiento recuperado (etapa `RECUPERACION`) de la respuesta generada por Kortex (`RESPUESTA_MCP`);
  la respuesta que redacta un asistente externo con datos de Kortex no es observable y no se registra ni se evalúa.
- Línea instalada: `distribucion.json` admite `funciones` (opcional) dentro del paquete firmado; sin ellas nada cambia.
- Canal oficial de PROD (preparado, no publicado): `docs/CANAL_PROD.md`, `continuidad/canales/prod.ejemplo.json` y
  `continuidad/tools/verificar_canal.py` (separación DEV/PROD y verificación del canal en vivo).
- La versión del paquete (`version_cliente.py`) no se cambia aquí: la fija quien publique.

## Paquete `kortex-mcp`

### Sin publicar (rama `feature/wu-mcp`)

- Lista oficial de herramientas por cliente y perfil en `docs/herramientas.json`, generada desde el código
  (`tools/herramientas.py`; una prueba falla si el fichero y el código no coinciden).
- Manual de instalación (`docs/MANUAL_INSTALACION.md`) y guía de configuración (`docs/GUIA_CONFIGURACION.md`) en español para el
  entorno oficial, con marcadores (`{{URL_CANAL}}`, `{{URL_WEB}}`, `{{URL_API}}`) en lugar de direcciones.
- Este historial.
- Ontology Manager por MCP (rama `feature/wu-mcp-om`): cinco herramientas agrupadas con login oficial, `catalogos`, `biblioteca`,
  `propuestas`, `laboratorio` y `publicacion`, sobre las rutas `/kb/v1/ontologia/*` y `/knowledge/v1/documentos/*` del contrato
  `knowledge-api/1` con el token de la persona (sin lógica de permisos en el cliente). Trabajos largos asíncronos con consulta y
  cancelación; estimación previa y `limite_usd` obligatorios; decisiones en dos pasos; respuestas paginadas y recortadas;
  exportación e importación con ficheros locales. Publicar y activar no se exponen (`publicacion` solo prepara la propuesta).
  `docs/herramientas.json` incluye las acciones de cada herramienta agrupada y lo no ofrecido. Los errores tipados del servidor
  incluyen su `detalle` acotado (p. ej. la estimación cuando el límite no basta).

### 0.2.0 — 2026-12-21 (`a373f2e`, integrado en `develop` por el PR #1)

> No existe todavía la etiqueta `v0.2.0`: los ejemplos de instalación que la citan solo funcionarán cuando se cree.

- Herramientas de conocimiento sobre `knowledge-api/1`: `perfil`, `consultar`, `ver_evidencia`, `estructura`, `dudas`,
  `responder_duda` (en dos pasos, con código de confirmación y clave de idempotencia), `estado_documentos`, `estado_cargas`; y
  `estado_sesion` siempre (`9f06054`, `cc72a56`).
- Login oficial: SRP + TOTP con el cliente público `mcp-local`, sesión cifrada con DPAPI y fallo cerrado fuera de Windows; órdenes
  `kortex-mcp login | logout | estado` y transporte HTTP local (`2d39ea5`, `cc72a56`).
- Contrato y verificación del manifiesto de actualización firmado (ECDSA P-256), sin instalación automática: solo informa
  (`37636b8`). La clave pública incluida es un marcador: mientras lo sea, no se ofrece ninguna actualización.
- Tres versiones por separado: cliente MCP (0.2.0), release de la plataforma (1.0.0) y contrato (`2535458`, `3029cb3`, `2f5e380`).
- Barrido de secretos e identificadores reales para el repositorio público, también sobre el historial a subir (`c458944`,
  `be892d3`).
- Documentación de custodia de la clave de firma, canal, rotación y compromiso, solo con marcadores (`926a914`).
- Dependencias: `pycognito` (login) y `cryptography` (firma) (`0b494e2`).

### 0.1.0 (metadatos) · etiqueta `v0.0.4` — 2026-10-23 (`5a06f54`)

> La etiqueta `v.0.0.4` (con un punto de más) apunta al mismo commit; es un error de nombre, no otra versión.

- Instalación con `uvx` desde la etiqueta del repositorio y ejecutable `kortex-mcp`.
- Claves personales generadas en la web (Integraciones → Servidor MCP), que actúan en nombre de quien las crea.
- `User-Agent` con la versión del paquete y URL por defecto `http://localhost:8080`.
- Skill de Kortex para el plano de datos (`skills/kortex-skill/`).

### Etiqueta `v0.0.3` — 2026-08-08 (`c01f4ef`)

- La configuración (`KORTEX_API_URL`, `KORTEX_API_KEY`) se lee en cada llamada, no al importar el módulo.

### Etiqueta `v0.0.2` — 2026-08-07 (`79fb1b9`)

- `uv.lock` y `.gitignore`.

### Etiqueta `v0.0.1` — 2026-08-07 (`afb0d8e`)

- Primera versión: servidor MCP con `list_collections` y `retrieve` sobre el plano de datos, con clave de API.

## MCP «kortex» instalado por los equipos (`continuidad/`)

### Versión puente — sin construir ni publicar

Evoluciona la línea instalada hacia el servicio oficial sin reinstalar (commits `1aaa400`, `8d4d188`, `5071231`, `c8f28c1`,
`1661809`, `b53c0d0`, `c32d3de`; ver `continuidad/README.md`):

- Servicio oficial `knowledge-api/1` y login oficial (SRP + TOTP, cliente `mcp-local`); las sesiones anteriores se reconocen, nunca
  se envían al servicio oficial y se invalidan al hacer el login oficial.
- Las 14 herramientas y los 2 prompts de siempre con los mismos nombres y parámetros, más las del servicio oficial; las que no
  tienen equivalente responden `NO_DISPONIBLE_EN_SERVICIO_OFICIAL` con la alternativa. El perfil de administración no se ofrece.
- Actualizaciones firmadas con anillo de claves por `kid` y canal dentro de la configuración firmada del paquete; se aplican también
  en stdio; prueba de arranque y vuelta atrás automática; `volver-atras` manual.
- Construcción reproducible y prueba de extremo a extremo local con servicio simulado.
- En esta rama: construcción y firma por canal (`continuidad/tools/construir_puente.py --canal`, `firmar_puente.py`), instalación
  de prueba aislada (`continuidad/pruebas/instalacion_aislada.py`), y `instalar.ps1` / `mcp/arrancar.ps1` reconocen el login
  oficial (antes solo el de versiones anteriores, lo que impedía activar una instalación nueva).
- Ontology Manager (rama `feature/wu-mcp-om`): las mismas cinco herramientas agrupadas que el paquete `kortex-mcp`, con el mismo
  módulo (`oficial/ontologia.py`, idéntico al del paquete; una prueba lo comprueba) sobre la base `kb_prefijo` de la configuración
  firmada. No cambia el mecanismo de actualización ni el canal.

### 20261209.1344-8448f37b92af — última versión distribuida

Importada tal cual en `9974bd0` (con los valores del entorno sustituidos por marcadores; huellas en `continuidad/ORIGEN.md`). Es la
versión que tienen instalada los equipos y la que recibirá la versión puente por su canal firmado.
