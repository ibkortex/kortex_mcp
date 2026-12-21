"""02/12/2026: modo funcional de la ficha. La ficha que recibe un equipo la lee una persona de negocio que no conoce la base de conocimiento
ni sabe qué es una «entidad» o una «relación»: aquí están, sin dependencias del resto del paquete, las piezas de texto de ese modo (títulos
de sección, nombre del equipo, textos de la plantilla), la lista de jerga que no puede aparecer en lo que se redacta para el equipo y la
carga de la guía versionada para quien redacta las preguntas (prompts/ficha_funcional_v1.md). El JSON de respuestas, la importación y el
sello no dependen de nada de lo que hay aquí."""
from __future__ import annotations

import re
from pathlib import Path

VERSION_GUIA = "ficha-funcional/1"
FICHERO_GUIA = Path(__file__).resolve().parent / "prompts" / "ficha_funcional_v1.md"

# ---------------------------------------------------------------------------------------------------------------- jerga e ids
# Palabras que un equipo funcional no entiende. Solo las que no tienen un uso normal en el negocio: «relación», «modelo», «catálogo»,
# «extracción» o «tipo» no están (son palabras corrientes); la guía de redacción pide además evitarlas como objeto técnico.
_PALABRAS = re.compile(
    r"\b(?:entidad(?:es)?|knowledge\s*base|base\s+de\s+conocimiento|grafo|tarjetas?|fichas?|alias|nodos?|kqe|identificad[oa]s?|"
    r"se\s+identifican?\s+como|dato\s+estructurado|componente\s+de\s+software)\b", re.I)
_SIGLAS = re.compile(r"\b(?:KB|IA)\b")                       # distingue mayúsculas: «kb» o «ia» dentro de otra palabra no cuentan (\b)
_KORTEX = re.compile(r"\bKortex\b", re.I)
_IDS = re.compile(r"\b(?:ENT|REL|HK|EK)-[A-Za-z0-9][A-Za-z0-9_-]*|\bdec_[0-9a-f]{4,}|\b(?:PSET|DUP)\|[A-Za-z0-9_|:-]*|\bfb_[a-z0-9]{8,}|"
                  r"\bFR-[A-Z]-\d{6,}[A-Za-z0-9-]*|\bAF-\d{3}\b|\bG-[0-9a-f]{10}\b|\bR-[A-Z]{2,5}-[A-Z][A-Z0-9-]{2,}|\bCAUSA:|\bT-[A-Z][A-Z0-9-]{2,}")


_ENTRE_COMILLAS = re.compile(r"«[^»]{0,200}»|“[^”]{0,200}”")


def jerga_en(texto, permitir_kortex=False, nombres=()) -> list:
    """Las palabras de jerga e ids técnicos que hay en el texto (sin repetir, en orden de aparición). «Kortex» solo vale en las afirmaciones
    de compartición (permitir_kortex=True): en el resto, quien lee no sabe de dónde sale lo que se le cuenta. Los nombres propios no cuentan
    como jerga: lo que va entre «comillas» (un documento, un concepto) y los `nombres` que se pasan (el concepto de la tarjeta: «Entidad local»
    puede ser un nombre del negocio); los ids técnicos se buscan siempre, también entre comillas."""
    t = str(texto or "")
    limpio = _ENTRE_COMILLAS.sub(" ", t)
    for n in sorted((str(x) for x in nombres if x), key=len, reverse=True):
        limpio = re.sub(re.escape(n), " ", limpio, flags=re.I)
    pats = [_PALABRAS, _SIGLAS] + ([] if permitir_kortex else [_KORTEX])
    hallados = [(m.start(), m.group(0)) for p in pats for m in p.finditer(limpio)] + [(m.start(), m.group(0)) for m in _IDS.finditer(t)]
    return list(dict.fromkeys(x for _, x in sorted(hallados)))


