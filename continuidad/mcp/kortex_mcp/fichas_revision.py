"""Fichas de conocimiento para la revisión de la KB (20/11/2026): la unidad es una ENTIDAD con sus relaciones (entrantes y salientes).

Dos modalidades (24/11/2026: hoy son preajustes de la selección configurable, ver abajo), sobre la confianza REAL de cada elemento
(`confianza`, de entidades y de relaciones):
- PENDIENTE_VALIDAR (ficha A): entidades y relaciones en estado PENDIENTE_VALIDAR (la IA las interpretó y cumplen todos los controles
  automáticos). Falta que una persona las valide: se contrastan, normalmente en bloque.
- OTROS_ESTADOS (ficha B): cualquier otro estado pendiente (SIN_CORROBORAR, SIN_CITA_LITERAL, SIN_EVIDENCIA, FUERA_DE_CATALOGO,
  SIN_VINCULAR, EN_CONFLICTO, nulo o uno nuevo): se revisan con detalle.
Lo VALIDADO (solo lo pone una persona) y lo que ya tiene decisión de una persona no entra (salvo que se pida con incluir_validado);
se enseña como contexto.
Los estados vienen de la KB servida (kbweb_estados, 23/11/2026); los valores antiguos (VALIDADO_AUTO, PROPUESTO, VALIDADO_PERSONA) se
traducen con legado().
Con `entidad` y sin modo: ficha completa de esa entidad (todos sus elementos, cada uno con su confianza).

24/11/2026: generador configurable. Una Seleccion (validada en Seleccion.de) dice qué entra como PREGUNTA: estados (o el preajuste
PENDIENTE = todo lo pendiente, sea cual sea su estado: es lo que sale por defecto), equipos, documentos, lotes de carga, carpetas
(colecciones), desde una fecha, tipos, familias, entidades, origen (BASE / INGESTA / MIXTA), incluir lo ya validado y un tope de
tarjetas. Los filtros se combinan con Y; dentro de una lista, con O. A, B y la ficha completa son preajustes de la misma selección y,
con los mismos datos, dan las mismas fichas que antes. Cada línea enseña su estado («cumple todos los controles», «sin corroborar»…), lo
dudoso va primero y el «Sí» de la tarjeta solo aprueba lo que cumple todos los controles: lo dudoso necesita su respuesta en la línea.
El registro guarda la selección (y el sello la incluye) para que la importación sepa qué se preguntó.

Contexto completo: lo que no entra en la modalidad se enseña igual, marcado como CONTEXTO (sin aprobar ni rechazar; solo se puede
señalar un error). Una relación se revisa en UNA sola tarjeta del lote (la canónica: la punta que está en revisión o, si no, la más
conectada); en la otra punta aparece como referencia. Así no hay dos decisiones de la misma relación ni se pierde ninguna.

02/12/2026: POLÍTICA KQE DE LAS FICHAS (CONTRATO_KQE §13.12). La selección de arriba dice qué es CANDIDATO; lo que de verdad llega a una ficha lo decide
además KQE (vista_politica, POST kqe/fichas/elegibilidad), igual para TODAS las vías (generar, preparar_afirmaciones, previsualizar la ronda,
la ficha conjunta y kqe_preparar_fichas): solo una duda de negocio, una decisión que necesita autorización humana o un control de calibración
registrado. Lo respaldado por la documentación, lo que KQE corrige o investiga, los defectos de plataforma y lo que KQE aún no ha revisado quedan
fuera (como contexto si está conectado a lo que se pregunta). Lo que pasa es siempre una duda: nunca «Revisado por la IA: solo confirmar».

Circuito: generar (HTML autocontenido + registro local con sello HMAC) → la persona responde sin conexión y descarga un JSON →
importar (sello, identificadores, firmas, versión de la KB y choques con otras revisiones; NO escribe en la KB) → previsualizar (qué
decisiones habría que guardar y su impacto, solo con revisor acreditado) → aplicar en dos pasos con las decisiones auditables de siempre.
Las decisiones de entidad y de relación son independientes: aprobar una entidad no aprueba sus relaciones ni rechazar una relación
toca la entidad. Sin modelo: plantillas y datos de la KB; los grupos salen del ámbito y de la familia del catálogo.

24/11/2026: fichas con AFIRMACIONES (opcional). Traducir cada relación a una línea («Contrato es de cliente») se lee como un robot;
lo que aporta Kortex es entender el conocimiento y contárselo al revisor como lo diría una persona. El MCP no llama a ningún modelo:
las afirmaciones las escribe el asistente que lo maneja (Claude Code), en dos pasos:
1. preparar_afirmaciones(): con la MISMA selección que generar(), un borrador local afirmaciones_<lote>.json con, por tarjeta, un
   paquete de contexto pequeño (la entidad, sus mejores descripciones, cada elemento a revisar en palabras llanas con su id y su
   estado, y el contexto ya conocido) y `afirmaciones: []` vacío, más un sello HMAC de la selección y de la versión de la KB.
2. generar(afirmaciones=…): valida el borrador (formato, sello, ids, textos y que todo lo que se revisa quede cubierto) y cada
   tarjeta pregunta por sus afirmaciones («¿Es correcto?» Sí / Parcialmente / No / No lo sé, con su comentario); las líneas técnicas
   pasan a «Qué se valida por debajo» (plegado, a la vista y con sus excepciones). Sin afirmaciones, todo igual que antes.
Al importar, cada respuesta se traduce a los elementos que cubre la afirmación: «Sí» aprueba lo que cumple todos los controles y,
lo que tiene dudas, solo si lo cubre una afirmación de tipo «duda» (la que plantea la duda al revisor: el borrador exige que todo lo
dudoso quede cubierto por una); «No» o «Parcialmente» dejan los elementos POR INTERPRETAR con el texto del revisor, como los matices;
una excepción en la línea manda sobre la afirmación. El registro guarda las afirmaciones (y el sello las incluye).

24/11/2026: COMPARTICIÓN por niveles y CORRECCIONES de usuarios en las mismas tarjetas (CONTRATO_NIVELES.md). preparar_afirmaciones()
recibe las reglas vigentes (p3_kx_nivel.listar) y las correcciones pendientes (p3_feedback_lista pendientes) y añade a cada tarjeta su
«comparticion» (documentos con el nivel detectado, su motivo y sus reglas; cada documento detectado por debajo de 4 sin decisión de una
persona se pregunta en una sola tarjeta) y sus «correcciones» (las que tocan su entidad; las demás, en tarjetas propias «Lo que nos han
corregido»); lo que se pide va en el «anexo» sellado. El asistente escribe afirmaciones con clase «comparticion» (ambito, id, nivel: se
traducen a FIJAR_NIVEL) o «correccion» (feedback: ids), mezcladas con las de siempre; en el HTML no se distinguen. Al importar, el «Sí» de
compartición es FIJAR_NIVEL; el matiz, POR INTERPRETAR con sugerencias (la regla del TEMA si dice «todo lo de X»); una corrección
confirmada o matizada, POR INTERPRETAR (se marcará incorporada); un «No», descartada."""
import copy
import datetime as dt
import hashlib
import hmac
import itertools
import json
import re
import secrets
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from . import almacen
from . import ficha_funcional as FF
from .ficha import FAMILIA, bonito, clave_es, esc, num

FORMATO_RESPUESTAS = "kortex-ficha-respuestas/2"
FORMATO_RESPUESTAS_V1 = "kortex-ficha-respuestas/1"        # fichas solo de relaciones (20/11, primera versión): se siguen importando
FORMATO_FICHA = "kortex-ficha-revision/2"
FORMATO_AFIRMACIONES = "kortex-ficha-afirmaciones/1"     # 24/11/2026: borrador de afirmaciones que rellena el asistente
# 25/11/2026: propuesta de la revisión asistida (revision.py). La ficha la carga con «Cargar respuestas» (lee estado_ficha); NO se
# importa: la validación es el fichero que descarga la persona desde su ficha tras revisarla.
FORMATO_PROPUESTA = "kortex-ficha-propuesta/1"
TIPOS_AFIRMACION = {"confirma": "Kortex lo da por bueno y pide confirmarlo", "duda": "Kortex no está seguro y lo pregunta"}
# 25/11/2026: revisión automática de sentido (segunda pasada de la IA). «correcto»: la IA lo ha comprobado y solo pide confirmarlo;
# «corrige_kortex»: la IA ve un error claro que corrige el equipo Kortex y pide estar de acuerdo. Nunca se aprueba lo que la IA corrige.
REVISION_IA = {"correcto": "Revisado por la IA", "corrige_kortex": "La IA propone corregirlo"}
MAX_AFIRMACION = 400        # caracteres por afirmación
MAX_AFIRMACIONES = 4        # afirmaciones por tarjeta
MAX_DESC_PACK = 240         # paquete de contexto: lo justo para que el asistente redacte sin inventar
MAX_CTX_PACK = 8
# 24/11/2026: afirmaciones de COMPARTICIÓN (niveles 0–4, CONTRATO_NIVELES.md) y de CORRECCIONES de usuarios (feedback), mezcladas con las
# de conocimiento (las de siempre: sin «clase»). Para quien responde son una frase más: mismo formato y mismas opciones.
CLASES_AFIRMACION = {"conocimiento": "qué es y con qué se relaciona (las de siempre; «clase» se puede omitir)",
                     "comparticion": "qué podrá contar Kortex de un tema o documento a otros equipos",
                     "correccion": "lo que alguien corrigió al consultar a Kortex, como un hecho a confirmar"}
NIVELES = (("Confidencial", "Nada. Ni que existe."),
           ("Orientación", "Solo que hay información sobre el tema y qué equipo la tiene (a quién pedirla). Sin contenido."),
           ("General", "Hechos derivados: qué es cada entidad y con qué se relaciona. Sin fragmentos."),
           ("Explicación", "Además, fragmentos, siempre parafraseados por Kortex, sin documento ni equipo de origen."),
           ("Total", "Además, se puede citar el texto y nombrar el documento y el equipo de origen (quien no tiene permiso sigue sin poder abrirlo)."))
AMBITOS_FICHA = ("DOC", "ENTITY", "COLL", "TEAM")          # AREA y CONTRACT, solo por operar_kb (la KB no sabe qué área o contrato tiene un documento)
MAX_COMPARTICION = 3        # afirmaciones de compartición por tarjeta
MAX_CORR_TARJETA = 6        # correcciones por tarjeta (en la de una entidad y en cada «Lo que nos han corregido»)
MAX_DOCS_COMP = 10          # documentos con su nivel por tarjeta
PROPIA = "KX-CORRECCIONES"  # tarjetas propias de correcciones: KX-CORRECCIONES-1, -2…
TITULO_PROPIA = "Lo que nos han corregido"
FB_ID = re.compile(r"fb_[a-z0-9]{20}")
_JERGA = re.compile(r"\bnivel(?:es)?\s*[0-4]\b|\b(?:ENTITY|DOC|COLL|TEAM|CONTRACT|AREA)\b")
MODOS = {"PENDIENTE_VALIDAR": "Pendiente de validar (cumple todos los controles)", "OTROS_ESTADOS": "Pendiente con dudas (resto de estados)",
         "VALIDADO_AUTO": "Pendiente de validar (cumple todos los controles)", "NO_VALIDADO_AUTO": "Pendiente con dudas (resto de estados)",
         "COMPLETA": "Ficha completa", "PENDIENTE": "Todo lo pendiente", "SELECCION": "Selección a medida"}
CORTO = {"PENDIENTE_VALIDAR": "A", "OTROS_ESTADOS": "B", "COMPLETA": "C", "VALIDADO_AUTO": "A", "NO_VALIDADO_AUTO": "B",   # estas dos: fichas anteriores
         "PENDIENTE": "P", "SELECCION": "S"}                 # 24/11/2026: todo lo pendiente (por defecto) y estados a medida
RESP_ENT = {
    "CORRECTA": "Sí, está bien identificada", "CORREGIR_NOMBRE": "El nombre no es correcto", "CORREGIR_TIPO": "El tipo no es correcto",
    "DUPLICADO": "Es la misma que otra entidad", "INCORRECTA": "No es una entidad válida", "PARCIAL": "Hay que matizarla", "SIN_INFORMACION": "No lo sé",
    "FUERA_DE_AMBITO": "No es de mi ámbito", "SIN_REVISAR": "Sin revisar"}
RESP_REL = {
    "CORRECTA": "Sí", "PARCIAL": "Hay que matizarla", "INCORRECTA": "No es cierta", "OTRO_TIPO": "Es otro tipo de relación",
    "DIRECCION": "La dirección está al revés", "SIN_INFORMACION": "No lo sé", "FUERA_DE_AMBITO": "No es de mi ámbito", "SIN_REVISAR": "Sin revisar"}
RESP = {"ENT": RESP_ENT, "REL": RESP_REL}
RESPUESTAS = RESP_REL                                         # nombre de la primera versión
CON_CAMBIO = {"PARCIAL", "INCORRECTA", "OTRO_TIPO", "DIRECCION", "CORREGIR_NOMBRE", "CORREGIR_TIPO", "DUPLICADO"}
PIDE_MOTIVO = {"PARCIAL", "INCORRECTA"}
MANUALES = {"PARCIAL", "OTRO_TIPO", "DIRECCION", "DUPLICADO"}  # 23/11/2026: ya no quedan a mano: dirección, otro tipo y duplicado se aplican
# (INVERTIR_RELACION, CORREGIR_RELACION, FUSIONAR_ENTIDADES); los matices van «por interpretar» con sugerencias para que Claude proponga lo bueno
RESPUESTAS_CONJUNTO = {"SI": "Sí", "PARCIAL": "Parcialmente", "NO": "No", "SIN_INFORMACION": "No lo sé", "FUERA_DE_AMBITO": "No es de mi ámbito", "": "Sin responder"}
MAX_POR_FICHA = 40          # elementos a revisar por HTML (entidades + relaciones): lo que una persona revisa de una sentada
MIN_BLOQUE = 4              # temas con menos elementos se juntan en «Varios temas» del mismo ámbito
MAX_TEXTO = 2000
SIN_AMBITO = "Sin ámbito asignado"
FAMILIAS = {**FAMILIA, "AMB_APL": "Ámbitos de aplicación"}
# Estados (copia de kbweb_estados: el MCP no lleva el código de la web). Si la KB servida publica catalogos.estados, mandan sus etiquetas.
ESTADOS = {"VALIDADO": "Validado", "PENDIENTE_VALIDAR": "Pendiente de validar", "SIN_CORROBORAR": "Sin corroborar", "SIN_CITA_LITERAL": "Sin cita literal",
           "SIN_EVIDENCIA": "Deducido sin evidencia", "FUERA_DE_CATALOGO": "Fuera del catálogo", "SIN_VINCULAR": "Sin vincular", "EN_CONFLICTO": "En conflicto"}
_ESTADO_ANTIGUO = {"VALIDADO_PERSONA": "VALIDADO", "VALIDADO_AUTO": "PENDIENTE_VALIDAR"}


def legado(valor, motivos=()) -> str:
    """Estado actual a partir de un valor antiguo de «confianza» (PROPUESTO se resuelve por sus motivos). Un estado nuevo pasa tal cual."""
    v = str(valor or "")
    if v in ESTADOS or (v and v not in _ESTADO_ANTIGUO and v != "PROPUESTO"):
        return v
    if v in _ESTADO_ANTIGUO:
        return _ESTADO_ANTIGUO[v]
    m = " ".join(str(x) for x in motivos or []).lower()
    if "fuera del catálogo" in m:
        return "FUERA_DE_CATALOGO"
    if "mapear" in m:
        return "SIN_VINCULAR"
    if "hipótesis" in m or "ruta o nombre" in m:
        return "SIN_EVIDENCIA"
    if "sin cita literal" in m:
        return "SIN_CITA_LITERAL"
    return "SIN_CORROBORAR"


def estado_txt(v) -> str:
    return ESTADOS.get(legado(v)) or str(v or "Sin estado")


# 24/11/2026: lo que pasa todos los controles (o ya validó una persona) se puede aprobar con el «Sí» de la tarjeta; lo demás tiene dudas
CONTROLADOS = {"PENDIENTE_VALIDAR": "cumple todos los controles", "VALIDADO": "validado"}


def estado_de(x) -> str:
    return legado(x.get("confianza"), x.get("confianza_motivos"))


def dudosa(x) -> bool:
    """30/11/2026 (v2.1, F5): también lo que está en CONTRADICCIÓN (el mismo hecho que una persona rechazó o corrigió en una ficha) o en
    CUARENTENA (conflicto de reconciliación de la migración v2, `conflicto_v2`): nunca va a «Revisado por la IA: solo confirmar».
    01/12/2026 (KQE v2, §13.4): y lo que tiene una calidad KQE NEGATIVA (calidad_kqe).
    02/12/2026 (política de fichas, §13.12): y TODO lo que la política KQE deja llegar a una ficha (`_politica_kqe`): es una duda de negocio, una
    decisión que necesita autorización o un control de calibración; nunca «Revisado por la IA: solo confirmar»."""
    return (estado_de(x) not in CONTROLADOS or bool(x.get("_contradiccion") or x.get("conflicto_v2") or x.get("_cambio_material"))
            or calidad_kqe(x) in CALIDAD_NEGATIVA or bool(x.get("_politica_kqe")))


# 01/12/2026 (KQE v2, F3/F4): la calidad KQE de un objeto. Sale del campo `q` que la proyección añade a cada entidad y relación (agente CONSUMO:
# la peor etiqueta entre los ámbitos) o, para las fichas de KQE, de la que trae POST runs/{id}/fichas (que lee KQE#QS o, si no, KQE#Q), puesta
# con con_calidad_kqe() mientras se genera. Solo marca como dudoso: no cambia el HTML ni el sello.
CALIDAD_NEGATIVA = ("EN_CONFLICTO", "NO_RESPALDADO", "FUENTE_RETIRADA", "INSUFICIENTE", "PENDIENTE_REVISION")
_CALIDAD_KQE: dict = {}


def calidad_kqe(x) -> str | None:
    q = x.get("q") if isinstance(x, dict) else None
    if isinstance(q, dict):
        q = q.get("e")
    if q:
        return str(q)
    oid = (x or {}).get("entidad_id") or (x or {}).get("relacion_id")
    return _CALIDAD_KQE.get(oid) if oid else None


class con_calidad_kqe:                                           # noqa: N801 — se usa como «with con_calidad_kqe(mapa):»
    """Mientras dura, dudosa() ve también estas etiquetas {objeto_id: etiqueta} (las de la selección de KQE)."""

    def __init__(self, mapa):
        self.mapa = {str(k): str(v) for k, v in (mapa or {}).items() if k and v}

    def __enter__(self):
        self.antes = dict(_CALIDAD_KQE)
        _CALIDAD_KQE.update(self.mapa)
        return self

    def __exit__(self, *exc):
        _CALIDAD_KQE.clear()
        _CALIDAD_KQE.update(self.antes)
        return False


REVISION_TXT = {"APROBADA": "Aprobada", "CORREGIDA": "Corregida", "RECHAZADA": "Rechazada"}
AVISOS_TXT = {"DE_UNA_PASADA_ANTERIOR": "Se conserva de un análisis anterior del mismo documento.",
              "DECIDIDA_EN_LA_REVISION_DE_LA_BASE": "Viene de una decisión de la revisión del Excel base."}
PROCEDENCIA = {"BASE_EXCEL": "Excel base (catálogo)", "INGESTA": "Documentos de la ingesta", "BASE_EXCEL+INGESTA": "Excel base y documentos de la ingesta"}
MOTIVO_TXT = {"sin cita literal exacta": "la cita no aparece literalmente en el documento"}
VERBOS = {"FORMA_PARTE_DE": ("forma parte de", "formar parte de"), "PRODUCE": ("produce", "producir"),
          "CONSUME": ("utiliza como entrada", "utilizar como entrada"), "MIDE": ("mide", "medir"), "INTEGRA_CON": ("se integra con", "integrarse con"),
          "SOPORTA": ("da soporte a", "dar soporte a"), "GESTIONA": ("gestiona", "gestionar"), "UTILIZA": ("utiliza", "utilizar"),
          "EJECUTA": ("ejecuta", "ejecutar"), "INTERACTUA_CON": ("interactúa con", "interactuar con"),
          "RESPONSABLE_DE": ("es responsable de", "ser responsable de"), "REQUIERE": ("requiere", "requerir"), "AFECTA_A": ("afecta a", "afectar a"),
          "DEPENDE_DE": ("depende de", "depender de")}


# solo para mostrar (el catálogo no cambia): los tipo_id sin tildes ni preposiciones se leen mal en una ficha para negocio
TIPO_TXT = {"ACTIVO_FISICO": "Activo físico", "APLICACION": "Aplicación", "CAPACIDAD_NEGOCIO": "Capacidad de negocio", "CAPACIDAD_TECNICA": "Capacidad técnica",
            "COMPONENTE_SOFTWARE": "Componente de software", "CONJUNTO_DATOS": "Conjunto de datos", "METRICA": "Métrica", "MODULO": "Módulo",
            "OBJETO_NEGOCIO": "Objeto de negocio", "PAIS_REGION": "País o región", "SOCIEDAD_GRUPO": "Sociedad del grupo", "SOLICITUD_CAMBIO": "Solicitud de cambio",
            "TECNOLOGIA": "Tecnología"}


def tipo_txt(t) -> str:
    return TIPO_TXT.get(t) or bonito(t)


class ErrorFicha(Exception):
    pass


def ahora_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def modo_de(v, permitir_completa=False) -> str:
    k = re.sub(r"[^A-Z]+", "_", str(v or "").upper()).strip("_")
    if k in ("A", "PENDIENTE_VALIDAR", "PENDIENTE_DE_VALIDAR", "VALIDADO_AUTO", "VALIDADAS_AUTO", "VALIDACION_AUTOMATICA"):
        return "PENDIENTE_VALIDAR"
    if k in ("B", "OTROS_ESTADOS", "RESTO", "RESTO_DE_ESTADOS", "CON_DUDAS", "NO_VALIDADO_AUTO", "NO_VALIDADAS_AUTO", "DISTINTO_DE_VALIDADO_AUTO"):
        return "OTROS_ESTADOS"
    if k in ("P", "PENDIENTE", "PENDIENTES", "TODO_LO_PENDIENTE", "TODOS_LOS_PENDIENTES"):     # 24/11/2026: el preajuste por defecto
        return "PENDIENTE"
    if permitir_completa and k in ("", "C", "COMPLETA", "TODO", "TODOS"):
        return "COMPLETA"
    raise ErrorFicha("Modo no admitido: usa PENDIENTE (todo lo pendiente, por defecto), PENDIENTE_VALIDAR (ficha A) u OTROS_ESTADOS (ficha B)"
                     + ("." if not permitir_completa else "; sin modo, con una entidad, sale su ficha completa."))


def entra_en_modo(x, modo) -> bool:
    """El estado real decide (23/11/2026). A: PENDIENTE_VALIDAR. B: cualquier otro estado pendiente (incluidos nulo y desconocidos).
    VALIDADO nunca: solo lo pone una persona y ya no está pendiente."""
    e = legado(x.get("confianza"), x.get("confianza_motivos"))
    if modo == "COMPLETA":
        return True
    if e == "VALIDADO":
        return False
    if modo == "PENDIENTE":
        return True
    return e == "PENDIENTE_VALIDAR" if modo == "PENDIENTE_VALIDAR" else e != "PENDIENTE_VALIDAR"


DECIDIDO = {"APROBADA", "CORREGIDA", "RECHAZADA"}


def decidido(ix, oid) -> bool:
    """Una persona ya decidió sobre este elemento (aprobó, corrigió o rechazó): no vuelve a revisión; se enseña como contexto."""
    return (ix.rev.get(oid) or {}).get("estado") in DECIDIDO


def firma(rel) -> str:
    """Lo revisado de una relación: puntas, tipo y citas. Si cambia, la respuesta ya no vale.
    26/11/2026: en la vista acotada a un equipo (acotar) la firma es la de la relación completa en la KB (la que vigila la importación)."""
    if rel.get("_firma"):
        return rel["_firma"]
    return _firma_rel(rel.get("relacion_id"), rel.get("origen"), rel.get("tipo_id"), rel.get("destino"), _pares(rel))


def firma_ent(e) -> str:
    """Lo revisado de una entidad: identificador, nombre, tipo y alias."""
    if e.get("_firma"):
        return e["_firma"]
    return _firma_ent(e.get("entidad_id"), e.get("nombre"), e.get("tipo_id"), e.get("alias") or [])


# 27/11/2026 (v2): las firmas, por partes, para poder reconocer más tarde el objeto ORIGINAL que se revisó (ver reconstruir_original)
def _pares(rel) -> list:
    return sorted([str(e.get("cita") or ""), str(e.get("doc_id") or "")] for e in rel.get("evidencias") or [])


def _firma_rel(rid, origen, tipo, destino, pares) -> str:
    base = json.dumps([rid, origen, tipo, destino, sorted(pares)], ensure_ascii=False)
    return hashlib.sha256(base.encode()).hexdigest()[:16]


def _firma_ent(eid, nombre, tipo, alias) -> str:
    base = json.dumps([eid, nombre, tipo, sorted(alias)], ensure_ascii=False)
    return hashlib.sha256(base.encode()).hexdigest()[:16]


def _h_par(p) -> str:
    """Huella de una evidencia (cita, documento): el registro la guarda en vez de la cita (nada de contenido de documentos)."""
    return hashlib.sha256(json.dumps([str(p[0]), str(p[1])], ensure_ascii=False).encode()).hexdigest()[:16]


def original_de(ix, obj, clase) -> dict | None:
    """27/11/2026 (v2): lo que se revisó de un elemento, para reconocerlo después aunque cambie su id o su evidencia: relación = puntas,
    tipo y la HUELLA de cada evidencia (sin citas); entidad = nombre, tipo y alias. Siempre del objeto COMPLETO de la KB (el de la firma)."""
    if clase == "REL":
        r = ix.rel.get(obj)
        return None if r is None else {"o": r.get("origen"), "t": r.get("tipo_id"), "d": r.get("destino"), "ev": sorted(_h_par(p) for p in _pares(r))}
    e = ix.ent.get(obj)
    return None if e is None else {"n": e.get("nombre"), "t": e.get("tipo_id"), "al": sorted(str(a) for a in e.get("alias") or [])}


def firma_de(ix, obj, clase):
    x = (ix.ent if clase == "ENT" else ix.rel).get(obj)
    return None if x is None else (firma_ent(x) if clase == "ENT" else firma(x))


def limpio(v, n=MAX_TEXTO) -> str:
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(v or "")).strip()
    return t[:n]


# ====================================================================== índice de la KB servida
class Indice:
    def __init__(self, D, revisado=None):
        g = D.get("grafo") or {}
        self.D = D
        self.nodos = {n["id"]: n for n in g.get("nodos") or []}
        self.ent = {e["entidad_id"]: e for e in D.get("entidades") or []}
        self.rel = {r["relacion_id"]: r for r in D.get("relaciones") or []}
        self.doc = {d["doc_id"]: d for d in D.get("documentos") or []}
        self.amb = {n["id"]: n.get("etiqueta") or n["id"] for n in self.nodos.values() if n.get("clase") == "AMBITO"}
        self.amb_de = {}
        for a in g.get("aristas") or []:
            if a.get("clase") == "AMBITO_ENTIDAD":
                self.amb_de.setdefault(a["origen"], []).append(self.amb.get(a["destino"]) or a["destino"])
        self.rev = revisado or {}
        self.de = {}                                            # entidad → relaciones (entrantes y salientes)
        for r in self.rel.values():
            for k in dict.fromkeys((r["origen"], r["destino"])):
                self.de.setdefault(k, []).append(r["relacion_id"])
        self.dups = {}                                          # entidad → [(DUP|a|b, la otra)]
        for d in D.get("posibles_duplicados") or []:
            did = f"DUP|{d['entidad_a']}|{d['entidad_b']}"
            self.dups.setdefault(d["entidad_a"], []).append((did, d["entidad_b"]))
            self.dups.setdefault(d["entidad_b"], []).append((did, d["entidad_a"]))
        self.tipos = sorted({e.get("tipo_id") for e in self.ent.values() if e.get("tipo_id") and e.get("tipo_id") != "PROCESO_HPUM"})
        cat = ((D.get("catalogos") or {}).get("estados") or {}).get("estados") or []
        self.etiquetas = {**ESTADOS, **{x["id"]: x.get("etiqueta") or x["id"] for x in cat if isinstance(x, dict) and x.get("id")}}
        self.tipos_rel = sorted({r.get("tipo_id") for r in self.rel.values() if r.get("tipo_id")} | set(VERBOS))
        # 02/12/2026 (política de fichas): quien tiene sesión con la KB (kb.py) pone aquí la función que dice qué objetos pueden preguntarse a un
        # equipo (POST kqe/fichas/elegibilidad); sin ella (pruebas y usos locales) no se filtra. Ver vista_politica().
        self.politica_kqe = None

    def estado_txt(self, v) -> str:
        return self.etiquetas.get(legado(v)) or str(v or "Sin estado")

    def es_hpum(self, oid) -> bool:
        return (self.nodos.get(oid) or {}).get("clase") == "HPUM" or str(oid).startswith("HPUM:")

    def nombre(self, oid) -> str:
        if oid in self.ent:
            p = ((self.rev.get(oid) or {}).get("parametros") or {})
            return p.get("nombre") or self.ent[oid].get("nombre") or oid
        n = self.nodos.get(oid) or {}
        if n.get("clase") == "HPUM":
            return str((n.get("propiedades") or {}).get("ruta") or n.get("etiqueta") or oid).split(" > ")[-1]
        return n.get("etiqueta") or oid

    def tipo(self, oid) -> str:
        if oid in self.ent:
            p = ((self.rev.get(oid) or {}).get("parametros") or {})
            return tipo_txt(p.get("tipo_id") or self.ent[oid].get("tipo_id"))
        n = self.nodos.get(oid) or {}
        if n.get("clase") == "HPUM":
            ruta = str((n.get("propiedades") or {}).get("ruta") or "").split(" > ")[:-1]
            return f"Proceso HPUM {n.get('nivel') or ''}".strip() + (" · " + " › ".join(ruta) if ruta else "")
        return bonito(n.get("clase") or "")

    def ambitos(self, oid) -> list:
        if oid in self.ent:
            return list(self.amb_de.get(oid) or [])
        n = self.nodos.get(oid) or {}
        return [self.amb.get(a) or a for a in n.get("ambitos") or []]

    def ambitos_rel(self, r) -> list:
        return list(dict.fromkeys(self.ambitos(r["origen"]) + self.ambitos(r["destino"])))

    def bloque_ent(self, oid) -> str:
        if oid not in self.ent:
            return "Procesos HPUM" if self.es_hpum(oid) else "Otras"
        f = self.ent[oid].get("familia")
        return FAMILIAS.get(f) or bonito(f or "OTRA")

    def doc_nombre(self, d) -> str:
        return (self.doc.get(d) or {}).get("nombre") or (self.nodos.get(d) or {}).get("etiqueta") or str(d)

    def describir(self, obj, clase) -> str:
        if clase == "ENT":
            return f"{self.nombre(obj)} ({self.tipo(obj)})" if obj in self.ent else obj
        r = self.rel.get(obj)
        return f"{self.nombre(r['origen'])} ─ {r.get('tipo_id')} ▸ {self.nombre(r['destino'])}" if r else obj


# ====================================================================== selección
def entidades_de_sistema(ix: Indice, sistema) -> list:
    """Entidades que encajan con el nombre o alias dado: igual, o el nombre empieza por él («SIRR» → SIRR, SIRR 4P, SIRR Balances)."""
    q = norm(sistema)
    if not q:
        return []
    out = []
    for eid, e in ix.ent.items():
        nombres = [norm(x) for x in [e.get("nombre"), ix.nombre(eid), *(e.get("alias") or [])] if x]
        if eid == sistema or any(n == q or n.startswith(q + " ") for n in nombres):
            out.append(eid)
    return out


def _ambito(ix, ambito):
    amb = next((v for v in ix.amb.values() if norm(v) == norm(ambito)), None) or next((v for v in ix.amb.values() if norm(ambito) in norm(v)), None)
    if not amb and norm(ambito) != norm(SIN_AMBITO):
        raise ErrorFicha(f"No hay ningún ámbito «{ambito}». Ámbitos de la KB: {', '.join(sorted(ix.amb.values()))}.")
    return amb or SIN_AMBITO


def seleccionar(ix: Indice, modo, ambito=None, entidad=None):
    """Lo que entra en revisión: (entidades, relaciones, filtro, entidades pedidas). Sin modo y con entidad: ficha completa.
    Forma de antes (A, B o completa, con ámbito y entidad); 24/11/2026: es un preajuste de elegir()."""
    m = modo_de(modo, permitir_completa=bool(entidad))
    return elegir(ix, Seleccion.de(modo=m, ambito=ambito, entidad=entidad))


# ====================================================================== selección configurable (24/11/2026)
ORIGEN = {"BASE": "BASE", "BASE_EXCEL": "BASE", "EXCEL": "BASE", "INGESTA": "INGESTA", "DOCUMENTOS": "INGESTA", "MIXTA": "MIXTA",
          "BASE_EXCEL_INGESTA": "MIXTA", "DECISION": "DECISION", "PERSONA": "DECISION"}
ORIGEN_TXT = {"BASE": "Excel base", "INGESTA": "documentos de la ingesta", "MIXTA": "Excel base y documentos", "DECISION": "creado por una persona"}
_ANTIGUOS = ("PENDIENTE_VALIDAR", "OTROS_ESTADOS", "COMPLETA")


def _clave(v) -> str:
    return norm(v).replace(" ", "_").upper()


def _lista(v) -> tuple:
    xs = [v] if isinstance(v, (str, int)) else list(v or [])
    return tuple(dict.fromkeys(str(x).strip() for x in xs if str(x if x is not None else "").strip()))


def origen_de(x) -> str:
    k = _clave(x.get("origen_dato"))
    return ORIGEN.get(k, k)


@dataclass(frozen=True)
class Seleccion:
    """Qué entra en una ficha como PREGUNTA. modo: PENDIENTE (todo lo pendiente, por defecto) · PENDIENTE_VALIDAR (ficha A) ·
    OTROS_ESTADOS (ficha B) · COMPLETA (todo de unas entidades) · SELECCION (los `estados` indicados). Lo demás es filtro (Y entre
    filtros, O dentro de cada lista). Se construye y se valida solo con Seleccion.de()."""
    modo: str = "PENDIENTE"
    estados: tuple = ()
    ambito: str = ""
    equipos: tuple = ()
    colecciones: tuple = ()
    documentos: tuple = ()
    lotes: tuple = ()
    desde: str = ""
    tipos: tuple = ()
    familias: tuple = ()
    entidades: tuple = ()
    origen: tuple = ()
    incluir_validado: bool = False
    max_tarjetas: int = 0
    conjunta: bool = False          # 26/11/2026: ficha CONJUNTA de dos o más equipos: solo lo que respaldan documentos de varios de ellos
    objetos: tuple = ()             # 27/11/2026 (v2): ids exactos de entidades y relaciones (regenerar SOLO lo que hay que revisar otra vez)
    # 01/12/2026 (KQE v2, R4): conceptos de la ficha (título y orden) y, para los elementos dec_* y PSET|…, sus objetos de la KB
    grupos: tuple = ()              # ((título, (ids…)), …): las tarjetas se ordenan y titulan por concepto (no cambia el HTML)
    propuestas: tuple = ()          # ((dec_…|PSET|…, (ids…)), …)

    @classmethod
    def de(cls, modo=None, estados=None, ambito=None, entidad=None, entidades=None, equipos=None, colecciones=None, carpetas=None, documentos=None,
           lotes=None, desde=None, tipos=None, familias=None, origen=None, incluir_validado=False, max_tarjetas=None, sistema=None, conjunta=False,
           objetos=None, grupos=None, propuestas=None):
        """Valida lo que se pide (sin mirar la KB: lo que depende de ella se resuelve en elegir()). Sin modo ni estados: todo lo pendiente;
        con `entidad` (la de siempre) y sin modo: su ficha completa."""
        entidad = entidad or sistema
        ents = _lista(_lista(entidades) + ((entidad,) if entidad else ()))
        est = _lista(estados)
        if modo and est:
            raise ErrorFicha("Usa «modo» (A, B, completa o pendiente) o «estados», no los dos a la vez.")
        incluir = bool(incluir_validado)
        if est:
            claves = [_clave(e) for e in est]
            if claves == ["PENDIENTE"] or claves == ["PENDIENTES"] or claves == ["TODO_LO_PENDIENTE"]:
                m, est = "PENDIENTE", ()
            else:
                vistos = []
                for k in claves:
                    if k in ("PENDIENTE", "PENDIENTES", "TODO_LO_PENDIENTE"):
                        raise ErrorFicha("«PENDIENTE» ya es todo lo pendiente: no lo mezcles con otros estados.")
                    if k == "PROPUESTO":
                        raise ErrorFicha("PROPUESTO ya no es un estado de la KB: usa SIN_CORROBORAR, SIN_CITA_LITERAL, SIN_EVIDENCIA, FUERA_DE_CATALOGO, "
                                         "SIN_VINCULAR o EN_CONFLICTO.")
                    if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,40}", k):
                        raise ErrorFicha(f"Estado no válido: «{k}».")
                    vistos.append("SIN_ESTADO" if k in ("SIN_ESTADO", "NULO", "NINGUNO") else legado(k))
                est, m = tuple(dict.fromkeys(vistos)), "SELECCION"
                incluir = incluir or "VALIDADO" in est
        else:
            m = modo_de(modo, permitir_completa=bool(ents)) if modo else ("COMPLETA" if entidad else "PENDIENTE")
        if m == "COMPLETA" and not ents:
            raise ErrorFicha("La ficha completa es de una entidad: indica cuál (entidad=…).")
        d = str(desde or "").strip()
        if d:
            try:
                dt.date.fromisoformat(d[:10])
                if len(d) > 10:
                    dt.datetime.fromisoformat(d.replace("Z", "+00:00"))
            except ValueError:
                raise ErrorFicha(f"«desde» tiene que ser una fecha ISO, p. ej. 2026-11-19 (me llega «{d[:40]}»).") from None
        ori = []
        for o in _lista(origen):
            if _clave(o) not in ORIGEN:
                raise ErrorFicha(f"Origen no admitido: «{o}». Usa BASE (Excel base), INGESTA (documentos) o MIXTA (los dos).")
            ori.append(ORIGEN[_clave(o)])
        if isinstance(max_tarjetas, bool):
            raise ErrorFicha("max_tarjetas tiene que ser un número entero positivo.")
        try:
            tope = int(max_tarjetas or 0)
        except (TypeError, ValueError):
            raise ErrorFicha("max_tarjetas tiene que ser un número entero positivo.") from None
        if tope < 0:
            raise ErrorFicha("max_tarjetas tiene que ser un número entero positivo.")
        if conjunta and len(_lista(equipos)) < 2:
            raise ErrorFicha("La ficha conjunta es de dos o más equipos: indica equipos=[«A», «B»] (lo que respaldan documentos de varios de ellos).")
        objs = _lista(objetos)
        raros = [o for o in objs if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_:|.>\- ]{0,199}", o)]
        if raros:
            raise ErrorFicha(f"«objetos» son ids de entidades o relaciones de la KB (ENT-…, B-…, REL-…, EK-…, HK-…); no vale «{raros[0][:60]}».")
        return cls(modo=m, estados=est, ambito=str(ambito or "").strip(), equipos=_lista(equipos), colecciones=_lista(_lista(colecciones) + _lista(carpetas)),
                   documentos=_lista(documentos), lotes=_lista(lotes), desde=d, tipos=tuple(dict.fromkeys(_clave(t) for t in _lista(tipos))),
                   familias=_lista(familias), entidades=ents, origen=tuple(dict.fromkeys(ori)), incluir_validado=incluir and m != "COMPLETA", max_tarjetas=tope,
                   conjunta=bool(conjunta), objetos=objs, grupos=_grupos_de(grupos), propuestas=_propuestas_de(propuestas))

    def a_dict(self) -> dict:
        return {k: (list(v) if isinstance(v, tuple) else v) for k, v in asdict(self).items() if k == "modo" or v not in ((), "", 0, False)}

    def huella(self) -> str:
        return hashlib.sha256(json.dumps(self.a_dict(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]

    def sin_grupos(self) -> "Seleccion":
        """01/12/2026 (KQE v2, R4): la misma selección sin los conceptos. Los grupos solo ordenan y titulan las tarjetas (no cambian qué se
        pregunta), así que el borrador de afirmaciones se sella con esta: el mismo borrador vale con grupos y sin ellos."""
        return replace(self, grupos=()) if self.grupos else self

    def antigua(self) -> bool:
        """Lo mismo que se podía pedir antes (A, B o completa, con ámbito y entidad): da las mismas fichas e identificadores que entonces."""
        return self.modo in _ANTIGUOS and not (self.equipos or self.colecciones or self.documentos or self.lotes or self.desde or self.tipos
                                               or self.familias or self.origen or self.incluir_validado or self.max_tarjetas or self.objetos
                                               or self.grupos or self.propuestas)

    def pregunta_estado(self, x) -> bool:
        if self.modo == "COMPLETA":
            return True
        e = estado_de(x)
        if e == "VALIDADO":
            return self.incluir_validado
        if self.modo == "SELECCION":
            return e in self.estados or ("SIN_ESTADO" in self.estados and not x.get("confianza"))
        return entra_en_modo(x, self.modo)


ID_ELEMENTO = re.compile(r"[A-Za-z0-9][A-Za-z0-9_:|.>\- ]{0,199}")
MAX_GRUPOS = 60


def _grupos_de(v) -> tuple:
    """01/12/2026 (KQE v2, R4): [{titulo, objetos: [ids]}] (o [(titulo, ids)]) → ((titulo, (ids…)), …), en su orden. Sin grupos, ()."""
    if not v:
        return ()
    if not isinstance(v, (list, tuple)) or len(v) > MAX_GRUPOS:
        raise ErrorFicha(f"«grupos» es una lista (hasta {MAX_GRUPOS}) de {{titulo, objetos}}.")
    out = []
    for i, g in enumerate(v, 1):
        if isinstance(g, dict):
            t, xs = g.get("titulo"), g.get("objetos")
        elif isinstance(g, (list, tuple)) and len(g) == 2:
            t, xs = g
        else:
            t, xs = None, None
        t = re.sub(r"\s+", " ", limpio(t, 160))
        ids = _lista(xs)
        if not t or not ids or any(not ID_ELEMENTO.fullmatch(o) for o in ids):
            raise ErrorFicha(f"grupo {i}: hace falta un título y los ids de sus elementos.")
        out.append((t, ids))
    return tuple(out)


def _propuestas_de(v) -> tuple:
    """{dec_…|PSET|…: [ids de la KB]} → ((id, (ids…)), …), ordenado. Los objetos de una propuesta o de un conjunto de decisión."""
    if not v:
        return ()
    if not isinstance(v, dict) or len(v) > 300:
        raise ErrorFicha("«propuestas» es un diccionario {dec_…|PSET|…: [ids]} (hasta 300).")
    out = []
    for k, xs in sorted(v.items()):
        k = str(k)
        if not re.fullmatch(r"dec_[0-9a-f]{12}|PSET\|[0-9a-f]{12}", k):
            raise ErrorFicha(f"«propuestas»: «{k[:40]}» no es una propuesta (dec_…) ni un conjunto (PSET|…).")
        ids = _lista(xs)[:200]
        if any(not ID_ELEMENTO.fullmatch(o) for o in ids):
            raise ErrorFicha(f"«propuestas»: ids no válidos en {k}.")
        out.append((k, ids))
    return tuple(out)


def objetos_propuesta(ix, did) -> list:
    """Los elementos de la KB a los que se refiere una propuesta pendiente (la KB servida trae «propuestas_asistente» en cada objeto)."""
    out = []
    for dic in (ix.ent, ix.rel):
        for k, x in dic.items():
            if any(isinstance(p, dict) and p.get("decision") == did for p in x.get("propuestas_asistente") or []):
                out.append(k)
    return sorted(out)


def expandir_objetos(ix, sel) -> tuple[set, dict, list]:
    """Los `objetos` de la selección como elementos de la KB: DUP|a|b → a, b; dec_* y PSET|… → sus objetos (los de `propuestas` o, para
    dec_*, los que trae la KB). (ids, {dec_…|PSET|…: [ids en la KB]}, [ids sin elementos])."""
    exp = dict(sel.propuestas)
    out, de, sin = set(), {}, []
    for o in sel.objetos:
        if o.startswith(("dec_", "PSET|")):
            xs = list(exp.get(o) or (objetos_propuesta(ix, o) if o.startswith("dec_") else []))
            xs = [p for x in xs for p in (x.split("|")[1:] if x.startswith("DUP|") and x.count("|") == 2 else [x])]
            en_kb = sorted({x for x in xs if x in ix.ent or x in ix.rel})
            if en_kb:
                de[o] = en_kb
                out |= set(en_kb)
            else:
                sin.append(o)
        elif o.startswith("DUP|") and o.count("|") == 2:
            out |= set(o.split("|")[1:])
        else:
            out.add(o)
    return out, de, sin


def docs_de(x) -> set:
    """Documentos que respaldan una entidad o una relación (los suyos, las descripciones, las menciones y las citas)."""
    s = set(x.get("documentos") or [])
    for k in ("descripciones", "menciones", "evidencias"):
        s |= {y.get("doc_id") for y in x.get(k) or [] if isinstance(y, dict)}
    return {d for d in s if d}


def _ubic(d) -> dict:
    return d.get("ubicacion") if isinstance(d.get("ubicacion"), dict) else {}


def doc_equipo(d) -> list:
    return [x for x in (d.get("equipo"), d.get("team_id"), d.get("equipo_nombre")) if x]


def doc_coleccion(d) -> list:
    u = _ubic(d)
    return [x for x in (d.get("coleccion"), d.get("collection_id"), (u.get("metadatos") or {}).get("coleccion")) if x]


def doc_carpetas(d) -> list:
    return list(_ubic(d).get("carpetas") or d.get("carpetas") or [])


def doc_fecha(d) -> str:
    """Cuándo se cargó el documento (la KB trae created_at de la ingesta en ubicacion.metadatos.modificado; si llega cargado_en, manda)."""
    u = _ubic(d)
    return str(d.get("cargado_en") or d.get("fecha_carga") or d.get("created_at") or (u.get("metadatos") or {}).get("modificado") or "")


def _encaja_equipo(v, d) -> bool:
    """Parecido por texto (antes del 27/11/2026). Ya NO decide qué documentos son de un equipo (eso es resolver_equipos, por team_id)."""
    q = set(norm(v).split())
    return bool(q) and any(norm(v) == norm(e) or q <= set(norm(e).split()) for e in doc_equipo(d))


def _encaja_coleccion(v, d) -> bool:
    q = norm(v)
    ruta = norm(_ubic(d).get("ruta_documental") or "")
    return bool(q) and (any(q == norm(c) for c in doc_coleccion(d) + doc_carpetas(d)) or (ruta + " ").startswith(q + " "))


def _encaja_documento(v, d) -> bool:
    q = norm(v)
    return bool(q) and (str(v) == d.get("doc_id") or q == norm(d.get("nombre")) or q in norm(d.get("nombre")))


def _docs_que_encajan(ix: Indice, sel: Seleccion, avisos: list):
    """Documentos que cumplen TODOS los filtros de documento (equipo, carpeta, documento, lote, fecha). None: no hay filtros de documento."""
    if not (sel.equipos or sel.colecciones or sel.documentos or sel.lotes or sel.desde):
        return None
    ok = set(ix.doc)

    def filtrar(valores, encaja, que, conocidos):
        hit = set()
        for v in valores:
            h = {k for k, d in ix.doc.items() if encaja(v, d)}
            if not h:
                cs = sorted({str(c) for d in ix.doc.values() for c in conocidos(d)})
                raise ErrorFicha(f"No hay documentos {que} «{v}» en la KB." + (f" Hay: {', '.join(cs[:15])}" + (" …" if len(cs) > 15 else "") + "." if cs else ""))
            hit |= h
        return hit
    if sel.equipos:                                             # 27/11/2026 (v2): por team_id, nunca por parecido del nombre
        ok &= docs_de_equipos(ix, sel)
    if sel.colecciones:
        ok &= filtrar(sel.colecciones, _encaja_coleccion, "en la carpeta", lambda d: doc_coleccion(d)[:1] + doc_carpetas(d)[:1])
    if sel.documentos:
        ok &= filtrar(sel.documentos, _encaja_documento, "que se llamen", lambda d: [])
    if sel.lotes:
        if not any(d.get("lote") for d in ix.doc.values()):
            avisos.append("La KB todavía no trae el lote de carga de cada documento: no se ha filtrado por lote.")
        else:
            ok &= filtrar(sel.lotes, lambda v, d: str(d.get("lote") or "") == v, "del lote", lambda d: [d["lote"]] if d.get("lote") else [])
    if sel.desde:
        if not any(doc_fecha(d) for d in ix.doc.values()):
            raise ErrorFicha("Los documentos de la KB no traen fecha de carga: no se puede filtrar por «desde».")
        n = 19 if len(sel.desde) > 10 else 10
        ok &= {k for k, d in ix.doc.items() if doc_fecha(d) and doc_fecha(d)[:n] >= sel.desde[:n]}
    return ok


def elegir(ix: Indice, sel: Seleccion):
    """Lo que entra como pregunta según la selección: (entidades, relaciones, filtro, entidades pedidas). Una relación entra si cumple
    los filtros ella misma o, en los de entidad (entidades, tipos de entidad, familias), si toca una entidad que los cumple."""
    if sel.modo == "SELECCION":
        conocidos = set(ESTADOS) | set(ix.etiquetas) | {"SIN_ESTADO"} | {estado_de(x) for x in [*ix.ent.values(), *ix.rel.values()]}
        raros = [e for e in sel.estados if e not in conocidos]
        if raros:
            raise ErrorFicha(f"Estado no reconocido: {', '.join(raros)}. Estados: {', '.join(sorted(set(ESTADOS) | set(ix.etiquetas)))} (o SIN_ESTADO).")
    humano = sel.modo == "COMPLETA" or sel.incluir_validado        # lo ya decidido por una persona solo vuelve si se pide
    ents = {k for k, e in ix.ent.items() if sel.pregunta_estado(e) and (humano or not decidido(ix, k))}
    rels = {k for k, r in ix.rel.items() if sel.pregunta_estado(r) and (humano or not decidido(ix, k))}
    camb = getattr(ix, "revalidar", None) or {}                  # 30/11/2026 (F5): validado, pero con otro significado: vuelve
    if camb and sel.modo in ("PENDIENTE", "OTROS_ESTADOS"):        # es una duda: con lo pendiente o con lo que tiene dudas
        ents |= {k for k in camb if k in ix.ent}
        rels |= {k for k in camb if k in ix.rel}
    filtro, pedidas, avisos = {"modo": sel.modo}, set(), []
    toca = lambda r, s: ix.rel[r]["origen"] in s or ix.rel[r]["destino"] in s  # noqa: E731
    if sel.ambito:
        amb = _ambito(ix, sel.ambito)
        ents = {k for k in ents if amb in (ix.ambitos(k) or [SIN_AMBITO])}
        rels = {k for k in rels if amb in (ix.ambitos_rel(ix.rel[k]) or [SIN_AMBITO])}
        filtro["ambito"] = amb
    if sel.entidades:
        ids = []
        for v in sel.entidades:
            xs = entidades_de_sistema(ix, v)
            if not xs:
                raise ErrorFicha(f"No encuentro ninguna entidad que se llame «{v}» (nombre o alias).")
            ids += xs
        pedidas = set(ids)
        ents &= pedidas
        rels = {k for k in rels if toca(k, pedidas)}
        filtro["entidad"] = ", ".join(sel.entidades)
        filtro["entidades"] = sorted({ix.nombre(x) for x in ids})
    if sel.tipos:
        raros = [t for t in sel.tipos if t not in set(ix.tipos) | set(ix.tipos_rel) | {"PROCESO_HPUM"}]
        if raros:
            raise ErrorFicha(f"Tipo no reconocido: {', '.join(raros)}. Tipos de entidad: {', '.join(ix.tipos)}. Tipos de relación: {', '.join(ix.tipos_rel)}.")
        T = set(sel.tipos)
        de_tipo = {k for k, e in ix.ent.items() if e.get("tipo_id") in T}
        ents &= de_tipo
        rels = {k for k in rels if ix.rel[k].get("tipo_id") in T or toca(k, de_tipo)}
    if sel.familias:
        cod = {norm(k): k for k in set(FAMILIAS) | {e.get("familia") for e in ix.ent.values() if e.get("familia")}} | {norm(v): k for k, v in FAMILIAS.items()}
        raros = [f for f in sel.familias if norm(f) not in cod]
        if raros:
            raise ErrorFicha(f"Familia no reconocida: {', '.join(raros)}. Familias: {', '.join(f'{k} ({v})' for k, v in FAMILIAS.items())}.")
        F = {cod[norm(f)] for f in sel.familias}
        de_fam = {k for k, e in ix.ent.items() if e.get("familia") in F}
        ents &= de_fam
        rels = {k for k in rels if toca(k, de_fam)}
    if sel.origen:
        ents = {k for k in ents if origen_de(ix.ent[k]) in sel.origen}
        rels = {k for k in rels if origen_de(ix.rel[k]) in sel.origen}
    if sel.objetos:                                             # 27/11/2026 (v2): solo esos elementos (lo que hay que revisar otra vez)
        O, de_prop, sin_prop = expandir_objetos(ix, sel)        # 01/12/2026 (KQE v2): dec_*, PSET|… y DUP|a|b → sus elementos de la KB
        if de_prop:
            filtro["propuestas"] = de_prop
        if sin_prop:
            avisos.append(f"{_pl(len(sin_prop), 'propuesta o conjunto sin elementos', 'propuestas o conjuntos sin elementos')} en la KB (o en la vista de "
                          "estos equipos): " + ", ".join(sin_prop[:8]) + (" …" if len(sin_prop) > 8 else "") + ".")
        fuera_kb = sorted(O - set(ix.ent) - set(ix.rel))
        if not O and sin_prop:
            raise ErrorFicha(f"Ninguno de los «objetos» está en la KB (o en la vista de estos equipos): {', '.join(sin_prop[:8])}.")
        if len(fuera_kb) == len(O):
            raise ErrorFicha(f"Ninguno de los «objetos» está en la KB (o en la vista de estos equipos): {', '.join(fuera_kb[:8])}.")
        if fuera_kb:
            avisos.append(f"{_pl(len(fuera_kb), 'elemento pedido no está', 'elementos pedidos no están')} en la KB (o en la vista de estos equipos): "
                          + ", ".join(fuera_kb[:8]) + (" …" if len(fuera_kb) > 8 else "") + ".")
        ents &= O
        rels &= O
    docs = _docs_que_encajan(ix, sel, avisos)
    if docs is not None:
        ents = {k for k in ents if docs_de(ix.ent[k]) & docs}
        rels = {k for k in rels if docs_de(ix.rel[k]) & docs}
    ents -= getattr(ix, "fuera_ents", set())                     # 26/11/2026: lo de otro equipo (o, en la conjunta, lo que no es de varios): ver acotar
    rels -= getattr(ix, "fuera_rels", set())
    pol = getattr(ix, "politica_res", None)                      # 02/12/2026: solo lo que es del equipo (duda, autorización, control): ver vista_politica
    if pol is not None:
        fuera_e, fuera_r = {k for k in ents if k in pol["fuera"]}, {k for k in rels if k in pol["fuera"]}
        ents, rels = ents - fuera_e, rels - fuera_r
        filtro["politica_kqe"] = {"version": POLITICA_KQE, "preguntan": dict(Counter(pol["ok"][k] for k in ents | rels if k in pol["ok"])),
                                  "fuera": dict(Counter(pol["fuera"][k] for k in fuera_e | fuera_r))}
    avisos += getattr(ix, "avisos_vista", [])                    # 27/11/2026 (v2): lo que la conjunta deja fuera por permisos
    if sel.modo != "COMPLETA":                                   # 30/11/2026 (v2.1, F5): una pregunta por HECHO; nada ya enviado se repite
        red = redundancia(ix, ents, rels)
        if red:                                                  # sus avisos son para el equipo Kortex: no van al HTML del revisor
            ents, rels = red.pop("ents"), red.pop("rels")
            filtro["redundancia"] = red
    filtro.update({"seleccion": sel.a_dict(), "seleccion_huella": sel.huella(), "seleccion_txt": describir_seleccion(ix, sel, filtro), "avisos": avisos})
    return ents, rels, filtro, pedidas


def _y(xs) -> str:
    xs = [str(x) for x in xs]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " y " + xs[-1]


def _uno_o_varios(xs, uno, varios, n=3) -> str:
    xs = list(xs)
    return (uno if len(xs) == 1 else varios) + " " + (_y(xs) if len(xs) <= n else ", ".join(xs[:n]) + f" y {len(xs) - n} más")


def describir_seleccion(ix: Indice, sel: Seleccion, filtro=None) -> str:
    """La selección en castellano llano: «Equipo Redes · todo lo pendiente» (los números los añade quien genera)."""
    filtro = filtro or {}
    p = []
    if sel.equipos:
        p.append(_uno_o_varios(sel.equipos, "Equipo", "Equipos") + (" · ficha conjunta: lo que respaldan documentos de varios de ellos" if sel.conjunta else ""))
    if sel.ambito:
        p.append("Ámbito " + (filtro.get("ambito") or sel.ambito))
    if sel.colecciones:
        p.append(_uno_o_varios(sel.colecciones, "Carpeta", "Carpetas"))
    if sel.documentos:
        p.append(_uno_o_varios([f"«{d}»" for d in sel.documentos], "Documento", "Documentos"))
    if sel.lotes:
        p.append(_uno_o_varios(sel.lotes, "Lote", "Lotes"))
    if sel.desde:
        p.append("Cargado desde el " + (_fecha_corta(sel.desde)))
    if sel.entidades:
        p.append(_uno_o_varios(filtro.get("entidades") or sel.entidades, "Entidad", "Entidades"))
    if sel.tipos:
        p.append(_uno_o_varios([(VERBOS[t][0] if t in VERBOS else tipo_txt(t)).lower() for t in sel.tipos], "Tipo", "Tipos"))
    if sel.familias:
        p.append(_uno_o_varios([FAMILIAS.get(f) or next((v for v in FAMILIAS.values() if norm(v) == norm(f)), f) for f in sel.familias], "Familia", "Familias"))
    if sel.origen:
        p.append("Origen: " + _y(ORIGEN_TXT.get(o, o) for o in sel.origen))
    if sel.objetos:                                             # 27/11/2026 (v2)
        p.append(f"{_pl(len(sel.objetos), 'elemento concreto', 'elementos concretos')} que hay que revisar otra vez")
    validado =" y también lo ya validado" if sel.incluir_validado else ""
    otros = [("sin estado" if e == "SIN_ESTADO" else ix.estado_txt(e).lower()) for e in sel.estados if e != "VALIDADO"]
    if sel.modo == "SELECCION":
        p.append("solo " + _y(otros) + validado if otros else "solo lo ya validado")
    else:
        p.append({"PENDIENTE": "todo, también lo ya validado" if sel.incluir_validado else "todo lo pendiente",
                  "PENDIENTE_VALIDAR": "pendiente de validar (cumple todos los controles)" + validado,
                  "OTROS_ESTADOS": "pendiente con dudas (no cumple todos los controles)" + validado, "COMPLETA": "ficha completa"}[sel.modo])
    if sel.max_tarjetas:
        p.append(f"como mucho {_pl(sel.max_tarjetas, 'tarjeta', 'tarjetas')}")
    t = " · ".join(p)
    return t[:1].upper() + t[1:]


def _fecha_corta(iso) -> str:
    try:
        return dt.date.fromisoformat(str(iso)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return str(iso)


# ====================================================================== tarjetas (entidad + relaciones) y reparto
def anclas(ix: Indice, ents, rels, pedidas=()):
    """Tarjeta canónica de cada relación en revisión: la punta en revisión; si no, la pedida; si no, la más conectada."""
    out = {}
    for rid in rels:
        r = ix.rel[rid]
        puntas = [x for x in dict.fromkeys((r["origen"], r["destino"])) if x in ix.ent] or [r["origen"]]
        cand = [x for x in puntas if x in ents] or [x for x in puntas if x in pedidas] or puntas
        out[rid] = max(cand, key=lambda x: (len(ix.de.get(x) or []), x == r["origen"], x))
    return out


def tarjetas(ix: Indice, ents, rels, pedidas=()):
    anc = anclas(ix, ents, rels, pedidas)
    ids = set(ents) | set(anc.values()) | set(pedidas)
    out = {}
    for eid in ids:          # 24/11/2026: dentro de la tarjeta, lo dudoso primero (en A y en B todo es igual de dudoso: el orden no cambia)
        propias = sorted((r for r in rels if anc[r] == eid), key=lambda r: (not dudosa(ix.rel[r]), *_orden_rel(ix, eid, r)))
        toca = ix.de.get(eid) or []
        out[eid] = {"id": eid, "revision": eid in ents, "rels": propias,
                    "ref": sorted((r for r in toca if r in rels and anc[r] != eid), key=lambda r: _orden_rel(ix, eid, r)),
                    "ctx": sorted((r for r in toca if r not in rels), key=lambda r: _orden_rel(ix, eid, r))}
        out[eid]["peso"] = int(out[eid]["revision"]) + len(propias)
        out[eid]["dudas"] = int(eid in ents and dudosa(ix.ent[eid])) + sum(1 for r in propias if dudosa(ix.rel[r]))
    return out, anc


def _orden_rel(ix, eid, rid):
    r = ix.rel[rid]
    otro = r["destino"] if r["origen"] == eid else r["origen"]
    return (r["origen"] != eid, r.get("tipo_id") or "", clave_es(ix.nombre(otro)), rid)


def _partes(cards, maximo):
    """Reparte tarjetas enteras (nunca se parte una entidad) en el mínimo de partes y lo más parejas posible."""
    def empaquetar(t):
        partes, actual, n = [], [], 0
        for c in cards:
            if actual and n + c["peso"] > t:
                partes.append(actual)
                actual, n = [], 0
            actual.append(c)
            n += c["peso"]
        return partes + ([actual] if actual else [])
    total = sum(c["peso"] for c in cards)
    k = max(1, -(-total // maximo))
    return next((x for t in range(max(1, -(-total // k)), maximo + 1) if len(x := empaquetar(t)) <= k), None) or empaquetar(maximo)


def agrupar(ix: Indice, cards: dict, maximo=MAX_POR_FICHA, minimo=MIN_BLOQUE):
    """Ámbito → tema (familia del catálogo) → tarjetas por nombre. Temas pequeños de un ámbito se juntan en «Varios temas»."""
    por_amb = {}
    for c in cards.values():
        amb = (ix.ambitos(c["id"]) or [SIN_AMBITO])[0]
        por_amb.setdefault(amb, {}).setdefault(ix.bloque_ent(c["id"]), []).append(c)
    fichas = []
    for amb in sorted(por_amb, key=lambda a: (a == SIN_AMBITO, clave_es(a))):
        bloques = por_amb[amb]
        peso = {b: sum(c["peso"] for c in cs) for b, cs in bloques.items()}
        pequenos = sorted((b for b in bloques if peso[b] < minimo), key=lambda b: (-peso[b], clave_es(b)))
        varios = None
        if len(pequenos) > 1:
            varios = "Varios temas (" + (", ".join(pequenos) if len(pequenos) <= 3 else ", ".join(pequenos[:3]) + f" y {len(pequenos) - 3} más") + ")"
            bloques = {b: cs for b, cs in bloques.items() if b not in pequenos} | {varios: [c for b in pequenos for c in bloques[b]]}
        for b in sorted(bloques, key=lambda x: (x == varios, -sum(c["peso"] for c in bloques[x]), clave_es(x))):
            cs = sorted(bloques[b], key=lambda c: (not c["revision"] and not c["rels"], not c.get("dudas"), clave_es(ix.nombre(c["id"])), c["id"]))
            partes = _partes(cs, maximo)
            for i, p in enumerate(partes, 1):
                fichas.append({"ambito": amb, "bloque": b, "parte": i, "partes": len(partes), "tarjetas": p})
    return fichas


OTROS_CONCEPTOS = "Otros temas"


def agrupar_conceptos(ix: Indice, cards: dict, grupos, maximo=MAX_POR_FICHA, propuestas=None):
    """01/12/2026 (KQE v2, R4): las tarjetas por CONCEPTO, en el orden y con el título de `grupos` ((título, ids), …) — lo que da
    kqe_fichas_registro.agrupar (criterio general → concepto → causa común). Una tarjeta va al primer concepto que la cita (su entidad o una
    relación suya; un dec_*/PSET|… cita sus objetos); las que no cita ninguno, a «Otros temas». Mismo reparto que agrupar() (tarjetas enteras,
    nunca se parte una entidad), así que el HTML, el sello y la importación no cambian: solo el orden y los títulos de las secciones."""
    props = propuestas or {}
    orden_c = lambda c: (not c["revision"] and not c["rels"], not c.get("dudas"), clave_es(ix.nombre(c["id"])), c["id"])  # noqa: E731
    cs_ord = sorted((c for c in cards.values() if not c.get("propia")), key=orden_c)
    sitio = {}
    for n, (_, ids) in enumerate(grupos):
        cubre = set()
        for o in ids:
            cubre |= set(props.get(o) or []) | (set(o.split("|")[1:]) if o.startswith("DUP|") and o.count("|") == 2 else {o})
        for c in cs_ord:
            if c["id"] not in sitio and (c["id"] in cubre or set(c["rels"]) & cubre):
                sitio[c["id"]] = n
    out = []
    for n, (tit, _) in [*enumerate(grupos), (len(grupos), (OTROS_CONCEPTOS, ()))]:
        cs = [c for c in cs_ord if sitio.get(c["id"], len(grupos)) == n]
        if not cs:
            continue
        partes = _partes(cs, maximo)
        for i, p in enumerate(partes, 1):
            out.append({"ambito": tit, "bloque": "", "concepto": True, "parte": i, "partes": len(partes), "tarjetas": p})
    return out


# ====================================================================== modelo de cada elemento
def frase(ix, r, modo=None) -> str:
    o, d, t = ix.nombre(r["origen"]), ix.nombre(r["destino"]), r.get("tipo_id")
    pres = VERBOS.get(t, (bonito(t).lower(),))[0]
    return f"{o} {pres} {d}."


def pregunta_rel(ix, r) -> str:
    o, d, t = ix.nombre(r["origen"]), ix.nombre(r["destino"]), r.get("tipo_id")
    pres = VERBOS.get(t, (bonito(t).lower(),))[0]
    return f"¿{o} {pres} {d}?"


def _ubicacion(e) -> str:
    if e.get("ubicacion"):
        return str(e["ubicacion"])
    return " · ".join(f"{k} {v}" for k, v in (e.get("locator") or {}).items())


def _revision(ix, oid):
    rv = ix.rev.get(oid) or {}
    return (f"{REVISION_TXT.get(rv.get('estado'), rv.get('estado'))} por {rv.get('autor')} el {str(rv.get('en') or '')[:10]}" if rv else "Sin decisión de ninguna persona"), rv.get("estado")


def item_rel(ix: Indice, r) -> dict:
    rid = r["relacion_id"]
    rev, rev_estado = _revision(ix, rid)
    return {
        "objeto": rid, "clase": "REL", "relacion_id": rid, "firma": firma(r), "tipo_id": r.get("tipo_id"), "verbo": bonito(r.get("tipo_id")).lower(),
        "o": {"id": r["origen"], "nombre": ix.nombre(r["origen"]), "tipo": ix.tipo(r["origen"])},
        "d": {"id": r["destino"], "nombre": ix.nombre(r["destino"]), "tipo": ix.tipo(r["destino"])},
        "linea": frase(ix, r), "pregunta": pregunta_rel(ix, r), "confianza": legado(r.get("confianza"), r.get("confianza_motivos")), "dudosa": dudosa(r),
        "confianza_txt": ix.estado_txt(legado(r.get("confianza"), r.get("confianza_motivos"))),
        "motivos": list(r.get("confianza_motivos") or []), "por_que_no": [MOTIVO_TXT[m] for m in r.get("confianza_motivos") or [] if m in MOTIVO_TXT],
        "validacion": r.get("validacion"), "procedencia": PROCEDENCIA.get(r.get("origen_dato"), r.get("origen_dato") or "—"),
        "ambitos": ix.ambitos_rel(r) or [SIN_AMBITO], "avisos": [AVISOS_TXT.get(a, a) for a in r.get("avisos") or []],
        "revision": rev, "revision_estado": rev_estado,
        "evidencias": [{"cita": e.get("cita") or "", "doc": ix.doc_nombre(e.get("doc_id")) if e.get("doc_id") else "", "ubicacion": _ubicacion(e),
                        "coincidencia": e.get("coincidencia") or "", "justificacion": e.get("justificacion") or ""} for e in r.get("evidencias") or []],
    }


def item_ent(ix: Indice, eid, modo) -> dict:
    e = ix.ent[eid]
    rev, rev_estado = _revision(ix, eid)
    tipo = ix.tipo(eid)
    men = [m for m in e.get("menciones") or [] if (m.get("evidencia") or {}).get("cita")]
    return {
        "objeto": eid, "clase": "ENT", "firma": firma_ent(e), "nombre": ix.nombre(eid), "tipo": tipo, "tipo_id": e.get("tipo_id"),
        "familia": FAMILIAS.get(e.get("familia")) or bonito(e.get("familia") or ""), "confianza": legado(e.get("confianza"), e.get("confianza_motivos")),
        "dudosa": dudosa(e),
        "confianza_txt": ix.estado_txt(legado(e.get("confianza"), e.get("confianza_motivos"))),
        "motivos": list(e.get("confianza_motivos") or []), "por_que_no": [MOTIVO_TXT[m] for m in e.get("confianza_motivos") or [] if m in MOTIVO_TXT],
        "estado_kb": e.get("estado"), "revision": rev, "revision_estado": rev_estado, "ambitos": ix.ambitos(eid) or [SIN_AMBITO],
        "alias": list(e.get("alias") or []), "procedencia": PROCEDENCIA.get(e.get("origen_dato"), e.get("origen_dato") or "—"),
        "descripciones": [{"texto": d.get("texto"), "doc": ix.doc_nombre(d["doc_id"]) if d.get("doc_id") else ""} for d in (e.get("descripciones") or [])[:3] if d.get("texto")],
        "menciones": [{"cita": m["evidencia"]["cita"], "doc": ix.doc_nombre(m.get("doc_id")), "ubicacion": _ubicacion(m["evidencia"]),
                       "nombre_en_documento": m.get("nombre_en_documento") or ""} for m in men[:4]],
        "n_menciones": len(men), "documentos": [ix.doc_nombre(x) for x in e.get("documentos") or []],
        "duplicados": [{"id": did, "otra": otra, "nombre": ix.nombre(otra), "tipo": ix.tipo(otra)} for did, otra in ix.dups.get(eid) or []],
        "pregunta": (f"¿Es correcto identificar «{ix.nombre(eid)}» como {tipo.lower()}?" if modo != "OTROS_ESTADOS"
                     else f"Kortex propone identificar «{ix.nombre(eid)}» como {tipo.lower()}. ¿Es correcto?"),
    }


# ====================================================================== sello y registro local
def _obj(i):
    return i.get("objeto") or i.get("relacion_id")


def items_registro(reg) -> list:
    """Elementos a revisar de una ficha registrada (las de la primera versión solo traían relaciones)."""
    return [{**i, "objeto": _obj(i), "clase": i.get("clase") or "REL"} for i in reg.get("items") or []]


def _datos_af(a) -> dict:
    """Lo que una afirmación de compartición o de corrección lleva además del texto (lo que se aplicará si el equipo dice que sí)."""
    return {k: a.get(k) for k in ("clase", "nivel", "ambito", "objetivo", "audiencia", "resto", "feedback", "correcciones", "revision") if a.get(k) is not None}


def sello(clave: bytes, ficha_id, huella, modo, items, seleccion=None, afirmaciones=None) -> str:
    """24/11/2026: las fichas nuevas sellan también la huella de su selección (qué se preguntó); las anteriores, igual que entonces.
    Con afirmaciones, también sus textos y lo que cubre cada una (sin ellas, el sello es el de siempre)."""
    base = {"ficha": ficha_id, "huella": huella, "modo": modo, "items": sorted([_obj(i), i["firma"]] for i in items)}
    if afirmaciones:                                            # 24/11/2026: las de compartición y corrección sellan también sus datos
        base["afirmaciones"] = hashlib.sha256(json.dumps(sorted([a["id"], a["tarjeta"], a["texto"], a["tipo"], sorted(a["cubre"])]
                                                                + ([json.dumps(_datos_af(a), sort_keys=True, ensure_ascii=False)] if a.get("clase") else [])
                                                                for a in afirmaciones), ensure_ascii=False).encode()).hexdigest()
    datos = json.dumps(base | ({"seleccion": seleccion} if seleccion else {}), sort_keys=True, ensure_ascii=False)
    return hmac.new(clave, datos.encode(), hashlib.sha256).hexdigest()[:32]


class Registro:
    """Lo generado y lo importado, en %USERPROFILE%\\.kortex\\fichas_revision (fuera del repositorio y del HTML)."""

    def __init__(self, base: Path):
        self.base = Path(base)
        for p in ("fichas", "importaciones"):
            (self.base / p).mkdir(parents=True, exist_ok=True)

    # 27/11/2026 (v2): todo cifrado con DPAPI (almacen.py). La clave HMAC conserva su valor (lo que estaba en claro se migra al leerlo),
    # así que los sellos y las importaciones anteriores siguen valiendo.
    def clave(self) -> bytes:
        f = self.base / "clave.bin"
        k = almacen.leer(f)
        if k is None:
            k = secrets.token_bytes(32)
            almacen.escribir(f, k)
        return k

    def guardar_ficha(self, m):
        almacen.escribir_json(self.base / "fichas" / f"{m['ficha_id']}.json", m, indent=1)

    def ficha(self, fid):
        if not re.fullmatch(r"FR-[ABCPS]-\d{8}-[0-9a-f]{8}", str(fid or "")):
            return None
        return almacen.leer_json(self.base / "fichas" / f"{fid}.json")

    def fichas(self):
        return [almacen.leer_json(f) for f in sorted((self.base / "fichas").glob("FR-*.json"))]

    def guardar_importacion(self, imp):
        almacen.escribir_json(self.base / "importaciones" / f"{imp['importacion_id']}.json", imp, indent=1)

    def importacion(self, iid):
        if not re.fullmatch(r"IMP-[0-9a-f]{8}", str(iid or "")):
            return None
        return almacen.leer_json(self.base / "importaciones" / f"{iid}.json")

    def importaciones(self):
        return sorted((almacen.leer_json(f) for f in (self.base / "importaciones").glob("IMP-*.json")), key=lambda x: x["importada_en"])

    # 30/11/2026 (v2.1, F5): entregas CON CONSTANCIA (generar no es entregar) y lo pendiente de sincronizar con la web de la KB; cifrado igual
    def entregas(self) -> list:
        x = almacen.leer_json(self.base / "entregas.json", [])
        return [r for r in x if isinstance(r, dict)] if isinstance(x, list) else []

    def registrar_entrega(self, rec: dict):
        xs = self.entregas()
        xs.append(rec)
        almacen.escribir_json(self.base / "entregas.json", xs, indent=1)

    def sincronizacion(self) -> dict:
        x = almacen.leer_json(self.base / "sincronizacion.json", {})
        return x if isinstance(x, dict) else {}

    def guardar_sincronizacion(self, s: dict):
        almacen.escribir_json(self.base / "sincronizacion.json", s, indent=1)


# ====================================================================== generación
def preparar_tarjetas(ix: Indice, sel: Seleccion) -> dict:
    """Lo que entra y cómo se reparte en tarjetas, tope incluido (24/11/2026: lo comparten generar() y preparar_afirmaciones(), para que
    el borrador de afirmaciones sea exactamente de las tarjetas que luego se generan)."""
    ents, rels, filtro, pedidas = elegir(ix, sel)
    if not ents and not rels:
        raise ErrorFicha("No hay entidades ni relaciones con ese criterio: no se genera ninguna ficha. Selección: " + filtro["seleccion_txt"] + "."
                         + "".join(f" {a}" for a in filtro["avisos"] + list((filtro.get("redundancia") or {}).get("avisos") or []))
                         + (" " + texto_politica(filtro["politica_kqe"], vacia=True) if filtro.get("politica_kqe") else ""))
    cards, anc = tarjetas(ix, ents, rels, pedidas)
    fuera = {"tarjetas": 0, "entidades": 0, "relaciones": 0}
    if sel.max_tarjetas and len(cards) > sel.max_tarjetas:      # 24/11/2026: tope de tarjetas: primero las que tienen dudas y las que más piden
        orden = sorted(cards.values(), key=lambda c: (-c["dudas"], -c["peso"], clave_es(ix.nombre(c["id"])), c["id"]))
        quedan = {c["id"] for c in orden[:sel.max_tarjetas]}
        n_e, n_r = len(ents), len(rels)
        ents, rels, pedidas = ents & quedan, {r for r in rels if anc[r] in quedan}, pedidas & quedan
        cards, anc = tarjetas(ix, ents, rels, pedidas)
        fuera = {"tarjetas": len(orden) - len(cards), "entidades": n_e - len(ents), "relaciones": n_r - len(rels)}
        filtro["avisos"].append(f"No cabe todo: quedan fuera {_pl(fuera['tarjetas'], 'tarjeta', 'tarjetas')} ({_pl(fuera['entidades'], 'entidad', 'entidades')} y "
                                f"{_pl(fuera['relaciones'], 'relación', 'relaciones')}) para otra ficha.")
    sel_txt = f"{filtro['seleccion_txt']} · {_pl(len(ents), 'entidad', 'entidades')}, {_pl(len(rels), 'relación', 'relaciones')}"
    return {"ents": ents, "rels": rels, "filtro": filtro, "pedidas": pedidas, "cards": cards, "anc": anc, "fuera": fuera, "modo": filtro["modo"], "sel_txt": sel_txt}


def nombre_lote(sel: Seleccion, filtro, fecha) -> str:
    return f"{CORTO[filtro['modo']]}_{fecha:%Y%m%d_%H%M%S}" + ("" if sel.antigua() else f"_{filtro['seleccion_huella'][:6]}")   # dos selecciones en el mismo segundo


def _sel_de(seleccion, modo, ambito, entidad, filtros) -> Seleccion:
    return seleccion if isinstance(seleccion, Seleccion) else Seleccion.de(modo=modo, ambito=ambito, entidad=entidad, **filtros)


def _vista_generacion(ix: Indice, sel: Seleccion, registro, niveles=None, excluir_enviadas=False, reenvio=None):
    """Lo que ven generar(), preparar_afirmaciones() y comprobar_afirmaciones(): la documentación del equipo (acotar), sin lo ya enviado y
    vigente (F5), y sus tarjetas. Devuelve (ix acotado, registro de preguntas, preparar_tarjetas)."""
    ix0 = ix                                                    # 27/11/2026 (v2): la KB completa (la de las firmas) para el registro
    ix = acotar(ix, sel, niveles)                               # 26/11/2026: solo la documentación del equipo
    regp = preguntas_registro(registro, ix0) if excluir_enviadas else None
    ix = vista_f5(ix, regp, reenvio)                            # 30/11/2026 (v2.1, F5)
    ix = vista_politica(ix, sel)                                # 02/12/2026: la política KQE, igual para todas las vías
    return ix, regp, preparar_tarjetas(ix, sel)


def grupos_de_tarjetas(ix: Indice, sel: Seleccion, cards: dict, filtro: dict, maximo=MAX_POR_FICHA) -> list:
    """01/12/2026 (KQE v2, R4): el reparto de las tarjetas: por CONCEPTO si la selección trae grupos (su orden y su título), si no por ámbito y
    tema. Lo usan igual el borrador de afirmaciones, la ficha y la comprobación sin emitir."""
    if sel.grupos:
        return agrupar_conceptos(ix, cards, sel.grupos, maximo, filtro.get("propuestas"))
    return agrupar(ix, cards, maximo)


def titulo_grupo(g) -> str:
    return TITULO_PROPIA if g.get("propia") else g["ambito"] if g.get("concepto") else g["ambito"] + " · " + g["bloque"]


def secciones_de(grupos, funcional=False) -> list:
    """25/11/2026: las secciones de la ficha única (un título por ámbito y tema o, con grupos, por concepto). 02/12/2026: funcional=True
    traduce los códigos técnicos a frases del negocio (FF.titulo_funcional); los nombres de concepto se quedan como están."""
    secciones = []
    for g in grupos:
        tit = FF.titulo_funcional(titulo_grupo(g)) if funcional else titulo_grupo(g)
        if secciones and secciones[-1]["titulo"] == tit:
            secciones[-1]["tarjetas"] += [c["id"] for c in g["tarjetas"]]
        else:
            secciones.append({"titulo": tit, "tarjetas": [c["id"] for c in g["tarjetas"]]})
    return secciones


def generar(ix: Indice, modo, huella, campana, registro: Registro, destino: Path, ambito=None, entidad=None, maximo=MAX_POR_FICHA, fecha=None, sistema=None,
            seleccion=None, afirmaciones=None, correcciones=True, un_html=False, niveles=None, emisor=None, excluir_enviadas=False, reenviar=None,
            motivo_reenvio=None, funcional=None, **filtros):
    """Genera el lote: un HTML por ficha (tarjetas de entidad con sus relaciones), un índice y la cobertura. 25/11/2026: un_html=True
    junta todo en UNA ficha (un HTML, un ficha_id, un JSON de respuestas) con un título por ámbito y tema, sin índice. 24/11/2026: lo que entra lo
    decide `seleccion` (una Seleccion) o, si no se da, Seleccion.de(modo, ambito, entidad, **filtros); sin nada, todo lo pendiente.
    afirmaciones (24/11/2026): el borrador de preparar_afirmaciones() relleno por el asistente (ruta, texto JSON o diccionario); se valida
    entero antes de escribir nada y cada tarjeta pregunta por sus afirmaciones. Sin él, las fichas de siempre.
    correcciones (24/11/2026): False quita del borrador las afirmaciones de correcciones de usuarios y sus tarjetas propias (no se marcan).
    27/11/2026 (v2): niveles = los niveles efectivos de la ingesta (obligatorios en la ficha conjunta, ver acotar); emisor = quien la
    genera (identidad de la sesión), que queda en el registro (no en el HTML).
    30/11/2026 (v2.1, F5): excluir_enviadas=True (lo que usa el MCP) no repite lo que ya está en fichas emitidas y vigentes (registro de
    preguntas), salvo reenviar=[ids] o True con motivo_reenvio (reenvío explícito o necesidad justificada) o un cambio material; el
    registro guarda la revisión semántica de cada elemento, su estado de tarjeta y los hechos equivalentes que se responden con él.
    02/12/2026: funcional (por defecto, sí cuando hay afirmaciones) = la plantilla del equipo funcional: título, introducción, secciones y
    preguntas en el lenguaje del negocio, sin entidades, relaciones, KB ni ids, y las líneas técnicas plegadas en «Detalle técnico (solo para el
    equipo Kortex)». El JSON de respuestas, el sello y la importación no cambian. funcional=False con afirmaciones da la plantilla técnica."""
    sel = _sel_de(seleccion, modo, ambito, entidad or sistema, filtros)
    reenvio = reenvio_de(reenviar, motivo_reenvio)              # se valida antes de leer el registro ni escribir nada
    eq_ids = sorted(set(resolver_equipos(ix, sel.equipos).values())) if sel.equipos else None
    ix0 = ix                                                    # 27/11/2026 (v2): la KB completa (la de las firmas) para el registro
    ix, regp, P = _vista_generacion(ix, sel, registro, niveles, excluir_enviadas, reenvio)
    ents, rels, filtro, pedidas, cards, anc, fuera, sel_txt = (P[k] for k in ("ents", "rels", "filtro", "pedidas", "cards", "anc", "fuera", "sel_txt"))
    modo = P["modo"]
    fecha = fecha or dt.datetime.now(dt.timezone.utc)
    clave = registro.clave()
    borrador, propias = None, []
    if afirmaciones is not None:                                # 24/11/2026: se valida antes de crear ninguna carpeta
        borrador = leer_afirmaciones(afirmaciones)
        por_tarjeta = validar_afirmaciones(borrador, ix, huella, clave, sel, P)
        propias = [p for p in (borrador.get("anexo") or {}).get("propias") or [] if isinstance(p, dict)]
        if not correcciones:                                    # sin las correcciones de usuarios: fuera sus afirmaciones y sus tarjetas
            propias = []
            por_tarjeta = {k: [a for a in v if a.get("clase") != "correccion"] for k, v in por_tarjeta.items() if not str(k).startswith(PROPIA)}
    funcional = (borrador is not None) if funcional is None else bool(funcional)
    if funcional and borrador is None:
        raise ErrorFicha("La plantilla funcional necesita las afirmaciones redactadas (afirmaciones=<ruta del borrador>).")
    eq_nombres = []
    if funcional and sel.equipos:                               # 02/12/2026: el equipo como lo llama la gente (nombre de la KB o «Redes» de T-REDES)
        nombres = {team_doc(d): d["equipo_nombre"] for d in ix0.doc.values() if team_doc(d) and d.get("equipo_nombre")}
        ids_eq = resolver_equipos(ix0, sel.equipos)
        eq_nombres = list(dict.fromkeys(FF.nombre_equipo(ids_eq.get(e, e), nombres) for e in sel.equipos))
    grupos = grupos_de_tarjetas(ix, sel, cards, filtro, maximo)  # 01/12/2026 (KQE v2, R4): por concepto si hay grupos
    if propias:                                                 # 24/11/2026: «Lo que nos han corregido», en una ficha propia
        grupos.append({"ambito": TITULO_PROPIA, "bloque": "Correcciones", "parte": 1, "partes": 1, "propia": True,
                       "tarjetas": [{"id": p["id"], "titulo": p["titulo"], "propia": True, "revision": False, "rels": [], "ref": [], "ctx": [], "peso": 0, "dudas": 0}
                                    for p in propias]})
    if un_html and len(grupos) > 1:                             # 25/11/2026: una sola ficha con un título por ámbito y tema
        secciones = secciones_de(grupos, funcional)
        grupos = [{"ambito": "", "bloque": "", "parte": 1, "partes": 1, "unica": True, "secciones": secciones,
                   "tarjetas": [c for g in grupos for c in g["tarjetas"]]}]
    lote = nombre_lote(sel, filtro, fecha)
    carpeta = Path(destino) / f"fichas_{lote}"
    carpeta.mkdir(parents=True, exist_ok=True)
    # 1) identificadores y nombre de fichero de cada ficha (las referencias cruzadas los necesitan antes de pintar)
    for g in grupos:
        objetos = sorted([c["id"] for c in g["tarjetas"] if c["revision"]] + [r for c in g["tarjetas"] for r in c["rels"]])
        base = [huella, modo, objetos, [c['id'] for c in g['tarjetas']], fecha.isoformat()] + ([] if sel.antigua() else [filtro["seleccion_huella"]]) \
            + ([borrador["sello"]] if borrador else [])
        g["ficha_id"] = f"FR-{CORTO[modo]}-{fecha:%Y%m%d}-" + hashlib.sha256(json.dumps(base).encode()).hexdigest()[:8]
        g["titulo"] = (g["ambito"] if g.get("concepto") else g["ambito"] + " · " + g["bloque"]) + (f" (parte {g['parte']} de {g['partes']})" if g["partes"] > 1 else "")
        if g.get("unica"):
            g["titulo"] = sel_txt or "Validación funcional"
        elif g.get("propia"):
            g["titulo"] = TITULO_PROPIA
        elif filtro.get("entidad"):
            g["titulo"] = f"{', '.join(filtro['entidades'][:3])}" + (f" y {len(filtro['entidades']) - 3} más" if len(filtro["entidades"]) > 3 else "") + (f" · parte {g['parte']} de {g['partes']}" if g["partes"] > 1 else "")
        if funcional:                                           # 02/12/2026: «Validación funcional · Redes · 95 preguntas»
            n_preg = sum(len(por_tarjeta.get(c["id"]) or []) for c in g["tarjetas"])
            tema = (None if g.get("unica") else TITULO_PROPIA if g.get("propia")
                    else ", ".join(filtro["entidades"][:3]) + (f" y {len(filtro['entidades']) - 3} más" if len(filtro["entidades"]) > 3 else "") if filtro.get("entidad")
                    else FF.titulo_funcional(g["ambito"] if g.get("concepto") else g["ambito"] + " · " + g["bloque"]))
            g["titulo"] = FF.titulo_ficha(eq_nombres, n_preg, tema, None if g.get("unica") or g.get("propia") else (g["parte"], g["partes"]))
        g["fichero"] = carpeta / f"{g['ficha_id']}_{_fichero(g['titulo'])}.html"
    if funcional:                                               # 02/12/2026: nombre sencillo para el equipo: «Ficha Redes 2026-12-02 16-44.html»
        nombre = "Ficha " + _nombre_simple(" y ".join(eq_nombres) if eq_nombres else "de revisión") + f" {(fecha.astimezone() if fecha.tzinfo else fecha):%Y-%m-%d %H-%M}"
        for i, g in enumerate(grupos, 1):
            g["fichero"] = carpeta / (f"{nombre}.html" if len(grupos) == 1 else f"{nombre} ({i} de {len(grupos)}).html")
    donde = {c["id"]: g for g in grupos for c in g["tarjetas"]}
    fichas, vistos_e, vistos_r = [], [], []
    for g in grupos:
        tjs = []
        for c in g["tarjetas"]:
            if c.get("propia"):                                 # 24/11/2026: tarjeta de correcciones (sin entidad ni líneas de la KB)
                tjs.append({"id": c["id"], "revision": False, "propia": True, "nombre": c["titulo"], "tipo": "Correcciones recibidas", "ent": None,
                            "rels": [], "ref": [], "ctx": []})
                continue
            t = {"id": c["id"], "revision": c["revision"], "nombre": ix.nombre(c["id"]), "tipo": ix.tipo(c["id"]),
                 "ent": item_ent(ix, c["id"], modo) if c["id"] in ix.ent else None,
                 "rels": [item_rel(ix, ix.rel[r]) for r in c["rels"]],
                 "ref": [{**item_rel(ix, ix.rel[r]), "en_tarjeta": anc[r], "en_tarjeta_nombre": ix.nombre(anc[r]),
                          "en_ficha": donde[anc[r]]["ficha_id"], "en_fichero": donde[anc[r]]["fichero"].name, "misma_ficha": donde[anc[r]] is g} for r in c["ref"]],
                 "ctx": [item_rel(ix, ix.rel[r]) for r in c["ctx"]]}
            tjs.append(t)
        afs = []
        if borrador:                                            # 24/11/2026: AF-001… en el orden de la ficha
            for t in tjs:
                t["afirmaciones"] = [{"id": f"AF-{len(afs) + n:03d}", "tarjeta": t["id"], **a} for n, a in enumerate(por_tarjeta.get(t["id"]) or [], 1)]
                afs += t["afirmaciones"]
        items = [{**t["ent"], "tarjeta": t["id"]} for t in tjs if t["revision"]] + [{**i, "tarjeta": t["id"]} for t in tjs for i in t["rels"]]
        contexto = sorted({t["id"] for t in tjs if not t["revision"] and t["ent"]} | {i["objeto"] for t in tjs for i in t["ctx"]})
        m = {"formato": FORMATO_FICHA, "ficha_id": g["ficha_id"], "lote": lote, "modo": modo, "modo_txt": MODOS[modo], "campana": campana, "huella": huella,
             "generada": fecha.strftime("%Y-%m-%dT%H:%M:%SZ"), "titulo": g["titulo"], "ambito": g["ambito"], "bloque": g["bloque"], "parte": g["parte"],
             "partes": g["partes"], "filtro": filtro, "tarjetas": tjs, "items": items, "contexto": contexto,
             "tipos": [[t, tipo_txt(t)] for t in ix.tipos], "tipos_rel": [[t, VERBOS.get(t, (bonito(t).lower(),))[0]] for t in ix.tipos_rel],
             # 24/11/2026: qué se preguntó (el registro lo guarda y el sello lo incluye) y el «Sí» de la tarjeta solo para lo que cumple los controles
             "seleccion": filtro["seleccion"], "seleccion_huella": filtro["seleccion_huella"], "seleccion_txt": sel_txt, "avisos": filtro["avisos"],
             "aprobacion_en_bloque": "solo_controlados"}
        if funcional:                                           # 02/12/2026
            m["funcional"], m["equipos_nombres"] = True, eq_nombres
        if g.get("secciones"):                                  # 25/11/2026
            m["secciones"] = g["secciones"]
        if borrador:                                            # 24/11/2026: el registro guarda las afirmaciones (el sello las incluye)
            m["afirmaciones"], m["borrador_afirmaciones"] = afs, borrador["sello"]
        # 30/11/2026 (v2.1, F5): los hechos EQUIVALENTES a uno que se pregunta (mismo hecho, otro id) van al registro con él y reciben su
        # respuesta al importar; el sello los incluye (sin ellos, el de siempre: no están en el HTML)
        eqv = (filtro.get("redundancia") or {}).get("equivalentes") or {}
        miembros = [{"objeto": mm, "clase": "REL", "firma": firma(ix.rel[mm]), "tarjeta": i["tarjeta"], "equivalente_de": i["objeto"]}
                    for i in items if i["clase"] == "REL" for mm in eqv.get(i["objeto"]) or [] if mm in ix.rel]
        m["sello"] = sello(clave, m["ficha_id"], huella, modo, items + miembros, m["seleccion_huella"], afs or None)
        g["fichero"].write_text(html(m), encoding="utf-8")
        if emisor:                                              # 27/11/2026 (v2): solo en el registro (el HMAC prueba la emisión)
            m["emitida_por"] = str(emisor)[:200]
        if filtro.get("propuestas"):                            # 01/12/2026 (KQE v2): las propuestas y conjuntos que pregunta ESTA ficha
            mios = {i["objeto"] for i in items}
            m["propuestas"] = {k: v for k, v in sorted(filtro["propuestas"].items()) if set(v) & mios}
        if eq_ids:
            m["equipos_ids"] = eq_ids
        m["fichero"] = str(g["fichero"])
        # 27/11/2026 (v2): el registro conserva, además del id y la firma ORIGINALES, lo que se revisó de cada elemento («original»: puntas,
        # tipo y huellas de las citas; nombre, tipo y alias), para traducir ids históricos y reconocer una cita nueva sobre el mismo hecho
        registro.guardar_ficha({k: v for k, v in m.items() if k not in ("tarjetas", "items", "tipos", "tipos_rel")}
                               | {"items": [{"objeto": i["objeto"], "clase": i["clase"], "firma": i["firma"], "confianza": i["confianza"], "ambitos": i["ambitos"],
                                             "revision_estado": i["revision_estado"], "dudosa": i["dudosa"],
                                             **({"original": o} if (o := original_de(ix0, i["objeto"], i["clase"])) else {}),
                                             **_f5_item(ix, ix0, i["objeto"], i["clase"], regp)} for i in items]
                                  + [{**mm, "confianza": legado(ix.rel[mm["objeto"]].get("confianza"), ix.rel[mm["objeto"]].get("confianza_motivos")),
                                      "ambitos": ix.ambitos_rel(ix.rel[mm["objeto"]]) or [SIN_AMBITO], "revision_estado": None,
                                      "dudosa": next(i["dudosa"] for i in items if i["objeto"] == mm["equivalente_de"]),
                                      **({"original": o} if (o := original_de(ix0, mm["objeto"], "REL")) else {}),
                                      **_f5_item(ix, ix0, mm["objeto"], "REL", regp)} for mm in miembros],
                                  "secciones": [{"id": t["id"], "titulo": t["nombre"], "tipo": t["tipo"]} for t in tjs],
                                  "alcance": {"equipos": list(eq_ids or []), "conjunta": bool(sel.conjunta)},          # 30/11/2026 (v2.1, F5)
                                  **({"reenvio": reenvio} if reenvio else {})})
        fichas.append(m)
        vistos_e += [i["objeto"] for i in items if i["clase"] == "ENT"]
        vistos_r += [i["objeto"] for i in items if i["clase"] == "REL"]
    cob = cobertura(ix, ents, rels, vistos_e, vistos_r, fichas)
    if cob["entidades"]["perdidas"] or cob["entidades"]["repetidas"] or cob["relaciones"]["perdidas"] or cob["relaciones"]["repetidas"]:
        raise ErrorFicha(f"Reparto incoherente: {cob['entidades']} / {cob['relaciones']}. No se dan por buenas estas fichas.")
    cob.update({"lote": lote, "modo": modo, "huella": huella, "campana": campana, "generada": fecha.strftime("%Y-%m-%dT%H:%M:%SZ"), "filtro": filtro,
                "seleccion": filtro["seleccion"], "seleccion_txt": sel_txt, "avisos": filtro["avisos"], "fuera_por_tope": fuera,
                "fichas": [{"ficha_id": m["ficha_id"], "titulo": m["titulo"], "entidades": sum(1 for i in m["items"] if i["clase"] == "ENT"),
                            "relaciones": sum(1 for i in m["items"] if i["clase"] == "REL"), "tarjetas": len(m["tarjetas"]),
                            "fichero": Path(m["fichero"]).name} for m in fichas]})
    if borrador:
        cob["afirmaciones"] = {"total": sum(len(m["afirmaciones"]) for m in fichas), "tarjetas": sum(1 for m in fichas for t in m["tarjetas"] if t.get("afirmaciones")),
                               "dudas": sum(1 for m in fichas for a in m["afirmaciones"] if a["tipo"] == "duda"), "borrador": borrador["sello"]}
        afs = [a for m in fichas for a in m["afirmaciones"]]
        comp = [a for a in afs if a.get("clase") == "comparticion"]
        fb = sorted({f for a in afs if a.get("clase") == "correccion" for f in a.get("feedback") or []})
        if comp:                                                # 24/11/2026
            cob["afirmaciones"]["comparticion"] = len(comp)
        if fb:
            cob["correcciones"] = {"ids": fb, "afirmaciones": sum(1 for a in afs if a.get("clase") == "correccion"), "tarjetas_propias": len(propias)}
    (carpeta / "cobertura.json").write_text(json.dumps(cob, ensure_ascii=False, indent=1), encoding="utf-8")
    if len(fichas) > 1:                                         # 25/11/2026: con una sola ficha no hace falta índice
        (carpeta / "indice.html").write_text(html_indice(cob, fichas), encoding="utf-8")
    return carpeta, cob, fichas


def comprobar_afirmaciones(ix: Indice, huella, registro: Registro, afirmaciones, seleccion: Seleccion, niveles=None, excluir_enviadas=False,
                           reenviar=None, motivo_reenvio=None, maximo=MAX_POR_FICHA) -> dict:
    """01/12/2026 (KQE v2, R4): el validador de generar() SIN emitir (ni ficheros, ni registro, ni marcas): comprueba el borrador relleno con
    esta selección (grupos incluidos) y esta versión de la KB, y devuelve cómo saldrían las tarjetas (secciones en orden, con su título).
    Lanza ErrorFicha con lo que hay que corregir, como generar()."""
    reenvio = reenvio_de(reenviar, motivo_reenvio)
    b = leer_afirmaciones(afirmaciones)
    ix, _, P = _vista_generacion(ix, seleccion, registro, niveles, excluir_enviadas, reenvio)
    por_tarjeta = validar_afirmaciones(b, ix, huella, registro.clave(), seleccion, P)
    grupos = grupos_de_tarjetas(ix, seleccion, P["cards"], P["filtro"], maximo)
    secs = [{"titulo": s_["titulo"], "tarjetas": [t for t in s_["tarjetas"] if por_tarjeta.get(t)]} for s_ in secciones_de(grupos)]
    afs = [a for v in por_tarjeta.values() for a in v]
    return {"tarjetas": sum(1 for v in por_tarjeta.values() if v), "afirmaciones": len(afs), "dudas": sum(1 for a in afs if a.get("tipo") == "duda"),
            "por_concepto": bool(seleccion.grupos), "secciones": [s_ for s_ in secs if s_["tarjetas"]],
            "sin_concepto": sum(len(s_["tarjetas"]) for s_ in secs if seleccion.grupos and s_["titulo"] == OTROS_CONCEPTOS),
            "seleccion_borrador": b.get("seleccion") or {}}


def cobertura(ix, ents, rels, vistos_e, vistos_r, fichas) -> dict:
    def rep(esperadas, vistos):
        return {"seleccionadas": len(esperadas), "a_revisar": len(vistos), "perdidas": sorted(set(esperadas) - set(vistos)),
                "repetidas": sorted({x for x in vistos if vistos.count(x) > 1})}
    ctx_e = {t["id"] for m in fichas for t in m["tarjetas"] if not t["revision"] and not t.get("propia")}
    ctx_r = {i["objeto"] for m in fichas for t in m["tarjetas"] for i in t["ctx"]}
    refs = sum(len(t["ref"]) for m in fichas for t in m["tarjetas"])
    est = lambda x: legado(x.get("confianza"), x.get("confianza_motivos"))  # noqa: E731
    conf = lambda xs, src: {k: sum(1 for x in xs if est(src[x]) == k) for k in sorted({est(src[x]) for x in xs})}  # noqa: E731
    return {"entidades": {**rep(ents, vistos_e), "solo_contexto": len(ctx_e), "por_confianza": conf(ents, ix.ent), "total_kb": len(ix.ent),
                          "fuera_del_lote": len(ix.ent) - len(set(ents) | ctx_e)},
            "relaciones": {**rep(rels, vistos_r), "solo_contexto": len(ctx_r), "referencias_a_otra_tarjeta": refs, "por_confianza": conf(rels, ix.rel),
                           "total_kb": len(ix.rel), "fuera_del_lote": len(ix.rel) - len(set(rels) | ctx_r)},
            "entidades_sin_relaciones_a_revisar": sum(1 for m in fichas for t in m["tarjetas"] if t["revision"] and not t["rels"])}


def _nombre_simple(s) -> str:
    """Nombre legible y válido en Windows (sin barras ni los caracteres reservados), con acentos."""
    return re.sub(r'[\/:*?"<>|]+', " ", str(s)).strip()[:60] or "de revisión"


def _fichero(s) -> str:
    s = unicodedata.normalize("NFKD", str(s))
    s = re.sub(r"[̀-ͯ]", "", s)
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")[:70] or "ficha"


# ====================================================================== afirmaciones (24/11/2026): borrador → asistente → fichas
SIN_AFIRMACIONES = (
    "No se emite una ficha de equipo sin las preguntas redactadas: la ficha que recibe un equipo funcional se escribe en el lenguaje de su negocio "
    "(sin entidades, relaciones, KB ni ids) y no se genera directamente de la KB. El flujo es: 1) previsualizar=true (qué se preguntaría, sin emitir "
    "nada); 2) preparar_afirmaciones_ficha con los mismos filtros, que deja un borrador y la guía de redacción; 3) redactar las preguntas en el "
    "borrador (si tu sesión puede leer las carpetas del equipo, apóyate en consultar); 4) generar_fichas_revision con los mismos filtros y "
    "afirmaciones=<ruta del borrador>. No se ha escrito nada. La ficha técnica (tecnica=True) es solo para el equipo Kortex y no se entrega a los equipos.")


INSTRUCCIONES_AFIRMACIONES = (
    "PLANTEAMIENTO (02/12/2026; la guía «ficha-funcional/1» completa va en «guia»). Una ficha es lo que haría un experto que ya ha leído la "
    "documentación y conoce lo que se sabe de otros equipos cuando le pregunta a otro experto: le cuenta lo que ha entendido, como si respondiera "
    "una pregunta en el chat, y le pide que lo contraste. Quien la lee es una persona del negocio que NO conoce la base de conocimiento ni qué es "
    "una «entidad» o una «relación»: el borrador solo te dice QUÉ está en duda; no copies su vocabulario. Si tu sesión puede leer las carpetas "
    "del equipo, apóyate en «consultar» (colecciones = «consulta.colecciones», kb=true) para combinar el documento directo con el conocimiento "
    "transversal, que explicas con tus palabras, sin citarlo ni atribuirlo a equipos o documentos ajenos (por su nombre, cita solo documentos "
    "del equipo). Si «consultar» no devuelve nada útil o no puedes usarlo, redacta con lo que trae el borrador (descripciones con su documento "
    "de origen y la propuesta de KQE), sin inventar y sin usar la base de conocimiento directamente: nunca es motivo para no entregar. "
    "Escribe en cada tarjeta de 1 a 2 preguntas (hasta «max_por_tarjeta»), de una o dos frases, como respondería el chat y cerradas pidiendo que "
    "lo contrasten («¿Es así como lo trabajáis?»). LENGUAJE DEL NEGOCIO, validado al generar: el texto se rechaza si lleva «entidad», «knowledge "
    "base», «KB», «tarjeta», «ficha», «alias», «identificado», «KQE», «IA», ni ids técnicos (ENT-, REL-, HK-, EK-, dec_, PSET|, DUP|); «Kortex» solo "
    "en las afirmaciones de compartición. Cada afirmación es {\"texto\": …, \"cubre\": [ids], \"tipo\": \"duda\"}. texto: como mucho 400 "
    "caracteres. cubre: los ids de «en_revision» de ESA tarjeta que pregunta; todo lo de «en_revision» tiene que quedar cubierto por al menos una "
    "afirmación. Lo de «contexto» sirve para redactar, pero no va en cubre. No inventes nada que no esté en el contexto. No toques nada más del "
    "fichero: el sello comprueba que es esta selección y esta versión de la KB. Después, llama a generar_fichas_revision con los mismos filtros y "
    "afirmaciones=<ruta>: sin afirmaciones redactadas no se emite ficha de equipo. "
    + 'POLÍTICA KQE (02/12/2026): a la ficha de un equipo solo llega lo que es suyo: una duda de negocio, una decisión que necesita su autorización o un control de calibración. Lo respaldado por la documentación y lo que KQE corrige o investiga no llega. Por eso TODO lo que hay en «en_revision» es una duda del equipo (dudosa: true): escríbelo como «duda» (tipo «duda») y NO uses "revision": "correcto" («Revisado por la IA: solo confirmar»): la ficha lo rechaza, porque nada se le pide al equipo como «solo confirmar». No hagas una segunda pasada de sentido para descargar al negocio: lo que un error de extracción demuestra lo corrige KQE, no el equipo. Si dudas de si una línea es del negocio, no la reclasifiques: plantéala como la pregunta que haría el equipo. Con muchas tarjetas, reparte el borrador en partes y redáctalas en paralelo (subagentes), con las mismas reglas. Si un elemento de «en_revision» trae «propuesta_kqe», es una DECISIÓN DE AUTORIZACIÓN: se ha encontrado algo y se propone una corrección que solo el equipo puede autorizar (riesgo alto, identidad, fusión). Plantéala como «duda» diciendo, con tus palabras, en lenguaje del negocio y sin inventar, qué se propone cambiar (kqe_propone, frase_de_kqe) y qué lo sostiene (evidencias; la cita literal está en kqe_evidencia), sin nombrar «KQE» ni usar sus ids (el texto con ellos se rechaza), y pide al equipo que autorice o corrija. Nunca como «solo confirmar».')
# 24/11/2026: compartición por niveles y correcciones de usuarios (solo si el borrador las trae)
INSTRUCCIONES_COMPARTICION = (
    "COMPARTICIÓN. «contexto.comparticion» trae los documentos de la tarjeta con lo que Kortex ha detectado (nivel_detectado de 0 a 4, "
    "ver «niveles», y su motivo) y las reglas que ya les afectan. Por cada documento con pide_afirmacion: true escribe, en esa misma "
    "tarjeta y mezclada con las demás, una afirmación {\"clase\": \"comparticion\", \"texto\": …, \"tipo\": \"confirma\" | \"duda\", "
    "\"cubre\": [ids de esos documentos], \"ambito\": \"DOC\" | \"ENTITY\" | \"COLL\" | \"TEAM\", \"id\": …, \"nivel\": 0–4} que diga en "
    "lenguaje funcional qué podrá contar Kortex de ese tema o documento a otros equipos, como lo entendería un experto del negocio: "
    "«Sobre el inventario de interfaces, Kortex explicará qué hace cada interfaz, pero no sus direcciones ni servidores.», «El documento de "
    "configuración de entornos contiene contraseñas, así que Kortex no lo usará para responder.». Nunca jerga («nivel 2», «DOC», «ENTITY») "
    "en el texto: el nivel va en «nivel». Piensa en el TEMA: si un documento es sensible por su tema (un proyecto, un cliente, un litigio, un "
    "asunto con una administración), afirma sobre la entidad del tema (ambito ENTITY y su id de la KB) para que valga para todos sus "
    "documentos, presentes y futuros, y no vayas documento a documento; si lo sensible es el propio documento (contraseñas, datos "
    "personales), sobre el documento (DOC y su id). audiencia (\"all\", \"contract\" o lista de equipos) y resto (lo que ve quien no está en "
    "la audiencia) son opcionales: por defecto, cualquier equipo. Si lo detectado no te cuadra con el contexto, plantéalo como «duda». "
    "Una regla DOC se fija SOLO sobre su documento (su id): una afirmación por documento; para varios documentos del mismo tema, ENTITY. "
    f"Como mucho {MAX_COMPARTICION} por tarjeta (o una por documento, si la tarjeta pide más de {MAX_COMPARTICION} documentos).")
INSTRUCCIONES_CORRECCIONES = (
    "CORRECCIONES. «contexto.correcciones» trae lo que quienes consultan a Kortex le han corregido y aún no se ha validado. Convierte cada "
    "una en una afirmación {\"clase\": \"correccion\", \"texto\": …, \"tipo\": \"confirma\" | \"duda\", \"feedback\": [ids]} en lenguaje "
    "funcional, como un hecho que el equipo confirma o no («SIC y Delta son la misma aplicación: Distribución la llama SIC y Comercial, "
    "Delta.»), sin decir quién la hizo ni que es una corrección; todas las de la tarjeta, cubiertas. Las tarjetas «Lo que nos han "
    "corregido» solo llevan correcciones (las que no tocan ninguna entidad de las tarjetas).")


def _corto(t, n) -> str:
    t = re.sub(r"\s+", " ", str(t or "")).strip()
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


def _equipos_de(ix: Indice, x) -> list:
    eq = []
    for d in sorted(docs_de(x)):
        doc = ix.doc.get(d) or {}
        v = doc.get("equipo_nombre") or doc.get("equipo") or doc.get("team_id")
        if v and v not in eq:
            eq.append(str(v))
    return eq[:4]


def _desc_una(ix: Indice, oid) -> str:
    e = ix.ent.get(oid)
    if e:
        d = next((d.get("texto") for d in e.get("descripciones") or [] if d.get("texto")), "")
        return _corto(d, 140)
    return ""


def _descripciones_pack(ix: Indice, eid) -> list:
    vistas, out = set(), []
    for d in (ix.ent.get(eid) or {}).get("descripciones") or []:
        k = norm(d.get("texto"))
        if not k or k in vistas:
            continue
        vistas.add(k)
        out.append({"texto": _corto(d["texto"], MAX_DESC_PACK), "documento": ix.doc_nombre(d["doc_id"]) if d.get("doc_id") else ""})
        if len(out) == 3:
            break
    return out


TIPO_PROPUESTA_TXT = {"DESCARTAR_PROPUESTA": "descartar la propuesta pendiente", "CORREGIR_RELACION": "corregir la relación", "INVERTIR_SENTIDO": "invertir el sentido",
                      "QUITAR_ALIAS": "quitar el alias", "CORREGIR_VALOR": "corregir el valor", "CORREGIR_CONDICION": "corregir la condición",
                      "CORREGIR_VIGENCIA": "corregir la vigencia", "NO_EXISTE_EN_FUENTE": "quitarlo porque la fuente no lo dice",
                      "AUTORIZAR_CORRECCION": "una corrección que KQE ha preparado", "REVISAR_AFIRMACION": "revisar una afirmación que la fuente no sostiene"}


def propuesta_kqe_txt(p: dict) -> dict:
    """02/12/2026: lo que KQE propone (o ha encontrado) sobre un elemento que se pregunta como decisión de autorización, para que quien redacta la
    ficha lo plantee al equipo como esa decisión (qué propone KQE y por qué), no como «solo confirmar». Códigos, ids y la frase de KQE; la cita
    literal sigue en kqe_evidencia(ref=…)."""
    t = str(p.get("tipo") or "")
    return {k: v for k, v in {
        "kqe_propone": TIPO_PROPUESTA_TXT.get(t) or t.lower().replace("_", " "), "riesgo": p.get("riesgo"), "diagnostico": p.get("diagnostico"),
        "motivo_codigo": p.get("reason_code"), "frase_de_kqe": _corto(p.get("motivo"), 300),
        "evidencias": [str(e.get("ref")) for e in p.get("evidencias") or [] if isinstance(e, dict) and e.get("ref")][:6],
        "ejecucion": p.get("run"), "trabajo": p.get("work")}.items() if v not in (None, "", [])}


def _rel_pack(ix: Indice, rid, eid, en_revision=True) -> dict:
    r = ix.rel[rid]
    otro = r["destino"] if r["origen"] == eid else r["origen"]
    ev = next((e for e in r.get("evidencias") or [] if e.get("cita")), None)
    x = {"id": rid, "clase": "RELACION", "texto": frase(ix, r), "estado": ix.estado_txt(estado_de(r))}
    if en_revision:
        x.update({"dudosa": dudosa(r), "otra": {"id": otro, "nombre": ix.nombre(otro), "tipo": ix.tipo(otro), "descripcion": _desc_una(ix, otro)},
                  "cita": _corto((ev or {}).get("cita"), 200), "documento": ix.doc_nombre(ev["doc_id"]) if ev and ev.get("doc_id") else ""})
        if r.get("_propuesta_kqe"):
            x["propuesta_kqe"] = propuesta_kqe_txt(r["_propuesta_kqe"])
    return x


def elementos_tarjeta(c) -> list:
    """Lo que se revisa en una tarjeta: su entidad (si está en revisión) y las relaciones que se revisan en ella."""
    return ([c["id"]] if c["revision"] else []) + list(c["rels"])


def contexto_tarjeta(ix: Indice, c, anc) -> dict:
    """El paquete de contexto de una tarjeta para que el asistente redacte: pequeño, con ids estables y sin nada que no esté en la KB."""
    eid = c["id"]
    e = ix.ent.get(eid) or {}
    ent = {"id": eid, "nombre": ix.nombre(eid), "tipo": ix.tipo(eid), "ambitos": ix.ambitos(eid) or [SIN_AMBITO], "equipos": _equipos_de(ix, e),
           "alias": list(e.get("alias") or [])[:5], "descripciones": _descripciones_pack(ix, eid),
           "documentos": [ix.doc_nombre(d) for d in (e.get("documentos") or [])[:5]], "estado": ix.estado_txt(estado_de(e)) if e else ""}
    en_rev = []
    if c["revision"]:
        en_rev.append({"id": eid, "clase": "ENTIDAD", "texto": f"«{ix.nombre(eid)}» se identifica como {ix.tipo(eid).lower()}.",
                       "estado": ix.estado_txt(estado_de(e)), "dudosa": dudosa(e),
                       **({"propuesta_kqe": propuesta_kqe_txt(e["_propuesta_kqe"])} if e.get("_propuesta_kqe") else {}),
                       **({"posibles_duplicados": [ix.nombre(o) for _, o in ix.dups.get(eid)]} if ix.dups.get(eid) else {})})
    en_rev += [_rel_pack(ix, r, eid) for r in c["rels"]]
    orden = {"VALIDADO": 0, "PENDIENTE_VALIDAR": 1}
    ctx = [{**_rel_pack(ix, r, eid, False), "nota": f"se revisa en la tarjeta de {ix.nombre(anc[r])}"} for r in c["ref"]]
    ctx += [_rel_pack(ix, r, eid, False) for r in c["ctx"]]
    ctx.sort(key=lambda x: orden.get(estado_de(ix.rel[x["id"]]), 2))
    return {"entidad": ent, "en_revision": en_rev, "contexto": ctx[:MAX_CTX_PACK], "contexto_sin_mostrar": max(0, len(ctx) - MAX_CTX_PACK)}


def sello_borrador(clave: bytes, ix: Indice, huella, sel: Seleccion, cards, anexo=None) -> str:
    """Qué tarjetas y elementos (con su firma) entran con esta selección y esta versión de la KB: el borrador solo vale para eso.
    24/11/2026: con anexo (qué documentos piden afirmación de compartición y qué correcciones lleva cada tarjeta), también eso."""
    base = {"huella": huella, "seleccion": sel.huella(),
            "tarjetas": sorted([c["id"], sorted([o, firma_de(ix, o, "ENT" if o == c["id"] and c["revision"] else "REL")] for o in elementos_tarjeta(c))]
                               for c in cards.values() if elementos_tarjeta(c))}
    if anexo:
        base["anexo"] = hashlib.sha256(json.dumps(anexo, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return hmac.new(clave, json.dumps(base, sort_keys=True, ensure_ascii=False).encode(), hashlib.sha256).hexdigest()[:32]


# ---------------------------------------------------------------------- 24/11/2026: compartición (nivel por documento y reglas vigentes)
def conf_doc(d) -> dict | None:
    """El nivel detectado de un documento (kb.json → KB servida), si viene bien formado."""
    c = (d or {}).get("confidencialidad")
    if not isinstance(c, dict) or isinstance(c.get("nivel"), bool) or not isinstance(c.get("nivel"), int) or not 0 <= c["nivel"] <= 4:
        return None
    return c


def nivel_txt(n) -> str:
    return f"{NIVELES[n][0]}: {NIVELES[n][1]}"


def sobre_txt(ix: Indice, ambito, oid) -> str:
    if ambito == "DOC":
        return f"el documento «{ix.doc_nombre(oid)}»"
    if ambito == "ENTITY":
        return f"el tema «{ix.nombre(oid)}» (y todo lo que está en torno a él)"
    if ambito == "CONTRACT":
        return "todos los contratos" if oid == "*" else f"el contrato {oid}"
    return {"COLL": "la carpeta", "TEAM": "el equipo", "AREA": "el área"}.get(ambito, str(ambito).lower()) + f" {oid}"


def para_txt(aud) -> str:
    if aud in (None, "all"):
        return "cualquier equipo"
    if aud == "contract":
        return "los equipos del mismo contrato"
    return ("el equipo " if len(aud) == 1 else "los equipos ") + ", ".join(str(x) for x in aud)


def regla_txt(ix: Indice, r: dict) -> str:
    """Una regla en castellano llano (para el administrador y para Claude; al revisor no se le enseña así)."""
    n, aud = r.get("nivel"), r.get("audiencia") or "all"
    oid = r.get("objetivo") if r.get("objetivo") is not None else r.get("id")
    t = f"{sobre_txt(ix, r.get('ambito'), oid)}: para {para_txt(aud)}, " + (f"{NIVELES[n][0].lower()} ({NIVELES[n][1].rstrip('.').lower()})"
                                                                            if isinstance(n, int) and 0 <= n <= 4 else str(n))
    if aud != "all" and isinstance(r.get("resto"), int) and 0 <= r["resto"] <= 4:
        t += f"; para el resto, {NIVELES[r['resto']][0].lower()}"
    return t


def _regla_ctx(ix: Indice, r: dict) -> dict:
    n = r.get("nivel")
    return {"ambito": r.get("ambito"), "id": r.get("id"), "sobre": sobre_txt(ix, r.get("ambito"), r.get("id")), "nivel": n,
            "que_se_comparte": nivel_txt(n) if isinstance(n, int) and 0 <= n <= 4 else "", "audiencia": r.get("audiencia") or "all",
            **({"resto": r["resto"]} if r.get("audiencia") not in (None, "all") and r.get("resto") is not None else {}),
            "motivo": _corto(r.get("motivo"), 200), "decidido_en": r.get("origen") or ""}


class Reglas:
    """Reglas vigentes de compartición (p3_kx_nivel.listar) indexadas por lo que tocan."""

    def __init__(self, reglas):
        self.por = {}
        for r in reglas or []:
            if isinstance(r, dict) and r.get("ambito") in ("DOC", "COLL", "TEAM", "AREA", "CONTRACT", "ENTITY") and r.get("id") is not None:
                self.por[(r["ambito"], str(r["id"]))] = r

    def de_doc(self, ix: Indice, d, ents) -> list:
        doc = ix.doc.get(d) or {}
        claves = [("DOC", d)] + [("ENTITY", e) for e in sorted(ents)] + [("COLL", str(c)) for c in doc_coleccion(doc)] + [("TEAM", str(t)) for t in doc_equipo(doc)]
        return [self.por[k] for k in dict.fromkeys(claves) if k in self.por]

    def tema(self, eid) -> dict | None:
        return self.por.get(("ENTITY", eid))


def ents_por_doc(ix: Indice) -> dict:
    out = {}
    for eid, e in ix.ent.items():
        for d in docs_de(e):
            out.setdefault(d, set()).add(eid)
    for d, doc in ix.doc.items():
        out.setdefault(d, set()).update(x for x in doc.get("entidades") or [] if x in ix.ent)
    return out


CONJUNTA_SIN_PERMISO = "CONJUNTA_SIN_PERMISO"


def team_doc(d) -> str:
    """27/11/2026 (v2): el equipo de un documento, por su IDENTIFICADOR (team_id; la KB servida lo trae en «equipo»). Nunca por nombre."""
    return str(d.get("team_id") or d.get("equipo") or "").strip()


def es_base(d) -> bool:
    """El Excel base (catálogo) y las fuentes que declara: no son de ningún equipo y valen para todos."""
    return not team_doc(d) and (d.get("origen_dato") == "BASE_EXCEL" or d.get("raiz") == "BASE" or _ubic(d).get("raiz") == "BASE")


def _id_convenido(v) -> str:
    return "T-" + re.sub(r"[^A-Z0-9]+", "-", norm(v).upper()).strip("-")


def resolver_equipos(ix: Indice, valores) -> dict:
    """27/11/2026 (v2): cada equipo pedido → su team_id, de forma EXACTA y sin ambigüedad: el identificador tal cual (T-REDES), el nombre
    oficial que traiga la KB (equipo_nombre, igual entero) o el identificador convenido del nombre («Redes» → T-REDES). Nada de
    coincidencias parciales: «Redes» nunca es «Redes Gas» ni T-REDES-2, y un equipo renombrado sigue siendo el mismo team_id."""
    ids = sorted({team_doc(d) for d in ix.doc.values()} - {""})
    nombres = {}
    for d in ix.doc.values():
        if team_doc(d) and d.get("equipo_nombre"):
            nombres.setdefault(team_doc(d), set()).add(norm(d["equipo_nombre"]))
    out = {}
    for v in valores:
        s_ = str(v).strip()
        c = ([t for t in ids if t.upper() == s_.upper()] or [t for t in ids if norm(s_) and norm(s_) in nombres.get(t, ())]
             or [t for t in ids if t.upper() == _id_convenido(s_)])
        if not c:
            raise ErrorFicha(f"No hay documentos del equipo «{v}» en la KB." + (f" Hay: {', '.join(ids[:15])}" + (" …" if len(ids) > 15 else "") + "." if ids else ""))
        if len(c) > 1:
            raise ErrorFicha(f"«{v}» puede ser más de un equipo ({', '.join(c)}): indica su identificador.")
        out[v] = c[0]
    return out


def docs_por_equipo(ix: Indice, sel: Seleccion) -> dict:
    """27/11/2026 (v2): {team_id: [doc_id]} de los equipos de la selección, por identificador (para pedir los niveles efectivos)."""
    eqs = list(dict.fromkeys(resolver_equipos(ix, sel.equipos).values()))
    return {t: sorted(k for k, d in ix.doc.items() if team_doc(d) == t) for t in eqs}


def _nivel(niveles, d, equipo) -> int:
    try:
        n = int(((niveles or {}).get(d) or {}).get(equipo))
    except (TypeError, ValueError):
        return 0
    return n if 0 <= n <= 4 else 0


def acotar(ix: Indice, sel: Seleccion, niveles=None) -> Indice:
    """26/11/2026: con filtro de equipo, la ficha trata SOLO de lo que respaldan los documentos que ese equipo carga (no de todo lo que
    su gente pueda leer). Vista de la KB donde: los documentos son los del equipo; una entidad o relación entra si alguno de sus
    documentos es del equipo; y de cada una solo quedan las descripciones, menciones, citas y documentos del equipo (y los del Excel
    base, que no son de ningún equipo). Lo que solo respaldan documentos de otros equipos no se ve, ni como contexto. El estado de
    confianza es el de la KB (global). La firma sigue siendo la de la KB completa, para que la importación no vea cambios que no hay.
    Sin filtro de equipo devuelve el mismo índice.
    27/11/2026 (v2): todo por IDENTIFICADORES (team_id del documento y doc_id de cada evidencia), nunca por texto; una evidencia sin
    documento identificable no entra; un alias que solo aparece en documentos de fuera, tampoco. Ficha CONJUNTA: cada evidencia de un
    equipo que vayan a ver los otros necesita nivel efectivo 4 para cada uno de ellos (niveles = {doc_id: {team_id: nivel}}, del
    servidor); sin niveles no se genera, y si con ellos no queda nada que preguntar, tampoco (CONJUNTA_SIN_PERMISO)."""
    if not sel.equipos:
        return ix
    equipos = list(dict.fromkeys(resolver_equipos(ix, sel.equipos).values()))
    equipo_de = {k: team_doc(d) for k, d in ix.doc.items()}
    propios = {k for k, t in equipo_de.items() if t in equipos}
    base = {k for k, d in ix.doc.items() if es_base(d)}
    avisos = []
    if sel.conjunta:
        if len(equipos) < 2:
            raise ErrorFicha("La ficha conjunta es de dos o más equipos DISTINTOS: los indicados son el mismo equipo.")
        if niveles is None:
            raise ErrorFicha(f"{CONJUNTA_SIN_PERMISO}: no se ha podido comprobar qué puede ver cada equipo de los documentos del otro (niveles "
                             "efectivos de la ingesta): la ficha conjunta no se genera.")
        visibles = {d for d in propios if all(_nivel(niveles, d, o) == 4 for o in equipos if o != equipo_de[d])}
    else:
        visibles = propios
    ok = visibles | base

    def docs_x(x):
        return {y for y in (x.get("doc_id"), (x.get("evidencia") or {}).get("doc_id")) if y}

    def filtra(xs, ok_):
        return [x for x in xs or [] if isinstance(x, dict) and docs_x(x) and docs_x(x) <= ok_]

    def vista_ent(e, ok_):
        men = filtra(e.get("menciones"), ok_)
        dentro = {norm(m.get("nombre_en_documento")) for m in men}
        fuera_n = {norm(m.get("nombre_en_documento")) for m in e.get("menciones") or [] if isinstance(m, dict) and m not in men} - dentro
        return {**e, "documentos": [d for d in e.get("documentos") or [] if d in ok_], "descripciones": filtra(e.get("descripciones"), ok_),
                "menciones": men, **({"evidencias": filtra(e.get("evidencias"), ok_)} if "evidencias" in e else {}),
                "alias": [a for a in e.get("alias") or [] if norm(a) not in fuera_n], "_firma": firma_ent(e)}

    def eq_de(x, vis):
        return {equipo_de[d] for d in docs_de(x) if d in vis}

    ents = []
    for e in ix.ent.values():
        x = vista_ent(e, ok)
        if docs_de(x) & visibles:
            ents.append(x)
    ids = {e["entidad_id"] for e in ents}
    rels = []
    for r in ix.rel.values():
        x = {**r, "documentos": [d for d in r.get("documentos") or [] if d in ok], "evidencias": filtra(r.get("evidencias"), ok), "_firma": firma(r)}
        if docs_de(x) & visibles and all(k in ids or k in ix.nodos for k in (r["origen"], r["destino"])):
            rels.append(x)
    D = {**ix.D, "documentos": [d for d in ix.D.get("documentos") or [] if d["doc_id"] in ok], "entidades": ents, "relaciones": rels,
         "posibles_duplicados": [d for d in ix.D.get("posibles_duplicados") or [] if d.get("entidad_a") in ids and d.get("entidad_b") in ids]}
    v = Indice(D, ix.rev)
    v.politica_kqe = getattr(ix, "politica_kqe", None)           # 02/12/2026: la política de fichas sigue valiendo en la vista del equipo
    v.tipos, v.tipos_rel = ix.tipos, ix.tipos_rel                # los desplegables de tipos son los del catálogo, no los que quedan
    # 26/11/2026: lo individual y lo conjunto se separan. Ficha de un equipo: no se pregunta lo que respaldan también documentos de otro equipo
    # (eso va en la ficha conjunta de los equipos implicados). Ficha conjunta (sel.conjunta): solo se pregunta lo que respaldan documentos de
    # dos o más de los equipos pedidos, con las descripciones y citas de todos ellos que los otros pueden ver (nivel 4), para que lo
    # revisen entre los dos.
    if sel.conjunta:
        v.fuera_ents = {e["entidad_id"] for e in ents if len(eq_de(e, visibles)) < 2}
        v.fuera_rels = {r["relacion_id"] for r in rels if len(eq_de(r, visibles)) < 2}
        todos = propios | base
        antes = sum(1 for e in ix.ent.values() if len(eq_de(vista_ent(e, todos), propios)) >= 2) \
            + sum(1 for r in ix.rel.values() if len(eq_de(r, propios)) >= 2)
        ahora = len(ents) - len(v.fuera_ents) + len(rels) - len(v.fuera_rels)
        if antes and not ahora:
            raise ErrorFicha(f"{CONJUNTA_SIN_PERMISO}: lo que comparten estos equipos ({_pl(antes, 'elemento', 'elementos')}) se apoya en documentos "
                             "que el otro equipo no puede ver con cita y fuente (nivel efectivo menor que 4): la ficha conjunta no se genera.")
        if ahora < antes:
            avisos.append(f"{_pl(antes - ahora, 'elemento compartido no entra', 'elementos compartidos no entran')} en la ficha conjunta porque sus "
                          "evidencias no se pueden enseñar al otro equipo (nivel efectivo menor que 4).")
        ocultos = len(propios - visibles)
        if ocultos:
            avisos.append(f"Fuera de la ficha conjunta, por permisos: {_pl(ocultos, 'documento', 'documentos')} que el otro equipo no puede ver con "
                          "cita y fuente.")
    else:
        ajeno = lambda x: bool(docs_de(x) - propios - base)  # noqa: E731 — también documentos sin equipo identificable o que no están en la KB
        v.fuera_ents = {e["entidad_id"] for e in ix.ent.values() if e["entidad_id"] in ids and ajeno(e)}
        v.fuera_rels = {r["relacion_id"] for r in ix.rel.values() if r["relacion_id"] in {x["relacion_id"] for x in rels} and ajeno(r)}
    v.avisos_vista = avisos
    return v


def docs_de_equipos(ix: Indice, sel: Seleccion):
    """25/11/2026: los documentos de los equipos de la selección (None si no se filtra por equipo): solo por ellos se pregunta la
    compartición; la de un documento la decide el equipo que lo subió, no otro que comparte la entidad. 27/11/2026 (v2): por team_id."""
    if not sel.equipos:
        return None
    eqs = set(resolver_equipos(ix, sel.equipos).values())
    return {k for k, d in ix.doc.items() if team_doc(d) in eqs}


def comparticion_tarjetas(ix: Indice, ids, reglas=None, propios=None) -> tuple[dict, dict]:
    """Por tarjeta (en el orden de la ficha): sus documentos con el nivel detectado, su motivo y las reglas que ya les afectan, y la
    regla del tema (la entidad de la tarjeta). Cada documento detectado por debajo de «Total» y sin decisión de una persona (regla DOC o
    ENTITY) se pregunta en UNA sola tarjeta: la primera en la que sale. Devuelve ({tarjeta: contexto}, {documento: tarjeta que lo pregunta})."""
    R, epd, asignado, out = Reglas(reglas), ents_por_doc(ix), {}, {}
    for eid in ids:
        e = ix.ent.get(eid)
        if not e:
            continue
        docs = []
        cand = [d for d in docs_de(e) if d in ix.doc]
        cand.sort(key=lambda d: (propios is not None and d not in propios, (conf_doc(ix.doc[d]) or {}).get("nivel", 5), clave_es(ix.doc_nombre(d)), d))
        for d in cand:
            c, rs = conf_doc(ix.doc[d]), R.de_doc(ix, d, epd.get(d) or ())
            if not c and not rs:
                continue
            humana = any(r["ambito"] in ("DOC", "ENTITY") for r in rs)
            ajeno = propios is not None and d not in propios                 # 25/11/2026: de otro equipo: no lo decide esta ficha
            ya = (getattr(ix, "niveles_vigentes", None) or {}).get(d)        # 30/11/2026 (v2.1, F5): ya preguntado en una ficha vigente
            pide = bool(c) and c["nivel"] < 4 and not humana and d not in asignado and not ajeno and not ya
            if pide:
                asignado[d] = eid
            doc = ix.doc[d]
            x = {"id": d, "nombre": ix.doc_nombre(d), "equipo": ", ".join(str(v) for v in doc_equipo(doc)[:1]), "carpeta": ", ".join(str(v) for v in doc_coleccion(doc)[:1])}
            if c:
                x.update({"nivel_detectado": c["nivel"], "que_se_comparte": nivel_txt(c["nivel"]), "motivo": _corto(c.get("motivo"), 240),
                          "criterios": list(c.get("criterios") or [])[:5], "como_se_detecto": c.get("origen") or ""})
            x["reglas"] = [_regla_ctx(ix, r) for r in rs]
            x["pide_afirmacion"] = pide
            if ajeno:
                x["de_otro_equipo"] = True
                x["se_pregunta_en"] = "la ficha de su equipo (" + (x["equipo"] or "otro equipo") + ")"
            elif ya and not humana and bool(c) and c["nivel"] < 4:
                x["se_pregunta_en"] = f"la ficha {ya['ficha_id']}, ya emitida y pendiente de respuesta"
            elif not pide and asignado.get(d) not in (None, eid):
                x["se_pregunta_en"] = f"la tarjeta de {ix.nombre(asignado[d])}"
            docs.append(x)
            if len(docs) == MAX_DOCS_COMP:
                break
        tema = R.tema(eid)
        if docs or tema:
            out[eid] = {"documentos": docs, **({"regla_del_tema": _regla_ctx(ix, tema)} if tema else {})}
    return out, asignado


# ---------------------------------------------------------------------- 24/11/2026: correcciones de usuarios (feedback) → tarjetas
def _nombres_kb(ix: Indice) -> tuple[dict, set]:
    """(norm(nombre o alias) → entidades, siglas): las siglas de 3 letras («SIC», «SAP») también se buscan en un texto."""
    idx, siglas = {}, set()
    for eid, e in ix.ent.items():
        for n in [ix.nombre(eid), e.get("nombre"), *(e.get("alias") or [])]:
            if n and norm(n):
                idx.setdefault(norm(n), []).append(eid)
                if len(norm(n)) == 3 and str(n).strip().isupper():
                    siglas.add(norm(n))
    return idx, siglas


def _ids_de(v) -> list:
    return [str(x).strip()[:200] for x in (v if isinstance(v, (list, tuple)) else []) if isinstance(x, str) and x.strip()]


def objetos_de_feedback(x: dict) -> list:
    """27/11/2026 (v2): los objetos de la KB que una corrección trae POR IDENTIFICADOR (base.entidades_ids, base.objetos, objetos, o
    entidades de la base que vengan con su id). Los NOMBRES de la base y el texto no cuentan: un homónimo de otro equipo o una entidad
    renombrada no se cuelan por parecerse."""
    b = x.get("base") if isinstance(x.get("base"), dict) else {}
    ids = _ids_de(b.get("entidades_ids")) + _ids_de(b.get("objetos")) + _ids_de(x.get("objetos"))
    ids += [str(e.get("id") or e.get("entidad_id")).strip() for e in b.get("entidades") or [] if isinstance(e, dict) and (e.get("id") or e.get("entidad_id"))]
    return list(dict.fromkeys(ids))


def docs_de_feedback(x: dict) -> list:
    """27/11/2026 (v2): los documentos (doc_id) en que se apoyó la respuesta corregida, si la ingesta los trae."""
    b = x.get("base") if isinstance(x.get("base"), dict) else {}
    return list(dict.fromkeys(_ids_de(b.get("doc_ids")) + _ids_de(b.get("documentos_ids")) + _ids_de(x.get("doc_ids"))))


def equipos_de_feedback(x: dict) -> set:
    """27/11/2026 (v2): los equipos (team_id) de quien hizo la corrección, tal como los guarda la ingesta."""
    return set(_ids_de(x.get("equipos")))


def entidades_de_feedback(ix: Indice, x: dict, nombres=None) -> list:
    """Entidades de la KB (de esta vista) que toca una corrección. 27/11/2026 (v2): SOLO por identificador (objetos_de_feedback); antes
    se casaban nombres y alias de la base y del texto, y así entraban homónimos de otros equipos. `nombres` se ignora (compatibilidad)."""
    return [e for e in objetos_de_feedback(x) if e in ix.ent]


def _corr_ctx(ix: Indice, x: dict, toca) -> dict:
    """Lo que Claude necesita para convertir la corrección en afirmación. SIN quién la hizo ni su equipo (no va a la ficha)."""
    b = x.get("base") if isinstance(x.get("base"), dict) else {}
    return {"id": x["id"], "correccion": _corto(" · ".join(str(c.get("texto") or "") for c in x.get("correcciones") or [] if isinstance(c, dict) and c.get("texto")), 1200),
            "pregunta": _corto(x.get("pregunta"), 300), **({"lo_que_respondio_kortex": _corto(x["respuesta"], 400)} if x.get("respuesta") else {}),
            "temas": [str(t)[:80] for t in list(b.get("temas") or [])[:6]], "entidades_que_toca": [{"id": e, "nombre": ix.nombre(e)} for e in toca[:5]],
            "recibida": str(x.get("creado") or "")[:10]}


def sin_alcance(sel: Seleccion) -> bool:
    """Selección sin filtros de alcance (equipo, carpeta, documento, entidad…): las correcciones que no casan van a tarjetas propias."""
    return not (sel.ambito or sel.equipos or sel.colecciones or sel.documentos or sel.lotes or sel.desde or sel.tipos or sel.familias or sel.entidades or sel.origen
                or sel.objetos)


def solo_equipos(sel: Seleccion) -> bool:
    """27/11/2026 (v2): la ficha de unos equipos sin más filtros de alcance: lo que corrigió su gente, sin entidad, va en sus tarjetas propias."""
    return bool(sel.equipos) and not sel.conjunta and not (sel.ambito or sel.colecciones or sel.documentos or sel.lotes or sel.desde or sel.tipos
                                                           or sel.familias or sel.entidades or sel.origen or sel.objetos)


def colocar_correcciones(ix: Indice, ids, feedback, sel: Seleccion) -> tuple[dict, list, list]:
    """Cada corrección pendiente a la tarjeta de la primera entidad que toca y que está en esta tanda; si no toca ninguna (o la tarjeta ya
    lleva MAX_CORR_TARJETA), a «Lo que nos han corregido» (solo sin filtros de alcance: con filtros, se avisa y queda para otra tanda).
    Devuelve ({tarjeta: [contexto]}, [tarjetas propias], avisos).
    27/11/2026 (v2): todo por IDENTIFICADORES. La tarjeta, por el id de la entidad que trae la corrección (nunca por su nombre). Con filtro
    de equipo, solo entran las correcciones de personas de ESOS equipos (team_id de la corrección) y, si traen los documentos en que se
    apoyó la respuesta, solo si son de esos equipos o del Excel base; lo de otros equipos va en la ficha de su equipo. La ficha conjunta
    no lleva correcciones (cada equipo confirma las suyas en su ficha). Sin la entidad por id, en la ficha de un equipo (sin más filtros)
    van a sus tarjetas propias «Lo que nos han corregido»."""
    en, propias, fuera, ajenas, avisos = {}, [], 0, 0, []
    ya_fb, enviadas = getattr(ix, "fb_vigentes", None) or {}, 0     # 30/11/2026 (v2.1, F5): ya en una ficha emitida y vigente
    ids = [i for i in ids if i in ix.ent]
    eqs = set(resolver_equipos(ix, sel.equipos).values()) if sel.equipos and not sel.conjunta else None
    docs_ok = {k for k, d in ix.doc.items() if team_doc(d) in eqs or es_base(d)} if eqs else None
    propias_ok = sin_alcance(sel) or solo_equipos(sel)
    for x in feedback or []:
        if not isinstance(x, dict) or not FB_ID.fullmatch(str(x.get("id") or "")) or str(x.get("estado") or "") in ("incorporada", "descartada"):
            continue
        if not any(isinstance(c, dict) and str(c.get("texto") or "").strip() for c in x.get("correcciones") or []):
            continue
        if x["id"] in ya_fb:
            enviadas += 1
            continue
        if sel.conjunta:
            ajenas += 1
            continue
        if eqs is not None:
            dd = set(docs_de_feedback(x))
            if not eqs <= equipos_de_feedback(x) or (dd and not dd <= docs_ok):
                ajenas += 1
                continue
        toca = entidades_de_feedback(ix, x)
        t = next((e for e in toca if e in ids and len(en.get(e) or []) < MAX_CORR_TARJETA), None)
        if t:
            en.setdefault(t, []).append(_corr_ctx(ix, x, toca))
        elif propias_ok:
            if not propias or len(propias[-1]["correcciones"]) >= MAX_CORR_TARJETA:
                propias.append({"id": f"{PROPIA}-{len(propias) + 1}", "titulo": TITULO_PROPIA + (f" ({len(propias) + 1})" if propias else ""), "correcciones": []})
            propias[-1]["correcciones"].append(_corr_ctx(ix, x, toca))
        else:
            fuera += 1
    if len(propias) > 1:
        propias[0]["titulo"] = f"{TITULO_PROPIA} (1)"
    if fuera:
        avisos.append(f"{_pl(fuera, 'corrección de usuarios no toca', 'correcciones de usuarios no tocan')} ninguna tarjeta de esta selección: "
                      "saldrán en una tanda sin filtros (o en la de su entidad).")
    if enviadas:
        avisos.append(f"{_pl(enviadas, 'corrección de usuarios ya está', 'correcciones de usuarios ya están')} en fichas emitidas y pendientes de "
                      "respuesta: no se repiten.")
    if ajenas:
        avisos.append(f"{_pl(ajenas, 'corrección de usuarios no entra', 'correcciones de usuarios no entran')} en esta ficha: "
                      + ("la ficha conjunta no lleva correcciones (cada equipo confirma las suyas en su ficha)." if sel.conjunta else
                         "son de personas de otros equipos o se apoyan en documentos de otros equipos; van en la ficha de su equipo."))
    return en, propias, avisos


def colecciones_de_consulta(ix: Indice, sel: Seleccion, cards: dict) -> list:
    """02/12/2026: las carpetas (collection_id) del equipo de la ficha, para que quien redacta consulte a Kortex solo sobre ellas
    (consultar(colecciones=…)). Con equipos, todas las de sus documentos (la vista ya está acotada); sin ellos, las de los documentos que
    respaldan lo que se pregunta."""
    docs = set(ix.doc)
    if not sel.equipos:
        docs = set()
        for c in cards.values():
            for o in elementos_tarjeta(c):
                x = (ix.ent if o == c["id"] and c["revision"] else ix.rel).get(o)
                docs |= docs_de(x) if x else set()
    return sorted({str(k) for d in docs if d in ix.doc for k in doc_coleccion(ix.doc[d])})


def preparar_afirmaciones(ix: Indice, huella, campana, registro: Registro, destino: Path, modo=None, ambito=None, entidad=None, fecha=None, seleccion=None,
                          reglas=None, feedback=None, niveles=None, excluir_enviadas=False, reenviar=None, motivo_reenvio=None, **filtros):
    """Paso 1: el borrador afirmaciones_<lote>.json con el contexto de cada tarjeta (las mismas que generar() con esta selección) y las
    afirmaciones vacías para que las escriba el asistente. No escribe en la KB ni llama a ningún modelo. Devuelve (ruta, borrador).
    24/11/2026: reglas = las de compartición vigentes (p3_kx_nivel.listar); feedback = las correcciones pendientes (GET /api/feedback?
    pendientes=1). Con ellas, cada tarjeta lleva además su «comparticion» y sus «correcciones», y puede haber tarjetas propias de
    correcciones; lo que se pide queda en el «anexo» sellado.
    30/11/2026 (v2.1, F5): excluir_enviadas, reenviar y motivo_reenvio como en generar() (los dos tienen que recibir lo mismo); cada
    elemento que no es nuevo trae su «estado_pregunta» (pendiente de una ronda anterior, contradicción, cuarentena) y su pregunta previa."""
    con_grupos = _sel_de(seleccion, modo, ambito, entidad, filtros)
    sel = con_grupos.sin_grupos()                               # 01/12/2026 (R4): el borrador se sella sin los conceptos (solo ordenan)
    reenvio = reenvio_de(reenviar, motivo_reenvio)
    ix, regp, P = _vista_generacion(ix, sel, registro, niveles, excluir_enviadas, reenvio)   # v2: conjunta con niveles; F5
    fecha = fecha or dt.datetime.now(dt.timezone.utc)
    lote = nombre_lote(sel, P["filtro"], fecha)
    tjs = []
    for g in grupos_de_tarjetas(ix, con_grupos, P["cards"], P["filtro"]):   # con grupos, en el orden y con el título de cada concepto
        for c in g["tarjetas"]:
            if elementos_tarjeta(c):
                tjs.append({"entidad_id": c["id"], "nombre": ix.nombre(c["id"]), "grupo": titulo_grupo(g),
                            "en_revision": elementos_tarjeta(c), "contexto": contexto_tarjeta(ix, c, P["anc"]), "afirmaciones": []})
    ids = [t["entidad_id"] for t in tjs]
    comp, _ = comparticion_tarjetas(ix, ids, reglas, propios=set() if sel.conjunta else docs_de_equipos(ix, sel))   # la conjunta no pregunta compartición: la decide cada equipo en la suya
    corr, propias, av = colocar_correcciones(ix, ids, feedback, sel)
    anexo = {}
    for t in tjs:
        eid = t["entidad_id"]
        if eid in comp:
            t["contexto"]["comparticion"] = comp[eid]
            anexo.setdefault("documentos", {})[eid] = [d["id"] for d in comp[eid]["documentos"]]
            pide = [d["id"] for d in comp[eid]["documentos"] if d["pide_afirmacion"]]
            if pide:
                anexo.setdefault("piden", {})[eid] = pide
        if eid in corr:
            t["contexto"]["correcciones"] = corr[eid]
            anexo.setdefault("correcciones", {})[eid] = {x["id"]: x["correccion"] for x in corr[eid]}
    for p in propias:
        tjs.append({"entidad_id": p["id"], "nombre": p["titulo"], "grupo": TITULO_PROPIA, "clase": "correcciones", "en_revision": [],
                    "contexto": {"correcciones": p["correcciones"]}, "afirmaciones": []})
        anexo.setdefault("propias", []).append({"id": p["id"], "titulo": p["titulo"]})
        anexo.setdefault("correcciones", {})[p["id"]] = {x["id"]: x["correccion"] for x in p["correcciones"]}
    hay_estado = False                                          # 30/11/2026 (v2.1, F5): lo que no es «pendiente nuevo» lleva su estado
    for t in tjs:                                               # (EN_CONFLICTO ya va con su estado y «dudosa», como siempre)
        for x in t["contexto"].get("en_revision") or []:
            c_ = "ENT" if x["clase"] == "ENTIDAD" else "REL"
            est, prev = estado_pregunta(ix, x["id"], c_, regp)
            if est == "CONTRADICCION" and not ((ix.ent if c_ == "ENT" else ix.rel).get(x["id"]) or {}).get("_contradiccion"):
                est = "PENDIENTE_PREVIO" if prev else "PENDIENTE_NUEVO"
            if est != "PENDIENTE_NUEVO":
                x["estado_pregunta"], hay_estado = ESTADOS_TARJETA[est], True
                if prev:
                    x["pregunta_previa"] = prev
    instr = INSTRUCCIONES_AFIRMACIONES + "".join(" " + x for x, si in ((INSTRUCCIONES_COMPARTICION, "documentos" in anexo),
                                                                         (INSTRUCCIONES_CORRECCIONES, "correcciones" in anexo),
                                                                         (INSTRUCCIONES_ESTADO, hay_estado)) if si)
    guia = FF.guia_redaccion()
    if not guia:
        raise ErrorFicha("Falta prompts/ficha_funcional_v1.md en la instalación del MCP: sin la guía de redacción no se preparan fichas para un equipo. "
                         "Actualiza el MCP.")
    consulta = {"colecciones": colecciones_de_consulta(ix, sel, P["cards"]), "k": 6, "kb": True,
                "nota": "Opcional: para «consultar(colecciones=…, kb=true)» mientras redactas. Solo las carpetas del equipo de esta ficha."}
    b = {"formato": FORMATO_AFIRMACIONES, "lote": lote, "campana": campana, "huella_kb": huella, "preparado": fecha.strftime("%Y-%m-%dT%H:%M:%SZ"),
         "seleccion": P["filtro"]["seleccion"], "seleccion_huella": P["filtro"]["seleccion_huella"], "seleccion_txt": P["sel_txt"],
         "avisos": P["filtro"]["avisos"] + av + list((P["filtro"].get("redundancia") or {}).get("avisos") or []),
         **({"politica_kqe": P["filtro"]["politica_kqe"]} if P["filtro"].get("politica_kqe") else {}),
         "sello": sello_borrador(registro.clave(), ix, huella, sel, P["cards"], anexo or None),
         "instrucciones": instr, "tipos": TIPOS_AFIRMACION, "revision": REVISION_IA, "max_por_tarjeta": MAX_AFIRMACIONES, "max_caracteres": MAX_AFIRMACION,
         "guia": {"version": FF.VERSION_GUIA, "fichero": "prompts/ficha_funcional_v1.md", "texto": guia}, "consulta": consulta,
         **({"clases": CLASES_AFIRMACION, "niveles": [{"nivel": n, "nombre": a, "que_se_comparte": q} for n, (a, q) in enumerate(NIVELES)],
             "anexo": anexo} if anexo else {}),
         **({"grupos": [{"titulo": t, "objetos": list(ids)} for t, ids in con_grupos.grupos]} if con_grupos.grupos else {}),
         "tarjetas": tjs}
    Path(destino).mkdir(parents=True, exist_ok=True)
    f = Path(destino) / f"afirmaciones_{lote}.json"
    f.write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    return f, b


def leer_afirmaciones(v) -> dict:
    """El borrador relleno: un diccionario, el texto JSON o la ruta del fichero."""
    if isinstance(v, dict):
        b = v
    else:
        s = str(v or "").strip()
        if not s:
            raise ErrorFicha("Indica el borrador de afirmaciones (la ruta del afirmaciones_….json que devolvió preparar_afirmaciones_ficha).")
        try:
            if s.startswith("{"):
                b = json.loads(s)
            else:
                p = Path(s).expanduser()
                if not p.is_file():
                    raise ErrorFicha(f"No encuentro el borrador de afirmaciones «{s[:200]}».")
                b = json.loads(p.read_text(encoding="utf-8-sig"))
        except ValueError:
            raise ErrorFicha("El borrador de afirmaciones no es un JSON válido: revisa comas y comillas.") from None
        except OSError as e:
            raise ErrorFicha(f"No se puede leer el borrador de afirmaciones ({type(e).__name__}).") from None
    if not isinstance(b, dict) or b.get("formato") != FORMATO_AFIRMACIONES:
        raise ErrorFicha(f"No es un borrador de afirmaciones de Kortex (formato esperado {FORMATO_AFIRMACIONES}): prepáralo con preparar_afirmaciones_ficha.")
    return b


def _nivel_de(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, str) and v.strip().isdigit():
        v = int(v.strip())
    return v if isinstance(v, int) and 0 <= v <= 4 else None


def audiencia_de(v):
    """«all» (por defecto), «contract» o la lista de equipos; None si no vale."""
    if v is None or (isinstance(v, str) and v.strip().lower() in ("", "all", "todos")):
        return "all"
    if isinstance(v, str) and v.strip().lower() == "contract":
        return "contract"
    if isinstance(v, list) and v and all(isinstance(x, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", x.strip()) for x in v):
        return list(dict.fromkeys(x.strip() for x in v))
    return None


def _af_comparticion(ix: Indice, a: dict, permit_docs, conocidos, err) -> dict:
    """24/11/2026: los datos de una afirmación de compartición (lo que se fijará si el equipo dice que sí), validados contra la KB."""
    ambito = str(a.get("ambito") or "").strip().upper()
    oid = str(a.get("id") if a.get("id") is not None else a.get("objetivo") or "").strip()
    if ambito not in AMBITOS_FICHA:
        err("«ambito» tiene que ser DOC (el documento), ENTITY (el tema: una entidad de la KB), COLL (una carpeta) o TEAM (un equipo)")
    elif ambito == "DOC" and oid not in ix.doc:
        err(f"el documento {oid!r} no está en la KB")
    elif ambito == "ENTITY" and oid not in ix.ent:
        err(f"la entidad {oid!r} no está en la KB (usa su id: el de la tarjeta o el de «entidades_que_toca»/buscar_entidades)")
    elif ambito in conocidos and oid not in conocidos[ambito]:
        err(f"{'la carpeta' if ambito == 'COLL' else 'el equipo'} {oid!r} no es de ningún documento de la KB")
    nivel = _nivel_de(a.get("nivel"))
    if nivel is None:
        err("«nivel» tiene que ser un número de 0 a 4 (mira «niveles»)")
    aud = audiencia_de(a.get("audiencia"))
    if aud is None:
        err("«audiencia» tiene que ser \"all\", \"contract\" o la lista de equipos (team_id)")
    resto = 0 if a.get("resto") is None else _nivel_de(a.get("resto"))
    if resto is None:
        err("«resto» tiene que ser un número de 0 a 4")
    elif nivel is not None and resto > nivel:
        err("«resto» (lo que ve quien no está en la audiencia) no puede ser más que «nivel»")
    cubre = a.get("cubre")
    cubre = [cubre] if isinstance(cubre, str) else (cubre if isinstance(cubre, list) else [])
    ids = list(dict.fromkeys(str(x) for x in cubre))
    raros = [x for x in ids if x not in permit_docs]
    if raros:
        err(f"{', '.join(raros[:5])} no es un documento de esta tarjeta" + (f" (son: {', '.join(permit_docs)})" if permit_docs else ""))
    ids = [x for x in ids if x in permit_docs]
    if ambito == "DOC" and oid in permit_docs and oid not in ids:
        ids.append(oid)
    return {"cubre": ids, "nivel": nivel, "ambito": ambito, "objetivo": oid, "audiencia": aud or "all", "resto": resto or 0}


def validar_afirmaciones(b: dict, ix: Indice, huella, clave: bytes, sel: Seleccion, P: dict) -> dict:
    """Comprueba el borrador relleno contra la selección y la KB de ahora. Devuelve {entidad: [afirmaciones limpias]} o lanza ErrorFicha
    con TODO lo que hay que arreglar (para que el asistente lo corrija de una vez)."""
    if b.get("huella_kb") != huella:
        raise ErrorFicha(f"La KB ha cambiado desde que se preparó el borrador (versión {str(b.get('huella_kb'))[:16]} → {huella}): vuelve a llamar a "
                         "preparar_afirmaciones_ficha con la misma selección y escribe las afirmaciones sobre el borrador nuevo.")
    # 01/12/2026 (KQE v2, R4): los grupos solo ordenan y titulan: el borrador se sella sin ellos (vale con grupos y sin ellos); también se
    # acepta uno sellado con los mismos grupos
    sel_b = next((s for s in dict.fromkeys((sel.sin_grupos(), sel)) if b.get("seleccion_huella") == s.huella()), None)
    if sel_b is None:
        raise ErrorFicha("El borrador es de otra selección (" + (b.get("seleccion_txt") or "—") + "). Llama a generar_fichas_revision con los mismos "
                         f"filtros que el borrador: {json.dumps(b.get('seleccion') or {}, ensure_ascii=False)}.")
    anexo = b.get("anexo") if isinstance(b.get("anexo"), dict) else {}
    if not hmac.compare_digest(str(b.get("sello") or ""), sello_borrador(clave, ix, huella, sel_b, P["cards"], anexo or None)):
        raise ErrorFicha("El sello del borrador no coincide: no lo preparó este MCP o se ha tocado algo más que las afirmaciones. Prepáralo de nuevo.")
    if not isinstance(b.get("tarjetas"), list):
        raise ErrorFicha("El borrador no trae la lista de tarjetas.")
    cards, mal, out = P["cards"], [], {}
    # 24/11/2026: lo que pide el anexo sellado (compartición y correcciones) y las tarjetas propias de correcciones
    propias = {p["id"]: p for p in anexo.get("propias") or [] if isinstance(p, dict) and p.get("id")}
    docs_t, piden_t, corr_t = anexo.get("documentos") or {}, anexo.get("piden") or {}, anexo.get("correcciones") or {}
    nombre = lambda eid: f"«{propias[eid]['titulo']}» [{eid}]" if eid in propias else f"«{ix.nombre(eid)}» [{eid}]"  # noqa: E731
    conocidos = {"COLL": {str(c) for d in ix.doc.values() for c in doc_coleccion(d)}, "TEAM": {str(x) for d in ix.doc.values() for x in doc_equipo(d)}}
    vistas = set()
    for t in b["tarjetas"]:
        eid = t.get("entidad_id") if isinstance(t, dict) else None
        propia = eid in propias
        if not propia and (eid not in cards or not elementos_tarjeta(cards[eid])):
            mal.append(f"la tarjeta {eid!r} no está en esta selección o no tiene nada que revisar")
            continue
        if eid in vistas:
            mal.append(f"{nombre(eid)} aparece dos veces")
            continue
        vistas.add(eid)
        revisa = [] if propia else elementos_tarjeta(cards[eid])
        dud = set() if propia else {o for o in revisa if dudosa(ix.ent[o] if o == eid and cards[eid]["revision"] else ix.rel[o])}
        afs = t.get("afirmaciones")
        if not isinstance(afs, list) or not afs:
            mal.append(f"{nombre(eid)}: no tiene afirmaciones (" + ("una por corrección)" if propia else f"escribe de 1 a {MAX_AFIRMACIONES})"))
            continue
        clases = [str(a.get("clase") or "conocimiento").strip().lower() if isinstance(a, dict) else "conocimiento" for a in afs]
        tope_comp = max(MAX_COMPARTICION, len(piden_t.get(eid) or []))   # 25/11/2026: una por documento si la tarjeta pide más de 3
        for k, tope, que in (("conocimiento", MAX_AFIRMACIONES, " (junta las que van juntas)"), ("comparticion", tope_comp, " de compartición"),
                             ("correccion", MAX_CORR_TARJETA, " de correcciones")):
            if clases.count(k) > tope:
                mal.append(f"{nombre(eid)}: tiene {clases.count(k)} afirmaciones{que if k != 'conocimiento' else ''}; como mucho {tope}"
                           + (que if k == "conocimiento" else ""))
        limpias, cubiertas, dudas, docs_cub, fb_cub = [], set(), set(), set(), set()
        permit_docs, permit_fb = list(docs_t.get(eid) or []), dict(corr_t.get(eid) or {})
        for n, a in enumerate(afs, 1):
            if not isinstance(a, dict):
                mal.append(f"{nombre(eid)}, afirmación {n}: no es un objeto {{texto, cubre, tipo}}")
                continue
            err = lambda m, n=n: mal.append(f"{nombre(eid)}, afirmación {n}: {m}")  # noqa: E731
            clase = clases[n - 1]
            if clase not in CLASES_AFIRMACION:
                err(f"clase {a.get('clase')!r} no vale; usa «comparticion», «correccion» o nada (conocimiento)")
                continue
            crudo = str(a.get("texto") or "") if isinstance(a.get("texto"), str) else ""
            texto = re.sub(r"\s+", " ", limpio(crudo, 10 * MAX_AFIRMACION))
            if not texto:
                err("el texto está vacío")
            elif len(texto) > MAX_AFIRMACION:
                err(f"tiene {len(texto)} caracteres; como mucho {MAX_AFIRMACION}")
            tipo = str(a.get("tipo") or "").strip().lower()
            if tipo not in TIPOS_AFIRMACION:
                err(f"tipo {a.get('tipo')!r} no vale; usa «confirma» o «duda»")
            hallados = FF.jerga_en(texto, permitir_kortex=(clase == "comparticion"), nombres=[propias[eid]["titulo"] if propia else ix.nombre(eid)])      # 02/12/2026: lenguaje del negocio, sin ids
            if hallados:
                err(FF.aviso_jerga(texto, hallados))
            if clase == "comparticion":                         # 24/11/2026: qué podrá contar Kortex (se traduce a una regla)
                if _JERGA.search(texto):
                    err("escríbela en lenguaje funcional: nada de «nivel N» ni de códigos (DOC, ENTITY…) en el texto; el nivel va en «nivel»")
                x = _af_comparticion(ix, a, permit_docs, conocidos, err)
                docs_cub |= set(x["cubre"])
                limpias.append({"clase": "comparticion", "texto": texto[:MAX_AFIRMACION], "cubre": x["cubre"], "tipo": tipo,
                                **{k: v for k, v in x.items() if k != "cubre"}})
                continue
            if clase == "correccion":                           # 24/11/2026: lo que corrigió alguien al consultar a Kortex
                fb = a.get("feedback")
                fb = [fb] if isinstance(fb, str) else fb
                if not isinstance(fb, list) or not fb:
                    err("«feedback» tiene que ser la lista de ids (fb_…) de las correcciones que convierte")
                    fb = []
                ids = list(dict.fromkeys(str(x) for x in fb))
                raros = [x for x in ids if x not in permit_fb]
                if raros:
                    err(f"{', '.join(raros[:5])} no es una corrección de esta tarjeta" + (f" (son: {', '.join(permit_fb)})" if permit_fb else " (no lleva ninguna)"))
                ids = [x for x in ids if x in permit_fb]
                fb_cub |= set(ids)
                limpias.append({"clase": "correccion", "texto": texto[:MAX_AFIRMACION], "cubre": [], "tipo": tipo, "feedback": ids,
                                "correcciones": [{"id": x, "texto": permit_fb[x]} for x in ids]})
                continue
            cubre = a.get("cubre")
            if isinstance(cubre, str):
                cubre = [cubre]
            if not isinstance(cubre, list) or not cubre:
                err("«cubre» tiene que ser la lista de ids que afirma")
                cubre = []
            ids = list(dict.fromkeys(str(x) for x in cubre))
            raros = [x for x in ids if x not in revisa]
            if raros:
                err(f"{', '.join(raros[:5])} no se revisa en esta tarjeta (se revisan: {', '.join(revisa) or 'nada: solo lleva correcciones'})")
            ids = [x for x in ids if x in revisa]
            cubiertas |= set(ids)
            rv = str(a.get("revision") or "").strip().lower()
            if rv and rv not in REVISION_IA:
                err(f"revision {a.get('revision')!r} no vale; usa «correcto», «corrige_kortex» o nada")
            if tipo == "duda" and rv == "correcto":                 # 27/11/2026 (v2): una duda nunca sale como «Revisado por la IA: solo confirmar»
                err("es una «duda»: no puede ir como «correcto» (eso la pondría en «Revisado por la IA: solo confirmar»); quita «revision» o, "
                    "si de verdad está comprobada, que sea «confirma»")
            if rv == "correcto" and set(ids) & dud:                 # 02/12/2026: lo que llega a una ficha es una duda del equipo (política KQE)
                err(f"{', '.join(sorted(set(ids) & dud)[:5])} es una duda del equipo (la política KQE solo deja pasar dudas de negocio, "
                    "decisiones con autorización humana y controles): no puede ir como «correcto» («Revisado por la IA: solo confirmar»); "
                    "quita «revision» y plantéalo como «duda»")
            if tipo == "duda" or rv == "corrige_kortex":            # lo que la IA corrige no se aprueba: cuenta como pregunta
                dudas |= set(ids)
            limpias.append({"texto": texto[:MAX_AFIRMACION], "cubre": ids, "tipo": tipo, **({"revision": rv} if rv in REVISION_IA else {})})
        falta = [o for o in revisa if o not in cubiertas]
        if falta:
            mal.append(f"{nombre(eid)}: falta cubrir {', '.join(falta)}")
        sin_duda = [o for o in revisa if o in dud and o in cubiertas and o not in dudas]
        if sin_duda:
            mal.append(f"{nombre(eid)}: {', '.join(sin_duda)} " + ("tiene dudas: cúbrelo" if len(sin_duda) == 1 else "tienen dudas: cúbrelos")
                       + " también con una afirmación de tipo «duda»")
        falta_d = [d for d in piden_t.get(eid) or [] if d not in docs_cub]
        if falta_d:
            mal.append(f"{nombre(eid)}: falta una afirmación de compartición (clase «comparticion», con el documento en «cubre») para "
                       + ", ".join(f"«{ix.doc_nombre(d)}» [{d}]" for d in falta_d[:5]))
        falta_f = [f for f in permit_fb if f not in fb_cub]
        if falta_f:
            mal.append(f"{nombre(eid)}: falta convertir en afirmación (clase «correccion») {', '.join(falta_f[:8])}")
        out[eid] = limpias
    sin = [c for c in cards.values() if elementos_tarjeta(c) and c["id"] not in vistas] + [{"id": p} for p in propias if p not in vistas]
    if sin:
        mal.append(f"{'falta' if len(sin) == 1 else 'faltan'} {_pl(len(sin), 'tarjeta', 'tarjetas')}: " + ", ".join(nombre(c["id"]) for c in sin[:8]) + (" …" if len(sin) > 8 else ""))
    if mal:
        raise ErrorFicha(f"El borrador de afirmaciones tiene {_pl(len(mal), 'problema', 'problemas')}; corrígelos y vuelve a llamar:\n- "
                         + "\n- ".join(mal[:40]) + (f"\n… y {len(mal) - 40} más" if len(mal) > 40 else ""))
    return out


# ====================================================================== importación (no toca la KB)
def leer_respuestas(texto: str) -> dict:
    try:
        j = json.loads(texto)
    except ValueError:
        raise ErrorFicha("El fichero no es un JSON válido: tiene que ser el que descarga la ficha («Descargar respuestas»).") from None
    if isinstance(j, dict) and j.get("formato") == FORMATO_PROPUESTA:
        raise ErrorFicha("Es una PROPUESTA de la revisión asistida, sin validar: la persona tiene que abrirla en su ficha («Cargar "
                         "respuestas»), revisarla y pulsar «Descargar respuestas». Importa ese fichero (respuestas_<ficha>.json), no la propuesta.")
    if not isinstance(j, dict) or j.get("formato") not in (FORMATO_RESPUESTAS, FORMATO_RESPUESTAS_V1):
        raise ErrorFicha(f"No es un fichero de respuestas de ficha de Kortex (formato esperado {FORMATO_RESPUESTAS}).")
    return j


_CAMPOS = ("observaciones", "motivo", "correccion", "aportacion", "nombre_nuevo", "tipo_nuevo", "duplicado_de")


GRADOS = {"SESION": "el revisor es quien importa, con su sesión autenticada", "ATESTADA": "lo atesta el responsable autorizado al importar",
          "DECLARADA": "solo lo declara el fichero (sin verificar)"}


def verificacion_de(revisor: dict, importador: str, responsable=None, atestacion=None, reloj=ahora_iso) -> dict:
    """27/11/2026 (v2): grado de verificación del revisor de un HTML respondido sin conexión. El HMAC prueba que la ficha salió de este
    registro, no quién respondió: SESION si el correo declarado es el de la sesión que importa; ATESTADA si el responsable autorizado
    lo atesta (responsable + texto); si no, DECLARADA (no vale para escribir en la KB)."""
    resp, ates = limpio(responsable, 200), limpio(atestacion, 600)
    correo = (revisor or {}).get("correo") or ""
    if resp and len(ates) >= 15:
        return {"grado": "ATESTADA", "responsable": resp, "atestacion": ates, "registrada_por": importador, "en": reloj()}
    if correo and importador and correo.strip().lower() == str(importador).strip().lower():
        return {"grado": "SESION", "responsable": str(importador), "atestacion": "respuestas importadas por su propio revisor, con su sesión autenticada",
                "registrada_por": importador, "en": reloj()}
    return {"grado": "DECLARADA", "responsable": "", "atestacion": "", "registrada_por": importador, "en": reloj()}


# ====================================================================== 27/11/2026 (v2): ids históricos, traducción y vigencia de lo revisado
# Al importar, DESPUÉS de comprobar el sello y que cada respuesta es del elemento registrado (id y firma ORIGINALES, que el registro
# conserva), se mira si lo que se revisó sigue en la KB: igual (misma firma); con evidencia nueva sobre el mismo hecho (la respuesta
# sigue valiendo); con otro id (se traduce con la web de la KB, POST /api/campanas/{cid}/v2/traducir); o con otro alcance o sin traducción
# posible: REVISAR (no se aplica y se regenera SOLO eso). Nunca se aplica una confirmación antigua a un hecho distinto: para dar algo por
# igual hay que REPRODUCIR la firma sellada del objeto original con lo que hay ahora (sin lo nuevo) y que puntas, tipo y nombre coincidan.
TRAD_BLOQUEO = {"CUARENTENA", "RETIRADA", "RETIRADO", "AMBIGUA", "AMBIGUO", "SIN_CORRESPONDENCIA", "PENDIENTE_RECONCILIACION", "DESCONOCIDO",
                "DESCONOCIDA", "NO_ENCONTRADO", "NO_ENCONTRADA", "SEPARADA", "SEPARACION", "ERROR"}
MAX_INTENTOS = 4000             # combinaciones por elemento para reconocer el original sin «original» en el registro (fichas anteriores)
MAX_PRESUPUESTO = 200_000       # y en toda la importación (lo que no quepa, a REVISAR: nunca se da por igual sin comprobarlo)


def normalizar_traducciones(t) -> dict:
    """Lo que devuelve la web de la KB ({id: {pid|hid, estado, cambio_material, motivo}}), validado. Solo un cambio_material igual a
    false cuenta como «sin cambio»; un estado de cuarentena, retirada, ambigüedad… bloquea la traducción."""
    out = {}
    for k, x in (t or {}).items() if isinstance(t, dict) else []:
        if not isinstance(x, dict):
            continue
        ids = {c: str(x[c]).strip()[:200] for c in ("pid", "hid") if isinstance(x.get(c), str) and x[c].strip()}
        est = re.sub(r"[^A-Z_]", "", str(x.get("estado") or "").upper())[:40]
        cm = x.get("cambio_material") is not False
        out[str(k)] = {**ids, "estado": est, "cambio_material": cm, "motivo": limpio(x.get("motivo"), 300), "bloqueado": est in TRAD_BLOQUEO,
                       "ok": bool(ids) and not cm and est not in TRAD_BLOQUEO}
    return out


def _sublistas(xs, presupuesto):
    """Candidatas a «lo que había» dentro de lo que hay ahora: primero quitando de 0 a 4 elementos (evidencia o alias nuevos) y luego
    de 0 a 4 elementos sueltos (un objeto que ha absorbido a otro). Con tope por elemento y para toda la importación."""
    n, k = len(xs), 0
    for t in dict.fromkeys(t for t in [*range(n, max(n - 4, 0) - 1, -1), 0, 1, 2, 3, 4] if 0 <= t <= n):
        for idx in itertools.combinations(range(n), t):
            k += 1
            if k > MAX_INTENTOS or presupuesto[0] <= 0:
                return
            presupuesto[0] -= 1
            yield [xs[i] for i in idx]


def _por_huellas(xs, huellas, h):
    """Los elementos de xs cuyas huellas son exactamente `huellas` (multiconjunto); None si falta alguno."""
    pend, out = Counter(huellas), []
    for x in xs:
        if pend[h(x)] > 0:
            pend[h(x)] -= 1
            out.append(x)
    return out if not +pend else None


def _foto_rel(foto, rid) -> list:
    """(origen, tipo, destino) posibles de una relación en la foto local de la KB de entonces («o|t|d»: las puntas pueden llevar «|»)."""
    s = ((foto or {}).get("relaciones") or {}).get(rid) if isinstance(foto, dict) else None
    if not isinstance(s, str):
        return []
    p = s.split("|")
    return [("|".join(p[:i]), None if p[i] == "None" else p[i], "|".join(p[i + 1:])) for i in range(1, len(p) - 1) if re.fullmatch(r"[A-Z0-9_]+|None", p[i])]


def reconstruir_original(e: dict, actual, foto=None, presupuesto=None) -> tuple:
    """El objeto ORIGINAL que se revisó, comprobado REPRODUCIENDO su firma sellada con lo que hay ahora en `actual` (el mismo objeto o
    aquel al que se ha traducido), sin la evidencia o los alias nuevos. Hipótesis: el «original» del registro (fichas desde la v2), la
    foto local de la KB de entonces (fichas anteriores) o el propio `actual`. Devuelve (original, "") o (None, motivo)."""
    presupuesto = presupuesto if presupuesto is not None else [MAX_PRESUPUESTO]
    obj, clase, f = e["objeto"], e["clase"], e["firma"]
    meta = e.get("original") if isinstance(e.get("original"), dict) else None
    if actual is None:
        return None, "no está en la KB"
    if clase == "REL":
        pares = _pares(actual)
        hip = ([(meta.get("o"), meta.get("t"), meta.get("d"))] if meta else []) + _foto_rel(foto, obj) \
            + [(actual.get("origen"), actual.get("tipo_id"), actual.get("destino"))]
        fijas = None
        if meta and isinstance(meta.get("ev"), list):
            fijas = _por_huellas(pares, meta["ev"], _h_par)
            if fijas is None:
                return None, "la evidencia que vio el revisor ya no está entera en la KB"
        for o, t, d in dict.fromkeys(hip):
            for S in ([fijas] if fijas is not None else _sublistas(pares, presupuesto)):
                if _firma_rel(obj, o, t, d, S) == f:
                    return {"o": o, "t": t, "d": d, "ev": sorted(_h_par(p) for p in S)}, ""
        return None, "no se puede comprobar que sea el mismo elemento que se revisó"
    alias = [str(a) for a in actual.get("alias") or []]
    fo_n = ((foto or {}).get("entidades") or {}).get(obj) if isinstance(foto, dict) else None
    nombres = [x for x in ([meta.get("n")] if meta else []) + [fo_n, actual.get("nombre")] if x is not None]
    tipos = ([meta.get("t")] if meta else []) + [actual.get("tipo_id")]
    for n in dict.fromkeys(nombres):
        for t in dict.fromkeys(tipos):
            for S in ([list(meta["al"])] if meta and isinstance(meta.get("al"), list) else _sublistas(alias, presupuesto)):
                if _firma_ent(obj, n, t, S) == f:
                    return {"n": n, "t": t, "al": sorted(S)}, ""
    return None, "no se puede comprobar que sea la misma entidad que se revisó"


def equivale(clase, original: dict, actual: dict, trad=None) -> tuple:
    """¿`actual` es el MISMO hecho (o la misma identidad) que el original revisado? Relación: mismas puntas (o traducidas sin cambio
    material), mismo tipo, y toda la evidencia que vio el revisor sigue ahí (la nueva no cambia nada). Entidad: mismo nombre y mismo tipo
    (alias nuevos o retirados se dicen, pero no cambian la identidad revisada). Devuelve (igual, notas, motivo si no lo es)."""
    trad = trad or {}
    if clase == "REL":
        def misma(a, b):
            return a == b or bool((trad.get(a) or {}).get("ok") and (trad.get(a) or {}).get("pid") == b)
        o, d = actual.get("origen"), actual.get("destino")
        if not (misma(original.get("o"), o) and misma(original.get("d"), d)):
            return False, [], ("ha cambiado la dirección de la relación" if misma(original.get("o"), d) and misma(original.get("d"), o)
                               else "han cambiado sus puntas")
        if original.get("t") != actual.get("tipo_id"):
            return False, [], f"ha cambiado el tipo de relación ({original.get('t')} → {actual.get('tipo_id')})"
        ahora, antes = Counter(_h_par(p) for p in _pares(actual)), Counter(original.get("ev") or [])
        if +(antes - ahora):
            return False, [], "la evidencia que vio el revisor ya no está entera en la KB"
        notas = [f"una punta tiene otro identificador ({a} → {(trad.get(a) or {}).get('pid')}), es la misma entidad" for a in (original.get("o"), original.get("d"))
                 if a not in (o, d)]
        nuevas = sum((ahora - antes).values())
        if nuevas:
            notas.append(f"tiene {_pl(nuevas, 'cita nueva', 'citas nuevas')} sobre el mismo hecho: la respuesta sigue valiendo")
        return True, notas, ""
    if original.get("n") != actual.get("nombre"):
        return False, [], f"ha cambiado el nombre («{original.get('n')}» → «{actual.get('nombre')}»)"
    if original.get("t") != actual.get("tipo_id"):
        return False, [], f"ha cambiado el tipo ({original.get('t')} → {actual.get('tipo_id')})"
    al0, al1 = set(original.get("al") or []), {str(a) for a in actual.get("alias") or []}
    notas = ([f"tiene {_pl(len(al1 - al0), 'alias nuevo', 'alias nuevos')}: la identidad revisada no cambia"] if al1 - al0 else []) \
        + ([f"ha perdido {_pl(len(al0 - al1), 'alias', 'alias')}: la identidad revisada no cambia"] if al0 - al1 else [])
    return True, notas, ""


def vigencia(e: dict, ix: Indice, trad=None, foto=None, presupuesto=None) -> dict:
    """Qué es hoy el elemento registrado `e` (id y firma originales). estado OK (igual, con evidencia nueva o traducido), REVISAR (otro
    alcance, sin traducción o sin poder comprobar el original: no se aplica; `regenerar` = el id vigente que hay que preguntar otra vez) o
    DESAPARECIDA (no está y no hay traducción disponible: como antes de la v2)."""
    obj, clase = e["objeto"], e["clase"]
    dic = ix.ent if clase == "ENT" else ix.rel
    actual = dic.get(obj)
    if actual is not None:
        f = firma_de(ix, obj, clase)
        if f == e["firma"]:
            return {"estado": "OK", "cambio": "IGUAL", "objeto": obj, "firma_vigente": f, "notas": [], "original": e.get("original") or original_de(ix, obj, clase)}
        orig, mot = reconstruir_original(e, actual, foto, presupuesto)
        if orig is None:
            return {"estado": "REVISAR", "cambio": "NO_VERIFICABLE", "objeto": obj, "regenerar": obj,
                    "notas": [f"ha cambiado en la KB desde la ficha y {mot}: hay que preguntarlo otra vez"]}
        igual, notas, mot = equivale(clase, orig, actual, trad)
        if not igual:
            return {"estado": "REVISAR", "cambio": "MATERIAL", "objeto": obj, "regenerar": obj, "original": orig,
                    "notas": [f"ha cambiado lo que se revisó ({mot}): la respuesta no vale para lo de ahora; hay que preguntarlo otra vez"]}
        return {"estado": "OK", "cambio": "MISMO_HECHO", "objeto": obj, "firma_vigente": f, "original": orig, "notas": notas}
    if trad is None:
        return {"estado": "DESAPARECIDA", "cambio": "DESAPARECIDA", "objeto": obj, "notas": ["ya no está en la KB actual"]}
    t = trad.get(obj)
    nuevo_id = (t or {}).get("pid" if clase == "ENT" else "hid")
    tr = {k: t[k] for k in ("pid", "hid", "estado", "cambio_material", "motivo") if k in t} if t else None
    base = {"estado": "REVISAR", "objeto": obj, "traduccion": tr}
    if not t or not (t.get("pid") or t.get("hid")):
        return {**base, "cambio": "SIN_TRADUCCION", "notas": ["su identificador ya no está en la KB y la web de la KB no sabe a qué corresponde ahora: "
                                                                "no se aplica; hay que preguntarlo otra vez si sigue existiendo"]}
    if not nuevo_id:
        return {**base, "cambio": "SIN_TRADUCCION", "notas": ["se traduce a un objeto de otra clase (entidad ↔ relación): no se aplica"]}
    reg_ = nuevo_id if nuevo_id in dic else None
    if t["cambio_material"] or t["bloqueado"]:
        porque = (f"su estado es {t['estado']}" if t["bloqueado"] else "ha cambiado su alcance") + (f": {t['motivo']}" if t.get("motivo") else "")
        return {**base, "cambio": "MATERIAL", "regenerar": reg_, "notas": [f"su identificador ha cambiado ({obj} → {nuevo_id}) y {porque}; la respuesta no vale "
                                                                             "para lo de ahora: hay que preguntarlo otra vez"]}
    nuevo = dic.get(nuevo_id)
    if nuevo is None:
        return {**base, "cambio": "SIN_TRADUCCION", "notas": [f"se traduce a {nuevo_id}, que no está en la KB servida: no se aplica"]}
    orig, mot = reconstruir_original(e, nuevo, foto, presupuesto)
    if orig is None:
        return {**base, "cambio": "NO_VERIFICABLE", "regenerar": reg_, "notas": [f"se traduce a {nuevo_id}, pero {mot}: hay que preguntarlo otra vez"]}
    igual, notas, mot = equivale(clase, orig, nuevo, trad)
    if not igual:
        return {**base, "cambio": "MATERIAL", "regenerar": reg_, "original": orig,
                "notas": [f"se traduce a {nuevo_id}, pero {mot}: la respuesta no vale para lo de ahora; hay que preguntarlo otra vez"]}
    return {"estado": "OK", "cambio": "TRADUCIDA", "objeto": nuevo_id, "firma_vigente": firma_de(ix, nuevo_id, clase), "original": orig, "traduccion": tr,
            "notas": [f"su identificador ha cambiado ({obj} → {nuevo_id}" + (f", {t['estado'].lower()}" if t.get("estado") else "") + "); es lo mismo que se revisó", *notas]}


def ids_a_traducir(esperadas: dict, ix: Indice, foto=None) -> list:
    """Los ids registrados que ya no están en la KB (y las puntas que ya no están de las relaciones que han cambiado)."""
    out = []
    for obj, e in esperadas.items():
        dic = ix.ent if e["clase"] == "ENT" else ix.rel
        if obj not in dic:
            out.append(obj)
        if e["clase"] == "REL" and (obj not in dic or firma_de(ix, obj, "REL") != e["firma"]):
            meta = e.get("original") if isinstance(e.get("original"), dict) else {}
            puntas = [meta.get("o"), meta.get("d")] + [x for h in _foto_rel(foto, obj) for x in (h[0], h[2])]
            out += [p for p in puntas if isinstance(p, str) and p and p not in ix.ent and p not in ix.nodos]
    return list(dict.fromkeys(out))


# 27/11/2026 (v2): frontera propuesta de la IA / respuesta de la persona, SOLO donde se puede observar: la propuesta de la revisión asistida
# (revision.py) llega a la ficha con «Cargar respuestas» y cada comentario empieza con su marca («Propuesta de Claude (…)»), que dice qué
# respuesta proponía. Si la persona la deja, se ve; si la borra o la reescribe, no se puede comparar (y no se infiere).
PROPUESTA_RESP = {"respaldada por la documentación": "SI", "la documentación la contradice": "NO", "respaldada solo en parte": "PARCIAL"}
_MARCA_IA = re.compile(r"Propuesta de Claude \(([^)]{1,80})\)")
_MARCA_USUARIO = re.compile(r"Indicado por .{1,200}? en la revisión con Claude\.")
AVISO_MEDICION = ("Cambios observables entre la propuesta de Claude cargada en la ficha y lo que descargó la persona. NO es una tasa de acierto: "
                  "aceptar no prueba que esté bien, y lo que no conserva la marca de la propuesta no se puede comparar.")


def procedencia_de(r: dict) -> tuple:
    """(procedencia, respuesta que proponía la IA o "") de una respuesta a una afirmación."""
    if not r.get("respuesta"):
        return "", ""
    c = str(r.get("comentario") or "")
    m = _MARCA_IA.match(c)
    p = PROPUESTA_RESP.get(m.group(1).strip().lower(), "") if m else ""
    if p:
        return ("propuesta_ia" if p == r["respuesta"] else "respuesta_revisor"), p
    return ("respuesta_revisor_en_revision_asistida" if _MARCA_USUARIO.match(c) else "respuesta_revisor"), ""


def _horas(desde, hasta):
    try:
        a = dt.datetime.fromisoformat(str(desde).replace("Z", "+00:00"))
        b = dt.datetime.fromisoformat(str(hasta).replace("Z", "+00:00"))
    except ValueError:
        return None
    if a.tzinfo is None or b.tzinfo is None or b < a:
        return None
    return round((b - a).total_seconds() / 3600, 1)


def importar(texto: str, registro: Registro, ix_actual: Indice, huella_actual: str, usuario: str, nombre_fichero="", reloj=ahora_iso,
             verificacion=None, traducir=None, foto=None) -> dict:
    """Valida un fichero de respuestas y devuelve la importación (no la guarda ni escribe en la KB). Lanza ErrorFicha si no es fiable.
    27/11/2026 (v2): registra por separado el EMISOR (quien generó la ficha, del registro), el IMPORTADOR (la sesión) y el REVISOR
    (declarado en el fichero, con su grado de verificación: verificacion_de)."""
    j = leer_respuestas(texto)
    huella_fichero = hashlib.sha256(texto.encode("utf-8")).hexdigest()
    previa = next((x for x in registro.importaciones() if x.get("huella_fichero") == huella_fichero), None)
    if previa:
        raise ErrorFicha(f"Este fichero ya se importó como {previa['importacion_id']} el {previa['importada_en']}: no se cuenta dos veces.")
    fid = j.get("ficha_id")
    reg = registro.ficha(fid)
    if not reg:
        raise ErrorFicha(f"La ficha «{fid}» no la generó este MCP (no está en su registro): no se puede comprobar que sea auténtica.")
    problemas = []
    esperadas = {i["objeto"]: i for i in items_registro(reg)}
    afs = {a["id"]: a for a in reg.get("afirmaciones") or []}       # 24/11/2026: ficha con afirmaciones
    if j.get("sello") != reg["sello"] or not hmac.compare_digest(sello(registro.clave(), fid, reg["huella"], reg["modo"], list(esperadas.values()),
                                                                       reg.get("seleccion_huella"), list(afs.values()) or None), reg["sello"]):
        problemas.append("el sello de la ficha no coincide")
    for k in ("huella", "modo"):
        if j.get(k) != reg.get(k):
            problemas.append(f"«{k}» no es el de la ficha generada")
    if j.get("seleccion") and j.get("seleccion") != reg.get("seleccion_huella"):     # 24/11/2026: la selección con la que se generó
        problemas.append("la selección no es la de la ficha generada")
    if j["formato"] == FORMATO_RESPUESTAS:
        if not isinstance(j.get("entidades"), list) or not isinstance(j.get("relaciones"), list):
            raise ErrorFicha("El fichero no trae las listas de entidades y relaciones.")
        entradas = [("ENT", x, (x or {}).get("entidad_id") if isinstance(x, dict) else None) for x in j["entidades"]] + \
                   [("REL", x, (x or {}).get("relacion_id") if isinstance(x, dict) else None) for x in j["relaciones"]]
    else:
        if not isinstance(j.get("respuestas"), list):
            raise ErrorFicha("El fichero no trae la lista de respuestas.")
        entradas = [("REL", x, x.get("relacion_id") if isinstance(x, dict) else None) for x in j["respuestas"]]
    vistas = {}
    for clase, x, obj in entradas:
        if not isinstance(x, dict):
            problemas.append("hay una respuesta que no es un objeto")
            continue
        if obj not in esperadas or esperadas[obj]["clase"] != clase:
            problemas.append(f"{obj} no se revisa en esta ficha")
        elif x.get("firma") != esperadas[obj]["firma"]:
            problemas.append(f"la firma de {obj} no coincide: la respuesta no es de ese elemento")
        elif obj in vistas:
            problemas.append(f"{obj} aparece dos veces")
        if x.get("respuesta") not in RESP[clase]:
            problemas.append(f"respuesta no válida en {obj}: {str(x.get('respuesta'))[:40]}")
        vistas[obj] = x
    contexto = []
    permitidos = set(reg.get("contexto") or [])
    for c in j.get("contexto") or []:
        if not isinstance(c, dict) or c.get("objeto") not in permitidos:
            problemas.append("hay una observación de contexto sobre algo que no está en la ficha")
            continue
        if limpio(c.get("texto")):
            contexto.append({"objeto": c["objeto"], "clase": "ENT" if c["objeto"] in ix_actual.ent else "REL", "texto": limpio(c.get("texto"))})
    conjuntos = []
    secciones = {x["id"]: x for x in reg.get("secciones") or [] if isinstance(x, dict)}
    for c in j.get("conjuntos") or []:                       # solo la primera versión (respuesta por conjunto)
        if not isinstance(c, dict) or c.get("seccion") not in secciones or c.get("respuesta") not in RESPUESTAS_CONJUNTO:
            problemas.append("hay un conjunto que no es de esta ficha o con una respuesta no válida")
            continue
        conjuntos.append({"seccion": c["seccion"], "titulo": secciones[c["seccion"]].get("titulo"), "respuesta": c["respuesta"],
                          "comentario": limpio(c.get("comentario")), "aportacion": limpio(c.get("aportacion"))})
    resp_af = {}                                                 # 24/11/2026: la respuesta a cada afirmación
    if j.get("afirmaciones") is not None and not isinstance(j.get("afirmaciones"), list):
        problemas.append("las afirmaciones no vienen como lista")
    for a in j.get("afirmaciones") or [] if isinstance(j.get("afirmaciones"), list) else []:
        aid = a.get("id") if isinstance(a, dict) else None
        if aid not in afs:
            problemas.append(f"la afirmación {str(aid)[:20]} no es de esta ficha")
        elif aid in resp_af:
            problemas.append(f"la afirmación {aid} aparece dos veces")
        elif a.get("respuesta") not in RESPUESTAS_CONJUNTO:
            problemas.append(f"respuesta no válida en la afirmación {aid}: {str(a.get('respuesta'))[:40]}")
        else:
            resp_af[aid] = {"respuesta": a["respuesta"], "comentario": limpio(a.get("comentario"))}
    if problemas:
        raise ErrorFicha("Fichero rechazado, parece manipulado o no es de esta ficha: " + "; ".join(dict.fromkeys(problemas))[:1500])
    rev = j.get("revisor") if isinstance(j.get("revisor"), dict) else {}
    revisor = {k: limpio(rev.get(k), 200) for k in ("nombre", "correo", "ambito")}
    avisos = []
    faltan = [o for o in esperadas if o not in vistas and not esperadas[o].get("equivalente_de")]   # 30/11/2026: los equivalentes no van en el HTML
    if faltan:
        avisos.append(f"Ficha incompleta: {len(faltan)} elementos no vienen en el fichero (cuentan como sin revisar).")
    if not revisor["nombre"] and not revisor["correo"]:
        avisos.append("El fichero no identifica al revisor (nombre o correo).")
    # 27/11/2026 (v2): sello y firmas ya verificados: ahora, y solo ahora, se traducen los ids que ya no están (traducir(ids) →
    # (traducciones, aviso); traducciones None = la web de la KB no traduce todavía: lo que no está sale DESAPARECIDA, como antes)
    fo = foto(reg.get("huella")) if callable(foto) else foto
    trad, pendientes_trad = None, ids_a_traducir(esperadas, ix_actual, fo)
    if pendientes_trad and traducir is not None:
        crudo, aviso_t = traducir(pendientes_trad)
        trad = normalizar_traducciones(crudo) if crudo is not None else None
        if aviso_t:
            avisos.append(aviso_t)
    presupuesto = [MAX_PRESUPUESTO]
    gen = reg["generada"]
    previas = [x for x in registro.importaciones() if x.get("estado") != "ANULADA"]
    posteriores = fichas_posteriores(registro, reg)              # 30/11/2026 (v2.1, F5): respuestas tardías
    items = []
    solo_controlados = reg.get("aprobacion_en_bloque") == "solo_controlados"
    en_bloque_con_dudas = 0
    for obj, e in esperadas.items():
        rep = e.get("equivalente_de") if e.get("equivalente_de") in esperadas else None   # 30/11/2026: el mismo hecho que `rep`: su respuesta
        e_ref = esperadas[rep] if rep else e
        x = vistas.get(obj) or (vistas.get(rep) if rep else None) or {"respuesta": "SIN_REVISAR"}
        clase = e["clase"]
        it = {"objeto": obj, "clase": clase, "relacion_id": obj if clase == "REL" else None, "firma": e["firma"], "respuesta": x["respuesta"],
              **{k: limpio(x.get(k), 200 if k in ("nombre_nuevo", "tipo_nuevo", "duplicado_de") else MAX_TEXTO) for k in _CAMPOS},
              "via": "grupo" if x.get("via") == "grupo" else "individual", "ambitos": e.get("ambitos") or [], "en_fichero": obj in vistas,
              "estado": "OK", "notas": []}
        if rep:
            it["equivalente_de"] = rep
            it["notas"].append(f"es el mismo hecho que {rep} (mismos extremos, tipo, condición y alcance): recibe su respuesta")
        if afs:                                                  # 24/11/2026: la respuesta sale de las afirmaciones que lo cubren
            cubren = [{"id": a["id"], "texto": a["texto"], "tipo": a["tipo"], "revision": a.get("revision") or "",
                       **resp_af.get(a["id"], {"respuesta": "", "comentario": ""})}
                      for a in afs.values() if not a.get("clase") and (rep or obj) in a["cubre"]]   # 24/11/2026: compartición y correcciones van aparte (plan)
            it["afirmaciones"] = cubren
            propia = it["respuesta"] != "SIN_REVISAR" and x.get("via") not in ("grupo", "afirmacion")
            if propia:
                if any(a["respuesta"] for a in cubren):
                    it["notas"].append("tiene respuesta propia en su línea: manda sobre las afirmaciones")
            else:
                for k in _CAMPOS:
                    it[k] = ""
                it.update(_de_afirmaciones(cubren, e_ref.get("dudosa", legado(e_ref.get("confianza")) not in CONTROLADOS)))
                it["notas"] += it.pop("_notas")
        # 24/11/2026: el «Sí» de la tarjeta no aprueba lo que tiene dudas (fichas nuevas): necesita su respuesta en la línea
        elif solo_controlados and it["respuesta"] == "CORRECTA" and it["via"] == "grupo" and e_ref.get("dudosa", legado(e_ref.get("confianza")) not in CONTROLADOS):
            it["respuesta"], it["via"] = "SIN_REVISAR", "individual"
            it["notas"].append("tiene dudas: el «Sí» de la tarjeta no la aprueba; hace falta su respuesta en la línea")
            en_bloque_con_dudas += 1
        # 27/11/2026 (v2): qué es hoy lo que se revisó (igual, mismo hecho con evidencia nueva, traducido, para revisar o desaparecido).
        # El registro conserva el id y la firma ORIGINALES (objeto_original, firma); «objeto» pasa a ser el id vigente.
        v = vigencia(e, ix_actual, trad, fo, presupuesto)
        vig = v["objeto"]
        if vig != obj:
            it.update({"objeto": vig, "objeto_original": obj, "relacion_id": vig if clase == "REL" else None})
        it["vigencia"] = v["cambio"]
        for k in ("original", "traduccion"):
            if v.get(k):
                it[k] = v[k]
        if v.get("firma_vigente") and v["firma_vigente"] != e["firma"]:
            it["firma_vigente"] = v["firma_vigente"]
        if it.pop("_regenerar", False):                          # una «duda» que la ficha presentó como «solo confirmar»
            it["regenerar"] = vig
        actual = (ix_actual.ent if clase == "ENT" else ix_actual.rel).get(vig)
        if v["estado"] == "DESAPARECIDA":
            it["estado"], it["notas"] = "DESAPARECIDA", ["ya no está en la KB actual"]
        elif v["estado"] == "REVISAR":
            it["estado"] = "REVISAR"
            it["notas"] += v["notas"]
            if v.get("regenerar"):
                it["regenerar"] = v["regenerar"]
            else:
                it.pop("regenerar", None)
        else:
            it["notas"] += v["notas"]
            if huella_actual != reg["huella"] and v["cambio"] == "IGUAL":
                it["notas"].append("la KB ha cambiado desde la ficha, pero este elemento sigue igual")
            antes, ahora = legado(e.get("confianza")), legado(actual.get("confianza"), actual.get("confianza_motivos"))
            if antes != ahora:
                it["notas"].append(f"su estado ha cambiado: {estado_txt(antes)} → {estado_txt(ahora)}")
            dec = ix_actual.rev.get(vig)
            coincide = bool(dec) and ((dec.get("estado") == "APROBADA" and it["respuesta"] == "CORRECTA") or (dec.get("estado") == "RECHAZADA" and it["respuesta"] == "INCORRECTA"))
            if dec and str(dec.get("en") or "") > gen and coincide:        # 26/11/2026: otro equipo ya lo decidió igual: no es un choque
                it["notas"].append(f"coincide con lo que ya se decidió ({REVISION_TXT.get(dec.get('estado'), dec.get('estado'))}, {dec.get('autor')})")
            elif dec and str(dec.get("en") or "") > gen:
                it["estado"] = "CONFLICTO"
                it["notas"].append(f"una persona lo decidió después de generar la ficha ({REVISION_TXT.get(dec.get('estado'), dec.get('estado'))}, {dec.get('autor')}, {str(dec.get('en'))[:16]})")
            elif dec and ((dec.get("estado") == "RECHAZADA" and it["respuesta"] == "CORRECTA") or (dec.get("estado") == "APROBADA" and it["respuesta"] == "INCORRECTA")):
                it["estado"] = "CONFLICTO"
                it["notas"].append(f"contradice la decisión ya guardada ({REVISION_TXT.get(dec.get('estado'))}, {dec.get('autor')})")
        if it["respuesta"] in PIDE_MOTIVO and not it["motivo"]:
            it["notas"].append("falta el motivo del revisor")
        otras = []                                                   # 26/11/2026: lo que dijeron otros equipos de lo mismo (para conciliar)
        mismos = {obj, vig}                                          # 27/11/2026 (v2): por id vigente o por id original
        es_mismo = lambda y: bool({y.get("objeto") or y.get("relacion_id"), y.get("objeto_original")} & mismos)  # noqa: E731
        for p in previas:
            o = next((y for y in p["items"] if es_mismo(y) and y.get("respuesta") not in (None, "", "SIN_REVISAR")), None)
            if o and p.get("ficha_id") != fid:
                rv_ = p.get("revisor_declarado") or {}
                otras.append({"importacion": p["importacion_id"], "revisor": rv_.get("nombre") or rv_.get("correo") or "otro revisor", "equipo": rv_.get("ambito") or "",
                              "respuesta": RESP[clase].get(o["respuesta"], o["respuesta"]), "valoracion": o["respuesta"],
                              "comentario": " · ".join(x for x in (o.get("motivo"), o.get("correccion"), o.get("observaciones")) if x)})
        if otras:
            it["otras_revisiones"] = otras
        if it["respuesta"] == "CORRECTA" or it["respuesta"] in CON_CAMBIO:
            for p in previas:
                otra = next((y for y in p["items"] if es_mismo(y) and (y["respuesta"] == "CORRECTA" or y["respuesta"] in CON_CAMBIO)), None)
                if not otra:
                    continue
                quien = p["revisor_declarado"].get("nombre") or p["revisor_declarado"].get("correo") or "otro revisor"
                txt = RESP[clase].get(otra["respuesta"], otra["respuesta"])
                if (otra["respuesta"] == "CORRECTA") != (it["respuesta"] == "CORRECTA"):
                    it["estado"] = "CONFLICTO" if it["estado"] == "OK" else it["estado"]
                    it["notas"].append(f"choca con la revisión {p['importacion_id']} de {quien}: «{txt}»")
                else:
                    it["notas"].append(f"coincide con la revisión {p['importacion_id']} de {quien}")
        # 30/11/2026 (v2.1, F5): respuesta TARDÍA. Si lo mismo se volvió a preguntar en una ficha posterior, esta respuesta no pisa la de
        # aquella sin reconciliar: si la posterior ya tiene otra respuesta, CONFLICTO; si no, vale (si sigue siendo el mismo hecho) y se dice.
        pf = list(dict.fromkeys((posteriores.get(obj) or []) + (posteriores.get(vig) or [])))
        if pf and it["respuesta"] in EFECTIVAS:
            it["tardia"] = pf
            dichas = [y for p in previas if p.get("ficha_id") in pf for y in p.get("items") or [] if es_mismo(y) and y.get("respuesta") in EFECTIVAS]
            if any(y["respuesta"] != it["respuesta"] for y in dichas):
                it["estado"] = "CONFLICTO" if it["estado"] == "OK" else it["estado"]
                it["notas"].append(f"respuesta tardía: se volvió a preguntar en {', '.join(pf)} y allí ya respondieron otra cosa; no se aplica sin reconciliar")
            else:
                it["notas"].append(f"respuesta tardía: se volvió a preguntar en {', '.join(pf)}"
                                   + ("; coincide con lo que respondieron allí" if dichas else "; aquella sigue sin respuesta: esta vale si sigue siendo el mismo hecho"))
        items.append(it)
    if en_bloque_con_dudas:
        avisos.append(f"{_pl(en_bloque_con_dudas, 'elemento con dudas venía aprobado', 'elementos con dudas venían aprobados')} solo con el «Sí» de la "
                      "tarjeta: cuentan como sin revisar.")
    sin_resp = [a for a in afs if not (resp_af.get(a) or {}).get("respuesta")]
    if sin_resp:
        avisos.append(f"{_pl(len(sin_resp), 'afirmación sin responder', 'afirmaciones sin responder')}: lo que cubren (y no tiene otra respuesta) "
                      "cuenta como sin revisar.")
    # 27/11/2026 (v2): lo que hay que preguntar otra vez (y SOLO eso): lo que cambió de alcance, no se pudo traducir o comprobar, y lo
    # dudoso que la ficha presentó como «solo confirmar»
    revisar = [i for i in items if i["estado"] == "REVISAR"]
    if revisar:
        avisos.append(f"{_pl(len(revisar), 'elemento ha cambiado', 'elementos han cambiado')} desde la ficha (otro alcance, otro id sin traducción "
                      "segura o sin poder comprobar el original): su respuesta no se aplica; se regenera solo eso.")
    nuevos = list(dict.fromkeys(i["regenerar"] for i in items if i.get("regenerar") and (i["regenerar"] in ix_actual.ent or i["regenerar"] in ix_actual.rel)))
    sin_corr = list(dict.fromkeys(i.get("objeto_original") or i["objeto"] for i in revisar if not i.get("regenerar")))
    regenerar = ({"objetos": nuevos, "sin_correspondencia": sin_corr, "equipos": list(reg.get("equipos_ids") or []),
                  "conjunta": bool((reg.get("seleccion") or {}).get("conjunta"))} if nuevos or sin_corr else None)
    afirm = []
    for a in afs.values():
        r = {**a, **resp_af.get(a["id"], {"respuesta": "", "comentario": ""})}
        pr, propuesta = procedencia_de(r)
        if pr:
            r["procedencia"] = pr
        if propuesta:
            r["propuesta_ia"] = propuesta
        afirm.append(r)
    resp_ = [a for a in afirm if a["respuesta"]]
    con_ia = [a for a in resp_ if a.get("propuesta_ia")]
    medicion = {"aviso": AVISO_MEDICION, "respondidas": len(resp_), "con_propuesta_ia": len(con_ia),
                "mantenidas": sum(1 for a in con_ia if a["respuesta"] == a["propuesta_ia"]),
                "cambiadas": sum(1 for a in con_ia if a["respuesta"] != a["propuesta_ia"]),
                "indicadas_en_revision_asistida": sum(1 for a in resp_ if a.get("procedencia") == "respuesta_revisor_en_revision_asistida"),
                "sin_marca": sum(1 for a in resp_ if not a.get("propuesta_ia") and a.get("procedencia") == "respuesta_revisor"),
                "horas_desde_emision_hasta_descarga": _horas(reg.get("generada"), j.get("exportado_en"))} if afs else None
    iid = "IMP-" + hashlib.sha256((huella_fichero + reloj()).encode()).hexdigest()[:8]
    ver = verificacion or verificacion_de(revisor, usuario, reloj=reloj)
    if ver.get("grado") == "DECLARADA":
        avisos.append("Revisor sin verificar (solo lo declara el fichero): sin atestación del responsable no se escribe nada en la KB.")
    return {**({"regenerar": regenerar} if regenerar else {}),"importacion_id": iid, "estado": "IMPORTADA", "importada_en": reloj(), "importada_por": usuario, "fichero": nombre_fichero, "huella_fichero": huella_fichero,
            "emisor": reg.get("emitida_por") or "", "importador": usuario, "verificacion": ver,       # 27/11/2026 (v2)
            # 27/11/2026 (v2): de dónde sale cada cosa. El MCP nunca tiene una decisión autenticada del revisor (HTML sin conexión): las
            # respuestas son la ATESTACIÓN del importador (con el revisor declarado); los textos de las afirmaciones y lo que venía de la
            # propuesta de la revisión asistida (comentario «Propuesta de Claude…») son PROPUESTA de la IA que la persona ha descargado como suya.
            "procedencia": {"decision_autenticada": False, "respuestas": "atestacion_importador", "revisor_declarado": revisor,
                            "afirmaciones": "propuesta_ia" if afs else None,
                            "respuestas_desde_propuesta_ia": sum(1 for x in resp_af.values() if str(x.get("comentario") or "").startswith("Propuesta de Claude")),
                            **({"medicion": medicion} if medicion else {})},
            "formato": j["formato"], "ficha_id": fid, "ficha_titulo": reg["titulo"], "modo": reg["modo"], "huella_ficha": reg["huella"],
            "seleccion": reg.get("seleccion"), "seleccion_txt": reg.get("seleccion_txt") or "",
            "huella_kb_al_importar": huella_actual, "revisor_declarado": revisor, "exportado_en": limpio(j.get("exportado_en"), 40), "avisos": avisos,
            "items": items, "contexto": contexto, "conjuntos": conjuntos, **({"afirmaciones": afirm} if afs else {})}


def _de_afirmaciones(cubren, es_dudosa) -> dict:
    """24/11/2026: lo que dicen las afirmaciones que cubren un elemento, traducido a su respuesta. «No» o «Parcialmente» en cualquiera
    → PARCIAL (por interpretar, con el texto del revisor); si no, «Sí» → CORRECTA (lo dudoso, solo con el «Sí» de una afirmación «duda»);
    si no, «No lo sé» o «No es de mi ámbito»; si no, sin revisar."""
    hechas = [a for a in cubren if a["respuesta"]]
    out = {"via": "afirmacion", "_notas": []}
    corrige = [a for a in cubren if a.get("revision") == "corrige_kortex"]     # 25/11/2026: lo que la IA corrige nunca se aprueba
    if corrige:
        dichas = [a for a in corrige if a["respuesta"] in ("SI", "PARCIAL", "NO")]
        if not dichas:
            out["respuesta"] = "SIN_REVISAR"
            out["_notas"].append("la IA propone corregirlo y nadie lo ha confirmado: no se aprueba")
            return out
        out["respuesta"] = "PARCIAL"
        out["motivo"] = limpio(" · ".join(["Corrección que propone la IA: " + a["texto"] + (f" · {a['comentario']}" if a["comentario"] else "") for a in dichas]))
        acuerdo = {a["respuesta"] for a in dichas}
        out["_notas"].append("el revisor está de acuerdo con la corrección que propone la IA: queda por aplicar" if acuerdo == {"SI"} else
                             "el revisor no está (del todo) de acuerdo con la corrección que propone la IA: queda por interpretar")
        return out
    malas = [a for a in hechas if a["respuesta"] in ("NO", "PARCIAL")]
    if malas:
        out["respuesta"] = "PARCIAL"
        out["motivo"] = limpio(" · ".join(a["comentario"] for a in malas if a["comentario"]))
        out["_notas"].append("el revisor dice «" + "», «".join(dict.fromkeys(RESPUESTAS_CONJUNTO[a["respuesta"]] for a in malas)) + "» a "
                             + ("la afirmación " if len(malas) == 1 else "las afirmaciones ") + ", ".join(a["id"] for a in malas) + ": queda por interpretar")
        if any(a["respuesta"] == "SI" for a in hechas):
            out["_notas"].append("otra afirmación que lo cubre dice «Sí»: manda la corrección")
        return out
    sis = [a for a in hechas if a["respuesta"] == "SI"]
    # 27/11/2026 (v2): una «duda» que la ficha enseñó como «Revisado por la IA: solo confirmar» (revision «correcto», fichas anteriores a
    # la v2) no se le planteó al revisor como duda: su «Sí» no aprueba lo dudoso; se vuelve a preguntar (regenerar)
    vale = [a for a in sis if not es_dudosa or (a["tipo"] == "duda" and a.get("revision") != "correcto")]
    if vale:
        out["respuesta"] = "CORRECTA"
        out["observaciones"] = limpio(" · ".join(a["comentario"] for a in vale if a["comentario"]))
        return out
    if sis and any(a["tipo"] == "duda" and a.get("revision") == "correcto" for a in sis):
        out["_notas"].append("tiene dudas y la ficha las presentó como «Revisado por la IA: solo confirmar»: ese «Sí» no la aprueba; se vuelve a preguntar")
        out["_regenerar"] = True
    elif sis:
        out["_notas"].append("tiene dudas: el «Sí» de una afirmación que no la plantea como duda no la aprueba")
    for k in ("SIN_INFORMACION", "FUERA_DE_AMBITO"):
        if any(a["respuesta"] == k for a in hechas):
            out["respuesta"] = k
            out["observaciones"] = limpio(" · ".join(a["comentario"] for a in hechas if a["comentario"]))
            return out
    out["respuesta"] = "SIN_REVISAR"
    return out


def _norm_imp(imp):
    for i in imp["items"]:
        i.setdefault("objeto", i.get("relacion_id"))
        i.setdefault("clase", "REL")
        for k in _CAMPOS:
            i.setdefault(k, "")
    imp.setdefault("contexto", [])
    imp.setdefault("afirmaciones", [])
    return imp


def resumen_importacion(imp: dict) -> dict:
    imp = _norm_imp(imp)
    out = {}
    for clase in ("ENT", "REL"):
        c = {k: 0 for k in RESP[clase]}
        for i in imp["items"]:
            if i["clase"] == clase:
                c[i["respuesta"]] = c.get(i["respuesta"], 0) + 1
        out[clase] = c
    est = {}
    for i in imp["items"]:
        est[i["estado"]] = est.get(i["estado"], 0) + 1
    af = {k: sum(1 for a in imp["afirmaciones"] if a["respuesta"] == k) for k in RESPUESTAS_CONJUNTO}     # 24/11/2026
    return {"ENT": out["ENT"], "REL": out["REL"], "respuestas": out["REL"], "estados": est, "afirmaciones": af, "n_afirmaciones": len(imp["afirmaciones"]),
            "aportaciones": sum(1 for i in imp["items"] if i["aportacion"]) + sum(1 for x in imp.get("conjuntos") or [] if x["aportacion"]),
            "en_grupo": sum(1 for i in imp["items"] if i["via"] == "grupo" and i["respuesta"] == "CORRECTA"), "contexto": len(imp["contexto"])}


# ====================================================================== previsualización de cambios (no escribe)
def sigue_vigente(i: dict, ix: Indice, trad=None) -> tuple:
    """27/11/2026 (v2): al previsualizar (la KB puede haber cambiado desde la importación): ¿el elemento importado sigue siendo lo que
    se revisó? Misma firma que al importar → sí; si no, se compara con el ORIGINAL comprobado al importar («original»: puntas, tipo y
    huellas de la evidencia; nombre y tipo); un id que ya no está se traduce otra vez si se da `trad`. Devuelve (id vigente o None, notas,
    motivo si no)."""
    obj, clase = i["objeto"], i["clase"]
    dic = ix.ent if clase == "ENT" else ix.rel
    if firma_de(ix, obj, clase) == (i.get("firma_vigente") or i["firma"]):
        return obj, [], ""
    orig = i.get("original") if isinstance(i.get("original"), dict) else None
    if not orig:
        return None, [], "ya no está o ha cambiado en la KB actual"
    nuevo, notas = obj, []
    if obj not in dic:
        t = (trad or {}).get(obj) or {}
        nuevo = t.get("pid" if clase == "ENT" else "hid")
        if not (t.get("ok") and nuevo in dic):
            return None, [], "ya no está en la KB actual" + (" y no se puede traducir sin cambio de alcance" if trad is not None else "")
        notas.append(f"su identificador ha vuelto a cambiar ({obj} → {nuevo})")
    igual, n2, mot = equivale(clase, orig, dic[nuevo], trad)
    return (nuevo, notas + n2, "") if igual else (None, [], f"ha cambiado desde la importación ({mot})")


def plan(imp: dict, ix: Indice, acreditacion=None, ambito_acreditado=None, traducciones=None) -> dict:
    """Qué decisiones habría que guardar y su impacto. Sin acreditación del revisor no se propone ninguna escritura: el equipo Kortex
    administra el procedimiento, pero no valida el conocimiento funcional de otros equipos. Cada elemento, su propia decisión.
    27/11/2026 (v2): lo que está para REVISAR (cambió de alcance o no se pudo traducir) nunca da una operación: va en «revisar» y se
    regenera solo eso. traducciones: las de normalizar_traducciones para los ids que hayan dejado de estar desde la importación."""
    imp = _norm_imp(imp)
    ver = imp.get("verificacion") or {}
    verificada = ver.get("grado") in ("SESION", "ATESTADA")          # 27/11/2026 (v2): atestación del responsable o el propio revisor
    acreditado = len(limpio(acreditacion)) >= 10 or verificada
    amb = ambito_acreditado.strip() if isinstance(ambito_acreditado, str) and ambito_acreditado.strip() else None
    rd = imp["revisor_declarado"]
    quien = rd.get("nombre") or rd.get("correo") or "revisor sin identificar"
    base = f"Ficha {imp['ficha_id']} · {imp['importacion_id']} · revisor declarado: {quien}" + (f" <{rd['correo']}>" if rd.get("correo") and rd.get("nombre") else "")
    if verificada:
        base += f" · {ver['grado'].lower()} por {ver.get('responsable')}" + (f" (importó {imp['importada_por']})" if ver.get("responsable") != imp["importada_por"] else "")
    base += f" · acreditado por {imp['importada_por']}: {limpio(acreditacion, 120)}" if len(limpio(acreditacion)) >= 10 else ""
    claves = ("aprobar", "rechazar", "corregir_nombre", "corregir_tipo", "invertir", "corregir_relacion", "fusionar", "por_interpretar", "corregir",
              "sin_cambio", "fuera_ambito", "excluidas", "aportaciones", "pendiente_acreditar", "observaciones_contexto", "impactos",
              "fijar_nivel", "feedback_descartado",                     # 24/11/2026: compartición y correcciones de usuarios
              "revisar")                                                # 27/11/2026 (v2): cambió desde la ficha: se pregunta otra vez
    filas = {k: [] for k in claves}
    juntas, decisiones, extra_ops = {"ENT": [], "REL": []}, [], []

    def impacto(obj, accion):
        rs = ix.de.get(obj) or []
        filas["impactos"].append({"objeto": obj, "entidad": ix.describir(obj, "ENT"), "accion": accion, "n": len(rs),
                                  "relaciones": [ix.describir(r, "REL") for r in rs[:8]]})

    for i in imp["items"]:
        obj, clase, resp = i["objeto"], i["clase"], i["respuesta"]
        fila = {"objeto": obj, "clase": clase, "relacion_id": obj, "relacion": ix.describir(obj, clase), "descripcion": ix.describir(obj, clase),
                "respuesta": RESP[clase].get(resp, resp), "notas": i["notas"], **{k: i[k] for k in _CAMPOS}}
        if i.get("afirmaciones"):                               # 24/11/2026: qué afirmaciones lo cubren y qué dijo el revisor
            fila["afirmaciones"] = i["afirmaciones"]
            if i.get("via") == "afirmacion":
                dichas = [f"{a['id']} «{RESPUESTAS_CONJUNTO.get(a['respuesta'], a['respuesta'])}»" for a in i["afirmaciones"] if a["respuesta"]]
                fila["respuesta"] = ("según la afirmación " + ", ".join(dichas)) if dichas else "afirmación sin responder"
        if i.get("objeto_original"):                            # 27/11/2026 (v2): el id con el que se revisó
            fila["objeto_original"] = i["objeto_original"]
        if i["aportacion"]:
            filas["aportaciones"].append(fila)
        if i["estado"] == "REVISAR":                            # 27/11/2026 (v2): nunca una confirmación antigua sobre un hecho distinto
            filas["revisar"].append({**fila, "motivo_revisar": "; ".join(n for n in i["notas"] if "otra vez" in n or "no se aplica" in n) or "; ".join(i["notas"]),
                                     **({"regenerar": i["regenerar"]} if i.get("regenerar") else {})})
            continue
        if resp in ("SIN_REVISAR", "SIN_INFORMACION"):
            filas["sin_cambio"].append(fila)
            continue
        if resp == "FUERA_DE_AMBITO":
            filas["fuera_ambito"].append(fila)
            continue
        vig, notas_v, mot_v = sigue_vigente(i, ix, traducciones)
        if vig is None:
            if i.get("original"):                               # 27/11/2026 (v2): cambió después de importar: se pregunta otra vez
                filas["revisar"].append({**fila, "motivo_revisar": mot_v, **({"regenerar": obj} if obj in (ix.ent if clase == "ENT" else ix.rel) else {})})
            else:
                filas["excluidas"].append({**fila, "motivo_exclusion": "ya no está o ha cambiado en la KB actual"})
            continue
        if vig != obj:
            fila.update({"objeto": vig, "relacion_id": vig, "descripcion": ix.describir(vig, clase), "relacion": ix.describir(vig, clase),
                         "objeto_original": i.get("objeto_original") or obj})
            i = {**i, "objeto": vig}
            obj = vig
        if notas_v:
            fila["notas"] = [*fila["notas"], *notas_v]
        if i["estado"] != "OK":
            if i["estado"] == "CONFLICTO" and resp != "CORRECTA" and (i.get("otras_revisiones") or ix.rev.get(obj)) and acreditado                     and not (amb and amb not in (i.get("ambitos") or [])):
                # 26/11/2026: un equipo matiza o discrepa de lo que otro ya dio por bueno: nada se aplica solo; se interpreta con las dos opiniones
                pi = por_interpretar(ix, i, fila)
                otras = i.get("otras_revisiones") or []
                pi.update({"otras_revisiones": otras, "ya_decidido": REVISION_TXT.get((ix.rev.get(obj) or {}).get("estado"), (ix.rev.get(obj) or {}).get("estado")),
                           "comentario": " · ".join(x for x in [pi.get("comentario"), *[f"{o['equipo'] or o['revisor']}: «{o['respuesta']}»" + (f" ({o['comentario']})" if o["comentario"] else "")
                                                                                           for o in otras]] if x)})
                filas["por_interpretar"].append(pi)
                continue
            filas["excluidas"].append({**fila, "motivo_exclusion": f"{i['estado'].lower()}: " + "; ".join(i["notas"])})
            continue
        if amb and amb not in (i.get("ambitos") or []):
            filas["excluidas"].append({**fila, "motivo_exclusion": f"fuera del ámbito acreditado ({amb})"})
            continue
        if not acreditado:
            filas["pendiente_acreditar"].append(fila)
            continue
        rv = (ix.rev.get(obj) or {}).get("estado")
        if resp in MANUALES:                   # 23/11/2026: dirección, otro tipo y duplicado se aplican; los matices, por interpretar
            nota = i["motivo"] or i["observaciones"]
            if resp == "DIRECCION" and clase == "REL":
                filas["invertir"].append(fila)
                extra_ops.append({"op": "INVERTIR_RELACION", "relacion": obj, "motivo": limpio(f"{base} · la dirección está al revés" + (f": {nota}" if nota else ""), 500)})
                continue
            t = i["tipo_nuevo"].strip().upper()
            if resp == "OTRO_TIPO" and clase == "REL" and t in (set(VERBOS) | set(ix.tipos_rel)) and t != (ix.rel.get(obj) or {}).get("tipo_id"):
                filas["corregir_relacion"].append({**fila, "nuevo": t})
                extra_ops.append({"op": "CORREGIR_RELACION", "relacion": obj, "tipo_id": t, "motivo": limpio(f"{base} · otro tipo de relación según el revisor"
                                                                                                          + (f": {nota}" if nota else ""), 500)})
                continue
            if resp == "DUPLICADO" and clase == "ENT":
                dd = i["duplicado_de"]
                dup = next((d for d, otra in ix.dups.get(obj) or [] if dd in (otra, d) or norm(ix.nombre(otra)) == norm(dd)), None)
                otra = dd if dd in ix.ent else next((o for _, o in ix.dups.get(obj) or [] if norm(ix.nombre(o)) == norm(dd)), None) \
                    or (lambda xs: xs[0] if len(xs) == 1 else None)([e for e in ix.ent if e != obj and norm(ix.nombre(e)) == norm(dd)])
                if otra and otra != obj:
                    filas["fusionar"].append({**fila, "dup_id": dup, "otra": ix.nombre(otra), "otra_id": otra})
                    impacto(obj, f"se fusiona en «{ix.nombre(otra)}»")
                    extra_ops.append({"op": "FUSIONAR_ENTIDADES", "conservar": otra, "absorber": [obj],
                                      "motivo": limpio(f"{base} · es la misma entidad que «{ix.nombre(otra)}» según el revisor" + (f": {nota}" if nota else ""), 500)})
                    continue
            filas["por_interpretar"].append(por_interpretar(ix, i, fila))
            continue
        if resp == "CORRECTA":
            if rv == "APROBADA":
                filas["sin_cambio"].append({**fila, "notas": [*i["notas"], "ya estaba aprobada"]})
                continue
            filas["aprobar"].append(fila)
            if i["observaciones"]:
                decisiones.append({"accion": "APROBAR", "bloque": {"criterio": "ids", "valor": [obj]}, "parametros": {},
                                   "motivo": limpio(f"{base} · observaciones: {i['observaciones']}", 500)})
            else:
                juntas[clase].append(obj)
        elif resp == "INCORRECTA":
            if not i["motivo"]:
                filas["excluidas"].append({**fila, "motivo_exclusion": "sin motivo del revisor: hay que pedírselo antes de rechazar"})
                continue
            if rv == "RECHAZADA":
                filas["sin_cambio"].append({**fila, "notas": [*i["notas"], "ya estaba rechazada"]})
                continue
            filas["rechazar"].append(fila)
            if clase == "ENT":
                impacto(obj, "rechazo de la entidad (sus relaciones NO se rechazan)")
            decisiones.append({"accion": "RECHAZAR", "bloque": {"criterio": "ids", "valor": [obj]}, "parametros": {},
                               "motivo": limpio(f"{base} · motivo: {i['motivo']}" + (f" · corrección propuesta: {i['correccion']}" if i["correccion"] else ""), 500)})
            if clase == "REL" or i["correccion"]:           # 23/11/2026: rechazar lo falso va junto con proponer lo verdadero
                pi = por_interpretar(ix, i, fila)
                if pi["sugerencias"] or i["correccion"] or len(i["motivo"]) > 25:
                    filas["por_interpretar"].append({**pi, "ya_se_rechaza": True})
        elif resp == "CORREGIR_NOMBRE":
            n = i["nombre_nuevo"].strip()
            if not 2 <= len(n) <= 160:
                filas["excluidas"].append({**fila, "motivo_exclusion": "falta el nombre correcto (2–160 caracteres)"})
                continue
            filas["corregir_nombre"].append({**fila, "nuevo": n})
            impacto(obj, f"nombre «{ix.nombre(obj)}» → «{n}»")
            decisiones.append({"accion": "CORREGIR_NOMBRE", "bloque": {"criterio": "ids", "valor": [obj]}, "parametros": {"nombre": n},
                               "motivo": limpio(f"{base} · nombre correcto según el revisor" + (f": {i['motivo']}" if i["motivo"] else ""), 500)})
        elif resp == "CORREGIR_TIPO":
            t = i["tipo_nuevo"].strip()
            if t not in ix.tipos:
                filas["excluidas"].append({**fila, "motivo_exclusion": f"tipo «{t or '—'}» no es del catálogo en uso"})
                continue
            filas["corregir_tipo"].append({**fila, "nuevo": t})
            impacto(obj, f"tipo {ix.ent[obj].get('tipo_id')} → {t}")
            decisiones.append({"accion": "CORREGIR_TIPO", "bloque": {"criterio": "ids", "valor": [obj]}, "parametros": {"tipo_id": t},
                               "motivo": limpio(f"{base} · tipo correcto según el revisor" + (f": {i['motivo']}" if i["motivo"] else ""), 500)})
    for c in imp.get("conjuntos") or []:
        if c["aportacion"]:
            filas["aportaciones"].append({"objeto": "conjunto", "clase": "", "relacion_id": "conjunto", "relacion": f"Conjunto «{c['titulo']}»",
                                          "descripcion": f"Conjunto «{c['titulo']}»", "respuesta": RESPUESTAS_CONJUNTO[c["respuesta"]], "notas": [],
                                          **{k: "" for k in _CAMPOS}, "observaciones": c["comentario"], "aportacion": c["aportacion"]})
    for c in imp["contexto"]:
        filas["observaciones_contexto"].append({"objeto": c["objeto"], "clase": c["clase"], "descripcion": ix.describir(c["objeto"], c["clase"]), "texto": c["texto"]})
    # 24/11/2026: afirmaciones de compartición (→ FIJAR_NIVEL) y de correcciones de usuarios (→ por interpretar; «No» → descartada)
    fb = {"incorporada": [], "descartada": []}
    efecto_af = {}
    for a in imp["afirmaciones"]:
        clase = a.get("clase")
        if clase not in ("comparticion", "correccion"):
            continue
        resp = a.get("respuesta") or ""
        fila = {"objeto": a["id"], "clase": "NIVEL" if clase == "comparticion" else "CORRECCION", "relacion_id": a["id"], "relacion": a["texto"],
                "descripcion": a["texto"], "respuesta": f"según la afirmación {a['id']} «{RESPUESTAS_CONJUNTO.get(resp, resp)}»" if resp else "afirmación sin responder",
                "notas": [], **{k: "" for k in _CAMPOS}, "comentario": a.get("comentario") or "", "afirmaciones": [a]}
        if clase == "comparticion":
            fila["propuesta"] = regla_txt(ix, a)
        else:
            fila["correcciones"] = a.get("correcciones") or [{"id": x, "texto": ""} for x in a.get("feedback") or []]
        if resp in ("", "SIN_INFORMACION"):
            filas["sin_cambio"].append(fila); efecto_af[a["id"]] = "sin cambio"
            continue
        if resp == "FUERA_DE_AMBITO":
            filas["fuera_ambito"].append(fila); efecto_af[a["id"]] = "fuera de su ámbito"
            continue
        if clase == "comparticion" and a.get("ambito") == "ENTITY" and a.get("objetivo") not in ix.ent:
            # 27/11/2026 (v2): el tema ya no está con ese id: la regla no se fija sobre otro tema por su cuenta; se pregunta otra vez
            filas["revisar"].append({**fila, "motivo_revisar": "la entidad del tema ya no está en la KB con ese identificador: hay que preguntarlo otra vez"})
            efecto_af[a["id"]] = "para revisar otra vez"
            continue
        if not acreditado:
            filas["pendiente_acreditar"].append(fila); efecto_af[a["id"]] = "pendiente de acreditar al revisor"
            continue
        if clase == "comparticion" and resp == "SI":
            op = {"op": "FIJAR_NIVEL", "ambito": a["ambito"], "id": a["objetivo"], "nivel": a["nivel"], "audiencia": a.get("audiencia") or "all",
                  "resto": a.get("resto") or 0, "origen": "ficha", "ref": f"{imp['ficha_id']}/{a['id']}",
                  "motivo": limpio(f"{base} · confirma: «{a['texto']}»" + (f" · {a['comentario']}" if a.get("comentario") else ""), 500)}
            if verificada:                                      # 27/11/2026 (v2): subir un nivel exige decisión del propietario y atestación
                op["decidido_por"] = ver["responsable"]
                op["atestacion"] = {"texto": limpio(ver.get("atestacion"), 600), "fecha": ver.get("en"), "grado": ver["grado"],
                                    "registrada_por": ver.get("registrada_por") or imp["importada_por"], "importacion": imp["importacion_id"]}
            filas["fijar_nivel"].append({**fila, "nuevo": fila["propuesta"], "operacion": op})
            extra_ops.append(op); efecto_af[a["id"]] = "se fija lo que Kortex puede compartir"
        elif clase == "comparticion":
            filas["por_interpretar"].append(nivel_por_interpretar(ix, a, fila, imp)); efecto_af[a["id"]] = "por interpretar"
        elif resp == "NO":
            filas["feedback_descartado"].append(fila); fb["descartada"] += list(a.get("feedback") or []); efecto_af[a["id"]] = "se descarta la corrección"
        else:
            filas["por_interpretar"].append(correccion_por_interpretar(ix, a, fila)); fb["incorporada"] += list(a.get("feedback") or [])
            efecto_af[a["id"]] = "por interpretar (el equipo la confirma)" if resp == "SI" else "por interpretar"
    for clase in ("REL", "ENT"):
        for k in range(0, len(juntas[clase]), 2000):
            decisiones.insert(0, {"accion": "APROBAR", "bloque": {"criterio": "ids", "valor": juntas[clase][k:k + 2000]}, "parametros": {},
                                  "motivo": limpio(f"{base} · {'entidades' if clase == 'ENT' else 'relaciones'} confirmadas en la ficha", 500)})
    ops = [a_operacion(d) for d in decisiones] + extra_ops
    efecto = {}                                                 # 24/11/2026: afirmación → elementos (qué le pasa a cada uno)
    for k in EFECTO:
        for x in filas[k]:
            efecto.setdefault(x["objeto"], EFECTO[k])
    afirmaciones = [{**a, "elementos": [{"objeto": o, "clase": "ENT" if o in ix.ent else "REL", "descripcion": ix.describir(o, "ENT" if o in ix.ent else "REL"),
                                         "efecto": efecto.get(o, "sin cambio")} for o in a["cubre"]]} if not a.get("clase")
                    else {**a, "elementos": [], "efecto": efecto_af.get(a["id"], "sin cambio")} for a in imp["afirmaciones"]]
    return {"importacion_id": imp["importacion_id"], "ficha_id": imp["ficha_id"], "acreditado": acreditado, "ambito_acreditado": amb,
            "revisor_declarado": rd, "importada_por": imp["importada_por"], "verificacion": ver, "emisor": imp.get("emisor") or "",
            "filas": filas, "decisiones": decisiones, "operaciones": ops,
            "base": base, "afirmaciones": afirmaciones, "feedback": {k: sorted(set(v)) for k, v in fb.items()},
            **({"regenerar": regenerar_plan(imp, filas, ix)} if filas["revisar"] else {})}


def regenerar_plan(imp: dict, filas: dict, ix: Indice) -> dict:
    """27/11/2026 (v2): lo que hay que volver a preguntar, para regenerar SOLO eso (preparar_afirmaciones_ficha(objetos=…))."""
    r = dict(imp.get("regenerar") or {})
    nuevos = list(dict.fromkeys([*(r.get("objetos") or []), *(x["regenerar"] for x in filas["revisar"] if x.get("regenerar"))]))
    return {**r, "objetos": [o for o in nuevos if o in ix.ent or o in ix.rel], "sin_correspondencia": list(r.get("sin_correspondencia") or [])}


EFECTO = {"aprobar": "se valida", "rechazar": "se rechaza", "corregir_nombre": "se corrige el nombre", "corregir_tipo": "se corrige el tipo",
          "invertir": "se invierte", "corregir_relacion": "cambia el tipo de relación", "fusionar": "se fusiona", "por_interpretar": "por interpretar",
          "pendiente_acreditar": "pendiente de acreditar al revisor", "excluidas": "excluida", "fuera_ambito": "fuera de su ámbito", "sin_cambio": "sin cambio",
          "revisar": "para revisar otra vez (ha cambiado: no se aplica)"}


def a_operacion(d: dict) -> dict:
    """Decisión de la ficha → operación de la API de operaciones (kbweb_operaciones)."""
    ids, par, m = d["bloque"]["valor"], d.get("parametros") or {}, d.get("motivo") or ""
    if d["accion"] == "APROBAR":
        return {"op": "VALIDAR", "ids": ids, "motivo": m}
    if d["accion"] == "RECHAZAR":
        return {"op": "RECHAZAR", "ids": ids, "motivo": m}
    if d["accion"] == "CORREGIR_NOMBRE":
        return {"op": "CORREGIR_NOMBRE", "entidad": ids[0], "nombre": par["nombre"], "motivo": m}
    if d["accion"] == "CORREGIR_TIPO":
        return {"op": "CORREGIR_TIPO", "ids": ids, "tipo_id": par["tipo_id"], "motivo": m}
    raise ValueError(d["accion"])


_REVES = re.compile(r"al reves|invers|sentido contrario|direccion contraria|es al contrario|justo lo contrario|de forma inversa")


def por_interpretar(ix: Indice, i: dict, fila: dict) -> dict:
    """Respuesta con matiz (o rechazo con la corrección escrita): todo lo que Claude necesita para proponer la operación buena, y sugerencias
    deterministas (entidades y tipos de relación que el revisor nombra en su comentario). Nada se aplica sin que alguien lo traduzca."""
    obj, clase = i["objeto"], i["clase"]
    texto = " · ".join(x for x in (i["motivo"], i["correccion"], i["observaciones"], i["aportacion"]) if x)
    t = norm(texto)
    out = {**fila, "comentario": texto, "sugerencias": []}
    if clase == "REL" and obj in ix.rel:
        r = ix.rel[obj]
        out.update({"origen": {"id": r["origen"], "nombre": ix.nombre(r["origen"])}, "tipo_id": r.get("tipo_id"),
                    "destino": {"id": r["destino"], "nombre": ix.nombre(r["destino"])}})
    elif clase == "ENT" and obj in ix.ent:
        out["relaciones"] = [{"id": rid, "texto": ix.describir(rid, "REL")} for rid in (ix.de.get(obj) or [])[:15]]
    if not t:
        return out
    tipos = [k for k, (v, inf) in VERBOS.items() if f" {norm(v)} " in f" {t} " or f" {norm(inf)} " in f" {t} "]
    ya = {obj} | ({ix.rel[obj]["origen"], ix.rel[obj]["destino"]} if obj in ix.rel else set())
    nombradas = sorted({eid for eid, e in ix.ent.items() if eid not in ya and len(norm(e.get("nombre"))) >= 4 and f" {norm(e.get('nombre'))} " in f" {t} "},
                       key=lambda e: -len(norm(ix.nombre(e))))[:5]
    out["entidades_nombradas"] = [{"id": e, "nombre": ix.nombre(e), "tipo": ix.tipo(e)} for e in nombradas]
    out["tipos_nombrados"] = tipos
    if clase == "REL" and obj in ix.rel:
        r = ix.rel[obj]
        if _REVES.search(t):
            out["sugerencias"].append({"op": "INVERTIR_RELACION", "relacion": obj, "motivo": texto})
        for e in nombradas[:2]:
            for tp in (tipos[:1] or [r.get("tipo_id")]):
                out["sugerencias"].append({"op": "CORREGIR_RELACION", "relacion": obj, "destino": e, "tipo_id": tp, "motivo": texto,
                                           "_lectura": f"{ix.nombre(r['origen'])} ─ {tp} ▸ {ix.nombre(e)}"})
                out["sugerencias"].append({"op": "CORREGIR_RELACION", "relacion": obj, "origen": e, "tipo_id": tp, "motivo": texto,
                                           "_lectura": f"{ix.nombre(e)} ─ {tp} ▸ {ix.nombre(r['destino'])}"})
        if tipos and not nombradas and tipos[0] != r.get("tipo_id"):
            out["sugerencias"].append({"op": "CORREGIR_RELACION", "relacion": obj, "tipo_id": tipos[0], "motivo": texto,
                                       "_lectura": f"{ix.nombre(r['origen'])} ─ {tipos[0]} ▸ {ix.nombre(r['destino'])}"})
    return out


# 24/11/2026: lo que dice el revisor sobre qué se puede contar → nivel sugerido (solo SUGERENCIAS: Claude decide la operación buena)
_NIVEL_DICHO = ((4, re.compile(r"\bno (?:es|son|tiene nada de) (?:nada )?(?:confidencial|secret|reservad)|\bpublic|\babiert|cualquiera puede|se puede contar todo|"
                               r"sin problema|difusion general|que lo cuente todo")),
                (0, re.compile(r"confidencial|secret|reservad|no se puede contar nada|no debe salir|ni que existe|nada de nada|no puede salir")),
                (1, re.compile(r"solo (?:que existe|decir que hay|quien|a quien)|a quien pedir|que (?:lo )?pidan|que pregunten|orientacion")),
                (3, re.compile(r"parafrase|con sus palabras|sin citar|explicar(?:lo)? (?:todo|bien)")),
                (2, re.compile(r"sin (?:fragmentos|detalles|datos|direcciones|servidores|cifras|importes)|solo (?:lo que es|que es|para que sirve)|por encima")))
_TODO_LO = re.compile(r"\btodo (?:lo )?(?:de|del|de la|relacionad[oa] con|sobre|en torno a)\b|\bcualquier (?:cosa|documento) (?:de|del|sobre)\b")


def nivel_dicho(t) -> int | None:
    t = norm(t)
    return next((n for n, rx in _NIVEL_DICHO if rx.search(t)), None)


def nombradas_en(ix: Indice, texto, n=6) -> list:
    """Entidades de la KB que un texto nombra (nombre o alias de 4 letras o más, o siglas de 3), las de nombre más largo primero."""
    idx, siglas = _nombres_kb(ix)
    t = " " + norm(texto) + " "
    out = []
    for k, eids in sorted(idx.items(), key=lambda kv: (-len(kv[0]), kv[0])):
        if (len(k) >= 4 or k in siglas) and f" {k} " in t:
            out += eids
    return list(dict.fromkeys(out))[:n]


def nivel_por_interpretar(ix: Indice, a: dict, fila: dict, imp: dict) -> dict:
    """«No» o «Parcialmente» a una afirmación de compartición: lo que Claude necesita para traducir el matiz a FIJAR_NIVEL (o dejarlo
    como está), con sugerencias deterministas: el nivel que parece decir el comentario y, si habla de «todo lo de X», la regla del TEMA."""
    texto = a.get("comentario") or ""
    out = {**fila, "comentario": texto, "sugerencias": [], "ambito": a.get("ambito"), "id_objetivo": a.get("objetivo"), "nivel_propuesto": a.get("nivel"),
           "documentos_nivel": [{"id": d, "nombre": ix.doc_nombre(d), **({"nivel_detectado": c["nivel"], "motivo": c.get("motivo") or ""} if (c := conf_doc(ix.doc.get(d))) else {})}
                                for d in a.get("cubre") or []]}
    t = norm(texto)
    nombradas = nombradas_en(ix, texto, 5) if t else []
    out["entidades_nombradas"] = [{"id": e, "nombre": ix.nombre(e), "tipo": ix.tipo(e)} for e in nombradas]
    n = nivel_dicho(texto)
    ref, motivo = f"{imp['ficha_id']}/{a['id']}", texto or "según el comentario del revisor"
    base = {"op": "FIJAR_NIVEL", "audiencia": a.get("audiencia") or "all", "resto": a.get("resto") or 0, "origen": "ficha", "ref": ref, "motivo": motivo}
    if n is not None:
        if _TODO_LO.search(t) and nombradas:                    # «todo lo del proyecto X es confidencial» → la regla va sobre el tema
            for e in nombradas[:2]:
                out["sugerencias"].append({**base, "ambito": "ENTITY", "id": e, "nivel": n, "resto": min(base["resto"], n),
                                           "_lectura": regla_txt(ix, {"ambito": "ENTITY", "id": e, "nivel": n, "audiencia": base["audiencia"]})})
        if n != a.get("nivel"):
            out["sugerencias"].append({**base, "ambito": a["ambito"], "id": a["objetivo"], "nivel": n, "resto": min(base["resto"], n),
                                       "_lectura": regla_txt(ix, {"ambito": a["ambito"], "id": a["objetivo"], "nivel": n, "audiencia": base["audiencia"]})})
    return out


def correccion_por_interpretar(ix: Indice, a: dict, fila: dict) -> dict:
    """«Sí» o «Parcialmente» a una corrección de usuarios: el equipo la confirma (o la matiza) y hay que llevarla a la KB con operaciones
    (CORREGIR_RELACION, FUSIONAR_ENTIDADES, CORREGIR_DESCRIPCION…): Claude las propone; aquí van las entidades que nombra."""
    texto = " · ".join(x for x in [a.get("comentario") or ""] if x)
    nombradas = nombradas_en(ix, " ".join([a.get("texto") or "", texto, *(c.get("texto") or "" for c in a.get("correcciones") or [])]))
    return {**fila, "comentario": texto, "sugerencias": [], "confirmada": a.get("respuesta") == "SI",
            "entidades_nombradas": [{"id": e, "nombre": ix.nombre(e), "tipo": ix.tipo(e)} for e in nombradas],
            "relaciones": [{"id": rid, "texto": ix.describir(rid, "REL")} for e in nombradas[:2] for rid in (ix.de.get(e) or [])[:8]]}


# ====================================================================== HTML de la ficha (formato sencillo: una pregunta por entidad)
# La persona responde UNA pregunta por tarjeta («¿Es correcta esta representación?»). Lo que no encaje se marca como excepción en la
# línea concreta. Al descargar, cada entidad y cada relación lleva su propia respuesta: la de la tarjeta, salvo sus excepciones.
EXC = {"ENT": {"CORRECTA": "Esta sí es correcta", "CORREGIR_NOMBRE": "El nombre no es correcto", "CORREGIR_TIPO": "El tipo no es correcto",
               "DUPLICADO": "Es la misma que otra entidad", "INCORRECTA": "No es una entidad válida", "PARCIAL": "Hay que matizarla",
               "SIN_INFORMACION": "No lo sé", "FUERA_DE_AMBITO": "No es de mi ámbito"},
       "REL": {"CORRECTA": "Esta sí es correcta", "INCORRECTA": "No es cierta", "PARCIAL": "Hay que matizarla", "OTRO_TIPO": "Es otro tipo de relación",
               "DIRECCION": "La dirección está al revés", "SIN_INFORMACION": "No lo sé", "FUERA_DE_AMBITO": "No es de mi ámbito"}}
EXC_TXT = {**EXC["ENT"], **EXC["REL"]}

CSS = r"""
:root{--ink:#17101d;--ink2:#4a4152;--muted:#6b6272;--line:#e7e1ec;--line2:#f1edf4;--bg:#faf8fb;--card:#fff;--p:#7500c0;--p-ink:#5c0097;--p-soft:#f5ecfb;
--amber:#8a5300;--amber-soft:#fff3df;--green:#17714a;--green-soft:#e8f5ee;--red:#a3241b;--red-soft:#fdecea;--ctx:#8a8292;--focus:#7500c0}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 "Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif}
.page{max-width:860px;margin:0 auto;padding:28px 20px 80px}
.marca{font:600 12px/1 "Segoe UI",system-ui,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:var(--p)}
h1{font-size:24px;line-height:1.25;margin:8px 0 6px;letter-spacing:-.01em}
.meta{font-size:13px;color:var(--muted);margin:0 0 14px}.meta b{color:var(--ink2);font-weight:600}
.intro{margin:0 0 16px;color:var(--ink2);padding-left:10px;border-left:3px solid var(--p)}.intro.b{border-left-color:var(--amber)}
.revisor{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px;margin:0 0 6px}
input[type=text],input[type=email],input[type=search],textarea,select{font:inherit;color:var(--ink);border:1px solid #cfc6d6;border-radius:8px;padding:7px 9px;background:#fff;width:100%}
textarea{min-height:56px;resize:vertical}select{width:auto;max-width:100%}
:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
.nota{font-size:12.5px;color:var(--muted);margin:0 0 16px}
.barra{position:sticky;top:0;z-index:5;background:rgba(250,248,251,.96);backdrop-filter:blur(4px);border-bottom:1px solid var(--line);margin:0 -20px 8px;padding:10px 20px;display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.barra .estado{flex:1 1 240px;font-size:13px;color:var(--ink2)}.barra input[type=search]{flex:0 1 200px;width:auto}
.btn{font:600 14px/1 "Segoe UI",system-ui,sans-serif;border:1px solid var(--p);background:var(--p);color:#fff;border-radius:8px;padding:9px 13px;cursor:pointer}
.btn.sec{background:#fff;color:var(--p-ink)}.btn:hover{filter:brightness(1.07)}
.mini{font:inherit;font-size:12.5px;border:0;background:none;color:var(--p-ink);cursor:pointer;padding:0 2px;text-decoration:underline;text-underline-offset:2px}
.msg{font-size:13px;color:var(--ink2);flex-basis:100%}.msg:empty{display:none}.msg.mal{color:var(--red)}
.conj{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin:16px 0}
.conj[hidden]{display:none}
.conj[data-r=SI]{border-color:#bfe0cd}.conj[data-r=PARCIAL]{border-color:#f0d29a}.conj[data-r=NO]{border-color:#f1bcb6}
.cab{display:flex;gap:10px;align-items:baseline;justify-content:space-between;flex-wrap:wrap}
.cab h2,.cab h3{font-size:17px;margin:0}
.bloque{margin:34px 0 0}.bloque[hidden]{display:none}.bloque>h2.sec{font-size:20px;margin:0 0 4px;padding-bottom:6px;border-bottom:2px solid var(--p)}
.bloque>h2.sec .tipo{font-size:13px;color:var(--muted);font-weight:400}.cab .tipo{font-size:12.5px;color:var(--muted);font-weight:400}
.marca-r{font-size:12px;font-weight:600;border-radius:999px;padding:2px 10px;background:var(--line2);color:var(--ink2)}
.conj[data-r=SI] .marca-r{background:var(--green-soft);color:var(--green)}.conj[data-r=PARCIAL] .marca-r{background:var(--amber-soft);color:var(--amber)}
.conj[data-r=NO] .marca-r{background:var(--red-soft);color:var(--red)}
.desc{margin:4px 0 0;font-size:13.5px;color:var(--ink2)}
.lead{font-weight:600;margin:12px 0 6px}
ul.lineas{list-style:none;margin:0 0 6px;padding:0}
.linea{padding:7px 0;border-bottom:1px solid var(--line2)}.linea:last-child{border-bottom:0}
.fila{display:flex;gap:10px;align-items:flex-start;flex-wrap:wrap}
.ico{flex:0 0 18px;width:18px;height:18px;margin-top:2px;color:var(--ink2)}
.linea[data-x] .ico{color:var(--red)}.linea[data-x=CORRECTA] .ico{color:var(--green)}
.txt{flex:1 1 260px;min-width:0}
.linea.ctx .txt{color:var(--ctx)}
.etq{font-size:11.5px;border-radius:999px;padding:1px 7px;margin-left:6px;white-space:nowrap}
.sin{color:var(--amber);background:var(--amber-soft)}.ctxe{color:var(--ctx);border:1px dashed var(--ctx)}.etq.ok{color:var(--green);background:var(--green-soft)}
.exc-tag{color:var(--red);background:var(--red-soft)}.exc-tag.ok{color:var(--green);background:var(--green-soft)}.exc-tag[hidden]{display:none}
.acc{white-space:nowrap;font-size:12.5px;color:var(--muted)}
.ev,.exc,.det,.ctx-err{margin:6px 0 2px 28px;font-size:13px;color:var(--ink2)}
.ev q,.det q{display:block;quotes:"«" "»";background:#fbf9fc;border-left:3px solid #d9c2ec;padding:4px 9px;border-radius:0 6px 6px 0;color:var(--ink);margin-bottom:3px}
.ev small,.det small{display:block;color:var(--muted);margin:0 0 5px}
.exc{padding:8px 10px;border:1px dashed #e3b9b3;border-radius:8px;background:#fffafa}
.exc .ops{display:flex;flex-wrap:wrap;gap:4px 14px;margin-bottom:6px}
.exc .ops label{display:flex;align-items:center;gap:5px;cursor:pointer}.exc .ops input{accent-color:var(--p)}
.exc .campos{display:flex;flex-wrap:wrap;gap:6px}.exc .campos input{flex:1 1 220px}
.ev[hidden],.exc[hidden],.det[hidden],.ctx-err[hidden],.exc select[hidden]{display:none}
.pregunta{border:0;padding:0;margin:14px 0 0}
.pregunta legend{font-weight:700;margin-bottom:6px;font-size:14.5px;padding:0}
.op{display:flex;align-items:center;gap:10px;padding:4px 0;font-size:15px;cursor:pointer}
.op input{width:18px;height:18px;accent-color:var(--p);margin:0}
.ops2{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--ink2);margin:2px 0 0 28px}
.ops2 label{display:flex;align-items:center;gap:6px;cursor:pointer}.ops2 input{accent-color:var(--p)}
.comentario{margin-top:10px}
.falta{display:none;color:var(--red);font-size:12.5px;margin:4px 0 0}.conj.sin-comentario .falta{display:block}
details.aporta summary,details.tambien summary{cursor:pointer;font-size:13px;color:var(--p-ink);margin-top:8px}
details.aporta textarea{margin-top:6px}
details.tambien .linea{font-size:13.5px}
.rid{font:11.5px/1.4 ui-monospace,Consolas,monospace;color:var(--muted)}
.vacio{padding:24px;text-align:center;color:var(--muted)}
.pie{margin-top:28px;font-size:12.5px;color:var(--muted);border-top:1px solid var(--line);padding-top:12px}
.afirm{border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:10px 0;background:#fff}.afirm[hidden]{display:none}
.afirm.ia{background:#fcfbfd}.etq.iaok{color:var(--green);background:var(--green-soft)}.etq.iac{color:var(--red);background:var(--red-soft)}
.grupos{display:flex;flex-wrap:wrap;gap:6px;flex-basis:100%}.gr{font:600 13.5px/1 "Segoe UI",system-ui,sans-serif;border:1px solid #cfc6d6;background:#fff;color:var(--ink2);border-radius:999px;padding:8px 13px;cursor:pointer}
.gr[aria-pressed=true]{background:var(--p);border-color:var(--p);color:#fff}.gr .n{font-weight:400;opacity:.85;margin-left:2px}.afirm.duda{border-style:dashed;border-color:#f0d29a}
.afirm[data-r=SI]{border-color:#bfe0cd;background:#fbfefc}.afirm[data-r=PARCIAL]{border-color:#f0d29a;background:#fffdf8}.afirm[data-r=NO]{border-color:#f1bcb6;background:#fffafa}
.af-t{margin:0 0 6px;font-size:15px;font-weight:600;line-height:1.45}.af-n{color:var(--muted);margin-right:4px}
.af-ops{display:flex;flex-wrap:wrap;gap:0 18px;margin:0 0 6px}.af-ops .op{font-size:14px}.af-ops .op.sec{font-size:13px;color:var(--ink2)}
.afirm textarea{min-height:44px}.afirm.sin-comentario .falta{display:block}.etq.cubre{color:var(--p-ink);background:var(--p-soft)}
details.debajo summary{cursor:pointer;font-size:13px;color:var(--p-ink);margin-top:10px}details.debajo .linea{font-size:13.5px}
@media (max-width:640px){.page{padding:18px 16px 60px}.barra{position:static;margin:0 -16px 8px;padding:10px 16px}h1{font-size:21px}.conj{padding:14px}.ev,.exc,.det,.ctx-err,.ops2{margin-left:0}}
@media print{.barra,.mini,details.aporta{display:none}.conj{break-inside:avoid}body{background:#fff}}
"""

SCRIPT = r"""
(function(){
'use strict';
var D=JSON.parse(document.getElementById('kx-datos').textContent),CLAVE='kortex-ficha-'+D.ficha_id;
var est={revisor:{nombre:'',correo:'',ambito:''},c:{},x:{},ctx:{},a:{}};
D.tarjetas.forEach(function(t){est.c[t]={respuesta:'',comentario:'',aportacion:'',en:''};});
D.items.forEach(function(i){est.x[i.objeto]={respuesta:'',nota:'',tipo:''};});
var CL={};D.items.forEach(function(i){CL[i.objeto]=i.clase;});
var DUD={};(D.dudosas||[]).forEach(function(o){DUD[o]=1;});
var AF=D.afirmaciones||[],AFT={},AFI={};AF.forEach(function(a){est.a[a.id]={respuesta:'',comentario:''};AFI[a.id]=a;(AFT[a.tarjeta]=AFT[a.tarjeta]||[]).push(a);});
function faltaDud(i){if(AFT[i.tarjeta])return false;var c=est.c[i.tarjeta].respuesta;return !!DUD[i.objeto]&&!est.x[i.objeto].respuesta&&(!c||c==='SI');}
function sinComA(a){var e=est.a[a.id];if(!(e.respuesta==='PARCIAL'||e.respuesta==='NO')||e.comentario.trim())return false;
  return !a.cubre.some(function(o){return est.x[o]&&!!est.x[o].respuesta;});}
function respondida(id){return AFT[id]?AFT[id].every(function(a){return !!est.a[a.id].respuesta;}):!!est.c[id].respuesta;}
function resumenAf(xs){var r=xs.map(function(a){return est.a[a.id].respuesta;}),n=r.filter(function(v){return v;}).length;
  var k=r.indexOf('NO')>=0?'NO':(r.indexOf('PARCIAL')>=0?'PARCIAL':(n===r.length&&r.every(function(v){return v==='SI';})?'SI':''));
  return {r:k,t:!n?'Sin responder':(n<r.length?n+' de '+r.length+' respondidas':(k?D.respuestas_tarjeta_txt[k]:'Respondida'))};}
function $(s,c){return (c||document).querySelector(s);}
function $$(s,c){return Array.prototype.slice.call((c||document).querySelectorAll(s));}
function guardar(){try{localStorage.setItem(CLAVE,JSON.stringify(est));}catch(e){}}
function mezclar(o){if(!o)return 0;var n=0;
  if(o.revisor)['nombre','correo','ambito'].forEach(function(k){est.revisor[k]=String(o.revisor[k]||'');});
  Object.keys(o.c||{}).forEach(function(k){var v=o.c[k];if(est.c[k]&&v&&D.respuestas_tarjeta.indexOf(v.respuesta)>=0){
    est.c[k]={respuesta:v.respuesta,comentario:String(v.comentario||''),aportacion:String(v.aportacion||''),en:String(v.en||'')};if(v.respuesta)n++;}});
  Object.keys(o.x||{}).forEach(function(k){var v=o.x[k];if(est.x[k]&&v&&(v.respuesta===''||D.excepciones[CL[k]].indexOf(v.respuesta)>=0))
    est.x[k]={respuesta:v.respuesta,nota:String(v.nota||''),tipo:String(v.tipo||'')};});
  Object.keys(o.ctx||{}).forEach(function(k){if(D.contexto.indexOf(k)>=0)est.ctx[k]=String(o.ctx[k]||'');});
  Object.keys(o.a||{}).forEach(function(k){var v=o.a[k];if(est.a[k]&&v&&D.respuestas_tarjeta.indexOf(v.respuesta)>=0){
    est.a[k]={respuesta:v.respuesta,comentario:String(v.comentario||'')};if(v.respuesta)n++;}});
  return n;}
try{var t0=localStorage.getItem(CLAVE);if(t0)mezclar(JSON.parse(t0));}catch(e){}
var CON_NOTA={INCORRECTA:1,PARCIAL:1,CORREGIR_NOMBRE:1,DUPLICADO:1},CON_TIPO={CORREGIR_TIPO:1,OTRO_TIPO:1};
function faltaX(id){var x=est.x[id];return (CON_NOTA[x.respuesta]&&!x.nota.trim())||(CON_TIPO[x.respuesta]&&!x.tipo);}
function sinComentario(c){var e=est.c[c.getAttribute('data-sec')];return (e.respuesta==='PARCIAL'||e.respuesta==='NO')&&!e.comentario.trim()&&!$$('.linea[data-x]',c).length;}
function pintar(){
  ['nombre','correo','ambito'].forEach(function(k){var t=$('#rv-'+k);if(t.value!==est.revisor[k])t.value=est.revisor[k];});
  var hechas=0,cuenta={},nx=0,nd=0;D.respuestas_tarjeta.forEach(function(k){cuenta[k]=0;});
  var ha=0;
  $$('.conj').forEach(function(c){var id=c.getAttribute('data-sec'),e=est.c[id],af=!!AFT[id];c.setAttribute('data-r',e.respuesta);
    $$('input[name="c-'+id+'"]',c).forEach(function(r){r.checked=(r.value===e.respuesta);});
    var ta=$('[data-c=comentario]',c);if(ta&&ta.value!==e.comentario)ta.value=e.comentario;
    var ap=$('[data-c=aportacion]',c);if(ap.value!==e.aportacion)ap.value=e.aportacion;if(e.aportacion)$('details.aporta',c).open=true;
    $$('.linea[data-obj]',c).forEach(function(l){var id2=l.getAttribute('data-obj'),x=est.x[id2];
      if(x.respuesta){l.setAttribute('data-x',x.respuesta);nx++;}else l.removeAttribute('data-x');
      var fd=!af&&!!DUD[id2]&&!x.respuesta&&e.respuesta==='SI';if(!af&&DUD[id2]&&!x.respuesta&&(!e.respuesta||e.respuesta==='SI'))nd++;
      var tag=$('.exc-tag',l);tag.hidden=!x.respuesta&&!fd;tag.textContent=x.respuesta?D.excepciones_txt[x.respuesta]:(fd?'Falta tu respuesta':'');tag.classList.toggle('ok',x.respuesta==='CORRECTA');
      $$('input[type=radio]',l).forEach(function(r){r.checked=(r.value===x.respuesta);});
      var nt=$('[data-x=nota]',l);if(nt.value!==x.nota)nt.value=x.nota;var sl=$('select[data-x=tipo]',l);if(sl){sl.value=x.tipo;sl.hidden=!CON_TIPO[x.respuesta];}});
    if(af){$$('.afirm',c).forEach(function(f){var aid=f.getAttribute('data-af'),ea=est.a[aid];f.setAttribute('data-r',ea.respuesta);
        $$('input[name="a-'+aid+'"]',f).forEach(function(r){r.checked=(r.value===ea.respuesta);});
        var tx=$('[data-a=comentario]',f);if(tx.value!==ea.comentario)tx.value=ea.comentario;f.classList.toggle('sin-comentario',sinComA(AFI[aid]));
        if(ea.respuesta){ha++;cuenta[ea.respuesta]++;}});
      var ra=resumenAf(AFT[id]);c.setAttribute('data-r',ra.r);$('.marca-r',c).textContent=ra.t;if(respondida(id))hechas++;return;}
    $('.marca-r',c).textContent=D.respuestas_tarjeta_txt[e.respuesta];
    c.classList.toggle('sin-comentario',sinComentario(c));if(e.respuesta)hechas++;cuenta[e.respuesta]++;});
  $$('[data-ctx]').forEach(function(el){var v=est.ctx[el.getAttribute('data-ctx')]||'',t=$('textarea',el);if(t.value!==v)t.value=v;if(v)$('.ctx-err',el).hidden=false;});
  $('#estado').textContent=(AF.length?ha+' de '+AF.length+' afirmaciones respondidas':hechas+' de '+D.tarjetas.length+' respondidas')+' · Sí '+cuenta.SI+' · Parcialmente '+cuenta.PARCIAL+' · No '+cuenta.NO
    +' · Sin valorar '+(cuenta.SIN_INFORMACION+cuenta.FUERA_DE_AMBITO)+(nx?' · '+nx+' excepciones':'')+(nd?' · '+nd+' líneas con dudas sin responder':'');
  filtrar();}
var G='';
function filtrar(){var f=$('#f-ver').value,q=$('#f-q').value.toLowerCase().trim(),vis=0;
  $$('.conj').forEach(function(c){var r=respondida(c.getAttribute('data-sec'));var ok=(!f||(f==='pend'&&!r)||(f==='hechos'&&!!r))&&(!q||c.textContent.toLowerCase().indexOf(q)>=0);
    var fs=$$('.afirm',c),g=0;fs.forEach(function(x){x.hidden=!!G&&x.getAttribute('data-g')!==G;if(!x.hidden)g++;});if(G&&fs.length&&!g)ok=false;
    c.hidden=!ok;if(ok)vis++;});
  $$('.bloque').forEach(function(b){b.hidden=!$$('.conj',b).some(function(c){return !c.hidden;});});
  $('#f-vacio').hidden=vis>0;}
document.addEventListener('click',function(ev){var b=ev.target.closest&&ev.target.closest('.gr[data-g]');if(!b)return;G=b.getAttribute('data-g');
  $$('.gr[data-g]').forEach(function(x){x.setAttribute('aria-pressed',String(x===b));});filtrar();});
document.addEventListener('change',function(ev){var t=ev.target;
  if(t.id==='f-ver'){filtrar();return;}
  if(t.name&&t.name.indexOf('c-')===0&&t.type==='radio'){var e=est.c[t.name.slice(2)];e.respuesta=t.value;e.en=new Date().toISOString();}
  else if(t.name&&t.name.indexOf('x-')===0&&t.type==='radio'){est.x[t.name.slice(2)].respuesta=t.value;}
  else if(t.name&&t.name.indexOf('a-')===0&&t.type==='radio'){est.a[t.name.slice(2)].respuesta=t.value;}
  else if(t.getAttribute('data-x')==='tipo'){est.x[t.closest('.linea').getAttribute('data-obj')].tipo=t.value;}
  else return;
  guardar();pintar();});
document.addEventListener('input',function(ev){var t=ev.target;
  if(t.id==='f-q'){filtrar();return;}
  if(t.id&&t.id.indexOf('rv-')===0){est.revisor[t.id.slice(3)]=t.value;guardar();return;}
  var cx=t.closest&&t.closest('[data-ctx]');if(cx&&t.tagName==='TEXTAREA'){est.ctx[cx.getAttribute('data-ctx')]=t.value;guardar();return;}
  var l=t.closest&&t.closest('.linea[data-obj]');if(l&&t.getAttribute('data-x')==='nota'){est.x[l.getAttribute('data-obj')].nota=t.value;guardar();return;}
  var fa=t.closest&&t.closest('.afirm');if(fa&&t.getAttribute('data-a')==='comentario'){var aid=fa.getAttribute('data-af');est.a[aid].comentario=t.value;guardar();
    fa.classList.toggle('sin-comentario',sinComA(AFI[aid]));return;}
  var c=t.closest&&t.closest('.conj');if(c&&t.getAttribute('data-c')){est.c[c.getAttribute('data-sec')][t.getAttribute('data-c')]=t.value;guardar();c.classList.toggle('sin-comentario',sinComentario(c));}});
document.addEventListener('click',function(ev){var b=ev.target.closest&&ev.target.closest('[data-abre]');if(!b)return;
  var p=$('.'+b.getAttribute('data-abre'),b.closest('.linea,.conj'));if(p){p.hidden=!p.hidden;b.setAttribute('aria-expanded',String(!p.hidden));}});
var DE={SI:'CORRECTA',PARCIAL:'PARCIAL',NO:'INCORRECTA',SIN_INFORMACION:'SIN_INFORMACION',FUERA_DE_AMBITO:'FUERA_DE_AMBITO','':'SIN_REVISAR'};
function salida(){var ents=[],rels=[];
  D.items.forEach(function(i){var c=est.c[i.tarjeta],x=est.x[i.objeto];
    var r={firma:i.firma,respuesta:'SIN_REVISAR',via:'grupo',en:c.en,nombre_nuevo:'',tipo_nuevo:'',duplicado_de:'',motivo:'',correccion:'',observaciones:'',aportacion:''};
    if(x.respuesta){r.respuesta=x.respuesta;r.via='individual';
      if(x.respuesta==='CORREGIR_NOMBRE')r.nombre_nuevo=x.nota;else if(x.respuesta==='DUPLICADO')r.duplicado_de=x.nota;
      else if(CON_TIPO[x.respuesta]){r.tipo_nuevo=x.tipo;r.motivo=x.nota;}else if(x.respuesta==='INCORRECTA'||x.respuesta==='PARCIAL'||x.respuesta==='DIRECCION')r.motivo=x.nota;else r.observaciones=x.nota;}
    else if(AFT[i.tarjeta]){r.via='afirmacion';}
    else{r.respuesta=DE[c.respuesta];if(c.respuesta==='PARCIAL'||c.respuesta==='NO')r.motivo=c.comentario;else r.observaciones=c.comentario;if(!c.respuesta)r.via='individual';
      if(c.respuesta==='SI'&&DUD[i.objeto]){r.respuesta='SIN_REVISAR';r.via='individual';r.observaciones='';}}
    if(i.clase==='ENT'){r.entidad_id=i.objeto;ents.push(r);}else{r.relacion_id=i.objeto;rels.push(r);}});
  var o={formato:D.formato_respuestas,ficha_id:D.ficha_id,modo:D.modo,huella:D.huella,sello:D.sello,seleccion:D.seleccion||'',campana:D.campana,exportado_en:new Date().toISOString(),
    revisor:{nombre:est.revisor.nombre,correo:est.revisor.correo,ambito:est.revisor.ambito},entidades:ents,relaciones:rels,
    conjuntos:D.tarjetas.map(function(t){var c=est.c[t];return {seccion:t,respuesta:c.respuesta,comentario:c.comentario,aportacion:c.aportacion};}),
    contexto:Object.keys(est.ctx).filter(function(k){return est.ctx[k].trim();}).map(function(k){return {objeto:k,texto:est.ctx[k]};}),estado_ficha:est};
  if(AF.length)o.afirmaciones=AF.map(function(a){var e=est.a[a.id];return {id:a.id,respuesta:e.respuesta,comentario:e.comentario};});
  return o;}
$('#b-export').addEventListener('click',function(){var o=salida(),m=$('#msg'),av=[];
  if(!o.revisor.nombre.trim()&&!o.revisor.correo.trim())av.push('no has indicado tu nombre ni tu correo');
  var sc=$$('.conj').filter(sinComentario).length;if(sc)av.push(sc+' con «Parcialmente» o «No» no dicen qué cambiar');
  var fx=Object.keys(est.x).filter(faltaX).length;if(fx)av.push(fx+' excepciones necesitan un dato (qué cambiar o el tipo correcto)');
  var fdu=D.items.filter(faltaDud).length;if(fdu)av.push(fdu+' líneas con dudas no tienen respuesta (el «Sí» de la tarjeta no las aprueba)');
  var fa0=AF.filter(function(a){return !est.a[a.id].respuesta;}).length;if(fa0)av.push(fa0+' afirmaciones sin responder');
  var fa1=AF.filter(sinComA).length;if(fa1)av.push(fa1+' afirmaciones con «Parcialmente» o «No» no dicen cómo es');
  var b=new Blob([JSON.stringify(o,null,1)],{type:'application/json'}),a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='respuestas_'+D.ficha_id+'.json';
  document.body.appendChild(a);a.click();setTimeout(function(){URL.revokeObjectURL(a.href);a.remove();},1000);
  m.className='msg'+(av.length?' mal':'');m.textContent='Descargado respuestas_'+D.ficha_id+'.json'+(av.length?'. Atención: '+av.join('; ')+'.':'. Envíalo al equipo Kortex.');});
$('#b-cargar').addEventListener('click',function(){$('#f-cargar').click();});
$('#f-cargar').addEventListener('change',function(){var f=this.files&&this.files[0],m=$('#msg');if(!f)return;var rd=new FileReader();
  rd.onload=function(){try{var o=JSON.parse(rd.result);if(o.ficha_id!==D.ficha_id){m.className='msg mal';m.textContent='Ese fichero es de otra ficha ('+o.ficha_id+').';return;}
    var n=mezclar(o.estado_ficha);guardar();pintar();m.className='msg';m.textContent='Cargadas '+n+' respuestas de '+f.name+'.';}catch(e){m.className='msg mal';m.textContent='No se ha podido leer el fichero.';}};
  rd.readAsText(f);this.value='';});
pintar();window.kortexFicha={estado:est,salida:salida};
})();
"""

SCRIPT_FUNCIONAL = FF.script_funcional(SCRIPT)             # 02/12/2026: lo mismo con los textos del equipo funcional (la técnica no cambia)
CSS_FUNCIONAL = CSS + FF.EXTRA_CSS

ICO = ('<svg class="ico" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="8.2" fill="none" stroke="currentColor" stroke-width="1.5"/>'
       '<path d="M6.3 10.2l2.4 2.4 5-5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>')
ICO_B = ('<svg class="ico" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="8.2" fill="none" stroke="currentColor" stroke-width="1.5" '
         'stroke-dasharray="2.6 2.2"/><circle cx="10" cy="10" r="1.6" fill="currentColor"/></svg>')


def _sin(i):
    return "" if i.get("confianza") == "PENDIENTE_VALIDAR" else f'<span class="etq sin">{esc(i["confianza_txt"].lower())}</span>'


def _estado(i, revisable):
    """24/11/2026: en lo que se pregunta, el estado siempre a la vista: «cumple todos los controles» o qué le falta. El contexto, como antes."""
    if not revisable:
        return _sin(i)
    if i["confianza"] in CONTROLADOS:
        return f'<span class="etq ok">{esc(CONTROLADOS[i["confianza"]])}</span>'
    return f'<span class="etq sin">{esc(i["confianza_txt"].lower())}</span>'


def _exc(obj, clase, tipos):
    oid = esc(obj)
    ops = "".join(f'<label><input type="radio" name="x-{oid}" value="{k}">{esc(t)}</label>' for k, t in EXC[clase].items())
    ops += f'<label><input type="radio" name="x-{oid}" value="">Quitar excepción</label>'
    sel = "".join(f'<option value="{esc(k)}">{esc(v)}</option>' for k, v in tipos)
    return (f'<div class="exc" hidden><div class="ops">{ops}</div><div class="campos"><select data-x="tipo" hidden aria-label="Tipo correcto">'
            f'<option value="">— tipo correcto —</option>{sel}</select><input type="text" data-x="nota" maxlength="{MAX_TEXTO}" '
            'placeholder="Qué cambiarías (el nombre correcto, con qué entidad es la misma, qué no es cierto…)" aria-label="Qué cambiarías"></div></div>')


def _acciones(obj, revisable, con_dudas=False):
    return ('<span class="acc"><button type="button" class="mini" data-abre="ev" aria-expanded="false">Evidencia</button>'
            + (f' · <button type="button" class="mini" data-abre="exc" aria-expanded="false">{"Responder esta línea" if con_dudas else "Señalar excepción"}</button>'
               if revisable
               else ' · <button type="button" class="mini" data-abre="ctx-err" aria-expanded="false">Señalar un error</button>') + "</span>")


def _ctx_err(obj):
    return (f'<div class="ctx-err" hidden><textarea maxlength="{MAX_TEXTO}" placeholder="Qué está mal (no cambia nada por sí solo: el equipo Kortex lo revisará)" '
            f'aria-label="Error en {esc(obj)}"></textarea></div>')


def _cubre(cubre) -> str:
    """24/11/2026: en una tarjeta con afirmaciones, qué afirmación confirma o corrige esta línea."""
    return f'<span class="etq cubre">{esc(cubre)}</span>' if cubre else ""


def _linea_ent(e, revisable, modo, m, cubre=None):
    oid = esc(e["objeto"])
    txt = f'«{esc(e["nombre"])}» se identifica como {esc(e["tipo"].lower())}.'
    det = ("".join(f'<q>{esc(x["cita"])}</q><small>{esc(" · ".join(y for y in (x["doc"], x["ubicacion"]) if y))}</small>' for x in e["menciones"][:3])
           or "<small>Sin cita literal</small>")
    extra = " · ".join(x for x in [f"También llamado: {', '.join(e['alias'])}" if e["alias"] else "",
                                   f"Posible duplicado de: {', '.join(d['nombre'] for d in e['duplicados'])}" if e["duplicados"] else "",
                                   f"Documentos: {', '.join(e['documentos'][:4])}" + (f" (+{len(e['documentos']) - 4})" if len(e["documentos"]) > 4 else ""),
                                   e["confianza_txt"] + (f" ({'; '.join(e['por_que_no'])})" if e["por_que_no"] else ""), e["revision"]] if x)
    ico = ICO if e.get("confianza") == "PENDIENTE_VALIDAR" else ICO_B
    attrs = f'data-obj="{oid}"' if revisable else f'data-ctx="{oid}"'
    etq = "" if revisable else '<span class="etq ctxe">contexto</span>'
    return (f'<li class="linea{"" if revisable else " ctx"}" {attrs}><div class="fila">{ico}<span class="txt">{txt}{_estado(e, revisable)}{etq}{_cubre(cubre)}'
            '<span class="etq exc-tag" hidden></span></span>'
            f'{_acciones(e["objeto"], revisable, e.get("dudosa") and cubre is None)}</div><div class="ev" hidden>{det}<small>{esc(extra)}</small><small class="rid">{oid}</small></div>'
            + (_exc(e["objeto"], "ENT", m["tipos"]) if revisable else _ctx_err(e["objeto"])) + "</li>")


def _linea_rel(i, eid, revisable, m, nota="", cubre=None):
    oid = esc(i["objeto"])
    det = "".join((f'<q>{esc(e["cita"])}</q>' if e["cita"] else "") + f'<small>{esc(" · ".join(x for x in (e["doc"], e["ubicacion"]) if x) or "Documento sin identificar")}</small>'
                  for e in i["evidencias"][:3]) or "<small>Sin cita literal</small>"
    extra = " · ".join(x for x in [i["confianza_txt"] + (f" ({'; '.join(i['por_que_no'])})" if i["por_que_no"] else ""), i["revision"],
                                   f"Procedencia: {i['procedencia']}"] if x)
    ico = ICO if i.get("confianza") == "PENDIENTE_VALIDAR" else ICO_B
    ref = nota.startswith("se revisa")
    attrs = f'data-obj="{oid}"' if revisable else (f'data-ref="{oid}"' if ref else f'data-ctx="{oid}"')
    return (f'<li class="linea{"" if revisable else " ctx"}" {attrs}><div class="fila">{ico}<span class="txt">{esc(i["linea"])}{_estado(i, revisable)}'
            + (f' <span class="etq ctxe">{esc(nota)}</span>' if nota else "") + _cubre(cubre) + '<span class="etq exc-tag" hidden></span></span>'
            + (_acciones(i["objeto"], revisable, revisable and i.get("dudosa") and cubre is None) if revisable or not nota.startswith("se revisa") else "")
            + f'</div><div class="ev" hidden>{det}<small>{esc(extra)}</small><small class="rid">{oid}</small></div>'
            + (_exc(i["objeto"], "REL", m["tipos_rel"]) if revisable else ("" if nota.startswith("se revisa") else _ctx_err(i["objeto"]))) + "</li>")


AF_OPCIONES = (("SI", "Sí"), ("PARCIAL", "Parcialmente"), ("NO", "No"), ("SIN_INFORMACION", "No lo sé"))


def _afirmacion(a, n, func=False):
    """24/11/2026: una afirmación es la pregunta: «¿Es correcto?» con su comentario para decir cómo es."""
    aid = esc(a["id"])
    ops = "".join(f'<label class="op"><input type="radio" name="a-{aid}" value="{k}">{esc(x)}</label>' for k, x in AF_OPCIONES)
    rv = a.get("revision") if not a.get("clase") else None
    comp = bool(func and a.get("clase") == "comparticion")    # 02/12/2026: la compartición se ve como una pregunta aparte, con su propia respuesta
    return (f'<div class="afirm{" duda" if a["tipo"] == "duda" and rv != "corrige_kortex" else ""}{" ia" if rv else ""}{" comp" if comp else ""}" data-af="{aid}" data-r="" '
            f'data-g="{"ia" if rv else "rev"}" role="group" aria-labelledby="t-{aid}">'
            f'<p class="af-t" id="t-{aid}"><span class="af-n">{n}.</span>{esc(a["texto"])}'
            + (f' <span class="etq {"iac" if rv == "corrige_kortex" else "iaok"}">{esc(REVISION_IA[rv])}</span>' if rv else "")
            + (f' <span class="etq sin">{FF.ETQ_DUDA if func else "Kortex no está seguro"}</span>' if a["tipo"] == "duda" and not rv else "")
            + (f' <span class="etq cubre">{FF.ETQ_COMPARTIR}</span>' if comp else "") + '</p>'
            + (f'<p class="nota">{FF.NOTA_COMPARTIR}</p>' if comp else "")
            + f'<div class="af-ops">{ops}<label class="op sec"><input type="radio" name="a-{aid}" value="FUERA_DE_AMBITO">No es de mi ámbito</label></div>'
            f'<textarea data-a="comentario" maxlength="{MAX_TEXTO}" placeholder="Si no es así, cuéntanos cómo es, con tus palabras" '
            f'aria-label="Comentario a la {"pregunta" if func else "afirmación"} {n}"></textarea><p class="falta">Cuéntanos qué no es correcto o cómo es en realidad.</p></div>')


def _tarjeta_af(t, m):
    """24/11/2026: tarjeta con afirmaciones: las afirmaciones son las preguntas; las líneas técnicas, en «Qué se valida por debajo»."""
    eid, e, afs = t["id"], t["ent"], t["afirmaciones"]
    sid = esc(eid)
    de = {}
    for n, a in enumerate(afs, 1):
        for o in a["cubre"] if not a.get("clase") else ():    # 24/11/2026: las de compartición y corrección no cubren líneas de la KB
            de.setdefault(o, []).append(n)
    func = bool(m.get("funcional"))
    pal = ("pregunta ", "preguntas ") if func else ("afirmación ", "afirmaciones ")
    tag = lambda o: ((pal[0] if len(de[o]) == 1 else pal[1]) + _y(de[o])) if de.get(o) else ""  # noqa: E731
    lineas = ([_linea_ent(e, t["revision"], m["modo"], m, cubre=tag(eid) if t["revision"] else None)] if e else [])
    lineas += [_linea_rel(i, eid, True, m, cubre=tag(i["objeto"])) for i in t["rels"]]
    tambien = [_linea_rel(i, eid, False, m, nota=f"se revisa en {i['en_tarjeta_nombre']}") for i in t["ref"]]
    tambien += [_linea_rel(i, eid, False, m, nota="contexto") for i in t["ctx"]]
    desc = (e or {}).get("descripciones") or []
    n_rev = int(bool(e and t["revision"])) + len(t["rels"])
    h = "h3" if m.get("secciones") else "h2"
    if func:                                                    # 02/12/2026: lo técnico, plegado y rotulado; nada de tipos ni de «entidades»
        det = (f'<details class="debajo tecnico"><summary>{FF.DETALLE}</summary><p class="desc">{FF.DETALLE_NOTA}</p>'
               f'<ul class="lineas">{"".join(lineas)}</ul>'
               + (f'<details class="tambien"><summary>{FF.CONTEXTO}</summary><ul class="lineas">{"".join(tambien)}</ul></details>' if tambien else "")
               + '</details>') if lineas or tambien else ""
        return (f'<section class="conj" id="e-{sid}" data-sec="{sid}" data-r="" aria-labelledby="h-{sid}"><div class="cab"><{h} id="h-{sid}">{esc(t["nombre"])}'
                f'</{h}><span class="marca-r">Sin responder</span></div>'
                + (f'<p class="desc">{esc(desc[0]["texto"])}</p>' if desc else "")
                + f'<p class="lead">{FF.LEAD}</p>' + "".join(_afirmacion(a, n, True) for n, a in enumerate(afs, 1)) + det
                + f'<details class="aporta"><summary>{FF.APORTA}</summary><textarea data-c="aportacion" maxlength="{MAX_TEXTO}" '
                f'placeholder="{FF.APORTA_PH}" aria-label="Aportación"></textarea></details></section>')
    return (f'<section class="conj" id="e-{sid}" data-sec="{sid}" data-r="" aria-labelledby="h-{sid}"><div class="cab"><{h} id="h-{sid}">{esc(t["nombre"])}'
            f' <span class="tipo">· {esc(t["tipo"])}</span></{h}><span class="marca-r">Sin responder</span></div>'
            + (f'<p class="desc">{esc(desc[0]["texto"])}</p>' if desc else "")
            + '<p class="lead">Kortex entiende lo siguiente. ¿Es correcto?</p>' + "".join(_afirmacion(a, n) for n, a in enumerate(afs, 1))
            + (f'<details class="debajo"><summary>Qué se valida por debajo ({_pl(n_rev, "línea", "líneas")})</summary><p class="desc">Tus respuestas confirman o '
               'corrigen estas líneas de la KB (cada una dice a qué afirmación corresponde). Si una línea concreta no es correcta, señálala aquí: '
               f'manda sobre la afirmación.</p><ul class="lineas">{"".join(lineas)}</ul></details>' if lineas else "")
            + (f'<details class="tambien"><summary>Ver también {_pl(len(tambien), "relación", "relaciones")} (contexto: no se responde aquí)</summary><ul class="lineas">{"".join(tambien)}</ul></details>' if tambien else "")
            + f'<details class="aporta"><summary>Añadir conocimiento que no está en los documentos</summary><textarea data-c="aportacion" maxlength="{MAX_TEXTO}" '
            'placeholder="Se registra como aportación tuya, no como evidencia documental" aria-label="Aportación"></textarea></details></section>')


def _tarjeta(t, m):
    if t.get("afirmaciones"):
        return _tarjeta_af(t, m)
    eid, e, A = t["id"], t["ent"], m["modo"] != "OTROS_ESTADOS"
    sid = esc(eid)
    lineas = []
    if e:
        lineas.append(_linea_ent(e, t["revision"], m["modo"], m))
    lineas += [_linea_rel(i, eid, True, m) for i in t["rels"]]
    tambien = [_linea_rel(i, eid, False, m, nota=f"se revisa en {i['en_tarjeta_nombre']}") for i in t["ref"]]
    tambien += [_linea_rel(i, eid, False, m, nota="contexto") for i in t["ctx"]]
    lead = "Kortex ha identificado lo siguiente:"
    principales = [("SI", "Sí, es correcta"), ("PARCIAL", "Parcialmente, hay que corregir algo"), ("NO", "No es correcta")]
    desc = (e or {}).get("descripciones") or []
    nd = int(bool(e and t["revision"] and e.get("dudosa"))) + sum(1 for i in t["rels"] if i.get("dudosa"))
    dudas = ("" if not nd else f'<p class="desc">{"Una línea tiene dudas: respóndela" if nd == 1 else f"{num(nd)} líneas tienen dudas: respóndelas"} con '
             '«Responder esta línea». El «Sí» de la tarjeta solo aprueba lo que cumple todos los controles.</p>')
    h = "h3" if m.get("secciones") else "h2"
    return (f'<section class="conj" id="e-{sid}" data-sec="{sid}" data-r="" aria-labelledby="h-{sid}"><div class="cab"><{h} id="h-{sid}">Validación funcional · {esc(t["nombre"])}'
            f' <span class="tipo">· {esc(t["tipo"])}</span></{h}><span class="marca-r">Sin responder</span></div>'
            + (f'<p class="desc">{esc(desc[0]["texto"])}</p>' if desc else "")
            + f'<p class="lead">{lead}</p><ul class="lineas">{"".join(lineas)}</ul>'
            + (f'<details class="tambien"><summary>Ver también {_pl(len(tambien), "relación", "relaciones")} (contexto: no se responde aquí)</summary><ul class="lineas">{"".join(tambien)}</ul></details>' if tambien else "")
            + dudas + '<fieldset class="pregunta"><legend>¿Es correcta esta representación?</legend>'
            + "".join(f'<label class="op"><input type="radio" name="c-{sid}" value="{k}">{esc(x)}</label>' for k, x in principales)
            + f'<div class="ops2"><label><input type="radio" name="c-{sid}" value="SIN_INFORMACION">No tengo información suficiente</label>'
            f'<label><input type="radio" name="c-{sid}" value="FUERA_DE_AMBITO">No es de mi ámbito</label></div></fieldset>'
            f'<div class="comentario"><textarea data-c="comentario" maxlength="{MAX_TEXTO}" placeholder="Indica qué relación cambiarías o qué falta…" '
            'aria-label="Comentario"></textarea><p class="falta">Cuéntanos qué hay que corregir, o señala la excepción en la línea concreta.</p></div>'
            f'<details class="aporta"><summary>Añadir conocimiento que no está en los documentos</summary><textarea data-c="aportacion" maxlength="{MAX_TEXTO}" '
            'placeholder="Se registra como aportación tuya, no como evidencia documental" aria-label="Aportación"></textarea></details></section>')


def _grupos(m) -> tuple[str, str]:
    """25/11/2026: con revisión automática, botones para ver primero lo que la IA ya ha comprobado (solo confirmar) y luego lo demás."""
    afs = m.get("afirmaciones") or []
    ia = sum(1 for a in afs if a.get("revision") and not a.get("clase"))
    if not ia:
        return "", ""
    bot = lambda g, t, n, on=False: (f'<button type="button" class="gr" data-g="{g}" aria-pressed="{"true" if on else "false"}">{esc(t)} '  # noqa: E731
                                     f'<span class="n">{num(n)}</span></button>')
    return (('<div class="grupos" role="group" aria-label="Qué ver">' + bot("", "Todo", len(afs), True)
             + bot("ia", "Revisado por la IA: solo confirmar", ia) + bot("rev", "Para revisar y corregir", len(afs) - ia) + '</div>'),
            '<p class="nota">«Revisado por la IA»: la IA lo ha comprobado y solo necesita tu confirmación. «La IA propone corregirlo»: '
            'di si estás de acuerdo con la corrección. «Para revisar y corregir»: lo que la IA no puede comprobar sola; necesita tu respuesta.</p>')


def _cuerpo(m) -> str:
    """Las tarjetas; 25/11/2026: con secciones (ficha única), agrupadas bajo un título por ámbito y tema."""
    if not m.get("secciones"):
        return "".join(_tarjeta(t, m) for t in m["tarjetas"])
    por_id = {t["id"]: t for t in m["tarjetas"]}
    out = []
    func = bool(m.get("funcional"))
    for k, sc in enumerate(m["secciones"], 1):
        tjs = [por_id[i] for i in sc["tarjetas"] if i in por_id]
        tit = FF.titulo_funcional(sc["titulo"]) if func else sc["titulo"]
        cuenta = (_pl(sum(len(t.get("afirmaciones") or []) for t in tjs), "pregunta", "preguntas") if func else _pl(len(tjs), "entidad", "entidades"))
        out.append(f'<section class="bloque" id="s-{k}" aria-labelledby="hs-{k}"><h2 class="sec" id="hs-{k}">{esc(tit)}'
                   f' <span class="tipo">· {cuenta}</span></h2>' + "".join(_tarjeta(t, m) for t in tjs) + "</section>")
    return "".join(out)


def html(m) -> str:
    modo = m["modo"]
    datos = {"formato_respuestas": FORMATO_RESPUESTAS, "ficha_id": m["ficha_id"], "modo": modo, "huella": m["huella"], "sello": m["sello"], "campana": m["campana"],
             "respuestas_tarjeta": list(RESPUESTAS_CONJUNTO), "respuestas_tarjeta_txt": {**RESPUESTAS_CONJUNTO, "SI": "Sí, es correcta", "PARCIAL": "Parcialmente",
                                                                                        "NO": "No es correcta"},
             "excepciones": {k: list(v) for k, v in EXC.items()}, "excepciones_txt": EXC_TXT, "contexto": m["contexto"],
             "tarjetas": [t["id"] for t in m["tarjetas"]],
             "items": [{"objeto": i["objeto"], "clase": i["clase"], "firma": i["firma"], "tarjeta": i["tarjeta"]} for i in m["items"]],
             "dudosas": [i["objeto"] for i in m["items"] if i.get("dudosa")], "seleccion": m.get("seleccion_huella") or ""}   # 24/11/2026
    if m.get("afirmaciones"):                                   # 24/11/2026: los textos van en el HTML; aquí, qué cubre cada una
        # (las de compartición y corrección no cubren líneas: para quien responde son una afirmación más, sin nada que las distinga)
        datos["afirmaciones"] = [{"id": a["id"], "tarjeta": a["tarjeta"], "cubre": [] if a.get("clase") else a["cubre"], "tipo": a["tipo"]} for a in m["afirmaciones"]]
    datos_js = json.dumps(datos, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!--")
    ne, nr = sum(1 for i in m["items"] if i["clase"] == "ENT"), sum(1 for i in m["items"] if i["clase"] == "REL")
    hay_dudas = any(i.get("dudosa") for i in m["items"])
    if modo == "PENDIENTE_VALIDAR":
        intro = ('<p class="intro">Kortex ha interpretado estas entidades y relaciones y cumplen todos los controles automáticos, pero están '
                 '<b>pendientes de validar</b>: nadie las ha confirmado todavía. Responde una pregunta por entidad; si una línea concreta no es '
                 'correcta, señálala como excepción.</p>')
    elif modo == "OTROS_ESTADOS":
        intro = ('<p class="intro b">Esto está pendiente y <b>no cumple todos los controles automáticos</b>: cada línea dice qué le falta (sin '
                 'corroborar, sin cita literal, fuera del catálogo…). Responde cada línea con «Responder esta línea»: el «Sí» de la tarjeta no '
                 'aprueba lo que tiene dudas. Las demás respuestas de la tarjeta («Parcialmente», «No»…) sí valen para todas sus líneas.</p>')
    elif modo == "COMPLETA":
        intro = ('<p class="intro">Todo lo que Kortex sabe de esta entidad. Responde la pregunta; si una línea concreta no es correcta, señálala como excepción.'
                 + (' Lo que tiene dudas, respóndelo en su línea: el «Sí» de la tarjeta solo aprueba lo que cumple todos los controles.' if hay_dudas else "") + '</p>')
    else:
        intro = (f'<p class="intro{" b" if hay_dudas else ""}">Esto está <b>pendiente de validar</b> por una persona. Cada línea dice su estado: '
                 '«cumple todos los controles» o qué le falta (sin corroborar, sin cita literal…). Responde una pregunta por entidad: su «Sí» '
                 'aprueba solo lo que cumple todos los controles; lo que tiene dudas, respóndelo en su línea con «Responder esta línea». Si una '
                 'línea no es correcta, señálala como excepción.'
                 + (" También sale lo ya validado, por si hay que corregirlo." if (m.get("seleccion") or {}).get("incluir_validado") else "") + '</p>')
    if m.get("afirmaciones"):                                   # 24/11/2026
        intro = ('<p class="intro">Kortex ha leído la documentación y resume lo que entiende de cada entidad en unas pocas afirmaciones. Di si '
                 'cada una es correcta; si no lo es o le falta algo, cuéntanos cómo es con tus palabras. Las marcadas «Kortex no está seguro» '
                 'recogen lo que tiene dudas. En «Qué se valida por debajo» están las líneas exactas de la KB que se confirman o corrigen con tu '
                 'respuesta; si una concreta no es correcta, señálala allí.</p>')
    sel_m = m.get("seleccion") or {}
    if sel_m.get("conjunta"):                                   # 26/11/2026: ficha conjunta de varios equipos
        intro += ('<p class="intro"><b>Ficha conjunta de ' + esc(" y ".join(sel_m.get("equipos") or [])) + '.</b> Recoge lo que respaldan los documentos de '
                  'varios de estos equipos, con las descripciones y citas de todos. Respondedla entre los equipos, poniéndoos de acuerdo; en «Tu equipo o '
                  'ámbito» indicad qué equipos la habéis revisado. Lo que solo es de un equipo está en la ficha de ese equipo.</p>')
    propia = bool(m["tarjetas"]) and all(t.get("propia") for t in m["tarjetas"])
    if m.get("funcional"):                                      # 02/12/2026: la plantilla del equipo funcional
        return _html_funcional(m, datos_js, propia)
    if propia:                                                  # 24/11/2026: «Lo que nos han corregido»
        intro = ('<p class="intro">Al consultar a Kortex, algunas personas nos han contado cómo son las cosas en realidad. Kortex lo resume en '
                 'afirmaciones: di si cada una es correcta; si no lo es o le falta algo, cuéntanos cómo es con tus palabras.</p>')
    meta = (f'<b>Ficha {CORTO[modo]}</b> · {esc(MODOS[modo].lower())} · {_pl(len(m["tarjetas"]), "tarjeta", "tarjetas")} · a revisar: '
            + (_pl(len(m.get("afirmaciones") or []), "afirmación", "afirmaciones") if propia else f'{_pl(ne, "entidad", "entidades")} y {_pl(nr, "relación", "relaciones")}')
            + f' · generada {esc(_fecha(m["generada"]))} · KB {esc(m["campana"])} versión {esc(m["huella"])} · <span class="rid">{esc(m["ficha_id"])}</span>')
    que = (f'<p class="meta"><b>Qué se pregunta:</b> {esc(m["seleccion_txt"])}' + "".join(f" · {esc(a)}" for a in m.get("avisos") or []) + "</p>"
           if m.get("seleccion_txt") else "")
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">'
            f'<title>Validación funcional · {esc(m["titulo"])}</title><style>{CSS}</style></head><body><main class="page">'
            f'<span class="marca">Kortex · Validación funcional</span><h1>{esc(m["titulo"])}</h1><p class="meta">{meta}</p>{que}{intro}'
            '<div class="revisor"><input type="text" id="rv-nombre" autocomplete="name" placeholder="Tu nombre" aria-label="Tu nombre">'
            '<input type="email" id="rv-correo" autocomplete="email" placeholder="Tu correo" aria-label="Tu correo">'
            '<input type="text" id="rv-ambito" placeholder="Tu equipo o ámbito" aria-label="Tu equipo o ámbito"></div>'
            '<p class="nota">Es la identidad que declaras; el equipo Kortex la comprobará antes de registrar tu validación.</p>'
            + _grupos(m)[1] + '<div class="barra" role="region" aria-label="Herramientas">' + _grupos(m)[0] + '<span class="estado" id="estado" role="status"></span>'
            '<input type="search" id="f-q" placeholder="Buscar…" aria-label="Buscar">'
            '<select id="f-ver" aria-label="Ver"><option value="">Todas</option><option value="pend">Pendientes</option><option value="hechos">Respondidas</option></select>'
            '<button type="button" class="btn" id="b-export">Descargar respuestas</button><button type="button" class="btn sec" id="b-cargar">Cargar respuestas</button>'
            '<input type="file" id="f-cargar" accept=".json,application/json" hidden><span id="msg" class="msg" role="status"></span></div>'
            + _cuerpo(m) + '<p class="vacio" id="f-vacio" hidden>No hay entidades con ese filtro.</p>'
            '<div class="pie"><p>Tus respuestas se guardan en este navegador mientras trabajas. Al terminar, pulsa <b>Descargar respuestas</b> y envía el fichero al '
            'equipo Kortex sin modificarlo. «Parcialmente» no aprueba nada: queda pendiente de corregir. Cada línea se valida una sola vez; lo que aparece en '
            '«Ver también» se revisa en otra entidad o es contexto.</p></div>'
            f'</main><script type="application/json" id="kx-datos">{datos_js}</script><script>{SCRIPT}</script></body></html>')


def _html_funcional(m, datos_js, propia) -> str:
    """02/12/2026: la ficha para una persona de negocio. Sin «entidades», «relaciones», «KB», «tarjetas», versiones ni ids técnicos en lo que se
    ve; los avisos técnicos no van al HTML (siguen en la respuesta del MCP y en cobertura.json); la cabecera es la del equipo y el identificador
    solo se ve al final de la línea de fecha (para referirse a ella); y lo técnico (qué se pregunta, la versión de la KB, las líneas de la KB de cada
    pregunta) queda en bloques plegados «Detalle técnico (solo para el equipo Kortex)». Mismo JSON de respuestas, mismos controles y mismo script."""
    sel_m = m.get("seleccion") or {}
    ne, nr = sum(1 for i in m["items"] if i["clase"] == "ENT"), sum(1 for i in m["items"] if i["clase"] == "REL")
    intro = FF.INTRO_PROPIA if propia else FF.INTRO
    if sel_m.get("conjunta"):
        intro += FF.CONJUNTA.format(equipos=esc(" y ".join(m.get("equipos_nombres") or sel_m.get("equipos") or [])))
    meta = f'Generada el {esc(_fecha(m["generada"])[:10])} · Referencia <span class="rid">{esc(m["ficha_id"])}</span>'
    tecnico = ('<details class="tecnico-ficha"><summary>' + FF.DETALLE + '</summary>'
               + (f'<p class="meta"><b>Qué se pregunta:</b> {esc(m["seleccion_txt"])}</p>' if m.get("seleccion_txt") else "")
               + f'<p class="meta">Ficha {CORTO[m["modo"]]} · {esc(MODOS[m["modo"]].lower())} · {_pl(len(m["tarjetas"]), "tarjeta", "tarjetas")} · a revisar: '
               + (_pl(len(m.get("afirmaciones") or []), "afirmación", "afirmaciones") if propia else f'{_pl(ne, "entidad", "entidades")} y {_pl(nr, "relación", "relaciones")}')
               + f' · KB {esc(m["campana"])} versión {esc(m["huella"])}</p></details>')
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">'
            f'<title>{esc(m["titulo"])}</title><style>{CSS_FUNCIONAL}</style></head><body><main class="page">'
            f'<span class="marca">Kortex</span><h1>{esc(m["titulo"])}</h1><p class="meta">{meta}</p>{intro}'
            '<div class="revisor"><input type="text" id="rv-nombre" autocomplete="name" placeholder="Tu nombre" aria-label="Tu nombre">'
            '<input type="email" id="rv-correo" autocomplete="email" placeholder="Tu correo" aria-label="Tu correo">'
            '<input type="text" id="rv-ambito" placeholder="Tu equipo o ámbito" aria-label="Tu equipo o ámbito"></div>'
            + FF.NOTA_REVISOR + _grupos(m)[1] + '<div class="barra" role="region" aria-label="Herramientas">' + _grupos(m)[0] + '<span class="estado" id="estado" role="status"></span>'
            '<input type="search" id="f-q" placeholder="Buscar…" aria-label="Buscar">'
            '<select id="f-ver" aria-label="Ver"><option value="">Todas</option><option value="pend">Pendientes</option><option value="hechos">Respondidas</option></select>'
            '<button type="button" class="btn" id="b-export">Descargar respuestas</button><button type="button" class="btn sec" id="b-cargar">Cargar respuestas</button>'
            '<input type="file" id="f-cargar" accept=".json,application/json" hidden><span id="msg" class="msg" role="status"></span></div>'
            + _cuerpo(m) + f'<p class="vacio" id="f-vacio" hidden>{FF.SIN_RESULTADOS}</p>' + FF.PIE + tecnico
            + f'</main><script type="application/json" id="kx-datos">{datos_js}</script><script>{SCRIPT_FUNCIONAL}</script></body></html>')


def _pl(n, s, p):
    return f"{num(n)} {s if n == 1 else p}"


def _fecha(iso) -> str:
    try:
        d = dt.datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")
        return f"{d:%d/%m/%Y %H:%M} UTC"
    except ValueError:
        return iso


def html_indice(cob, fichas) -> str:
    filas = "".join(f'<tr><td><a href="{esc(Path(m["fichero"]).name)}">{esc(m["titulo"])}</a></td><td>{len(m["tarjetas"])}</td>'
                    f'<td>{sum(1 for i in m["items"] if i["clase"] == "ENT")}</td><td>{sum(1 for i in m["items"] if i["clase"] == "REL")}</td>'
                    f'<td class="rid">{esc(m["ficha_id"])}</td></tr>' for m in fichas)
    modo, E, R = cob["modo"], cob["entidades"], cob["relaciones"]
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Fichas {CORTO[modo]} · índice</title><style>{CSS}table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line)}}'
            'th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line2)}th{font-size:13px;color:var(--muted)}td:nth-child(n+2){font-variant-numeric:tabular-nums}</style></head>'
            f'<body><main class="page"><span class="marca">Kortex · Validación funcional</span><h1>{esc(MODOS[modo])}</h1>'
            f'<p class="meta">{num(E["a_revisar"])} entidades y {num(R["a_revisar"])} relaciones a revisar en {len(fichas)} fichas · KB {esc(cob["campana"])} versión {esc(cob["huella"])} · generado {_fecha(cob["generada"])}</p>'
            + (f'<p class="meta"><b>Qué se pregunta:</b> {esc(cob["seleccion_txt"])}' + "".join(f" · {esc(a)}" for a in cob.get("avisos") or []) + "</p>"
               if cob.get("seleccion_txt") else "")
            + f'<p class="intro{"" if CORTO[modo] == "A" else " b"}">Cobertura: ninguna entidad ni relación se pierde ni se repite. Como contexto se enseñan además '
            f'{num(E["solo_contexto"])} entidades y {num(R["solo_contexto"])} relaciones; {num(R["referencias_a_otra_tarjeta"])} relaciones aparecen también como referencia en la otra entidad.</p>'
            f'<table><thead><tr><th>Ficha</th><th>Tarjetas</th><th>Entidades</th><th>Relaciones</th><th>Identificador</th></tr></thead><tbody>{filas}</tbody></table></main></body></html>')


# ====================================================================== 30/11/2026 (v2.1, F5): preguntas por HECHO, registro de preguntas y ronda
# Una PREGUNTA es un objeto de la KB (una identidad o un hecho, por su id persistente) con su REVISIÓN SEMÁNTICA (lo material: tipo y
# nombre de la entidad; extremos, tipo y condición del hecho) y su ALCANCE. Una cita o un alias nuevos no cambian la revisión semántica:
# se enlazan a la pregunta ya enviada en vez de abrir otra. Lo VALIDADO idéntico no se vuelve a preguntar; una identidad validada no exime
# de preguntar sus hechos nuevos, sus cambios ni sus contradicciones (son preguntas aparte, cada una con su estado).
# El registro de preguntas se DERIVA de lo que ya guarda el registro local cifrado: fichas emitidas (con su revisión semántica), entregas
# con constancia e importaciones. Generar una ficha no es entregarla: sin constancia, la entrega es DESCONOCIDA.
ESQUEMA_SEMANTICA = "kortex-revision-semantica/1"
ESTADOS_PREGUNTA = {"EMITIDA": "emitida en una ficha (la entrega no consta salvo que se haya registrado)", "ENTREGADA": "entregada (consta la entrega)",
                    "RESPONDIDA": "respondida (respuestas importadas, todavía sin aplicar)", "RESUELTA": "resuelta (aplicada o decidida por una persona)",
                    "SUSTITUIDA": "sustituida por una pregunta más reciente", "EXPIRADA": "expirada (volvió sin respuesta, cambió, ya no está o no se envió)"}
BLOQUEAN = ("EMITIDA", "ENTREGADA", "RESPONDIDA")      # preguntas vigentes ya asignadas: no se repiten sin reenvío explícito o cambio material
ESTADOS_ENTREGA = {"ENTREGADA": "consta que se entregó a sus destinatarios", "NO_ENVIADA": "no se llegó a enviar",
                   "RETIRADA": "se retiró (no hay que responderla)"}
ESTADOS_TARJETA = {"CONFIRMADO": "confirmado por una persona: no se vuelve a preguntar sin cambio material",
                   "PENDIENTE_NUEVO": "pendiente nuevo", "PENDIENTE_PREVIO": "pendiente de una ronda anterior (se preguntó y no quedó resuelto, o cambió)",
                   "RECHAZADO_CORREGIDO": "rechazado o corregido por una persona: no se pregunta", "CONTRADICCION": "contradicción: hay que preguntarlo como duda",
                   "CUARENTENA": "en cuarentena por la migración v2 (conflicto de reconciliación): duda, nunca «solo confirmar»",
                   "COMPARTICION": "decisión de compartición: solo la responde el propietario"}
ESTADOS_FICHA = ("emitida", "entregada", "respondida", "resuelta", "sustituida", "expirada")
EFECTIVAS = {"CORRECTA"} | CON_CAMBIO
CONTRADICEN = {"INCORRECTA", "OTRO_TIPO", "DIRECCION"}
MIN_MOTIVO_REENVIO = 15
INSTRUCCIONES_ESTADO = ("ESTADO DE CADA PREGUNTA. Lo que trae «estado_pregunta» no es nuevo: «pendiente de una ronda anterior» (con «pregunta_previa»: "
                        "en qué ficha se preguntó y qué pasó) se pregunta sin dar por buena la respuesta anterior; «contradicción» o «cuarentena» van "
                        "SIEMPRE en una afirmación de tipo «duda» y sin «revision»: «correcto» (no pueden ir en «Revisado por la IA: solo confirmar»).")
AVISO_MEDICION_F5 = ("Recuentos del registro local de fichas. NO son precisión ni tasa de acierto: una respuesta propuesta por la IA y aceptada no prueba "
                     "que esté bien, y sin respuestas y tiempos reales de los equipos no hay ahorro humano demostrado.")


def _cond_clave(x):
    c = x.get("condicion_clave")
    if c:
        return str(c)
    c = x.get("condicion")
    if not c:
        return None
    return norm(c) if isinstance(c, str) else json.dumps(c, sort_keys=True, ensure_ascii=False, default=str)


def firma_semantica(x, clase) -> str:
    """Revisión semántica de lo que se pregunta (contrato v2, versión material): entidad = tipo y nombre; hecho = extremos, tipo y
    condición. Ni las evidencias ni los alias la cambian. Sin textos de documentos: solo ids, tipos y el nombre de la entidad (en huella)."""
    if not isinstance(x, dict):
        return ""
    base = [x.get("origen"), x.get("tipo_id"), x.get("destino"), _cond_clave(x)] if clase == "REL" else [x.get("tipo_id"), x.get("nombre")]
    return "S-" + hashlib.sha256(json.dumps([ESQUEMA_SEMANTICA, clase, *base], ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def semantica_de(ix: Indice, obj, clase) -> str:
    return firma_semantica((ix.ent if clase == "ENT" else ix.rel).get(obj), clase)


def semantica_registrada(i: dict) -> str:
    """La revisión semántica de un elemento registrado: la suya (fichas desde el 30/11/2026) o la de su «original» (fichas v2, sin
    condición: si ahora la tiene, cuenta como cambio material); "" en las fichas anteriores a la v2."""
    if i.get("semantica"):
        return i["semantica"]
    o = i.get("original") if isinstance(i.get("original"), dict) else None
    if not o:
        return ""
    if i.get("clase") == "REL":
        return firma_semantica({"origen": o.get("o"), "tipo_id": o.get("t"), "destino": o.get("d")}, "REL")
    return firma_semantica({"tipo_id": o.get("t"), "nombre": o.get("n")}, "ENT")


def misma_semantica(i: dict, x: dict, clase) -> bool:
    """¿El objeto de ahora `x` tiene la misma revisión semántica que el elemento registrado `i`? Con la de su «original» (fichas v2 sin
    condición registrada) se compara sin condición, para no tomar por cambio lo que no se registró."""
    s0 = semantica_registrada(i)
    if i.get("semantica") or clase != "REL":
        return firma_semantica(x, clase) == s0
    return firma_semantica({k: x.get(k) for k in ("origen", "tipo_id", "destino")}, "REL") == s0


def alcance_de(ix: Indice, x) -> tuple:
    """Alcance de un hecho: los equipos (team_id) de sus evidencias; el Excel base no cuenta; un documento sin equipo conocido, él mismo."""
    out = set()
    for d in docs_de(x):
        doc = ix.doc.get(d)
        if doc is None or not (es_base(doc) or team_doc(doc)):
            out.add("DOC:" + str(d))
        elif not es_base(doc):
            out.add(team_doc(doc))
    return tuple(sorted(out))


def clave_hecho(ix: Indice, r) -> tuple:
    """Clave de equivalencia de un hecho (contrato v2 §4): mismos extremos (ids persistentes), tipo, condición y alcance."""
    return (r.get("origen"), r.get("tipo_id"), r.get("destino"), _cond_clave(r), alcance_de(ix, r))


def redundancia(ix: Indice, ents, rels) -> dict | None:
    """Lo que no se pregunta por redundante (lo llama elegir): lo ya enviado y vigente; los hechos equivalentes a otro de la selección (se
    pregunta uno, el representante, y la respuesta vale para todos); los equivalentes a uno ya confirmado por una persona (no se preguntan) y
    los equivalentes a una pregunta ya enviada (se enlazan a ese trabajo). Sin nada de eso, None (las fichas de siempre)."""
    vig = getattr(ix, "preguntas_vigentes", None) or {}
    ya = {o: vig[o] for o in sorted(set(ents) | set(rels)) if o in vig}
    resto = set(rels) - set(ya)
    por = {}
    for rid in sorted(resto):
        por.setdefault(clave_hecho(ix, ix.rel[rid]), []).append(rid)
    otd = {k[:3] for k in por}
    anc_env, anc_conf = {}, {}
    for rid, r in ix.rel.items():
        if rid in resto or (r.get("origen"), r.get("tipo_id"), r.get("destino")) not in otd:
            continue
        k = clave_hecho(ix, r)
        if k not in por:
            continue
        if rid in vig:
            anc_env.setdefault(k, rid)
        elif estado_de(r) == "VALIDADO" or (ix.rev.get(rid) or {}).get("estado") == "APROBADA":
            anc_conf.setdefault(k, rid)
    reps, grupos, conf, enl = set(), {}, {}, {}
    for k, xs in por.items():
        if k in anc_conf:
            conf.update({x: anc_conf[k] for x in xs})
            continue
        if k in anc_env:
            enl.update({x: anc_env[k] for x in xs})
            continue
        rep = min(xs, key=lambda x: (not dudosa(ix.rel[x]), -len(_pares(ix.rel[x])), x))   # si alguno tiene dudas, se pregunta como duda
        reps.add(rep)
        if len(xs) > 1:
            grupos[rep] = [x for x in xs if x != rep]
    if not (ya or grupos or conf or enl):
        return None
    avisos = []
    if ya:
        n_c = sum(1 for q in ya.values() if q.get("entrega") == "CONSTA")
        avisos.append(f"{_pl(len(ya), 'elemento ya está', 'elementos ya están')} en fichas emitidas y vigentes ({n_c} con entrega registrada, "
                      f"{len(ya) - n_c} con entrega desconocida): no se repiten. Para volver a preguntarlos: reenviar=[ids] (o true) con motivo_reenvio; "
                      "si esa ficha no llegó a enviarse: fichas_revision(accion=\"entrega\", estado=\"no_enviada\", …).")
    if grupos:
        avisos.append(f"{_pl(sum(len(v) for v in grupos.values()), 'hecho es', 'hechos son')} el mismo que otro de esta selección (mismos extremos, tipo, "
                      "condición y alcance): se pregunta una vez y la respuesta vale para todos.")
    if conf:
        avisos.append(f"{_pl(len(conf), 'hecho es', 'hechos son')} el mismo que otro ya confirmado por una persona: no se pregunta (queda la consolidación).")
    if enl:
        avisos.append(f"{_pl(len(enl), 'hecho es', 'hechos son')} el mismo que una pregunta ya enviada: se enlaza a ese trabajo y no se repite.")
    return {"ents": set(ents) - set(ya), "rels": reps,
            "ya_enviadas": {o: {"ficha_id": q.get("ficha_id"), "estado": q.get("estado"), "entrega": q.get("entrega")} for o, q in ya.items()},
            "equivalentes": grupos, "equivalentes_confirmadas": conf, "enlazadas": enl, "avisos": avisos}


def reenvio_de(reenviar, motivo) -> dict | None:
    """Reenvío explícito o necesidad justificada: ids (o True: todo) y el motivo, obligatorio."""
    if reenviar is None or reenviar is False or reenviar == "" or (isinstance(reenviar, (list, tuple)) and not reenviar):
        return None
    m = re.sub(r"\s+", " ", limpio(motivo, 500))
    if len(m) < MIN_MOTIVO_REENVIO:
        raise ErrorFicha("Para volver a preguntar algo que ya está en una ficha emitida hace falta motivo_reenvio: por qué (no le llegó, va a otra "
                         f"persona, se corrigió la ficha…; al menos {MIN_MOTIVO_REENVIO} caracteres).")
    if reenviar is True:
        return {"todo": True, "objetos": [], "motivo": m}
    ids = list(_lista(reenviar))
    raros = [o for o in ids if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_:|.>\- ]{0,199}", o)]
    if raros:
        raise ErrorFicha(f"«reenviar» son ids de la KB (entidades, relaciones, documentos o correcciones fb_…); no vale «{raros[0][:60]}».")
    return {"todo": False, "objetos": ids, "motivo": m}


def mapa_ids(ix: Indice) -> dict:
    """Id antiguo → id persistente vigente, solo si es inequívoco (ids_originales / ids_ingesta de la KB servida)."""
    m = {}
    for e in ix.ent.values():
        for x in [*(e.get("ids_originales") or []), *(e.get("ids_ingesta") or [])]:
            m.setdefault(str(x), set()).add(e["entidad_id"])
    for r in ix.rel.values():
        for x in r.get("ids_originales") or []:
            m.setdefault(str(x), set()).add(r["relacion_id"])
    return {k: next(iter(v)) for k, v in m.items() if len(v) == 1 and k not in ix.ent and k not in ix.rel}


def _orden_ficha(f) -> tuple:
    return (str(f.get("generada") or ""), str(f.get("ficha_id") or ""))


def alcance_ficha(f) -> dict:
    """01/12/2026 (KQE v2, R2): sin «alcance» ni «equipos_ids» (fichas anteriores al 30/11), los equipos de su selección (si son ids)."""
    a = f.get("alcance") if isinstance(f.get("alcance"), dict) else {}
    sel = f.get("seleccion") if isinstance(f.get("seleccion"), dict) else {}
    eq = list(a.get("equipos") or f.get("equipos_ids") or [x for x in sel.get("equipos") or [] if ID_TEAM.fullmatch(str(x))])
    conj = bool(a.get("conjunta") or sel.get("conjunta"))
    return {"equipos": eq, "conjunta": conj, "tipo": "conjunta" if conj else "equipo" if eq else "sin equipo"}


ID_TEAM = re.compile(r"T-[A-Z0-9][A-Z0-9_.-]{0,58}")


def equipos_ficha(f: dict, ix: Indice | None = None) -> dict:
    """01/12/2026 (KQE v2, R2): los equipos (team_id) de una ficha del registro local, para su clave en V2#FICHA. Por orden:
    1. los que guardó al emitirse («alcance» o «equipos_ids»);
    2. los de su selección (los nombres, resueltos con la KB: resolver_equipos; sin KB, solo los que ya son ids T-…);
    3. con la KB, el equipo de los documentos de sus elementos, si es UNO solo (una ficha de toda la KB de un solo equipo).
    Si no, sin equipo (solo la ve un ámbito global). {equipos, conjunta, origen}."""
    a = f.get("alcance") if isinstance(f.get("alcance"), dict) else {}
    sel = f.get("seleccion") if isinstance(f.get("seleccion"), dict) else {}
    conj = bool(a.get("conjunta") or sel.get("conjunta"))
    eq = list(a.get("equipos") or f.get("equipos_ids") or [])
    if eq:
        return {"equipos": sorted(dict.fromkeys(eq)), "conjunta": conj and len(eq) > 1, "origen": "alcance"}
    pedidos = [str(x) for x in sel.get("equipos") or [] if str(x).strip()]
    if pedidos:
        ids = sorted({x for x in pedidos if ID_TEAM.fullmatch(x)})
        if ix is not None and len(ids) < len(set(pedidos)):
            try:
                ids = sorted(set(resolver_equipos(ix, pedidos).values()))
            except ErrorFicha:
                pass
        if ids:
            return {"equipos": ids, "conjunta": conj and len(ids) > 1, "origen": "seleccion"}
    if ix is not None:
        eqs = set()
        for i in items_registro(f):
            x = (ix.ent if i["clase"] == "ENT" else ix.rel).get(i["objeto"])
            for d in docs_de(x or {}):
                doc = ix.doc.get(d)
                if doc is not None and team_doc(doc) and not es_base(doc):
                    eqs.add(team_doc(doc))
        if len(eqs) == 1:
            return {"equipos": sorted(eqs), "conjunta": False, "origen": "documentos"}
    return {"equipos": [], "conjunta": False, "origen": "sin_equipo"}


def _ultima_entrega(registro) -> dict:
    out = {}
    for r in sorted(registro.entregas(), key=lambda r: str(r.get("en") or "")):
        out[r.get("ficha_id")] = r
    return out


def _pregunta_elemento(ix: Indice, i: dict, base: dict, entrega: dict, ims: list, mapa: dict, trad: dict, pres: list) -> dict:
    obj, clase = i["objeto"], i["clase"]
    dic = ix.ent if clase == "ENT" else ix.rel
    cur = obj if obj in dic else mapa.get(obj)
    cur = cur if cur in dic else None
    q = {**base, "clave": f"{clase}|{cur or obj}", "clase": clase, "objeto": cur or obj, "objeto_emitido": obj, "semantica": semantica_registrada(i),
         "semantica_explicita": bool(i.get("semantica")), "firma": i.get("firma"), "via": "equivalente" if i.get("equivalente_de") else "elemento",
         "original": i.get("original"),
         "entrega": "CONSTA" if ims or entrega.get("estado") == "ENTREGADA" else "DESCONOCIDA", "cambio_material": False, "evidencia_nueva": False,
         "respuesta": "", "motivo": ""}
    if i.get("equivalente_de"):
        q["equivalente_de"] = i["equivalente_de"]
    hit = None
    for x in reversed(ims):                                     # la importación más reciente con respuesta efectiva; si no, la última
        y = next((y for y in x.get("items") or [] if (y.get("objeto_original") or y.get("objeto") or y.get("relacion_id")) == obj), None)
        if y is None:
            continue
        if hit is None or (y.get("respuesta") in EFECTIVAS and hit[1].get("respuesta") not in EFECTIVAS):
            hit = (x, y)
        if y.get("respuesta") in EFECTIVAS:
            break
    if hit:
        x, y = hit
        r, est = y.get("respuesta") or "SIN_REVISAR", y.get("estado")
        q.update(respuesta=r, importacion=x.get("importacion_id"))
        if r in EFECTIVAS and est in ("OK", "CONFLICTO"):
            aplicada = bool(x.get("aplicaciones")) and x.get("estado") in ("APLICADA", "APLICADA_EN_PARTE") and est == "OK"
            q.update(estado="RESUELTA" if aplicada else "RESPONDIDA",
                     motivo="respuesta aplicada a la KB" if aplicada else ("respuesta importada que choca con otra decisión: hay que reconciliarla"
                                                                          if est == "CONFLICTO" else "respuesta importada, todavía sin aplicar"))
            if est == "CONFLICTO":
                q["reconciliar"] = True
            return q
        q.update(estado="EXPIRADA", motivo={"SIN_INFORMACION": "el equipo respondió «No lo sé»", "FUERA_DE_AMBITO": "el equipo respondió que no es de su ámbito"}.get(
            r, "cambió desde la ficha: hay que preguntarlo otra vez" if est in ("REVISAR", "DESAPARECIDA") else "volvió sin respuesta"))
        return q
    if entrega.get("estado") in ("NO_ENVIADA", "RETIRADA"):
        q.update(estado="EXPIRADA", motivo=f"la ficha consta como {entrega['estado'].lower().replace('_', ' ')}")
        return q
    if cur is None:
        q.update(estado="EXPIRADA", motivo="ya no está en la KB")
        return q
    actual = dic[cur]
    dec = ix.rev.get(cur) or {}
    if (dec.get("estado") in DECIDIDO and str(dec.get("en") or "") > str(base.get("generada") or "")) or \
            (estado_de(actual) == "VALIDADO" and legado(i.get("confianza")) != "VALIDADO"):
        q.update(estado="RESUELTA", motivo="decidido por una persona en la KB")
        return q
    if firma_de(ix, cur, clase) != i.get("firma"):
        s0 = q["semantica"]
        if s0:
            q["evidencia_nueva" if misma_semantica(i, actual, clase) else "cambio_material"] = True
        else:                                                   # ficha anterior a la v2: se reconoce reproduciendo su firma sellada
            v = vigencia({**i, "objeto": obj}, ix, trad, None, pres)
            q["evidencia_nueva" if v["estado"] == "OK" else "cambio_material"] = True
    q["estado"] = "ENTREGADA" if entrega.get("estado") == "ENTREGADA" else "EMITIDA"
    q["motivo"] = ("ha cambiado lo que se preguntó: se puede volver a preguntar" if q["cambio_material"]
                   else "pendiente de respuesta" + ("; tiene evidencia nueva sobre el mismo hecho, enlazada a esta pregunta" if q["evidencia_nueva"] else ""))
    return q


def _pregunta_af(ix: Indice, clase, oid, a: dict, base: dict, entrega: dict, ims: list) -> dict:
    """Compartición (NIVEL|documento: solo la decide su propietario) o corrección de usuarios (FB|id), por su afirmación."""
    q = {**base, "clave": f"{clase}|{oid}", "clase": clase, "objeto": oid, "objeto_emitido": oid, "semantica": "", "afirmacion": a.get("id"),
         "via": "comparticion" if clase == "NIVEL" else "correccion", "entrega": "CONSTA" if ims or entrega.get("estado") == "ENTREGADA" else "DESCONOCIDA",
         "cambio_material": False, "evidencia_nueva": False, "respuesta": "", "motivo": ""}
    for x in reversed(ims):
        y = next((y for y in x.get("afirmaciones") or [] if y.get("id") == a.get("id")), None)
        if y and y.get("respuesta") in ("SI", "PARCIAL", "NO"):
            aplicada = bool(x.get("aplicaciones")) and x.get("estado") in ("APLICADA", "APLICADA_EN_PARTE")
            q.update(estado="RESUELTA" if aplicada else "RESPONDIDA", respuesta=y["respuesta"], importacion=x.get("importacion_id"),
                     motivo="respuesta aplicada" if aplicada else "respuesta importada, todavía sin aplicar")
            return q
    if ims:
        q.update(estado="EXPIRADA", motivo="volvió sin respuesta")
    elif entrega.get("estado") in ("NO_ENVIADA", "RETIRADA"):
        q.update(estado="EXPIRADA", motivo=f"la ficha consta como {entrega['estado'].lower().replace('_', ' ')}")
    elif clase == "NIVEL" and oid not in ix.doc:
        q.update(estado="EXPIRADA", motivo="el documento ya no está en la KB")
    else:
        q.update(estado="ENTREGADA" if entrega.get("estado") == "ENTREGADA" else "EMITIDA", motivo="pendiente de respuesta")
    return q


def preguntas_registro(registro, ix: Indice) -> dict:
    """Registro de preguntas DERIVADO del registro local (fichas, entregas con constancia e importaciones) frente a la KB de ahora.
    Devuelve {"preguntas": [todas, en orden de emisión], "por_clave": {clase|id vigente: la última}, "historial": {clave: [todas]}}.
    Estados: EMITIDA (entrega DESCONOCIDA salvo constancia), ENTREGADA, RESPONDIDA, RESUELTA, SUSTITUIDA, EXPIRADA (ESTADOS_PREGUNTA).
    Si una pregunta se vuelve a hacer en una ficha posterior, la anterior (si seguía vigente) queda SUSTITUIDA."""
    fichas = sorted((f for f in registro.fichas() if isinstance(f, dict) and f.get("ficha_id")), key=_orden_ficha)
    imp_de = {}
    for x in sorted((x for x in registro.importaciones() if x.get("estado") != "ANULADA"), key=lambda x: str(x.get("importada_en") or "")):
        imp_de.setdefault(x.get("ficha_id"), []).append(x)
    ent = _ultima_entrega(registro)
    mapa = mapa_ids(ix)
    trad = {k: {("pid" if v in ix.ent else "hid"): v, "estado": "TRADUCIDO", "cambio_material": False, "motivo": "ids_originales de la KB servida",
                "bloqueado": False, "ok": True} for k, v in mapa.items()}
    pres, qs = [MAX_PRESUPUESTO], []
    for f in fichas:
        fid = f["ficha_id"]
        e_, ims = ent.get(fid) or {}, imp_de.get(fid) or []
        base = {"ficha_id": fid, "lote": f.get("lote"), "generada": f.get("generada"), "alcance": alcance_ficha(f)}
        for i in items_registro(f):
            qs.append(_pregunta_elemento(ix, i, base, e_, ims, mapa, trad, pres))
        for a in f.get("afirmaciones") or []:
            if a.get("clase") == "comparticion":
                qs += [_pregunta_af(ix, "NIVEL", d, a, base, e_, ims) for d in dict.fromkeys(a.get("cubre") or [])]
            elif a.get("clase") == "correccion":
                qs += [_pregunta_af(ix, "FB", x, a, base, e_, ims) for x in dict.fromkeys(a.get("feedback") or [])]
    hist = {}
    for q in qs:
        hist.setdefault(q["clave"], []).append(q)
    for xs in hist.values():
        for a, b in zip(xs, xs[1:]):
            if a["ficha_id"] != b["ficha_id"] and a["estado"] in BLOQUEAN:
                a.update(estado="SUSTITUIDA", sustituida_por=b["ficha_id"], motivo=f"se volvió a preguntar en {b['ficha_id']}")
    return {"preguntas": qs, "por_clave": {k: xs[-1] for k, xs in hist.items()}, "historial": hist}


def vigentes_de(regp, reenvio=None) -> tuple[dict, dict, dict]:
    """Preguntas vigentes ya asignadas (EMITIDA, ENTREGADA, RESPONDIDA, sin cambio material) que no se repiten: (objetos, documentos de
    compartición, correcciones). Lo que se reenvía explícitamente (reenvio) no cuenta."""
    if not regp or (reenvio or {}).get("todo"):
        return {}, {}, {}
    rs = set((reenvio or {}).get("objetos") or [])
    out = {"ENT": {}, "REL": {}, "NIVEL": {}, "FB": {}}
    for q in regp["por_clave"].values():
        if q["estado"] not in BLOQUEAN or q.get("cambio_material") or q["objeto"] in rs or q.get("objeto_emitido") in rs:
            continue
        out[q["clase"]][q["objeto"]] = q
    return {**out["ENT"], **out["REL"]}, out["NIVEL"], out["FB"]


def contradicciones(ix: Indice, regp) -> dict:
    """Relaciones pendientes que son el MISMO hecho (mismos extremos y tipo) que una persona dijo en una ficha que no es cierto, que va al
    revés o que es de otro tipo: {relación: motivo}. Se preguntan como duda (contradicción), nunca como «solo confirmar»."""
    otd = {}
    for q in (regp or {}).get("preguntas") or []:
        o = q.get("original") if isinstance(q.get("original"), dict) else {}
        if q["clase"] == "REL" and q.get("respuesta") in CONTRADICEN and q["estado"] in ("RESPONDIDA", "RESUELTA") and o.get("o") and o.get("t"):
            otd.setdefault((o.get("o"), o.get("t"), o.get("d")), q)
    out = {}
    for rid, r in ix.rel.items() if otd else ():
        q = otd.get((r.get("origen"), r.get("tipo_id"), r.get("destino")))
        if q and rid not in (q["objeto"], q["objeto_emitido"]) and not decidido(ix, rid) and estado_de(r) != "VALIDADO":
            out[rid] = f"una persona respondió «{RESP_REL.get(q['respuesta'], q['respuesta'])}» sobre este mismo hecho en la ficha {q['ficha_id']}"
    return out


def validadas_con_cambio(ix: Indice, regp) -> dict:
    """Lo VALIDADO que una persona confirmó TAL CUAL en una ficha y que hoy tiene otra revisión semántica (otros extremos, tipo, condición
    o nombre) sin una decisión humana posterior que lo explique: la confirmación era de otro significado; se vuelve a preguntar."""
    out = {}
    for q in (regp or {}).get("por_clave", {}).values():
        if q["clase"] not in ("ENT", "REL") or q["estado"] != "RESUELTA" or q.get("respuesta") != "CORRECTA" or not q.get("semantica"):
            continue
        x = (ix.ent if q["clase"] == "ENT" else ix.rel).get(q["objeto"])
        if x is None or estado_de(x) != "VALIDADO" or (ix.rev.get(q["objeto"]) or {}).get("estado") in ("CORREGIDA", "RECHAZADA"):
            continue
        i = {"clase": q["clase"], "semantica": q["semantica"] if q.get("semantica_explicita") else None, "original": q.get("original")}
        if not misma_semantica(i, x, q["clase"]):
            out[q["objeto"]] = f"se confirmó en la ficha {q['ficha_id']} con otro significado (ha cambiado desde entonces)"
    return out


def vista_f5(ix: Indice, regp=None, reenvio=None) -> Indice:
    """La vista de la KB con lo que sabe el registro de preguntas: lo vigente ya enviado (no se repite), las contradicciones marcadas
    (dudosas) y lo validado que ha cambiado de significado (se vuelve a preguntar, como duda). Sin nada que marcar, el mismo índice."""
    contr = contradicciones(ix, regp) if regp else {}
    camb = validadas_con_cambio(ix, regp) if regp else {}
    obj, niv, fb = vigentes_de(regp, reenvio)
    if not (contr or camb or obj or niv or fb):
        return ix
    v = copy.copy(ix)
    if contr or camb:
        marca = lambda k, x: {**x, **({"_contradiccion": contr[k]} if k in contr else {}), **({"_cambio_material": camb[k]} if k in camb else {})}  # noqa: E731
        v.rel = {k: (marca(k, r) if k in contr or k in camb else r) for k, r in ix.rel.items()}
        v.ent = {k: (marca(k, e) if k in camb else e) for k, e in ix.ent.items()}
    v.preguntas_vigentes, v.niveles_vigentes, v.fb_vigentes, v.revalidar = obj, niv, fb, camb
    return v

# ====================================================================== política KQE de las fichas (02/12/2026, CONTRATO_KQE §13.12)
# Una sola regla para TODAS las vías de generación (generar_fichas_revision y preparar_afirmaciones_ficha de un equipo o de un administrador,
# kqe_preparar_fichas, la previsualización de la ronda y la ficha conjunta): a un equipo solo se le pregunta una duda de negocio, una decisión
# que necesita su autorización o un control de calibración registrado (POST kqe/fichas/elegibilidad). Nunca lo respaldado por la documentación
# (se resuelve sin acción), lo que KQE corrige o investiga, los defectos de plataforma, lo contrastado sin duda ni lo que KQE aún no ha revisado.
# Lo que pasa es SIEMPRE una duda (dudosa): no puede salir como «Revisado por la IA: solo confirmar».
POLITICA_KQE = "kqe-fichas/1"
POLITICA_ENTRA_TXT = {"DUDA_NEGOCIO": "dudas de negocio", "AUTORIZACION": "decisiones que necesitan su autorización", "CONTRADICCION": "contradicciones",
                      "CRITERIO": "criterios generales", "YA_ENVIADA": "ya preguntadas y pendientes de respuesta", "CONTROL": "controles de calibración",
                      "CUARENTENA": "en cuarentena de la migración", "CAMBIO_MATERIAL": "validadas con otro significado"}
POLITICA_FUERA_TXT = {"RESPALDADO": "respaldado por la documentación", "KQE": "lo corrige o lo investiga KQE", "PLATAFORMA": "defecto de la plataforma",
                      "OTRA_PERSONA": "lo decide otra persona", "SISTEMA": "en espera o contrastado", "SIN_ACCION": "contrastado por IA y sin duda",
                      "SIN_REVISAR": "KQE todavía no lo ha revisado"}
MAX_IDS_POLITICA = 1500


def _clase_humana(x) -> str | None:
    """Lo que ya tiene una decisión humana en juego y no depende de KQE: el mismo hecho que una persona rechazó o corrigió (contradicción), una
    confirmación de otro significado (cambio material) o un conflicto de reconciliación de la migración v2 (cuarentena). Es una duda del equipo."""
    if x.get("conflicto_v2"):
        return "CUARENTENA"
    if x.get("_contradiccion"):
        return "CONTRADICCION"
    if x.get("_cambio_material"):
        return "CAMBIO_MATERIAL"
    return None


def _claves_politica(ix: Indice, oid, extra) -> list:
    """Ids por los que una duda de KQE puede cubrir este elemento: él mismo, las propuestas pendientes que lo tocan (dec_…), los duplicados de una
    entidad (DUP|a|b) y las propuestas o conjuntos con los que se pregunta (extra)."""
    x = ix.ent.get(oid) or ix.rel.get(oid) or {}
    ks = [oid, *(str(p["decision"]) for p in x.get("propuestas_asistente") or [] if isinstance(p, dict) and p.get("decision"))]
    if oid in ix.ent:
        ks += [d for d, _ in ix.dups.get(oid, [])]
    return list(dict.fromkeys(ks + list(extra.get(oid) or [])))


def vista_politica(ix: Indice, sel: Seleccion) -> Indice:
    """La vista de la KB con la política KQE aplicada: lo que no es del equipo queda en politica_res["fuera"] (elegir() no lo pregunta; si está
    conectado a lo que se pregunta, sale como contexto) y lo que sí es suyo se marca _politica_kqe (dudosa). Sin proveedor (ix.politica_kqe
    None: pruebas y usos locales), el mismo índice. Si no se puede comprobar con el servidor, NO se genera nada (ErrorFicha): preguntar sin saberlo
    es justo el defecto que esto cierra."""
    f = getattr(ix, "politica_kqe", None)
    if f is None:
        return ix
    camb = getattr(ix, "revalidar", None) or {}
    humano = sel.modo == "COMPLETA" or sel.incluir_validado
    pend = lambda k, x: humano or k in camb or (estado_de(x) != "VALIDADO" and not decidido(ix, k))  # noqa: E731
    cand = [k for k, x in ix.ent.items() if pend(k, x)] + [k for k, x in ix.rel.items() if pend(k, x)]
    extra = {}
    if sel.objetos or sel.propuestas:                            # dec_… y PSET|…: sus elementos se preguntan con la propuesta o el conjunto
        for did, objs in expandir_objetos(ix, sel)[1].items():
            for o in objs:
                extra.setdefault(o, []).append(did)
    claves = {k: _claves_politica(ix, k, extra) for k in cand}
    pedir = sorted({c for ks in claves.values() for c in ks})
    equipos = sorted(set(resolver_equipos(ix, sel.equipos).values())) if sel.equipos else []
    res = f(pedir, equipos) if pedir else {}
    ok, fuera, prop = {}, {}, {}
    for k in cand:
        h = _clase_humana(ix.ent.get(k) or ix.rel.get(k) or {})
        if h:
            ok[k] = h
            continue
        d = next((res[c] for c in claves[k] if (res.get(c) or {}).get("entra")), None)
        if d:
            ok[k] = str(d.get("c") or "DUDA_NEGOCIO")
            p = next((res[c]["p"] for c in claves[k] if (res.get(c) or {}).get("entra") and isinstance(res[c].get("p"), dict)), None)
            if p:                                                # 02/12/2026: lo que KQE propone (y su evidencia) viaja con la decisión de autorización
                prop[k] = p
        else:
            fuera[k] = str((res.get(k) or {}).get("c") or "SIN_REVISAR")
    v = copy.copy(ix)
    v.ent = {k: ({**e, "_politica_kqe": ok[k], **({"_propuesta_kqe": prop[k]} if k in prop else {})} if k in ok else e) for k, e in ix.ent.items()}
    v.rel = {k: ({**r, "_politica_kqe": ok[k], **({"_propuesta_kqe": prop[k]} if k in prop else {})} if k in ok else r) for k, r in ix.rel.items()}
    v.politica_res = {"ok": ok, "fuera": fuera, "propuestas": prop}
    return v


def texto_politica(p: dict, vacia=False) -> str:
    """La política aplicada, en una línea para quien genera la ficha (no va al HTML): qué se pregunta y qué queda fuera, y por qué."""
    pre, fue = p.get("preguntan") or {}, p.get("fuera") or {}
    f = " · ".join(f"{POLITICA_FUERA_TXT.get(k, k)} {n}" for k, n in sorted(fue.items(), key=lambda kv: (-kv[1], kv[0]))) or "nada"
    if vacia:
        return ("Política KQE: a un equipo solo se le pregunta una duda de negocio, una decisión que necesita su autorización o un control de "
                f"calibración. Fuera de la ficha: {f}.")
    q = " · ".join(f"{POLITICA_ENTRA_TXT.get(k, k)} {n}" for k, n in sorted(pre.items(), key=lambda kv: (-kv[1], kv[0]))) or "—"
    return f"Política KQE (solo se pregunta al equipo lo que es suyo): se preguntan {sum(pre.values())} ({q}); fuera de la ficha: {f}."



def estado_pregunta(ix: Indice, obj, clase, regp=None) -> tuple[str, dict | None]:
    """Estado de tarjeta de algo que SE PREGUNTA (lo confirmado, rechazado o corregido no se pregunta): cuarentena, contradicción,
    pendiente de una ronda anterior o pendiente nuevo; y la pregunta previa, si la hubo."""
    x = (ix.ent if clase == "ENT" else ix.rel).get(obj) or {}
    q = ((regp or {}).get("por_clave") or {}).get(f"{clase}|{obj}")
    prev = {"ficha_id": q["ficha_id"], "generada": q.get("generada"), "estado": q["estado"], "motivo": q.get("motivo") or ""} if q else None
    if x.get("conflicto_v2"):
        return "CUARENTENA", prev
    if x.get("_contradiccion") or estado_de(x) == "EN_CONFLICTO":
        return "CONTRADICCION", prev
    if x.get("_cambio_material"):
        return "PENDIENTE_PREVIO", prev
    return ("PENDIENTE_PREVIO", prev) if q else ("PENDIENTE_NUEVO", None)


def _f5_item(ix: Indice, ix0: Indice, obj, clase, regp) -> dict:
    """Lo que el registro guarda además de cada elemento: su revisión semántica (registro local), el `version_v2` que tenía en la KB servida
    al emitir (lo que compara la web de la KB; sin él, «sin versión») y su estado de tarjeta."""
    est, prev = estado_pregunta(ix, obj, clase, regp)
    v2 = ((ix0.ent if clase == "ENT" else ix0.rel).get(obj) or {}).get("version_v2")
    return {"semantica": semantica_de(ix0, obj, clase), **({"version_v2": str(v2)} if v2 else {}), "estado_pregunta": est,
            **({"pregunta_previa": prev} if prev else {})}


def fichas_posteriores(registro, reg: dict) -> dict:
    """{id registrado: [fichas posteriores a `reg` que lo vuelven a preguntar]} (respuestas tardías)."""
    out, k0 = {}, _orden_ficha(reg)
    for f in registro.fichas():
        if not isinstance(f, dict) or f.get("ficha_id") == reg.get("ficha_id") or _orden_ficha(f) <= k0:
            continue
        for i in items_registro(f):
            out.setdefault(i["objeto"], []).append(f["ficha_id"])
    return out


def estados_fichas(registro, ix: Indice, regp=None) -> dict:
    """Estado de cada FICHA (para la web de la KB): emitida · entregada (solo con constancia) · respondida (importada) · resuelta (nada
    vigente y algo resuelto) · sustituida · expirada. {ficha_id: {estado, objetos_resueltos}}."""
    regp = regp or preguntas_registro(registro, ix)
    ent = _ultima_entrega(registro)
    imps = {x.get("ficha_id") for x in registro.importaciones() if x.get("estado") != "ANULADA"}
    por = {}
    for q in regp["preguntas"]:
        por.setdefault(q["ficha_id"], []).append(q)
    out = {}
    for f in registro.fichas():
        if not isinstance(f, dict) or not f.get("ficha_id"):
            continue
        fid = f["ficha_id"]
        qs, e = por.get(fid) or [], (ent.get(fid) or {}).get("estado")
        res = sorted({q["objeto"] for q in qs if q["estado"] == "RESUELTA" and q["clase"] in ("ENT", "REL")})
        if e in ("NO_ENVIADA", "RETIRADA"):
            est = "expirada"
        elif qs and not any(q["estado"] in BLOQUEAN for q in qs):
            est = "resuelta" if res else "sustituida" if any(q["estado"] == "SUSTITUIDA" for q in qs) else "expirada"
        elif fid in imps:
            est = "respondida"
        elif e == "ENTREGADA":
            est = "entregada"
        else:
            est = "emitida"
        out[fid] = {"estado": est, "objetos_resueltos": res}
    return out


def registrar_entregas(registro, fichas, estado, canal, constancia, por, confirmacion=None, reloj=ahora_iso) -> list:
    """Entrega con CONSTANCIA (o que no se envió / se retiró) de unas fichas del registro. La constancia la da una persona (canal y cómo
    consta); sin ella no se registra nada. Devuelve los registros añadidos."""
    est, const, ids = validar_entrega(registro, fichas, estado, constancia)
    recs = [{"ficha_id": x, "estado": est, "canal": limpio(canal, 120), "constancia": const, "registrada_por": str(por or "")[:200], "en": reloj(),
             "confirmacion": (confirmacion or {}).get("tipo") or "ninguna"} for x in ids]
    for r in recs:
        registro.registrar_entrega(r)
    return recs


def validar_entrega(registro, fichas, estado, constancia) -> tuple:
    est = re.sub(r"[^A-Z_]", "_", str(estado or "").strip().upper())
    if est not in ESTADOS_ENTREGA:
        raise ErrorFicha(f"Estado de entrega no admitido: «{str(estado)[:40]}». Usa: {', '.join(k.lower() for k in ESTADOS_ENTREGA)}.")
    const = re.sub(r"\s+", " ", limpio(constancia, 600))
    if len(const) < 15:
        raise ErrorFicha("Hace falta la constancia (al menos 15 caracteres): cómo consta, p. ej. «correo a la responsable de Redes del 01/12 con la "
                         "ficha adjunta» o «no se llegó a enviar: era una prueba». Generar una ficha no es entregarla.")
    ids = list(dict.fromkeys(str(x) for x in fichas or []))
    if not ids:
        raise ErrorFicha("Indica las fichas (ficha_id) o el lote.")
    faltan = [x for x in ids if not registro.ficha(x)]
    if faltan:
        raise ErrorFicha(f"No están en el registro de este puesto: {', '.join(faltan[:8])}.")
    return est, const, ids


def emision_metadatos(f: dict, ix: Indice | None = None) -> dict:
    """Lo que se sincroniza de una ficha emitida con la web de la KB: SOLO metadatos (ids, revisión semántica en huella, tipo, equipo y
    fechas). Nada de textos, citas, afirmaciones, sellos ni la clave. 30/11/2026: cada elemento lleva además el `version_v2` que tenía en la
    KB servida al emitir (la web compara ese; las fichas anteriores no lo tienen y no lo llevan: «sin versión»).
    01/12/2026 (KQE v2, R2): el equipo sale de equipos_ficha (también en las fichas anteriores al 30/11, que quedaban SIN_EQUIPO), y las
    propuestas (dec_*) y conjuntos (PSET|…) que pregunta la ficha van también como elementos (tipo DEC / PSET)."""
    eq = equipos_ficha(f, ix)["equipos"]
    els = [{"objeto_id": i["objeto"], "revision_semantica": semantica_registrada(i), "tipo": i["clase"],
            **({"version_v2": i["version_v2"]} if i.get("version_v2") else {})} for i in items_registro(f)]
    props = f.get("propuestas") if isinstance(f.get("propuestas"), dict) else {}
    els += [{"objeto_id": k, "tipo": "PSET" if k.startswith("PSET|") else "DEC"} for k in sorted(props)]
    return {"ficha_id": f["ficha_id"], "equipo": eq[0] if len(eq) == 1 else (eq or None), "emitida_en": f.get("generada"),
            "version_formato": f.get("formato") or FORMATO_FICHA, "elementos": els}


# 01/12/2026 (KQE v2, R2): ESTADO EFECTIVO de cada ficha para el registro de AWS (KQE#FICHA, kqe_fichas_registro), con sus fechas. Lo calcula
# el registro local (entregas con constancia, importaciones, retiradas), que es el único que las conoce.
ESTADOS_EFECTIVOS = ("PENDIENTE", "EMITIDA", "ENTREGADA", "RESPONDIDA", "RETIRADA", "EXPIRADA")


def estados_efectivos(registro, ix: Indice | None = None, regp=None) -> dict:
    """{ficha_id: {estado, estado_en, entregada_en?, respondida_en?, retirada_en?, motivo?}}. RETIRADA: retirada o no enviada (entrega con
    constancia) o sustituida por otra ficha; EXPIRADA: ya no le queda nada vigente (motivo RESUELTA_EN_KB si lo decidió una persona en la KB
    sin importar la ficha); RESPONDIDA: con importaciones; ENTREGADA: con constancia;
    si no, EMITIDA. Sin la KB (ix) no se sabe si expiró o se sustituyó: solo entregas, importaciones y retiradas."""
    ent = sorted((r for r in registro.entregas() if r.get("ficha_id")), key=lambda r: str(r.get("en") or ""))
    ultima, primera_entrega = {}, {}
    for r in ent:
        ultima[r["ficha_id"]] = r
        if r.get("estado") == "ENTREGADA":
            primera_entrega.setdefault(r["ficha_id"], r)
    imps = {}
    for x in sorted((x for x in registro.importaciones() if x.get("estado") != "ANULADA"), key=lambda x: str(x.get("importada_en") or "")):
        imps.setdefault(x.get("ficha_id"), x)
    base = estados_fichas(registro, ix, regp) if ix is not None else {}
    out = {}
    for f in registro.fichas():
        if not isinstance(f, dict) or not f.get("ficha_id"):
            continue
        fid = f["ficha_id"]
        e, imp, b = ultima.get(fid) or {}, imps.get(fid), (base.get(fid) or {}).get("estado")
        x = {"estado": "EMITIDA", "estado_en": f.get("generada")}
        if primera_entrega.get(fid):
            x["entregada_en"] = primera_entrega[fid].get("en")
        if imp:
            x["respondida_en"] = imp.get("importada_en")
        if e.get("estado") in ("RETIRADA", "NO_ENVIADA"):
            x.update(estado="RETIRADA", estado_en=e.get("en"), retirada_en=e.get("en"), motivo=e["estado"])
        elif b == "sustituida":
            x.update(estado="RETIRADA", motivo="SUSTITUIDA")
        elif imp:
            x.update(estado="RESPONDIDA", estado_en=imp.get("importada_en"), **({"motivo": "RESUELTA"} if b == "resuelta" else {}))
        elif b == "resuelta":                                    # lo decidió una persona en la KB (sin importar la ficha): ya no se espera nada
            x.update(estado="EXPIRADA", motivo="RESUELTA_EN_KB")
        elif b == "expirada":
            x.update(estado="EXPIRADA", motivo="SIN_PREGUNTAS_VIGENTES")
        elif e.get("estado") == "ENTREGADA":
            x.update(estado="ENTREGADA", estado_en=e.get("en"))
        out[fid] = {k: v for k, v in x.items() if v}
    return out


def kqe_sincronizacion(registro, ix: Indice | None = None, regp=None) -> list:
    """Los cuerpos de POST /api/kqe/fichas/sincronizar: un estado efectivo por ficha (solo ids, estados, fechas y un código de motivo)."""
    return [{"ficha_id": fid, **x} for fid, x in sorted(estados_efectivos(registro, ix, regp).items())]


def versiones_emision(f: dict) -> list:
    """Para el cambio de estado: por elemento, el `version_v2` que tenía al emitir (solo los que lo tienen)."""
    return [{"objeto_id": i["objeto"], "tipo": i["clase"], "version_v2": i["version_v2"]} for i in items_registro(f) if i.get("version_v2")]


def _ronda(ix: Indice, regp, equipos, conjunta, reglas, feedback, niveles, reenvio, filtros) -> dict:
    r = {"equipos": list(equipos), "conjunta": bool(conjunta)}
    try:
        sel = Seleccion.de(equipos=list(equipos) or None, conjunta=conjunta, **filtros)
        v = vista_politica(vista_f5(acotar(ix, sel, niveles), regp, reenvio), sel)
        ents, rels, filtro, pedidas = elegir(v, sel)
    except ErrorFicha as e:
        return {**r, "bloqueo": str(e)}
    red = filtro.get("redundancia") or {}
    ya = red.get("ya_enviadas") or {}
    pc = (regp or {}).get("por_clave") or {}
    pend = [(o, "ENT") for o in sorted(ents)] + [(o, "REL") for o in sorted(rels)]
    est = Counter(estado_pregunta(v, o, c, regp)[0] for o, c in pend)
    cards = tarjetas(v, ents, rels, pedidas)[0] if pend else {}
    ids = [c["id"] for c in cards.values() if elementos_tarjeta(c)]
    propios = set() if sel.conjunta else docs_de_equipos(v, sel)
    comp_pide = len(comparticion_tarjetas(v, ids, reglas, propios=propios)[1]) if ids and not sel.conjunta else 0
    comp_ya = sum(1 for d in getattr(v, "niveles_vigentes", None) or {} if propios is None or d in propios)
    corr, propias, _ = colocar_correcciones(v, ids, feedback, sel) if feedback else ({}, [], [])
    fbv = getattr(v, "fb_vigentes", None) or {}
    eqs = set(resolver_equipos(v, sel.equipos).values()) if sel.equipos else None
    corr_ya = sum(1 for x in feedback or [] if isinstance(x, dict) and x.get("id") in fbv and (eqs is None or eqs <= equipos_de_feedback(x)))
    puntos = [p for p in v.D.get("revision_humana") or [] if isinstance(p, dict) and (p.get("entidad_id") in v.ent or p.get("relacion_id") in v.rel)]
    agrupadas = sum(len(x) for x in (red.get("equivalentes") or {}).values())
    antes = len(pend) + len(ya) + agrupadas + len(red.get("equivalentes_confirmadas") or {}) + len(red.get("enlazadas") or {})
    ya_env = {o: q for o, q in ya.items() if q.get("estado") in ("EMITIDA", "ENTREGADA")}
    cuentas = {"puntos_revision_abiertos": len(puntos), "elementos_antes": antes, "elementos_despues": len(pend),
               "agrupadas": agrupadas, "equivalentes_a_confirmado": len(red.get("equivalentes_confirmadas") or {}),
               "enlazadas_a_enviadas": len(red.get("enlazadas") or {}), "ya_resueltas": sum(1 for q in ya.values() if q.get("estado") == "RESPONDIDA"),
               "ya_enviadas": len(ya_env), "ya_enviadas_entrega_consta": sum(1 for q in ya_env.values() if q.get("entrega") == "CONSTA"),
               "ya_enviadas_entrega_desconocida": sum(1 for q in ya_env.values() if q.get("entrega") != "CONSTA"),
               "nuevas": sum(1 for o, c in pend if f"{c}|{o}" not in pc), "pendientes_previas": sum(1 for o, c in pend if f"{c}|{o}" in pc),
               "dudas": sum(1 for o, c in pend if dudosa((v.ent if c == "ENT" else v.rel)[o])), "contradicciones": est.get("CONTRADICCION", 0),
               "cuarentena": est.get("CUARENTENA", 0), "tarjetas": len(cards), "comparticion_a_preguntar": comp_pide,
               "comparticion_ya_enviada": comp_ya, "correcciones_a_preguntar": sum(len(x) for x in corr.values()) + sum(len(p["correcciones"]) for p in propias),
               "correcciones_ya_enviadas": corr_ya}
    return {**r, "seleccion_txt": filtro.get("seleccion_txt") or "", "cuentas": cuentas, "politica_kqe": filtro.get("politica_kqe"),
            "ya_enviadas_por_ficha": dict(Counter(q.get("ficha_id") for q in ya.values()).most_common(20)),
            "avisos": list(filtro.get("avisos") or []) + list(red.get("avisos") or [])}


def previsualizar_ronda(ix: Indice, registro, equipos=None, conjunta=False, reglas=None, feedback=None, niveles=None, reenviar=None,
                        motivo_reenvio=None, **filtros) -> dict:
    """ANTES de una ronda real: por equipo (los indicados o, sin ninguno, cada equipo de la KB por separado), cuántos elementos se
    preguntarían sin el registro y cuántos con él (agrupados, ya resueltos, ya enviados, nuevos, correcciones, dudas…). No emite nada:
    ni ficheros, ni registro, ni marcas en la ingesta. La ficha conjunta solo con niveles efectivos 4 (si no, queda bloqueada)."""
    reenvio = reenvio_de(reenviar, motivo_reenvio)
    regp = preguntas_registro(registro, ix)
    rondas = [list(_lista(equipos))] if equipos else ([[t] for t in sorted({team_doc(d) for d in ix.doc.values()} - {""})] or [[]])
    out = [_ronda(ix, regp, eqs, conjunta and len(eqs) > 1, reglas, feedback, niveles, reenvio, filtros) for eqs in rondas]
    claves = sorted({k for x in out for k in x.get("cuentas") or {}})
    total = {k: sum((x.get("cuentas") or {}).get(k, 0) for x in out) for k in claves}
    fuera = [c for c in ix.D.get("conflictos_reconciliacion") or [] if isinstance(c, dict) and c.get("excluido")]
    return {"rondas": out, "total": total, "cuarentena_fuera_de_fichas": len(fuera),
            "registro": dict(Counter(q["estado"] for q in regp["por_clave"].values())), "emite": False}


def medicion(registro, ix: Indice) -> dict:
    """Medición de las fichas (plan v2.1 §6): puntos de revisión, preguntas emitidas y hechos únicos, preguntas eliminadas por redundancia,
    afirmaciones con respuesta propuesta por la IA y las que requieren al equipo, respuestas humanas (por grado) y correcciones aceptadas."""
    regp = preguntas_registro(registro, ix)
    fs = [f for f in registro.fichas() if isinstance(f, dict)]
    imps = [x for x in registro.importaciones() if x.get("estado") != "ANULADA"]
    qs = [q for q in regp["preguntas"] if q["clase"] in ("ENT", "REL")]
    red, lotes = Counter(), set()
    for f in fs:
        if f.get("lote") in lotes:
            continue
        lotes.add(f.get("lote"))
        r = (f.get("filtro") or {}).get("redundancia") or {}
        red.update({"ya_enviadas": len(r.get("ya_enviadas") or {}), "agrupadas": sum(len(v) for v in (r.get("equivalentes") or {}).values()),
                    "equivalentes_a_confirmado": len(r.get("equivalentes_confirmadas") or {}), "enlazadas_a_enviadas": len(r.get("enlazadas") or {})})
    afs = [a for f in fs for a in f.get("afirmaciones") or []]
    con_prop = sum(1 for a in afs if not a.get("clase") and a.get("revision") in REVISION_IA)
    resp = Counter()
    for x in imps:
        grado = (x.get("verificacion") or {}).get("grado") or "DECLARADA"
        hechas = [i for i in x.get("items") or [] if i.get("respuesta") not in (None, "", "SIN_REVISAR") and not i.get("equivalente_de")]
        resp["humanas_verificadas" if grado in ("SESION", "ATESTADA") else "declaradas_sin_verificar"] += len(hechas)
        if x.get("aplicaciones") and x.get("estado") in ("APLICADA", "APLICADA_EN_PARTE"):
            resp["correcciones_aceptadas"] += sum(1 for i in x.get("items") or [] if i.get("respuesta") in CON_CAMBIO and i.get("estado") == "OK")
        resp["propuestas_ia_cargadas"] += int(((x.get("procedencia") or {}).get("medicion") or {}).get("con_propuesta_ia") or 0)
    return {"puntos_revision": {"abiertos": len(ix.D.get("revision_humana") or []), "cerrados": len(ix.D.get("revision_cerrada") or [])},
            "fichas": len(fs), "preguntas_emitidas": len(qs), "hechos_unicos_preguntados": len({q["clave"] for q in qs}),
            "preguntas_repetidas": len(qs) - len({q["clave"] for q in qs}), "eliminadas_por_redundancia": dict(red),
            "afirmaciones": {"total": len(afs), "con_respuesta_propuesta_ia": con_prop, "requieren_al_equipo": len(afs) - con_prop,
                             "comparticion": sum(1 for a in afs if a.get("clase") == "comparticion"),
                             "correcciones_de_usuarios": sum(1 for a in afs if a.get("clase") == "correccion")},
            "respuestas": dict(resp), "preguntas_por_estado": dict(Counter(q["estado"] for q in regp["por_clave"].values())),
            "entrega": dict(Counter(q["entrega"] for q in regp["por_clave"].values() if q["estado"] in BLOQUEAN)), "aviso": AVISO_MEDICION_F5}
