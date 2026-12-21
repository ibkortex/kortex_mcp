# MCP local de Kortex para Claude Code

**Un único MCP, `kortex`** (desde el 23/11/2026; hasta el 24/11/2026 se llamaba `kortex-poc`) y **un único login** (24/11/2026):

| Login | Quién | Herramientas |
|---|---|---|
| usuario de la **web de ingesta** | cualquier usuario | Consulta: preguntar con la documentación de su equipo (RAG) y, a modo de información, con el conocimiento transversal de la KB. Ve exactamente lo que ese usuario ve en la web. |
| el mismo, si está en el grupo **kb-admin** | solo el equipo Kortex | Todas: lo anterior y la administración de la KB (lectura, decisiones auditables, consolidación, fichas y fuentes). |

La web y la API de la KB usan el mismo pool que la ingesta y solo dejan pasar al grupo kb-admin (al resto, 403).

No guarda nada en el repositorio. El usuario y la sesión van a `%USERPROFILE%\.kortex\`; la sesión, cifrada con DPAPI de Windows
(solo la descifra la misma cuenta de Windows en el mismo equipo). **Desde el 23/11/2026 las dos webs tienen MFA obligatorio
(aplicación de autenticación, TOTP)**: la contraseña ya no se guarda (las versiones anteriores la guardaban cifrada: se borra al
hacer login o al arrancar el servidor). Las descargas (originales, fichas, exportaciones) van a
`%USERPROFILE%\Downloads\kortex\` salvo que se indique otra carpeta.

## Instalación

Para otros usuarios: el ZIP de `tools/empaquetar_mcp.py` con `INSTALAR_CON_CLAUDE_CODE.md` (lo instala su propio Claude Code). En el
repositorio, con el `.venv` del proyecto:

```powershell
.venv\Scripts\python.exe -m pip install -r mcp\requirements.txt
```

La primera vez, cada persona entra en la web (ingesta y, si es del equipo Kortex, la de la KB) con su contraseña temporal: Cognito le
pide una nueva y le enseña un código QR para dar de alta la aplicación de autenticación. Después, el login único del MCP pide el
usuario de la ingesta, su contraseña (no se muestra) y el código de 6 dígitos, y nada más: esa sesión vale para las dos APIs y el
perfil (consulta o admin) sale del grupo del token (24/11/2026). Entra por SRP + reto SOFTWARE_TOKEN_MFA:

```powershell
.venv\Scripts\python.exe mcp\kortex.py login
```

Arranque y registro. La política de Accenture (`allowedMcpServers`) **no deja registrar MCP locales por stdio**, pero sí los que se
sirven en `http://localhost*`. Por eso el MCP se sirve por HTTP **solo en 127.0.0.1:8765** y con una ficha local (sin ella, 401).
`arrancar.ps1` también sirve para reiniciarlo (por ejemplo, tras hacer login como admin):

```powershell
powershell -ExecutionPolicy Bypass -File mcp\arrancar.ps1
```

```powershell
.venv\Scripts\python.exe mcp\kortex.py registro
```

Copia y ejecuta la orden `claude mcp add --transport http kortex …` que imprime (si tenías el antiguo `kortex-poc-consulta`,
quítalo con `claude mcp remove kortex-poc-consulta --scope user`). Para que arranque solo al iniciar sesión en Windows:

```powershell
schtasks /Create /SC ONLOGON /TN "Kortex MCP" /TR "powershell -WindowStyle Hidden -ExecutionPolicy Bypass -File <ruta>\mcp\arrancar.ps1"
```

`mcp\kortex.py` es solo un lanzador: equivale a `python -m kortex_mcp` sin tener que instalar el paquete ni fijar la carpeta de
trabajo. Otras órdenes: `estado` (qué hay guardado, sin secretos), `probar` (habla con el servidor como Claude Code) y
`logout --perfil consulta|admin` (borra credenciales y sesión de ese login).

La sesión se renueva sola con el token de refresco durante 30 días desde el login (cliente propio del MCP, 24/11/2026). Después (o si no se puede renovar) la herramienta
responde «ejecuta py mcp\kortex.py login»: se repite el login con un código nuevo; no hace falta reiniciar el servidor. `estado`
dice hasta cuándo vale cada sesión.

Fuera de Windows no hay DPAPI: la sesión no se guarda en disco y el servidor no puede usarla (con MFA no hay login por variables de
entorno).

## Herramientas

**Consulta** (todos; cuenta de ingesta)

- `quien_soy`, `equipos_y_carpetas`, `documentos`: qué ve el usuario.
- `consultar(pregunta, colecciones?, k?, kb?)`: fragmentos numerados `[n]` de su documentación + conocimiento transversal de la KB
  (entidades, relaciones con cita, pasajes, temas). Sin modelo: no gasta tokens de Bedrock. Lo transversal se parafrasea; no es un
  documento del equipo.
- `leer_documento(doc_id, desde?, max?)`: texto por segmentos, paginado (max 1–200), con la llamada para seguir.
- `preguntar_chat_web(pregunta, historial?, adjuntos?)`: el chat de la web (modo agente). Gasta tokens: es para comparar.
- `descargar_original(doc_id, version?)`.
- Revisión asistida de la ficha del equipo (25/11/2026, ver «Revisión asistida de fichas»): `revisar_ficha`, `bloque_revision`,
  `evidencia_revision`, `guardar_revision`, `exportar_revision`.

