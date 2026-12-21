"""Ronda 5 (04/12/2026): capacidades de la KB (enriquecimiento incremental) sobre /api/capacidades… de la web de la KB.

Lecturas: catálogo, estado y cobertura de una capacidad, aportaciones de un documento. Escrituras (evaluar N0, enriquecer, activar o retirar
una capacidad, retirar, restaurar o purgar aportaciones): SIEMPRE en dos pasos con el circuito de siempre (kb.KB): la primera llamada
previsualiza en el servidor (nada escrito) y devuelve un código; la segunda, con confirmar=<código>, enseña el diálogo de Windows y solo con
el «Sí» de la persona se envía con su `confirmacion` (y la huella de la vista previa: si la KB cambió entre medias, el servidor lo rechaza).
Sin escritorio interactivo la escritura no se hace: el servidor exige una confirmación humana para estas operaciones."""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from .sesion import ErrorKortex


def _p(*partes) -> str:
    return "capacidades" + "".join("/" + quote(str(x), safe="@") for x in partes)


def _compacto(obj, n=3500) -> str:
    t = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)
    return t if len(t) <= n else t[: n - 40] + f"… (recortado; {len(t)} caracteres)"


class Capacidades:
    def __init__(self, kb):
        self.kb = kb                         # kb.KB: sesión, códigos de dos pasos y diálogo de confirmación

    def _pedir(self, metodo, ruta, cuerpo=None, params=None):
        return self.kb.s.pedir(metodo, ruta, cuerpo=cuerpo, params=params, ruta_nueva=True)

    # ------------------------------------------------------------------ lectura
    def estado(self, capacidad=None, equipo=None, documento=None) -> str:
        if not capacidad:
            r = self._pedir("GET", _p())
            lin = [f"Capacidades (generación {r.get('gen')}):"]
            for x in r.get("capacidades") or []:
                lin.append(f"- {x.get('cap_id')}@{x.get('version')} · {x.get('estado')} · {x.get('tipo') or '—'}"
                           + (f" · productor {x['productor']}" if x.get("productor") else ""))
            return "\n".join(lin)
        if documento:
            r = self._pedir("GET", _p(capacidad, "aportaciones"), params={"documento": documento})
            lin = [f"Aportaciones de {capacidad} en {documento}:"]
            lin += [f"- {a['clave']} · {a.get('estado')} · {'se sirve' if a.get('servida') else 'no se sirve'} · {a.get('alta_en') or ''}"
                    for a in r.get("aportaciones") or []] or ["(ninguna)"]
            return "\n".join(lin)
        r = self._pedir("GET", _p(capacidad), params={"equipo": equipo} if equipo else None)
        cob, aps = r.get("cobertura") or {}, r.get("aportaciones") or {}
        lin = [f"{r.get('cap')} · {(r.get('definicion') or {}).get('estado') or 'NO DEFINIDA'} · {r.get('documentos')} documentos"
               + (f" de {equipo}" if equipo else "") + f" (generación {r.get('gen')})",
               "Evaluación (CAPEVAL): " + " · ".join(f"{k} {v}" for k, v in cob.items() if k not in ("total", "evaluados")),
               f"Aportaciones: {_compacto(aps.get('por_estado'), 400)} · se sirven {aps.get('servidas', 0)}"
               + (f" · ACTIVAS sin servir {len(aps['no_servidas_activas'])} (reconciliar)" if aps.get("no_servidas_activas") else ""),
               r.get("aviso") or ""]
        return "\n".join(x for x in lin if x)

    # ------------------------------------------------------------------ escritura en dos pasos
    def _dos_pasos(self, tipo, ruta, cuerpo, titulo, texto_dialogo, confirmar):
        if confirmar:
            datos = self.kb._confirmado(tipo, confirmar)                                   # noqa: SLF001
            r, c = self.kb._escribir(datos["ruta"], {**datos["cuerpo"], "previsualizar": False}, titulo, datos["dialogo"])   # noqa: SLF001
            if not (isinstance(c, dict) and c.get("tipo") in ("dialogo_local", "atestacion_importador", "preautorizada_sesion")):
                raise ErrorKortex("Sin escritorio interactivo no se puede confirmar: el servidor exige el «Sí» de una persona.")
            return "Hecho: " + _compacto(r, 2500)
        prev = self._pedir("POST", ruta, cuerpo={**cuerpo, "previsualizar": True})
        cuerpo_f = {**cuerpo, **({"huella": prev["huella"]} if prev.get("huella") else {})}
        resumen = texto_dialogo(prev)
        return self.kb._codigo(tipo, {"ruta": ruta, "cuerpo": cuerpo_f, "dialogo": resumen}, "Vista previa (no se ha cambiado nada):\n" + resumen   # noqa: SLF001
                               + "\nDetalle: " + _compacto({k: v for k, v in prev.items() if k not in ("huella",)}, 3000))

    @staticmethod
    def _txt_cambios(prev) -> str:
        c = (prev.get("cambios") or {}).get("conteos") or {}
        ops = prev.get("operaciones") or []
        return (f"{len(ops)} operaciones ({', '.join(sorted({o.get('op', '') for o in ops}))}) sobre {len(prev.get('documentos') or {})} documentos. "
                f"Entidades nuevas {c.get('entidades_nuevas', 0)}, quitadas {c.get('entidades_quitadas', 0)}; relaciones nuevas "
                f"{c.get('relaciones_nuevas', 0)}, quitadas {c.get('relaciones_quitadas', 0)}; enriquecidas {c.get('enriquecidas', 0)}, "
                f"con menos evidencia {c.get('empobrecidas', 0)}. Con calidad KQE afectada: {(prev.get('kqe') or {}).get('con_calidad')}.")

    def evaluar(self, capacidad, documentos=None, equipo=None, confirmar=None) -> str:
        cuerpo = {"documentos": list(documentos or []), **({"equipo": equipo} if equipo else {})}
        return self._dos_pasos("cap_evaluar", _p(capacidad, "evaluar"), cuerpo, "Kortex · evaluar una capacidad (sin modelos)",
                               lambda p: f"¿Registrar la evaluación N0 de {capacidad} en {sum((p.get('estados') or {}).values())} documentos? "
                                         f"Resultado: {_compacto(p.get('estados'), 300)}", confirmar)

    def enriquecer(self, capacidad, motivo, documentos=None, equipo=None, aportaciones=None, fichero=None, confirmar=None) -> str:
        if fichero and not confirmar:
            aportaciones = json.loads(Path(fichero).expanduser().read_text(encoding="utf-8"))
            aportaciones = aportaciones if isinstance(aportaciones, list) else [aportaciones]
        if aportaciones and not documentos:
            documentos = sorted({str(a.get("doc_id")) for a in aportaciones if isinstance(a, dict)})
        cuerpo = {"documentos": list(documentos or []), **({"equipo": equipo} if equipo else {}), "motivo": str(motivo or ""),
                  **({"aportaciones": aportaciones} if aportaciones else {})}
        return self._dos_pasos("cap_enriquecer", _p(capacidad, "enriquecer"), cuerpo, "Kortex · enriquecer la KB con una capacidad",
                               lambda p: f"¿Enriquecer la KB con {capacidad}? " + self._txt_cambios(p), confirmar)

    def activar(self, capacidad, estado, motivo, confirmar=None) -> str:
        cuerpo = {"estado": str(estado or "").upper(), "motivo": str(motivo or "")}
        return self._dos_pasos("cap_estado", _p(capacidad, "estado"), cuerpo, "Kortex · estado de una capacidad",
                               lambda p: f"¿Poner {capacidad} en {cuerpo['estado']} (ahora {p.get('estado_actual')})? Afecta a "
                                         f"{p.get('aportaciones', 0)} aportaciones de {len(p.get('documentos') or [])} documentos.", confirmar)

    def aportaciones(self, accion, claves, motivo, confirmar=None) -> str:
        accion = str(accion or "").lower()
        if accion not in ("retirar", "restaurar", "purgar"):
            raise ErrorKortex("accion: retirar, restaurar o purgar")
        claves = [str(x) for x in claves or []]
        if not claves:
            raise ErrorKortex("Indica las claves de las aportaciones (capacidades_estado con documento te las da).")
        aviso = " La PURGA es un borrado definitivo (no se puede restaurar)." if accion == "purgar" else ""
        return self._dos_pasos(f"cap_{accion}", _p("aportaciones", accion), {"claves": claves, "motivo": str(motivo or "")},
                               f"Kortex · {accion} aportaciones de capacidad",
                               lambda p: f"¿{accion.capitalize()} {len(claves)} aportaciones?{aviso} " + self._txt_cambios(p), confirmar)
