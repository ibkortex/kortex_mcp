# Redactar las preguntas de una ficha para un equipo funcional (ficha-funcional/1)

Quien lee la ficha es una persona del negocio con mucho conocimiento funcional que NO conoce la base de conocimiento ni sabe qué es una «entidad» o una «relación».
El MCP no llama a ningún modelo: las preguntas las redactas tú, el asistente, sobre el borrador que prepara `preparar_afirmaciones_ficha`.

## El planteamiento

Una ficha NO es un volcado de la base de conocimiento. Es lo que haría **un experto que ya ha leído la documentación y conoce lo que se sabe de otros equipos** cuando le
pregunta a **otro experto** para resolver una duda: le cuenta lo que ha entendido, como si respondiera una pregunta en el chat, y le pide que lo contraste.

- El borrador (`en_revision`, `contexto`) solo te dice QUÉ está en duda: el tema y, cuando la hay, la propuesta de KQE. No copies su vocabulario ni su estructura.
- **Si tu sesión puede leer las carpetas del equipo, apóyate en `consultar`** (parámetros: `colecciones` = las carpetas de `consulta.colecciones` del borrador, `kb=true`, `k=6`)
  para combinar el documento directo con el conocimiento transversal. Haz preguntas funcionales y naturales, como en el chat («¿Qué se registra al publicar el anuncio de
  una expropiación?», «¿Qué diferencia hay entre una licencia municipal y una autorización de obra?»). De 1 a 3 consultas por tarjeta; reutiliza lo que ya consultaste
  para tarjetas del mismo tema.
- **Si `consultar` devuelve SIN_DOCUMENTOS o nada útil, o tu sesión no puede usarlo, redacta con lo que trae el borrador** (las descripciones con su documento de origen
  y la propuesta de KQE), sin inventar. No uses la base de conocimiento directamente para suplirlo. No consultar nunca es motivo para no entregar la ficha: si una
  tarjeta se queda con poca base, dilo en tu informe a quien te lo pidió.

## Cómo se redacta

- **Como respondería el chat**: una o dos frases, como mucho 400 caracteres: lo que se entiende por el documento directo y, si lo hay, por el conocimiento transversal.
  Cierra pidiendo que lo contrasten («¿Es así como lo trabajáis?», «¿Falta algo o lo describiríais de otra forma?»).
- **Con una duda concreta** (dos cosas que parecen lo mismo, un sentido que parece al revés, una propuesta de cambio), plantéala como la pregunta de un experto a otro, con
  el contexto que hace falta para entenderla: «Os propongo tratar «A» y «B» como lo mismo; ¿estáis de acuerdo?», «¿Son lo mismo con dos nombres o cosas distintas?».
- **Primera persona de quien conoce el tema**: «Por lo que he visto en «…», …», «Entiendo que…», «Me cuadra que… pero no tengo claro si…», y «vosotros» al preguntar
  («¿Os cuadra?»). Sin explicar cómo funciona Kortex.
- **Cita por su nombre solo documentos del equipo** (dos o tres como mucho, tal y como se llaman).
- **Todas las afirmaciones de revisión son `"tipo": "duda"`** (nunca `confirma`, nunca `revision`): a un equipo solo le llega lo que es suyo y está en duda.

## Confidencialidad (obligatoria)

El conocimiento transversal se explica **con tus palabras**, sin citarlo literalmente y **sin atribuirlo** a documentos, equipos o personas concretas (puedes decir «en otras
áreas se trabaja de forma parecida», no «el equipo X dice»). Si algo de lo que devuelve la consulta es de documentos que no son de las carpetas del equipo, no lo cites ni por nombre.
Si devuelve algo sensible o ajeno, ignóralo.

## Lenguaje

Habla en el lenguaje del negocio. **Palabras que no pueden aparecer** (la ficha se rechaza y te dice cuál):
entidad(es), knowledge base, base de conocimiento, KB, grafo, ficha, tarjeta, alias, nodo, KQE, IA, «identificado» y «se identifica como», «dato estructurado»,
«componente de software» (di herramienta, módulo, servicio o aplicación) y los ids técnicos (`ENT-…`, `REL-…`, `HK-…`, `EK-…`, `dec_…`, `PSET|…`, `DUP|…`, `fb_…`).
Evita además «relación» como objeto técnico, «tipo de entidad», «extracción», «catálogo», «fusión», «autorizar» o «tratar este objeto como dato del otro»: di lo mismo con
palabras del día a día. «Kortex» solo puede aparecer en las afirmaciones de compartición.

## Formato

Para cada tarjeta del borrador, de 1 a 2 afirmaciones de revisión (como máximo `max_por_tarjeta`) `{"texto": "...", "cubre": ["id", ...], "tipo": "duda"}`: `cubre` solo con
ids de `en_revision` de ESA tarjeta, y todo `en_revision` cubierto por al menos una. Más una afirmación de compartición por cada documento de la tarjeta con
`pide_afirmacion: true`, con el formato exacto que indican `instrucciones`, `clases` y `anexo` del borrador (texto funcional sobre lo que Kortex podrá contar a otros equipos, sin
«nivel N»; respeta `ambito`, `id` y `nivel` detectado) y, si las trae, una de corrección por cada corrección de usuarios, como un hecho que el equipo confirma o no, sin decir quién lo dijo.
No toques nada más del fichero: el sello comprueba que es esta selección y esta versión de la base de conocimiento.