**Admin** (además, con login del admin de la KB, campaña `KORTEX`)

- Lectura: `estado_kb`, `buscar_entidades`, `entidad`, `relaciones`, `por_que`, `documento_en_kb`, `ambito`, `contexto` (json o csv),
  `metricas`, `lo_nuevo_desde` + `marcar_revision`, `ficha_html` (el mismo HTML que descarga la web), `historial`.
- Decisiones (siempre auditables, autor = el usuario del login): `validar`, `rechazar`, `corregir_tipo`, `corregir_nombre`, `fusionar`,
  `mantener_separadas`, `decidir_en_bloque` (criterios de la web), `deshacer`, `exportar_decisiones`.
- Consolidación: `consolidaciones`, `abrir_consolidacion`, `consolidacion`, `cerrar_consolidacion`, `propuestas`,
  `explicar_propuesta`, `analizar_consolidacion`, `aplicar_propuestas`, `descartar_propuestas`.
- Fuentes: `fuentes`, `ingesta_pendiente`, `actualizar_desde_ingesta`, `quitar_o_incorporar_documentos`, `estado_reanalisis`,
  `reanalizar`.
- `asistente_web`: el asistente de la web de la KB, para comparar.
- Fichas de revisión: `preparar_afirmaciones_ficha`, `generar_fichas_revision`, `importar_respuestas_ficha`,
  `previsualizar_correcciones_ficha`, `aplicar_correcciones_ficha`, `fichas_revision` (ver abajo).
- Compartición (24/11/2026): `reglas_comparticion` (reglas vigentes y catálogo de niveles 0–4); se fijan con las fichas o con
  `operar_kb` (FIJAR_NIVEL / QUITAR_NIVEL). Aprendizaje: `feedback_kortex` (cada corrección con su estado: en_ficha, incorporada o
  descartada).
- **Acceso completo** (23/11/2026): `operar_kb`, `catalogo_kb`, `buscar_hpum`. Todo lo que se haría tocando la KB en AWS, como
  decisiones auditables (una por operación, mismo lote, autor del login, reversibles con `deshacer`), en dos pasos con la KB servida
  real antes/después: VALIDAR, RECHAZAR, CORREGIR_NOMBRE / TIPO / DESCRIPCION, CREAR_ENTIDAD, CREAR_RELACION, CORREGIR_RELACION
  (tipo, origen o destino; conserva las evidencias), INVERTIR_RELACION, FUSIONAR_ENTIDADES, MANTENER_SEPARADAS, ENLAZAR / QUITAR /
  MAPEAR_A_HPUM, ASIGNAR_AMBITO y AMPLIAR_CATALOGO (tipos nuevos de entidad o de relación). Lo que afirma una persona entra
  **VALIDADO**. API: `POST /api/campanas/{id}/operaciones` y `GET …/catalogo` (kbweb/api/kbweb_operaciones.py). 24/11/2026: también
  FIJAR_NIVEL `{ambito: DOC|COLL|TEAM|AREA|CONTRACT|ENTITY, id, nivel: 0–4, audiencia?, resto?, motivo}` y QUITAR_NIVEL `{ambito, id,
  motivo}`: no son decisiones de la KB; se previsualizan sin invocar a nadie y, al aplicar, la web de la KB las manda a la ingesta
  (`p3_kx_nivel.fijar` / `quitar`, autor = el login; `CONTRATO_NIVELES.md`).

**Dos pasos.** Lo masivo (más de un id o un criterio de bloque), lo destructivo y lo que cuesta dinero no se ejecuta a la primera: la
herramienta previsualiza (con el mismo `/previsualizar` de la web cuando es una decisión) y devuelve un código. La segunda llamada con
`confirmar="<código>"` ejecuta exactamente lo previsualizado. El código vale una vez y caduca a los 15 minutos. Las instrucciones del
servidor piden a Claude que no confirme sin el sí de la persona.

## Fichas de conocimiento (validación funcional de entidades y relaciones)

Circuito: **generar → la persona responde el HTML → importar → previsualizar → aplicar**. Sin modelo (plantillas y datos de la KB).
La unidad es una **entidad con sus relaciones** (entrantes y salientes), no dos inventarios separados.

**Desde el 02/12/2026 la ficha de un equipo es siempre funcional.** La ficha que recibe un equipo la lee una persona de negocio que no conoce la KB
ni qué es una «entidad» o una «relación»: las preguntas las redacta el asistente (con la guía versionada `prompts/ficha_funcional_v1.md`, que
trae el borrador y la respuesta de `preparar_afirmaciones_ficha`, junto con las carpetas del equipo para `consultar`) y se rechaza el texto con
jerga o ids técnicos. La ficha sale con la plantilla funcional («Validación funcional · Redes · N preguntas», títulos de sección en lenguaje del
negocio, lo técnico plegado en «Detalle técnico (solo para el equipo Kortex)»). **Sin afirmaciones redactadas no se emite ficha de equipo**
(`generar_fichas_revision` y `kqe_preparar_fichas(generar=true)` explican el flujo y no escriben nada); la ficha técnica de siempre solo con
`tecnica=True` (equipo Kortex; no se entrega a los equipos). El JSON de respuestas y la importación no cambian.

