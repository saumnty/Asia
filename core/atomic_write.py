"""Escritura atómica: o queda el archivo nuevo completo o el viejo.

open(ruta, "w") vacía el archivo al abrirlo; si el proceso se interrumpe a
mitad de la escritura, el archivo queda vacío o cortado. Aquí se escribe a un
temporal en la misma carpeta (misma partición, así os.replace es un
renombrado atómico) y solo al final se reemplaza el destino.
"""
import contextlib
import json
import os
import stat
import tempfile
from pathlib import Path


def write_text_atomic(path, text: str, encoding="utf-8"):
    """Escribe text en path sin dejarlo nunca a medias.

    Los bytes son los mismos que con open(path, "w", encoding=encoding) o
    Path.write_text: modo texto, así que en Windows "\\n" se guarda como
    "\\r\\n". Si algo falla antes del reemplazo, path queda intacto y el
    temporal se borra; la excepción se propaga.
    """
    path = Path(path)

    fd, temp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp"
    )

    try:
        with os.fdopen(fd, "w", encoding=encoding) as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())

        # mkstemp crea el temporal con permisos 0600; se conservan los del
        # archivo original (importa en Linux, en Windows no cambia nada).
        if path.exists():
            os.chmod(temp_name, stat.S_IMODE(path.stat().st_mode))

        os.replace(temp_name, path)
    except BaseException:
        # BaseException: también Ctrl+C (KeyboardInterrupt) a mitad de escribir.
        with contextlib.suppress(OSError):
            os.chmod(temp_name, stat.S_IWRITE | stat.S_IREAD)
            os.remove(temp_name)
        raise


def write_bytes_atomic(path, data: bytes):
    """Lo mismo que write_text_atomic, con bytes tal cual (sin traducir saltos de línea ni decodificar): para anexar a un
    archivo sin cambiar lo que ya tenía, ni sus finales de línea."""
    path = Path(path)

    if path.exists() and not os.access(path, os.W_OK):      # de solo lectura: ni temporal ni reemplazo
        raise PermissionError(13, "el archivo es de solo lectura", str(path))

    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")

    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())

        if path.exists():
            os.chmod(temp_name, stat.S_IMODE(path.stat().st_mode))

        os.replace(temp_name, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.chmod(temp_name, stat.S_IWRITE | stat.S_IREAD)
            os.remove(temp_name)
        raise


def write_json_atomic(path, data, *, indent=4, ensure_ascii=False):
    """Escribe data como JSON en path con write_text_atomic.

    json.dumps produce el mismo texto que json.dump con las mismas opciones;
    si data no se puede serializar, falla antes de crear el temporal.
    """
    write_text_atomic(path, json.dumps(data, indent=indent, ensure_ascii=ensure_ascii))
