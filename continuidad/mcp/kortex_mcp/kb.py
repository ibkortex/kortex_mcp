"""Administración de la KB de Kortex (id KORTEX) sobre la API de la web de la KB.

Lectura: la KB SERVIDA (la misma que pintan la web, el Excel y la IA) se descarga una vez por huella y se consulta en local.
Escritura: SIEMPRE como decisiones auditables (POST /decisiones), con autor = el usuario que hizo login. Lo masivo, lo destructivo y lo
que cuesta dinero va en DOS PASOS: la primera llamada previsualiza y devuelve un código; la segunda, con confirmar=<código>, ejecuta
exactamente lo previsualizado (caduca a los 15 minutos)."""
import datetime as dt
import hashlib
import json
import re
import secrets
import time
import unicodedata
from collections import Counter
from pathlib import Path

import requests

from . import almacen, confirmacion as CONF, config, ficha as FICHA, fichas_revision as FR
from .sesion import ErrorKortex, RutaNoDisponible, SesionCaducada

ACCIONES = {"APROBAR", "RECHAZAR", "CORREGIR_TIPO", "CORREGIR_NOMBRE", "FUSIONAR", "MANTENER_SEPARADAS"}
CRITERIOS = {"proceso_hpum", "tipo", "familia", "documento", "grupo_duplicados", "relaciones_tipo", "ids"}
CON_MOTIVO = {"RECHAZAR", "CORREGIR_TIPO", "CORREGIR_NOMBRE", "FUSIONAR"}
TOPE_BLOQUE = 2000
CADUCA_CODIGO = 15 * 60
_REV = {"APROBADA": "aprobada", "CORREGIDA": "corregida", "RECHAZADA": "rechazada", "FUSIONAR": "a fusionar", "SEPARADAS": "separadas"}


def norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _r(texto, n=300):
    t = re.sub(r"\s+", " ", str(texto or "")).strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def compacto(obj, n=4000) -> str:
    t = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)
    return t if len(t) <= n else t[: n - 40] + f"… (recortado; {len(t)} caracteres)"


def clase_de(oid: str) -> str:
    # 27/11/2026 (v2): los hechos nuevos de la identidad persistente son HK-… (docs/v2/CONTRATO_DATOS_V2.md §3)
    return "HPUM" if oid.startswith("HPUM|") else "DUP" if oid.startswith("DUP|") else "REL" if oid.startswith(("REL-", "HK-")) else "ENT"


