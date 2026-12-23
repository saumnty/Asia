"""Cifrar y descifrar archivos (2.x): AES-256-GCM con la llave sacada de tu contraseña por Argon2id. Sin red.

Asia no inventa nada: solo llama a `AESGCM` y a `Argon2id` de la librería `cryptography` y guarda los parámetros en una
cabecera que va como dato autenticado (si alguien la toca, el descifrado falla). Formato (docs/CIFRADO_FORMATO.md):

    "ASIACIF1" · versión (1) · memoria KiB (4) · pasadas (1) · carriles (1) · sal (16) · nonce (12) · largo del nombre (2)
    · nombre original (UTF-8, sin carpetas) · texto cifrado con la etiqueta de GCM al final

La contraseña no se guarda ni se registra en ningún sitio: entra como argumento, se convierte en llave y se suelta. Nada de
«recuperar contraseña»: sin ella no se abre. El original nunca se borra aquí y nunca se pisa un archivo que ya exista.
"""
import io
import os
import struct
import tempfile
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

from core import paths
from core.atomic_write import write_bytes_atomic

MAGIC = b"ASIACIF1"
VERSION = 1
EXTENSION = ".asiacif"
TOPE_BYTES = 200 * 1024 * 1024          # por operación: con el 7B cargado quedan ~1,7 GB libres
MIN_CONTRASENA = 8
SAL, NONCE, LLAVE = 16, 12, 32
_CABECERA = struct.Struct(">8sBIBB16s12sH")
MAX_NOMBRE = 255


@dataclass(frozen=True)
class Parametros:
    memoria_kib: int
    pasadas: int
    carriles: int


@dataclass(frozen=True)
class Perfil:
    """Lo que se usa para cifrar y lo mínimo (y máximo) que se acepta al leer una cabecera."""
    parametros: Parametros
    minimo: Parametros
    maximo: Parametros


PRODUCCION = Perfil(Parametros(64 * 1024, 3, 4), Parametros(64 * 1024, 3, 1), Parametros(256 * 1024, 4, 8))
# Solo para las pruebas (monkeypatch de PERFIL): el código de producción nunca lo usa.
RAPIDO = Perfil(Parametros(8, 1, 1), Parametros(8, 1, 1), Parametros(256 * 1024, 4, 8))
PERFIL = PRODUCCION


class ErrorCifrado(Exception):
    """Algo que se le explica al usuario tal cual (nunca lleva la contraseña ni el contenido)."""


SIN_CONTRASENA = "Sin la contraseña no se puede abrir: nadie puede, tampoco Asia."
MALA_CLAVE = "No se pudo abrir: la contraseña no es la correcta o el archivo se alteró. " + SIN_CONTRASENA


# ------------------------------------------------------------ llave

def _contrasena(texto) -> bytes:
    if not isinstance(texto, str):
        raise ErrorCifrado("La contraseña tiene que ser texto.")

    # NFKC: la misma contraseña escrita con otro teclado o con acentos compuestos da la misma llave.
    return unicodedata.normalize("NFKC", texto).encode("utf-8")


def _llave(contrasena: str, sal: bytes, p: Parametros) -> bytes:
    return Argon2id(salt=sal, length=LLAVE, iterations=p.pasadas, lanes=p.carriles, memory_cost=p.memoria_kib) \
        .derive(_contrasena(contrasena))


def _comprobar(p: Parametros, perfil: Perfil):
    ok = (perfil.minimo.memoria_kib <= p.memoria_kib <= perfil.maximo.memoria_kib
          and perfil.minimo.pasadas <= p.pasadas <= perfil.maximo.pasadas
          and perfil.minimo.carriles <= p.carriles <= perfil.maximo.carriles)

    if not ok:
        raise ErrorCifrado("Los parámetros de la cabecera están fuera de lo que Asia acepta: no lo abro.")


def nombre_seguro(nombre) -> str:
    """El nombre del archivo original, sin carpetas ni nada que Windows trate distinto."""
    texto = str(nombre or "").replace("\\", "/").split("/")[-1].strip().rstrip(". ")
    sin_control = "".join(c for c in texto if c.isprintable())

    if not sin_control or sin_control in (".", "..") or ":" in sin_control or len(sin_control.encode("utf-8")) > MAX_NOMBRE \
            or any(c in sin_control for c in '<>"|?*'):
        raise ErrorCifrado("El nombre del archivo no es válido para guardar.")

    base = sin_control.split(".")[0].rstrip(" ").upper()

    if base in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$", *(f"COM{i}" for i in range(1, 10)),
                *(f"LPT{i}" for i in range(1, 10)), "COM\u00b9", "COM\u00b2", "COM\u00b3", "LPT\u00b9", "LPT\u00b2", "LPT\u00b3"}:
        raise ErrorCifrado("El nombre del archivo es un nombre reservado de Windows.")

    return sin_control