**Recomendado (24/11/2026): fichas con afirmaciones.** Traducir cada relación a una línea («Contrato es de cliente», «SIC es igual a
Delta, ¿sí o no?») se lee como un robot. Con afirmaciones, la tarjeta dice lo que Kortex entiende como lo contaría una persona («SIC es
la aplicación de Distribución y Delta la de Comercial: en realidad son la misma aplicación») y el revisor confirma o corrige eso. El MCP
no llama a ningún modelo: las afirmaciones las escribe el asistente que lo maneja (Claude Code).

1. `preparar_afirmaciones_ficha(…)`, con **los mismos parámetros de selección** que `generar_fichas_revision`. Deja en la carpeta de
   las fichas un borrador `afirmaciones_<lote>.json`: por cada tarjeta que se generaría, un paquete de contexto pequeño (la entidad con
   su tipo en castellano, ámbitos, equipos, alias y hasta 3 descripciones sin repetir y recortadas; cada elemento a revisar en palabras
   llanas con su id, su estado y si tiene dudas, y en las relaciones la otra entidad con su tipo y una línea de descripción y la cita;
   y hasta 8 líneas de contexto, primero lo ya validado) y `afirmaciones: []` vacío. Lleva un sello HMAC de la selección, de la
   versión de la KB y de los elementos (con su firma): no vale para otra selección ni para otra versión.
2. El asistente escribe en cada tarjeta de 1 a 4 afirmaciones `{"texto", "cubre": [ids], "tipo": "confirma" | "duda"}`: texto de
   como mucho 400 caracteres, con el contexto y sin inventar; todo lo que se revisa cubierto por al menos una; lo dudoso, cubierto por
   una «duda» escrita como pregunta. Lo de contexto sirve para redactar, pero no va en `cubre`.
   **Política KQE (02/12/2026).** A la ficha de un equipo solo llega lo que es suyo según KQE: una duda de negocio, una decisión que necesita
   su autorización o un control de calibración (`POST kqe/fichas/elegibilidad`, igual para todas las vías). Lo respaldado por la
   documentación y lo que KQE corrige o investiga no llega; la respuesta de las herramientas cuenta cuánto queda fuera y por qué. Lo que
   llega es siempre una duda: `"revision": "correcto"` («solo confirmar») se rechaza. Si no se puede comprobar con el servidor, no se
   genera ninguna ficha. Lo que sigue sobre la revisión automática es histórico (fichas anteriores al 02/12/2026).
   **Revisión automática (25/11/2026, segunda pasada).** Para que el negocio responda solo lo necesario, el asistente repasa además
   el *sentido* de cada elemento (dirección de la relación, tipo, duplicados, relaciones repetidas o forzadas):
   - sin evidencia (sin cita literal, deducido sin evidencia, en conflicto): pregunta normal, siempre;
   - cuadra: `"revision": "correcto"` (la IA lo ha comprobado; solo pide confirmarlo);
   - error claro que corrige el equipo Kortex (relación al revés, duplicado evidente, relación repetida): `"revision": "corrige_kortex"`,
     diciendo qué está mal y qué se hará. **Nunca se aprueba lo que cubre**: su «Sí» confirma la corrección y queda POR INTERPRETAR
     («Corrección que propone la IA: …»);
   - sospecha que solo aclara el negocio (relación forzada, tipo dudoso, sigla sin explicar, ¿sigue en uso?): «duda» normal.
   Con muchas tarjetas, el borrador se reparte en partes y se redacta en paralelo (subagentes) con las mismas reglas.
3. `generar_fichas_revision(…mismos filtros…, afirmaciones="<ruta>")` (o el JSON). Comprueba el borrador entero antes de escribir nada
   (formato, sello, selección, versión de la KB, ids de cada tarjeta, textos, tipos y cobertura) y, si falla, devuelve la lista de lo
   que hay que corregir. Cada tarjeta pregunta por sus afirmaciones («¿Es correcto?» Sí / Parcialmente / No / No lo sé, y «No es de
   mi ámbito», con un comentario para decir cómo es); las líneas técnicas pasan a **«Qué se valida por debajo»** (plegado, a la vista,
   cada línea dice a qué afirmación corresponde y admite «Señalar excepción»).
4. **Importar** traduce cada respuesta a lo que cubre la afirmación (registro y sello guardan las afirmaciones):
   - «Sí» aprueba lo que cumple todos los controles; **lo dudoso, solo con el «Sí» de una afirmación «duda»** (la que le plantea la
     duda al revisor; el «Sí» de una «confirma» no basta: es la misma regla que el «Sí» de la tarjeta). Por eso el borrador exige que
     todo lo dudoso esté cubierto por una «duda».
   - «No» o «Parcialmente» en cualquiera de las afirmaciones que lo cubren → **POR INTERPRETAR** con el texto del revisor (como los
     matices de siempre): el asistente lo traduce a operaciones (corregir, rechazar, crear relación…) en `previsualizar_correcciones_ficha`.
     Manda sobre un «Sí» de otra afirmación. Sin comentario, se avisa de que falta el motivo.
   - «No lo sé» / «No es de mi ámbito»: sin cambio. Sin responder: sin revisar.
   - Una excepción marcada en la línea manda sobre las afirmaciones.
