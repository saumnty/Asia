"""Los otros nombres de un archivo con enlaces duros.

Un enlace duro es el mismo archivo con otro nombre: por él se lee un secreto o se cambia un protegido. Buscar
esos nombres recorriendo carpetas obliga a elegir cuáles (antes, solo la raíz de cada una). Windows sabe
decirlos todos: FindFirstFileNameW lista cada nombre del archivo en su unidad, esté donde esté.

Fuera de Windows no hay esa consulta: se recorren las carpetas dadas, con tope. En los dos casos, si no se
pueden saber todos, `otros_nombres` devuelve None y quien llama no debe dar el archivo por inofensivo.
"""
import os
from pathlib import Path

WINDOWS = os.name == "nt"
MAX_ENTRADAS = 200_000          # fuera de Windows: más que esto y no se sabe
ERROR_HANDLE_EOF, ERROR_MORE_DATA = 38, 234


def nombres_en_windows(ruta: Path) -> list:
    """Todas las rutas del archivo en su unidad (la dada incluida). OSError si Windows no responde."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    primero = kernel32.FindFirstFileNameW
    primero.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR]
    primero.restype = wintypes.HANDLE
    siguiente = kernel32.FindNextFileNameW
    siguiente.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR]
    siguiente.restype = wintypes.BOOL
    cerrar = kernel32.FindClose
    cerrar.argtypes = [wintypes.HANDLE]

    largo = wintypes.DWORD(32768)       # el máximo de una ruta de Windows: no hace falta reintentar
    bufer = ctypes.create_unicode_buffer(largo.value)
    handle = primero(str(ruta), 0, ctypes.byref(largo), bufer)

    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())

    unidad = os.path.splitdrive(str(ruta))[0]
    nombres = []

    try:
        while True:
            nombres.append(Path(unidad + bufer.value))
            largo = wintypes.DWORD(32768)

            if not siguiente(handle, ctypes.byref(largo), bufer):
                error = ctypes.get_last_error()
                if error == ERROR_HANDLE_EOF:
                    return nombres
                raise ctypes.WinError(error)
    finally:
        cerrar(handle)


def _no_se_sabe(error: OSError):
    """Una carpeta que no se puede abrir: la lista quedaría incompleta (una que no existe no esconde nada)."""
    if not isinstance(error, FileNotFoundError):
        raise error


def _recorriendo(ruta: Path, carpetas) -> list:
    nombres, vistas = [ruta], 0

    for carpeta in carpetas:
        for actual, subcarpetas, archivos in os.walk(carpeta, onerror=_no_se_sabe):
            subcarpetas[:] = [s for s in subcarpetas if s != ".git"]
            vistas += len(subcarpetas) + len(archivos)

            if vistas > MAX_ENTRADAS:
                raise OSError("demasiados archivos para buscar los otros nombres")

            for archivo in archivos:
                candidato = Path(actual) / archivo
                if candidato != ruta and candidato.is_file() and os.path.samefile(ruta, candidato):
                    nombres.append(candidato)

    return nombres


def otros_nombres(ruta: Path, carpetas=()) -> list | None:
    """Los demás nombres de `ruta` (ya resuelta); [] si no tiene; None si no se pueden saber."""
    try:
        enlaces = ruta.stat().st_nlink

        if enlaces < 2:
            return []

        nombres = nombres_en_windows(ruta) if WINDOWS else _recorriendo(ruta, carpetas)
        # Las carpetas dadas pueden contenerse unas a otras: el mismo nombre no cuenta dos veces.
        nombres = list({os.path.normcase(str(n)): n for n in nombres}.values())
        otros = [n for n in nombres if os.path.normcase(str(n)) != os.path.normcase(str(ruta))]

        # Faltan nombres: en Windows, algo no cuadra (otra unidad montada en una carpeta, p. ej.); fuera de Windows, hay
        # uno en una carpeta que no se recorrió. En los dos casos no se sabe con qué está enlazado.
        if len(nombres) < enlaces or (WINDOWS and not all(os.path.samefile(ruta, n) for n in otros)):
            return None

        return otros
    except OSError:
        return None
