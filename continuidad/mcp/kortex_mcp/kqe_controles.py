"""KQE v2 · controles de calibración en las fichas, lado MCP (01/12/2026, CONTRATO_KQE §13.8). Agente VERIFDOC.

`kqe_preparar_fichas` recibe del servidor (POST runs/{id}/fichas) los `controles`: objetos de bajo riesgo respaldados por la documentación que
van en la ficha como una afirmación más. Aquí se guarda, FUERA del HTML y del sello, en el registro local de fichas (cifrado con DPAPI,
`%USERPROFILE%\\.kortex\\fichas_revision\\<campaña>\\kqe_controles.json`), qué elemento de qué ficha es un control. Al importar las
respuestas (`importar_respuestas_ficha`), la respuesta de cada control se envía como una etiqueta individual a `POST kqe/calibracion`
(KQE#EVAL / CALIBRACION). Lo que no se pueda enviar queda pendiente en este puesto y se reintenta en la siguiente importación.

Fase 1 de la corrección autónoma (02/12/2026): el servidor trae además, como controles, las correcciones VIVAS de KQE sobre un hecho del equipo
(`correccion: {clase, ref: CORR-…}`). Su respuesta no va a `kqe/calibracion` sino a `POST kqe/correcciones/calibracion` ({clase, objeto_id, ref,
respuesta, via, ficha_id}): un «No» pone la clase en cuarentena y un «Sí» cuenta como etiqueta INDIVIDUAL de esa clase.

Sin textos: ids de control, de objeto y de ficha, versión y la respuesta."""
from __future__ import annotations

import re
from pathlib import Path

from . import almacen

FICHERO = "kqe_controles.json"
ID_CONTROL = re.compile(r"C-[0-9a-f]{16}")
ID_CORRECCION = re.compile(r"CORR-[0-9a-f]{16}")
CLASE_CORRECCION = re.compile(r"EXT_[A-Z_]{3,40}")
ESTADOS = ("PREPARADO", "EMITIDO", "RESPONDIDO", "ENVIADO")


def _ruta(registro) -> Path:
    return Path(registro.base) / FICHERO


def leer(registro) -> dict:
    x = almacen.leer_json(_ruta(registro), {})
    return x if isinstance(x, dict) else {}


def _guardar(registro, d: dict):
    almacen.escribir_json(_ruta(registro), d, indent=1)


def validos(controles) -> list:
    out = []
    for c in controles or []:
        if isinstance(c, dict) and ID_CONTROL.fullmatch(str(c.get("control_id") or "")) and c.get("objeto_id"):
            x = {"control_id": str(c["control_id"]), "objeto_id": str(c["objeto_id"]),
                 "version": c.get("version") if isinstance(c.get("version"), int) else None}
            k = c.get("correccion")
            if isinstance(k, dict) and ID_CORRECCION.fullmatch(str(k.get("ref") or "")) and CLASE_CORRECCION.fullmatch(str(k.get("clase") or "")):
                x["correccion"] = {"clase": str(k["clase"]), "ref": str(k["ref"])}
            out.append(x)
    return out


def registrar_emitidos(registro, controles, run_id: str, desde: str, ahora: str) -> int:
    """Tras generar la ficha: cada control, con las fichas generadas desde `desde` que lo contienen (por sus elementos del registro)."""
    from . import fichas_revision as FR
    d = leer(registro)
    fichas = [f for f in registro.fichas() if isinstance(f, dict) and str(f.get("generada") or "") >= str(desde or "")]
    n = 0
    for c in validos(controles):
        en = sorted({f["ficha_id"] for f in fichas for i in FR.items_registro(f) if i.get("objeto") == c["objeto_id"]})
        prev = d.get(c["control_id"]) or {}
        d[c["control_id"]] = {**prev, **c, "run_id": run_id, "fichas": sorted(set(prev.get("fichas") or []) | set(en)),
                              "estado": prev.get("estado") if prev.get("estado") in ("RESPONDIDO", "ENVIADO") else "EMITIDO", "emitido_en": ahora}
        n += 1
    _guardar(registro, d)
    return n


