"""Administración funcional por MCP (ciclo admin-mcp): dos herramientas agrupadas con parámetro `accion`, APAGADAS por defecto, sobre
las rutas REALES del servicio oficial y con el token de la persona. Ninguna crea lógica de negocio ni una segunda API: el servidor
decide siempre (grupo Cognito, grants por ámbito, segregación de funciones, auditoría, huellas) y este cliente solo las llama.

  ontologia_admin   estado | historial | aprobar | rechazar | publicar | activar | revertir_activacion       (MCP_ADMIN_ONTOLOGIA)
                    GET  /kb/v1/ontologia/activos · historial
                    POST /kb/v1/ontologia/propuestas/{PRS}/aprobar|rechazar|publicar          (aprobar/rechazar: grupo kb-ontologia y
                                                                  persona distinta del autor; publicar: grupo admin)
                    POST /kb/v1/ontologia/activacion · activacion/revertir                    (grupo admin; en PROD con SEE=1 exige además
                                                                  un plan de impacto autorizado: si no lo hay, el servidor responde 409)
  cargas            crear | subir | cerrar | cancelar | descartar | reintentar | reintentar_documento   (MCP_ADMIN_DOCUMENTOS)
                    POST /knowledge/v1/cargas[/{c}/ficheros[/{f}/confirmar|descartar] | /{c}/cerrar|cancelar|reintentar]
                    POST /knowledge/v1/documentos/{d}/reintentar                              (rol contribuidor en el ámbito)

Reglas (las mismas del Ontology Manager por MCP):
- toda escritura va en DOS PASOS: sin `confirmar` solo se previsualiza (y no se escribe nada); con el código de la previsualización
  se ejecuta esa petición exacta. El código solo vale para esos datos y ese día;
- el servidor no sabe si quien confirma es una persona: la previsualización la lee la persona y es ella quien autoriza (instrucciones
  de la herramienta). Nada de confirmar sin enseñarle antes lo que se va a hacer;
- publicar NO activa; activar NO lanza reanálisis (lo dice el servidor); cerrar o reintentar una carga SÍ envía documentos al
  procesamiento con modelo (coste): se enseña la estimación antes y se exige confirmación aparte;
- toda escritura lleva Idempotency-Key.

Este fichero es IDÉNTICO en el cliente oficial (mcps/kortex_mcp/conocimiento/administracion.py) y en la línea instalada
(continuidad/mcp/kortex_mcp/oficial/administracion.py): solo usa la biblioteca estándar y mcp.types. Una prueba lo comprueba."""
from __future__ import annotations

import hashlib
import os
import re
import urllib.request
from pathlib import Path
from typing import Literal

from mcp.types import ToolAnnotations

from . import ontologia

HERRAMIENTAS = ("ontologia_admin", "cargas")
GRUPO = {"ontologia_admin": "MCP_ADMIN_ONTOLOGIA", "cargas": "MCP_ADMIN_DOCUMENTOS"}
INTERRUPTORES = ("MCP_ADMIN_ONTOLOGIA", "MCP_ADMIN_DOCUMENTOS")
VERDADEROS = ("1", "true", "yes", "si", "sí", "on")
PREFIJO = ontologia.PREFIJO
MAX_SUBIDA = 50 * 1024 * 1024               # bytes por fichero desde el MCP (el servidor admite hasta 200 MB; para más, la web)
MAX_FICHEROS_SUBIDA = 25                    # ficheros por llamada
COSTE_DOC_USD = (0.05, 0.15)                # orientativo por documento (ingesta con modelo; medido en el E2E de PROD del 31/12/2026)
ACTIVOS = ("ontologia", "semantica", "activacion")

AccionOntologiaAdmin = Literal["estado", "historial", "aprobar", "rechazar", "publicar", "activar", "revertir_activacion"]
AccionCargas = Literal["crear", "subir", "cerrar", "cancelar", "descartar", "reintentar", "reintentar_documento"]