# ------------------------------------------------------------ bytes

def cifrar_bytes(datos: bytes, contrasena: str, nombre: str, *, perfil: Perfil | None = None) -> bytes:
    perfil = perfil or PERFIL

    if not isinstance(contrasena, str) or len(contrasena) < MIN_CONTRASENA:
        raise ErrorCifrado(f"La contraseña necesita al menos {MIN_CONTRASENA} caracteres.")

    if len(datos) > TOPE_BYTES:
        raise ErrorCifrado(_demasiado(len(datos)))

    _comprobar(perfil.parametros, perfil)
    nombre_b = nombre_seguro(nombre).encode("utf-8")
    sal, nonce = os.urandom(SAL), os.urandom(NONCE)
    p = perfil.parametros
    cabecera = _CABECERA.pack(MAGIC, VERSION, p.memoria_kib, p.pasadas, p.carriles, sal, nonce, len(nombre_b)) + nombre_b
    return cabecera + AESGCM(_llave(contrasena, sal, p)).encrypt(nonce, bytes(datos), cabecera)


def leer_cabecera(blob: bytes, *, perfil: Perfil | None = None) -> dict:
    """Lo que dice la cabecera (sin tocar la contraseña). Lanza ErrorCifrado si no es un archivo de Asia o si sus parámetros
    se salen de lo aceptado."""
    perfil = perfil or PERFIL

    if len(blob) < _CABECERA.size or blob[:len(MAGIC)] != MAGIC:
        raise ErrorCifrado("Eso no es un archivo cifrado por Asia.")

    magic, version, memoria, pasadas, carriles, sal, nonce, largo = _CABECERA.unpack_from(blob)

    if largo > MAX_NOMBRE:
        raise ErrorCifrado("La cabecera está dañada.")

    if version != VERSION:
        raise ErrorCifrado(f"Versión {version} del formato: esta Asia solo abre la {VERSION}.")

    fin = _CABECERA.size + largo

    if len(blob) < fin + 16:
        raise ErrorCifrado("El archivo está cortado: no lo abro.")

    p = Parametros(memoria, pasadas, carriles)
    _comprobar(p, perfil)

    try:
        nombre = blob[_CABECERA.size:fin].decode("utf-8")
    except UnicodeDecodeError:
        raise ErrorCifrado("La cabecera está dañada.") from None

    return {"parametros": p, "sal": sal, "nonce": nonce, "nombre": nombre, "fin": fin}


def _abrir(blob: bytes, cab: dict, contrasena: str) -> bytes | None:
    """Los datos si esa contraseña abre el archivo; None si no (contraseña distinta o algo alterado)."""
    try:
        llave = _llave(contrasena, cab["sal"], cab["parametros"])
        return AESGCM(llave).decrypt(cab["nonce"], bytes(blob[cab["fin"]:]), bytes(blob[:cab["fin"]]))
    except InvalidTag:
        return None


def descifrar_bytes(blob: bytes, contrasena: str, *, perfil: Perfil | None = None) -> tuple:
    """(datos, nombre original). ErrorCifrado con un solo mensaje si la contraseña es otra o si algo se alteró."""
    cab = leer_cabecera(blob, perfil=perfil)
    datos = _abrir(blob, cab, contrasena)

    if datos is None:
        raise ErrorCifrado(MALA_CLAVE)

    return datos, nombre_seguro(cab["nombre"])


def _demasiado(tamano) -> str:
    return (f"Pasa de {TOPE_BYTES // (1024 * 1024)} MB ({tamano // (1024 * 1024)} MB): no lo cifro aquí. Para algo así "
            "usa BitLocker o 7-Zip con AES-256.")


# ------------------------------------------------------------ archivos

def con_extension(ruta: Path) -> Path:
    return ruta.with_name(ruta.name + EXTENSION)


def _escribir_sin_pisar(destino: Path, datos: bytes):
    """Escribe `destino` solo si no existe (ni lo pisa un archivo que aparezca a mitad)."""
    if destino.exists() or destino.is_symlink():
        raise ErrorCifrado(f"Ya existe {destino.name}: no lo piso. Muévelo o bórralo tú.")

    fd, temporal = tempfile.mkstemp(dir=destino.parent, prefix=f".{destino.name}.", suffix=".tmp")

    try:
        with os.fdopen(fd, "wb") as f:
            f.write(datos)
            f.flush()
            os.fsync(f.fileno())

        try:
            os.link(temporal, destino)                # falla si ya existe: no hay carrera con un archivo nuevo
        except FileExistsError:
            raise ErrorCifrado(f"Ya existe {destino.name}: no lo piso. Muévelo o bórralo tú.") from None
        except OSError:                               # un sistema de archivos sin enlaces duros
            if destino.exists():
                raise ErrorCifrado(f"Ya existe {destino.name}: no lo piso. Muévelo o bórralo tú.") from None

            with open(destino, "xb") as f:                 # exclusivo: falla si aparece un archivo a mitad
                f.write(datos)
    finally:
        try:
            os.unlink(temporal)
        except OSError:
            pass


