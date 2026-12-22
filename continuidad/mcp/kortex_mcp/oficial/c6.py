"""Observabilidad C6 v1 (`kortex-obs/1`, propietaria S04) del MCP: un registro por llamada a una herramienta que SIRVE conocimiento o una
respuesta, válido contra `c6-v1.schema.json` (esquema cerrado) y SIN contenido: ni preguntas, ni respuestas, ni textos de documentos,
ni argumentos. Lo que el MCP no puede conocer (contrato, equipo, documento, modelo, tokens, coste, versiones de ontología/semántica/KB)
queda en `null` o ausente: no se rellena ni se estima. Los registros del servidor (que sí conoce modelos, tokens y coste) se unen con
estos por `trace_id`, que es el `X-Trace-Id` que viaja a la API.

Tres cosas que no se mezclan. El esquema es cerrado, así que la distinción va en `etapa` + `canal` + `tipo_consulta`:
  conocimiento recuperado por Kortex   etapa RECUPERACION      (retrieve, ver_evidencia, estructura, conocimiento, kqe, leer_documento)
  respuesta generada por Kortex        etapa RESPUESTA_MCP     (consultar, preguntar_chat_web): Kortex redacta y cita, o se abstiene
  respuesta de un asistente externo    NUNCA se registra: Kortex no la ve ni la evalúa, y por eso ninguna etapa, resultado ni tipo
                                       de evaluación se la atribuye (`clase_calidad()` la nombra para los textos y las pruebas)
Las herramientas de gestión (dudas, catálogos, laboratorio, cargas…) no son una respuesta ni un conocimiento recuperado: no emiten
registro. Un registro mide la operación (duración, resultado, tipo de error); no puntúa calidad (`tipo_evaluacion` = determinista y
`muestra` = TELEMETRIA: ni evaluado ni muestreado).

Destino: JSON Lines en `<carpeta local>/observabilidad/mcp-c6.jsonl` (rotación a 1 MB, tres copias). Interruptor
`KORTEX_FEATURE_MCP_OBSERVABILIDAD` (apagado por defecto: sin interruptor no se escribe nada). OBS-C6: la ingesta de estos ficheros en
la tabla `OBS#` del servidor no existe todavía (hoy solo emiten los componentes del servidor); cuando S04 publique la ruta, este módulo
la usará con el mismo diccionario.

Este fichero es IDÉNTICO en el cliente oficial (mcps/kortex_mcp/conocimiento/c6.py) y en la línea instalada
(continuidad/mcp/kortex_mcp/oficial/c6.py): solo biblioteca estándar. Una prueba lo comprueba."""
from __future__ import annotations

import functools
import json
import os
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

FORMATO = "kortex-obs/1"
ETAPAS = ("INGESTA", "LECTURA", "EXTRACCION", "ONTOLOGIA", "SEMANTICA", "INTEGRACION", "KQE", "PUBLICACION", "RECUPERACION",
          "RESPUESTA_CHAT", "RESPUESTA_MCP", "AGENTE")
RESULTADOS = ("OK", "PARCIAL", "ERROR", "OMITIDO", "ABSTENCION")
RECUPERADO, KORTEX, EXTERNA, NO_APLICA = ("CONOCIMIENTO_RECUPERADO", "RESPUESTA_KORTEX", "RESPUESTA_EXTERNA_NO_OBSERVABLE", "NO_APLICA")
CLASES_CALIDAD = (RECUPERADO, KORTEX, EXTERNA, NO_APLICA)
CLAVE_INTERRUPTOR = "KORTEX_FEATURE_MCP_OBSERVABILIDAD"
MAX_BYTES = 1024 * 1024
COPIAS = 3
# herramienta → (etapa, clase de calidad). Solo estas emiten registro; el resto es gestión.
SERVICIO = {
    "consultar": ("RESPUESTA_MCP", KORTEX), "preguntar_chat_web": ("RESPUESTA_MCP", KORTEX),
    "retrieve": ("RECUPERACION", RECUPERADO), "ver_evidencia": ("RECUPERACION", RECUPERADO), "leer_documento": ("RECUPERACION", RECUPERADO),
    "estructura": ("RECUPERACION", RECUPERADO), "conocimiento": ("RECUPERACION", RECUPERADO), "kqe": ("RECUPERACION", RECUPERADO),
}
_MAYUS = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")


def clase_calidad(herramienta: str) -> str:
    """Qué es lo que devuelve la herramienta, a efectos de calidad. Nunca devuelve la clase externa: esa no la produce ninguna."""
    return SERVICIO.get(herramienta, (None, NO_APLICA))[1]


def _activo(entorno=None) -> bool:
    env = os.environ if entorno is None else entorno
    return str(env.get(CLAVE_INTERRUPTOR, "")).strip().lower() in ("1", "true", "si", "sí", "yes", "on")


def codigo_error(e: BaseException) -> str:
    """Código estable (nunca el mensaje): el de la API si lo trae y es válido; si no, el nombre de la excepción en MAYÚSCULAS_CON_GUIONES."""
    c = getattr(e, "codigo", None)
    if isinstance(c, str) and _MAYUS.fullmatch(c):
        return c
    n = re.sub(r"(?<!^)(?=[A-Z])", "_", type(e).__name__).upper()
    return n if _MAYUS.fullmatch(n) else "ERROR_INESPERADO"


