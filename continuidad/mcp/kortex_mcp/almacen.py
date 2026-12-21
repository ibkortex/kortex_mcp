"""27/11/2026 (v2): almacenamiento local protegido con DPAPI (la misma de credenciales.py: ligada a la cuenta de Windows de quien usa el
MCP; otra cuenta u otra máquina no lo descifra).

Qué se guarda así en %USERPROFILE%\\.kortex: la caché de la KB servida (cache\\servida_*.json), las fotos de «lo nuevo desde»
(revisiones\\<campaña>\\*.json), el estado de la revisión asistida (revisiones\\*.json, con las respuestas propuestas), el registro de
fichas e importaciones (fichas_revision\\<campaña>\\fichas|importaciones\\*.json), la clave HMAC de las fichas (clave.bin: su VALOR no
cambia, solo pasa a guardarse cifrada, así que los sellos e importaciones de antes siguen valiendo) y la ficha local del servidor HTTP.

Formato: CABECERA + blob de DPAPI. Un fichero sin cabecera es de una versión anterior (en claro): se lee tal cual y se vuelve a guardar
cifrado en el mismo sitio (migración automática, también de golpe con migrar() al arrancar el servidor). Se escribe siempre en un .tmp y
se renombra (nunca queda un fichero a medias). Fuera de Windows no hay DPAPI: solo para desarrollo, se guarda como antes.

Límite conocido: protege contra la copia del disco, de una copia de seguridad o de otra cuenta; no contra un programa que corra con la
misma cuenta de Windows (ese puede pedir a DPAPI que descifre, como el propio MCP). Lo que ya se entregó (HTML de fichas, propuestas
para cargar en ellas, exportaciones) es para leerlo fuera del MCP y no se cifra."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from . import credenciales

CABECERA = b"KORTEX-DPAPI/1\n"
# lo que migrar() cifra si lo encuentra en claro (rutas relativas a %USERPROFILE%\.kortex)
PATRONES = ("cache/servida_*.json", "revisiones/*.json", "revisiones/*/*.json", "fichas_revision/*/clave.bin", "fichas_revision/*/fichas/*.json",
            "fichas_revision/*/importaciones/*.json", "ficha_local_*.txt")


def _cifrar(b: bytes) -> bytes:                 # indirección: las pruebas la sustituyen fuera de Windows
    return credenciales.dpapi_cifrar(b)


def _descifrar(b: bytes) -> bytes:
    return credenciales.dpapi_descifrar(b)


def cifrado(f) -> bool:
    try:
        with open(f, "rb") as h:
            return h.read(len(CABECERA)) == CABECERA
    except OSError:
        return False


def _atomico(f: Path, datos: bytes) -> None:
    f = Path(f)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_bytes(datos)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    for intento in range(5):                      # en Windows, un antivirus o un indexador puede tener abierto el destino un instante
        try:
            tmp.replace(f)
            return
        except PermissionError:
            if intento == 4:
                raise
            time.sleep(0.05 * (intento + 1))


def escribir(f, datos: bytes) -> None:
    """Guarda cifrado con DPAPI (fuera de Windows, en claro: solo desarrollo)."""
    try:
        cuerpo = CABECERA + _cifrar(bytes(datos))
    except credenciales.SinCredenciales:
        cuerpo = bytes(datos)
    _atomico(Path(f), cuerpo)


def leer(f) -> bytes | None:
    """El contenido descifrado (None si no existe). Si estaba en claro (versión anterior), lo deja cifrado en el mismo sitio."""
    f = Path(f)
    try:
        crudo = f.read_bytes()
    except FileNotFoundError:
        return None
    if crudo.startswith(CABECERA):
        return _descifrar(crudo[len(CABECERA):])
    try:                                          # migración: se guarda cifrado y desaparece el claro (se sobrescribe por renombrado)
        escribir(f, crudo)
    except OSError:
        pass
    return crudo


def escribir_json(f, obj, indent=None) -> None:
    escribir(f, json.dumps(obj, ensure_ascii=False, indent=indent).encode("utf-8"))


def leer_json(f, defecto=None):
    b = leer(f)
    if b is None:
        return defecto
    return json.loads(b.decode("utf-8"))


def escribir_texto(f, texto: str) -> None:
    escribir(f, texto.encode("utf-8"))


def leer_texto(f) -> str | None:
    b = leer(f)
    return None if b is None else b.decode("utf-8")


def migrar(carpeta=None) -> int:
    """Cifra lo que quede en claro de las versiones anteriores (al arrancar el servidor). Devuelve cuántos ficheros ha migrado. Nunca
    lanza: lo que no se pueda migrar ahora se migra al leerlo. Borra además los .tmp que dejara una escritura interrumpida."""
    from . import config
    base = Path(carpeta) if carpeta else config.carpeta()
    n = 0
    for patron in PATRONES:
        for f in base.glob(patron):
            if not f.is_file() or cifrado(f):
                continue
            try:
                escribir(f, f.read_bytes())
                n += cifrado(f)
            except (OSError, credenciales.SinCredenciales):
                continue
    for patron in PATRONES:
        for f in base.glob(patron + ".tmp"):
            try:
                f.unlink()
            except OSError:
                pass
    return n