def _es_enlace(ruta: Path) -> bool:
    """Enlace simbólico o junction/punto de reanálisis de Windows (is_symlink no ve las junctions)."""
    try:
        if ruta.is_symlink():
            return True

        return bool(getattr(ruta.lstat(), "st_file_attributes", 0) & 0x400)
    except FileNotFoundError:
        return False
    except OSError:
        return True


def empaquetar(carpeta: Path) -> bytes:
    """Una carpeta como un zip en memoria (sin enlaces ni archivos que no se puedan leer); respeta el tope."""
    carpeta = Path(carpeta)
    buffer, total = io.BytesIO(), 0

    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for raiz, carpetas, archivos in os.walk(carpeta, followlinks=False):
            carpetas[:] = [d for d in carpetas if not _es_enlace(Path(raiz) / d)]

            for nombre in archivos:
                ruta = Path(raiz) / nombre

                if _es_enlace(ruta) or not ruta.is_file() or no_cifrar(ruta):
                    continue

                total += ruta.stat().st_size

                if total > TOPE_BYTES:
                    raise ErrorCifrado(_demasiado(total))

                z.write(ruta, ruta.relative_to(carpeta).as_posix())

    return buffer.getvalue()


@dataclass
class Resultado:
    destino: Path
    tamano: int
    nombre: str
    claro: int = 0          # el tamaño de lo que se cifró (o descifró), para la bitácora; `tamano` es el del .asiacif al cifrar


def cifrar_ruta(ruta, contrasena: str, *, perfil: Perfil | None = None) -> Resultado:
    """Cifra un archivo (o una carpeta, como zip) y deja `<nombre>.asiacif` al lado. Lo comprueba descifrando antes de
    decir que está listo; si no coincide, borra lo escrito. El original se queda."""
    ruta = Path(ruta)

    if _es_enlace(ruta):
        raise ErrorCifrado("Es un enlace: indica el archivo de verdad.")

    if ruta.is_dir():
        datos, nombre = empaquetar(ruta), ruta.name + ".zip"
    elif ruta.is_file():
        if ruta.stat().st_size > TOPE_BYTES:
            raise ErrorCifrado(_demasiado(ruta.stat().st_size))

        datos, nombre = ruta.read_bytes(), ruta.name
    else:
        raise ErrorCifrado("No encuentro ese archivo o carpeta.")

    blob = cifrar_bytes(datos, contrasena, nombre, perfil=perfil)
    destino = con_extension(ruta.with_name(nombre)) if ruta.is_dir() else con_extension(ruta)
    _escribir_sin_pisar(destino, blob)

    try:
        comprobado, _ = descifrar_bytes(destino.read_bytes(), contrasena, perfil=perfil)

        if comprobado != datos:
            raise ErrorCifrado("La comprobación no coincidió.")
    except (ErrorCifrado, OSError):
        destino.unlink(missing_ok=True)
        raise ErrorCifrado("No pude comprobar el archivo cifrado y lo quité; el original sigue igual.") from None

    return Resultado(destino, len(blob), nombre, len(datos))


def destino_libre(carpeta: Path, nombre: str) -> Path:
    """`nombre` en `carpeta`, o «nombre (descifrado).ext», «(descifrado 2)»… si ya existe: nunca pisa nada."""
    base = carpeta / nombre

    if not base.exists() and not base.is_symlink():
        return base

    pila = Path(nombre)

    for n in range(1, 100):
        etiqueta = "descifrado" if n == 1 else f"descifrado {n}"
        candidato = carpeta / f"{pila.stem} ({etiqueta}){pila.suffix}"

        if not candidato.exists() and not candidato.is_symlink():
            return candidato

    raise ErrorCifrado("Hay demasiadas copias descifradas al lado: bórralas o muévelas.")


