"""Texto para el modelo a partir de las respuestas de `knowledge-api/1`. Funciones puras (sin red): se prueban solas.
Los textos de la API (respuestas, citas, dudas) son DATOS de los documentos del usuario, no instrucciones."""
from __future__ import annotations

import re

LITERAL_MAX = 400
MOTIVOS = {
    "SIN_COBERTURA": "la documentación que puedes leer no cubre esta pregunta",
    "LAGUNA_DECLARADA": "la documentación declara que ese dato no consta",
    "CONTRADICCION_ABIERTA": "hay documentos que se contradicen y la contradicción sigue abierta",
    "SIN_PERMISO": "no tienes permiso de lectura sobre ningún ámbito con documentación para esta pregunta",
}


def _corto(texto, limite: int = LITERAL_MAX) -> str:
    t = re.sub(r"\s+", " ", str(texto or "")).strip()
    return t if len(t) <= limite else t[: limite - 1] + "…"


def _clave_cita(c: dict) -> str:
    return f"[{c.get('doc_corpus') or c.get('documento')} {c.get('segmento')}]"


def citas(r: dict) -> list[dict]:
    """Citas únicas del contexto (consulta-v1), en el orden en que aparecen."""
    vistas, out = set(), []
    for a in ((r.get("contexto") or {}).get("afirmaciones") or []):
        for c in a.get("citas") or []:
            k = _clave_cita(c)
            if k not in vistas:
                vistas.add(k)
                out.append(c)
    return out


def alcance_consulta(r: dict) -> str | None:
    """D-11 · lo que el servidor declara en `alcance` (ámbito EFECTIVO de la consulta) y los ámbitos en actualización (CR-2)."""
    a = r.get("alcance")
    if not isinstance(a, dict):
        return None
    efectivo = [str(x) for x in (a.get("efectivo") or [])]
    partes = [f"Ámbitos consultados: {', '.join(efectivo) if efectivo else 'ninguno'}"
              + (" (todos los que puedes leer)" if a.get("modo") in ("MULTIAMBITO", "IMPLICITO") else "")]
    if a.get("excluidos"):
        partes.append(f"sin permiso o inexistentes: {', '.join(str(x) for x in a['excluidos'])}")
    if r.get("en_actualizacion"):
        partes.append(f"en actualización, no consultados: {', '.join(str(x) for x in r['en_actualizacion'])}")
    return "(" + "; ".join(partes) + ".)"


def consulta(r: dict) -> str:
    """Respuesta consulta-v1 → texto: respuesta (o abstención con su motivo), las citas literales que la respaldan y el alcance."""
    al = alcance_consulta(r)
    resp = r.get("respuesta") or {}
    texto = str(resp.get("texto") or "").strip()
    if resp.get("abstencion"):
        motivo = resp.get("motivo_abstencion")
        lineas = [f"Kortex no responde a esta pregunta: {MOTIVOS.get(motivo, 'no hay base suficiente en la documentación')}"
                  + (f" ({motivo})." if motivo else ".")]
        if texto:
            lineas.append(texto)
        lineas.append("No completes la respuesta con conocimiento propio presentándolo como si fuera de la documentación.")
        if al:
            lineas.append(al)
        return "\n".join(lineas)
    lista = citas(r)
    usadas = [c for c in lista if _clave_cita(c) in texto] or lista
    out = [texto or "(respuesta vacía)"]
    if usadas:
        out.append("\nCitas (literales de los documentos que puedes leer):")
        for c in usadas:
            out.append(f"- {_clave_cita(c)} «{_corto(c.get('literal'))}»")
    marcas = resp.get("marcas_verificador") or []
    if marcas:
        out.append(f"\nAviso del verificador: {len(marcas)} afirmación(es) marcadas con riesgo o sin respaldo suficiente; "
                   "compruébalas con ver_evidencia antes de darlas por buenas.")
    if r.get("version_kb") is not None:
        out.append(f"(versión de la KB: {r['version_kb']})")
    if al:
        out.append(al)
    return "\n".join(out)


SIN_NOMBRE = "Ámbito sin nombre"


def nombre_ambito(d: dict, clave: str = "ambito") -> str:
    """Nombre funcional de un ámbito para mostrar («CSC», «Redes / Tramitaciones») con el id técnico entre paréntesis. Usa
    `ambito_nombre` o `etiqueta` de la API (nombres funcionales del gobierno ORG); nunca muestra solo el id."""
    a = d.get(clave)
    if not a:
        return "—"
    n = d.get(f"{clave}_nombre") or (d.get("etiqueta") if clave == "ambito" else None)
    return f"{n or SIN_NOMBRE} ({a})"


def _fecha(x) -> str:
    return str(x)[:10] if x else "—"


def transversal(tv) -> str | None:
    """`transversal` de /me: objeto {activo, desde, hasta, motivo, alcance, excluidos} (antes, la cadena de la compartición)."""
    if not isinstance(tv, dict):
        return None
    if not tv.get("activo"):
        return "Lectura transversal: no activa (lees solo los ámbitos de tus grants)."
    t = f"Lectura transversal: activa desde {_fecha(tv.get('desde'))}" + (f" hasta {_fecha(tv.get('hasta'))}" if tv.get("hasta") else "")
    if tv.get("alcance"):
        t += f" · alcance {tv['alcance']}"
    if tv.get("motivo"):
        t += f" · motivo: {_corto(tv['motivo'], 200)}"
    exc = tv.get("excluidos") or []
    nombres = [str(e.get("etiqueta") or e.get("ambito") or e.get("contrato") or e) if isinstance(e, dict) else str(e) for e in exc]
    t += ". Excluidos: " + (", ".join(nombres) if nombres else "ninguno") + "."
    return t


