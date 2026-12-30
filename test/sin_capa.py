"""Simulación, en Windows, de una Asia sin su capa de Windows (ASIA_SIN_CAPA_WINDOWS=1). La activa test/conftest.py.

Lo que hace, solo para el código de Asia y sus pruebas (las bibliotecas siguen viendo Windows, o se romperían ellas):
- core/plataforma dice que no hay Windows;
- importar msvcrt, winreg, winsound, pywin32… falla con ImportError, y ctypes no tiene windll, WinDLL ni compañía;
- os.startfile no existe y lanzar powershell, explorer, arp… falla como si no estuvieran.

NO es Linux: rutas con «\\», unidades, mayúsculas, codificación, saltos de línea, permisos de archivo, señales y todo lo
que mira os.name siguen siendo los de Windows. Que pase aquí no demuestra que pase en Linux (docs/MULTIPLATAFORMA.md).
"""
import builtins
import ctypes
import importlib
import os
import sys
import types
from pathlib import Path

VARIABLE = "ASIA_SIN_CAPA_WINDOWS"
RAIZ = Path(__file__).resolve().parent.parent
DE_ASIA = {"core", "tools", "providers", "memory", "config", "launcher"}
# Usan ctypes para reglas de procesos y de archivos (os.name), no de la capa: el job object que mata a los hijos y los
# otros nombres de un archivo con enlaces duros. En Linux tienen su propia rama, que aquí no se puede correr.
EXENTOS = {"core.maraton.aislamiento", "core.permissions.enlaces"}
MODULOS = {"msvcrt", "winreg", "winsound", "comtypes", "pythoncom", "pywintypes", "win32api", "win32gui",
           "win32con", "win32com", "win32process", "win32event", "win32file", "win32clipboard", "pywinauto", "pycaw"}
DE_CTYPES = ("windll", "oledll", "WinDLL", "OleDLL", "WINFUNCTYPE", "WinError", "FormatError", "GetLastError",
             "get_last_error", "set_last_error", "HRESULT")
PROGRAMAS = {"powershell.exe", "powershell", "pwsh.exe", "pwsh", "explorer.exe", "explorer", "arp.exe", "arp", "reg.exe", "reg", "schtasks.exe", "schtasks", "netsh.exe", "netsh"}
activa = False


def pedida() -> bool:
    return os.environ.get(VARIABLE, "").strip() not in ("", "0")


def _es_de_asia(quien: str) -> bool:
    primero = quien.split(".")[0]
    return quien not in EXENTOS and (primero in DE_ASIA or primero == "test" or primero.startswith("test_"))


def _ctypes_de_linux():
    falso = types.ModuleType("ctypes")
    falso.__dict__.update({n: v for n, v in vars(ctypes).items() if n not in DE_CTYPES})
    return falso


def _vigila_programas(evento, args):
    if evento == "subprocess.Popen":
        orden = args[1]
        programa = args[0] or (orden.split(" ")[0] if isinstance(orden, str) else (list(orden) or [""])[0])

        if os.path.basename(os.fsdecode(programa)).strip('"').lower() in PROGRAMAS:
            raise FileNotFoundError(f"sin la capa de Windows no existe {os.fsdecode(programa)}")


def activar():
    """Antes de importar nada más de Asia. No se puede deshacer: vale para todo el proceso."""
    global activa

    if activa or sys.platform != "win32":       # en Linux de verdad no hay nada que simular
        return

    from core import plataforma

    plataforma.SIN_CAPA = activa = True
    importar, por_nombre = builtins.__import__, importlib.import_module
    reales = {n: sys.modules.get(n) for n in MODULOS}

    def vetado(nombre) -> bool:
        primero = nombre.split(".")[0]
        # Uno puesto a mano por una prueba (un doble) sí vale.
        return primero in MODULOS and sys.modules.get(primero) is reales[primero]

    def con_veto(name, globals=None, locals=None, fromlist=(), level=0):
        if level == 0 and _es_de_asia((globals or {}).get("__name__") or ""):
            if vetado(name):
                raise ModuleNotFoundError(f"No module named '{name}' (sin la capa de Windows)", name=name)

            modulo = importar(name, globals, locals, fromlist, level)
            return _ctypes_de_linux() if modulo is ctypes else modulo

        return importar(name, globals, locals, fromlist, level)

    def por_nombre_con_veto(nombre, package=None):
        if _es_de_asia(sys._getframe(1).f_globals.get("__name__") or "") and vetado(nombre):
            raise ModuleNotFoundError(f"No module named '{nombre}' (sin la capa de Windows)", name=nombre)

        return por_nombre(nombre, package)

    builtins.__import__ = con_veto
    importlib.import_module = por_nombre_con_veto
    del os.startfile
    sys.addaudithook(_vigila_programas)