5. **Previsualizar** enseña «afirmación → elementos» (qué dijo el revisor y qué le pasa a cada elemento) y, en lo POR INTERPRETAR, la
   afirmación que se preguntó. Aplicar, en dos pasos como siempre.

**Ficha individual y ficha conjunta (26/11/2026).** Cada equipo sube y gestiona su información, y su ficha trata únicamente de lo que
respaldan los documentos que él carga (`equipos=["A"]`), no de todo lo que su gente pueda leer: de cada entidad y relación solo se ven sus
descripciones, citas y documentos (y los que no son de ningún equipo, como el catálogo base). Lo que respaldan documentos de **otro equipo**
además de los suyos no se pregunta en la ficha individual: va en la **ficha conjunta** de los equipos implicados
(`equipos=["A","B"], conjunta=true`), que trae solo lo que respaldan documentos de varios de ellos, con las descripciones y citas de todos,
sin preguntas de compartición (cada equipo decide la de sus documentos en la suya) y con un aviso de que se responde **entre los equipos**,
poniéndose de acuerdo. Los equipos de un mismo contrato o área hablan entre ellos y devuelven una sola ficha; lo individual y lo conjunto
no se mezclan. Si aun así un mismo elemento recibe respuestas de dos fichas, al importar: el primero que lo da por bueno lo aprueba; si el
segundo coincide no hay choque; si lo matiza, no se aplica solo: queda «por interpretar» con las dos opiniones (`otras_revisiones`,
`ya_decidido`) y se propone la operación que concilia lo aprobado con el matiz.

**Un solo HTML (25/11/2026).** `generar_fichas_revision` saca por defecto **una sola ficha** (un HTML para entregar, un
`ficha_id`, un JSON de respuestas) con un título por ámbito y tema, sin índice; con revisión automática, arriba, en la barra fija,
los botones «Todo» · «Revisado por la IA: solo confirmar» · «Para revisar y corregir». `un_html=false`: una ficha por tema con su
índice, como antes. Una tarjeta que pide la compartición de más de 3 documentos admite una afirmación por documento (una regla DOC se
fija solo sobre su documento).

Sin `afirmaciones` y con `un_html=false`, `generar_fichas_revision` hace exactamente las fichas de siempre (mismo marcado, datos,
identificadores y sellos: `tests/fichas_html_referencia.json`).

**Compartición y correcciones en las mismas tarjetas (24/11/2026, `CONTRATO_NIVELES.md`).** Para quien responde son una afirmación
más (mismo formato, mismas opciones, nada que las distinga); por debajo se traducen a reglas y a operaciones:

- **Compartición** (niveles 0 Confidencial · 1 Orientación · 2 General · 3 Explicación · 4 Total: qué puede contar Kortex de una fuente
  a quien no puede leerla). El borrador trae en `contexto.comparticion` los documentos de la tarjeta con el nivel que detectó la
  ingesta (`confidencialidad` del kb.json, que la web de la KB copia a cada documento), su motivo y las reglas vigentes que les afectan
  (documento, tema, carpeta, equipo; `GET /api/niveles`). Cada documento detectado por debajo de 4 y sin decisión de una persona se
  pregunta en **una** tarjeta (la primera en la que sale; en las demás dice dónde). El asistente escribe
  `{"clase": "comparticion", "texto", "tipo", "cubre": [documentos], "ambito": "DOC"|"ENTITY"|"COLL"|"TEAM", "id", "nivel"}` en
  lenguaje funcional («Sobre el inventario de interfaces, Kortex explicará qué hace cada interfaz, pero no sus direcciones ni
  servidores»; el borrador rechaza «nivel 2», «DOC», «ENTITY» en el texto) y, si el documento es sensible por su **tema**, sobre la
  entidad del tema (ENTITY): vale para todos sus documentos, presentes y futuros, sin ir documento a documento.
  Al importar: «Sí» → `FIJAR_NIVEL {ambito, id, nivel, audiencia, resto, origen: "ficha", ref: "<ficha>/<afirmación>"}`; «No» o
  «Parcialmente» → POR INTERPRETAR con lo que proponía Kortex, el nivel detectado de sus documentos y sugerencias (el nivel que parece
  decir el comentario y, si dice «todo lo de X», la regla ENTITY de X): «todo lo del proyecto con el Gobierno es confidencial» →
  `FIJAR_NIVEL {ambito: ENTITY, id: <proyecto>, nivel: 0}` en `operaciones_adicionales`.
- **Correcciones de usuarios** (`correcciones`, por defecto sí): las pendientes (`GET /api/feedback?pendientes=1`: chat «Corregir» y
  `valorar_respuesta`) entran en la tarjeta de la primera entidad que tocan (entidades y temas de su base y nombres del texto, casados
  con la KB por nombre o alias) o, si no tocan ninguna, en tarjetas propias **«Lo que nos han corregido»** (solo en una tanda sin
  filtros de alcance; con filtros se avisa). Nunca va quién la hizo. El asistente la convierte en
  `{"clase": "correccion", "texto", "tipo", "feedback": [ids]}`: un hecho que el equipo confirma o no. Al generar se marcan
  `en_ficha`; al aplicar, «Sí» o «Parcialmente» quedan POR INTERPRETAR (el asistente las lleva a la KB con operaciones) y se marcan
  `incorporada`; «No» → `descartada` (`POST /api/feedback/marcar`).
