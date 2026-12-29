"""Cliente HTTP de `knowledge-api/1` (contrato en kortex-back: knowledge/contracts/knowledge-api-v1.openapi.yaml).

Solo estas operaciones, todas bajo ${KORTEX_API_URL}/knowledge/v1, con `Authorization: Bearer <token de acceso del usuario>`:
  GET  /me                              perfil
  POST /consulta                        consultar (consulta-v1)
  GET  /documentos/{documento}/segmentos  ver_evidencia
  GET  /estructuras                     estructura
  GET  /dudas                           dudas
  POST /dudas/{duda}/respuesta          responder_duda (Idempotency-Key obligatoria)
  GET  /documentos[/{documento}]        estado_documentos
  GET  /cargas[/{carga}]                estado_cargas
y, para las herramientas del Ontology Manager (ontologia.py), las rutas del Studio bajo ${KORTEX_API_URL}/kb/v1/ontologia (mismo
contrato knowledge-api/1, mismo token y mismas reglas).
Reglas del contrato que se aplican también aquí (defensa en profundidad; quien decide es el servidor):
- la identidad sale SOLO del token: el cliente nunca envía campos de identidad, rol, ámbito o permiso (`IDENTIDAD`) y rechaza
  cualquier petición que los lleve antes de tocar la red;
- los identificadores de ruta se validan con los patrones del contrato (nada de rutas inyectadas);
- `X-Trace-Id` propio en cada petición (se devuelve en los errores para soporte);
- GET se reintenta ante 429/502/503/504 o sin conexión; un POST solo si lleva Idempotency-Key;
- 401 → se renueva el token una vez;
- la release de la plataforma (cabecera `X-Kortex-Release`) se anota para `estado` / `estado_sesion` (release.py).
Nunca se registran ni devuelven tokens."""
from __future__ import annotations

import re
import time
import uuid

import httpx

from .. import release
from .sesion import ErrorKortex, Sesion, SesionCaducada

IDENTIDAD = frozenset({"usuario", "lector", "rol", "roles", "permisos", "grupos", "nivel", "ambitos"})
TIMEOUT = httpx.Timeout(35.0, connect=10.0)                       # el HTTP API corta a los 30 s
REINTENTOS = 3
ESPERA = (0.6, 1.8, 4.0)

PATRONES = {
    "documento": re.compile(r"^[A-Za-z0-9_.-]{4,80}$"),
    "segmento": re.compile(r"^s-[0-9]{4,6}$"),
    "carga": re.compile(r"^CG-[0-9a-f]{16}$"),
    "duda": re.compile(r"^[0-9a-f]{8,64}$"),
    "entidad": re.compile(r"^EN-[0-9a-f]{8,32}$"),
    "ambito": re.compile(r"^[A-Za-z0-9_-]{1,64}:[A-Za-z0-9_-]{1,64}$"),
    "idempotencia": re.compile(r"^[A-Za-z0-9_.:-]{8,128}$"),
    "cursor": re.compile(r"^.{1,512}$", re.S),
}
ESTADOS_DOCUMENTO = ("EN_COLA", "EN_PROCESO", "PROCESADO", "FALLIDO", "FALLIDO_DEFINITIVO", "RETIRADO", "DUPLICADO", "CONTENEDOR")
ESTADOS_CARGA = ("ABIERTA", "CERRADA", "EN_PROCESO", "COMPLETADA", "COMPLETADA_CON_ERRORES", "CANCELADA", "CADUCADA")
MODOS = ("adaptativo", "control")
# D-11 (alcance de trabajo de POST /consulta): mismo patrón y tope que el contrato (knowledge-api-v1.openapi.yaml, `alcance`)
AMBITO_ALCANCE = re.compile(r"^[A-Za-z0-9_.-]{1,64}:[A-Za-z0-9_.-]{1,64}$")
MAX_AMBITOS_ALCANCE = 50
RUTA_KB = re.compile(r"^/(kb|knowledge)/v1/[A-Za-z0-9_./{}-]{1,200}$")


class PeticionInvalida(ErrorKortex):
    pass


def validar(nombre: str, valor) -> str:
    v = str(valor or "").strip()
    if not PATRONES[nombre].fullmatch(v):
        raise PeticionInvalida(f"«{nombre}» no tiene un formato válido.")
    return v


