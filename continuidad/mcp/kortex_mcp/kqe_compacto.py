"""KQE · constructor del paquete COMPACTO para el revisor (ronda 6, 06/12/2026). Módulo PURO (solo la biblioteca estándar) y COPIA IDÉNTICA en
kbweb/api/kqe_compacto.py y mcp/kortex_mcp/kqe_compacto.py (el MCP se distribuye sin kbweb; test_kqe_ronda6_compacto.py comprueba que los dos
ficheros son iguales byte a byte). Lo usan kqe_reclamar del MCP (revisor local) y el revisor autónomo en AWS para sus llamadas a modelos.

El paquete kortex-kqe/work/1 en texto denso y COMPLETO: todos los objetivos, las evidencias con su extracto entero, el contexto y las
decisiones humanas; sin claves JSON repetidas, sin escapes y sin la huella de cada evidencia (la comprueba el servidor). Un extracto idéntico
a otro anterior se cita por su ref en vez de repetirse. Nada se recorta: si no cabe en una página, se parte ENTRE bloques (nunca dentro de una
evidencia ni de un objetivo).

    compacto(paq) -> str                         todo el paquete en una cadena
    paginas(paq, max_caracteres=40_000) -> list  el mismo texto partido en páginas (cada una ≤ max_caracteres salvo un bloque que solo ya pase)
    plantilla_resultado(paq) -> str              el kortex-kqe/result/1 a rellenar, en una línea

Medido en la ronda 5 (03 R5.9): el paquete en JSON con las instrucciones (≈ 50.000 caracteres) pasaba del límite de salida de Claude Code
(50.000 caracteres o 25.000 tokens por resultado de herramienta), se guardaba en un fichero y el revisor lo leía otra vez con Read: el
paquete entraba DOS veces en el contexto. Compacto y paginado por debajo de ese límite, entra una sola vez."""
from __future__ import annotations

import json

VERSION = "kqe-compacto/1"
SCHEMA_RESULT = "kortex-kqe/result/1"
INSTRUCCIONES_VERSION = "kqe-revisor/3"
OUTCOMES = ("SUPPORTED", "NOT_SUPPORTED", "CONFLICT", "INSUFFICIENT", "PROPOSE_CHANGE", "NO_ACTION")
MAX_PAGINA = 40_000                  # caracteres por página: por debajo de los 50.000 a partir de los que Claude Code saca el resultado a un fichero
_SALTO = " ⏎ "
_TOP_CONOCIDOS = {"schema", "run_id", "work_id", "base_generation", "manifest_hash", "policy_version", "instrucciones_version", "scope", "equipos",
                  "limites", "targets", "evidence", "contexto", "decisiones_humanas", "permitted_outcomes"}


def _j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)


def _plano(v) -> str:
    if isinstance(v, bool):
        return "sí" if v else "no"
    if isinstance(v, list):
        return ", ".join(_plano(x) for x in v)
    if isinstance(v, dict):
        return _j(v)
    return _SALTO.join(" ".join(linea.split()) for linea in str(v).splitlines() if linea.strip())


def _resto(d: dict, omitir) -> str:
    return " · ".join(f"{k} {_plano(v)}" for k, v in d.items() if k not in omitir and v not in (None, "", [], {}))


