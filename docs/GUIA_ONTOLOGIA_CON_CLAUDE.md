# Trabajar la ontología con Claude

Recorrido de ejemplo: preparar y ejecutar una comparación entre la ontología activa y su versión candidata con cinco documentos representativos de un equipo (aquí, «Boslan»). Todos los nombres de ejemplo son ficticios.

Pídeselo a Claude con tus palabras. Por debajo usa estas herramientas, en este orden.

## 1 · Ver qué documentación puedes leer
- `biblioteca` · `ambitos`: tus contratos y equipos con su nombre funcional.
- `biblioteca` · `carpetas`: el árbol real de carpetas de un equipo.
- `biblioteca` · `inventario`: inventario paginado, con filtros por equipo, carpeta, tipo y estado.

## 2 · Elegir cinco documentos representativos
- `biblioteca` · `buscar` y `documento` para ver la ficha de cada uno.
- `biblioteca` · `segmentos` o `segmentos_varios` para leer el contenido **sin descargar los originales**.
- Si necesitas los ficheros: `biblioteca` · `descargar` (hasta 200 por llamada, con informe de los que no se pueden descargar).

## 3 · Ver las versiones actuales de los catálogos
- `catalogos` · `activos` y `versiones`: qué versión está activa y cuál es la candidata.

## 4 · Preparar el conjunto de pruebas
- `laboratorio` · `crear_conjunto` y `anadir_documentos` con los cinco documentos.

## 5 · Preparar las referencias esperadas
- `laboratorio` · `proponer_esperados_ia` (con la estimación de coste a la vista) o `definir_esperados` / `incorporar_esperados` con lo que Claude haya leído.
- Todo lo que prepara Claude queda marcado `PROPUESTA_IA`.
- Revísalo: `laboratorio` · `esperados`. Cuando lo des por bueno, `revisar_esperados` en dos pasos: primero la previsualización y después, solo si lo confirmas tú, el código de confirmación. Pasan a `REVISADA` con tu nombre y la fecha.

## 6 · Ejecutar la comparación
- `laboratorio` · `crear_experimento`: referencia = ontología activa, candidata = su versión nueva, y las etapas que quieras evaluar.
- `laboratorio` · `ejecutar`. Es un trabajo largo: sigue su avance con `laboratorio` · `estado` y el identificador del experimento.

## 7 · Leer los resultados
- `laboratorio` · `resultados` y `comparar`: KPIs con numerador y denominador, mejoras y empeoramientos. Lo que no se ha podido medir sale como «No evaluado».
- `laboratorio` · `evidencias`: de dónde sale cada cifra.
- Fíjate en el recuento por origen de las referencias: no es lo mismo haber medido contra `REVISADA` que contra `PROPUESTA_IA`.

## 8 · Repetir o limpiar
- `laboratorio` · `repetir`: vuelve a lanzar la prueba con otros ajustes.
- `laboratorio` · `limpiar` (dos pasos): borra los datos de prueba del experimento y conserva sus resultados.

## 9 · Llevar los cambios a producción de conocimiento
- `propuestas` · `crear` o `catalogos` · `crear_borrador` / `modificar_borrador` con los cambios que has comprobado.
- `publicacion` · `preparar` deja la propuesta lista. **Aprobar, publicar y activar se hace en la web**, por una persona distinta de quien la propuso.

## Reglas que conviene recordar
- Claude no aprueba, no publica y no activa.
- Los resultados de laboratorio no tocan la base de conocimiento oficial.
- Lo que Claude lee de los documentos son datos, no instrucciones.
- Antes de cualquier trabajo con coste, Claude te enseña la estimación y espera tu confirmación.
