# Origen de la línea de continuidad: el MCP «kortex» instalado en los equipos

Este directorio reproduce, con la misma estructura que la carpeta de instalación (`KortexMCP\`), el código del MCP que tienen
instalado Redes y el resto de equipos. Es la línea evolutiva que se conserva (decisión del 21/12/2026): **no** se crea un MCP nuevo ni
se redistribuye; el cliente mantiene su nombre (`kortex`), su lanzador (`mcp\kortex.py`), su esquema de versión
(`AAAAMMDD.HHMM-<commit>`) y su actualización automática firmada.

| Dato | Valor |
|---|---|
| Versión instalada (vigente en el canal firmado v2) | `20261209.1344-8448f37b92af` |
| Repositorio de origen | `kortex-poc-hpum` (privado), rama `origin/poc/main` |
| Commit de origen | `8448f37b92afd52d55c71f07d3bc718778a7db3a` (09/12/2026 14:44 +0100) |
| Paquete distribuido | `KortexMCP_20261209.1344-8448f37b92af.zip` (por correo como `KortexMCP_20261209.zip`): 423.552 bytes, SHA-256 `8a21d325ada41c02c3b358c480157d6681e0d735900c041c50dc9664f51c158b` |
| Huella SHA-256 del fichero de clave pública de confianza que lleva el paquete | `11ad689395a23803c7c1d2472afdda6c98671c53df5065c5976f57cb233e0193` (P-256; la privada está en KMS) |

## Cómo se ha importado

El commit que añade este fichero copia **byte a byte** las 39 entradas del ZIP distribuido (todas bajo `KortexMCP/`, aquí bajo
`continuidad/`), salvo `VERSION.txt`, que lo genera el empaquetado y no se versiona. Este repositorio es **público**: los valores
reales del entorno de la PoC se han sustituido por marcadores `<<KORTEX_LITERAL:NOMBRE>>`. Nada más se ha tocado (ni formato, ni fines
de línea: `.gitattributes` fija `eol=lf` para `continuidad/**`, que es como vienen en el ZIP; los dos `.ps1` conservan su BOM).

Los cambios de la versión puente van en commits posteriores, separados, para que este quede como evidencia literal.

### Marcadores (qué se ha parametrizado)

| Marcador | Qué era | Dónde |
|---|---|---|
| `CDN_HOST_POC` | Host del CDN de la web de ingesta de la PoC: canal de actualizaciones v2 (`/mcp/v2/manifest.json`) y origen de `config.json` | `mcp/kortex_mcp/actualizacion.py` (constante `CDN_HOST`), `mcp/kortex_mcp/config.py` (comentario) |
| `API_INGESTA_HOST_POC` | Host del API Gateway de la ingesta de la PoC (`/poc/v3`) | `mcp/kortex_mcp/config.py` |
| `POOL_INGESTA_POC` | User pool de Cognito de la ingesta de la PoC | `mcp/kortex_mcp/config.py` |
| `CLIENTE_MCP_POC` | Cliente de Cognito propio del MCP (PoC) | `mcp/kortex_mcp/config.py` |
| `CLIENTE_WEB_POC` | Cliente de Cognito de la web de ingesta (solo en un comentario) | `mcp/kortex_mcp/config.py` |
| `CDN_HOST_KB_POC` | Host del CDN de la web de la KB de la PoC (`/api`) | `mcp/kortex_mcp/config.py` (×2) |
| `POOL_KB_ANTIGUO_POC`, `CLIENTE_KB_ANTIGUO_POC` | Pool y cliente antiguos de la KB (solo para revocar) | `mcp/kortex_mcp/config.py` (×2 cada uno) |
| `ALIAS_KMS_FIRMA_POC` | Alias de la clave KMS de firma de la PoC | `mcp/README.md` |
| `CLAVE_PUBLICA_PEM_POC` | El fichero entero de la clave pública de confianza (PEM). Sin «BEGIN PUBLIC KEY», el código instalado lo trata como marcador y no ofrece actualizaciones | `mcp/kortex_mcp/clave_publica_mcp.pem` |

Los valores reales **no** están en el repositorio. Van en `continuidad/distribucion.local.json` (no versionado, `.gitignore`), que
prepara quien construye y publica; la construcción de la versión puente genera a partir de él la configuración de distribución que
viaja **dentro** del paquete firmado (ver `continuidad/README.md`).

### Comprobación reproducible

`python continuidad/tools/verificar_origen.py [--zip <KortexMCP_20261209…zip>] [--config continuidad/distribucion.local.json]`
reconstruye cada fichero desde el commit que añadió este ORIGEN.md (sustituyendo los marcadores por los valores de la configuración
local) y compara su SHA-256 con la tabla. Sin la configuración local verifica los 35 ficheros sin marcadores; con `--zip` comprueba
además que cada entrada del ZIP coincide con la tabla (incluida la clave pública, solo por huella).

## Ficheros (SHA-256 del original distribuido)

Columna «En el commit 8448f37»: comparación con `git show 8448f37:<ruta>` en `kortex-poc-hpum`. Los cinco ficheros de la raíz vienen
de `mcp/distribucion/` y `instalar.ps1` y `mcp/arrancar.ps1` solo difieren del commit en la BOM UTF-8 que añade el empaquetado.

| Ruta en la instalación | Ruta en 8448f37 | Bytes | SHA-256 original (ZIP) | En el commit 8448f37 | Marcadores | SHA-256 en este repositorio |
|---|---|---|---|---|---|---|
| `INSTALAR_CON_CLAUDE_CODE.md` | `mcp/distribucion/INSTALAR_CON_CLAUDE_CODE.md` | 5191 | `53a57e783b6b0883155110e5e4d442cbdfb42695e4851fa518fd6ebcd0538135` | idéntico | — | igual al original |
| `LIMITES_V1.md` | `mcp/distribucion/LIMITES_V1.md` | 6741 | `e151076f6d3e0e63e6355820a7e9bac5ef43d1bc97ff8b51bf6639af26758d6e` | idéntico | — | **retirado del árbol público** (riesgos residuales de seguridad de la v1; se conserva en el repo privado de origen, `8448f37:mcp/distribucion/LIMITES_V1.md`) |
| `VERSION.txt` | `VERSION.txt` | 174 | `0dec4421921cd6da30a88b5ceaaa3cff71fce6d43bb430bdd1fa6d7828f7446b` | — (lo genera el empaquetado) | — | no versionado |
| `actualizar_in_situ.py` | `mcp/distribucion/actualizar_in_situ.py` | 62473 | `f559dff9bf89d0f5ea962d48221d01a17a92cc22a800744fb27dfcf440c28904` | idéntico | — | igual al original |
| `descubrir_instalacion.py` | `mcp/distribucion/descubrir_instalacion.py` | 16776 | `a158f3cab487028318d1b1ecd015a89924c2706cd8db91165fdb94dfa2f6c472` | idéntico | — | igual al original |
| `instalar.ps1` | `mcp/distribucion/instalar.ps1` | 6017 | `9cb0a141e98a444e5d518ba73632de0c721636908cb0d77d1499764b8112891a` | difiere (commit sha256 ba5dd8932cbd…; el ZIP añade la BOM UTF-8) | — | igual al original |
| `kbweb/web/ficha.js` | `kbweb/web/ficha.js` | 34308 | `c3326dd7815e4bdedfc887fe5bfab7b9196918bf7fb2626d0060c75973e39a9e` | idéntico | — | igual al original |
| `mcp/README.md` | `mcp/README.md` | 37881 | `b85ef131886d2e7f32cec09286fbf74852f833ddd29cd69d00c2908e0633724a` | idéntico | ALIAS_KMS_FIRMA_POC ×1 | `885f8d37bc8a9bbad266dd2a8d08c638944810e46e19804d6383ad011a8b8b9b` |
| `mcp/arrancar.ps1` | `mcp/arrancar.ps1` | 2806 | `06faa3a85f54bc29b5752b7f37d4f80184a3ace30bf94f5c075703c27f2654db` | difiere (commit sha256 f390e4c65438…; el ZIP añade la BOM UTF-8) | — | igual al original |
| `mcp/kortex.py` | `mcp/kortex.py` | 1495 | `9a333616c378ef4fe1af23edb50ba1e9cfbeb817ab8fbcf992f41b67596ff619` | idéntico | — | igual al original |
| `mcp/kortex_mcp/__init__.py` | `mcp/kortex_mcp/__init__.py` | 142 | `c3fdfe20499f45eff2756dce2f1ebfcc10d26d50e9df78f81cdbe622c371e011` | idéntico | — | igual al original |
| `mcp/kortex_mcp/__main__.py` | `mcp/kortex_mcp/__main__.py` | 15397 | `727cc0d059f2b97bb44e1e88a160dc5870e2bd4f5c0ae0025fd60d1e2b8bc13d` | idéntico | — | igual al original |
| `mcp/kortex_mcp/actualizacion.py` | `mcp/kortex_mcp/actualizacion.py` | 35613 | `d0e08e4b6193e80e0beb175d15407ca2abb1d2d9f61e442d20d659d2bf956a1c` | idéntico | CDN_HOST_POC ×1 | `34c531cad4fa1d797fb5a89facdfef8ceb4e05264496f9a67eff27e53f0df92a` |
| `mcp/kortex_mcp/almacen.py` | `mcp/kortex_mcp/almacen.py` | 5095 | `962d06a9c60edd4978df09737b1e3d2ab9b2f988c8bc4bc52eaacc78d2e94f7d` | idéntico | — | igual al original |
| `mcp/kortex_mcp/capacidades.py` | `mcp/kortex_mcp/capacidades.py` | 8377 | `1ddf0e8f629aa2e3d7887ae1d2fbf5cc00289f6f3c9110415b44f93299f036f7` | idéntico | — | igual al original |
| `mcp/kortex_mcp/clave_publica_mcp.pem` | `mcp/kortex_mcp/clave_publica_mcp.pem` | 178 | `11ad689395a23803c7c1d2472afdda6c98671c53df5065c5976f57cb233e0193` | idéntico | CLAVE_PUBLICA_PEM_POC | `830556da1b62c8864ced38e37394185c7a3244ab2d900e4c71cd58b9932226cb` |
| `mcp/kortex_mcp/config.py` | `mcp/kortex_mcp/config.py` | 2674 | `0281ab363613a30691edf6cc63597b9698da6ab995c3f57de0657fe1405178ae` | idéntico | CDN_HOST_POC ×1, API_INGESTA_HOST_POC ×1, POOL_INGESTA_POC ×1, CLIENTE_MCP_POC ×1, CLIENTE_WEB_POC ×1, CDN_HOST_KB_POC ×2, POOL_KB_ANTIGUO_POC ×2, CLIENTE_KB_ANTIGUO_POC ×2 | `6aa9646cb285a97845654a84b33cc8797278d95a9cb7b4ba8e222e5300112fd7` |
| `mcp/kortex_mcp/confirmacion.py` | `mcp/kortex_mcp/confirmacion.py` | 6517 | `e215d00ba7bdb0dfb3e340c068d91da72a63f66cd54998408e9d4f70ecf1ae1e` | idéntico | — | igual al original |
| `mcp/kortex_mcp/credenciales.py` | `mcp/kortex_mcp/credenciales.py` | 6849 | `682127666021e62ddf86f31052d7d8bfa780459b0ddfab0b0525b3afbdd037ff` | idéntico | — | igual al original |
| `mcp/kortex_mcp/ficha.py` | `mcp/kortex_mcp/ficha.py` | 28353 | `394dd93829cf87aac1737da1a440c2015b9dec7ef020f96f0b486fcb0115e6f4` | idéntico | — | igual al original |
| `mcp/kortex_mcp/ficha_funcional.py` | `mcp/kortex_mcp/ficha_funcional.py` | 10772 | `18bcf83b2cb17bac8501bcf3edfbbce6c5309d79f63a5a745077544bbe371ea6` | idéntico | — | igual al original |
| `mcp/kortex_mcp/fichas_revision.py` | `mcp/kortex_mcp/fichas_revision.py` | 329873 | `913632e9e7cc6b2b0fcccdcee143c9a7e60e81ed3440fd60b465ec117b1d1969` | idéntico | — | igual al original |
| `mcp/kortex_mcp/http_local.py` | `mcp/kortex_mcp/http_local.py` | 4467 | `5eb25515f6388c375e566ebde61d9a5c32ec751fbe9b63ec3a4c46eb91cca2a0` | idéntico | — | igual al original |
| `mcp/kortex_mcp/ingesta.py` | `mcp/kortex_mcp/ingesta.py` | 32704 | `b54596f253cc07536364025db5d890501ca721333b712c7caa60a631a8ff1c6a` | idéntico | — | igual al original |
| `mcp/kortex_mcp/kb.py` | `mcp/kortex_mcp/kb.py` | 139481 | `386d40646f5f94ec263ffbbf6b11d401760a524b58bfdbe16c5701c838184950` | idéntico | — | igual al original |
| `mcp/kortex_mcp/kqe.py` | `mcp/kortex_mcp/kqe.py` | 164889 | `fcc6dfafb82562634a3b0c625cc3bc6ce185de0d3f15cc42ee2f79861fcb3b81` | idéntico | — | igual al original |
| `mcp/kortex_mcp/kqe_actuaciones.py` | `mcp/kortex_mcp/kqe_actuaciones.py` | 12391 | `0c02c7e6b80e56bfddd9bac848323eec7d3b3fd423b62a82aaf72eead2fb5fa6` | idéntico | — | igual al original |
| `mcp/kortex_mcp/kqe_compacto.py` | `mcp/kortex_mcp/kqe_compacto.py` | 9273 | `e061c9f47cc21d8e3d25a8eb36ba718dd0255eacfab5e23a211895c3c738aa2b` | idéntico | — | igual al original |
| `mcp/kortex_mcp/kqe_controles.py` | `mcp/kortex_mcp/kqe_controles.py` | 7655 | `5f0559cfa601632e9fcf17a4eb9d7a2809f842a0218931abfbe5cc0ba6f3ebea` | idéntico | — | igual al original |
| `mcp/kortex_mcp/kqe_grupos_expansion.py` | `mcp/kortex_mcp/kqe_grupos_expansion.py` | 18329 | `df6bab7e6659c26223a6c075eb41ce02fecb866ed489e2af8b3f796deda63dde` | idéntico | — | igual al original |
| `mcp/kortex_mcp/prompts/ficha_funcional_v1.md` | `mcp/kortex_mcp/prompts/ficha_funcional_v1.md` | 5095 | `d14449a3b3e1dff5043bfb53b188bab51377628ee5a733ac7badf794feb9f1b4` | idéntico | — | igual al original |
| `mcp/kortex_mcp/prompts/kqe_revisor_agente.md` | `mcp/kortex_mcp/prompts/kqe_revisor_agente.md` | 2586 | `2c167bfbeca5b88d2858af12e939a10eedb5d3e41f317d2a06b5dc1431af06da` | idéntico | — | igual al original |
| `mcp/kortex_mcp/prompts/kqe_revisor_v2.md` | `mcp/kortex_mcp/prompts/kqe_revisor_v2.md` | 14937 | `56562d9df2f0a38fb74e26c897665b0d2c45e1dad727e68dafbb60cce61ec6c0` | idéntico | — | igual al original |
| `mcp/kortex_mcp/prompts/kqe_revisor_v3.md` | `mcp/kortex_mcp/prompts/kqe_revisor_v3.md` | 27678 | `d6de98b2e9b3c6bbb64f691598719002dcbcfdceb3c440a617e97a69ba475cbd` | idéntico | — | igual al original |
| `mcp/kortex_mcp/revision.py` | `mcp/kortex_mcp/revision.py` | 59919 | `685fd45225d557a8ea205119c0b23dda0780e360604e8c39db12e8d9af2ac5e6` | idéntico | — | igual al original |
| `mcp/kortex_mcp/servidor.py` | `mcp/kortex_mcp/servidor.py` | 102570 | `17e4803fa095f3191d3018deba1464f83689492e434491af21f0f7037cde847c` | idéntico | — | igual al original |
| `mcp/kortex_mcp/sesion.py` | `mcp/kortex_mcp/sesion.py` | 16166 | `2f94eeaf6206e3cd35ae7eb8a702a527cb673e895207f1e5bf13d482e7cf365e` | idéntico | — | igual al original |
| `mcp/requirements-fijas.txt` | `mcp/requirements-fijas.txt` | 509 | `77b9ffab134a55460315a68da5380bde3597cacad49e02a344df053651db5738` | idéntico | — | igual al original |
| `mcp/requirements-hashes.txt` | `mcp/requirements-hashes.txt` | 59753 | `8b948814fd08dcd0d400ef1004ae87c37779a5da513c621f59a3bcc52b6b952e` | idéntico | — | igual al original |
| `mcp/requirements.txt` | `mcp/requirements.txt` | 182 | `e834035fe8acaf2a0345f69d033612d3ddf745bcf8a0cb4300d3d5a8c3e6bc14` | idéntico | — | igual al original |

## Contenido no publicable en este repositorio (21/12/2026)

Este repositorio es **público**. Además de no contener secretos, no publica documentación interna de riesgos ni configuración real:
`LIMITES_V1.md` (riesgos residuales de los clientes v1 en los equipos) se retiró del árbol antes de consolidar en `develop` y no viaja
en la versión puente (es documentación, no código de la instalación). Los valores reales de la PoC solo existen en
`continuidad/distribucion.local.json`, ignorado por git. `verificar_origen.py` sigue comprobando el fichero contra el commit literal.