def secciones(paq: dict) -> list:
    """[(título de sección o None, [bloques])]: la cabecera, los objetivos (uno por bloque), las evidencias (una por bloque), el contexto y las
    decisiones humanas. Unir los bloques con «\\n» y las secciones con «\\n\\n» da compacto(paq)."""
    cab = [f"manifest_hash {paq.get('manifest_hash')} · base_generation {paq.get('base_generation')}"
           + (f" · equipos {_plano(paq.get('equipos'))}" if paq.get("equipos") else "")]
    perm = paq.get("permitted_outcomes")
    if isinstance(perm, list) and perm and set(perm) != set(OUTCOMES):
        cab.append("Outcomes permitidos en este paquete: " + ", ".join(map(str, perm)))
    otros = {k: v for k, v in paq.items() if k not in _TOP_CONOCIDOS}
    if otros:
        cab.append(_resto(otros, ()))
    out = [(None, ["\n".join(cab)])]
    ts = [x for x in paq.get("targets") or [] if isinstance(x, dict)]
    bl = []
    for x in ts:
        lin = [f"[{x.get('target_id')} v{x.get('version')}] {_plano(x.get('claim') or '—')}"]
        extra = [f"evidencias {_plano(x.get('evidence_refs')) or '—'}"] + ([f"hallazgos {_plano(x.get('finding_refs'))}"] if x.get("finding_refs") else [])
        al = x.get("alcance") if isinstance(x.get("alcance"), dict) else None
        if al and int(al.get("revisados") or 0) < int(al.get("totales") or 0):   # INC (§13.11): el paquete no trae todos los objetos de la propuesta
            extra.append(f"REVISIÓN PARCIAL ({al.get('revisados')} de {al.get('totales')} objetos de la propuesta van en este paquete: "
                         "no la des por respaldada; di INSUFFICIENT o PROPOSE_CHANGE si lo que falta importa)")
        r = _resto(x, ("target_id", "version", "claim", "evidence_refs", "finding_refs", "alcance"))
        lin.append("  " + " · ".join(extra + ([r] if r else [])))
        bl.append("\n".join(lin))
    out.append((f"OBJETIVOS ({len(ts)}) · en el resultado, uno por objetivo con este id y versión:", bl))
    evs = [x for x in paq.get("evidence") or [] if isinstance(x, dict)]
    bl, vistos = [], {}
    for x in evs:
        r = _resto(x, ("ref", "doc_id", "version", "excerpt", "content_hash"))
        lin = [f"[{x.get('ref')}] {x.get('doc_id')} v{x.get('version')}" + (f" · {r}" if r else "")]
        ex = _plano(x.get("excerpt") or "")
        if not ex:
            lin.append("  (sin extracto)")
        elif ex in vistos:
            lin.append(f"  = el mismo extracto que {vistos[ex]}")
        else:
            vistos[ex] = x.get("ref")
            lin.append(f"  «{ex}»")
        bl.append("\n".join(lin))
    out.append((f"EVIDENCIAS ({len(evs)}):", bl))
    cx = [x for x in paq.get("contexto") or [] if isinstance(x, dict)]
    if cx:
        bl = []
        for x in cx:
            r = _resto(x, ("id", "version"))
            bl.append(f"[{x.get('id')} v{x.get('version')}]" + (f" {r}" if r else ""))
        out.append((f"CONTEXTO ({len(cx)}; no son objetivos ni evidencia):", bl))
    dh = [x for x in paq.get("decisiones_humanas") or [] if isinstance(x, dict)]
    if dh:
        bl = []
        for x in dh:
            r = _resto(x, ("objeto", "accion", "grado"))
            bl.append(f"{x.get('objeto') or '(objetivo del paquete)'}: {x.get('accion')}" + (f" ({x.get('grado')})" if x.get("grado") else "")
                      + (f" · {r}" if r else ""))
        out.append((f"DECISIONES HUMANAS ({len(dh)}; se protegen):", bl))
    return out


def compacto(paq: dict) -> str:
    """El paquete en texto denso y COMPLETO (ver el módulo)."""
    return "\n\n".join("\n".join(([t] if t else []) + bl) for t, bl in secciones(paq))


def paginas(paq: dict, max_caracteres: int = MAX_PAGINA, primera: int | None = None) -> list:
    """compacto(paq) partido en páginas de como mucho `max_caracteres` (la primera, de como mucho `primera` si se da: p. ej. la que va con la
    cabecera y las instrucciones). Solo se parte entre bloques: un objetivo, una evidencia o una fila de contexto nunca se cortan (un bloque que
    solo ya pase del tope va en su propia página). Una sección que sigue en la página siguiente repite su título con «(sigue)». Con una sola
    página, el texto es exactamente compacto(paq)."""
    tope = max(1000, int(max_caracteres or MAX_PAGINA))
    out: list = []
    pag: list = []                                                   # [[título, [bloques]], …] de la página en curso
    n = 0

    def limite() -> int:
        return max(1000, int(primera)) if primera and not out else tope

    def cerrar():
        nonlocal pag, n
        if pag:
            out.append("\n\n".join("\n".join(([t] if t else []) + bs) for t, bs in pag))
        pag, n = [], 0

    for titulo, bl in secciones(paq):
        abierta, sigue = False, False
        for b in (bl if bl else [None]):
            while True:
                t = (titulo + (" (sigue)" if sigue else "")) if titulo else None
                if abierta:
                    add = len(b) + 1
                else:
                    add = (2 if pag else 0) + (len(t) if t else 0) + ((len(b) + (1 if t else 0)) if b is not None else 0)
                if pag and n + add > limite():
                    sigue = sigue or abierta
                    cerrar()
                    abierta = False
                    continue
                break
            if not abierta:
                pag.append([t, []])
                abierta = True
            if b is not None:
                pag[-1][1].append(b)
            n += add
    cerrar()
    return out or [""]


def plantilla_resultado(paq: dict) -> str:
    """El resultado a rellenar en una línea (los ids y versiones están en OBJETIVOS)."""
    ts = [x for x in paq.get("targets") or [] if isinstance(x, dict)]
    uno = ts[0] if ts else {}
    return ('{"schema":"' + SCHEMA_RESULT + '","run_id":"' + str(paq.get("run_id")) + '","work_id":"' + str(paq.get("work_id"))
            + '","manifest_hash":"' + str(paq.get("manifest_hash")) + '","results":[{"target_id":"' + str(uno.get("target_id"))
            + '","target_version":' + str(uno.get("version")) + ',"outcome":…,"reason_code":…,"evidence_refs":[…],"rationale":"…",'
            + '"missing_evidence":[],"proposed_operation":null,"diagnostico":…,"nivel_investigacion":…}, … uno por cada uno de los '
            + str(len(ts)) + ' objetivos],"instrucciones_version":"' + INSTRUCCIONES_VERSION + '"}')