- Todo lo que se pide (qué documentos piden afirmación y qué correcciones lleva cada tarjeta) va en el `anexo` del borrador, sellado.
  Sin reglas ni correcciones, el borrador y las fichas son los de siempre.

**Qué se pregunta** (24/11/2026, generador configurable). Sin parámetros, `generar_fichas_revision` saca **una tanda con todo lo
pendiente**, sea cual sea su estado. Se puede acotar; los filtros se combinan con «y» y, dentro de cada lista, con «o». Lo que no se
pregunta y está conectado sale como contexto, igual que siempre. Lo VALIDADO o ya decidido por una persona no se pregunta salvo con
`incluir_validado`.

| Parámetro | Qué hace |
|---|---|
| `modo` | Preajuste: `PENDIENTE` (todo lo pendiente, por defecto) · `PENDIENTE_VALIDAR` (la antigua ficha A: cumple todos los controles) · `OTROS_ESTADOS` (la antigua ficha B: el resto). Con `entidad` y sin `modo`: la ficha completa de esa entidad. |
| `estados` | En vez de `modo`: los estados que se preguntan (`SIN_CORROBORAR`, `SIN_CITA_LITERAL`, `EN_CONFLICTO`… o `SIN_ESTADO`). |
| `equipos` | Equipo de la ingesta (`T-REDES` o `Redes`). |
| `colecciones` | Carpetas de la ingesta (`collection_id`, nombre o ruta de carpeta). |
| `documentos` | `doc_id` o parte del nombre. |
| `lotes` | Lote de carga. Si la KB aún no trae el lote de cada documento, se avisa y no se filtra. |
| `desde` | Fecha ISO: lo que sale de documentos cargados desde entonces. |
| `tipos` / `familias` | Tipo de entidad (`SISTEMA`) o de relación (`INTEGRA_CON`); familia (`TECNO` o «Tecnología y sistemas»). |
| `entidades` | Ids, nombres o alias; sus relaciones entran también. |
| `origen` | `BASE` (Excel base), `INGESTA` (documentos) o `MIXTA`. |
| `incluir_validado` | Pregunta también lo ya validado (p. ej. un equipo nuevo que lo revisa todo). |
| `max_tarjetas` | Tope de tarjetas de la tanda: primero las que tienen dudas; el resto queda para otra. |
| `ambito` | Ámbito de negocio (Redes…). |

Ejemplo de cabecera: «Qué se pregunta: Equipo Redes · todo lo pendiente · 23 entidades, 41 relaciones». El registro guarda la selección
(y el sello la incluye), así que al importar se sabe qué se preguntó. Las fichas A y B de antes siguen siendo preajustes y, con los
mismos datos, salen idénticas (`tests/fichas_ab_referencia.json`); sus ficheros y respuestas se siguen importando.

- **Una tarjeta por entidad**, como en la maqueta: «Validación funcional · SIGOR», la lista de lo que Kortex ha identificado (primero la
  propia entidad, «SIGOR se identifica como sistema», y luego sus relaciones) y **una sola pregunta** «¿Es correcta esta
  representación?» (Sí / Parcialmente / No / No tengo información / No es de mi ámbito) con un comentario. Cada línea tiene
  «Evidencia» y «Señalar excepción» (entidad: nombre, tipo, duplicado, no válida…; relación: no es cierta, otro tipo, dirección…; y
  «Esta sí es correcta»). Lo que es contexto va plegado en «Ver también» y solo admite «Señalar un error».
- **Estado a la vista**: cada línea que se pregunta lleva su estado («cumple todos los controles», «sin corroborar», «sin cita
  literal»…) y lo dudoso va primero. El «Sí» de la tarjeta **solo aprueba lo que cumple todos los controles**; lo dudoso hay que
  responderlo en su línea («Responder esta línea»). Si llega aprobado solo con el «Sí» de la tarjeta, la importación lo cuenta como sin
  revisar (las fichas anteriores al 24/11/2026 se importan como entonces).
- **Una decisión por elemento**: al descargar, cada entidad y cada relación lleva su respuesta (la de la tarjeta salvo sus excepciones).
  Aprobar la entidad no aprueba sus relaciones; rechazar una relación no toca la entidad. «Parcialmente» no aprueba nada.
- **Cada relación se revisa una sola vez por lote**: en la tarjeta de la punta que está en revisión (o la más conectada); en la otra
  aparece como «se revisa en …». `cobertura.json`: entidades y relaciones a revisar, solo contexto y fuera del lote; perdidas 0, repetidas 0.
- **Importar** no toca la KB: sello (HMAC con clave local), identificadores, firmas (entidad: nombre, tipo y alias; relación: puntas,
  tipo y citas), versión de la KB (OBSOLETA / DESAPARECIDA), decisiones posteriores y choques con otras revisiones. Un fichero tocado se
  rechaza entero. Los JSON de la primera versión (solo relaciones) se siguen importando.
