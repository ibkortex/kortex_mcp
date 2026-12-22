"""Observabilidad C6 del MCP (S07): un registro por llamada a una herramienta, con el diccionario de campos del contrato C6 (S04) y
SIN contenido: ni preguntas, ni respuestas, ni textos de documentos, ni argumentos (solo el nombre de la herramienta y su `accion`,
que es un valor cerrado). Lo que el MCP no puede conocer queda en `null`: no se rellena ni se estima.

Tres cosas que no se mezclan (`clase_calidad`):
  CONOCIMIENTO_RECUPERADO          lo que Kortex recupera y devuelve (retrieve, ver_evidencia, entidades, afirmaciones, KQE…)
  RESPUESTA_KORTEX                 lo que Kortex genera con ese conocimiento (consultar: respuesta con citas o abstención)
  RESPUESTA_EXTERNA_NO_OBSERVABLE  lo que escribe después un asistente externo: Kortex no lo ve y NO se le atribuye ninguna
                                   evaluación. Va en cada registro como `respuesta_externa: "NO_OBSERVABLE"`.
Las herramientas de gestión (dudas, catálogos, laboratorio…) no son una respuesta: `clase_calidad` = NO_APLICA.

Destino: JSON Lines en `<carpeta local>/observabilidad/mcp-c6.jsonl` (rotación a 1 MB, tres copias). Interruptor
`KORTEX_FEATURE_MCP_OBSERVABILIDAD` (apagado por defecto: sin interruptor no se escribe nada). OBS-C6: cuando S04 publique la
librería y la ruta de ingesta, este módulo pasa a emitir allí con el mismo diccionario; el `trace_id` es el `X-Trace-Id` que ya
viaja a la API, así que el registro del cliente y el del servidor se unen por él.

Este fichero es IDÉNTICO en el cliente oficial (mcps/kortex_mcp/conocimiento/c6.py) y en la línea instalada
(continuidad/mcp/kortex_mcp/oficial/c6.py): solo biblioteca estándar. Una prueba lo comprueba."""
from __future__ import annotations

import functools
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ESQUEMA = "kortex-c6/1"
ETAPAS = ("INGESTA", "LECTURA", "EXTRACCION", "ONTOLOGIA", "SEMANTICA", "INTEGRACION", "KQE", "PUBLICACION", "RECUPERACION",
          "RESPUESTA_CHAT", "RESPUESTA_MCP", "AGENTE")
TIPOS_EVALUACION = ("determinista", "ia_estimada", "referencia_acreditada")
CAUSAS = ("acreditada", "probable", "no_determinada")
RECUPERADO, KORTEX, EXTERNA, NO_APLICA = ("CONOCIMIENTO_RECUPERADO", "RESPUESTA_KORTEX", "RESPUESTA_EXTERNA_NO_OBSERVABLE", "NO_APLICA")
CLASES_CALIDAD = (RECUPERADO, KORTEX, EXTERNA, NO_APLICA)
CAMPOS = ("trace_id", "ts", "periodo", "contrato", "equipo", "doc_id", "carga_id", "etapa", "motor", "motor_version", "ontologia",
          "semantica", "kb_version", "resultado", "duracion_ms", "llamadas_modelo", "tokens_in", "tokens_out", "coste_usd",
          "error_tipo", "causa", "evidencias_ref", "tipo_evaluacion")
EXTRA = ("esquema", "componente", "herramienta", "accion", "clase_calidad", "respuesta_externa")
CLAVE_INTERRUPTOR = "KORTEX_FEATURE_MCP_OBSERVABILIDAD"
MAX_BYTES = 1024 * 1024
COPIAS = 3
# herramienta → (etapa, clase_calidad). Lo no listado es gestión: RESPUESTA_MCP / NO_APLICA.
CLASE = {
    "consultar": ("RESPUESTA_MCP", KORTEX), "preguntar_chat_web": ("RESPUESTA_MCP", KORTEX),
    "retrieve": ("RECUPERACION", RECUPERADO), "ver_evidencia": ("RECUPERACION", RECUPERADO), "leer_documento": ("RECUPERACION", RECUPERADO),
    "estructura": ("RECUPERACION", RECUPERADO), "conocimiento": ("RECUPERACION", RECUPERADO), "kqe": ("KQE", RECUPERADO),
}


def _activo(entorno=None) -> bool:
    env = os.environ if entorno is None else entorno
    return str(env.get(CLAVE_INTERRUPTOR, "")).strip().lower() in ("1", "true", "si", "sí", "yes", "on")


def registro(herramienta: str, resultado: str, duracion_ms: float, *, accion: str | None = None, trace_id: str | None = None,
             error_tipo: str | None = None, componente: str = "kortex-mcp", version: str | None = None) -> dict:
    """Un registro C6 de una llamada. Todos los campos del contrato están presentes; los que el MCP no conoce, a null."""
    etapa, clase = CLASE.get(herramienta, ("RESPUESTA_MCP", NO_APLICA))
    ahora = datetime.now(timezone.utc)
    r = dict.fromkeys(CAMPOS)
    r.update({"trace_id": trace_id or uuid.uuid4().hex, "ts": ahora.strftime("%Y-%m-%dT%H:%M:%SZ"), "periodo": ahora.strftime("%Y-%m"),
              "etapa": etapa, "motor": componente, "motor_version": version, "resultado": resultado,
              "duracion_ms": round(float(duracion_ms), 1), "error_tipo": error_tipo,
              "causa": "acreditada" if error_tipo and error_tipo != "Exception" else ("no_determinada" if error_tipo else None),
              "evidencias_ref": [], "tipo_evaluacion": "determinista"})
    r.update({"esquema": ESQUEMA, "componente": componente, "herramienta": herramienta,
              "accion": accion if isinstance(accion, str) and len(accion) <= 40 else None, "clase_calidad": clase,
              "respuesta_externa": "NO_OBSERVABLE"})
    return r


def resultado_de(texto) -> str:
    t = str(texto or "")
    if t.startswith("Kortex no responde a esta pregunta"):
        return "ABSTENCION"
    if t.startswith("NO_DISPONIBLE_EN_SERVICIO_OFICIAL"):
        return "NO_DISPONIBLE"
    if " no está activada en este equipo" in t[:300]:
        return "APAGADA"
    if t.startswith("Previsualización"):
        return "PREVISUALIZACION"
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


def medir(f, *, escritor: Escritor, trace=lambda: None, activo=_activo, componente: str = "kortex-mcp", version=lambda: None):
    """Decorador de una herramienta: mide, registra (si el interruptor está activo) y deja pasar el resultado o el error tal cual."""
    nombre = f.__name__

    @functools.wraps(f)
    def envuelta(*a, **k):
        if not activo():
            return f(*a, **k)
        t0 = time.monotonic()
        try:
            salida = f(*a, **k)
        except BaseException as e:
            escritor.escribir(registro(nombre, "ERROR", (time.monotonic() - t0) * 1000, accion=k.get("accion"), trace_id=_trace(trace),
                                       error_tipo=type(e).__name__, componente=componente, version=_v(version)))
            raise
        escritor.escribir(registro(nombre, resultado_de(salida), (time.monotonic() - t0) * 1000, accion=k.get("accion"),
                                   trace_id=_trace(trace), componente=componente, version=_v(version)))
        return salida
    return envuelta


def _trace(trace):
    try:
        return trace()
    except Exception:  # noqa: BLE001
        return None


def _v(version):
    try:
        return version()
    except Exception:  # noqa: BLE001
        return None