def alcance(ambitos=None) -> dict:
    """D-11 · `alcance` de POST /consulta. Solo RESTRINGE: el servidor lo interseca con los permisos del token y declara en la respuesta
    el ámbito efectivo. Con ámbitos («contrato:equipo», lista o «a,b») → {"modo": "AMBITOS", "ambitos": [...]}. Sin ámbitos →
    {"modo": "MULTIAMBITO"}: todos los legibles de forma EXPLÍCITA (con KORTEX_FEATURE_ALCANCE_OBLIGATORIO el servidor rechaza la
    consulta sin alcance si la persona lee más de un ámbito, 400 ALCANCE_REQUERIDO). Un ámbito mal formado se rechaza aquí, sin red:
    nunca se interpreta como «todos»."""
    if isinstance(ambitos, str):
        ambitos = ambitos.split(",")
    if ambitos is not None and not isinstance(ambitos, (list, tuple, set)):
        raise PeticionInvalida("«alcance» debe ser una lista de ámbitos «contrato:equipo».")
    lista = sorted({str(a).strip() for a in (ambitos or []) if str(a).strip()})
    if not lista:
        return {"modo": "MULTIAMBITO"}
    if len(lista) > MAX_AMBITOS_ALCANCE or not all(AMBITO_ALCANCE.fullmatch(a) for a in lista):
        raise PeticionInvalida(f"«alcance» debe ser una lista de ámbitos «contrato:equipo» (máximo {MAX_AMBITOS_ALCANCE}).")
    return {"modo": "AMBITOS", "ambitos": lista}


def _sin_identidad(datos: dict | None, donde: str) -> None:
    if not datos:
        return
    prohibidos = sorted(IDENTIDAD & {str(k).lower() for k in datos})
    if prohibidos:
        raise PeticionInvalida(f"IDENTIDAD_EN_PETICION: el MCP no envía campos de identidad ({', '.join(prohibidos)}) en {donde}; "
                               "la identidad sale solo del login.")


def _detalle(d) -> str:
    """El `detalle` de un error tipado (p. ej. la estimación cuando el límite de coste no basta), acotado."""
    if not d:
        return ""
    import json
    s = json.dumps(d, ensure_ascii=False, default=str)
    return " · detalle: " + (s if len(s) <= 1500 else s[:1500] + "…")


def _limpios(params: dict | None) -> dict:
    return {k: v for k, v in (params or {}).items() if v not in (None, "")}