def aviso_jerga(texto, hallados) -> str:
    return (f"el texto usa lenguaje técnico ({', '.join('«' + x + '»' for x in hallados[:5])}) en «{re.sub(r'[\r\n]+', ' ', str(texto))[:80]}»: "
            "escríbelo con las palabras del negocio (sin entidades, relaciones como objeto técnico, KB, fichas, tarjetas, alias, «identificado», "
            "ni ids como ENT-, REL-, dec_, PSET|, DUP|; «Kortex» solo en las afirmaciones de compartición)")


# ---------------------------------------------------------------------------------------------------------------- títulos de sección
GENERICO = "Otras dudas"
REPETIDA = "Una misma duda que se repite en varios conceptos"
CAUSAS = {"PROPOSE_MERGE_SAME_ENTITY": "Conceptos que parecen ser lo mismo con dos nombres",
          "DIFFERENT_OBJECT": "Conceptos que parecen distintos pero se han confundido",
          "REQUIERE_CONOCIMIENTO_HUMANO": "Dudas que solo vosotros podéis resolver",
          "DOC_SIN_EVIDENCIA": "Cosas que no aparecen claras en los documentos"}
CRITERIOS = {"R-ID-ALIAS-TIPO": "El nombre «{x}» se usa con sentidos distintos",
             "R-ID-ALIAS-COLISION": "El nombre «{x}» puede referirse a dos cosas"}
_CODIGO = re.compile(r"[A-Z][A-Z0-9]*(?:[_-][A-Z0-9]+)+")      # PROPOSE_FIX_RELATION, R-ID-ALIAS-X, EXPLICIT_STATEMENT…


def titulo_funcional(titulo) -> str:
    """El título de una sección tal y como lo da el agrupador («Criterio: R-ID-ALIAS-TIPO|crd», «Causa común: PROPOSE_MERGE_SAME_ENTITY»,
    el nombre de un concepto…) en una frase que entiende el equipo. Los nombres de concepto se dejan como están; cualquier código que no
    se conozca, y cualquier título con un id técnico, se convierte en una frase genérica sin código."""
    t = re.sub(r"\s+", " ", str(titulo or "")).strip()
    m = re.fullmatch(r"Criterio:\s*(.*)", t, re.S)
    if m:
        clave, _, x = m.group(1).strip().partition("|")
        clave, x = clave.strip(), x.strip()
        if clave in CRITERIOS and x and not _IDS.search(x):
            return CRITERIOS[clave].format(x=x)
        if _CODIGO.fullmatch(clave) or not clave or _IDS.search(m.group(1)):
            return REPETIDA
        return t                                                # un criterio con título humano («Criterio: SAP = ECC»): se queda
    m = re.fullmatch(r"Causa común:\s*(.*)", t, re.S)
    if m:
        return CAUSAS.get(m.group(1).strip(), GENERICO)
    if not t or _CODIGO.fullmatch(t) or _IDS.search(t):
        return GENERICO
    return t


def nombre_equipo(valor, nombres=None) -> str:
    """El equipo para una persona: el nombre oficial si la KB lo trae (nombres: {team_id: nombre}) o, del identificador (T-REDES), «Redes»."""
    v = str(valor or "").strip()
    n = (nombres or {}).get(v) or (nombres or {}).get(v.upper())
    if n:
        return str(n).strip()
    s = re.sub(r"^T[-_]", "", v, flags=re.I)
    s = re.sub(r"[-_]+", " ", s).strip()
    return (s[:1].upper() + s[1:].lower()) if s.isupper() or s.islower() else s


def titulo_ficha(equipos, preguntas, tema=None, parte=None) -> str:
    """«Validación funcional · Redes · 95 preguntas» (con un tema y su parte, si la ficha es de un solo tema)."""
    p = ["Validación funcional"]
    if equipos:
        p.append(" y ".join(equipos))
    if tema:
        p.append(tema)
    p.append(f"{preguntas} " + ("pregunta" if preguntas == 1 else "preguntas"))
    return " · ".join(p) + (f" (parte {parte[0]} de {parte[1]})" if parte and parte[1] > 1 else "")


