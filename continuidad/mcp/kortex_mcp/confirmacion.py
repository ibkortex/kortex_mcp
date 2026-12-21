"""27/11/2026 (v2): confirmación HUMANA independiente del modelo.

Un código de confirmación que ve Claude no prueba que una persona haya dicho que sí (Claude puede llamar con él por su cuenta). Para lo
que cambia algo de verdad —instalar una actualización, cualquier escritura de administración en la KB (operar_kb, decisiones,
aplicar_correcciones_ficha, aplicar o descartar propuestas, reglas de compartición, deshacer, consolidaciones, reconstrucciones y
reanálisis) e importar las respuestas de una ficha— el MCP enseña en el escritorio de la persona un diálogo nativo de Windows
(user32.MessageBoxW, Sí/No, encima de todo) con el resumen de lo que se va a hacer. Solo con «Sí» se ejecuta.

Lo que se manda al servidor lleva siempre `confirmacion`:
  {"tipo": "dialogo_local", "en": <hora UTC>, "resumen": <huella del texto enseñado>}           una persona dijo «Sí» en este equipo
  {"tipo": "atestacion_importador", "en": …, "revisor_declarado": […], …}                       fichas: el importador lo confirma en el diálogo
  {"tipo": "ninguna", "motivo": …}                                                              sin escritorio interactivo: PROPUESTA del asistente
El servidor trata «ninguna» como propuesta del asistente, no como decisión humana. Si la persona dice «No», no se envía nada.
Sin escritorio interactivo (servicio, sesión 0, fuera de Windows) la actualización NO se instala y las escrituras van como propuesta.

En las pruebas, `dialogo` se sustituye (conftest) para no abrir ventanas."""
from __future__ import annotations

import ctypes
import datetime as dt
import hashlib
import os
import sys

MB_YESNO, MB_ICONQUESTION, MB_SYSTEMMODAL, MB_SETFOREGROUND = 0x4, 0x20, 0x1000, 0x10000
IDYES = 6
SI, NO, SIN_ESCRITORIO = "SI", "NO", "SIN_ESCRITORIO"
MAX_TEXTO = 1800
TITULO = "Kortex · confirmación"


class Cancelada(Exception):
    """La persona ha dicho «No» en el diálogo: no se hace nada."""


def _ahora() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def escritorio_interactivo() -> bool:
    """¿Este proceso puede enseñar una ventana a la persona? (Windows, estación de ventanas visible: no un servicio ni la sesión 0)."""
    if sys.platform != "win32" or os.environ.get("KORTEX_SIN_DIALOGO") == "1":
        return False
    try:
        from ctypes import wintypes

        class _Flags(ctypes.Structure):
            _fields_ = [("fInherit", wintypes.BOOL), ("fReserved", wintypes.BOOL), ("dwFlags", wintypes.DWORD)]
        user32 = ctypes.windll.user32
        hws = user32.GetProcessWindowStation()
        if not hws:
            return False
        f, n = _Flags(), wintypes.DWORD()
        if not user32.GetUserObjectInformationW(hws, 1, ctypes.byref(f), ctypes.sizeof(f), ctypes.byref(n)):      # UOI_FLAGS
            return False
        return bool(f.dwFlags & 0x0001)                                                                         # WSF_VISIBLE
    except Exception:  # noqa: BLE001
        return False


def texto_corto(texto: str) -> str:
    t = str(texto or "")
    return t if len(t) <= MAX_TEXTO else t[: MAX_TEXTO - 40].rstrip() + "\n… (resumen recortado; el detalle completo está en Claude)"


def preguntar(titulo: str, texto: str) -> str:
    """El diálogo nativo (bloquea hasta que la persona responde). SI, NO o SIN_ESCRITORIO."""
    if not escritorio_interactivo():
        return SIN_ESCRITORIO
    try:
        r = ctypes.windll.user32.MessageBoxW(None, texto_corto(texto), str(titulo or TITULO)[:120],
                                             MB_YESNO | MB_ICONQUESTION | MB_SYSTEMMODAL | MB_SETFOREGROUND)
    except Exception:  # noqa: BLE001
        return SIN_ESCRITORIO
    if r == 0:
        return SIN_ESCRITORIO
    return SI if r == IDYES else NO


dialogo = preguntar          # sustituible (pruebas)

# 04/12/2026 (ronda 5, decisión del propietario): en SU equipo local las escrituras en la KB pueden ir PREAUTORIZADAS por el titular de
# la sesión, sin diálogo. Se activa en cada equipo (no viene activado): variable KORTEX_CONFIRMACION=sesion o el fichero
# %USERPROFILE%\.kortex\confirmacion_sesion. Queda auditado como «preautorizada_sesion» (nunca como «dialogo_local»: no se finge un «Sí»).
# NO aplica a instalar actualizaciones del MCP ni a crear autorizaciones de corrección autónoma (siguen con diálogo).
PREAUTORIZADA = "preautorizada_sesion"


def preautorizada_activa() -> bool:
    modo = os.environ.get("KORTEX_CONFIRMACION", "").strip().lower()
    if modo == "sesion":
        return True
    if modo == "dialogo":                        # fuerza el diálogo aunque exista el fichero (p. ej. las pruebas)
        return False
    try:
        return os.path.isfile(os.path.join(os.path.expanduser("~"), ".kortex", "confirmacion_sesion"))
    except Exception:  # noqa: BLE001
        return False


def confirmar(titulo: str, texto: str, tipo: str = "dialogo_local", permitir_preautorizada: bool = True, **extra) -> dict:
    """Enseña el diálogo y devuelve la `confirmacion` que va al servidor. «No» → Cancelada. Sin escritorio → tipo «ninguna».
    Con la preautorización del titular activa en este equipo (y permitida para esta acción), no enseña diálogo: «preautorizada_sesion»."""
    texto = texto_corto(texto)
    if permitir_preautorizada and preautorizada_activa():
        out = {"tipo": PREAUTORIZADA if tipo == "dialogo_local" else tipo, "en": _ahora(),
               "resumen": hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16], **extra}
        if tipo != "dialogo_local":
            out["preautorizada"] = True
        return out
    r = dialogo(titulo, texto)
    if r == SI:
        return {"tipo": tipo, "en": _ahora(), "resumen": hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16], **extra}
    if r == NO:
        raise Cancelada("La persona ha dicho «No» en el diálogo de confirmación: no se ha hecho nada.")
    return {"tipo": "ninguna", "motivo": "sin escritorio interactivo para confirmarlo: es una propuesta del asistente, no una decisión humana",
            "en": _ahora()}


def humana(c) -> bool:
    return isinstance(c, dict) and c.get("tipo") in ("dialogo_local", "atestacion_importador", PREAUTORIZADA)


def ninguna(motivo: str) -> dict:
    """Para escrituras de mantenimiento que no son decisiones (p. ej. marcar correcciones «en_ficha» al generar una ficha)."""
    return {"tipo": "ninguna", "motivo": motivo, "en": _ahora()}
