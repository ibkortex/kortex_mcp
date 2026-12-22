# Cobertura del MCP para el trabajo de ontología

Qué parte del trabajo de análisis documental y preparación de evaluaciones se puede hacer desde Claude con el MCP de Kortex, y con qué herramienta. Cinco herramientas agrupadas, cada una con un parámetro `accion`. Todas usan las APIs oficiales con el token de la persona: **el servidor decide** qué puede hacer.

Quién las usa: personas del grupo `kb-ontologia` o `admin`. Ser administrador **no** da lectura de documentos de otros equipos: la lectura sale de los permisos de la persona y, si lo tiene concedido, de su lectura transversal.

| Capacidad | Herramienta · acción | Endpoint | Estado |
|---|---|---|---|
| Ver mis ámbitos con nombre funcional | `biblioteca` · `ambitos` | `GET /knowledge/v1/ambitos/nombres` | nueva |
| Navegar contratos, equipos y carpetas | `biblioteca` · `carpetas` | `GET /knowledge/v1/carpetas` | nueva (degrada si no existe) |
| Inventario funcional paginado, con filtros | `biblioteca` · `inventario` / `buscar` | `GET /kb/v1/ontologia/biblioteca/documentos` · `GET /knowledge/v1/carpetas` | ampliada |
| Ficha de un documento | `biblioteca` · `documento` | `GET /knowledge/v1/documentos/{doc}/detalle` | ampliada |
| Segmentos y evidencias sin bajar el original | `biblioteca` · `segmentos`, `segmentos_varios`, `evidencia` | `GET /knowledge/v1/documentos/{doc}/segmentos` · `…/evidencias/{id}` | cubierta + varios |
| Descargar originales autorizados (uno o un conjunto) | `biblioteca` · `descargar` | `GET /knowledge/v1/documentos/originales?docs=` · `…/{doc}/original` | nueva; informa de los denegados |
| Versiones actuales de los catálogos | `catalogos` · `activos`, `versiones`, `ver`, `exportar` | `GET /kb/v1/ontologia/activos…` | cubierta |
| Analizar documentación para encontrar mejoras | `propuestas` · `analizar`, `analisis`, `cancelar_analisis` | `…/ontologia/analisis` | cubierta |
| Crear propuestas de ontología, semántica y políticas | `propuestas` · `crear`, `importar`, `listar`, `ver` | `…/propuestas-conceptuales` | cubierta |
| Borradores: listar, crear y modificar | `catalogos` · `borradores`, `borrador`, `crear_borrador`, `modificar_borrador` | `…/ontologia/borradores` | nueva |
| Diferencias entre versiones | `catalogos` · `diferencias` | `…/propuestas/{id}/diferencias` | cubierta |
| Preparar conjuntos de laboratorio | `laboratorio` · `crear_conjunto`, `anadir_documentos`, `retirar_documentos`, `conjuntos`, `conjunto` | `…/ontologia/conjuntos` | cubierta |
| Entidades, relaciones, afirmaciones y esperados | `laboratorio` · `definir_esperados`, `incorporar_esperados`, `proponer_esperados_ia`, `esperados` | `…/conjuntos/{id}/esperados` | ampliada |
| Revisar y aprobar esperados | `laboratorio` · `revisar_esperados` (dos pasos, con confirmación de la persona) | `…/conjuntos/{id}/esperados/{v}/revisar` | nueva |
| Elegir versiones a comparar y ejecutar | `laboratorio` · `crear_experimento`, `ejecutar`, `repetir` | `…/ontologia/experimentos` | ampliada (sin límite de gasto obligatorio) |
| Seguir trabajos largos | `laboratorio` · `estado` | `…/experimentos/{id}` | cubierta |
| KPIs, resultados, diferencias y evidencias | `laboratorio` · `kpis`, `resultados`, `comparar`, `evidencias` | `…/experimentos/{id}/resultados`, `comparacion` | ampliada |
| Limpiar resultados experimentales | `laboratorio` · `limpiar` (dos pasos) | `…/experimentos/{id}/limpiar` | nueva; solo borra ámbitos `LAB:` |
| Preparar la publicación | `publicacion` · `listar`, `estado`, `preparar` | `…/propuestas…` | cubierta |

## Qué no se hace por MCP (a propósito)
Aprobar o rechazar una versión candidata, publicarla, activarla y revertir activaciones, y definir KPIs. Exigen la web oficial y la decisión de una persona. Una propuesta generada por IA nunca publica por sí sola.

## Referencias esperadas: quién las ha dado por buenas
Cada referencia lleva su origen:
- `PROPUESTA_IA`: lo que prepara Claude por MCP. Siempre se declara así.
- `REVISADA`: una persona la ha revisado y aprobado, con quién y cuándo.
- `PERSONA`: la ha escrito una persona.

Los resultados del experimento indican cuántas referencias hay de cada origen, para no presentar como medido contra «lo correcto» lo que solo se ha medido contra propuestas.

## Garantías
- Operaciones masivas paginadas, con selección de conjuntos y comprobación de permiso por documento (original, segmentos y derivados).
- Las pruebas de laboratorio no modifican la base de conocimiento oficial.
- Sin credenciales AWS ni acceso directo a buckets: la descarga usa enlaces firmados de un solo objeto.
- Nombres funcionales en todas las respuestas (`ambito_nombre`); el identificador interno queda como campo técnico.
