"""Z5 · traducción en vivo, prueba por etapas. SIMULADA por defecto (sin Whisper, sin Ollama, sin audio real).
Con --real y --audio <archivo.wav en inglés, 16 kHz mono 16 bits> usa Whisper local (en inglés) y qwen3 local de verdad.
--timing enseña la latencia por etapa. Nada se guarda: ni audio ni texto. No toca settings.json.
Uso: scripts\\x2\\probar_traduccion_vivo.ps1 [--timing] [--real --audio ruta.wav]"""
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core.voice import vivo  # noqa: E402
from core.voice.audio import FRAME, SAMPLE_RATE  # noqa: E402
from core.x2 import traduccion_vivo as tv  # noqa: E402

for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

FRASES = ["Welcome everyone, today we are going to talk about the new budget.",
          "The main goal is to reduce costs without losing quality."]
TRADUCCIONES = {FRASES[0]: "Bienvenidos todos, hoy vamos a hablar del nuevo presupuesto.",
                FRASES[1]: "El objetivo principal es reducir costos sin perder calidad."}


def audio_simulado():
    """Dos tramos de «voz» (ruido de energía) separados por silencio: 16 kHz, en tramos de FRAME muestras."""
    voz = (np.random.default_rng(1).standard_normal(SAMPLE_RATE * 2) * 0.1).astype(np.float32)
    silencio = np.zeros(SAMPLE_RATE, dtype=np.float32)
    todo = np.concatenate([voz, silencio, voz, silencio])

    for i in range(0, len(todo) - FRAME + 1, FRAME):
        yield todo[i:i + FRAME]


def simulados():
    fila = iter(FRASES)

    def oir(audio):
        time.sleep(0.05)
        return next(fila)

    def traducir(prompt):
        time.sleep(0.05)
        return next(t for original, t in TRADUCCIONES.items() if original in prompt)

    return oir, traducir


def main(argv) -> int:
    timing, real = "--timing" in argv, "--real" in argv
    audio = argv[argv.index("--audio") + 1] if "--audio" in argv and argv.index("--audio") + 1 < len(argv) else ""

    if real and not audio:
        print("Con --real hace falta --audio <archivo.wav> (inglés, 16 kHz, mono, 16 bits).")
        return 3

    if real:
        from config.settings_manager import SettingsManager
        from core.voice.stt import FasterWhisperSTT
        from core.voice.session import VoiceSession

        ajustes = SettingsManager()
        print("Aviso: esto carga Whisper (CPU) y qwen3 (Ollama) a la vez. Cierra otras cosas pesadas.")
        sesion = VoiceSession(ajustes)
        oir = tv.transcribir_ingles(sesion.stt if hasattr(sesion, "stt") else FasterWhisperSTT(sesion.config))
        traducir = tv.chat_local(ajustes)
        frames = vivo.tramos_de_wav(audio)
    else:
        oir, traducir = simulados()
        frames = audio_simulado()
        print("(simulado: sin Whisper, sin Ollama y sin audio real)")

    t = tv.Traduccion(oir, traducir, print, timing)
    t.corre(frames)
    print(t.resumen_timing() if timing else f"{len(t.subtitulos)} subtítulos.")
    ok = len(t.subtitulos) >= 1
    print("OK" if ok else "No salió ningún subtítulo: mira el audio.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