PATRONES = {
    "carga": re.compile(r"^CG-[0-9a-f]{16}$"),
    "fichero": re.compile(r"^FI-[0-9a-f]{16}$"),
    "documento": re.compile(r"^[A-Za-z0-9_.-]{4,80}$"),
    "version": re.compile(r"^[A-Za-z0-9_.+-]{1,80}$"),
}

INSTRUCCIONES = (
    "\nAdministración funcional ACTIVADA en este equipo: sustituye a lo anterior de «publicar y activar no se hacen por MCP» para quien "
    "tenga permisos; el servidor sigue decidiendo. Herramientas ontologia_admin y cargas: aprobar/rechazar/publicar/activar/revertir versiones conceptuales y gestionar "
    "cargas de documentos. Todas las escrituras van en dos pasos: enseña a la persona la previsualización y llama con "
    "confirmar=<código> solo si dice que sí. El servidor decide los permisos y la segregación (quien redacta una propuesta no la "
    "aprueba; publicar y activar exigen administración). Publicar no activa; activar no lanza reanálisis; cerrar una carga sí envía "
    "documentos al procesamiento con modelo (coste). No hagas nada de esto por iniciativa propia.")


def interruptor_activo(nombre: str, extra=(), entorno=None) -> bool:
    env = os.environ if entorno is None else entorno
    if str(env.get("KORTEX_FEATURE_" + nombre, "")).strip().lower() in VERDADEROS:
        return True
    return nombre in set(extra or ())


def _sin_vacios(d: dict) -> dict:
    return {k: v for k, v in d.items() if v not in (None, "", [], {})}


def _subir_url(url: str, cabeceras: dict, datos: bytes) -> None:
    """PUT a un enlace PREFIRMADO (sin el token de la persona: el enlace autoriza ese único objeto). Solo https."""
    if not str(url).startswith("https://"):
        raise ValueError("enlace de subida no https")
    req = urllib.request.Request(url, data=datos, method="PUT",
                                 headers={k: v for k, v in (cabeceras or {}).items() if k.lower() != "content-length"})
    with urllib.request.urlopen(req, timeout=300) as r:                  # noqa: S310 — esquema comprobado arriba
        if r.status >= 300:
            raise ValueError(f"la subida respondió {r.status}")


class _Adm(ontologia._Om):
    """Lo común de `ontologia._Om` (claves de idempotencia, códigos de confirmación y salida acotada) con peticiones al Ontology Manager
    (`/ontologia/…`) y a `/knowledge/v1`."""

    def id(self, nombre: str, valor, obligatorio: bool = True) -> str | None:
        if valor in (None, ""):
            if obligatorio:
                raise self.Error(f"Falta «{nombre}».")
            return None
        t = str(valor).strip()
        if not PATRONES[nombre].fullmatch(t):
            raise self.Error(f"«{nombre}» no tiene un formato válido.")
        return t

    def kpost(self, ruta: str, cuerpo: dict | None = None) -> dict:
        cuerpo = {} if cuerpo is None else cuerpo
        return self.cli.kb("POST", ruta, cuerpo=cuerpo, idempotencia=self.clave(ruta, cuerpo))

    def kget(self, ruta: str, params: dict | None = None) -> dict:
        return self.cli.kb("GET", ruta, params=params)

    def ficha(self, propuesta: str) -> dict:
        r = self.get(f"{PREFIJO}/propuestas/{propuesta}")
        f = r.get("datos") if isinstance(r.get("datos"), dict) else r
        return f if isinstance(f, dict) else {}

    def versiones_activas(self) -> dict:
        """Versiones vigentes del entorno (puntero activo si existe; si no, las del paquete)."""
        a = self.get(f"{PREFIJO}/activos")
        ent = ((a.get("activa") or {}).get("entorno")) or {}
        if ent.get("estado") == "ACTIVA" and isinstance(ent.get("versiones"), dict):
            return dict(ent["versiones"])
        paquete = a.get("paquete") or {}
        return {k: (v or {}).get("version") for k, v in paquete.items() if isinstance(v, dict)}


