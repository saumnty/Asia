"""Opcional: la app de Asia en una ventana propia (pywebview) en vez del navegador. Solo carga la dirección local del
servicio (127.0.0.1); pywebview no se instala solo (scripts/x2/instalar_pywebview.ps1). Sin él, dice qué falta."""
import sys

from core.x2 import servidor as sv


def abrir(puerto=sv.PUERTO, modulo=None) -> str:
    try:
        webview = modulo or __import__("webview")
    except ImportError:
        return "Falta pywebview: .\\scripts\\x2\\instalar_pywebview.ps1 -Si (o usa /escritorio, que abre tu navegador)."

    webview.create_window("Asia", f"http://{sv.DIRECCION}:{puerto}/", width=1000, height=680)
    webview.start()
    return ""


if __name__ == "__main__":
    mensaje = abrir()
    print(mensaje) if mensaje else None
    sys.exit(1 if mensaje else 0)