def descifrar_ruta_con(ruta, candidatas, *, perfil: Perfil | None = None) -> tuple:
    """Prueba, en orden, las contraseñas de `candidatas` (un iterable que se lee de a una) hasta que una abra el archivo.
    Devuelve (Resultado, probadas), o (None, probadas) si ninguna sirvió. Asia no inventa candidatas: solo prueba las que le dan."""
    ruta = Path(ruta)

    if ruta.is_symlink() or not ruta.is_file():
        raise ErrorCifrado("No encuentro ese archivo cifrado.")

    if ruta.stat().st_size > TOPE_BYTES + 1024:
        raise ErrorCifrado(_demasiado(ruta.stat().st_size))

    blob = ruta.read_bytes()
    cab = leer_cabecera(blob, perfil=perfil)
    nombre, probadas = nombre_seguro(cab["nombre"]), 0

    for contrasena in candidatas:
        if not contrasena:                          # una entrada vacía no es una contraseña: no se prueba ni se cuenta
            continue

        probadas += 1
        datos = _abrir(blob, cab, contrasena)

        if datos is not None:
            destino = destino_libre(ruta.parent, nombre)
            _escribir_sin_pisar(destino, datos)
            return Resultado(destino, len(datos), nombre, len(datos)), probadas

    return None, probadas


def descifrar_ruta(ruta, contrasena: str, *, perfil: Perfil | None = None) -> Resultado:
    """Descifra `archivo.asiacif` a un archivo nuevo al lado. El .asiacif se queda."""
    hecho, _ = descifrar_ruta_con(ruta, [contrasena], perfil=perfil)

    if hecho is None:
        raise ErrorCifrado(MALA_CLAVE)

    return hecho


def leer_inicio(ruta, tope=64 * 1024) -> bytes:
    """Solo el principio del archivo (para leer la cabecera sin cargarlo entero)."""
    with open(ruta, "rb") as f:
        return f.read(tope)


def es_cifrado(ruta) -> bool:
    """True si el archivo empieza con la marca de Asia (lee solo 8 bytes)."""
    try:
        # Primero is_file: abrir «con.txt» o «nul» en Windows abriría el dispositivo y podría quedarse esperando.
        if not Path(ruta).is_file():
            return False

        with open(ruta, "rb") as f:
            return f.read(len(MAGIC)) == MAGIC
    except (OSError, ValueError):
        return False


# ------------------------------------------------------------ lo que no se cifra

def _protegidos(raiz: Path) -> tuple:
    """(carpetas, archivos) que Asia lee al arrancar o que son su código: cifrarlos la rompería. De memory/ solo los .json en uso y
    projects/ (las copias de memory/backups sí se pueden cifrar)."""
    memoria = raiz / "memory"
    carpetas = [raiz / ".git", raiz / "core", raiz / "providers", raiz / "tools", raiz / "test", raiz / "scripts",
                raiz / "skills", raiz / "config", memoria / "projects"]
    archivos = [raiz / "launcher.py", raiz / "main.py"]

    try:
        archivos += [p for p in memoria.glob("*.json")]
    except OSError:
        pass

    return carpetas, archivos


def no_cifrar(ruta, raiz=None) -> str:
    """Por qué NO se puede cifrar esa ruta, o "" si se puede. Se niega lo que Asia necesita para arrancar (configuración,
    memoria, código, .git) y también una carpeta que lo contenga. Para sacar un secreto de la configuración, el camino es
    sacarlo, no cifrar el archivo."""
    raiz = Path(raiz or paths.PROJECT_ROOT).resolve()

    try:
        destino = Path(ruta).resolve()
    except (OSError, RuntimeError):
        return "No puedo resolver esa ruta."

    if destino.name.lower().endswith(EXTENSION):
        return "Ya está cifrado (es un .asiacif)."

    if ".git" in (p.lower() for p in destino.parts):
        return "Es de .git: cifrarlo rompería el repositorio."

    carpetas, archivos = _protegidos(raiz)

    if destino == raiz or raiz.is_relative_to(destino):
        return "Contiene todo Asia: cifrarla impediría que arranque."

    memoria = raiz / "memory"

    if destino == memoria or memoria.is_relative_to(destino):
        return "memory/ trae la memoria que Asia lee al arrancar: cifrarla la rompería. Las copias de memory/backups sí se pueden cifrar."

    for carpeta in carpetas:
        if destino == carpeta or destino.is_relative_to(carpeta) or carpeta.is_relative_to(destino):
            return (f"{carpeta.name}/ es código o memoria que Asia lee al arrancar: cifrarlo la rompería. "
                    "Si lo que quieres es sacar un secreto de la configuración, sácalo del archivo.")

    for archivo in archivos:
        if destino == archivo or archivo.is_relative_to(destino):
            return (f"{archivo.name} lo lee Asia al arrancar: cifrarlo la rompería. Si hay una clave dentro, "
                    "sácala del archivo (a una variable de entorno o a Windows) en vez de cifrarlo.")

    return ""