def registrar(srv, herramienta, cliente, carpeta, error, activa=None) -> None:
    """Añade a `srv` las herramientas de administración cuyo interruptor está activo (mismo contrato que `kb.registrar`)."""
    activa = activa or interruptor_activo
    om = _Adm(cliente, carpeta, error)
    deco = herramienta(ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=True))

    # ================================================================== ontologia_admin
    if activa(GRUPO["ontologia_admin"]):
        @deco
        def ontologia_admin(accion: AccionOntologiaAdmin, propuesta: str | None = None, comentario: str | None = None,
                            versiones: dict | None = None, alcance: str | None = None, ambito: str | None = None,
                            motivo: str | None = None, perfil: str | None = None, objeto: str | None = None,
                            limite: int | None = None, confirmar: str | None = None) -> str:
            """Ciclo de vida de versiones conceptuales: aprobar o rechazar una propuesta de versión, publicarla, activarla y revertir
            la activación. Cada escritura va en DOS PASOS (previsualización → confirmar=<código>) y la decide el servidor con tu
            token: aprobar/rechazar exigen el grupo de mantenimiento conceptual y ser una persona distinta del autor; publicar,
            activar y revertir exigen administración. Publicar NO activa. Activar NO lanza reanálisis. En PROD, activar exige además
            un plan de impacto autorizado de SEE: si no existe, el servidor lo rechaza y no se cambia nada.

            Args:
                accion: estado (versiones activas, vigentes y capacidades de tu usuario) · historial (transiciones y activaciones) ·
                    aprobar / rechazar (propuesta PRS-…, comentario) · publicar (propuesta PRS-… ya APROBADA) · activar (versiones,
                    alcance, motivo) · revertir_activacion (alcance, motivo).
                propuesta: PRS-… (aprobar, rechazar, publicar).
                comentario: aprobar/rechazar, razón de la decisión (obligatorio al rechazar).
                versiones: activar, {"ontologia": "2.3.0", "semantica": "1.2.0"} (solo los activos que cambian).
                alcance: activar y revertir_activacion, «entorno» o «ambito».
                ambito: «contrato:equipo»; obligatorio con alcance=ambito (y para calcular el impacto sobre la KB de ese ámbito).
                motivo: activar y revertir_activacion, por qué (queda en el histórico).
                perfil: activar, perfil de activación (opcional; si no, el vigente o el de la política).
                objeto: historial, filtra por id de objeto (PRS-…, PUB-…).
                limite: historial, 1–200.
                confirmar: código de la previsualización, cuando la persona confirma.
            """
            if accion == "estado":
                return om.salida("Versiones conceptuales (vigentes, activas y capacidades de tu usuario):", om.get(f"{PREFIJO}/activos"))
            if accion == "historial":
                params = _sin_vacios({"objeto": om.texto("objeto", objeto, 80),
                                      "limite": om.entero("limite", limite, 1, 200, ontologia.LIMITE_DEFECTO)})
                return om.salida("Historial de transiciones y activaciones:", om.get(f"{PREFIJO}/historial", params))
            if accion in ("aprobar", "rechazar", "publicar"):
                return _decision(om, accion, propuesta, comentario, confirmar)
            if accion == "activar":
                return _activar(om, versiones, alcance, ambito, motivo, perfil, confirmar)
            if accion == "revertir_activacion":
                return _revertir(om, alcance, ambito, motivo, confirmar)
            raise om.Error(f"Acción desconocida: {accion}.")

    # ================================================================== cargas
    if activa(GRUPO["cargas"]):
        @deco
        def cargas(accion: AccionCargas, ambito: str | None = None, tipo: str | None = None, ficheros_previstos: int | None = None,
                   descripcion: str | None = None, carga: str | None = None, fichero: str | None = None,
                   documento: str | None = None, rutas: list[str] | None = None, carpeta_destino: str | None = None,
                   confirmar: str | None = None) -> str:
            """Gestión de cargas de documentos con tu rol de contribuidor (o superior) en el ámbito: crear una carga, subir ficheros
            locales, cerrarla (admite los documentos al procesamiento CON MODELO: coste), cancelarla y reintentar documentos
            fallidos. Cada escritura va en DOS PASOS. Para ver el estado usa `estado_cargas` y `estado_documentos`.

            Args:
                accion: crear (ambito, tipo, ficheros_previstos) · subir (carga, rutas) · cerrar (carga; envía al procesamiento) ·
                    cancelar (carga ABIERTA) · descartar (carga, fichero: retira un fichero no subido o rechazado) · reintentar
                    (carga: reintenta sus documentos FALLIDO recuperables) · reintentar_documento (documento FALLIDO).
                ambito: crear, «contrato:equipo».
                tipo: crear, INDIVIDUAL o MASIVA.
                ficheros_previstos: crear, nº de ficheros que tendrá la carga.
                descripcion: crear, texto libre (≤ 300).
                carga: CG-….
                fichero: FI-… (descartar).
                documento: id del documento (reintentar_documento).
                rutas: subir, rutas locales de los ficheros (hasta 25; ≤ 50 MB cada uno; sin comprimidos: el servidor los rechaza).
                carpeta_destino: subir, carpeta lógica dentro del ámbito (opcional).
                confirmar: código de la previsualización, cuando la persona confirma.
            """
            return _cargas(om, accion, ambito, tipo, ficheros_previstos, descripcion, carga, fichero, documento, rutas,
                           carpeta_destino, confirmar)


