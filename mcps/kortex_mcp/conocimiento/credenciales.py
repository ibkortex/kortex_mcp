"""Cifrado en reposo de la sesión del MCP.

Windows: DPAPI de la cuenta de quien hace el login (otro usuario u otra máquina no lo descifra), con entropía propia de Kortex.
Otros sistemas: no hay almacén del sistema integrado sin dependencias nuevas, así que se FALLA CERRADO: no se guarda nada en disco
(ni en claro ni con un cifrado casero) y el login lo dice. La contraseña no se guarda NUNCA: con MFA no serviría para entrar sola.
Lo único que se guarda, cifrado, son los tokens de Cognito (sesion.py)."""
from __future__ import annotations

import ctypes
import sys

_ENTROPIA = b"kortex-mcp/conocimiento/1"
_SIN_INTERFAZ = 0x01                                             # CRYPTPROTECT_UI_FORBIDDEN


class AlmacenNoDisponible(Exception):
    """No hay almacén seguro en este sistema, o no se puede cifrar/descifrar: no se guarda ni se lee nada."""


def disponible() -> bool:
    return sys.platform == "win32"


class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    return _BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def cifrar(data: bytes) -> bytes:
    if not disponible():
        raise AlmacenNoDisponible("Este sistema no tiene un almacén seguro compatible (DPAPI de Windows): la sesión no se guarda.")
    entrada, _e = _blob(data)
    entropia, _x = _blob(_ENTROPIA)
    salida = _BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(entrada), "kortex-mcp", ctypes.byref(entropia), None, None,
                                                  _SIN_INTERFAZ, ctypes.byref(salida)):
        raise AlmacenNoDisponible("No se pudo cifrar la sesión con DPAPI.")
    try:
        return ctypes.string_at(salida.pbData, salida.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(salida.pbData)


def descifrar(data: bytes) -> bytes:
    if not disponible():
        raise AlmacenNoDisponible("Este sistema no tiene un almacén seguro compatible (DPAPI de Windows).")
    entrada, _e = _blob(data)
    entropia, _x = _blob(_ENTROPIA)
    salida = _BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(entrada), None, ctypes.byref(entropia), None, None,
                                                    _SIN_INTERFAZ, ctypes.byref(salida)):
        raise AlmacenNoDisponible("No se pudo descifrar la sesión (¿otra cuenta de Windows u otra máquina?). Repite el login.")
    try:
        return ctypes.string_at(salida.pbData, salida.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(salida.pbData)
