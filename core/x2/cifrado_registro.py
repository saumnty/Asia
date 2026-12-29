"""Lo que Asia anota del cifrado (2.x): la bitácora `logs/cifrado.jsonl` y las huellas de lo confidencial.

La bitácora lleva evento, nombre base, tamaño, ok/fallo y cuántas candidatas se probaron. **Nunca** contraseñas, pistas, contenido
ni rutas completas: las llaves de `anotar` son una lista fija y el nombre se reduce a su última parte.

Lo confidencial son rutas (como huella SHA-256 de la ruta resuelta, no de su contenido) de los archivos que cifraste y de los que
descifraste: lo que lleve esa etiqueta no sale a ningún proveedor (core/provenance.py, etiqueta «cifrado»).
"""
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

from core import paths
from core.atomic_write import write_json_atomic

LLAVES = ("evento", "nombre", "tamano", "ok", "candidatas", "motivo")
EVENTOS = frozenset({"cifrar", "descifrar", "recordar", "llavero_abrir", "llavero_agregar", "llavero_olvidar",
                     "llavero_crear", "llavero_cerrar", "sugerir", "borrar_original"})
MAX_NOMBRE = 120


def nombre_base(ruta) -> str:
    texto = str(ruta or "").replace("\\", "/").rstrip("/").split("/")[-1]
    return "".join(c for c in texto if c.isprintable())[:MAX_NOMBRE]


def anotar(evento, *, nombre=None, tamano=None, ok=None, candidatas=None, motivo=None, archivo=None):
    """Una línea en la bitácora. Si no se puede escribir, no rompe la operación."""
    if evento not in EVENTOS:
        raise ValueError(f"evento desconocido: {evento}")

    linea = {"fecha": datetime.now().isoformat(timespec="seconds"), "evento": evento}

    if nombre:
        linea["nombre"] = nombre_base(nombre)

    if isinstance(tamano, int) and not isinstance(tamano, bool):
        linea["tamano"] = tamano

    if isinstance(ok, bool):
        linea["ok"] = ok

    if isinstance(candidatas, int) and not isinstance(candidatas, bool):
        linea["candidatas"] = candidatas

    if motivo in ("tope", "mala_clave", "alterado", "no_cifrar", "existe", "negado", "sin_terminal", "cancelado", "clave_en_chat", "otro"):
        linea["motivo"] = motivo

    destino = Path(archivo or paths.CIFRADO_LOG_FILE)

    try:
        destino.parent.mkdir(parents=True, exist_ok=True)

        with open(destino, "a", encoding="utf-8") as f:
            f.write(json.dumps(linea, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ------------------------------------------------------------ lo confidencial

def huella(ruta) -> str:
    try:
        resuelta = os.path.normcase(str(Path(ruta).resolve()))
    except (OSError, RuntimeError, ValueError):
        resuelta = os.path.normcase(os.path.abspath(str(ruta)))

    return hashlib.sha256(resuelta.encode("utf-8", "replace")).hexdigest()


_cache = {"ruta": None, "marca": None, "huellas": frozenset()}


def _leer(archivo) -> frozenset:
    archivo = Path(archivo)

    try:
        marca = (str(archivo), archivo.stat().st_mtime_ns)
    except OSError:
        return frozenset()

    if _cache["ruta"] == marca[0] and _cache["marca"] == marca[1]:
        return _cache["huellas"]

    try:
        datos = json.loads(archivo.read_text(encoding="utf-8"))
        huellas = frozenset(h for h in datos.get("huellas", []) if isinstance(h, str))
    except (OSError, ValueError, AttributeError):
        huellas = frozenset()

    _cache.update(ruta=marca[0], marca=marca[1], huellas=huellas)
    return huellas


def registrar_confidencial(*rutas, archivo=None):
    """Guarda la huella de esas rutas (sin contenido). No rompe la operación si no se puede escribir."""
    destino = Path(archivo or paths.CONFIDENCIALES_FILE)
    nuevas = {huella(r) for r in rutas if r}

    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(destino, {"huellas": sorted(set(_leer(destino)) | nuevas)})
    except OSError:
        pass


def es_confidencial(ruta, archivo=None) -> bool:
    """La ruta está en la lista de lo cifrado o descifrado, o es un archivo de Asia cifrado (por su marca de 8 bytes)."""
    if not ruta:
        return False

    texto = str(ruta)

    if len(texto) > 400 or "\n" in texto or "\x00" in texto:
        return False

    if huella(texto) in _leer(archivo or paths.CONFIDENCIALES_FILE):
        return True

    if texto.startswith(("\\\\", "//")):                       # una ruta de red no se abre solo para mirar
        return False

    from core.x2 import cifrado

    return cifrado.es_cifrado(texto)


_RUTA = re.compile(r"[A-Za-z]:[\\/][^\s\"'<>|?*\r\n]+|\"[^\"\r\n]{1,300}\"|'[^'\r\n]{1,300}'|[^\s\"'<>|?*]+\.[A-Za-z0-9]{1,8}\b")
MARCAS = ("asiacif1", ".asiacif")


def menciona_confidencial(texto, archivo=None) -> bool:
    """El texto nombra un .asiacif o un archivo de la lista de lo cifrado o descifrado (mira hasta 30 posibles rutas)."""
    texto = str(texto or "")
    bajo = texto.lower()

    if any(m in bajo for m in MARCAS):
        return True

    for numero, trozo in enumerate(_RUTA.finditer(texto)):
        if numero >= 30:
            break

        if es_confidencial(trozo.group(0).strip("\"'"), archivo):
            return True

    return _con_espacios(texto, archivo)


_UNIDA = re.compile(r"[A-Za-z]:[\\/]")


def _con_espacios(texto, archivo=None, intentos=60) -> bool:
    """Una ruta con unidad y sin comillas puede llevar espacios («C:\\mis cosas\\nota.txt»): se prueban las unidades de 2 a 8 palabras."""
    for inicio in list(_UNIDA.finditer(texto))[:10]:
        palabras = texto[inicio.start():].split(" ")[:8]

        for n in range(2, len(palabras) + 1):
            intentos -= 1

            if intentos < 0:
                return False

            if es_confidencial(" ".join(palabras[:n]).strip("\"'.,;:!?)"), archivo):
                return True

    return False


def toca_confidencial(texto, archivo=None, tope=2000) -> bool:
    """El archivo es confidencial, o es una carpeta que contiene alguno (mira hasta `tope` archivos)."""
    if not str(texto).strip():
        return False

    if es_confidencial(texto, archivo):
        return True

    try:
        carpeta = Path(str(texto))

        if len(str(texto)) > 400 or not carpeta.is_dir() or str(texto).startswith(("\\\\", "//")):
            return False

        vistos = 0

        for raiz, _, nombres in os.walk(carpeta, followlinks=False):
            for nombre in nombres:
                vistos += 1

                if vistos > tope:
                    return False

                if es_confidencial(Path(raiz) / nombre, archivo):
                    return True
    except (OSError, ValueError):
        pass

    return False