# ---------------------------------------------------------------------------------------------------------- ontología
def _decision(om: _Adm, accion: str, propuesta, comentario, confirmar) -> str:
    pid = om.v("propuesta_version", propuesta)
    ficha = om.ficha(pid)
    pr = ficha.get("propuesta") if isinstance(ficha.get("propuesta"), dict) else {}
    est = (ficha.get("estado") or {}).get("estado") if isinstance(ficha.get("estado"), dict) else None
    resumen = _sin_vacios({"propuesta": pid, "activo": pr.get("activo"), "titulo": pr.get("titulo"), "estado": est or pr.get("estado"),
                           "autor": (pr.get("autor") or {}).get("identidad") if isinstance(pr.get("autor"), dict) else None,
                           "autor_es_la_persona": ficha.get("autor_es_la_persona"),
                           "grupos_que_puedes_cubrir": ficha.get("grupos_que_puede_cubrir")})
    if accion == "publicar":
        ruta, cuerpo = f"{PREFIJO}/propuestas/{pid}/publicar", {}
        aviso = ("Publicar genera una versión NUEVA e inmutable y re-valida las aprobaciones; NO la activa (la activación es otra "
                 "acción) y no lanza reanálisis. Exige que la propuesta esté APROBADA y administración.")
    else:
        texto = om.texto("comentario", comentario, 1000, obligatorio=(accion == "rechazar"))
        vistos = ficha.get("objetos_para_aprobar")
        if not isinstance(vistos, list) or not vistos:
            raise om.Error("La propuesta no tiene objetos que ver todavía (¿está validada?): valídala antes con publicacion(preparar).")
        ruta, cuerpo = f"{PREFIJO}/propuestas/{pid}/{accion}", {"objetos_vistos": vistos, "comentario": texto or ""}
        if accion == "aprobar":
            if not ficha.get("huella_version_candidata"):
                val = ficha.get("validacion") if isinstance(ficha.get("validacion"), dict) else {}
                motivo = "; ".join(f"{e.get('codigo')}: {e.get('detalle')}" for e in (val.get("errores") or []) if isinstance(e, dict))
                raise om.Error(f"La propuesta {pid} (estado {est or 'desconocido'}) no tiene versión candidata, así que no se puede aprobar."
                               + (f" La validación dice: {motivo}." if motivo else "")
                               + " Corrige el borrador y vuelve a prepararlo (publicacion preparar).")
            cuerpo["huella_version_aprobada"] = ficha["huella_version_candidata"]
        aviso = ("Es una decisión humana con huellas de lo visto; el servidor impide que decida el autor y que una persona cubra "
                 "dos grupos. Una aprobación no publica ni activa nada.")
        resumen["objetos_que_se_declaran_vistos"] = [{k: o.get(k) for k in ("tipo", "id")} for o in vistos[:20] if isinstance(o, dict)]
        resumen["validacion"] = (ficha.get("validacion") or {}).get("valida") if isinstance(ficha.get("validacion"), dict) else None
        if isinstance(ficha.get("impacto"), dict):
            resumen["impacto_resumen"] = {k: ficha["impacto"].get(k) for k in ("nivel", "conceptos", "motores", "documentos") if k in ficha["impacto"]}
    if not om.confirmado(confirmar, ruta, cuerpo):
        return om.salida(f"Previsualización (no se ha cambiado nada): {accion} la propuesta {pid}.", resumen,
                         nota=f"{aviso}\nSi la persona lo confirma: confirmar=\"{om.codigo(ruta, cuerpo)}\".")
    r = om.post(ruta, cuerpo)
    extra = "Publicada. NO está activa: activarla es otra acción." if accion == "publicar" else None
    return om.salida(f"Hecho: {accion} {pid}.", r, nota=extra)


