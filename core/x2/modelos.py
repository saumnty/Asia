"""/modelos recomendar [code|chat|intent]: qué modelos locales caben en este equipo (core/model_explorer.py).

Solo lee el hardware (psutil, nvidia-smi y el disco; si alguno falta, lo dice y sigue). No descarga nada, no toca la
configuración ni llama a Ollama. Los tamaños salen de un catálogo escrito a mano: van marcados «sin verificar».
"""
import shutil

from core import model_explorer, paths
from core.permissions import LEER, Request
from core.x2.comun import puerta

USO = "Uso: /modelos recomendar [code|chat|intent]. No descarga nada."
USOS = ("code", "chat", "intent")
MAXIMO = 8
CLAVES = ("model_catalog", "model_explorer", "ollama_num_ctx", "ollama_model_options")
MODOS = {"gpu_completa": "entero en la GPU", "parcial": "parte en GPU, parte en RAM", "cpu": "solo CPU"}


def comando_modelos(brain, resto, engine, ask) -> str:
    partes = resto.lower().split()

    if not partes or partes[0] != "recomendar" or len(partes) > 2 or partes[1:] and partes[1] not in USOS:
        return USO

    paso = puerta(brain.settings, engine, Request("modelos", "leer", str(paths.CONFIG_DIR / "defaults.json"), nivel=LEER,
                                                  origen="modelos"), ask)

    if not paso:
        return paso.motivo

    # Los ajustes de Brain solo tienen get(); core/model_explorer.py espera un dict.
    settings = {k: v for k in CLAVES if (v := brain.settings.get(k)) is not None}

    if not settings.get("model_catalog") or not settings.get("model_explorer"):
        return "Falta el catálogo de modelos (model_catalog y model_explorer en config/defaults.json)."

    detectar = getattr(brain, "detectar_hardware", None) or model_explorer.detect_hardware
    hw = detectar()
    recomendados = model_explorer.recommend(hw, settings.get("model_catalog"), settings=settings,
                                            uso=partes[1] if partes[1:] else None)
    return texto(hw, recomendados, _disco(brain))


def _disco(brain):
    """GB libres donde está Asia, o None si no se puede saber."""
    try:
        return getattr(brain, "disco_libre", None) or shutil.disk_usage(paths.PROJECT_ROOT).free / model_explorer.GIB
    except (OSError, AttributeError):
        return None


def texto(hw, recomendados, disco) -> str:
    gpu = f"{hw.gpu_nombre or 'GPU'}, {hw.vram_total_gb:.1f} GB" if hw.vram_total_gb else "sin GPU NVIDIA detectada"
    libre = "?" if hw.ram_libre_gb is None else f"{hw.ram_libre_gb:.1f}"
    lineas = [f"Equipo: {gpu} · RAM {hw.ram_total_gb:.1f} GB ({libre} libre) · disco libre "
              f"{'?' if disco is None else format(disco, '.0f')} GB"]

    if hw.fuentes.get("ram") == "ninguna":
        lineas.append("Aviso: no pude leer la RAM; la recomendación no es fiable.")

    if hw.fuentes.get("vram") == "ninguna":
        lineas.append("Aviso: no pude leer la GPU (nvidia-smi); calculo como si no hubiera.")

    if not recomendados:
        return chr(10).join(lineas + ["Ningún modelo del catálogo cabe en este equipo."])

    lineas.append(f"Caben (tamaños sin verificar), los {min(MAXIMO, len(recomendados))} primeros:")

    for r in recomendados[:MAXIMO]:
        avisos = []

        if r.lento:
            avisos.append("lento")

        # La regla de «cabe» usa la RAM total; lo libre ahora puede ser mucho menos.
        if hw.ram_libre_gb is not None and r.ram_gb > hw.ram_libre_gb:
            avisos.append("ahora no hay RAM libre bastante: cierra programas")

        lineas.append(f"- {r.modelo} {r.cuantizacion}: {MODOS.get(r.modo, r.modo)}; GPU {r.vram_gb:.1f} GB, "
                      f"RAM {r.ram_gb:.1f} GB, contexto {r.num_ctx}" + (f" ({'; '.join(avisos)})" if avisos else ""))

    lineas.append("No descargué nada. Comprueba el tamaño en ollama.com antes de bajar un modelo.")
    return chr(10).join(lineas)