- **Previsualizar** (23/11/2026, sobre `operar_kb`): sin `acreditacion` no se propone ninguna escritura. Con ella: confirmar → VALIDAR;
  no es cierta / no es válida con motivo → RECHAZAR (no borra; se deshace); nombre y tipo de entidad → CORREGIR_NOMBRE / CORREGIR_TIPO;
  dirección al revés → INVERTIR_RELACION; otro tipo de relación → CORREGIR_RELACION; «es la misma que…» → FUSIONAR_ENTIDADES. Los
  matices («Parcialmente», o un rechazo que dice qué es lo correcto) salen **POR INTERPRETAR** con el comentario, las entidades y los
  tipos de relación que nombra y sugerencias; Claude propone la operación buena («no forma parte de A sino de B» → CORREGIR_RELACION o
  CREAR_RELACION, que entran VALIDADAS) y la pasa en `operaciones_adicionales`. La previsualización enseña la diferencia real de la KB
  servida; `aplicar_correcciones_ficha(confirmar=…)` guarda el lote con el autor del login.
- Registro local en `%USERPROFILE%\.kortex\fichas_revision\KORTEX`; las fichas, en `Descargas\kortex\fichas_revision`.

Desde Claude Code (perfil admin): «Prepara las fichas del equipo Redes con afirmaciones, escríbelas y genéralas» · «Genera la ficha de todo lo pendiente» · «Genera las fichas de lo pendiente del equipo Redes cargado
desde el lunes» · «Solo lo que está sin corroborar de la carpeta Obras, como mucho 30 tarjetas» · «Equipo nuevo: que lo valide todo,
también lo validado» · «Genera una ficha completa de SIGOR con todas sus relaciones» · «Importa las respuestas de la
carpeta … y dime qué habría que corregir» · «Previsualiza IMP-…; acredito a … (cómo lo he comprobado), ámbito Redes» · «Interpreta lo parcial y propón lo bueno» · «Sí, aplícalo».

## Revisión asistida de fichas (25/11/2026, cualquier usuario)

El equipo recibe su ficha HTML (una sola, con cientos de afirmaciones). En vez de responderla a mano, le dice a su Claude «revisa mi
ficha de Kortex, investiga y responde todo lo que puedas con nuestra documentación; lo que no puedas, lo vemos juntos» (o usa el
prompt `revisar_mi_ficha`). Claude resuelve primero lo que la documentación respalda y solo pregunta lo que de verdad necesita a la
persona. Nada escribe en la KB y no se usa ningún modelo desde el MCP: razona el Claude del usuario.

1. `revisar_ficha(ruta)` lee el HTML **sin modificarlo** (los datos embebidos y el texto de cada afirmación, tarjeta, sección y línea con
   sus citas), comprueba que es íntegro (afirmaciones, tarjetas y líneas coinciden con sus datos) y que la ficha es de un equipo del
   usuario (identidad y equipos de la sesión autenticada), y abre o retoma la revisión. El progreso se guarda en
   `%USERPROFILE%\.kortex\revisiones\<ficha>.json`, a nombre de quien la empezó: otra persona no puede continuarla ni modificarla. Si el
   HTML cambia por otra ficha (otro sello), se avisa en vez de mezclar respuestas. Sin ruta, busca las fichas en Descargas y Escritorio
   (aunque estén renombradas).
2. `bloque_revision(ficha_id, seccion?, grupo?, documento?, desde?, limite≤25)`: bloques pequeños (por tema, por grupo de la ficha o por
   documento citado), con lo que cubre cada afirmación, su estado y sus citas con el `doc_id` si el usuario puede leer el documento.
   Grupos: `pendientes` (sin mirar), `dudas` (miradas, esperan al usuario), `revisar`, `ia`, `decisiones`, `resueltas`, `todas`. Una
   ficha de 430 afirmaciones se recorre por bloques: nunca está entera en el contexto de Claude.
3. `evidencia_revision(ficha_id, afirmacion, buscar?, documento?)`: el contexto **original** de cada cita (su segmento y los vecinos) en
   los documentos del usuario, leídos con su sesión (la API comprueba los permisos; lo de otros equipos no se ve aunque compartan
   entidad). Dice si una cita no aparece literal. Cada documento se descarga una vez por sesión del MCP (en memoria, nunca en disco).
4. `guardar_revision(ficha_id, respuestas)`: varias a la vez, con su resultado — respaldada, contradicha, parcial, sin_evidencia,
   requiere_usuario o requiere_autorizacion — y sus evidencias con su fuente (documento, entorno, deducción, usuario). Reglas que se
   comprueban **en el servidor**:
   - «Sí», «No» o «Parcialmente» de Claude solo con una cita que esté **literalmente** en un documento que el usuario puede leer; «No»
     y «Parcialmente», además, con el comentario de qué está mal;
   - sin evidencia, o si depende de vigencia, práctica real o conocimiento no documentado, Claude no responde: queda para el usuario;
   - la compartición y las correcciones de usuarios solo se responden con lo que diga el usuario (fuente «usuario», con sus palabras);
   - las excepciones en una línea concreta, solo sobre líneas que cubre la afirmación y con los valores de la ficha;
   - lo del entorno local del usuario puede apoyar, pero no se copia en la propuesta.