def _alcance(om: _Adm, alcance, ambito) -> tuple[str, str | None]:
    a = om.uno_de("alcance", alcance, ("entorno", "ambito"), True)
    amb = om.v("ambito", ambito, a == "ambito")
    if a == "entorno" and amb:
        raise om.Error("alcance «entorno» no admite «ambito».")
    return a, amb


def _activar(om: _Adm, versiones, alcance, ambito, motivo, perfil, confirmar) -> str:
    a, amb = _alcance(om, alcance, ambito)
    if not isinstance(versiones, dict) or not versiones or set(versiones) - set(ACTIVOS):
        raise om.Error("«versiones» = {activo: versión} con activo ∈ ontologia, semantica, activacion.")
    vers = {k: om.v("version", v) for k, v in versiones.items()}
    mot = om.texto("motivo", motivo, 500, obligatorio=True)
    cuerpo = _sin_vacios({"alcance": a, "ambito": amb, "versiones": vers, "motivo": mot,
                          "perfil": om.texto("perfil", perfil, 80)})
    ruta = f"{PREFIJO}/activacion"
    if not om.confirmado(confirmar, ruta, cuerpo):
        actual = om.versiones_activas()
        impacto = None
        if amb:
            ref = ",".join(f"{k}:{v}" for k, v in actual.items() if v)
            cand = ",".join(f"{k}:{v}" for k, v in vers.items())
            try:
                impacto = om.get(f"{PREFIJO}/impacto", {"ambito": amb, "ref": ref, "cand": cand})
            except om.Error as e:
                impacto = {"no_disponible": str(e)[:300]}
        datos = _sin_vacios({"alcance": a, "ambito": amb, "versiones_actuales": actual, "versiones_a_activar": vers, "motivo": mot,
                             "impacto": impacto})
        return om.salida("Previsualización (no se ha cambiado nada): ACTIVAR versiones conceptuales.", datos,
                         nota=("La activación cambia el puntero que usarán los siguientes trabajos del ámbito; NO lanza reanálisis "
                               "(lo confirma el servidor) y se puede revertir con revertir_activacion. En PROD el servidor exige un plan "
                               "de impacto autorizado de SEE; si no existe, responde 409 y no se cambia nada. "
                               + ("" if amb else "Sin ámbito no se ha calculado impacto sobre la KB: indica «ambito» para verlo. ")
                               + f"Si la persona lo confirma: confirmar=\"{om.codigo(ruta, cuerpo)}\"."))
    return om.salida("Activación registrada:", om.post(ruta, cuerpo))


def _revertir(om: _Adm, alcance, ambito, motivo, confirmar) -> str:
    a, amb = _alcance(om, alcance, ambito)
    mot = om.texto("motivo", motivo, 500, obligatorio=True)
    cuerpo = _sin_vacios({"alcance": a, "ambito": amb, "motivo": mot})
    ruta = f"{PREFIJO}/activacion/revertir"
    if not om.confirmado(confirmar, ruta, cuerpo):
        datos = {"alcance": a, "ambito": amb, "versiones_actuales": om.versiones_activas(), "motivo": mot}
        return om.salida("Previsualización (no se ha cambiado nada): REVERTIR la activación vigente.", datos,
                         nota=("Reapunta a la activación anterior (verifica sus huellas en S3) o a «sin activación»; no lanza "
                               f"reanálisis. Si la persona lo confirma: confirmar=\"{om.codigo(ruta, cuerpo)}\"."))
    return om.salida("Activación revertida:", om.post(ruta, cuerpo))


