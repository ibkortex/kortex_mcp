"""KQE v2 · DEFECTOS DE PLATAFORMA (§13.9) y actuaciones agrupadas (cierre, 01/12/2026): kqe_actuaciones_kortex(accion=listar|defecto|
previsualizar|autorizar|deshacer).

§13.9 (corrección del usuario, 01/12): el equipo Kortex no revisa afirmaciones, fusiones, alias ni relaciones una a una. accion="listar" da
los DEFECTOS DE PLATAFORMA agrupados por PATRÓN técnico (GET /api/kqe/defectos: recuento, ejemplos, enlace a los objetos y la mejora que lo
cierra) y, aparte, solo el recuento de los grupos de correcciones F5. accion="defecto" (defecto=DEF-…) da los ids de un defecto.

Agrupa por criterio y tipo de corrección las actuaciones que le tocan a Kortex (las dudas de responsable KORTEX, que el servidor lee, y las
correcciones del fichero local de F5 `kqe-f5-correcciones/1`, que se envían con sus ids y motivos breves) con POST
/api/kqe/dudas/actuaciones-kortex (kbweb/api/kqe_actuaciones.py, solo lectura). Las incompatibilidades salen del mismo catálogo que las
propuestas (kqe_propuestas).

Autorizar un grupo es UNA sola decisión humana: el lote de operar_kb con SUS operaciones compatibles, con la previsualización de la KB servida
antes/después, el código de dos pasos y el «Sí» del diálogo de Windows (la confirmación de siempre; sin escritorio se queda en propuesta).
Se deshace por lote (accion=deshacer, lote=…: un solo diálogo para todas sus decisiones). Este módulo no escribe nada por su cuenta.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .sesion import ErrorKortex

FUENTE_F5 = Path("build") / "kqe" / "f5" / "correcciones_propuestas_f5.json"
ESQUEMA_F5 = "kqe-f5-correcciones/1"
ACCIONES = ("listar", "defecto", "previsualizar", "autorizar", "deshacer")
RX_DEF = re.compile(r"DEF-[0-9a-f]{12}")
RX_COD = re.compile(r'confirmar="([A-Z]{3}-[0-9a-f]{6})"')
RX_LOTE = re.compile(r"lote_[0-9a-f]{12}")


def _r(t, n=160) -> str:
    t = re.sub(r"\s+", " ", str(t or "")).strip()
    return t if len(t) <= n else t[: n - 1] + "…"


class Actuaciones:
    def __init__(self, sesion, kb):
        self.s = sesion
        self._kb = kb                       # callable → KB (kb.py): operar (previsualizar + código + diálogo) y deshacer
        self._codigos: dict = {}            # código de operar_kb → grupo (solo los que dio esta herramienta)

    # ---------------------------------------------------------------- datos
    @staticmethod
    def leer_correcciones(fuente: str | None = None) -> tuple[list, str]:
        """Las correcciones del fichero local (solo ids, patrones y motivos). ([], aviso) si no está."""
        p = Path(fuente).expanduser() if fuente else FUENTE_F5
        if not p.is_file():
            return [], f"(sin fichero de correcciones en {p}: solo las dudas de Kortex)"
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except ValueError as e:
            raise ErrorKortex(f"El fichero de correcciones no es JSON válido: {p}") from e
        if not isinstance(d, dict) or d.get("esquema") != ESQUEMA_F5 or not isinstance(d.get("propuestas"), list):
            raise ErrorKortex(f"El fichero no es de correcciones F5 ({ESQUEMA_F5}): {p}")
        campos = ("objetivo", "origen", "patron", "propuesta", "requiere_operacion", "alternativa", "alias", "depende_de", "confirmar_candidato", "nota")
        return [{k: x.get(k) for k in campos if k in x} for x in d["propuestas"] if isinstance(x, dict)], f"{len(d['propuestas'])} correcciones de {p.name}"

    def _calcular(self, fuente=None, datos=None, grupo=None) -> tuple[dict, str]:
        cs, aviso = self.leer_correcciones(fuente)
        cuerpo = {"correcciones": cs, **({"datos": datos} if datos else {}), **({"grupo": grupo} if grupo else {})}
        return self.s.pedir("POST", "kqe/dudas/actuaciones-kortex", cuerpo=cuerpo, ruta_nueva=True), aviso

    # ---------------------------------------------------------------- acciones
    def ejecutar(self, accion="listar", grupo=None, fuente=None, datos=None, justificacion="", confirmar=None, lote=None, defecto=None) -> str:
        a = str(accion or "listar").strip().lower()
        if a not in ACCIONES:
            raise ErrorKortex(f"accion: {', '.join(ACCIONES)}")
        if a == "listar":
            return self.listar(fuente, datos)
        if a == "defecto":
            return self.defecto(defecto)
        if a == "previsualizar":
            return self.previsualizar(grupo, fuente, datos, justificacion)
        if a == "autorizar":
            return self.autorizar(confirmar)
        return self.deshacer(lote)

    def _defectos(self) -> dict:
        try:
            return self.s.pedir("GET", "kqe/defectos", ruta_nueva=True) or {}
        except ErrorKortex as e:
            if "404" in str(e) or "NO_EXISTE" in str(e):
                return {}                                           # servidor anterior a §13.9: sin defectos
            raise

    def listar(self, fuente=None, datos=None) -> str:
        """§13.9: los DEFECTOS DE PLATAFORMA por patrón (nunca dudas una a una) y, aparte, el recuento de los grupos de correcciones F5."""
        d = self._defectos()
        ds, rd = d.get("defectos") or [], d.get("resumen") or {}
        out = [f"Defectos de plataforma (equipo Kortex): {rd.get('patrones', len(ds))} patrones · bloquean {rd.get('dudas_bloqueadas', 0)} dudas · "
               f"afectan a {rd.get('dudas_afectadas', 0)} dudas · patrón de extracción recurrente desde {d.get('umbral_extraccion', '—')} casos"]
        for x in ds[:40]:
            out.append(f"- {x['defecto_id']} · {x['patron']} · {x.get('categoria')} · {x['n_dudas']} dudas, {x.get('n_objetos', 0)} objetos"
                       + (f" · BLOQUEA {x['bloqueadas']}" if x.get("bloqueadas") else "") + (f" · en KQE {x['en_kqe']}" if x.get("en_kqe") else "")
                       + f" · ej. {', '.join(x.get('ejemplos') or [])[:120]}")
            if x.get("por_clase"):
                out.append("    por predicado o tipo: " + ", ".join(f"{k} {v}" for k, v in list(x["por_clase"].items())[:8]))
            out.append(f"    mejora: {_r(x.get('mejora'), 160)} · objetos: kqe_dudas(defecto=\"{x['defecto_id']}\")")
        if len(ds) > 40:
            out.append(f"  … y {len(ds) - 40} patrones más")
        if not ds:
            out.append("Ningún defecto de plataforma abierto.")
        r, aviso = self._calcular(fuente, datos)
        rs = r.get("resumen") or {}
        if rs.get("de_correcciones") or r.get("grupos"):
            out.append(f"Correcciones F5 ({aviso}): {rs.get('de_correcciones', rs.get('actuaciones', 0))} en {rs.get('grupos', 0)} grupos por patrón · autorizables en "
                       f"conjunto {rs.get('autorizables', 0)} (un lote, una decisión). Son correcciones de KQE: se aplican por grupo, nunca una a una "
                       "(accion=\"previsualizar\", grupo=G-…).")
            for g in [g for g in r.get("grupos") or [] if g.get("autorizable")][:10]:
                out.append(f"  · {g['grupo']} · {g['criterio']} · {g['tipo']} · {g['n']} · compatibles {g['compatibles']} · AUTORIZABLE en conjunto")
        if rs.get("revision_parcial"):
            out.append(f"⚠ {rs['revision_parcial']} actuaciones cuelgan de propuestas con revisión PARCIAL de KQE: quedan fuera de los grupos autorizables "
                       "(no se autorizan como respaldadas; se confirman aparte).")
        out.append("Nada se ha aplicado. Un defecto se cierra mejorando el mecanismo (extracción, consolidación, CKP o calidad), no revisando sus "
                   "objetos. Las dudas afectadas son de KQE o quedan aplazadas con bloqueada_por.")
        return "\n".join(out)

    def defecto(self, defecto) -> str:
        did = str(defecto or "").strip()
        if not RX_DEF.fullmatch(did):
            raise ErrorKortex("defecto: el DEF-… que da accion=\"listar\".")
        x = self.s.pedir("GET", f"kqe/defectos/{did}", ruta_nueva=True) or {}
        out = [f"{x.get('defecto_id')} · {x.get('patron')} · {x.get('categoria')} · {x.get('n_dudas')} dudas · {x.get('n_objetos')} objetos"
               + (f" · bloquea {x.get('bloqueadas')}" if x.get("bloqueadas") else ""),
               f"Qué pasa: {_r(x.get('titulo'), 200)}", f"Mejora que lo cierra: {_r(x.get('mejora'), 200)}",
               "Por estado: " + ", ".join(f"{k} {v}" for k, v in (x.get("por_estado") or {}).items()),
               f"Objetos ({len(x.get('objetos') or [])}): " + ", ".join((x.get("objetos") or [])[:60])
               + (" …" if len(x.get("objetos") or []) > 60 else "")]
        return "\n".join(out)

    def previsualizar(self, grupo, fuente=None, datos=None, justificacion="") -> str:
        if not grupo or not re.fullmatch(r"G-[0-9a-f]{10}", str(grupo)):
            raise ErrorKortex("grupo: el G-… que da accion=\"listar\".")
        r, _ = self._calcular(fuente, datos, grupo)
        g = (r.get("grupos") or [None])[0]
        if not g or not g.get("autorizable"):
            raise ErrorKortex(f"El grupo {grupo} no tiene actuaciones compatibles que autorizar en conjunto (míralo con accion=\"listar\").")
        ops = g["operaciones"]
        motivo = f"KQE · actuaciones de Kortex · {g['criterio']} · {g['tipo']} ({len(ops)} operaciones compatibles, grupo {g['grupo']})"
        texto = self._kb().operar(ops, motivo, {"via": "kqe_actuaciones_kortex", "grupo": g["grupo"]}, None, justificacion)
        m = RX_COD.search(texto)
        if m:
            self._codigos[m.group(1)] = g["grupo"]
        excl = [x for x in g.get("actuaciones") or [] if not x.get("compatible")]
        parc = [x for x in excl if x.get("revision_parcial")]
        aviso_parcial = ("" if not parc else f" Hay {len(parc)} excluidas por REVISIÓN PARCIAL de KQE (" + ", ".join(
            f"{x.get('objetivo')}: {(x.get('revision_parcial') or {}).get('texto') or 'revisión parcial'}" for x in parc[:5])
            + "): no se autorizan como respaldadas; se confirman aparte.")
        return (f"Grupo {g['grupo']} · {g['criterio']} · {g['tipo']}: se autorizarían JUNTAS {len(ops)} operaciones compatibles "
                f"(una sola decisión humana, un lote reversible por lote); quedan fuera {len(excl)} actuaciones (conflicto, dependencia o falta "
                f"un dato).{aviso_parcial}\n" + texto.replace("vuelve a llamar con confirmar=", "llama a kqe_actuaciones_kortex(accion=\"autorizar\", confirmar=")
                .replace("(caduca en 15 min).", "(caduca en 15 min) [o con operar_kb(confirmar=…)]."))

    def autorizar(self, confirmar) -> str:
        cod = str(confirmar or "").strip()
        if cod not in self._codigos:
            raise ErrorKortex("confirmar: el código que dio accion=\"previsualizar\" de esta herramienta (vuelve a previsualizar).")
        grupo = self._codigos.pop(cod)
        return f"Grupo {grupo}: " + self._kb().operar(None, "", None, cod)

    def deshacer(self, lote) -> str:
        """Deshace TODAS las decisiones ACTIVAS de un lote con un solo «Sí» del diálogo."""
        lote = str(lote or "").strip()
        if not RX_LOTE.fullmatch(lote):
            raise ErrorKortex("lote: el lote_… que dio la autorización (sale también en historial).")
        kb = self._kb()
        ds = [d for d in kb.historial_bruto() if d.get("lote") == lote and d.get("estado") == "ACTIVA"]
        if not ds:
            return f"El lote {lote} no tiene decisiones activas que deshacer."
        c = kb._confirmar("Kortex · deshacer un lote", f"¿Deshacer las {len(ds)} decisiones del lote {lote}?")      # noqa: SLF001
        hechas, fallos = [], []
        for d in sorted(ds, key=lambda x: str(x.get("sk")), reverse=True):
            try:
                kb.s.pedir("POST", kb._p("decisiones/deshacer"), cuerpo={"sk": d["sk"], "confirmacion": c})   # noqa: SLF001
                hechas.append(d["sk"])
            except ErrorKortex as e:
                fallos.append(f"{d['sk']}: {_r(e, 120)}")
        kb._est = None                                                                                       # noqa: SLF001
        return (f"Lote {lote}: {len(hechas)} de {len(ds)} decisiones deshechas (quedan en el historial como DESHECHAS)."
                + ("".join(f"\n  ✗ {x}" for x in fallos)) + kb._nota_confirmacion(c))                                      # noqa: SLF001