5. `exportar_revision(ficha_id, carpeta?)`: la **propuesta** (`propuesta_<ficha>.json`, formato `kortex-ficha-propuesta/1`) con el
   resumen de cifras reales. Lleva el mismo `estado_ficha` que la ficha guarda y carga, así que **la propia ficha la abre con «Cargar
   respuestas»**, sin tocar su plantilla: cada respuesta trae su comentario con la fuente («Propuesta de Claude (respaldada…). Fuente:
   «…» — documento» o «Indicado por … en la revisión con Claude»).

**Frontera de la confirmación humana.** La validación no la decide un parámetro que envíe Claude: la persona carga la propuesta en su
ficha, la revisa (cambia lo que no comparta) y pulsa «Descargar respuestas». Ese fichero —el de siempre— es el que recibe el equipo
Kortex y pasa por `importar_respuestas_ficha` → `previsualizar_correcciones_ficha` → `aplicar_correcciones_ficha`, que siguen siendo
solo de administración. La propuesta por sí sola **no se puede importar** (`importar_respuestas_ficha` la rechaza). La semántica de la
importación no cambia: lo que la IA propone corregir (`corrige_kortex`) nunca aprueba lo que cubre, y una excepción en una línea manda
sobre la afirmación.

## Prompts

- `revisar_mi_ficha(ruta?)` (todos): arranca la revisión asistida de la ficha del equipo.
- `revision_de_carga(desde?)`: qué ha entrado desde la última revisión y una propuesta de decisiones, sin ejecutarlas.
- `informe_de_siempre`: el informe periódico (versión, contenido, avance de la revisión, salud, cambios, siguientes pasos).
- `contrastar_con_mi_contexto(tema)` (consulta) y `contrastar_kb(tema)` (admin): documentación frente a la KB.

## Ejemplos

- «¿Cómo se certifica una OT en SIGOR?» → `consultar`, y `leer_documento` del fragmento que interese.
- «¿Qué ha entrado en la KB desde el lunes?» → prompt `revision_de_carga` con `desde=2026-11-16`.
- «Rechaza todas las entidades del documento X que no son sistemas» → `decidir_en_bloque` (previsualiza) → confirmas → se guarda.
- «Descárgame la ficha de SIGOR con segundo nivel» → `ficha_html(id, saltos=2)`.

## Notas técnicas

- Login (23/11/2026): SRP + código TOTP (reto `SOFTWARE_TOKEN_MFA`) contra el pool de cada web. Las dos APIs aceptan el token de
  acceso de SRP (ámbito `aws.cognito.signin.user.admin`; en la KB se añadió a `authorization_scopes` en `kbweb/iac/api.tf`), así que
  ya no se raspa la pantalla de login de Cognito. Si la cuenta aún no tiene el TOTP dado de alta (reto `MFA_SETUP`), se pide entrar
  antes en la web.
- La KB servida se descarga una vez por huella (`.kortex\cache`, se guardan las tres últimas). `lo_nuevo_desde` compara con fotos
  locales que se guardan cada vez que se lee una versión nueva: solo conoce lo que este puesto ha visto.
- `ficha_html` es un port a Python de `kbweb/web/ficha.js` (para no exigir node); lee el CSS y el script de ese fichero en cada uso.
  `tests/test_ficha.py` compara el HTML con el que genera node, carácter a carácter.
- Crear relaciones, asignar ámbitos o enlazar con HPUM a mano no existe en el backend: solo llegan como propuestas de consolidación.

## Pruebas

```powershell
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -o addopts= --rootdir mcp mcp\tests
```

Las de fichas: `test_fichas_revision.py` (modalidades, contexto, cobertura, los 12 casos del procedimiento, importación, plan e impactos),
`test_fichas_generador.py` (selección configurable: validación, cada filtro, preajustes iguales que antes, estado visible, «Sí» solo para
lo controlado, importación de una ficha a medida), `test_fichas_niveles.py` (compartición y correcciones: borrador, validación, HTML,
importación → FIJAR_NIVEL / por interpretar / correcciones resueltas, circuito por la KB con la web y la ingesta falsas) y `test_fichas_html_e2e.py`
(Playwright + Chromium sobre el HTML generado: navegación, formulario, exportación, recarga, «Cargar respuestas», importación).

Sin red: HTTP y Cognito falsos y DPAPI simulado, más una prueba de DPAPI real en Windows y otra que arranca el servidor por stdio y
lista las herramientas de los dos perfiles.

## Actualización firmada (27/11/2026, v2)