# ---------------------------------------------------------------------------------------------------------- cargas
def _coste(n: int) -> str:
    return f"≈ {n * COSTE_DOC_USD[0]:.2f}–{n * COSTE_DOC_USD[1]:.2f} USD (orientativo; {COSTE_DOC_USD[0]}–{COSTE_DOC_USD[1]} USD por documento)"


def _cargas(om: _Adm, accion, ambito, tipo, previstos, descripcion, carga, fichero, documento, rutas, destino, confirmar) -> str:
    if accion == "crear":
        cuerpo = _sin_vacios({"ambito": om.v("ambito", ambito), "tipo": om.uno_de("tipo", tipo, ("INDIVIDUAL", "MASIVA"), True),
                              "ficheros_previstos": om.entero("ficheros_previstos", previstos, 1, 3000, 1),
                              "descripcion": om.texto("descripcion", descripcion, 300)})
        ruta = "/knowledge/v1/cargas"
        if not om.confirmado(confirmar, ruta, cuerpo):
            return om.salida("Previsualización (no se ha cambiado nada): CREAR una carga vacía y ABIERTA.", cuerpo,
                             nota="Crear una carga no procesa nada: los documentos solo se procesan al cerrarla. "
                                  f"Si la persona lo confirma: confirmar=\"{om.codigo(ruta, cuerpo)}\".")
        return om.salida("Carga creada (ABIERTA; sin documentos todavía):", om.kpost(ruta, cuerpo))
    if accion == "reintentar_documento":
        d = om.id("documento", documento)
        ruta = f"/knowledge/v1/documentos/{d}/reintentar"
        if not om.confirmado(confirmar, ruta, {}):
            est = om.kget(f"/knowledge/v1/documentos/{d}")
            return om.salida(f"Previsualización (no se ha cambiado nada): REINTENTAR el documento {d} (solo si está FALLIDO "
                             "recuperable). Vuelve a pasar por el procesamiento con modelo.", est,
                             nota=f"Coste {_coste(1)}. Si la persona lo confirma: confirmar=\"{om.codigo(ruta, {})}\".")
        return om.salida("Documento reencolado:", om.kpost(ruta, {}))
    c = om.id("carga", carga)
    base = f"/knowledge/v1/cargas/{c}"
    if accion == "descartar":
        f = om.id("fichero", fichero)
        ruta = f"{base}/ficheros/{f}/descartar"
        if not om.confirmado(confirmar, ruta, {}):
            return om.salida(f"Previsualización (no se ha cambiado nada): DESCARTAR el fichero {f} de la carga {c} (solo cargas "
                             "ABIERTAS; el fichero deja de bloquear el cierre).", om.kget(base),
                             nota=f"Si la persona lo confirma: confirmar=\"{om.codigo(ruta, {})}\".")
        return om.salida("Fichero descartado:", om.kpost(ruta, {}))
    if accion in ("cancelar", "cerrar", "reintentar"):
        ruta = f"{base}/{accion}"
        if not om.confirmado(confirmar, ruta, {}):
            estado = om.kget(base)
            fs = (estado.get("ficheros") or {}) if isinstance(estado, dict) else {}
            if accion == "cancelar":
                aviso = "Cancela una carga ABIERTA: sus ficheros no se procesan. No se puede reabrir."
            else:
                n = int(fs.get("confirmados") or fs.get("registrados") or 1) if isinstance(fs, dict) else 1
                aviso = ("ADMITE los documentos confirmados al procesamiento: lectura, extracción, construcción del conocimiento y "
                         "revisión, que usan modelo. " if accion == "cerrar" else
                         "Reintenta los documentos FALLIDO recuperables, que vuelven a pasar por el modelo. ") + f"Coste {_coste(n)}."
            return om.salida(f"Previsualización (no se ha cambiado nada): {accion.upper()} la carga {c}.", estado,
                             nota=f"{aviso}\nSi la persona lo confirma: confirmar=\"{om.codigo(ruta, {})}\".")
        return om.salida(f"Hecho: {accion} {c}.", om.kpost(ruta, {}))
    if accion == "subir":
        return _subir(om, c, rutas, destino, confirmar)
    raise om.Error(f"Acción desconocida: {accion}.")


