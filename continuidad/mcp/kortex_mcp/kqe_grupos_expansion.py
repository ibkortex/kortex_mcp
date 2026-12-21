"""KQE · ronda 8: expansión DETERMINISTA del resultado de un grupo DUP a resultados por par (kortex-kqe/result/1, campo opcional `grupos_dup`).

Módulo PURO (sin imports de kbweb ni del MCP): el MCP lleva una COPIA EXACTA (mcp/kortex_mcp/kqe_grupos_expansion.py; lo comprueba
test_kqe_r8_grupos_dup.py) para validar antes de enviar, y el servidor (kqe_orquestador.enviar_resultado) expande antes de verificar, así
que VERIFY, APPLY, propuestas, cobertura y KQE#Q siguen viendo un resultado por objetivo, como siempre. Contrato: docs/kqe/CONTRATO_KQE.md §14.

Resultado de un grupo (lo escribe el revisor; el paquete trae `grupos_dup` con sus miembros, representados, pares y avisos):
    "grupos_dup": [{
        "grupo_id": "G-…",                                    # el del paquete
        "identidades": [                                       # cada miembro del grupo en UNA identidad o en sin_decidir
            {"miembros": [{"id": "EK-a", "evidence_refs": ["ev-1"]}, {"id": "EK-b", "evidence_refs": ["ev-4", "I-…"]}],
             "conservar": "EK-a",                              # opcional (la política corrige la superviviente igual)
             "rationale": "…"},
            {"miembros": [{"id": "EK-c", "evidence_refs": ["ev-7"]}], "rationale": "otra cadena"}],
        "sin_decidir": [{"id": "EK-d", "missing_evidence": ["…"]}],
        "diagnostico": "CITA_CORRECTA", "nivel_investigacion": "DOCUMENTO", "rationale": "…"}]

Expansión de cada par DUP|x|y del grupo que NO tenga ya un resultado explícito (lo explícito manda: retrocompatible con la revisión por pares):
  · x o y (o quien los representa) en sin_decidir                → INSUFFICIENT / INSUFFICIENT_EVIDENCE.
  · misma identidad (≥ 2 miembros) y CADA uno con evidencia PROPIA → PROPOSE_CHANGE / PROPOSE_MERGE_SAME_ENTITY, FUSIONAR {conservar, absorber}.
    Evidencia propia = refs de la ficha de ese miembro en el paquete o refs I-… de la investigación de ESTE trabajo; si el grupo trae
    evidencias_plantilla, al menos una ref de cada miembro tiene que NO serlo. Si falla → INSUFFICIENT (nunca una fusión transitiva sin evidencia).
  · identidades distintas                                        → NOT_SUPPORTED / DIFFERENT_OBJECT.
Un representado (misma identidad que su miembro por una regla determinista del triaje) se decide con su miembro.

Cierre KQE (A2, decisión par a par dentro del grupo): `fusiones_sin_evidencia` aplica la misma regla de evidencia propia a una fusión
EXPLÍCITA por par (lo explícito manda, así que sin ella la saltaba) e `identidades_incoherentes` señala las identidades cuya justificación
nombra a un miembro puesto en otra. Las usa el revisor antes de enviar; validar y expandir_resultado no cambian."""
from __future__ import annotations

import copy

SCHEMA_GRUPO = "kqe-grupos-dup/1"
DIAG_FUSION = ("CITA_CORRECTA", "CITA_INSUFICIENTE_DOC_RESPALDA", "CITA_INCORRECTA", "AFIRMACION_INCORRECTA")
DIAG_DISTINTAS = ("AFIRMACION_INCORRECTA", "CITA_INCORRECTA", "DOC_SIN_EVIDENCIA")
DIAG_SIN = ("REQUIERE_CONOCIMIENTO_HUMANO", "DOC_SIN_EVIDENCIA", "CITA_INCORRECTA")
DIAGNOSTICOS = ("CITA_CORRECTA", "AFIRMACION_INCORRECTA", "CITA_INCORRECTA", "CITA_INSUFICIENTE_DOC_RESPALDA", "DOC_SIN_EVIDENCIA",
                "CONTRADICE_OTRA_FUENTE", "REQUIERE_CONOCIMIENTO_HUMANO")