class Cliente:
    def __init__(self, sesion: Sesion | None = None, *, transporte: httpx.BaseTransport | None = None, dormir=time.sleep,
                 user_agent: str | None = None):
        self.sesion = sesion or Sesion()
        self.base = self.sesion.cfg.knowledge_url
        self._transporte = transporte
        self.dormir = dormir
        self.user_agent = user_agent or f"{release.COMPONENTE}/{release.version_cliente()}"
        self.canal: str | None = None                              # «MCP»: el servidor decide la muestra de evaluación por canal (S04)
        self.ultimo_trace: str | None = None                       # X-Trace-Id de la última petición (lo usa c6.py; nunca contenido)

    # ------------------------------------------------------------------ HTTP
    def pedir(self, metodo: str, ruta: str, *, params: dict | None = None, cuerpo: dict | None = None,
              idempotencia: str | None = None, base: str | None = None) -> dict:
        """`base`: por defecto ${KORTEX_API_URL}/knowledge/v1; el Ontology Manager usa ${KORTEX_API_URL}/kb/v1 (mismo host)."""
        metodo = metodo.upper()
        params = _limpios(params)
        _sin_identidad(params, "la consulta")
        _sin_identidad(cuerpo, "el cuerpo")
        if idempotencia is not None:
            validar("idempotencia", idempotencia)
        trace = str(uuid.uuid4())
        self.ultimo_trace = trace
        repetible = metodo == "GET" or idempotencia is not None
        renovado = False
        ultimo: ErrorKortex | None = None
        with httpx.Client(base_url=base or self.base, timeout=TIMEOUT, transport=self._transporte, follow_redirects=False) as http:
            for intento in range(REINTENTOS):
                cab = {"Authorization": "Bearer " + self.sesion.token(),
                       "Accept": "application/json", "User-Agent": self.user_agent, "X-Trace-Id": trace}
                if idempotencia is not None:
                    cab["Idempotency-Key"] = idempotencia
                if self.canal and metodo == "POST" and ruta == "/consulta":
                    cab["X-Kortex-Canal"] = self.canal             # solo el canal (metadato, no identidad); ni texto ni ids
                try:
                    r = http.request(metodo, ruta, params=params or None, json=cuerpo, headers=cab)
                    release.anotar_servidor(r.headers.get(release.CABECERA))     # release en servicio (X-Kortex-Release)
                except httpx.TimeoutException:
                    ultimo = ErrorKortex("La API de conocimiento no ha respondido a tiempo.", trace_id=trace)
                    if not repetible:
                        raise ultimo from None                    # un POST sin idempotencia puede haberse ejecutado
                    self.dormir(ESPERA[intento])
                    continue
                except httpx.TransportError:
                    ultimo = ErrorKortex("No hay conexión con la API de conocimiento.", trace_id=trace)
                    if not repetible:
                        raise ultimo from None
                    self.dormir(ESPERA[intento])
                    continue
                if r.status_code == 401 and not renovado:
                    renovado = True
                    self.sesion.token(forzar=True)
                    continue
                if r.status_code in (429, 503) or (repetible and r.status_code in (502, 504)):
                    ultimo = self._error(r, trace)
                    if not repetible:
                        raise ultimo
                    self.dormir(ESPERA[intento])
                    continue
                if 300 <= r.status_code < 400:                    # no se siguen: el token no viaja a otro destino
                    raise ErrorKortex(f"La API de conocimiento ha respondido con una redirección ({r.status_code}); no se sigue. "
                                      f"Revisa KORTEX_API_URL (trace {trace}).", r.status_code, trace_id=trace)
                if r.status_code >= 400:
                    raise self._error(r, trace)
                if not r.content:
                    return {}
                try:
                    datos = r.json()
                except ValueError:
                    raise ErrorKortex("La API de conocimiento ha devuelto una respuesta que no es JSON.", trace_id=trace) from None
                return datos if isinstance(datos, dict) else {"elementos": datos}
        raise ultimo or ErrorKortex("La API de conocimiento no ha respondido.", trace_id=trace)

    @staticmethod
    def _error(r: httpx.Response, trace: str) -> ErrorKortex:
        try:
            j = r.json()
        except ValueError:
            j = {}
        j = j if isinstance(j, dict) else {}
        codigo = j.get("error") if isinstance(j.get("error"), str) else None
        mensaje = j.get("mensaje") or j.get("detail")
        trace = j.get("trace_id") or r.headers.get("x-trace-id") or trace
        sufijo = f" (trace {trace})"
        if r.status_code == 401:
            return SesionCaducada("La API de conocimiento no acepta la sesión: la persona debe repetir «kortex-mcp login» en su "
                                  "terminal." + sufijo, 401, codigo, trace)
        textos = {
            400: "Petición no válida", 403: "Tu usuario no tiene permiso para esto", 404: "No existe o no lo puedes ver",
            409: "Conflicto con el estado actual", 413: "La petición es demasiado grande", 422: "No se puede procesar",
            429: "La API de conocimiento está ocupada; vuelve a intentarlo en un momento",
            501: "Esta función está preparada pero aún no disponible", 503: "La API de conocimiento no está disponible ahora",
        }
        base = textos.get(r.status_code, f"La API de conocimiento ha respondido {r.status_code}")
        detalle = f": {mensaje}" if mensaje else ""
        cod = f" [{codigo}]" if codigo else ""
        extra = _detalle(j.get("detalle"))
        return ErrorKortex(f"{base}{detalle}{cod}{extra}{sufijo}", r.status_code, codigo, trace)

    # ------------------------------------------------------------------ operaciones del contrato
    def ontologia(self, metodo: str, ruta: str, *, params: dict | None = None, cuerpo: dict | None = None,
                  idempotencia: str | None = None) -> dict:
        """Rutas del Ontology Manager: `ruta` empieza por /ontologia (→ ${KORTEX_API_URL}/kb/v1/ontologia/…)."""
        if not ruta.startswith("/ontologia/") or ".." in ruta or "//" in ruta:
            raise PeticionInvalida("Ruta del Ontology Manager no válida.")
        return self.pedir(metodo, ruta, params=params, cuerpo=cuerpo, idempotencia=idempotencia, base=self.sesion.cfg.kb_url)

    def kb(self, metodo: str, ruta: str, *, params: dict | None = None, cuerpo: dict | None = None,
           idempotencia: str | None = None) -> dict:
        """Rutas de lectura de la KB y de KQE (kb.py): `ruta` es absoluta, bajo /kb/v1 o /knowledge/v1, en el mismo host que el resto."""
        if not RUTA_KB.fullmatch(ruta or "") or ".." in ruta or "//" in ruta:
            raise PeticionInvalida("Ruta de la KB no válida.")
        return self.pedir(metodo, ruta, params=params, cuerpo=cuerpo, idempotencia=idempotencia,
                          base=self.sesion.cfg.api_url.rstrip("/"))

    def perfil(self) -> dict:
        return self.pedir("GET", "/me")

    def consultar(self, pregunta: str, modo: str | None = None, ambitos=None) -> dict:
        """POST /consulta con `alcance` SIEMPRE explícito (D-11): `ambitos` restringe; sin ellos, MULTIAMBITO declarado."""
        p = str(pregunta or "").strip()
        if not 1 <= len(p) <= 4000:
            raise PeticionInvalida("La pregunta debe tener entre 1 y 4000 caracteres.")
        cuerpo = {"pregunta": p, "alcance": alcance(ambitos)}
        if modo:
            if modo not in MODOS:
                raise PeticionInvalida(f"modo debe ser uno de: {', '.join(MODOS)}.")
            cuerpo["modo"] = modo
        return self.pedir("POST", "/consulta", cuerpo=cuerpo)

    def evidencias(self, documento: str, segmento: str | None = None) -> dict:
        d = validar("documento", documento)
        params = {"segmento": validar("segmento", segmento)} if segmento else None
        return self.pedir("GET", f"/documentos/{d}/segmentos", params=params)

    def estructuras(self, id: str | None = None, entidad: str | None = None) -> dict:
        if not id and not entidad:
            raise PeticionInvalida("Indica la estructura (id) o la entidad.")
        params = {"id": str(id).strip()[:200] if id else None, "entidad": validar("entidad", entidad) if entidad else None}
        return self.pedir("GET", "/estructuras", params=params)

    @staticmethod
    def _pagina(ambito, limite, cursor) -> dict:
        p = {"ambito": validar("ambito", ambito) if ambito else None,
             "cursor": validar("cursor", cursor) if cursor else None}
        if limite is not None:
            if isinstance(limite, bool) or not isinstance(limite, int) or not 1 <= limite <= 200:
                raise PeticionInvalida("limite debe ser un entero entre 1 y 200.")
            p["limite"] = limite
        return p

    def dudas(self, ambito: str | None = None, limite: int | None = None, cursor: str | None = None) -> dict:
        return self.pedir("GET", "/dudas", params=self._pagina(ambito, limite, cursor))

    def responder_duda(self, duda: str, idempotencia: str, opcion: str | None = None, texto: str | None = None) -> dict:
        d = validar("duda", duda)
        cuerpo = {}
        if opcion:
            if len(opcion) > 200:
                raise PeticionInvalida("opcion admite como mucho 200 caracteres.")
            cuerpo["opcion"] = opcion
        if texto:
            if len(texto) > 4000:
                raise PeticionInvalida("texto admite como mucho 4000 caracteres.")
            cuerpo["texto"] = texto
        if not cuerpo:
            raise PeticionInvalida("La respuesta necesita una opción o un texto.")
        return self.pedir("POST", f"/dudas/{d}/respuesta", cuerpo=cuerpo, idempotencia=idempotencia)

    def documentos(self, documento: str | None = None, ambito: str | None = None, estado: str | None = None,
                   limite: int | None = None, cursor: str | None = None) -> dict:
        if documento:
            return self.pedir("GET", f"/documentos/{validar('documento', documento)}")
        if estado and estado not in ESTADOS_DOCUMENTO:
            raise PeticionInvalida(f"estado debe ser uno de: {', '.join(ESTADOS_DOCUMENTO)}.")
        return self.pedir("GET", "/documentos", params={**self._pagina(ambito, limite, cursor), "estado": estado})

    def cargas(self, carga: str | None = None, ambito: str | None = None, estado: str | None = None,
               limite: int | None = None, cursor: str | None = None) -> dict:
        if carga:
            return self.pedir("GET", f"/cargas/{validar('carga', carga)}")
        if estado and estado not in ESTADOS_CARGA:
            raise PeticionInvalida(f"estado debe ser uno de: {', '.join(ESTADOS_CARGA)}.")
        return self.pedir("GET", "/cargas", params={**self._pagina(ambito, limite, cursor), "estado": estado})
