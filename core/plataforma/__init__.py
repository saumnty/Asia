"""La capa de plataforma: la única pregunta «¿hay Windows debajo?» y lo que solo sabe hacer Windows.

es_windows() es para lo que Asia USA de Windows (ventanas, apps, PowerShell, avisos, tecla, arp, registro). Fuera de
Windows esas funciones no están y lo dicen: devuelven vacío, False o un error claro; nunca «sí» ni «hecho».

Lo que depende del sistema de archivos o de los procesos (rutas, mayúsculas, matar un árbol de procesos) sigue mirando
os.name donde está: no es una función que falte, son reglas distintas. Ahí están los permisos: no pasan por aquí, para
que nada de esta capa (ni la simulación de las pruebas) los pueda aflojar.

Detalle y lo que queda atado a Windows: docs/MULTIPLATAFORMA.md.
"""
import sys

# Solo lo pone test/conftest.py (pruebas en Windows como si no hubiera capa). A propósito no se lee del entorno aquí:
# una variable del sistema no puede cambiar cómo se porta Asia de verdad.
SIN_CAPA = False


class SinCapa(OSError):
    """Se pidió algo que solo está hecho para Windows."""


def es_windows() -> bool:
    return sys.platform == "win32" and not SIN_CAPA


def nombre() -> str:
    """"win32", "linux", "darwin"…; con la capa simulada como ausente, "linux"."""
    return "linux" if SIN_CAPA and sys.platform == "win32" else sys.platform


def _capa():
    from core.plataforma import windows

    return windows


def zona_horaria() -> str:
    """El nombre interno de la zona de Windows; "" si no se sabe."""
    return _capa().zona_horaria() if es_windows() else ""


def app_paths(nombre_exe: str) -> list:
    """Lo que dicen las "App Paths" del registro para nombre_exe; [] fuera de Windows."""
    return _capa().app_paths(nombre_exe) if es_windows() else []


def abrir(programa: str, carpeta: str) -> None:
    """Abre un programa o una dirección ("spotify:") en `carpeta`, sin shell."""
    if not es_windows():
        raise SinCapa("abrir apps solo está hecho para Windows")

    _capa().abrir(programa, carpeta)


def notificar(titulo: str, texto: str) -> bool:
    """Una notificación del sistema; False si no se pudo. El texto llega ya limpio."""
    return _capa().notificar(titulo, texto) if es_windows() else False


def tabla_arp(tope_segundos: float) -> bytes:
    """La salida de `arp -a` tal cual; b"" si no se pudo. No manda nada a ningún aparato."""
    return _capa().tabla_arp(tope_segundos) if es_windows() else b""