NIVELES = ("CITA", "VECINOS", "SECCION", "DOCUMENTO", "RELACIONADOS")
CAMPOS_GRUPO = ("grupo_id", "identidades", "sin_decidir", "diagnostico", "nivel_investigacion", "rationale", "missing_evidence")
MAX_RATIONALE = 400
MAX_GRUPOS = 20


def _txt(v, n) -> str:
    s = " ".join(str(v or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _grupos_paquete(paquete: dict) -> dict:
    return {str(g.get("grupo_id")): g for g in (paquete or {}).get("grupos_dup") or [] if isinstance(g, dict) and g.get("grupo_id")}


def validar(paquete: dict, resultado: dict, inv_refs=()) -> list:
    """Errores de `grupos_dup` frente al paquete (lista vacía = se puede expandir). Solo ids y campos en los mensajes."""
    err = []
    gs = resultado.get("grupos_dup") if isinstance(resultado, dict) else None
    if gs is None:
        return []
    if not isinstance(gs, list) or not 1 <= len(gs) <= MAX_GRUPOS:
        return [f"grupos_dup tiene que ser una lista de 1–{MAX_GRUPOS} grupos del paquete."]
    del_paq = _grupos_paquete(paquete)
    if not del_paq:
        return ["grupos_dup: este paquete no trae grupos (revisa los pares uno a uno en results)."]
    refs_paq = {str(e.get("ref")) for e in (paquete or {}).get("evidence") or [] if isinstance(e, dict)} | {str(r) for r in inv_refs or ()}
    vistos = set()
    for i, g in enumerate(gs):
        donde = f"grupos_dup[{i}]"
        if not isinstance(g, dict):
            err.append(f"{donde} tiene que ser un objeto.")
            continue
        for k in g:
            if k not in CAMPOS_GRUPO:
                err.append(f"{donde}: campo no admitido «{_txt(k, 40)}» (admite {', '.join(CAMPOS_GRUPO)}).")
        gid = str(g.get("grupo_id") or "")
        if gid not in del_paq:
            err.append(f"{donde}: grupo_id «{_txt(gid, 40)}» no es un grupo del paquete.")
            continue
        if gid in vistos:
            err.append(f"{donde}: grupo repetido.")
            continue
        vistos.add(gid)
        pg = del_paq[gid]
        miembros = {str(m.get("id")): list(m.get("evidence_refs") or []) for m in pg.get("miembros") or [] if isinstance(m, dict)}
        puestos = []
        ids = g.get("identidades") if isinstance(g.get("identidades"), list) else None
        if ids is None:
            err.append(f"{donde}: falta identidades (lista; un miembro distinto de todos va solo en su identidad).")
            ids = []
        for j, ident in enumerate(ids):
            dj = f"{donde}.identidades[{j}]"
            ms = ident.get("miembros") if isinstance(ident, dict) else None
            if not isinstance(ms, list) or not ms:
                err.append(f"{dj}: miembros tiene que ser una lista no vacía de {{id, evidence_refs}}.")
                continue
            ids_j = []
            for m in ms:
                mid = str((m or {}).get("id") or "") if isinstance(m, dict) else str(m or "")
                if mid not in miembros:
                    err.append(f"{dj}: «{_txt(mid, 40)}» no es miembro del grupo (los representados se deciden con su miembro).")
                    continue
                ids_j.append(mid)
                refs = (m or {}).get("evidence_refs") if isinstance(m, dict) else None
                if refs is not None and (not isinstance(refs, list) or any(str(r) not in refs_paq for r in refs)):
                    err.append(f"{dj}: evidence_refs de {mid} fuera del paquete o de la investigación de este trabajo.")
            puestos += ids_j
            if isinstance(ident, dict) and ident.get("conservar") is not None and str(ident["conservar"]) not in ids_j:
                err.append(f"{dj}: conservar tiene que ser uno de sus miembros.")
            if isinstance(ident, dict) and ident.get("rationale") is not None and len(str(ident["rationale"])) > MAX_RATIONALE:
                err.append(f"{dj}: rationale de más de {MAX_RATIONALE} caracteres.")
        for m in g.get("sin_decidir") or []:
            mid = str((m or {}).get("id") or "") if isinstance(m, dict) else str(m or "")
            if mid not in miembros:
                err.append(f"{donde}.sin_decidir: «{_txt(mid, 40)}» no es miembro del grupo.")
            puestos.append(mid)
        rep = sorted({x for x in puestos if puestos.count(x) > 1})
        if rep:
            err.append(f"{donde}: miembros en más de una identidad: {', '.join(rep[:5])}.")
        faltan = sorted(set(miembros) - set(puestos))
        if faltan:
            err.append(f"{donde}: faltan {len(faltan)} miembros (cada uno en una identidad o en sin_decidir): {', '.join(faltan[:5])}.")
        if g.get("diagnostico") is not None and g["diagnostico"] not in DIAGNOSTICOS:
            err.append(f"{donde}: diagnostico no existe ({', '.join(DIAGNOSTICOS)}).")
        if g.get("nivel_investigacion") is not None and g["nivel_investigacion"] not in NIVELES:
            err.append(f"{donde}: nivel_investigacion no existe ({', '.join(NIVELES)}).")
        if g.get("rationale") is not None and len(str(g["rationale"])) > MAX_RATIONALE:
            err.append(f"{donde}: rationale de más de {MAX_RATIONALE} caracteres.")
    return err[:30]


def expandir_resultado(paquete: dict, resultado: dict, inv_refs=()) -> tuple[dict, list]:
    """(resultado expandido SIN `grupos_dup`, errores). Con errores, el resultado se devuelve sin tocar. Sin `grupos_dup`, sin cambios."""
    if not isinstance(resultado, dict) or "grupos_dup" not in resultado:
        return resultado, []
    err = validar(paquete, resultado, inv_refs)
    if err:
        return resultado, err
    out = copy.deepcopy({k: v for k, v in resultado.items() if k != "grupos_dup"})
    res = list(out.get("results") or [])
    hechos = {str(x.get("target_id")) for x in res if isinstance(x, dict)}
    targets = {str(t.get("target_id")): t for t in (paquete or {}).get("targets") or [] if isinstance(t, dict)}
    del_paq = _grupos_paquete(paquete)
    inv = {str(r) for r in inv_refs or ()}
    for g in resultado["grupos_dup"]:
        pg = del_paq[str(g["grupo_id"])]
        propias = {str(m.get("id")): {str(r) for r in m.get("evidence_refs") or []} for m in pg.get("miembros") or []}
        plantilla = {str(r) for r in pg.get("evidencias_plantilla") or []}
        representa = {str(k): str(v) for k, v in (pg.get("representados") or {}).items()}
        ident_de, refs_de, sin, conservar_de, motivo_de = {}, {}, {}, {}, {}
        for j, ident in enumerate(g.get("identidades") or []):
            ms = [m if isinstance(m, dict) else {"id": m} for m in ident.get("miembros") or []]
            for m in ms:
                mid = str(m["id"])
                ident_de[mid] = j
                refs_de[mid] = [str(r) for r in m.get("evidence_refs") or []]
            conservar_de[j] = str(ident["conservar"]) if ident.get("conservar") else None
            motivo_de[j] = ident.get("rationale")
        tam = _tam(ident_de)
        for m in g.get("sin_decidir") or []:
            mid = str(m.get("id") if isinstance(m, dict) else m)
            sin[mid] = [str(x) for x in ((m.get("missing_evidence") if isinstance(m, dict) else None) or [])][:10]
        diag = g.get("diagnostico")
        nivel = g.get("nivel_investigacion") or "CITA"
        base = _txt(g.get("rationale"), 300)
        for pid in pg.get("pares") or []:
            pid = str(pid)
            if pid in hechos or pid not in targets or pid.count("|") != 2:
                continue
            _, x, y = pid.split("|")
            mx, my = representa.get(x, x), representa.get(y, y)
            ver = int(targets[pid].get("version") or 0)
            pre = f"[grupo {g['grupo_id']}] "
            if mx in sin or my in sin or mx not in ident_de or my not in ident_de:
                faltan = (sin.get(mx) or []) + (sin.get(my) or [])
                res.append({"target_id": pid, "target_version": ver, "outcome": "INSUFFICIENT", "reason_code": "INSUFFICIENT_EVIDENCE",
                            "evidence_refs": _refs(refs_de, mx, my), "rationale": _txt(pre + (base or "miembro sin decidir en el grupo"), MAX_RATIONALE),
                            "missing_evidence": faltan[:10] or [f"evidencia propia que decida {mx if mx in sin else my}"],
                            "proposed_operation": None, "diagnostico": diag if diag in DIAG_SIN else "REQUIERE_CONOCIMIENTO_HUMANO",
                            "nivel_investigacion": nivel})
                continue
            jx, jy = ident_de[mx], ident_de[my]
            if jx == jy and mx != my and tam[jx] >= 2 or (mx == my and tam[jx] >= 1):
                motivo = _sin_evidencia_propia(mx, my, refs_de, propias, plantilla, inv)
                if motivo:
                    res.append({"target_id": pid, "target_version": ver, "outcome": "INSUFFICIENT", "reason_code": "INSUFFICIENT_EVIDENCE",
                                "evidence_refs": _refs(refs_de, mx, my), "rationale": _txt(pre + motivo, MAX_RATIONALE),
                                "missing_evidence": [motivo[:200]], "proposed_operation": None,
                                "diagnostico": "REQUIERE_CONOCIMIENTO_HUMANO", "nivel_investigacion": nivel})
                    continue
                c = conservar_de.get(jx)
                conservar = x if c in (None, mx) or c not in (mx, my) else y
                res.append({"target_id": pid, "target_version": ver, "outcome": "PROPOSE_CHANGE", "reason_code": "PROPOSE_MERGE_SAME_ENTITY",
                            "evidence_refs": _refs(refs_de, mx, my), "rationale": _txt(pre + (motivo_de.get(jx) or base or "misma identidad"), MAX_RATIONALE),
                            "missing_evidence": [], "proposed_operation": {"op": "FUSIONAR", "args": {"conservar": conservar, "absorber": [y if conservar == x else x]}},
                            "diagnostico": diag if diag in DIAG_FUSION else "CITA_CORRECTA", "nivel_investigacion": nivel})
            else:
                res.append({"target_id": pid, "target_version": ver, "outcome": "NOT_SUPPORTED", "reason_code": "DIFFERENT_OBJECT",
                            "evidence_refs": _refs(refs_de, mx, my),
                            "rationale": _txt(pre + (motivo_de.get(jx) or motivo_de.get(jy) or base or "identidades distintas en el grupo"), MAX_RATIONALE),
                            "missing_evidence": [], "proposed_operation": None,
                            "diagnostico": diag if diag in DIAG_DISTINTAS else "AFIRMACION_INCORRECTA", "nivel_investigacion": nivel})
            hechos.add(pid)
    out["results"] = res
    return out, []


def _tam(ident_de: dict) -> dict:
    n: dict = {}
    for _m, j in ident_de.items():
        n[j] = n.get(j, 0) + 1
    return n


def _refs(refs_de: dict, a: str, b: str) -> list:
    return list(dict.fromkeys((refs_de.get(a) or []) + (refs_de.get(b) or [])))[:40]


def _sin_evidencia_propia(a: str, b: str, refs_de: dict, propias: dict, plantilla: set, inv: set) -> str | None:
    """Motivo por el que una fusión no se puede proponer (o None): cada miembro necesita al menos una ref PROPIA (de su ficha o de la
    investigación de este trabajo) que no sea una frase de plantilla."""
    for m in dict.fromkeys((a, b)):
        suyas = [r for r in refs_de.get(m) or [] if r in (propias.get(m) or set()) or r in inv or r.startswith("I-")]
        if not suyas:
            return f"{m}: sin evidencia propia que lo sostenga en la identidad (no se fusiona por transitividad)"
        if plantilla and all(r in plantilla for r in suyas):
            return f"{m}: su única evidencia es una frase de plantilla repetida en otras cadenas (hace falta otra evidencia)"
    return None


# ======================================================================= cierre KQE (A2): decisión par a par dentro del grupo
# Funciones de consulta para el revisor (worker o MCP). NO cambian validar ni expandir_resultado (el servidor expande igual que antes).
def _indice_pares(paquete: dict) -> dict:
    return {str(p): pg for pg in _grupos_paquete(paquete).values() for p in pg.get("pares") or []}


def fusiones_sin_evidencia(paquete: dict, results: list, inv_refs=()) -> dict:
    """{par: motivo} de los resultados EXPLÍCITOS de pares de grupo con FUSIONAR que no tienen evidencia propia de cada miembro: la misma regla
    que la expansión aplica a una identidad del grupo (_sin_evidencia_propia), con las refs del par repartidas a cada miembro (una ref es
    propia de un miembro si es de su ficha, o de su miembro si es un representado; una I-… de este trabajo cuenta para los dos). Lo explícito
    manda en el servidor, así que sin esta regla una fusión por par se saltaba la protección del grupo."""
    idx = _indice_pares(paquete)
    inv = {str(r) for r in inv_refs or ()}
    out = {}
    for x in results or []:
        pid = str((x or {}).get("target_id"))
        pg = idx.get(pid)
        op = (x or {}).get("proposed_operation") if isinstance((x or {}).get("proposed_operation"), dict) else {}
        if pg is None or x.get("outcome") != "PROPOSE_CHANGE" or op.get("op") != "FUSIONAR" or pid.count("|") != 2:
            continue
        _, a, b = pid.split("|")
        propias = {str(m.get("id")): {str(r) for r in m.get("evidence_refs") or []} for m in pg.get("miembros") or [] if isinstance(m, dict)}
        representa = {str(k): str(v) for k, v in (pg.get("representados") or {}).items()}
        plantilla = {str(r) for r in pg.get("evidencias_plantilla") or []}
        refs = [str(r) for r in x.get("evidence_refs") or []]
        refs_de = {m: [r for r in refs if r in (propias.get(m) or set()) | (propias.get(representa.get(m, m)) or set()) or r.startswith("I-")]
                   for m in (a, b)}
        motivo = _sin_evidencia_propia(a, b, refs_de, {m: set(refs_de[m]) for m in (a, b)}, plantilla, inv)
        if motivo:
            out[pid] = motivo
    return out


def identidades_incoherentes(paquete: dict, grupos: list) -> list:
    """[(grupo_id, id)] de las identidades cuya justificación nombra a un miembro que el revisor ha puesto en OTRA identidad del mismo grupo
    (en E1, «son el mismo objeto» con los miembros en identidades distintas daba NOT_SUPPORTED). Es una pregunta para el revisor, no un error:
    nombrar a otro miembro para distinguirlo también es legítimo."""
    del_paq = _grupos_paquete(paquete)
    out = []
    for g in grupos or []:
        if not isinstance(g, dict) or str(g.get("grupo_id")) not in del_paq:
            continue
        ids = [i for i in g.get("identidades") or [] if isinstance(i, dict)]
        de = {}
        for j, ident in enumerate(ids):
            for m in ident.get("miembros") or []:
                de[str(m.get("id") if isinstance(m, dict) else m)] = j
        for j, ident in enumerate(ids):
            txt = str(ident.get("rationale") or "")
            for mid, k in de.items():
                if k != j and mid and mid in txt and (str(g["grupo_id"]), mid) not in out:
                    out.append((str(g["grupo_id"]), mid))
    return out