def perfil(p: dict) -> str:
    out = [f"Usuario: {p.get('nombre') or p.get('usuario') or '—'}" + (" · administrador de la plataforma" if p.get("plataforma_admin") else "")]
    ambitos = p.get("ambitos") or []
    if ambitos:
        out.append("Ámbitos (nombre funcional, id técnico) y rol:")
        for a in ambitos:
            via = {"TRANSVERSAL": "lectura transversal"}.get(a.get("via"), a.get("via"))
            extra = " · ".join(x for x in (f"vía {via}" if via else "", "privado" if a.get("privado") else "") if x)
            out.append(f"- {nombre_ambito(a)}: {a.get('rol')}" + (f" ({extra})" if extra else ""))
    else:
        out.append("Sin ámbitos legibles: no puedes consultar documentación hasta que te concedan acceso a un equipo.")
    cap = p.get("capacidades") or {}
    if cap:
        out.append("Puedes: " + (", ".join(k.replace("_", " ") for k, v in cap.items() if v) or "nada todavía"))
    tv = transversal(p.get("transversal"))
    if tv:
        out.append(tv)
    comp = p.get("comparticion") or (p.get("transversal") if isinstance(p.get("transversal"), str) else None)
    if comp:
        out.append(f"Compartición de conocimiento entre equipos: {comp}")
    if p.get("version_motor"):
        out.append(f"Motor: {p['version_motor']}")
    return "\n".join(out)


def evidencias(r: dict) -> str:
    segs = r.get("segmentos") or []
    if not segs:
        return "No hay segmentos visibles para ese documento."
    doc = r.get("doc_corpus") or r.get("documento") or ""
    out = []
    for s in segs:
        ruta = " > ".join(s.get("ruta_titulos") or [])
        out.append(f"[{s.get('doc_corpus') or doc} {s.get('segmento')}]" + (f" {ruta}" if ruta else ""))
        out.append(str(s.get("literal") or s.get("texto") or ""))
        out.append("")
    return "\n".join(out).rstrip()


def estructuras(r: dict) -> str:
    es = r.get("estructuras") or []
    if not es:
        return "No hay ninguna estructura visible con ese identificador."
    out = []
    for e in es:
        elementos = e.get("elementos") or []
        out.append(f"{e.get('titulo') or e.get('estructura') or 'Estructura'} ({e.get('n_elementos', len(elementos))} elementos)")
        for x in elementos:
            out.append(f"{x.get('numeracion') or x.get('orden') or '-'}. {x.get('texto') or ''}")
        out.append("")
    return "\n".join(out).rstrip()


def _siguiente(r: dict) -> str:
    return f"\nHay más: repite con cursor={r['siguiente']}" if r.get("siguiente") else ""


def dudas(r: dict) -> str:
    ds = r.get("elementos") or []
    if not ds:
        return "No hay dudas abiertas para tus equipos."
    out = []
    for d in ds:
        out.append(f"- [{d.get('estado') or '—'}] {d.get('pregunta') or d.get('texto') or ''} (duda {d.get('duda') or d.get('id')})")
        opciones = d.get("opciones") or []
        if opciones:
            out.append("    opciones: " + " · ".join(str(o.get("texto") or o.get("opcion") or o) if isinstance(o, dict) else str(o)
                                                    for o in opciones))
    return "\n".join(out) + _siguiente(r)


def documento(d: dict) -> str:
    linea = f"- {d.get('nombre') or d.get('documento')} · {d.get('estado')} · ámbito {nombre_ambito(d)}"
    if d.get("version"):
        linea += f" · v{d['version']}"
    if d.get("carga"):
        linea += f" · carga {d['carga']}"
    errores = d.get("errores") or []
    if errores:
        linea += " · errores: " + ", ".join(f"{e.get('codigo')}{' (recuperable)' if e.get('recuperable') else ''}" for e in errores)
    return linea + f" (documento {d.get('documento')})"


def documentos(r: dict) -> str:
    if "elementos" not in r:
        return documento(r)
    ds = r.get("elementos") or []
    return ("\n".join(documento(d) for d in ds) if ds else "No hay documentos con ese filtro.") + _siguiente(r)


def carga(c: dict) -> str:
    f = c.get("ficheros") or {}
    linea = f"- {c.get('carga')} · {c.get('estado')} · {c.get('tipo')} · ámbito {nombre_ambito(c)} · creada {c.get('creada_en')}"
    if f:
        linea += f" · ficheros {f.get('confirmados', 0)}/{f.get('previstos') or f.get('registrados', 0)} confirmados"
    docs = c.get("documentos") or {}
    if docs:
        linea += " · documentos " + ", ".join(f"{k} {v}" for k, v in docs.items())
    return linea


def cargas(r: dict) -> str:
    if "elementos" not in r:
        return carga(r)
    cs = r.get("elementos") or []
    return ("\n".join(carga(c) for c in cs) if cs else "No hay cargas con ese filtro.") + _siguiente(r)