def _respuesta(imp: dict, c: dict) -> dict | None:
    """La respuesta del control en esta importación: el elemento (vigente u original) de la ficha en la que se emitió."""
    if c.get("fichas") and imp.get("ficha_id") not in c["fichas"]:
        return None
    for i in imp.get("items") or []:
        if c["objeto_id"] in (i.get("objeto"), i.get("objeto_original")):
            resp = "SIN_REVISAR" if i.get("estado") == "REVISAR" else str(i.get("respuesta") or "SIN_REVISAR")
            return {"control_id": c["control_id"], "objeto_id": c["objeto_id"], "version": c.get("version"), "respuesta": resp,
                    "via": i.get("via") or "individual", "ficha_id": imp.get("ficha_id"), "en": imp.get("importada_en"),
                    **({"correccion": c["correccion"]} if c.get("correccion") else {})}
    return None


def tras_importar(sesion, registro, imp: dict) -> str:
    """Envía a KQE las respuestas de los controles de esta importación (y las pendientes de antes). Devuelve una línea para el informe o ""."""
    d = leer(registro)
    if not d:
        return ""
    for cid, c in d.items():
        if c.get("estado") in ("EMITIDO", "PREPARADO"):
            r = _respuesta(imp, c)
            if r and r["respuesta"] not in ("SIN_REVISAR", ""):
                c.update(estado="RESPONDIDO", etiqueta=r)
    todas = [c["etiqueta"] for c in d.values() if c.get("estado") == "RESPONDIDO" and c.get("etiqueta")]
    if not todas:
        _guardar(registro, d)
        return ""
    pend = [x for x in todas if not x.get("correccion")]
    de_corr = [x for x in todas if x.get("correccion")]
    lineas = []
    if pend:
        try:
            res = sesion.pedir("POST", "kqe/calibracion", cuerpo={"etiquetas": pend[:500]}, ruta_nueva=True) or {}
        except Exception as e:                                         # noqa: BLE001 — se reintenta en la próxima importación
            lineas.append(f"Controles de calidad: {len(pend)} respuestas pendientes de enviar a KQE ({type(e).__name__}); se reintentan en la próxima importación.")
        else:
            for x in pend[:500]:
                d[x["control_id"]]["estado"] = "ENVIADO"
            alerta = f" · ALERTA: {res.get('alertas')} control(es) respondidos «No»; su tipo de dato queda en cuarentena" if res.get("alertas") else ""
            lineas.append(f"Controles de calidad (calibración KQE): {len(pend[:500])} respuestas enviadas · registradas {res.get('registradas', 0)} · aciertos "
                          f"{res.get('acierto', 0)} · fallos {res.get('fallo', 0)} · matizadas {res.get('matizado', 0)}{alerta}.")
    if de_corr:                                                         # fase 1: controles de correcciones automáticas → su propia ruta y su propia puerta
        cuerpo = [{"clase": x["correccion"]["clase"], "objeto_id": x["objeto_id"], "ref": x["correccion"]["ref"], "respuesta": x["respuesta"],
                   "via": x.get("via") or "individual", "ficha_id": x.get("ficha_id")} for x in de_corr[:500]]
        try:
            res = sesion.pedir("POST", "kqe/correcciones/calibracion", cuerpo={"etiquetas": cuerpo}, ruta_nueva=True) or {}
        except Exception as e:                                         # noqa: BLE001
            lineas.append(f"Controles de correcciones: {len(de_corr)} respuestas pendientes de enviar a KQE ({type(e).__name__}); se reintentan en la próxima importación.")
        else:
            for x in de_corr[:500]:
                d[x["control_id"]]["estado"] = "ENVIADO"
            cuar = res.get("cuarentenas") or []
            lineas.append(f"Controles de correcciones automáticas de KQE: {len(de_corr[:500])} respuestas enviadas · registradas {res.get('registradas', 0)} · aciertos "
                          f"{res.get('acierto', 0)} · fallos {res.get('fallo', 0)} · matizadas {res.get('matizado', 0)}"
                          + (f" · ALERTA: un «No» pone la clase en cuarentena y suspende su autorización (cuarentenas: {', '.join(cuar)})" if res.get("fallo") else "") + ".")
    _guardar(registro, d)
    return "\n".join(lineas)