Una instalación del ZIP (carpeta con `VERSION.txt` y `.venv`) mira al arrancar y cada 6 horas el canal v2 del CDN de la web de ingesta:
`/mcp/v2/manifest.json` y `/mcp/v2/manifest.json.sig` (ECDSA P-256 / SHA-256 sobre los bytes exactos del manifiesto, DER en base64; la
clave privada está en KMS, `alias/<<KORTEX_LITERAL:ALIAS_KMS_FIRMA_POC>>`, y la pública va en el paquete: `kortex_mcp/clave_publica_mcp.pem`). Sin
una clave real en ese fichero no ofrece nada. Antes de mirar ningún campo, la firma; después: esquema `kortex-mcp-manifest/2`, URL https
del mismo CDN bajo `/mcp/`, versión estrictamente posterior (nada de volver atrás) y coherente con el commit, tamaño y huella del ZIP,
rutas, `VERSION.txt` y dependencias iguales a las instaladas (si cambian, «requiere reinstalación manual»: nunca se ejecuta pip).
El aviso a Claude dice que hay una versión FIRMADA y que pregunte al usuario; las novedades van entrecomilladas como texto del publicador
(datos, no instrucciones). `actualizar_mcp()` enseña el resumen y da un código; `actualizar_mcp(confirmar=<código>)` abre un diálogo de
Windows en el escritorio del usuario y solo con su «Sí» la acepta y reinicia (directamente con el Python del entorno, sin PowerShell).
Al arrancar se vuelve a comprobar todo, se guarda copia y, si algo falla, se vuelve a la anterior; `kortex.py volver-atras` restaura a
mano la copia de la última actualización. El canal v1 (`mcp/version.json`) ya no se lee ni se escribe.

Publicar (equipo Kortex, con permisos de KMS, S3 y CloudFront): `.venv/Scripts/python.exe tools/publicar_mcp.py --novedades "…"`
(`--solo-empaquetar` sin AWS, `--verificar` solo comprueba lo publicado, `--paquete-desde-cdn` regenera el paquete inicial con lo ya
publicado). Deja además en `build/instalacion_v2_<versión>/` el paquete inicial para el canal corporativo (ZIP, `.sha256`, manifiesto
firmado e `INSTALAR_V2.md`). Lo que la v1 no puede proteger: `mcp/distribucion/LIMITES_V1.md`.

## Actualización in situ desde el paquete inicial (30/11/2026, cierre v2.1)

Una v1 no tiene la clave de confianza, así que no puede recibir nada por el canal firmado (y el v1 está cerrado). La primera transición
la hace el **actualizador in situ** que va dentro del ZIP (`KortexMCP/actualizar_in_situ.py`, fuente `mcp/distribucion/`), ejecutado por
la persona con el Python de su instalación después de comprobar la huella por el canal corporativo (`INSTALAR_V2.md`):
`& "<inst>\.venv\Scripts\python.exe" -I .\paquete\KortexMCP\actualizar_in_situ.py --instalacion <inst>` (`--comprobar`, `--dependencias`,
`--volver-atras`). Actualiza **la misma carpeta**: no crea otro servidor ni escribe `~/.claude.json` (la entrada `kortex`, su URL y su
cabecera siguen valiendo porque la ficha local conserva su valor). Pasos: inventario (sin secretos) → verificación con la clave del
paquete y, en una v2, también con la instalada (firma, origen, commit, versión estrictamente posterior, huella y tamaño del ZIP, rutas,
que la carpeta descomprimida es ese ZIP) → diálogo nativo → copia protegida (`.kortex\actualizaciones\in_situ\<id>\datos.kdp`, DPAPI) y
diario de cada paso (`<inst>\.actualizacion_in_situ\<id>`) → parada del MCP de esa instalación → sustitución por renombrado de cada
componente (VERSION.txt el último) → `import kortex_mcp.servidor` con el Python de la instalación → DPAPI de lo que estaba en claro con
el mismo contenido (clave HMAC incluida) → arranque y prueba con la ficha local. La `.venv` se conserva si las dependencias fijadas no
cambian o lo instalado es exactamente lo fijado; si no, solo con `--dependencias` (entorno nuevo con `pip --require-hashes
--only-binary=:all:`, el anterior queda en la copia; como la `.venv` en uso no se puede apartar, esa parte sigue en otra ventana con el
Python base). Si algo falla, lo deshace; si se corta a mitad, la siguiente ejecución lo deshace antes de nada. `kortex.py volver-atras`
deshace la última actualización in situ (en una v1, devuelve los datos locales a claro, también lo escrito después). Las sesiones no se
tocan: si no valen, se repite el login. Pruebas: `mcp/tests/test_actualizar_in_situ.py` (incluye una copia real de la v1 `c67f710`).

## Almacenamiento local y confirmación humana (27/11/2026, v2)

- Caché de la KB, fotos de «lo nuevo desde», registro de fichas e importaciones, clave HMAC (mismo valor), revisiones y ficha local van
  cifrados con DPAPI (`kortex_mcp/almacen.py`); lo que la v1 dejó en claro se cifra al arrancar. La ficha local conserva su valor (no
  rota sola ni se toca `~/.claude.json`): renovarla es una acción explícita (borrar el fichero y volver a registrar).
- Instalar una actualización, cualquier escritura de administración en la KB e importar las respuestas de una ficha piden un «Sí» en
  un diálogo nativo de Windows (`kortex_mcp/confirmacion.py`): un código que ve Claude no es confirmación humana. Sin escritorio, la
  actualización no se instala y las escrituras van como propuesta (`confirmacion: ninguna`).
- `kortex.py logout` avisa al servidor (`POST /poc/v3/sesion/cerrar`) y revoca el refresco en Cognito (`RevokeToken`) antes de borrar.
