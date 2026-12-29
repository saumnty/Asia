"""La app de Asia en su propia ventana (2.x, solo con asia_2_x): el «modo app» de Edge o de Chrome (`--app=…`), que ya
están en tu computadora. Sin ninguno de los dos, tu navegador de siempre. Nada se instala."""
import os
import subprocess
import webbrowser

# Edge primero; Chrome solo si no está.
CANDIDATOS = (("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe"))
CARPETAS = ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")


def buscar(entorno=None, existe=os.path.isfile) -> str | None:
    """La ruta completa de Edge o Chrome en sus carpetas de instalación (nunca por PATH), o None."""
    entorno = os.environ if entorno is None else entorno

    for partes in CANDIDATOS:
        for variable in CARPETAS:
            base = entorno.get(variable)

            if base and existe(ruta := os.path.join(base, *partes)):
                return ruta

    return None


def abrir(url, *, encontrar=buscar, lanzar=subprocess.Popen, navegador=webbrowser.open) -> str:
    """"ventana" (modo app), "navegador" (como antes) o "" si no se pudo abrir nada."""
    exe = encontrar()

    if exe:
        try:
            lanzar([exe, f"--app={url}"])
            return "ventana"
        except OSError:
            pass

    return "navegador" if navegador(url) else ""