# ---------------------------------------------------------------------------------------------------------------- textos de la plantilla
INTRO = ('<p class="intro">Hemos leído vuestra documentación y resumimos lo que entendemos. Decidnos si es correcto; si no lo es o falta algo, '
         'contadnos cómo es con vuestras palabras. Las preguntas marcadas como duda son las que no tenemos claras. Para cada pregunta elegid '
         '«Sí», «Parcialmente», «No» o «No lo sé»; si no es de vuestra área, «No es de mi ámbito».</p>')
INTRO_PROPIA = ('<p class="intro">Algunas personas nos han contado cómo son en realidad ciertas cosas. Decidnos si cada una es correcta; si no lo es '
                'o falta algo, contadnos cómo es con vuestras palabras.</p>')
CONJUNTA = ('<p class="intro"><b>Validación conjunta de {equipos}.</b> Recoge lo que respaldan los documentos de varios de estos equipos. '
            'Respondedla entre los equipos, poniéndoos de acuerdo; en «Tu equipo o ámbito» indicad qué equipos la habéis revisado. Lo que solo es '
            'de un equipo está en la validación de ese equipo.</p>')
NOTA_REVISOR = '<p class="nota">Sirven para saber quién responde; el equipo Kortex lo comprobará antes de registrar las respuestas.</p>'
LEAD = "Esto es lo que entendemos. ¿Es correcto?"
ETQ_DUDA = "Duda"
ETQ_COMPARTIR = "Compartir con otros equipos"
NOTA_COMPARTIR = "Es una decisión aparte: lo que respondáis a las demás preguntas no autoriza ni cambia lo que se puede contar a otros equipos."
DETALLE = "Detalle técnico (solo para el equipo Kortex)"
DETALLE_NOTA = ("Las respuestas a las preguntas de arriba confirman o corrigen estos datos de la base de conocimiento. No hace falta que los reviséis: "
                "los usa el equipo Kortex al registrar vuestras respuestas.")
CONTEXTO = "Más datos relacionados (contexto: no se responde aquí)"
APORTA = "Añadir algo que no aparece en los documentos"
APORTA_PH = "Se guardará como información aportada por vosotros, no como lo que dicen los documentos"
SIN_RESULTADOS = "No hay preguntas con ese filtro."
PIE = ('<div class="pie"><p>Vuestras respuestas se guardan en este navegador mientras trabajáis. Al terminar, pulsad <b>Descargar respuestas</b> y '
       'enviad el fichero que se descarga, sin modificarlo, al equipo Kortex. «Parcialmente» no da nada por bueno: queda pendiente de corregir.</p></div>')

EXTRA_CSS = (".afirm.comp{border-left:3px solid var(--p)}details.tecnico-ficha{margin-top:26px;border-top:1px solid var(--line);padding-top:6px}"
             "details.tecnico-ficha summary,details.debajo.tecnico summary{color:var(--muted)}"
             "details.debajo.tecnico{border-left:3px solid var(--line);padding-left:10px}")

# cambios sobre el código del navegador solo en la ficha funcional (el de la técnica no se toca: su huella está fijada en las pruebas)
CAMBIOS_SCRIPT = ((" afirmaciones respondidas'", " preguntas respondidas'"),
                  (" excepciones':''", " correcciones puntuales':''"),
                  (" excepciones necesitan un dato (qué cambiar o el tipo correcto)'", " correcciones puntuales necesitan un dato (qué cambiar o el tipo correcto)'"),
                  (" afirmaciones sin responder'", " preguntas sin responder'"),
                  (" afirmaciones con «Parcialmente» o «No» no dicen cómo es'", " preguntas con «Parcialmente» o «No» no dicen cómo es'"),
                  ("Ese fichero es de otra ficha (", "Ese fichero es de otra validación ("))


def script_funcional(script: str) -> str:
    out = script
    for a, b in CAMBIOS_SCRIPT:
        if a not in out:
            raise AssertionError(f"el código del navegador ya no contiene {a}")
        out = out.replace(a, b)
    return out


# ---------------------------------------------------------------------------------------------------------------- guía de redacción versionada
def guia_redaccion() -> str:
    """El texto de prompts/ficha_funcional_v1.md (la guía para quien redacta las preguntas)."""
    try:
        return FICHERO_GUIA.read_text(encoding="utf-8")
    except OSError:
        return ""
