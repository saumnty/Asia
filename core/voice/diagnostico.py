"""Diagnóstico de la voz (solo con --timing o «/tiempos»): una línea JSON por respuesta en logs/voz_diagnostico.jsonl.

Sirve para ver en qué etapa se va el tiempo cuando una respuesta larga con --voz tarda de más (el cuelgue de
«di Te amo lo más alargado posible», que no se ha podido reproducir): generación, troceo, síntesis y reproducción.
**Sin contenido:** solo segundos y conteos, nunca el texto de la respuesta ni de la pregunta. No cambia el comportamiento:
si no se puede escribir, no pasa nada.
"""
import json
import time
from datetime import datetime

from core.paths import LOGS_DIR

ARCHIVO = "voz_diagnostico.jsonl"


def redondea(valor):
    return None if valor is None else round(float(valor), 3)


def desde(inicio, momento):
    return None if momento is None or inicio is None else redondea(momento - inicio)


def intencion(timings) -> dict:
    """En qué se fue la etapa «intención». clasificacion: el modelo leyendo el prompt y escribiendo; carga: cargar
    el modelo; espera: el resto de la etapa (descargar otros, cola de Ollama, conexión)."""
    total = getattr(timings, "intent", None)
    call = getattr(timings, "intent_call", None)
    load = getattr(call, "load", None)
    parts = [v for v in (getattr(call, "prompt_eval", None), getattr(call, "eval", None)) if v is not None]
    classify = sum(parts) if parts else None
    waited = None if total is None or call is None else max(total - (load or 0) - (classify or 0), 0)

    return {
        "intencion_s": redondea(total),
        "intencion_ollama_s": redondea(getattr(timings, "intent_request", None)),
        "intencion_descarga_otros_s": redondea(getattr(timings, "intent_unload", None)),
        "intencion_carga_s": redondea(load),
        "intencion_clasificacion_s": redondea(classify),
        "intencion_espera_s": redondea(waited),
        # Antes de la intención: esperar a que qwen3 vuelva tras haber usado el 7B.
        "espera_restauracion_s": redondea(getattr(timings, "restore_wait", None)),
    }


def registro(timings, reading, momento, ahora=None) -> dict:
    """Los números de una respuesta. momento: «turno» (la respuesta ya está en pantalla) o «lectura» (la voz terminó)."""
    ahora = time.perf_counter() if ahora is None else ahora
    llamadas = timings.calls if timings is not None else []
    inicio = timings.start if timings is not None else None
    error = getattr(reading, "error", None)

    return {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "momento": momento,
        "etapas": {
            **intencion(timings),
            "generacion_s": redondea(sum(c.seconds for c in llamadas)) if llamadas else None,
            "respuesta_en_pantalla_s": desde(inicio, getattr(timings, "answered", None)),
            "troceo_s": redondea(reading.split_seconds),
            "sintesis_s": redondea(reading.tts_seconds),
            "sintesis_max_s": redondea(reading.tts_max_seconds),
            "reproduccion_s": redondea(reading.play_seconds),
            "reproduccion_max_s": redondea(reading.play_max_seconds),
            "audio_s": redondea(reading.audio_seconds),
        },
        "hitos": {
            "primer_tramo_s": desde(inicio, reading.first_piece_at),
            "primer_audio_s": desde(inicio, getattr(timings, "first_audio", None)),
            "lectura_terminada_s": desde(inicio, reading.finished_at),
            "ahora_s": desde(inicio, ahora),
        },
        "conteos": {
            "tramos_a_voz": reading.pieces_said,
            "tramos_sintetizados": reading.synth_count,
            "tramos_reproducidos": len(reading.spoken),
            "caracteres_a_voz": reading.said_chars,
            "caracteres_recibidos": reading.raw_chars,
        },
        "estado": {
            "recortada": bool(reading.truncated),
            "parada": reading.stopped.is_set(),
            "terminada": reading.done.is_set(),
            # Solo el nombre de la clase del fallo: su mensaje podría llevar texto.
            "error": type(error).__name__ if error is not None else None,
        },
    }


def anota(timings, reading, momento, ruta=None) -> bool:
    """Añade la línea al archivo. False si no se pudo (nunca lanza)."""
    try:
        ruta = ruta or LOGS_DIR / ARCHIVO
        ruta.parent.mkdir(parents=True, exist_ok=True)

        with ruta.open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(registro(timings, reading, momento), ensure_ascii=False) + "\n")

        return True
    except Exception:
        return False
