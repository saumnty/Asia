"""Resultado verificado al abrir una app (2.x, flag asia_2_x): después de lanzarla, mira si su ventana apareció.

Solo mira ventanas (core/hide_windows.py: visibles, sin títulos ni contenido) con el mismo criterio que Z4; no lee, no
escribe, no cambia permisos y no sale a la red. Si no sabe identificar la app (una dirección como "spotify:", una
terminal, el Explorador, una app que Windows mete en otro marco), dice lo de siempre, sin afirmar nada.
"""
import re

from core import hide_windows as hw

ESPERA_S = 6.0
PASO_S = 0.4
# Apps cuya ventana no es la del .exe que se lanza (Windows abre otro proceso): no se verifican.
SIN_VERIFICAR = frozenset({"calc.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "wt.exe", "mspaint.exe", "snippingtool.exe"})
APPS_FOLDER = re.compile(r"^\s*(?:explorer(?:\.exe)?\s+)?shell:AppsFolder[/\\](?P<id>[^\s!]+)(?:!\S*)?\s*$", re.IGNORECASE)
NUEVA, YA_ESTABA, NO_VISTA = "nueva", "ya_estaba", "no_vista"


def identidad(comando: str, buscar_programa):
    """("exe", "chrome.exe") o ("paquete", "spotifyab.spotifymusic"), o None si no se puede saber qué ventana es.
    buscar_programa(comando) da la ruta del programa (tools.app_tool.target_of)."""
    comando = str(comando or "")
    paquete = APPS_FOLDER.match(comando)

    if paquete:
        nombre = paquete.group("id").split("_")[0].lower()
        return ("paquete", nombre) if nombre else None

    ruta = buscar_programa(comando)

    if not ruta:
        return None

    exe = hw.exe_name(ruta)

    if not exe.endswith(".exe") or exe in SIN_VERIFICAR or exe in hw.ALWAYS_EXCLUDED:
        return None

    return ("exe", exe)


def _es(ventana, quien) -> bool:
    tipo, valor = quien

    if tipo == "exe":
        return ventana.exe == valor or ventana.app == valor

    return ventana.app.startswith(hw.AUMID_PREFIX + valor) or valor in ventana.path.lower()


def ventanas(api, quien) -> set:
    """Los HWND de las ventanas de la app, a la vista o minimizadas."""
    return {w.hwnd for w in hw.list_windows(api)[0] if _es(w, quien)}


def esperar(api, quien, antes: set, espera: float = ESPERA_S, paso: float = PASO_S) -> str:
    """NUEVA (apareció una ventana que no estaba), YA_ESTABA (no hay nueva, pero la app ya tenía ventanas) o NO_VISTA."""
    for _ in range(max(int(espera / paso), 1)):
        if ventanas(api, quien) - antes:
            return NUEVA

        api.sleep(paso)

    return NUEVA if ventanas(api, quien) - antes else (YA_ESTABA if antes else NO_VISTA)


def mensaje(shown: str, resultado: str, espera: float = ESPERA_S) -> str:
    if resultado == NUEVA:
        return f"Abrí {shown}: su ventana ya está a la vista."

    if resultado == YA_ESTABA:
        return f"Lancé {shown}; ya tenía ventanas abiertas y no vi una nueva (puede haber usado la que estaba)."

    return f"Lancé {shown}, pero no vi su ventana en {int(espera)} s. Puede tardar; si no aparece, dímelo."