class KB:
    def __init__(self, sesion, campana=None, http=None, reloj=time.time, ingesta=None):
        self.s = sesion
        self._ingesta = ingesta  # 27/11/2026 (v2): sesión (o fábrica) de la ingesta: niveles efectivos para la ficha conjunta
        self.cid = campana or config.KB["campana"]
        self.http = http or requests.Session()
        self.reloj = reloj
        self._D = None          # (huella, servida)
        self._est = None        # (instante, respuesta de /estado)
        self._pend = {}         # código → operación previsualizada

    # ================================================================== 27/11/2026 (v2): confirmación humana (diálogo nativo) de las escrituras
    def _confirmar(self, titulo, texto, tipo="dialogo_local", **extra) -> dict:
        """El diálogo del escritorio (confirmacion.py). «No» → ErrorKortex y no se escribe nada; sin escritorio → «ninguna» (propuesta)."""
        try:
            return CONF.confirmar(titulo, texto + f"\n\nUsuario: {self.s.usuario() or '—'} · KB {self.cid}", tipo, **extra)
        except CONF.Cancelada as e:
            raise ErrorKortex(str(e)) from None

    @staticmethod
    def _nota_confirmacion(c) -> str:
        return ("" if CONF.humana(c) else "\n⚠ Sin escritorio interactivo para confirmarlo: se ha enviado como PROPUESTA del asistente "
                "(confirmacion «ninguna»), no como decisión humana; el servidor no la trata como decidida por una persona.")

    def _ops_txt(self, operaciones, n=12) -> str:
        """Resumen de un lote de operaciones para el diálogo: qué y sobre qué (con nombres)."""
        lin = []
        for o in operaciones[:n]:
            objs = [x for x in [*(o.get("ids") or []), o.get("relacion"), o.get("entidad"), o.get("conservar"), *(o.get("absorber") or []),
                                o.get("origen"), o.get("destino"), o.get("id") if o.get("op") in ("FIJAR_NIVEL", "QUITAR_NIVEL") else None] if x]
            try:
                nombres = ", ".join(self._nombre(x) if not str(x).startswith(("REL-", "HK-")) else self._rel_corta(x) for x in objs[:4])
            except Exception:  # noqa: BLE001 — sin KB cargada: los ids
                nombres = ", ".join(map(str, objs[:4]))
            proc = {"propuesta_ia": " [interpretado por Claude]", "respuesta_revisor": ""}.get(o.get("procedencia"), "")
            lin.append(f"• {o.get('op')}{proc}: {_r(nombres, 160)}" + (f" → nivel {o.get('nivel')}" if o.get("op") == "FIJAR_NIVEL" else ""))
        if len(operaciones) > n:
            lin.append(f"… y {len(operaciones) - n} operaciones más")
        return "\n".join(lin)

    # ================================================================== lectura base
    def _p(self, sub=""):
        return f"campanas/{self.cid}" + (f"/{sub}" if sub else "")

    def estado(self, fresco=False) -> dict:
        if fresco or not self._est or self.reloj() - self._est[0] > 20:
            self._est = (self.reloj(), self.s.pedir("GET", self._p("estado")))
        return self._est[1]

    def revisado(self) -> dict:
        return self.estado().get("estado") or {}

    def servida(self) -> dict:
        ref = self.s.pedir("GET", self._p("servida"))
        huella = ref["huella"]
        if self._D and self._D[0] == huella:
            return self._D[1]
        cache = config.carpeta() / "cache"
        cache.mkdir(exist_ok=True)
        f = cache / f"servida_{self.cid}_{huella}.json"
        D = None
        if f.exists():                                                  # 27/11/2026 (v2): la caché va cifrada con DPAPI (almacen.py)
            try:
                D = almacen.leer_json(f)
            except Exception:  # noqa: BLE001 — ilegible (otra cuenta de Windows o dañada): se descarga otra vez
                D = None
        if D is None:
            r = self.http.get(ref["url"], timeout=(10, 120))            # URL prefirmada de S3: sin cabecera de autorización
            if r.status_code != 200:
                raise ErrorKortex(f"No se pudo descargar la KB servida ({r.status_code}).")
            D = r.json()
            almacen.escribir_json(f, D)
            viejas = sorted(cache.glob(f"servida_{self.cid}_*.json"), key=lambda x: x.stat().st_mtime)[:-3]
            for v in viejas:                                            # se guardan las tres últimas
                v.unlink(missing_ok=True)
        self._D = (huella, D)
        self._foto(huella, D)
        return D

    def huella(self) -> str:
        self.servida()
        return self._D[0]

    # ---------------------------------------------------------------- índices sobre la servida
    def _idx(self):
        D = self.servida()
        if getattr(self, "_idx_h", None) != self._D[0]:
            g = D.get("grafo") or {}
            nodos = {n["id"]: n for n in g.get("nodos") or []}
            amb = {n["id"]: n.get("etiqueta") for n in nodos.values() if n.get("clase") == "AMBITO"}
            amb_de = {}
            for a in g.get("aristas") or []:
                if a.get("clase") == "AMBITO_ENTIDAD":
                    amb_de.setdefault(a["origen"], []).append(amb.get(a["destino"]) or a["destino"])
            self._ix = {"ent": {e["entidad_id"]: e for e in D.get("entidades") or []}, "rel": {r["relacion_id"]: r for r in D.get("relaciones") or []},
                        "doc": {d["doc_id"]: d for d in D.get("documentos") or []}, "nodos": nodos, "amb": amb, "amb_de": amb_de, "aristas": g.get("aristas") or []}
            self._idx_h = self._D[0]
        return self._ix

    def _nombre(self, oid):
        ix = self._idx()
        if oid in ix["ent"]:
            p = ((self.revisado().get(oid) or {}).get("parametros") or {})
            return p.get("nombre") or ix["ent"][oid].get("nombre")
        if oid in ix["doc"]:
            return ix["doc"][oid].get("nombre")
        n = ix["nodos"].get(oid)
        return (n or {}).get("etiqueta") or oid

    def _rev(self, oid):
        r = self.revisado().get(oid)
        if not r:
            return "pendiente"
        return _REV.get(r.get("estado"), str(r.get("estado")).lower()) + f" ({r.get('autor')}, {str(r.get('en') or '')[:10]})"

    def _doc(self, d):
        return (self._idx()["doc"].get(d) or {}).get("nombre") or d

    def _rel_linea(self, r):
        cita = next((e for e in r.get("evidencias") or [] if e.get("cita")), None)
        return (f"- {self._nombre(r['origen'])} ─ {r.get('tipo_id')} ▸ {self._nombre(r['destino'])} [{r['relacion_id']}] · {self._rev(r['relacion_id'])}"
                + (f" · {r['confianza']}" if r.get("confianza") else "")
                + (f"\n    «{_r(cita['cita'], 200)}» — {self._doc(cita.get('doc_id') or (r.get('documentos') or [''])[0])}" if cita else ""))

    # ================================================================== herramientas de lectura
    def estado_kb(self) -> str:
        est = self.estado(fresco=True)
        meta = self.s.pedir("GET", self._p())
        D = self.servida()
        res, srv = D.get("resumen") or {}, est.get("servida") or {}
        out = [f"KB {self.cid} · versión (huella) {est.get('huella')} · {D.get('estado')} · {D.get('fecha')}",
               f"Contenido: {len(D.get('entidades') or [])} entidades, {len(D.get('relaciones') or [])} relaciones, {len(D.get('documentos') or [])} documentos"
               + (f" · modelo {D['modelo'].get('id')}" if isinstance(D.get("modelo"), dict) else ""),
               "Revisión: " + compacto(est.get("resumen") or meta.get("resumen_revision") or {}, 600)]
        if D.get("observaciones"):
            out.append("Observaciones: " + compacto(D["observaciones"], 500))
        fu = D.get("fuentes") or {}
        if fu:
            out.append(f"Fuentes: {fu.get('origen')} · base {((fu.get('base') or {}).get('fichero'))} · ingesta actualizada "
                       f"{((fu.get('ingesta') or {}).get('actualizada_en'))} ({((fu.get('ingesta') or {}).get('documentos'))} documentos)")
        if srv:
            out.append("Servida: " + compacto(srv, 400))
        if res:
            out.append("Resumen: " + compacto(res, 600))
        return "\n".join(out)

    def buscar_entidades(self, texto="", tipo=None, ambito=None, estado=None, limite=25) -> str:
        ix, q = self._idx(), norm(texto)
        filas = []
        for e in ix["ent"].values():
            nombres = [e.get("nombre"), *(e.get("alias") or []), *(e.get("nombres_observados") or [])]
            ns = [norm(x) for x in nombres if x]
            if q:
                if any(n == q for n in ns):
                    p = 3
                elif any(n.startswith(q) for n in ns):
                    p = 2
                elif any(q in n for n in ns) or all(w in " ".join(ns) for w in q.split()):
                    p = 1
                else:
                    continue
            else:
                p = 0
            if tipo and norm(tipo) not in (norm(e.get("tipo_id")), norm(e.get("familia"))):
                continue
            ambs = ix["amb_de"].get(e["entidad_id"]) or []
            if ambito and not any(norm(ambito) in norm(a) for a in ambs):
                continue
            rv = self._rev(e["entidad_id"])
            if estado and not rv.startswith(norm(estado)[:6]):
                continue
            filas.append((-p, -len(e.get("documentos") or []), norm(e.get("nombre")), e, ambs, rv))
        filas.sort(key=lambda x: x[:3])
        out = [f"{len(filas)} entidades" + (f" para «{texto}»" if texto else "") + (f"; se muestran {min(len(filas), limite)}" if len(filas) > limite else "")]
        for _, _, _, e, ambs, rv in filas[:limite]:
            out.append(f"- {self._nombre(e['entidad_id'])} [{e.get('tipo_id')}] ({e['entidad_id']}) · {len(e.get('documentos') or [])} docs · {rv}"
                       + (f" · {', '.join(ambs[:3])}" if ambs else "") + (f" · alias: {', '.join((e.get('alias') or [])[:3])}" if e.get("alias") else ""))
        return "\n".join(out)

    def entidad(self, id_) -> str:
        ix = self._idx()
        e = ix["ent"].get(id_)
        if not e:
            raise ErrorKortex(f"No hay ninguna entidad «{id_}» en la KB servida (usa buscar_entidades).")
        rels = [r for r in ix["rel"].values() if id_ in (r["origen"], r["destino"])]
        out = [f"{self._nombre(id_)} ({id_})", f"Tipo {e.get('tipo_id')} · familia {e.get('familia')} · confianza {e.get('confianza')} · estado KB {e.get('estado')} · revisión: {self._rev(id_)}"]
        if e.get("alias"):
            out.append("Alias: " + " · ".join(e["alias"]))
        if ix["amb_de"].get(id_):
            out.append("Ámbitos: " + " · ".join(ix["amb_de"][id_]))
        for d in (e.get("descripciones") or [])[:3]:
            out.append(f"Descripción: {_r(d.get('texto'), 400)}" + (f" — {self._doc(d['doc_id'])}" if d.get("doc_id") else ""))
        for c in (e.get("correspondencias_hpum") or [])[:8]:
            out.append(f"HPUM: {c.get('ruta') or c.get('nodo_id')} · {c.get('estado') or ''} · revisión {self._rev('HPUM|' + id_ + '|' + str(c.get('nodo_id')))}")
        out.append(f"Documentos ({len(e.get('documentos') or [])}): " + " · ".join(self._doc(d) for d in (e.get("documentos") or [])[:12]))
        for m in [m for m in e.get("menciones") or [] if (m.get("evidencia") or {}).get("cita")][:3]:
            out.append(f"Mención: «{_r(m['evidencia']['cita'], 220)}» — {self._doc(m.get('doc_id'))}")
        if e.get("preguntas_abiertas"):
            out.append("Preguntas abiertas: " + compacto(e["preguntas_abiertas"], 400))
        out.append(f"\nRelaciones ({len(rels)}):")
        out += [self._rel_linea(r) for r in rels[:25]]
        if len(rels) > 25:
            out.append(f"… y {len(rels) - 25} más (usa relaciones(entidad=\"{id_}\"))")
        return "\n".join(out)

    def relaciones(self, entidad=None, tipo=None, estado=None, documento=None, limite=40) -> str:
        ix = self._idx()
        rs = []
        for r in ix["rel"].values():
            if entidad and entidad not in (r["origen"], r["destino"]):
                continue
            if tipo and norm(tipo) != norm(r.get("tipo_id")):
                continue
            if documento and documento not in (r.get("documentos") or []) and norm(documento) not in " ".join(norm(self._doc(d)) for d in r.get("documentos") or []):
                continue
            if estado and not self._rev(r["relacion_id"]).startswith(norm(estado)[:6]):
                continue
            rs.append(r)
        out = [f"{len(rs)} relaciones" + (f"; se muestran {limite}" if len(rs) > limite else "")]
        return "\n".join(out + [self._rel_linea(r) for r in rs[:limite]])

    def por_que(self, id_) -> str:
        """Por qué existe un elemento en la KB: evidencias, reglas, motivos de confianza y decisiones del equipo."""
        ix = self._idx()
        out = []
        if id_ in ix["rel"]:
            r = ix["rel"][id_]
            out += [f"Relación {self._nombre(r['origen'])} ─ {r.get('tipo_id')} ▸ {self._nombre(r['destino'])}",
                    f"Estado en la KB: {r.get('estado')} · confianza {r.get('confianza')} · fuentes {compacto(r.get('fuentes'), 120)} · revisión: {self._rev(id_)}"]
            for e in (r.get("evidencias") or [])[:6]:
                out.append(f"- «{_r(e.get('cita'), 300)}» — {self._doc(e.get('doc_id') or (r.get('documentos') or [''])[0])} ({e.get('fuente')}, {e.get('coincidencia')})")
            out += [f"- Motivo: {m}" for m in r.get("confianza_motivos") or []]
        elif id_ in ix["ent"]:
            e = ix["ent"][id_]
            out += [f"Entidad {self._nombre(id_)} [{e.get('tipo_id')}]",
                    f"Origen: {e.get('origen_dato')} · base: {compacto(e.get('origen_base'), 160)} · confianza {e.get('confianza')} (base {e.get('confianza_base')}) · revisión: {self._rev(id_)}"]
            out += [f"- Motivo: {m}" for m in e.get("confianza_motivos") or []]
            for m in [m for m in e.get("menciones") or [] if (m.get("evidencia") or {}).get("cita")][:5]:
                out.append(f"- «{_r(m['evidencia']['cita'], 260)}» — {self._doc(m.get('doc_id'))}")
            if e.get("decisiones_base"):
                out.append("Decisiones de la base: " + compacto(e["decisiones_base"], 500))
            if e.get("avisos"):
                out.append("Avisos: " + compacto(e["avisos"], 300))
        elif id_.startswith("HPUM|"):
            _, o, d = id_.split("|", 2)
            a = next((x for x in ix["aristas"] if x.get("clase") == "CORRESPONDENCIA_HPUM" and x["origen"] == o and x["destino"] == d), None)
            if not a:
                raise ErrorKortex("No existe esa correspondencia con HPUM en la KB servida.")
            out += [f"{self._nombre(o)} ↔ HPUM {self._nombre(d)} · {a.get('estado')} · regla {a.get('regla')} · revisión: {self._rev(id_)}"]
            out += [f"- {j.get('texto')}" + (f" — {self._doc(j['doc_id'])}" if j.get("doc_id") else "") for j in a.get("justificaciones") or []]
            out += [f"- Motivo: {m}" for m in a.get("confianza_motivos") or []]
        else:
            raise ErrorKortex(f"No reconozco «{id_}»: pasa el id de una entidad, de una relación (REL-…) o HPUM|entidad|nodo.")
        decs = [d for d in self.historial_bruto() if id_ in ((d.get("bloque") or {}).get("valor") or []) or d.get("propuesta_id") == id_]
        if decs:
            out.append("Decisiones del equipo:")
            out += [f"- {d.get('en') or d.get('sk', '')[:20]} {d.get('autor')}: {d.get('accion')} · {d.get('estado')} · {_r(d.get('motivo'), 160)}" for d in decs[:8]]
        return "\n".join(out)

    def documento_en_kb(self, documento) -> str:
        ix = self._idx()
        d = ix["doc"].get(documento) or next((x for x in ix["doc"].values() if norm(documento) in norm(x.get("nombre"))), None)
        if not d:
            raise ErrorKortex(f"Ese documento no está en la KB servida: «{documento}».")
        did = d["doc_id"]
        ents = [e for e in ix["ent"].values() if did in (e.get("documentos") or [])]
        rels = [r for r in ix["rel"].values() if did in (r.get("documentos") or [])]
        out = [f"{d.get('nombre')} ({did}) · estado {d.get('estado')} · lectura {d.get('estado_lectura')} · {d.get('ubicacion') or ''}",
               "Clasificación: " + compacto(d.get("clasificacion"), 400)]
        if d.get("procesos_citados"):
            out.append("Procesos citados: " + compacto(d["procesos_citados"], 400))
        if d.get("advertencias"):
            out.append("Advertencias: " + compacto(d["advertencias"], 300))
        if d.get("rechazos"):
            out.append(f"Descartes de la extracción: {len(d['rechazos']) if isinstance(d['rechazos'], list) else d['rechazos']}")
        out.append(f"\nEntidades ({len(ents)}): " + " · ".join(f"{self._nombre(e['entidad_id'])} [{e.get('tipo_id')}]" for e in ents[:60]))
        out.append(f"\nRelaciones ({len(rels)}):")
        out += [self._rel_linea(r) for r in rels[:30]]
        return "\n".join(out)

    def ambito(self, ambito) -> str:
        ix = self._idx()
        aid = ambito if ambito in ix["amb"] else next((k for k, v in ix["amb"].items() if norm(ambito) in norm(v)), None)
        if not aid:
            return "Ámbitos de la KB: " + " · ".join(f"{v} ({k})" for k, v in ix["amb"].items())
        ents = [e for e in ix["ent"].values() if ix["amb"][aid] in (ix["amb_de"].get(e["entidad_id"]) or [])]
        docs = [a["origen"] for a in ix["aristas"] if a.get("clase") == "CLASIFICACION_AMBITO" and a["destino"] == aid]
        por_tipo = {}
        for e in ents:
            por_tipo.setdefault(e.get("tipo_id"), []).append(self._nombre(e["entidad_id"]))
        out = [f"Ámbito {ix['amb'][aid]} ({aid}) · {len(ents)} entidades · {len(docs)} documentos clasificados"]
        n = ix["nodos"].get(aid) or {}
        if (n.get("propiedades") or {}).get("descripcion"):
            out.append(_r(n["propiedades"]["descripcion"], 400))
        for t, ns in sorted(por_tipo.items(), key=lambda x: -len(x[1])):
            out.append(f"- {t} ({len(ns)}): " + ", ".join(sorted(ns)[:25]) + (" …" if len(ns) > 25 else ""))
        out.append("Documentos: " + " · ".join(self._doc(d) for d in docs[:20]) + (" …" if len(docs) > 20 else ""))
        return "\n".join(out)

    def contexto(self, entidad=None, ambito=None, formato="json", carpeta=None) -> str:
        if not (entidad or ambito):
            raise ErrorKortex("Indica entidad o ámbito.")
        q = {"entidad": entidad} if entidad else {"ambito": ambito}
        if formato == "csv":
            r = self.s.pedir("GET", self._p("contexto"), params={**q, "formato": "csv"}, crudo=True)
            f = Path(carpeta).expanduser() if carpeta else config.descargas()
            f.mkdir(parents=True, exist_ok=True)
            f = f / f"contexto_{re.sub(r'[^A-Za-z0-9_-]', '_', entidad or ambito)}.csv"
            f.write_bytes(r.content)
            return f"Contexto guardado en {f} (CSV con «;», el mismo que da la web para Excel)."
        return compacto(self.s.pedir("GET", self._p("contexto"), params=q), 12000)

    def metricas(self) -> str:
        est = self.estado(fresco=True)
        c = self.s.pedir("GET", self._p("consolidacion"))
        out = [f"KB {self.cid} · huella {est.get('huella')}", "Revisión: " + compacto(est.get("resumen"), 800),
               "Salud (agentes de consolidación): " + compacto(c.get("salud"), 1500),
               "Calibración (aciertos de los agentes según lo decidido): " + compacto(c.get("calibracion"), 600)]
        hist = [h for h in c.get("historico") or [] if h]
        if hist:
            out.append("Evolución: " + " | ".join(f"{str(h.get('en'))[:10]}: {compacto({k: v for k, v in h.items() if k != 'en'}, 160)}" for h in hist[-5:]))
        return "\n".join(out)

    # ---------------------------------------------------------------- «lo nuevo desde»: fotos locales por huella
    def _fotos(self):
        p = config.carpeta() / "revisiones" / self.cid
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _foto(self, huella, D, marca=False):
        f = self._fotos() / f"{huella}.json"
        if not f.exists() or marca:
            datos = {"huella": huella, "fecha": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "marca": marca,
                     "entidades": {e["entidad_id"]: e.get("nombre") for e in D.get("entidades") or []},
                     "relaciones": {r["relacion_id"]: f"{r['origen']}|{r.get('tipo_id')}|{r['destino']}" for r in D.get("relaciones") or []},
                     "documentos": {d["doc_id"]: d.get("nombre") for d in D.get("documentos") or []}}
            if f.exists() and not marca:
                return
            almacen.escribir_json(f, datos)                          # 27/11/2026 (v2): cifrada con DPAPI

    def marcar_revision(self) -> str:
        D = self.servida()
        self._foto(self._D[0], D, marca=True)
        return f"Marcada la versión {self._D[0]} como revisada: «lo_nuevo_desde» sin fecha comparará con esta."

    def lo_nuevo_desde(self, fecha=None) -> str:
        D = self.servida()
        actual = self._D[0]
        fotos = []
        for f in self._fotos().glob("*.json"):
            try:
                fotos.append(almacen.leer_json(f))
            except Exception:  # noqa: BLE001 — dañada o de otra cuenta de Windows
                continue
        fotos.sort(key=lambda x: x["fecha"])
        if fecha:
            base = next((x for x in reversed(fotos) if x["fecha"][:len(fecha)] <= fecha and x["huella"] != actual), None)
        else:
            base = next((x for x in reversed(fotos) if x.get("marca") and x["huella"] != actual), None) or \
                next((x for x in reversed(fotos) if x["huella"] != actual), None)
        desde = fecha or (base or {}).get("fecha")
        decs = [d for d in self.historial_bruto() if desde and str(d.get("sk") or d.get("en") or "") >= desde] if desde else []
        out = []
        if not base:
            out.append("No tengo una foto anterior de la KB en este puesto (se guarda una cada vez que la consultas; usa marcar_revision tras revisar).")
        else:
            ahora = {"entidades": {e["entidad_id"]: e.get("nombre") for e in D.get("entidades") or []},
                     "relaciones": {r["relacion_id"]: f"{r['origen']}|{r.get('tipo_id')}|{r['destino']}" for r in D.get("relaciones") or []},
                     "documentos": {d["doc_id"]: d.get("nombre") for d in D.get("documentos") or []}}
            out.append(f"Cambios desde la versión {base['huella'][:12]} ({base['fecha']}) hasta la actual {actual[:12]}:")
            for k in ("documentos", "entidades", "relaciones"):
                nuevos = [x for x in ahora[k] if x not in base[k]]
                idos = [x for x in base[k] if x not in ahora[k]]
                out.append(f"- {k}: +{len(nuevos)} / −{len(idos)}")
                for x in nuevos[:15]:
                    out.append(f"    + {self._nombre(x) if k != 'relaciones' else self._rel_corta(x)} ({x})")
                for x in idos[:8]:
                    out.append(f"    − {base[k][x]} ({x})")
        if decs:
            out.append(f"Decisiones en ese periodo: {len(decs)}")
            out += [f"- {str(d.get('en') or d.get('sk'))[:16]} {d.get('autor')}: {d.get('accion')} ({d.get('n_objetos')} obj.) · {d.get('estado')}" for d in decs[:15]]
        return "\n".join(out)

    def _rel_corta(self, rid):
        r = self._idx()["rel"].get(rid)
        return f"{self._nombre(r['origen'])} ─ {r.get('tipo_id')} ▸ {self._nombre(r['destino'])}" if r else rid

    # ---------------------------------------------------------------- ficha HTML
    def ficha_html(self, id_, saltos=1, carpeta=None) -> str:
        D = self.servida()
        try:
            m = FICHA.construir_ficha(D, self.revisado(), id_, saltos=2 if int(saltos or 1) > 1 else 1, huella=self._D[0])
        except KeyError:
            raise ErrorKortex(f"«{id_}» no está en la KB servida (entidad, proceso HPUM, documento o ámbito).") from None
        dest = Path(carpeta).expanduser() if carpeta else config.descargas()
        dest.mkdir(parents=True, exist_ok=True)
        f = dest / FICHA.nombre_fichero(m)
        f.write_text(FICHA.documento_ficha(m), encoding="utf-8")
        k = m["kpis"]
        return (f"Ficha guardada en {f}\n{m['raiz']['nombre']} · {m['raiz']['tipo']} · {k['directas']} relaciones directas, {k['entidades']} entidades, "
                f"{k['hpum']} procesos HPUM, {k['documentos']} documentos, {k['pendientes']} por revisar.")

    # ---------------------------------------------------------------- fichas de conocimiento (24/11/2026: selección configurable; por defecto todo lo pendiente; A, B y completa son preajustes)
    def _registro(self):
        return FR.Registro(config.carpeta() / "fichas_revision" / self.cid)

    def _ix_fichas(self):
        self._est = None                                   # la revisión humana, siempre la del momento
        D = self.servida()
        ix = FR.Indice(D, self.revisado())
        ix.politica_kqe = self._politica_kqe               # 02/12/2026: todas las vías de fichas pasan por la política KQE (FR.vista_politica)
        return ix

    # ---------------------------------------------------------------- 02/12/2026: política KQE de las fichas (CONTRATO_KQE §13.12)
    def _politica_kqe(self, ids, equipos=None) -> dict:
        """POST kqe/fichas/elegibilidad {ids, equipos?} → {id: {entra, c, m}}: qué objetos PUEDEN preguntarse al equipo (duda de negocio, decisión
        con autorización humana o control de calibración registrado) y, de los demás, por qué no (respaldado por la documentación, lo corrige o
        lo investiga KQE, defecto de plataforma…). El ámbito sale del token. Si no se puede comprobar, NO se prepara la ficha: la vía habitual
        preguntaba por su cuenta (todo lo «pendiente de validar»), y eso es justo lo que la política cierra."""
        ids = list(dict.fromkeys(str(i) for i in ids or []))
        out = {}
        for k in range(0, len(ids), FR.MAX_IDS_POLITICA):
            try:
                r = self.s.pedir("POST", "kqe/fichas/elegibilidad", cuerpo={"ids": ids[k:k + FR.MAX_IDS_POLITICA], **({"equipos": list(equipos)} if equipos else {})},
                                 ruta_nueva=True)
            except SesionCaducada:
                raise
            except ErrorKortex as e:
                raise FR.ErrorFicha("No se ha podido comprobar con KQE qué puede preguntarse a un equipo (" + _r(e, 200) + "): no se prepara ninguna ficha, "
                                    "para no preguntar lo que KQE ya respalda o debe corregir. Si la web de la KB todavía no tiene la ruta "
                                    "kqe/fichas/elegibilidad, avisa al equipo Kortex (hay que desplegarla antes de usar este MCP).") from None
            objs = r.get("objetos") if isinstance(r, dict) else None
            if not isinstance(objs, dict):
                raise FR.ErrorFicha("La respuesta de KQE sobre qué puede preguntarse a un equipo no trae «objetos»: no se prepara ninguna ficha.")
            out.update({str(i): {"entra": x.get("entra") is True, "c": str(x.get("c") or ""), "m": str(x.get("m") or "")[:200],
                                 **({"p": x["p"]} if isinstance(x.get("p"), dict) else {})}      # lo que KQE propone y su evidencia (decisión de autorización)
                        for i, x in objs.items() if isinstance(x, dict)})
        return out

    # ---------------------------------------------------------------- 27/11/2026 (v2): ids históricos de las fichas
    def traducir_ids(self, ids) -> tuple:
        """POST /api/campanas/{cid}/v2/traducir {ids} → {traducciones: {id: {pid|hid, estado, cambio_material, motivo}}} (web de la KB,
        registro V2#HID). Devuelve (traducciones, aviso). Si la ruta todavía no está (404) o falla, (None, aviso): la importación sigue
        como antes de la v2 (lo que ya no está, DESAPARECIDA) y lo dice."""
        ids = [str(x) for x in dict.fromkeys(ids or []) if x]
        if not ids:
            return {}, None
        out = {}
        try:
            for k in range(0, len(ids), 500):
                trozo = ids[k:k + 500]
                r = self.s.pedir("POST", self._p("v2/traducir"), cuerpo={"ids": trozo}, ruta_nueva=True)
                t = r.get("traducciones") if isinstance(r, dict) else None
                if not isinstance(t, dict):
                    raise ErrorKortex("la respuesta no trae «traducciones»")
                out.update({i: t[i] for i in trozo if isinstance(t.get(i), dict)})
        except SesionCaducada:
            raise
        except ErrorKortex as e:
            if isinstance(e, RutaNoDisponible) or e.estado in (404, 405, 501):
                return None, (f"La web de la KB todavía no traduce identificadores históricos (POST …/v2/traducir no disponible): "
                              f"{FR._pl(len(ids), 'identificador que ya no está sale', 'identificadores que ya no están salen')} como DESAPARECIDA, como hasta ahora.")
            return None, (f"No se han podido traducir {FR._pl(len(ids), 'identificador histórico', 'identificadores históricos')} ({_r(e, 160)}): "
                          "lo que ya no está sale como DESAPARECIDA, como hasta ahora.")
        return out, None

    def _foto_de(self, huella):
        """La foto local de la KB de cuando se generó la ficha (la guarda servida()): reconoce el original en fichas anteriores a la v2."""
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", str(huella or "")):
            return None
        f = self._fotos() / f"{huella}.json"
        try:
            return almacen.leer_json(f) if f.exists() else None
        except Exception:  # noqa: BLE001 — dañada o de otra cuenta de Windows: sin foto
            return None

    # ---------------------------------------------------------------- 24/11/2026: compartición por niveles y correcciones de usuarios
    def _reglas_nivel(self):
        """Reglas de compartición vigentes (GET /api/niveles → p3_kx_nivel.listar). Si no se pueden leer, se sigue sin ellas y se avisa."""
        try:
            r = self.s.pedir("GET", "niveles", ruta_nueva=True)
        except ErrorKortex as e:
            return [], {}, f"No se han podido leer las reglas de compartición ({_r(e, 160)}): las tarjetas no las enseñan."
        return [x for x in r.get("reglas") or [] if isinstance(x, dict)], r.get("catalogo") or {}, None

    def _feedback_pendiente(self):
        """Correcciones de usuarios aún sin incorporar ni descartar (GET /api/feedback?pendientes=1 → p3_feedback_lista pendientes)."""
        try:
            r = self.s.pedir("GET", "feedback", params={"pendientes": 1, "dias": 90, "tipo": "correcciones", "limite": 500})
        except ErrorKortex as e:
            return [], f"No se han podido leer las correcciones de usuarios pendientes ({_r(e, 160)}): el borrador sale sin ellas."
        xs = [x for x in r.get("elementos") or [] if isinstance(x, dict) and x.get("correcciones") and x.get("estado") not in ("incorporada", "descartada")]
        return xs, ("Hay más correcciones pendientes de las que caben en una tanda: el resto, en la siguiente." if r.get("hay_mas") else None)

    def ingesta(self):
        s_ = self._ingesta() if callable(self._ingesta) else self._ingesta
        if s_ is None:
            raise ErrorKortex(f"{FR.CONJUNTA_SIN_PERMISO}: no hay sesión de la ingesta para comprobar los permisos de la ficha conjunta.",
                              codigo=FR.CONJUNTA_SIN_PERMISO)
        return s_

    def _niveles_conjunta(self, ix, sel) -> dict:
        """27/11/2026 (v2): para la ficha CONJUNTA, el nivel efectivo de cada documento de un equipo para cada uno de los otros equipos,
        según el servidor (POST /poc/v3/kx/niveles-efectivos de la ingesta: {doc_ids, audiencia_equipos} → {niveles: {doc_id: nivel}}),
        una llamada por equipo de origen y equipo destinatario. Lo que el servidor no devuelve cuenta como 0. Si no se puede comprobar,
        la ficha no se genera (CONJUNTA_SIN_PERMISO)."""
        try:
            por_equipo = FR.docs_por_equipo(ix, sel)
        except FR.ErrorFicha as e:
            raise ErrorKortex(str(e)) from None
        out = {}
        try:
            ing = self.ingesta()
            for t, docs in por_equipo.items():
                for o in por_equipo:
                    if o == t:
                        continue
                    for k in range(0, len(docs), 100):
                        trozo = docs[k:k + 100]
                        r = ing.pedir("POST", "kx/niveles-efectivos", cuerpo={"doc_ids": trozo, "audiencia_equipos": [o]}, ruta_nueva=True)
                        niv = r.get("niveles") if isinstance(r, dict) else None
                        if not isinstance(niv, dict):
                            raise ErrorKortex("la respuesta no trae los niveles")
                        for d in trozo:
                            v = niv.get(d)
                            out.setdefault(d, {})[o] = v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 4 else 0
        except ErrorKortex as e:
            if str(e).startswith(FR.CONJUNTA_SIN_PERMISO):
                raise
            raise ErrorKortex(f"{FR.CONJUNTA_SIN_PERMISO}: no se han podido comprobar los niveles efectivos de la ingesta ({_r(e, 200)}): la "
                              "ficha conjunta no se genera. Las fichas de cada equipo (equipos=[uno]) no lo necesitan.",
                              codigo=FR.CONJUNTA_SIN_PERMISO) from None
        return out

    def marcar_feedback(self, ids, estado, ref=None, confirmacion=None) -> dict:
        ids = list(dict.fromkeys(str(x) for x in ids or []))
        if not ids:
            return {"ok": True, "marcadas": 0}
        c = confirmacion or CONF.ninguna("seguimiento de correcciones al generar la ficha (no es una decisión)")
        return self.s.pedir("POST", "feedback/marcar", cuerpo={"ids": ids, "estado": estado, **({"ref": str(ref)[:200]} if ref else {}), "confirmacion": c},
                            ruta_nueva=True)

    def reglas_comparticion(self) -> str:
        """Reglas vigentes y catálogo de niveles y criterios, en castellano."""
        reglas, cat, aviso = self._reglas_nivel()
        if aviso:
            raise ErrorKortex(aviso)
        ix = self._ix_fichas()
        out = [f"{len(reglas)} reglas de compartición vigentes (la más concreta manda: documento > tema > lo detectado > carpeta > equipo > área > contrato)."]
        orden = {"DOC": 0, "ENTITY": 1, "COLL": 2, "TEAM": 3, "AREA": 4, "CONTRACT": 5}
        for r in sorted(reglas, key=lambda x: (orden.get(x.get("ambito"), 9), str(x.get("id")))):
            out.append(f"- [{r.get('ambito')} {r.get('id')}] {FR.regla_txt(ix, r)} · {r.get('origen') or '—'} · {r.get('autor') or '—'} {str(r.get('en') or '')[:10]}"
                       + (f" · {_r(r.get('motivo'), 160)}" if r.get("motivo") else ""))
        niv = cat.get("niveles") or [{"nivel": n, "nombre": a, "descripcion": q} for n, (a, q) in enumerate(FR.NIVELES)]
        out.append("\nNiveles: " + " · ".join(f"{x.get('nivel')} {x.get('nombre')}" for x in niv if isinstance(x, dict)))
        crit = [x for x in cat.get("criterios") or [] if isinstance(x, dict)]
        if crit:
            out.append(f"Criterios de detección ({len(crit)}): " + "; ".join(f"{x.get('id')} → {x.get('nivel')}" for x in crit[:30]))
        out.append("Se cambian con operar_kb (FIJAR_NIVEL / QUITAR_NIVEL) o, mejor, con las fichas (afirmaciones de compartición).")
        return "\n".join(out)

    def preparar_afirmaciones_ficha(self, modo=None, ambito=None, entidad=None, carpeta=None, correcciones=True, reenviar=None, motivo_reenvio=None,
                                    **filtros) -> str:
        """24/11/2026: paso 1 de las fichas con afirmaciones. Con la misma selección que generar_fichas_revision, deja un borrador local con
        el contexto de cada tarjeta para que el asistente escriba las afirmaciones (no se llama a ningún modelo ni se escribe en la KB).
        Lleva además el nivel detectado de cada documento con las reglas vigentes (compartición) y, si correcciones, las correcciones de
        usuarios pendientes.
        01/12/2026 (KQE v2, R4): grupos=[{titulo, objetos}] (los conceptos de kqe_preparar_fichas) ordena y titula las tarjetas por concepto;
        el borrador se sella sin ellos (solo ordenan), así que vale con los grupos y sin ellos."""
        try:
            sel = FR.Seleccion.de(modo=modo, ambito=ambito, entidad=entidad, **filtros)
        except FR.ErrorFicha as e:
            raise ErrorKortex(str(e)) from None
        ix = self._ix_fichas()
        dest = Path(carpeta).expanduser() if carpeta else config.descargas() / "fichas_revision"
        reglas, _, aviso_r = self._reglas_nivel()
        fb, aviso_f = self._feedback_pendiente() if correcciones is not False else ([], None)
        niveles = self._niveles_conjunta(ix, sel) if sel.conjunta else None          # 27/11/2026 (v2)
        try:
            f, b = FR.preparar_afirmaciones(ix, self._D[0], self.cid, self._registro(), dest, seleccion=sel, reglas=reglas, feedback=fb,
                                            niveles=niveles, excluir_enviadas=True, reenviar=reenviar, motivo_reenvio=motivo_reenvio)   # 30/11/2026 (F5)
        except FR.ErrorFicha as e:
            raise ErrorKortex(str(e)) from None
        tjs = b["tarjetas"]
        n_e = sum(1 for t in tjs for x in t["contexto"].get("en_revision") or [] if x["clase"] == "ENTIDAD")
        n_r = sum(1 for t in tjs for x in t["contexto"].get("en_revision") or [] if x["clase"] == "RELACION")
        n_d = sum(1 for t in tjs for x in t["contexto"].get("en_revision") or [] if x["dudosa"])
        anexo = b.get("anexo") or {}
        n_pide = sum(len(v) for v in (anexo.get("piden") or {}).values())
        n_fb = sum(len(v) for v in (anexo.get("correcciones") or {}).values())
        kb_ = max(1, f.stat().st_size // 1024)
        out = [f"Borrador de afirmaciones preparado: {f}",
               f"Qué se pregunta: {b['seleccion_txt']} · KB {self.cid} versión {b['huella_kb']}",
               *[f"Aviso: {a}" for a in b["avisos"] + [x for x in (aviso_r, aviso_f) if x]],
               f"{len(tjs)} tarjetas · {n_e} entidades y {n_r} relaciones a revisar · {n_d} con dudas · {kb_} KB"]
        if b.get("politica_kqe"):                                           # 02/12/2026: lo que la política KQE deja fuera
            out.append(FR.texto_politica(b["politica_kqe"]))
        if sel.grupos:                                                      # 01/12/2026 (KQE v2, R4)
            tit = list(dict.fromkeys(t["grupo"] for t in tjs))
            out.append(f"Por concepto ({len(tit)}): " + "; ".join(tit[:12]) + (" …" if len(tit) > 12 else ""))
        if n_pide or n_fb:                                                  # 24/11/2026
            out.append(" · ".join(x for x in (
                f"Compartición: {n_pide} documentos piden una afirmación de qué puede contar Kortex" if n_pide else "",
                f"Correcciones de usuarios: {n_fb}" + (f" ({len(anexo.get('propias') or [])} tarjetas «{FR.TITULO_PROPIA}»)" if anexo.get("propias") else "")
                if n_fb else "") if x))
        if len(tjs) > 40 or kb_ > 200:
            out.append(f"Aviso: son {len(tjs)} tarjetas ({kb_} KB). Si es demasiado para redactarlo bien de una vez, acota la selección "
                       "(max_tarjetas, equipos, documentos…) y prepara otra vez: el borrador solo vale para su selección.")
        colecs = (b.get("consulta") or {}).get("colecciones") or []
        out += ["",
                "QUÉ TIENES QUE HACER AHORA (tú, el asistente; el MCP no llama a ningún modelo). Las preguntas de la ficha se redactan para una persona "
                f"del negocio, con la guía «{FR.FF.VERSION_GUIA}» (va entera en «guia» del borrador y en prompts/ficha_funcional_v1.md; la tienes debajo).",
                "1. Lee el fichero. Cada tarjeta trae «contexto» (el tema, sus descripciones con su documento de origen, lo que está en duda en «en_revision» con su id y "
                "su estado, y contexto ya conocido) y «afirmaciones»: [] vacío.",
                (f"2. OPCIONAL, si tu sesión puede leer las carpetas del equipo: consulta a Kortex como en el chat, con consultar(colecciones={colecs[:12]}"
                 + (f" … y {len(colecs) - 12} más (están en «consulta» del borrador)" if len(colecs) > 12 else "") + ", kb=true, k=6), para combinar el documento "
                 "directo con el conocimiento transversal, que explicas con tus palabras, sin citarlo ni atribuirlo. Si no devuelve nada útil o no puedes usarlo, "
                 "redacta con lo que trae el borrador, sin inventar y sin usar la base de conocimiento directamente. No consultar nunca es motivo para no entregar."
                 if colecs else
                 "2. OPCIONAL: si tu sesión puede leer las carpetas del equipo, consulta a Kortex como en el chat con consultar(kb=true, k=6), restringido a esas "
                 "carpetas. Si no devuelve nada útil o no puedes usarlo, redacta con lo que trae el borrador, sin inventar. No consultar nunca es motivo para no entregar."),
                f"3. Escribe en cada tarjeta de 1 a {FR.MAX_AFIRMACIONES} preguntas, como mucho {FR.MAX_AFIRMACION} caracteres cada una, en lenguaje del negocio y cerradas "
                "pidiendo que lo contrasten. Cada una: {\"texto\": \"…\", \"cubre\": [ids de «en_revision» de ESA tarjeta], \"tipo\": \"duda\"}; todo lo de "
                "«en_revision» cubierto por al menos una. Todo lo que se pregunta a un equipo es una duda.",
                "   El texto se valida al generar: se rechaza si lleva jerga («entidad», «knowledge base», «KB», «tarjeta», «ficha», «alias», «identificado», «KQE», «IA») "
                "o ids técnicos (ENT-, REL-, HK-, EK-, dec_, PSET|, DUP|); «Kortex» solo vale en las afirmaciones de compartición.",
                *([f"   COMPARTICIÓN ({n_pide} documentos la piden): en la misma tarjeta, mezclada con las demás, una afirmación "
                   "{\"clase\": \"comparticion\", \"texto\", \"tipo\", \"cubre\": [doc ids], \"ambito\": DOC|ENTITY|COLL|TEAM, \"id\", \"nivel\": 0–4} "
                   "por cada documento con pide_afirmacion: true, diciendo en lenguaje funcional qué podrá contar Kortex a otros equipos "
                   "(«Sobre el inventario de interfaces, Kortex explicará qué hace cada interfaz, pero no sus direcciones ni servidores.»); "
                   "nada de «nivel 2» en el texto. Si el documento es sensible por su TEMA, afirma sobre la entidad del tema (ENTITY): vale "
                   "para todos sus documentos, presentes y futuros."] if n_pide else []),
                *([f"   CORRECCIONES ({n_fb}): cada una de «contexto.correcciones» como afirmación {{\"clase\": \"correccion\", \"texto\", "
                   "\"tipo\", \"feedback\": [ids]}}: un hecho funcional que el equipo confirma o no, sin decir quién lo corrigió."] if n_fb else []),
                "   POLÍTICA KQE (02/12/2026): a la ficha de un equipo solo llega lo que es suyo: una duda de negocio, una decisión que necesita "
                "su autorización o un control de calibración. Lo respaldado por la documentación y lo que KQE corrige o investiga NO llega. Por eso "
                "TODO lo que hay en «en_revision» es una duda del equipo (dudosa: true): tipo «duda», y NO uses \"revision\": \"correcto\" (la ficha lo rechaza). "
                "Si dudas de si una línea es del negocio, no la reclasifiques tú: plantéala como la pregunta que haría el equipo.",
                *(["   Son muchas tarjetas: reparte el borrador en partes y redáctalas en paralelo (subagentes) con estas mismas reglas; luego "
                   "junta las afirmaciones en el fichero."] if len(tjs) > 40 else []),
                "4. Guarda el fichero sin tocar nada más (el sello comprueba que es esta selección y esta versión de la KB).",
                f"5. Llama a generar_fichas_revision con LOS MISMOS filtros y afirmaciones=\"{f}\"" + (" (y los mismos reenviar y motivo_reenvio)" if reenviar else "")
                + (" y los mismos grupos (las tarjetas salen por concepto; el borrador vale también sin ellos)" if sel.grupos else "")
                + ". Si algo no cuadra, te dirá qué corregir; corrígelo en el fichero y vuelve a llamar. Sale UN solo HTML para entregar, con un título por tema. "
                "Sin afirmaciones redactadas NO se emite ficha de equipo.",
                "", f"GUÍA DE REDACCIÓN {FR.FF.VERSION_GUIA}:", FR.FF.guia_redaccion().strip()]
        return "\n".join(out)

    # ---------------------------------------------------------------- 30/11/2026 (v2.1, F5): ronda, registro de preguntas y sincronización
    def previsualizar_ronda_fichas(self, modo=None, ambito=None, entidad=None, correcciones=True, reenviar=None, motivo_reenvio=None, **filtros) -> str:
        """Antes de una ronda real: por equipo, conteos antes/después (agrupadas, ya resueltas, ya enviadas, nuevas, correcciones, dudas). No
        emite nada: ni ficheros, ni registro, ni marcas de correcciones en la ingesta."""
        equipos, conjunta = filtros.pop("equipos", None), bool(filtros.pop("conjunta", False))
        try:
            sel = FR.Seleccion.de(modo=modo, ambito=ambito, entidad=entidad, equipos=equipos, conjunta=conjunta, **filtros)
            FR.reenvio_de(reenviar, motivo_reenvio)
        except FR.ErrorFicha as e:
            raise ErrorKortex(str(e)) from None
        ix = self._ix_fichas()
        reglas, _, aviso_r = self._reglas_nivel()
        fb, aviso_f = self._feedback_pendiente() if correcciones is not False else ([], None)
        niveles, aviso_n = None, None
        if conjunta:
            try:
                niveles = self._niveles_conjunta(ix, sel)
            except ErrorKortex as e:
                aviso_n = str(e)
        try:
            r = FR.previsualizar_ronda(ix, self._registro(), equipos=equipos, conjunta=conjunta, reglas=reglas, feedback=fb, niveles=niveles,
                                       reenviar=reenviar, motivo_reenvio=motivo_reenvio, modo=modo, ambito=ambito, entidad=entidad, **filtros)
        except FR.ErrorFicha as e:
            raise ErrorKortex(str(e)) from None
        reg_ = r["registro"]
        out = [f"PREVISUALIZACIÓN DE LA RONDA · KB {self.cid} versión {self._D[0]} · no se ha emitido nada (ni fichas, ni registro, ni marcas)",
               "Registro de preguntas de este puesto (la última de cada elemento): " + (" · ".join(f"{k} {reg_[k]}" for k in FR.ESTADOS_PREGUNTA if reg_.get(k)) or "vacío"),
               *[f"Aviso: {a}" for a in (aviso_r, aviso_f, aviso_n) if a]]
        for x in r["rondas"]:
            quien = ("Ficha conjunta " if x["conjunta"] else "Equipo ") + (", ".join(x["equipos"]) or "sin equipo")
            if x.get("bloqueo"):
                out.append(f"- {quien}: no se puede preparar ({_r(x['bloqueo'], 300)})")
                continue
            c = x["cuentas"]
            out.append(f"- {quien}: {c['elementos_antes']} elementos a preguntar sin el registro → {c['elementos_despues']} con él, en {c['tarjetas']} tarjetas · "
                       f"ya enviadas {c['ya_enviadas']} (entrega registrada {c['ya_enviadas_entrega_consta']}, desconocida {c['ya_enviadas_entrega_desconocida']}) · "
                       f"ya respondidas sin aplicar {c['ya_resueltas']} · agrupadas {c['agrupadas']} · iguales a lo ya confirmado {c['equivalentes_a_confirmado']} · "
                       f"enlazadas a una pregunta ya enviada {c['enlazadas_a_enviadas']}")
            out.append(f"  de lo que queda: nuevas {c['nuevas']} · de rondas anteriores {c['pendientes_previas']} · dudas {c['dudas']} (contradicciones "
                       f"{c['contradicciones']}, cuarentena {c['cuarentena']}) · compartición a preguntar al propietario {c['comparticion_a_preguntar']} "
                       f"(ya preguntada {c['comparticion_ya_enviada']}) · correcciones de usuarios {c['correcciones_a_preguntar']} (ya en ficha "
                       f"{c['correcciones_ya_enviadas']}) · puntos de revisión abiertos en su vista {c['puntos_revision_abiertos']}")
            if x.get("politica_kqe"):
                out.append("  " + FR.texto_politica(x["politica_kqe"]))
            if x.get("ya_enviadas_por_ficha"):
                out.append("  ya enviadas en: " + ", ".join(f"{k} ({v})" for k, v in x["ya_enviadas_por_ficha"].items()))
        t = r["total"]
        if len(r["rondas"]) > 1 and t:
            out.append(f"Total: {t.get('elementos_antes', 0)} → {t.get('elementos_despues', 0)} elementos · ya enviadas {t.get('ya_enviadas', 0)} · "
                       f"ya respondidas {t.get('ya_resueltas', 0)} · agrupadas {t.get('agrupadas', 0)} · nuevas {t.get('nuevas', 0)} · dudas {t.get('dudas', 0)} · "
                       f"correcciones {t.get('correcciones_a_preguntar', 0)}")
        if r["cuarentena_fuera_de_fichas"]:
            out.append(f"En cuarentena fuera de la KB servida (conflictos de reconciliación excluidos): {r['cuarentena_fuera_de_fichas']}: no entran en las fichas; "
                       "van a la revisión específica del equipo responsable.")
        out.append("Para emitir: generar_fichas_revision con los mismos filtros (sin previsualizar). Lo ya enviado y vigente no se repite salvo reenviar=[…] "
                   "con motivo_reenvio; una ficha que no llegó a enviarse se marca con fichas_revision(accion=\"entrega\", estado=\"no_enviada\"). "
                   "Las fichas se entregan por el canal autorizado del equipo Kortex, no desde aquí.")
        return "\n".join(out)

    def _sincronizar_fichas(self, reg=None, ix=None) -> str:
        """Mejor esfuerzo: lo emitido y los cambios de estado de las fichas, a la web de la KB (POST …/v2/fichas/emitidas y …/v2/fichas/estado),
        SOLO metadatos. Si la ruta no está (404) o falla, se queda en local pendiente de sincronizar (fichas_revision(accion="sincronizar"))."""
        try:
            reg = reg or self._registro()
            st = reg.sincronizacion()
            em, es = st.setdefault("emitidas", {}), st.setdefault("estados", {})
            pend = [p for p in st.get("pendientes") or [] if isinstance(p, dict) and p.get("tipo") in ("emitidas", "estado") and p.get("ficha_id")]
            fichas = sorted((f for f in reg.fichas() if isinstance(f, dict) and f.get("ficha_id")), key=FR._orden_ficha)
            cola = {(p["tipo"], p["ficha_id"]) for p in pend}
            for f in fichas:
                if f["ficha_id"] not in em and ("emitidas", f["ficha_id"]) not in cola:
                    pend.append({"tipo": "emitidas", "ficha_id": f["ficha_id"], "cuerpo": FR.emision_metadatos(f, ix), "intentos": 0, "desde": FR.ahora_iso()})
            if ix is not None:
                por_id = {f["ficha_id"]: f for f in fichas}
                for fid, e in FR.estados_fichas(reg, ix).items():
                    pend = [p for p in pend if not (p["tipo"] == "estado" and p["ficha_id"] == fid)]          # solo cuenta el último estado
                    if e["estado"] != es.get(fid, "emitida"):
                        pend.append({"tipo": "estado", "ficha_id": fid, "intentos": 0, "desde": FR.ahora_iso(),
                                     "cuerpo": {"ficha_id": fid, "estado": e["estado"], "at": FR.ahora_iso(),
                                                **({"objetos_resueltos": e["objetos_resueltos"]} if e["estado"] == "resuelta" and e["objetos_resueltos"] else {}),
                                                **({"elementos": vs} if (vs := FR.versiones_emision(por_id.get(fid) or {})) else {})}})
            enviados, parada, resto, bloq = 0, None, [], set()
            for p in pend:
                if parada is not None or p["ficha_id"] in bloq:
                    resto.append(p)
                    continue
                try:
                    self.s.pedir("POST", self._p(f"v2/fichas/{p['tipo']}"), cuerpo=p["cuerpo"], ruta_nueva=True)
                except ErrorKortex as e:
                    p["intentos"] = int(p.get("intentos") or 0) + 1
                    p["ultimo_error"] = {"estado": e.estado, "clase": type(e).__name__, "en": FR.ahora_iso()}
                    resto.append(p)
                    if isinstance(e, (RutaNoDisponible, SesionCaducada)) or e.estado in (None, 403, 404, 405, 429, 500, 501, 502, 503, 504):
                        parada = e                               # la ruta no está o el servicio falla: el resto, en la próxima
                    else:
                        bloq.add(p["ficha_id"])                  # rechazado para esta ficha: sus estados esperan a su emisión
                    continue
                enviados += 1
                if p["tipo"] == "emitidas":
                    em[p["ficha_id"]] = FR.ahora_iso()
                else:
                    es[p["ficha_id"]] = p["cuerpo"]["estado"]
            st["pendientes"] = resto
            reg.guardar_sincronizacion(st)
            try:                                                 # KQE v2 R2: el estado efectivo de las fichas también en AWS (KQE#FICHA)
                xs = FR.kqe_sincronizacion(reg, ix)
                for k in range(0, len(xs), 200):
                    self.s.pedir("POST", "kqe/fichas/sincronizar", cuerpo={"fichas": xs[k:k + 200]}, ruta_nueva=True)
            except ErrorKortex:
                pass
        except Exception as e:  # noqa: BLE001 — de mejor esfuerzo: nunca rompe la operación local
            return f"Sincronización con la web de la KB: no se ha podido preparar ({type(e).__name__}); se reintentará con fichas_revision(accion=\"sincronizar\")."
        if not resto:
            return f"Sincronización con la web de la KB: {enviados} envíos, nada pendiente." if enviados else ""
        motivo = ("la ruta todavía no está desplegada en la API de la KB" if isinstance(parada, RutaNoDisponible)
                  else f"la API de la KB respondió {parada.estado or 'sin respuesta'}" if parada is not None else "algunas fichas no se aceptaron")
        return (f"Sincronización con la web de la KB: {enviados} envíos; {len(resto)} quedan pendientes en este puesto ({motivo}). "
                "Se reintenta en la próxima operación de fichas o con fichas_revision(accion=\"sincronizar\").")

    SIN_AFIRMACIONES = FR.SIN_AFIRMACIONES

    def generar_fichas_revision(self, modo=None, ambito=None, entidad=None, carpeta=None, afirmaciones=None, correcciones=True, un_html=True,
                                previsualizar=False, reenviar=None, motivo_reenvio=None, tecnica=False, **filtros) -> str:
        """24/11/2026: filtros = los de FR.Seleccion.de (estados, equipos, colecciones, documentos, lotes, desde, tipos, familias, entidades,
        origen, incluir_validado, max_tarjetas). Sin modo ni estados: todo lo pendiente. afirmaciones: el borrador relleno de
        preparar_afirmaciones_ficha (ruta, texto JSON o diccionario). Las correcciones de usuarios que lleve se marcan «en_ficha».
        30/11/2026 (v2.1, F5): previsualizar=True no emite nada (previsualizar_ronda_fichas); lo ya enviado y vigente no se repite salvo
        reenviar (con motivo_reenvio); lo emitido se sincroniza (solo metadatos) con la web de la KB, de mejor esfuerzo.
        01/12/2026 (KQE v2, R4): grupos=[{titulo, objetos}] ordena y titula las tarjetas por concepto (con afirmaciones o sin ellas; el HTML,
        el sello y la importación son los de siempre). previsualizar=True con afirmaciones comprueba además el borrador sin emitir nada.
        02/12/2026: una ficha de equipo SIEMPRE lleva preguntas redactadas en lenguaje del negocio (afirmaciones=<borrador relleno>) y sale con la
        plantilla funcional. Sin afirmaciones NO se emite nada (error con el flujo). tecnica=True, solo para el equipo Kortex, da la ficha técnica de
        siempre (entidades, relaciones y líneas de la KB): no se entrega a los equipos."""
        if previsualizar:
            txt = self.previsualizar_ronda_fichas(modo, ambito, entidad, correcciones, reenviar, motivo_reenvio, **filtros)
            if afirmaciones is not None:
                txt += "\n" + self.comprobar_afirmaciones_ficha(afirmaciones, modo, ambito, entidad, reenviar, motivo_reenvio, **filtros)
            return txt
        if afirmaciones is None and not tecnica:                 # 02/12/2026: sin preguntas redactadas no se emite nada (ni ficheros ni registro)
            raise ErrorKortex(self.SIN_AFIRMACIONES)
        if afirmaciones is not None and tecnica:
            raise ErrorKortex("tecnica=True y afirmaciones son incompatibles: con afirmaciones la ficha sale siempre con la plantilla funcional. "
                              "La ficha técnica (tecnica=True) es solo para el equipo Kortex y se pide sin afirmaciones.")
        try:
            sel = FR.Seleccion.de(modo=modo, ambito=ambito, entidad=entidad, **filtros)   # se valida antes de leer la KB
            if afirmaciones is not None:
                afirmaciones = FR.leer_afirmaciones(afirmaciones)
        except FR.ErrorFicha as e:
            raise ErrorKortex(str(e)) from None
        ix = self._ix_fichas()
        dest = Path(carpeta).expanduser() if carpeta else config.descargas() / "fichas_revision"
        try:
            niveles = self._niveles_conjunta(ix, sel) if sel.conjunta else None      # 27/11/2026 (v2): permisos de la conjunta
            lote, cob, fichas = FR.generar(ix, modo, self._D[0], self.cid, self._registro(), dest, seleccion=sel, afirmaciones=afirmaciones,
                                           funcional=bool(afirmaciones is not None),
                                           niveles=niveles, emisor=self.s.usuario() or "",
                                           correcciones=correcciones is not False, un_html=un_html is not False,
                                           excluir_enviadas=True, reenviar=reenviar, motivo_reenvio=motivo_reenvio)    # 30/11/2026 (F5)
        except FR.ErrorFicha as e:
            raise ErrorKortex(str(e)) from None
        sincro = self._sincronizar_fichas(ix=ix)                          # 30/11/2026 (F5): emitidas (y sustituidas, si se reenvía)
        marcadas = None
        if (cob.get("correcciones") or {}).get("ids"):                    # 24/11/2026: lo que ya va en una ficha no vuelve a salir
            try:
                r = self.marcar_feedback(cob["correcciones"]["ids"], "en_ficha", ref=lote.name)
                marcadas = f"Correcciones de usuarios en estas fichas: {len(cob['correcciones']['ids'])} (marcadas «en_ficha»: {r.get('marcadas', 0)})."
            except ErrorKortex as e:
                marcadas = (f"Aviso: las {len(cob['correcciones']['ids'])} correcciones de usuarios de estas fichas NO se han podido marcar «en_ficha» "
                            f"({_r(e, 160)}): saldrían otra vez en la próxima tanda.")
        E, R = cob["entidades"], cob["relaciones"]
        humanas = sum(1 for m in fichas for i in m["items"] if i["revision_estado"])
        dudosas = sum(1 for m in fichas for i in m["items"] if i.get("dudosa"))
        out = [f"Fichas {FR.CORTO[cob['modo']]} · {FR.MODOS[cob['modo']]} · KB {self.cid} versión {cob['huella']}",
               "Qué se pregunta: " + cob["seleccion_txt"],
               *[f"Aviso: {a}" for a in cob.get("avisos") or []],
               f"A revisar: {E['a_revisar']} entidades (de {E['total_kb']}; por confianza {compacto(E['por_confianza'], 120)}) y {R['a_revisar']} relaciones "
               f"(de {R['total_kb']}; {compacto(R['por_confianza'], 120)}), en {sum(len(m['tarjetas']) for m in fichas)} tarjetas de entidad y {len(fichas)} fichas",
               f"Con dudas (necesitan respuesta en su línea; el «Sí» de la tarjeta no las aprueba): {dudosas} · cumplen todos los controles: "
               f"{E['a_revisar'] + R['a_revisar'] - dudosas}",
               f"Cobertura: perdidas {len(E['perdidas'])} entidades y {len(R['perdidas'])} relaciones · repetidas {len(E['repetidas'])} y {len(R['repetidas'])} · "
               f"cada relación se revisa una sola vez ({R['referencias_a_otra_tarjeta']} aparecen además como referencia en la otra entidad)",
               f"Solo como contexto: {E['solo_contexto']} entidades y {R['solo_contexto']} relaciones · fuera del lote: {E['fuera_del_lote']} entidades y "
               f"{R['fuera_del_lote']} relaciones · entidades a revisar sin relaciones: {cob['entidades_sin_relaciones_a_revisar']}",
               f"Con decisión de una persona: {humanas} (solo VALIDADO es definitivo: lo pone una persona; lo demás está pendiente)"]
        if cob.get("afirmaciones"):                                        # 24/11/2026
            a = cob["afirmaciones"]
            out.append(f"Con afirmaciones: {a['total']} en {a['tarjetas']} tarjetas ({a['dudas']} de tipo «duda"
                       + (f"», {a['comparticion']} de compartición" if a.get("comparticion") else "»") + "). Cada tarjeta pregunta por sus "
                       "afirmaciones; las líneas técnicas van plegadas en «Detalle técnico (solo para el equipo Kortex)».")
        if marcadas:
            out.append(marcadas)
        if (cob.get("filtro") or {}).get("politica_kqe"):                   # 02/12/2026
            out.append(FR.texto_politica(cob["filtro"]["politica_kqe"]))
        red = (cob.get("filtro") or {}).get("redundancia") or {}            # 30/11/2026 (v2.1, F5): lo que no se repite (no va al HTML)
        out += [f"Sin repetir: {a}" for a in red.get("avisos") or []]
        if reenviar:
            out.append(f"Reenvío explícito (motivo: «{_r(motivo_reenvio, 160)}»): lo reenviado sustituye a su pregunta anterior en el registro.")
        out.append("Registro de preguntas: emitidas (la entrega NO consta hasta registrarla con fichas_revision(accion=\"entrega\", …), con constancia).")
        if sincro:
            out.append(sincro)
        if len(fichas) == 1:                                                # 25/11/2026: un solo HTML, sin índice
            out += [f"Carpeta: {lote}", f"Ficha (un solo HTML para entregar): {fichas[0]['fichero']} · cobertura: {lote / 'cobertura.json'}",
                    *([f"Secciones: {len(fichas[0]['secciones'])} (" + ", ".join(x['titulo'] for x in fichas[0]['secciones'][:6])
                       + (" …" if len(fichas[0]['secciones']) > 6 else "") + ")"] if fichas[0].get("secciones") else []), "Fichas:"]
        else:
            out += [f"Carpeta: {lote}", f"Índice: {lote / 'indice.html'} · cobertura: {lote / 'cobertura.json'}", "Fichas:"]
        for m in fichas:
            ne = sum(1 for i in m["items"] if i["clase"] == "ENT")
            nr = sum(1 for i in m["items"] if i["clase"] == "REL")
            out.append(f"- {m['ficha_id']} · {m['titulo']} · {len(m['tarjetas'])} tarjetas · {ne} entidades y {nr} relaciones a revisar"
                       + (f" · {len(m['afirmaciones'])} afirmaciones" if m.get("afirmaciones") else "") + f" · {Path(m['fichero']).name}")
        out.append("Cada ficha se responde sin conexión y descarga un JSON de respuestas; impórtalo con importar_respuestas_ficha.")
        return "\n".join(out)

    def comprobar_afirmaciones_ficha(self, afirmaciones, modo=None, ambito=None, entidad=None, reenviar=None, motivo_reenvio=None, **filtros) -> str:
        """01/12/2026 (KQE v2, R4): el validador del generador SIN emitir (ni ficheros, ni registro, ni marcas, ni sincronización): si el
        borrador vale para esta selección (grupos incluidos) y esta versión de la KB, y cómo saldrían las tarjetas."""
        try:
            sel = FR.Seleccion.de(modo=modo, ambito=ambito, entidad=entidad, **filtros)
            ix = self._ix_fichas()
            niveles = self._niveles_conjunta(ix, sel) if sel.conjunta else None
            r = FR.comprobar_afirmaciones(ix, self._D[0], self._registro(), afirmaciones, sel, niveles=niveles, excluir_enviadas=True,
                                          reenviar=reenviar, motivo_reenvio=motivo_reenvio)
        except (FR.ErrorFicha, ErrorKortex) as e:
            return f"Borrador de afirmaciones: NO VALE para emitir con esta selección: {e}"
        secs = r["secciones"]
        out = [f"Borrador de afirmaciones: VÁLIDO para esta selección y la KB {self.cid} versión {self._D[0]} (comprobado sin emitir nada) · "
               f"{r['afirmaciones']} afirmaciones ({r['dudas']} dudas) en {r['tarjetas']} tarjetas",
               (f"Orden por concepto ({len(secs)} secciones" + (f"; {r['sin_concepto']} tarjetas en «{FR.OTROS_CONCEPTOS}»" if r["sin_concepto"] else "") + "): "
                if r["por_concepto"] else f"Orden por ámbito y tema ({len(secs)} secciones): ")
               + "; ".join(f"{x['titulo']} ({len(x['tarjetas'])})" for x in secs[:15]) + (" …" if len(secs) > 15 else "")]
        return "\n".join(out)

    def importar_respuestas_ficha(self, ficheros, responsable=None, atestacion=None) -> str:
        """27/11/2026 (v2): las respuestas vienen de un HTML respondido sin conexión: el HMAC prueba que la ficha la emitió este MCP, no
        quién respondió. Se exige que el revisor sea quien importa (mismo correo que la sesión) o la atestación explícita del responsable
        autorizado (responsable + atestacion); sin ella no se importa. Un fichero ya importado sin atestación se puede volver a pasar con
        ella para añadírsela."""
        rutas = []
        for x in ([ficheros] if isinstance(ficheros, str) else ficheros or []):
            p = Path(str(x)).expanduser()
            rutas += sorted(p.glob("respuestas_*.json")) if p.is_dir() else [p]
        if not rutas:
            raise ErrorKortex("Indica el fichero (o la carpeta) con las respuestas descargadas de la ficha (respuestas_FR-….json).")
        ix, reg, usuario = self._ix_fichas(), self._registro(), self.s.usuario() or "admin"
        out, importadas = [], False
        for p in rutas:
            try:
                texto = p.read_text(encoding="utf-8")
            except OSError as e:
                out.append(f"✗ {p.name}: no se puede leer ({type(e).__name__}).")
                continue
            try:
                j = FR.leer_respuestas(texto)
            except FR.ErrorFicha as e:
                out.append(f"✗ {p.name}: {e}")
                continue
            rev = j.get("revisor") if isinstance(j.get("revisor"), dict) else {}
            ver = FR.verificacion_de({k: FR.limpio(rev.get(k), 200) for k in ("nombre", "correo", "ambito")}, usuario, responsable, atestacion)
            if ver["grado"] == "DECLARADA":
                out.append(f"✗ {p.name}: respuestas de una ficha respondida sin conexión; el revisor declarado ("
                           f"{FR.limpio(rev.get('correo') or rev.get('nombre'), 120) or 'sin identificar'}) no es quien importa ({usuario}). "
                           "Hace falta la atestación explícita del responsable autorizado: vuelve a llamar con responsable=<correo del "
                           "responsable> y atestacion=<cómo se ha comprobado que estas respuestas son suyas o las aprueba, y cuándo>. No se ha importado.")
                continue
            ficha_reg = reg.ficha(j.get("ficha_id")) or {}
            try:
                c_ = self._confirmar("Kortex · importar respuestas de una ficha",
                                     f"¿Importar las respuestas de la ficha {FR.limpio(j.get('ficha_id'), 40)} ({FR.limpio(ficha_reg.get('titulo'), 120) or 'sin título'})?\n\n"
                                     f"Revisor DECLARADO en el fichero: {FR.limpio(rev.get('nombre'), 120) or '—'} <{FR.limpio(rev.get('correo'), 120) or '—'}> · "
                                     f"ámbito {FR.limpio(rev.get('ambito'), 80) or '—'}\n"
                                     + (f"Responsable que lo atesta: {ver['responsable']}\nAtestación: «{_r(ver['atestacion'], 300)}»\n" if ver["grado"] == "ATESTADA"
                                        else "El revisor declarado es quien importa (tu sesión).\n")
                                     + "\nAl decir «Sí» confirmas que estas respuestas son de esa persona (o que el responsable las aprueba). "
                                     "No se cambia nada en la KB todavía.", tipo="atestacion_importador",
                                     revisor_declarado={k: FR.limpio(rev.get(k), 200) for k in ("nombre", "correo", "ambito")})
            except ErrorKortex as e:
                out.append(f"✗ {p.name}: {e}")
                continue
            ver = {**ver, "confirmacion": c_}                     # 27/11/2026 (v2): sin escritorio, «ninguna»: luego solo como propuesta
            previa = next((x for x in reg.importaciones() if x.get("huella_fichero") == hashlib.sha256(texto.encode("utf-8")).hexdigest()), None)
            if previa and (previa.get("verificacion") or {}).get("grado") not in ("SESION", "ATESTADA"):
                previa["verificacion"] = ver                       # una importación anterior a la v2: se le añade la atestación
                previa.setdefault("importador", previa.get("importada_por"))
                reg.guardar_importacion(previa)
                out.append(f"✓ {previa['importacion_id']}: atestación añadida ({FR.GRADOS[ver['grado']]}; responsable {ver['responsable']}).")
                continue
            try:
                imp = FR.importar(texto, reg, ix, self._D[0], usuario, nombre_fichero=str(p), verificacion=ver,     # 27/11/2026 (v2): traduce
                                  traducir=self.traducir_ids, foto=self._foto_de)                              # tras verificar el sello
            except FR.ErrorFicha as e:
                out.append(f"✗ {p.name}: {e}")
                continue
            reg.guardar_importacion(imp)
            out.append(self._informe_importacion(imp, ix))
            importadas = True
            try:                                                           # KQE v2 §13.8 (VERIFDOC): respuestas de los controles → calibración
                from . import kqe_controles as KC
                l_ = KC.tras_importar(self.s, reg, imp)
                if l_:
                    out.append(l_)
            except Exception as e:  # noqa: BLE001 — de mejor esfuerzo: nunca rompe la importación
                out.append(f"Controles de calidad: no se han podido revisar ({type(e).__name__}).")
        out.append("\nNada se ha cambiado en la KB. Para ver las decisiones que habría que guardar: previsualizar_correcciones_ficha(importacion=…).")
        if importadas:                                                     # 30/11/2026 (F5): estado «respondida» a la web de la KB
            s_ = self._sincronizar_fichas(reg, ix)
            if s_:
                out.append(s_)
        return "\n".join(out)

    def _informe_importacion(self, imp, ix) -> str:
        res = FR.resumen_importacion(imp)
        rv = imp["revisor_declarado"]
        ver = imp.get("verificacion") or {}
        lin = [f"\n✓ {imp['importacion_id']} · ficha {imp['ficha_id']} ({imp['ficha_titulo']})",
               f"Emitida por: {imp.get('emisor') or '— (ficha anterior a la v2)'} · el sello solo prueba que la ficha salió de este registro",
               f"Revisor DECLARADO en el fichero: {rv.get('nombre') or '—'} · {rv.get('correo') or '—'} · ámbito {rv.get('ambito') or '—'}",
               f"Verificación del revisor: {ver.get('grado') or 'DECLARADA'} ({FR.GRADOS.get(ver.get('grado') or 'DECLARADA')})"
               + (f" · responsable {ver['responsable']}: «{_r(ver.get('atestacion'), 200)}»" if ver.get("grado") == "ATESTADA" else ""),
               f"Importado por (usuario autenticado): {imp['importada_por']} · {imp['importada_en']}"]
        if ver and not CONF.humana(ver.get("confirmacion")):              # 27/11/2026 (v2)
            lin.append("⚠ No se ha confirmado en el escritorio (sin diálogo): lo que salga de esta importación irá al servidor como PROPUESTA.")
        n_ia = (imp.get("procedencia") or {}).get("respuestas_desde_propuesta_ia")
        if n_ia:
            lin.append(f"{n_ia} respuestas vienen de la propuesta de Claude cargada en la ficha (la persona las ha descargado como suyas).")
        med = (imp.get("procedencia") or {}).get("medicion")
        if med and med.get("con_propuesta_ia"):                             # 27/11/2026 (v2): solo lo observable; no es una tasa de acierto
            lin.append(f"Propuesta de Claude → respuesta de la persona (solo lo observable; NO es una tasa de acierto): {med['con_propuesta_ia']} "
                       f"con la marca de la propuesta · mantenidas {med['mantenidas']} · cambiadas por la persona {med['cambiadas']} · "
                       f"sin marca (no comparable) {med['sin_marca']}"
                       + (f" · {med['horas_desde_emision_hasta_descarga']} h desde que se emitió la ficha hasta que se descargaron las respuestas"
                          if med.get("horas_desde_emision_hasta_descarga") is not None else ""))
        if imp.get("seleccion_txt"):                                       # 24/11/2026: qué se preguntó en esa ficha
            lin.append(f"Qué se preguntó: {imp['seleccion_txt']}")
        lin += [f"Aviso: {a}" for a in imp["avisos"]]
        if res["n_afirmaciones"]:                                          # 24/11/2026: lo que dijo el revisor de cada afirmación
            a = res["afirmaciones"]
            lin.append(f"Afirmaciones: {res['n_afirmaciones'] - a['']} de {res['n_afirmaciones']} respondidas · Sí {a['SI']} · Parcialmente {a['PARCIAL']} · "
                       f"No {a['NO']} · No lo sé {a['SIN_INFORMACION']} · fuera de su ámbito {a['FUERA_DE_AMBITO']}")
            for x in [x for x in imp["afirmaciones"] if x["respuesta"] in ("NO", "PARCIAL")][:15]:
                lin.append(f"  - {x['id']} «{_r(x['texto'], 160)}» → {FR.RESPUESTAS_CONJUNTO[x['respuesta']]}"
                           + (f": «{_r(x['comentario'], 200)}»" if x["comentario"] else " (sin comentario)"))
        e, r = res["ENT"], res["REL"]
        if sum(e.values()):
            lin.append(f"Entidades: confirmadas {e['CORRECTA']} · nombre a corregir {e['CORREGIR_NOMBRE']} · tipo a corregir {e['CORREGIR_TIPO']} · "
                       f"duplicadas {e['DUPLICADO']} · rechazadas {e['INCORRECTA']} · sin información {e['SIN_INFORMACION']} · fuera de su ámbito "
                       f"{e['FUERA_DE_AMBITO']} · sin revisar {e['SIN_REVISAR']}")
        lin.append(f"Relaciones: confirmadas {r['CORRECTA']} (de golpe {res['en_grupo']}) · rechazadas {r['INCORRECTA']} · a matizar {r['PARCIAL']} · "
                   f"otro tipo {r.get('OTRO_TIPO', 0)} · dirección al revés {r.get('DIRECCION', 0)} · sin información {r['SIN_INFORMACION']} · fuera de su ámbito "
                   f"{r['FUERA_DE_AMBITO']} · sin revisar {r['SIN_REVISAR']} · aportaciones {res['aportaciones']} · errores de contexto {res['contexto']}")
        cambios = [i for i in imp["items"] if i["respuesta"] in FR.CON_CAMBIO]
        if cambios:
            lin.append("Con cambios propuestos:")
            for i in cambios[:25]:
                datos = "".join(f" · {k.replace('_', ' ')}: {_r(i[k], 120)}" for k in ("nombre_nuevo", "tipo_nuevo", "duplicado_de", "motivo", "correccion") if i.get(k))
                lin.append(f"  - [{i['clase']}] {ix.describir(i['objeto'], i['clase'])} · {FR.RESP[i['clase']][i['respuesta']]}{datos}")
        vig = {}                                                            # 27/11/2026 (v2): ids históricos y vigencia de lo revisado
        for i in imp["items"]:
            vig[i.get("vigencia") or "IGUAL"] = vig.get(i.get("vigencia") or "IGUAL", 0) + 1
        if set(vig) - {"IGUAL"}:
            txt = {"MISMO_HECHO": "mismo hecho con evidencia o alias nuevos (la respuesta vale)", "TRADUCIDA": "con otro identificador, traducido (vale)",
                   "MATERIAL": "con otro alcance (para revisar)", "SIN_TRADUCCION": "sin traducción posible (para revisar)",
                   "NO_VERIFICABLE": "sin poder comprobar el original (para revisar)", "DESAPARECIDA": "ya no están (sin traducción disponible)"}
            lin.append("Desde la ficha: " + " · ".join(f"{txt.get(k, k.lower())} {v}" for k, v in vig.items() if k != "IGUAL"))
        rg = imp.get("regenerar") or {}
        if rg.get("objetos") or rg.get("sin_correspondencia"):
            lin.append(self._txt_regenerar(rg))
        conf = [i for i in imp["items"] if i["estado"] != "OK"]
        lin.append(f"Conflictos, para revisar y obsoletas: {len(conf)}" + (" · " + compacto(res["estados"], 120) if conf else ""))
        lin += [f"  - [{i['clase']}] {ix.describir(i['objeto'], i['clase'])} · {i['estado']}: {'; '.join(i['notas'])}" for i in conf[:20]]
        coinc = [i for i in imp["items"] if any(n.startswith("coincide con") for n in i["notas"])]
        if coinc:
            lin.append(f"Coinciden con otras revisiones: {len(coinc)}")
        f = FR.plan(imp, ix, acreditacion="simulación: revisor acreditado")["filas"]
        n = {k: len(v) for k, v in f.items()}
        lin.append(f"Cambios que serían necesarios SI se acredita al revisor (lo que está para revisar otra vez, {n['revisar']}, nunca se aplica): "
                   f"aprobar {n['aprobar']} · rechazar {n['rechazar']} · corregir nombre "
                   f"{n['corregir_nombre']} · corregir tipo {n['corregir_tipo']} · invertir {n['invertir']} · otro tipo de relación "
                   f"{n['corregir_relacion']} · fusionar {n['fusionar']} · compartición a fijar {n['fijar_nivel']} · correcciones de usuarios "
                   f"descartadas {n['feedback_descartado']} · por interpretar (matices: Claude propone la operación buena) "
                   f"{n['por_interpretar']} · excluidas {n['excluidas']} · sin cambio {n['sin_cambio'] + n['fuera_ambito']}")
        return "\n".join(lin)

    @staticmethod
    def _txt_regenerar(rg) -> str:
        """27/11/2026 (v2): cómo volver a preguntar SOLO lo que ha cambiado (el resto de la ficha sigue valiendo)."""
        objs, sin = list(rg.get("objetos") or []), list(rg.get("sin_correspondencia") or [])
        out = []
        if objs:
            filtros = [f"objetos={json.dumps(objs[:60], ensure_ascii=False)}" + (" …" if len(objs) > 60 else "")]
            if rg.get("equipos"):
                filtros.append(f"equipos={json.dumps(rg['equipos'], ensure_ascii=False)}")
            if rg.get("conjunta"):
                filtros.append("conjunta=true")
            out.append(f"Para revisar otra vez: {FR._pl(len(objs), 'elemento', 'elementos')} (lo demás de la ficha sigue valiendo). Regenera SOLO eso: "
                       f"preparar_afirmaciones_ficha({', '.join(filtros)}) y después generar_fichas_revision con los mismos filtros.")
        if sin:
            out.append(f"Sin correspondencia en la KB actual ({len(sin)}): " + ", ".join(sin[:12]) + (" …" if len(sin) > 12 else "")
                       + " — no se aplica nada y no hay nada que regenerar con ese id.")
        return "\n".join(out)

    def previsualizar_correcciones_ficha(self, importacion, acreditacion=None, ambito_acreditado=None, operaciones_adicionales=None) -> str:
        """23/11/2026: lo que dicen las fichas se traduce a OPERACIONES (kbweb_operaciones) y se previsualiza con la KB servida real
        antes/después. Lo correcto se valida; lo falso se rechaza; dirección, otro tipo y duplicado se aplican; los matices quedan
        «por interpretar» con sugerencias: Claude propone la operación buena y la pasa en operaciones_adicionales."""
        reg, ix = self._registro(), self._ix_fichas()
        ids = [importacion] if isinstance(importacion, str) else list(importacion or [])
        if not ids:
            raise ErrorKortex("Indica la importación (IMP-…) que devolvió importar_respuestas_ficha.")
        ops, out, sin_acreditar, acreditadas, por_interp, revisores = [], [], 0, [], [], []
        fb = {"incorporada": [], "descartada": []}                          # 24/11/2026: qué correcciones de usuarios se resuelven
        secciones = (("revisar", "Para revisar otra vez (ha cambiado desde la ficha o no se puede traducir: NO se aplica; se regenera solo esto)"),
                     ("aprobar", "Se validan (lo confirma el revisor)"), ("rechazar", "Se rechazan (sin borrar: reversible)"),
                     ("corregir_nombre", "Se corrige el nombre"), ("corregir_tipo", "Se corrige el tipo"),
                     ("invertir", "Se invierte la relación (la dirección estaba al revés)"), ("corregir_relacion", "Se cambia el tipo de la relación"),
                     ("fusionar", "Se fusionan (el revisor dice que son la misma entidad)"),
                     ("fijar_nivel", "Se fija lo que Kortex puede compartir (reglas de compartición, FIJAR_NIVEL)"),
                     ("feedback_descartado", "Correcciones de usuarios que el equipo descarta (no cambian la KB)"),
                     ("pendiente_acreditar", "Pendientes de acreditar al revisor (no se escribe nada)"), ("excluidas", "Excluidas"),
                     ("fuera_ambito", "Fuera del ámbito del revisor (sin cambio)"), ("aportaciones", "Aportaciones del revisor (no son evidencia documental)"),
                     ("observaciones_contexto", "Errores señalados en elementos de contexto (para revisar)"))
        for iid in ids:
            imp = reg.importacion(iid)
            if not imp:
                raise ErrorKortex(f"No hay ninguna importación «{iid}» en este puesto (mira fichas_revision).")
            # 27/11/2026 (v2): sin la atestación del responsable (o el propio revisor importando) no se escribe nada, diga lo que diga
            # «acreditacion»: se añade volviendo a importar el fichero con responsable y atestacion
            verificada = (imp.get("verificacion") or {}).get("grado") in ("SESION", "ATESTADA")
            # 27/11/2026 (v2): lo que ha dejado de estar desde la importación se vuelve a traducir (sin la ruta, sale para revisar)
            idos = [i["objeto"] for i in imp.get("items") or [] if i.get("estado") == "OK" and i.get("original")
                    and i["objeto"] not in (ix.ent if i.get("clase") == "ENT" else ix.rel)]
            trad = None
            if idos:
                crudo, aviso_t = self.traducir_ids(idos)
                trad = FR.normalizar_traducciones(crudo) if crudo is not None else None
                if aviso_t:
                    out.append(f"Aviso: {aviso_t}")
            p = FR.plan(imp, ix, acreditacion if verificada else None, ambito_acreditado, traducciones=trad)
            if not verificada:
                out.append(f"⚠ {iid}: importación sin atestación del responsable: no se escribe nada. Vuelve a importar el mismo fichero con "
                           "importar_respuestas_ficha(ficheros, responsable=…, atestacion=…) para añadírsela.")
            f = p["filas"]
            sin_acreditar += len(f["pendiente_acreditar"])
            if p["acreditado"]:
                acreditadas.append(iid)
            rd = p["revisor_declarado"]
            out.append(f"{iid} · ficha {imp['ficha_id']} · revisor declarado {rd.get('nombre') or rd.get('correo') or '—'}"
                       + (f" · ACREDITADO por {p['importada_por']}" if p["acreditado"] else " · SIN ACREDITAR")
                       + (f" · ámbito acreditado {p['ambito_acreditado']}" if p["ambito_acreditado"] else ""))
            if p.get("afirmaciones"):                                      # 24/11/2026: afirmación → elementos
                out.append(f"Afirmaciones → elementos: {len(p['afirmaciones'])}")
                for a in p["afirmaciones"][:30]:
                    out.append(f"  - {a['id']} «{_r(a['texto'], 160)}» → {FR.RESPUESTAS_CONJUNTO.get(a['respuesta'], a['respuesta'])}"
                               + (f": «{_r(a['comentario'], 200)}»" if a.get("comentario") else ""))
                    out += [f"      · [{x['clase']}] {x['descripcion']} [{x['objeto']}]: {x['efecto']}" for x in a["elementos"][:8]]
                    if a.get("clase"):                                     # 24/11/2026: compartición o corrección de usuarios
                        out.append(f"      · {'compartición' if a['clase'] == 'comparticion' else 'corrección de usuarios'}: {a.get('efecto')}"
                                   + (f" ({FR.regla_txt(ix, a)})" if a["clase"] == "comparticion" else ""))
                if len(p["afirmaciones"]) > 30:
                    out.append(f"  … y {len(p['afirmaciones']) - 30} más")
            for k, t in secciones:
                xs = f[k]
                if not xs:
                    continue
                out.append(f"{t}: {len(xs)}")
                for x in xs[:25]:
                    det = self._detalle_fila(x)
                    out.append(f"  - [{x.get('clase') or '—'}] {x['descripcion']} [{x['objeto']}]" + (f" · {_r(det, 220)}" if det else ""))
                if len(xs) > 25:
                    out.append(f"  … y {len(xs) - 25} más")
            por_interp += [{**x, "_imp": iid} for x in f["por_interpretar"]]
            out.append(f"Sin cambio (sin revisar o sin información): {len(f['sin_cambio'])}")
            if p.get("regenerar"):                                         # 27/11/2026 (v2): regenerar SOLO lo afectado
                out.append(self._txt_regenerar(p["regenerar"]))
            ops += [{**o, "procedencia": "respuesta_revisor"} for o in p["operaciones"]]      # 27/11/2026 (v2): lo que respondió el revisor
            revisores.append({"importacion": iid, "revisor_declarado": rd, "verificacion": {k: v for k, v in (imp.get("verificacion") or {}).items()
                                                                                           if k in ("grado", "responsable", "en", "confirmacion")}})
            for k in fb:
                fb[k] += (p.get("feedback") or {}).get(k) or []
        if por_interp:
            out.append(f"\nPOR INTERPRETAR ({len(por_interp)}): el revisor matiza o dice qué es lo correcto. Tradúcelo a operaciones y vuelve a "
                       "llamar con operaciones_adicionales=[…] (lo que afirma el revisor entra VALIDADO). Si el comentario no da para una "
                       "operación concreta, déjalo pendiente y dilo:")
            for x in por_interp[:40]:
                out.append(f"  - [{x['clase']}] {x['descripcion']} [{x['objeto']}] · respuesta: {x['respuesta']}"
                           + (" · (ya se rechaza)" if x.get("ya_se_rechaza") else "") + f" · comentario: «{_r(x.get('comentario'), 300)}»")
                for a in [a for a in x.get("afirmaciones") or [] if a.get("respuesta")][:4]:      # 24/11/2026: lo que se le preguntó
                    out.append(f"      afirmación {a['id']} «{_r(a['texto'], 200)}» → {FR.RESPUESTAS_CONJUNTO.get(a['respuesta'], a['respuesta'])}"
                               + (f": «{_r(a['comentario'], 200)}»" if a.get("comentario") else ""))
                if x.get("clase") == "NIVEL":                                  # 24/11/2026: compartición matizada
                    out.append(f"      Kortex proponía: {x.get('propuesta')} · tradúcelo a FIJAR_NIVEL {{ambito, id, nivel, audiencia?, resto?, motivo, "
                               "origen: \"ficha\", ref}} (si habla de «todo lo de X», sobre el TEMA: ENTITY) o déjalo como está")
                    for d in x.get("documentos_nivel") or []:
                        out.append(f"      documento «{d['nombre']}» [{d['id']}]" + (f" · detectado {d['nivel_detectado']}: {_r(d.get('motivo'), 160)}"
                                                                                  if d.get("nivel_detectado") is not None else ""))
                if x.get("clase") == "CORRECCION":                             # 24/11/2026: corrección de usuarios confirmada o matizada
                    out.append("      " + ("el equipo CONFIRMA la corrección" if x.get("confirmada") else "el equipo la matiza")
                               + ": llévala a la KB con operaciones (CORREGIR_RELACION, FUSIONAR_ENTIDADES, CORREGIR_DESCRIPCION…)")
                    for c_ in x.get("correcciones") or []:
                        out.append(f"      corrección original [{c_['id']}]: «{_r(c_.get('texto'), 300)}»")
                if x.get("entidades_nombradas"):
                    out.append("      entidades que nombra: " + "; ".join(f"{e['nombre']} ({e['tipo']}) [{e['id']}]" for e in x["entidades_nombradas"]))
                if x.get("relaciones"):
                    out.append("      sus relaciones: " + "; ".join(f"{r['texto']} [{r['id']}]" for r in x["relaciones"][:8]))
                for g in x.get("sugerencias") or []:
                    out.append(f"      sugerencia: {compacto({k: v for k, v in g.items() if not k.startswith('_')}, 260)}"
                               + (f"  → {g['_lectura']}" if g.get("_lectura") else ""))
            if len(por_interp) > 40:
                out.append(f"  … y {len(por_interp) - 40} más")
        extra = [x for x in (operaciones_adicionales or []) if isinstance(x, dict)]
        if extra and not acreditadas:
            raise ErrorKortex("Las operaciones adicionales salen de lo que dice el revisor: acredítalo antes (acreditacion=…).")
        # 27/11/2026 (v2): lo que Claude interpreta de los comentarios es una PROPUESTA de la IA, no una respuesta del revisor
        extra = [{**{k: v for k, v in x.items() if not str(k).startswith("_") and k != "procedencia"}, "motivo": x.get("motivo") or "según el comentario del revisor",
                  "procedencia": "propuesta_ia"} for x in extra]
        todas, avisos_n = self._una_regla_por_fuente(ops, extra)
        out += avisos_n
        fb = {k: sorted(set(v)) for k, v in fb.items() if v}
        if not todas and not fb:
            motivo = ("falta acreditar al revisor (pasa acreditacion= con cómo se ha comprobado su identidad y competencia)" if sin_acreditar
                      else "no hay nada aplicable" + (" salvo lo POR INTERPRETAR" if por_interp else ""))
            return "\n".join(out + [f"\nNo hay operaciones que guardar: {motivo}. Nada se ha cambiado."])
        motivo = FR.limpio(f"Fichas {', '.join(acreditadas)} · acreditación: {acreditacion}", 500)
        origen = {"importaciones": ",".join(acreditadas), "via": "fichas_revision"}
        out.append("")
        if todas:
            out.append(self._previsualizar_ops(todas, motivo, origen))
        else:
            out.append("No hay operaciones sobre la KB: solo se marcarán las correcciones de usuarios.")
        if extra:
            out.append(f"Incluye {len(extra)} operaciones interpretadas de los comentarios del revisor.")
        if fb:                                                              # 24/11/2026
            out.append("Correcciones de usuarios: al aplicar se marcarán " + " · ".join(
                f"{len(v)} como {'incorporadas' if k == 'incorporada' else 'descartadas'}" for k, v in fb.items())
                + ("" if extra or not fb.get("incorporada") else " (las confirmadas: si piden cambios en la KB, pásalos antes en operaciones_adicionales)"))
        return self._codigo("fichas", {"operaciones": todas, "motivo": motivo, "origen": origen, "importaciones": acreditadas, "feedback": fb,
                                       "revisores": [x for x in revisores if x["importacion"] in acreditadas]},
                            "\n".join(out) + "\nSe aplican con aplicar_correcciones_ficha(confirmar=<código>).")

    @staticmethod
    def _una_regla_por_fuente(ops, extra) -> tuple[list, list]:
        """24/11/2026: la web de la KB admite una sola regla de compartición por (ámbito, id) en cada lote. Lo que interpreta Claude
        (operaciones_adicionales) manda sobre lo que sale de las fichas; dos fichas que dicen lo mismo, una vez; si se contradicen, ninguna
        (se avisa para que Claude decida)."""
        clave = lambda o: (str(o.get("ambito") or "").upper(), str(o.get("id") or "")) if str(o.get("op") or "").upper() in ("FIJAR_NIVEL", "QUITAR_NIVEL") else None  # noqa: E731
        de_extra = {clave(o) for o in extra if clave(o)}
        vistos, choque, quedan = {}, set(), []
        for o in ops:
            k = clave(o)
            if not k:
                quedan.append(o)
            elif k in de_extra:
                continue
            elif k in vistos:
                if (vistos[k].get("op"), vistos[k].get("nivel"), vistos[k].get("audiencia"), vistos[k].get("resto")) != (o.get("op"), o.get("nivel"), o.get("audiencia"), o.get("resto")):
                    choque.add(k)
            else:
                vistos[k] = o
                quedan.append(o)
        quedan = [o for o in quedan if clave(o) not in choque]
        avisos = [f"⚠ Las fichas no coinciden en qué se puede compartir de {a} {i}: no se fija nada; decide tú y pásalo en operaciones_adicionales."
                  for a, i in sorted(choque)]
        return quedan + extra, avisos

    @staticmethod
    def _detalle_fila(x) -> str:
        if x.get("motivo_exclusion"):
            return x["motivo_exclusion"]
        if x.get("motivo_revisar"):                                         # 27/11/2026 (v2)
            return x["motivo_revisar"] + (f" (id con el que se revisó: {x['objeto_original']})" if x.get("objeto_original") else "")
        if x.get("texto"):
            return x["texto"]
        if x.get("aportacion"):
            return x["aportacion"]
        if x.get("otra"):
            return f"se fusiona en «{x['otra']}»"
        if x.get("nuevo"):
            return f"→ {x['nuevo']}"
        return " · ".join(v for v in (x.get("tipo_nuevo"), x.get("motivo"), x.get("correccion"), x.get("observaciones")) if v)

    def aplicar_correcciones_ficha(self, confirmar) -> str:
        datos = self._confirmado("fichas", confirmar)
        # 27/11/2026 (v2): lo confirma la persona en su escritorio, viendo los revisores declarados y lo que se va a escribir. Si alguna
        # importación no se confirmó en el diálogo al importarla, el lote va como propuesta («ninguna»).
        revs = datos.get("revisores") or []
        ops = datos["operaciones"]
        n_ia = sum(1 for o in ops if o.get("procedencia") == "propuesta_ia")
        fb = datos.get("feedback") or {}
        texto = ("¿Aplicar a la KB lo que dicen estas fichas?\n\n" + "\n".join(
            f"• {x['importacion']}: revisor declarado {x['revisor_declarado'].get('nombre') or '—'} <{x['revisor_declarado'].get('correo') or '—'}>"
            + (f" · atestado por {x['verificacion'].get('responsable')}" if (x.get("verificacion") or {}).get("grado") == "ATESTADA" else "") for x in revs)
                 + f"\n\n{len(ops)} operaciones" + (f" ({n_ia} interpretadas por Claude de los comentarios)" if n_ia else "") + ":\n" + self._ops_txt(ops)
                 + ("\n\nCorrecciones de usuarios que se marcan: " + ", ".join(f"{len(v)} {k}" for k, v in fb.items()) if fb else ""))
        c_ = self._confirmar("Kortex · aplicar fichas a la KB", texto, tipo="atestacion_importador",
                             revisor_declarado=[x["revisor_declarado"] for x in revs], importaciones=[x["importacion"] for x in revs],
                             responsables=sorted({(x.get("verificacion") or {}).get("responsable") or "" for x in revs} - {""}))
        if CONF.humana(c_) and not all(CONF.humana((x.get("verificacion") or {}).get("confirmacion")) for x in revs):
            c_ = {**CONF.ninguna("alguna importación no se confirmó en el diálogo al importarla"), "revisor_declarado": c_.get("revisor_declarado")}
        # 24/11/2026: puede no haber operaciones (solo correcciones de usuarios que marcar)
        r = self._aplicar_ops(ops, datos["motivo"], datos["origen"], c_) if ops else {"estado": 201, "hechas": [], "sin_operaciones": True}
        reg = self._registro()
        for iid in datos.get("importaciones") or []:
            imp = reg.importacion(iid)
            if imp:
                imp.setdefault("aplicaciones", []).append({"lote": r.get("lote"), "decisiones": [h["sk"] for h in r.get("hechas") or []], "en": FR.ahora_iso(),
                                                           "confirmacion": c_.get("tipo"),
                                                           **({"reglas": [x.get("objetos") for x in r.get("reglas") or [] if x.get("ok")]} if r.get("reglas") else {})})
                imp["estado"] = "APLICADA" if r.get("estado") == 201 else "APLICADA_EN_PARTE"
                reg.guardar_importacion(imp)
        out = ["Sin operaciones sobre la KB."] if r.get("sin_operaciones") else [self._texto_aplicado(r)]
        out[-1] += self._nota_confirmacion(c_)
        if fb and r.get("estado") == 201:                                  # 24/11/2026: lo resuelto deja de estar pendiente
            ref = ",".join(datos.get("importaciones") or [])
            for estado, ids in fb.items():
                try:
                    m = self.marcar_feedback(ids, estado, ref=ref, confirmacion=c_)
                    out.append(f"Correcciones de usuarios marcadas «{estado}»: {m.get('marcadas', 0)} de {len(ids)}.")
                except ErrorKortex as e:
                    out.append(f"⚠ No se han podido marcar {len(ids)} correcciones como «{estado}» ({_r(e, 160)}); siguen «en_ficha».")
        elif fb:
            out.append("⚠ No se han marcado las correcciones de usuarios: la aplicación no terminó entera.")
        try:                                                               # 30/11/2026 (F5): «resuelta» a la web de la KB (mejor esfuerzo)
            ix_ = self._ix_fichas()
        except ErrorKortex:
            ix_ = None
        s_ = self._sincronizar_fichas(reg, ix_)
        if s_:
            out.append(s_)
        return "\n".join(out)

    # ================================================================== operaciones directas (23/11/2026): lo mismo que tocando AWS
    def _previsualizar_ops(self, operaciones, motivo, origen=None) -> str:
        pv = self.s.pedir("POST", self._p("operaciones"), cuerpo={"operaciones": operaciones, "motivo": motivo, "origen": origen or {}, "previsualizar": True},
                          ruta_nueva=True)
        res = pv.get("resumen") or {}
        lin = [f"Previsualización ({len(operaciones)} operaciones → {len(pv.get('decisiones') or [])} decisiones) · KB {pv.get('huella_antes')} → {pv.get('huella_despues')}",
               "Resultado: " + " · ".join(f"{k.replace('_', ' ')} {v}" for k, v in res.items() if v) if any(res.values()) else "Resultado: sin cambios"]
        for c_ in (pv.get("cambios") or [])[:80]:
            lin.append(f"  - {c_['texto']}")
        if (pv.get("total_cambios") or 0) > 80:
            lin.append(f"  … y {pv['total_cambios'] - 80} cambios más")
        if pv.get("aviso"):
            lin.append(pv["aviso"])
        return "\n".join(lin)

    def _aplicar_ops(self, operaciones, motivo, origen=None, confirmacion=None) -> dict:
        c = confirmacion or self._confirmar("Kortex · escribir en la KB", f"¿Escribir en la KB estas {len(operaciones)} operaciones?\n"
                                            f"Motivo: {_r(motivo, 300)}\n\n" + self._ops_txt(operaciones))
        r = self.s.pedir("POST", self._p("operaciones"), cuerpo={"operaciones": operaciones, "motivo": motivo, "origen": origen or {}, "previsualizar": False,
                                                                 "confirmacion": c}, crudo=True, ruta_nueva=True)
        self._est = None
        try:
            j = r.json()
        except ValueError:
            j = {}
        return {**j, "estado": r.status_code, "_confirmacion": c}

    @staticmethod
    def _texto_aplicado(r) -> str:
        hechas = r.get("hechas") or []
        out = [f"{'✓' if r.get('estado') == 201 else '⚠'} Lote {r.get('lote')} · {len(hechas)} decisiones guardadas · autor {r.get('autor') or '—'}"
               + (f" · KB ahora {r['huella']}" if r.get("huella") else "")]
        if r.get("error"):
            out.append(f"✗ {r['error']}")
        for h in hechas[:40]:
            out.append(f"  - {h['sk']} · {h['accion']} · {', '.join(h.get('objetos') or [])[:160]}")
        reglas = r.get("reglas") or []                                     # 24/11/2026: compartición (la guarda la ingesta)
        if reglas:
            out.append(f"Reglas de compartición: {sum(1 for x in reglas if x.get('ok'))} de {len(reglas)} guardadas en la ingesta")
            for x in reglas[:40]:
                out.append(f"  - {'✓' if x.get('ok') else '✗'} {x.get('texto') or ', '.join(x.get('objetos') or [])}"
                           + ("" if x.get("ok") else f" · {x.get('error')}: {_r(x.get('detalle'), 160)}"))
        out.append("Cada decisión se puede deshacer con deshacer(sk=…); el lote entero, deshaciendo sus decisiones (historial las agrupa por lote)."
                   + (" Una regla de compartición se quita con operar_kb QUITAR_NIVEL {ambito, id, motivo}." if reglas else ""))
        return "\n".join(out)

    _GENERICA = re.compile(r"^\W*(s[ií]|ok|okey|vale|de acuerdo|confirmo|confirmado|adelante|hecho|correcto|aprobado|el usuario (dice|ha dicho) que s[ií]"
                           r"|lo ha dicho el usuario|porque s[ií])\W*$", re.I)

    def operar(self, operaciones=None, motivo="", origen=None, confirmar=None, justificacion="") -> str:
        """27/11/2026 (v2): operar_kb es una operación ADMINISTRATIVA explícita: exige una justificación concreta (quién decide qué y con
        qué base; un «sí» genérico no vale) que queda en el motivo de cada decisión y en su origen, auditadas como siempre. No sustituye a
        la validación de las fichas: lo que responde un equipo va por importar_respuestas_ficha → previsualizar → aplicar."""
        if confirmar:
            datos = self._confirmado("operaciones", confirmar)
            r = self._aplicar_ops(datos["operaciones"], datos["motivo"], datos.get("origen"))
            return self._texto_aplicado(r) + self._nota_confirmacion(r.get("_confirmacion"))
        ops = [x for x in (operaciones or []) if isinstance(x, dict)]
        if not ops:
            raise ErrorKortex("Pasa la lista de operaciones (mira la descripción de operar_kb).")
        if len(str(motivo or "").strip()) < 3:
            raise ErrorKortex("Indica un motivo general (queda en el historial de cada decisión).")
        just = re.sub(r"\s+", " ", str(justificacion or "")).strip()
        if len(just) < 15 or self._GENERICA.match(just):
            raise ErrorKortex("Falta la justificación (justificacion=…): quién decide, qué y con qué base (p. ej. «Maitane, responsable de "
                              "SIGOR, por correo del 24/11: SIRR 4P es un módulo de SIRR»). Un «sí» genérico no vale: operar_kb no sustituye a "
                              "la validación de las fichas, que va por importar_respuestas_ficha.")
        motivo = FR.limpio(f"{str(motivo).strip()} · justificación: {just}", 500)
        origen = {**(origen or {}), "via": (origen or {}).get("via") or "operar_kb", "justificacion": just[:500]}
        pv = self._previsualizar_ops(ops, motivo, origen)
        return self._codigo("operaciones", {"operaciones": ops, "motivo": motivo, "origen": origen}, pv)

    def catalogo(self) -> str:
        c = self.s.pedir("GET", self._p("catalogo"), ruta_nueva=True)
        out = ["Tipos de relación (tipo_id):"]
        for t in c.get("tipos_relacion") or []:
            out.append(f"  - {t['id']} · {t.get('nombre')} · {_r(t.get('criterio'), 160)}")
        out.append("Tipos de entidad por familia (tipo_id; PROCESO_HPUM solo lo son los del Excel):")
        for f in c.get("familias_entidad") or []:
            out.append(f"  - {f['id']} ({f.get('nombre')}): " + ", ".join(t["id"] for t in f.get("tipos") or []))
        amp = c.get("ampliaciones") or []
        out.append(f"Ampliaciones por decisión: {len(amp)}" + ("".join(f"\n  - {x['clase']} {x['id']} · {x['etiqueta']}" + (f" · familia {x['familia']}" if x.get('familia') else "")
                                                                   + f" · {_r(x.get('descripcion'), 120)}" for x in amp)))
        est = (c.get("estados") or {}).get("estados") or []
        out.append("Estados: " + "; ".join(f"{e['id']} = {e.get('etiqueta')}" for e in est))
        D = self.servida()
        amb = [n for n in (D.get("grafo") or {}).get("nodos") or [] if n.get("clase") == "AMBITO"]
        out.append("Ámbitos (para ASIGNAR_AMBITO / CREAR_ENTIDAD): " + ", ".join(f"{n['id']} = {n.get('etiqueta')}" for n in amb))
        return "\n".join(out)

    def buscar_hpum(self, texto="", limite=20) -> str:
        D, q = self.servida(), norm(texto)
        hs = [n for n in (D.get("grafo") or {}).get("nodos") or [] if n.get("clase") == "HPUM"]
        hit = [n for n in hs if not q or q in norm(n.get("etiqueta")) or q in norm((n.get("propiedades") or {}).get("ruta"))]
        hit.sort(key=lambda n: (q not in norm(n.get("etiqueta")), str(n.get("nivel") or ""), len(str((n.get("propiedades") or {}).get("ruta") or ""))))
        out = [f"{len(hit)} procesos HPUM" + (f" con «{texto}»" if texto else "") + (f" (se muestran {limite})" if len(hit) > limite else "")]
        for n in hit[:limite]:
            out.append(f"- {n['id']} · {n.get('nivel') or ''} · {(n.get('propiedades') or {}).get('ruta') or n.get('etiqueta')}")
        return "\n".join(out)

    ACCIONES_FICHAS = ("listar", "preguntas", "entrega", "medicion", "sincronizar", "ronda")

    def fichas_revision(self, accion="listar", fichas=None, lote=None, estado=None, canal=None, constancia=None, equipos=None) -> str:
        """30/11/2026 (v2.1, F5): listar (lo de siempre) · preguntas (inventario del registro de preguntas: estado y entrega de cada ficha) ·
        entrega (registrar con constancia que unas fichas se entregaron, no se enviaron o se retiraron) · medicion · sincronizar (reintenta
        lo pendiente con la web de la KB) · ronda (previsualizar la ronda por equipo, sin emitir nada)."""
        a = norm(accion or "listar").replace(" ", "_")
        if a not in self.ACCIONES_FICHAS:
            raise ErrorKortex(f"accion no admitida: «{_r(accion, 40)}». Usa: {', '.join(self.ACCIONES_FICHAS)}.")
        if a == "preguntas":
            return self._fichas_preguntas()
        if a == "entrega":
            return self._fichas_entrega(fichas, lote, estado, canal, constancia)
        if a == "medicion":
            return self._fichas_medicion()
        if a == "sincronizar":
            s_ = self._sincronizar_fichas(ix=self._ix_fichas())
            return s_ or "Sincronización con la web de la KB: no había nada pendiente."
        if a == "ronda":
            return self.previsualizar_ronda_fichas(equipos=equipos)
        return self._fichas_listado()

    def _fichas_listado(self) -> str:
        reg = self._registro()
        fs, imps = reg.fichas(), reg.importaciones()
        out = [f"{len(fs)} fichas generadas en este puesto · {len(imps)} importaciones de respuestas"]
        lotes = {}
        for f in fs:
            lotes.setdefault(f["lote"], []).append(f)
        for lote in sorted(lotes, reverse=True)[:10]:
            xs = lotes[lote]
            its = [i for x in xs for i in FR.items_registro(x) if not i.get("equivalente_de")]
            ne = sum(1 for i in its if i["clase"] == "ENT")
            nr = sum(1 for i in its if i["clase"] == "REL")
            out.append(f"- Lote {lote} · {xs[0].get('seleccion_txt') or FR.MODOS.get(xs[0]['modo'], xs[0]['modo'])} · KB {xs[0]['huella']} · {len(xs)} fichas · "
                       f"{ne} entidades y {nr} relaciones a revisar"
                       + (f" · {sum(len(x.get('afirmaciones') or []) for x in xs)} afirmaciones" if any(x.get("afirmaciones") for x in xs) else "")
                       + f" · {Path(xs[0]['fichero']).parent}")
        for i in imps[-15:]:
            res = FR.resumen_importacion(i)
            out.append(f"- {i['importacion_id']} · {i['estado']} · ficha {i['ficha_id']} · revisor declarado {i['revisor_declarado'].get('nombre') or '—'} · "
                       f"entidades confirmadas {res['ENT']['CORRECTA']} · relaciones confirmadas {res['REL']['CORRECTA']}, "
                       f"rechazadas {res['REL']['INCORRECTA']}, sin revisar {res['REL']['SIN_REVISAR']}")
        pend = reg.sincronizacion().get("pendientes") or []                # 30/11/2026 (F5)
        out.append("Registro de preguntas, entregas y medición: fichas_revision(accion=\"preguntas\" | \"entrega\" | \"medicion\")"
                   + (f" · {len(pend)} envíos pendientes de sincronizar con la web de la KB (accion=\"sincronizar\")" if pend else ""))
        return "\n".join(out)

    def _fichas_preguntas(self) -> str:
        """Inventario del registro de preguntas: por ficha, su estado (el que ve la web de la KB) y el de sus preguntas, y la entrega (solo
        consta si se registró con constancia o volvieron respuestas)."""
        reg, ix = self._registro(), self._ix_fichas()
        regp = FR.preguntas_registro(reg, ix)
        est_f = FR.estados_fichas(reg, ix, regp)
        por = {}
        for q in regp["preguntas"]:
            por.setdefault(q["ficha_id"], []).append(q)
        vig = [q for q in regp["por_clave"].values() if q["estado"] in FR.BLOQUEAN]
        c = Counter(q["estado"] for q in regp["por_clave"].values())
        out = [f"Registro de preguntas de este puesto (derivado de {len(est_f)} fichas emitidas, las entregas registradas con constancia y las importaciones)",
               "Preguntas (la última de cada elemento): " + (" · ".join(f"{k} {c[k]}" for k in FR.ESTADOS_PREGUNTA if c.get(k)) or "ninguna"),
               f"Vigentes ya asignadas (no se repiten en fichas nuevas): {len(vig)} · entrega registrada {sum(1 for q in vig if q['entrega'] == 'CONSTA')} · "
               f"entrega DESCONOCIDA {sum(1 for q in vig if q['entrega'] != 'CONSTA')} (generar no es entregar)",
               f"Con evidencia nueva enlazada a la misma pregunta: {sum(1 for q in vig if q.get('evidencia_nueva'))} · con cambio material (se pueden volver a "
               f"preguntar): {sum(1 for q in regp['por_clave'].values() if q.get('cambio_material') and q['estado'] in FR.BLOQUEAN)}",
               "Fichas (las 30 más recientes):"]
        fichas = sorted((f for f in reg.fichas() if isinstance(f, dict) and f.get("ficha_id")), key=FR._orden_ficha, reverse=True)
        for f in fichas[:30]:
            qs = por.get(f["ficha_id"]) or []
            cq = Counter(q["estado"] for q in qs)
            al = FR.alcance_ficha(f)
            out.append(f"- {f['ficha_id']} · {f.get('generada', '')[:16]} · {al['tipo']}" + (f" {', '.join(al['equipos'])}" if al["equipos"] else "")
                       + f" · ficha {est_f.get(f['ficha_id'], {}).get('estado', '—')} · entrega "
                       + ("consta" if any(q["entrega"] == "CONSTA" for q in qs) else "DESCONOCIDA") + " · preguntas: "
                       + (", ".join(f"{k.lower()} {v}" for k, v in cq.items()) or "ninguna"))
        if len(fichas) > 30:
            out.append(f"… y {len(fichas) - 30} fichas más.")
        out.append("Registrar una entrega (con constancia que da la persona; sin diálogo): fichas_revision(accion=\"entrega\", fichas=[…] o lote=…, "
                   "estado=\"entregada\" | \"no_enviada\" | \"retirada\", canal=…, constancia=…).")
        return "\n".join(out)

    def _fichas_entrega(self, fichas=None, lote=None, estado=None, canal=None, constancia=None) -> str:
        """Entrega CON CONSTANCIA (o que no se envió / se retiró). Sin diálogo: la persona da la constancia en la conversación; sin ella no se
        registra (la entrega sigue DESCONOCIDA)."""
        reg = self._registro()
        ids = [str(x) for x in ([fichas] if isinstance(fichas, str) else fichas or [])]
        if lote:
            lt = str(lote).strip().removeprefix("fichas_")
            ids += [f["ficha_id"] for f in reg.fichas() if isinstance(f, dict) and f.get("lote") == lt]
        try:
            est, const, ids = FR.validar_entrega(reg, ids, estado, constancia)
        except FR.ErrorFicha as e:
            raise ErrorKortex(str(e)) from None
        # Registrar una entrega, que no se envió o una retirada es un apunte local con la constancia que da la persona en la conversación:
        # no abre diálogo (no cambia conocimiento ni decisiones). La constancia sigue siendo obligatoria (validar_entrega).
        c_ = CONF.ninguna("registro de entrega ordenado por la persona en la conversación, con su constancia")
        FR.registrar_entregas(reg, ids, est, canal, const, self.s.usuario() or "", c_)
        out = [f"Registrado: {FR._pl(len(ids), 'ficha', 'fichas')} · {FR.ESTADOS_ENTREGA[est]} · canal {_r(canal, 80) or '—'}."
               + (" Sus preguntas pendientes ya no bloquean las fichas nuevas (expiradas)." if est != "ENTREGADA" else "")]
        s_ = self._sincronizar_fichas(reg, self._ix_fichas())
        if s_:
            out.append(s_)
        return "\n".join(out)

    def _fichas_medicion(self) -> str:
        m = FR.medicion(self._registro(), self._ix_fichas())
        r, af, red = m["respuestas"], m["afirmaciones"], m["eliminadas_por_redundancia"]
        return "\n".join([
            f"Medición de las fichas de este puesto (KB {self.cid} versión {self._D[0]})",
            f"Puntos de revisión de la KB: {m['puntos_revision']['abiertos']} abiertos · {m['puntos_revision']['cerrados']} cerrados",
            f"Fichas: {m['fichas']} · preguntas emitidas {m['preguntas_emitidas']} sobre {m['hechos_unicos_preguntados']} hechos o identidades únicos "
            f"({m['preguntas_repetidas']} repetidas entre fichas)",
            "Preguntas eliminadas por redundancia al generar: " + (" · ".join(f"{k.replace('_', ' ')} {v}" for k, v in red.items() if v) or "ninguna"),
            f"Afirmaciones: {af['total']} · con respuesta propuesta por la IA («Revisado por la IA») {af['con_respuesta_propuesta_ia']} · requieren al equipo "
            f"{af['requieren_al_equipo']} (de ellas compartición {af['comparticion']} y correcciones de usuarios {af['correcciones_de_usuarios']})",
            f"Respuestas importadas: de personas verificadas (sesión o atestación) {r.get('humanas_verificadas', 0)} · declaradas sin verificar "
            f"{r.get('declaradas_sin_verificar', 0)} · propuestas de la IA cargadas en la ficha {r.get('propuestas_ia_cargadas', 0)} · correcciones aceptadas "
            f"y aplicadas {r.get('correcciones_aceptadas', 0)}",
            "Preguntas por estado: " + (" · ".join(f"{k} {v}" for k, v in m["preguntas_por_estado"].items()) or "ninguna")
            + " · entrega de las vigentes: " + (" · ".join(f"{k.lower()} {v}" for k, v in m["entrega"].items()) or "—"),
            m["aviso"]])

    # ================================================================== decisiones (escritura auditable)
    def historial_bruto(self) -> list:
        return self.s.pedir("GET", self._p("decisiones")).get("decisiones") or []

    def historial(self, limite=30, autor=None, accion=None) -> str:
        ds = [d for d in self.historial_bruto() if (not autor or norm(autor) in norm(d.get("autor"))) and (not accion or (d.get("accion") or "").upper() == accion.upper())]
        out = [f"{len(ds)} decisiones (de la más reciente a la más antigua)"]
        for d in ds[:limite]:
            b = d.get("bloque") or {}
            out.append(f"- {d.get('sk')} · {d.get('autor')} · {d.get('accion')} · {d.get('estado')} · {d.get('n_objetos')} obj. ({b.get('criterio')})"
                       + (f" · {_r(d.get('motivo'), 120)}" if d.get("motivo") else "") + (f" · {d['consolidacion_id']}" if d.get("consolidacion_id") else "")
                       + (f" · {d['lote']} op. {d.get('operacion')}" if d.get("lote") else ""))
        return "\n".join(out)

    def _cuerpo(self, accion, criterio, valor, parametros, motivo):
        accion = (accion or "").upper()
        if accion not in ACCIONES:
            raise ErrorKortex(f"Acción no admitida: {accion}. Las de la web: {', '.join(sorted(ACCIONES))}. "
                              "Para crear o corregir relaciones, crear entidades, enlazar con HPUM, asignar ámbitos o ampliar el catálogo: operar_kb.")
        if criterio not in CRITERIOS:
            raise ErrorKortex(f"Criterio no admitido: {criterio}. Valen: {', '.join(sorted(CRITERIOS))}.")
        if accion in CON_MOTIVO and len(str(motivo or "").strip()) < 3:
            raise ErrorKortex(f"{accion} necesita un motivo (al menos 3 caracteres): queda en el historial.")
        if criterio == "ids":
            valor = [str(x) for x in (valor if isinstance(valor, list) else [valor]) if str(x).strip()]
            if not valor:
                raise ErrorKortex("No hay ids.")
            if len(valor) > TOPE_BLOQUE:
                raise ErrorKortex(f"Como mucho {TOPE_BLOQUE} objetos por decisión.")
        return {"accion": accion, "bloque": {"criterio": criterio, "valor": valor}, "parametros": parametros or {}, "motivo": str(motivo or "").strip()}

    def _codigo(self, tipo, datos, resumen) -> str:
        ahora = self.reloj()
        for k in [k for k, v in self._pend.items() if v["caduca"] < ahora]:
            del self._pend[k]
        cod = f"{tipo[:3].upper()}-" + secrets.token_hex(3)
        self._pend[cod] = {"tipo": tipo, "datos": datos, "caduca": ahora + CADUCA_CODIGO,
                           "huella": hashlib.sha256(json.dumps(datos, sort_keys=True, ensure_ascii=False).encode()).hexdigest()}
        return resumen + f"\n\nNo se ha cambiado nada todavía. Para ejecutarlo, vuelve a llamar con confirmar=\"{cod}\" (caduca en 15 min)."

    def _confirmado(self, tipo, cod):
        p = self._pend.pop(str(cod), None)
        if not p or p["caduca"] < self.reloj():
            raise ErrorKortex("Ese código de confirmación no existe o ha caducado: vuelve a previsualizar.")
        if p["tipo"] != tipo:
            raise ErrorKortex(f"Ese código es de otra operación ({p['tipo']}).")
        return p["datos"]

    def decidir(self, accion, ids=None, parametros=None, motivo="", criterio="ids", valor=None, confirmar=None) -> str:
        """Una decisión de un solo objeto se guarda directamente; cualquier bloque (varios ids o criterio distinto de ids), en dos pasos."""
        if confirmar:
            cuerpo = self._confirmado("decision", confirmar)
            return self._guardar(cuerpo)
        cuerpo = self._cuerpo(accion, criterio, valor if criterio != "ids" else ids, parametros, motivo)
        if criterio == "ids" and len(cuerpo["bloque"]["valor"]) == 1:
            return self._guardar(cuerpo)
        pv = self.s.pedir("POST", self._p("previsualizar"), cuerpo=cuerpo)
        resumen = (f"Previsualización de {cuerpo['accion']} ({cuerpo['bloque']['criterio']}): {pv.get('total')} objetos, cambian {pv.get('cambian')}, "
                   f"ya estaban {pv.get('ya_estaban')} · por clase {compacto(pv.get('por_clase'), 200)}"
                   + (f" · destino {compacto(pv.get('destino'), 120)}" if pv.get("destino") else "")
                   + "\nMuestra: " + "; ".join(_r(m if isinstance(m, str) else (m.get("descripcion") or m.get("id") or m), 90) for m in (pv.get("muestra") or [])[:10]))
        if not pv.get("cambian"):
            return resumen + "\nNo cambiaría nada: no hace falta confirmar."
        return self._codigo("decision", cuerpo, resumen)

    def _guardar_dec(self, cuerpo) -> dict:
        b = cuerpo.get("bloque") or {}
        v = b.get("valor")
        objs = v if isinstance(v, list) else [v]
        try:
            nombres = ", ".join(self._nombre(x) if not str(x).startswith(("REL-", "HK-")) else self._rel_corta(x) for x in objs[:6])
        except Exception:  # noqa: BLE001
            nombres = ", ".join(map(str, objs[:6]))
        c = self._confirmar("Kortex · decisión en la KB", f"¿Guardar esta decisión en la KB?\n\n{cuerpo.get('accion')} ({b.get('criterio')}): {_r(nombres, 300)}"
                            + (f" y {len(objs) - 6} más" if len(objs) > 6 else "") + (f"\nParámetros: {compacto(cuerpo.get('parametros'), 200)}" if cuerpo.get("parametros") else "")
                            + (f"\nMotivo: {_r(cuerpo.get('motivo'), 300)}" if cuerpo.get("motivo") else ""))
        r = self.s.pedir("POST", self._p("decisiones"), cuerpo={**cuerpo, "confirmacion": c})
        self._est = None
        return {**(r.get("decision") or {}), "_confirmacion": c}

    def _guardar(self, cuerpo) -> str:
        d = self._guardar_dec(cuerpo)
        return (f"Guardada la decisión {d.get('sk')}: {d.get('accion')} sobre {d.get('n_objetos')} objetos, autor {d.get('autor')}."
                f" Se puede deshacer con deshacer(sk=\"{d.get('sk')}\")." + self._nota_confirmacion(d.get("_confirmacion")))

    def _escribir(self, ruta, cuerpo, titulo, texto, **k):
        """27/11/2026 (v2): cualquier otra escritura de administración: diálogo y `confirmacion` en el cuerpo."""
        c = self._confirmar(titulo, texto)
        return self.s.pedir("POST", ruta, cuerpo={**(cuerpo or {}), "confirmacion": c}, **k), c

    def deshacer(self, sk) -> str:
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT[\d:]+Z#dec_[0-9a-f]{12}", str(sk or "")):
            raise ErrorKortex("Pasa el «sk» de la decisión tal como sale en historial (fecha#dec_…).")
        _, c = self._escribir(self._p("decisiones/deshacer"), {"sk": sk}, "Kortex · deshacer una decisión", f"¿Deshacer la decisión {sk}?")
        self._est = None
        return f"Decisión {sk} deshecha (queda en el historial como DESHECHA)." + self._nota_confirmacion(c)

    def exportar_decisiones(self, formato="csv", carpeta=None) -> str:
        r = self.s.pedir("GET", self._p("exportar"), params={"formato": "json"} if formato == "json" else None, crudo=True)
        dest = Path(carpeta).expanduser() if carpeta else config.descargas()
        dest.mkdir(parents=True, exist_ok=True)
        f = dest / f"revision_{self.cid}.{ 'json' if formato == 'json' else 'csv'}"
        f.write_bytes(r.content)
        return f"Decisiones activas exportadas en {f}."

    # ================================================================== consolidación
    def consolidaciones(self) -> str:
        r = self.s.pedir("GET", self._p("consolidaciones"))
        out = [f"Abierta: {(r.get('abierta') or {}).get('consolidacion_id') or 'ninguna'}"]
        for c in r.get("consolidaciones") or []:
            out.append(f"- {c.get('consolidacion_id')} · {c.get('estado')} · {c.get('nombre')} · {c.get('autor')} · {str(c.get('creada_en') or c.get('en') or '')[:16]}"
                       + (f" · {compacto(c.get('progreso') or c.get('resumen'), 160)}" if c.get("progreso") or c.get("resumen") else ""))
        return "\n".join(out)

    def abrir_consolidacion(self, nombre, objetivo="") -> str:
        r, _c = self._escribir(self._p("consolidaciones"), {"nombre": nombre, "objetivo": objetivo}, "Kortex · abrir una consolidación",
                               f"¿Abrir la consolidación «{_r(nombre, 120)}»?" + (f"\nObjetivo: {_r(objetivo, 300)}" if objetivo else ""))
        c = r.get("consolidacion") or r
        return f"Abierta la consolidación {c.get('consolidacion_id')} «{c.get('nombre') or nombre}»."

    def consolidacion(self, cons_id) -> str:
        r = self.s.pedir("GET", self._p(f"consolidaciones/{cons_id}"))
        c = r.get("consolidacion") or {}
        out = [f"{c.get('consolidacion_id')} · {c.get('estado')} · {c.get('nombre')} — {_r(c.get('objetivo'), 200)}",
               f"Pendientes de decidir: {len(r.get('pendientes_ids') or [])}"]
        for d in (r.get("decisiones") or [])[:25]:
            out.append(f"- {d.get('sk')} · {d.get('accion')} · {d.get('estado')} · {d.get('n_objetos')} obj. · {_r(d.get('titulo') or d.get('motivo'), 120)}")
        return "\n".join(out)

    def cerrar_consolidacion(self, cons_id, nota="") -> str:
        _, c = self._escribir(self._p(f"consolidaciones/{cons_id}/cerrar"), {"nota": nota}, "Kortex · cerrar una consolidación",
                              f"¿Cerrar la consolidación {cons_id}?" + (f"\nNota: {_r(nota, 300)}" if nota else ""))
        return f"Consolidación {cons_id} cerrada." + self._nota_confirmacion(c)

    def _propuestas(self):
        return self.s.pedir("GET", self._p("consolidacion"))

    def propuestas(self, caso=None, limite=30) -> str:
        c = self._propuestas()
        ps = [p for p in c.get("propuestas") or [] if not caso or p.get("caso") == caso]
        casos = {}
        for p in c.get("propuestas") or []:
            casos[p.get("caso")] = casos.get(p.get("caso"), 0) + 1
        out = [f"{len(c.get('propuestas') or [])} propuestas de los agentes (KB {str(c.get('huella'))[:12]}) · por caso: {compacto(casos, 400)}"]
        for p in ps[:limite]:
            out.append(f"- {p['id']} · {p.get('caso')} · {p.get('accion')} · confianza {p.get('confianza')} · {len(p.get('objetos') or [])} obj."
                       + (" · informativa" if p.get("informativa") else "") + f" · {_r(p.get('titulo'), 140)}")
        if len(ps) > limite:
            out.append(f"… y {len(ps) - limite} más (filtra por caso)")
        return "\n".join(out)

    def explicar_propuesta(self, pid) -> str:
        p = next((x for x in self._propuestas().get("propuestas") or [] if x["id"] == pid), None)
        if not p:
            raise ErrorKortex(f"No hay ninguna propuesta «{pid}» en el análisis actual (las propuestas cambian con la KB).")
        out = [f"{p['id']} · {p.get('caso')} · agente {p.get('agente')} · confianza {p.get('confianza')}", f"Propuesta: {p.get('titulo')}",
               f"Acción: {p.get('accion')} · parámetros {compacto(p.get('parametros'), 300)}", f"Antes: {_r(p.get('antes'), 300)}", f"Después: {_r(p.get('despues'), 300)}"]
        out += [f"- Señal ({x.get('puntos'):+d}): {x.get('texto')}" if isinstance(x.get("puntos"), int) else f"- Señal: {x.get('texto')}" for x in p.get("senales") or []]
        out += [f"- «{_r(e.get('cita'), 220)}» — {e.get('documento')}" for e in (p.get("evidencias") or [])[:6]]
        objs = p.get("objetos") or []
        out.append(f"Objetos ({len(objs)}): " + ", ".join(objs[:20]) + (" …" if len(objs) > 20 else ""))
        if (p.get("tabla") or {}).get("seleccionable"):
            out.append("Se puede aplicar solo a una parte: aplicar_propuestas(..., seleccion={\"" + pid + "\": [objetos]}).")
        return "\n".join(out)

    def analizar(self) -> str:
        r = self.s.pedir("POST", self._p("consolidacion/analizar"), cuerpo={"confirmacion": CONF.ninguna("análisis de los agentes (no es una decisión)")})
        return f"Análisis hecho sobre la KB {str(r.get('huella'))[:12]}: {r.get('total')} propuestas · {compacto(r.get('por_caso'), 400)}"

    def aplicar_propuestas(self, ids, seleccion=None, confirmar=None) -> str:
        if confirmar:
            datos = self._confirmado("aplicar", confirmar)
            r, c = self._escribir(self._p("consolidacion/aplicar"), datos, "Kortex · aplicar propuestas de los agentes",
                                  f"¿Aplicar {len(datos.get('propuestas') or [])} propuestas de los agentes como decisiones en la KB?\n"
                                  + ", ".join(map(str, (datos.get("propuestas") or [])[:20])))
            self._est = None
            return (f"Aplicadas {r.get('hechas')} propuestas como decisiones" + (f"; omitidas {r.get('omitidas')}" if r.get("omitidas") else "")
                    + f". KB ahora {str(r.get('huella'))[:12]}." + self._nota_confirmacion(c))
        ids = [str(x) for x in ids or []][:500]
        idx = {p["id"]: p for p in self._propuestas().get("propuestas") or []}
        faltan = [i for i in ids if i not in idx]
        lineas = [f"- {i} · {idx[i].get('accion')} · {len((seleccion or {}).get(i) or idx[i].get('objetos') or [])} obj. · {_r(idx[i].get('titulo'), 120)}"
                  + (" · INFORMATIVA (no se aplica)" if idx[i].get("informativa") else "") for i in ids if i in idx]
        resumen = f"Se aplicarían {len(lineas)} propuestas en la consolidación abierta:\n" + "\n".join(lineas) + (f"\nNo existen: {', '.join(faltan)}" if faltan else "")
        return self._codigo("aplicar", {"propuestas": ids, "seleccion": seleccion or {}}, resumen)

    def descartar_propuestas(self, ids, motivo, confirmar=None) -> str:
        if confirmar:
            datos = self._confirmado("descartar", confirmar)
            r, c = self._escribir(self._p("consolidacion/descartar"), datos, "Kortex · descartar propuestas de los agentes",
                                  f"¿Descartar {len(datos.get('propuestas') or [])} propuestas?\nMotivo: {_r(datos.get('motivo'), 300)}")
            return f"Descartadas {r.get('hechas')} propuestas (quedan como decisiones DESCARTAR_PROPUESTA)." + self._nota_confirmacion(c)
        if len(str(motivo or "").strip()) < 3:
            raise ErrorKortex("Indica por qué se descartan (queda en el historial).")
        ids = [str(x) for x in ids or []][:500]
        return self._codigo("descartar", {"propuestas": ids, "motivo": motivo}, f"Se descartarían {len(ids)} propuestas: {', '.join(ids[:20])} · motivo «{motivo}»")

    # ================================================================== fuentes
    def fuentes(self) -> str:
        return compacto(self.s.pedir("GET", "fuentes"), 3000)

    def ingesta_pendiente(self, forzar=False) -> str:
        r = self.s.pedir("GET", "ingesta/pendiente", params={"forzar": "1"} if forzar else None)
        return compacto(r, 6000)

    def actualizar_desde_ingesta(self, forzar=False, confirmar=None) -> str:
        if confirmar:
            datos = self._confirmado("actualizar", confirmar)
            r, c = self._escribir("ingesta/actualizar", datos, "Kortex · reconstruir la KB", "¿Reconstruir la KB con lo analizado en la ingesta?"
                                  + (" (forzando)" if datos.get("forzar") else ""))
            self._est = None
            return "Actualización lanzada: " + compacto({k: v for k, v in r.items() if k != "fuentes"}, 1200) + self._nota_confirmacion(c)
        pend = self.s.pedir("GET", "ingesta/pendiente")
        return self._codigo("actualizar", {"forzar": bool(forzar)},
                            "Se reconstruiría la KB con lo analizado en la ingesta. Pendiente ahora: " + compacto(pend, 1500))

    def documentos_kb(self, quitar=None, incorporar=None, confirmar=None) -> str:
        if confirmar:
            datos = self._confirmado("documentos", confirmar)
            r, c = self._escribir("ingesta/documentos", datos, "Kortex · quitar o incorporar documentos en la KB",
                                  (f"¿QUITAR de la KB {len(datos.get('quitar') or [])} documentos? " + ", ".join(self._doc(x) for x in (datos.get("quitar") or [])[:10]) + "\n"
                                   if datos.get("quitar") else "")
                                  + (f"¿Incorporar {len(datos.get('incorporar') or [])}? " + ", ".join(self._doc(x) for x in (datos.get("incorporar") or [])[:10])
                                     if datos.get("incorporar") else ""))
            self._est = None
            return "Actualización dirigida lanzada: " + compacto({k: v for k, v in r.items() if k != "fuentes"}, 1200) + self._nota_confirmacion(c)
        quitar, incorporar = [str(x) for x in quitar or []], [str(x) for x in incorporar or []]
        if not quitar and not incorporar:
            raise ErrorKortex("Indica qué documentos quitar o incorporar (doc_id).")
        nombres = lambda xs: ", ".join(f"{self._doc(x)} ({x})" for x in xs[:20])  # noqa: E731
        return self._codigo("documentos", {"quitar": quitar, "incorporar": incorporar},
                            (f"Se QUITARÍAN de la KB {len(quitar)} documentos (y lo que solo sale de ellos): {nombres(quitar)}\n" if quitar else "")
                            + (f"Se incorporarían {len(incorporar)}: {nombres(incorporar)}" if incorporar else ""))

    def feedback(self, dias=7, tipo="todo", limite=100) -> str:
        r = self.s.pedir("GET", "feedback", params={"dias": int(dias or 7), "tipo": tipo or "todo", "limite": int(limite or 100)})
        res = r.get("resumen") or {}
        out = [f"Últimos {r.get('dias')} días · {res.get('preguntas', 0)} preguntas · {res.get('lagunas', 0)} lagunas · "
               f"{res.get('util', 0)} útiles · {res.get('no_util', 0)} no útiles · {res.get('correcciones', 0)} correcciones",
               "Por canal: " + ", ".join(f"{k}: {v}" for k, v in (res.get("por_canal") or {}).items())]
        if res.get("temas_mas_preguntados"):
            out.append("Temas más preguntados: " + ", ".join(f"{t} ({n})" for t, n in res["temas_mas_preguntados"]))
        out.append(f"\n## {tipo}")
        for x in r.get("elementos") or []:
            b = x.get("base") or {}
            marca = {"sin_respuesta": "LAGUNA (sin respuesta)", "sin_base": "LAGUNA (sin base)"}.get(x.get("laguna"), "")
            out.append(f"- [{x.get('id')}] {x.get('creado', '')[:16]} · {x.get('canal')} · {x.get('quien')} ({', '.join(x.get('equipos') or [])})"
                       + (f" · {marca}" if marca else "") + (f" · {x['valoracion']}" if x.get("valoracion") else "")
                       + (f" · corrección {x['estado']}" if x.get("estado") else ""))      # 24/11/2026: en_ficha / incorporada / descartada
            out.append(f"    P: {x.get('pregunta')}")
            if x.get("respuesta"):
                out.append(f"    R: {x['respuesta'][:400]}")
            out.append(f"    Base: {b.get('propias', 0)} fuentes propias · Kortex: {'sí' if b.get('kortex') else 'no'}"
                       + (f" · temas: {', '.join(b.get('temas') or [])}" if b.get("temas") else ""))
            for cor in x.get("correcciones") or []:
                out.append(f"    CORRECCIÓN ({cor.get('en', '')[:16]}): {cor.get('texto')}")
        if r.get("hay_mas"):
            out.append("Hay más: amplía limite o acota con tipo / dias.")
        return "\n".join(out)

    def reanalisis(self) -> str:
        return compacto(self.s.pedir("GET", "ingesta/reanalisis"), 5000)

    def reanalizar(self, documentos, confirmar=None) -> str:
        if confirmar:
            datos = self._confirmado("reanalizar", confirmar)
            r, c = self._escribir("ingesta/reanalisis", datos, "Kortex · reanalizar documentos (cuesta dinero)",
                                  f"¿Reanalizar {len(datos.get('documentos') or [])} documentos con el modelo? Cuesta dinero en Bedrock.\n"
                                  + ", ".join(self._doc(x) for x in (datos.get("documentos") or [])[:10]))
            return "Reanálisis pedido: " + compacto(r, 1500) + self._nota_confirmacion(c)
        docs = [str(x) for x in documentos or []]
        if not docs:
            raise ErrorKortex("Indica los documentos a reanalizar.")
        info = self.s.pedir("GET", "ingesta/reanalisis")
        return self._codigo("reanalizar", {"documentos": docs},
                            f"Se reanalizarían {len(docs)} documentos con el modelo (cuesta dinero en Bedrock). Estimación: "
                            f"{compacto(info.get('estimacion_unitaria'), 200)} por documento · extractor {info.get('extractor_actual')}")

    # ================================================================== asistente de la web (para comparar)
    def asistente_web(self, mensaje, historial=None, contexto=None) -> str:
        r = self.s.pedir("POST", self._p("asistente"), cuerpo={"mensaje": str(mensaje)[:2000], "historial": historial or [], "contexto": contexto or {}})
        out = []
        for b in r.get("bloques") or []:
            if b.get("texto"):
                out.append(str(b["texto"]))
            resto = {k: v for k, v in b.items() if k not in ("tipo", "texto")}
            if resto:
                out.append(compacto(resto, 1500))
        if r.get("herramientas"):
            out.append("Herramientas usadas: " + ", ".join(r["herramientas"]))
        if r.get("enlaces"):
            out.append("Enlaces: " + compacto(r["enlaces"], 600))
        return "\n".join(out) or compacto(r)