def _fichero_local(om: _Adm, ruta) -> tuple[Path, int, str]:
    p = Path(str(ruta)).expanduser()
    if not p.is_file():
        raise om.Error(f"No existe el fichero local: {ruta}")
    tam = p.stat().st_size
    if tam < 1 or tam > MAX_SUBIDA:
        raise om.Error(f"{p.name}: tamaño no admitido por MCP (1 byte a {MAX_SUBIDA // (1024 * 1024)} MB); para más usa la web.")
    h = hashlib.sha256()
    with p.open("rb") as f:
        for trozo in iter(lambda: f.read(1024 * 1024), b""):
            h.update(trozo)
    return p, tam, h.hexdigest()


def _subir(om: _Adm, c: str, rutas, destino, confirmar) -> str:
    if not isinstance(rutas, list) or not rutas or len(rutas) > MAX_FICHEROS_SUBIDA:
        raise om.Error(f"«rutas»: lista de 1 a {MAX_FICHEROS_SUBIDA} rutas locales.")
    carpeta = om.texto("carpeta_destino", destino, 500)
    ficheros = [_fichero_local(om, r) for r in rutas]
    cuerpo_prev = {"carga": c, "ficheros": [{"nombre": p.name, "bytes": n, "sha256": s} for p, n, s in ficheros],
                   "carpeta_destino": carpeta}
    ruta_prev = f"/knowledge/v1/cargas/{c}/ficheros"
    if not om.confirmado(confirmar, ruta_prev, cuerpo_prev):
        return om.salida(f"Previsualización (no se ha cambiado nada): SUBIR {len(ficheros)} fichero(s) locales a la carga {c}.",
                         {"carga": om.kget(f"/knowledge/v1/cargas/{c}"), "ficheros": cuerpo_prev["ficheros"],
                          "carpeta_destino": carpeta},
                         nota="Se envían al almacenamiento del ámbito de la carga (enlace firmado de un solo uso) y se verifican con su huella. "
                              "Subir NO procesa: eso ocurre solo al cerrar la carga (con coste). Comprueba que estos ficheros son los que la "
                              f"persona quiere subir. Si lo confirma: confirmar=\"{om.codigo(ruta_prev, cuerpo_prev)}\".")
    hechos, fallos = [], []
    for p, n, s in ficheros:
        cuerpo = _sin_vacios({"nombre": p.name, "bytes": n, "sha256": s,
                              "ruta": (carpeta.strip("/") + "/" + p.name) if carpeta else None})
        reg = None
        try:
            reg = om.kpost(ruta_prev, cuerpo)
            _subir_url(reg["url"], reg.get("cabeceras") or {}, p.read_bytes())
            conf = om.kpost(f"/knowledge/v1/cargas/{c}/ficheros/{reg['fichero']}/confirmar", {})
            hechos.append({"nombre": p.name, "fichero": reg["fichero"], "estado": conf.get("estado")})
        except (om.Error, ValueError, OSError, KeyError) as e:
            fallos.append({"nombre": p.name, "fichero": (reg or {}).get("fichero"), "error": str(e)[:300]})
    nota = ("Hay ficheros con error: puedes descartarlos con cargas(accion=\"descartar\") y volver a subirlos. " if fallos else "") + \
           "Siguiente: cargas(accion=\"cerrar\") (con coste) cuando estén todos."
    return om.salida(f"Subida a la carga {c}: {len(hechos)} confirmados, {len(fallos)} con error.", {"subidos": hechos, "errores": fallos},
                     nota=nota)