def _causa(resultado: str, estado) -> dict:
    """Solo se afirma lo que se sabe: un fallo técnico del servicio o de la red es «probable»; el resto, no determinada."""
    if resultado == "ERROR" and (estado is None or (isinstance(estado, int) and estado >= 500) or estado == 429):
        return {"grado": "probable", "clase": "FALLO_TECNICO"}
    return {"grado": "no_determinada", "clase": "NO_DETERMINADA"}


def registro(herramienta: str, resultado: str, duracion_ms: float, *, accion: str | None = None, trace_id: str | None = None,
             error_tipo: str | None = None, estado=None, entorno: str | None = None, componente: str = "kortex-mcp",
             version: str | None = None, canal: str = "MCP") -> dict:
    """Un registro `kortex-obs/1` de una llamada. Solo los campos que el MCP conoce; los demás, `null` o ausentes."""
    etapa = SERVICIO.get(herramienta, ("RESPUESTA_MCP", NO_APLICA))[0]
    ahora = datetime.now(timezone.utc)
    tipo = f"{herramienta}_{accion}" if isinstance(accion, str) and re.fullmatch(r"[a-z_]{1,30}", accion) else herramienta
    tipo = re.sub(r"[^A-Z0-9_]", "_", tipo.upper())[:41]
    r = {"formato": FORMATO, "registro_id": uuid.uuid4().hex, "trace_id": trace_id if trace_id and re.fullmatch(r"[A-Za-z0-9-]{8,64}", trace_id) else str(uuid.uuid4()),
         "ts": ahora.strftime("%Y-%m-%dT%H:%M:%SZ"), "periodo": ahora.strftime("%Y-%m-%d"),
         "entorno": entorno if entorno and re.fullmatch(r"[a-z][a-z0-9-]{1,19}", entorno) else None,
         "contrato": None, "equipo": None, "doc_id": None, "carga_id": None, "etapa": etapa,
         "motor": componente, "motor_version": version if version and re.fullmatch(r"[A-Za-z0-9._:@+-]{1,64}", str(version)) else None,
         "ontologia": None, "semantica": None, "kb_version": None, "resultado": resultado, "duracion_ms": int(round(duracion_ms)),
         "tokens_in": None, "tokens_out": None, "coste_usd": None, "error_tipo": error_tipo if error_tipo and _MAYUS.fullmatch(error_tipo) else None,
         "causa": _causa(resultado, estado), "evidencias_ref": [], "tipo_evaluacion": "determinista",
         "canal": canal, "tipo_consulta": tipo if _MAYUS.fullmatch(tipo) else None, "muestra": "TELEMETRIA"}
    return r


def resultado_de(texto) -> str:
    """Resultado C6 de lo que devolvió una herramienta (por su texto; no se guarda)."""
    t = str(texto or "")
    if t.startswith("Kortex no responde a esta pregunta"):
        return "ABSTENCION"
    if t.startswith("NO_DISPONIBLE_EN_SERVICIO_OFICIAL") or " no está activada en este equipo" in t[:300] or t.startswith("Previsualización"):
        return "OMITIDO"
    return "OK"


class Escritor:
    """JSON Lines con rotación. Nunca lanza: una avería de observabilidad no puede romper una herramienta."""

    def __init__(self, carpeta):
        self._carpeta = carpeta

    def escribir(self, reg: dict) -> None:
        try:
            d = Path(self._carpeta()) / "observabilidad"
            d.mkdir(parents=True, exist_ok=True)
            f = d / "mcp-c6.jsonl"
            if f.exists() and f.stat().st_size >= MAX_BYTES:
                for i in range(COPIAS, 0, -1):
                    o = d / f"mcp-c6.jsonl.{i}"
                    if o.exists():
                        o.unlink() if i == COPIAS else o.replace(d / f"mcp-c6.jsonl.{i + 1}")
                f.replace(d / "mcp-c6.jsonl.1")
            with f.open("a", encoding="utf-8") as h:
                h.write(json.dumps(reg, ensure_ascii=False, separators=(",", ":")) + "\n")
        except Exception:  # noqa: BLE001
            pass


def medir(f, *, escritor: Escritor, trace=lambda: None, activo=_activo, componente: str = "kortex-mcp", version=lambda: None,
          entorno=lambda: None):
    """Decorador de una herramienta: si es de las que sirven conocimiento o respuestas y el interruptor está activo, mide y registra;
    deja pasar el resultado o el error tal cual. Con el interruptor apagado (o una herramienta de gestión) no hace nada."""
    nombre = f.__name__
    if nombre not in SERVICIO:
        return f

    @functools.wraps(f)
    def envuelta(*a, **k):
        if not activo():
            return f(*a, **k)
        t0 = time.monotonic()
        try:
            salida = f(*a, **k)
        except BaseException as e:
            escritor.escribir(registro(nombre, "ERROR", (time.monotonic() - t0) * 1000, accion=k.get("accion"), trace_id=_ev(trace),
                                       error_tipo=codigo_error(e), estado=getattr(e, "estado", None), entorno=_ev(entorno),
                                       componente=componente, version=_ev(version)))
            raise
        escritor.escribir(registro(nombre, resultado_de(salida), (time.monotonic() - t0) * 1000, accion=k.get("accion"),
                                   trace_id=_ev(trace), entorno=_ev(entorno), componente=componente, version=_ev(version)))
        return salida
    return envuelta


def _ev(f):
    try:
        return f()
    except Exception:  # noqa: BLE001
        return None
