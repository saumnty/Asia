"""Tiempos de una sesión real con --timing (Ollama de verdad).

Corre en una sola sesión interactiva, como un uso normal, los mensajes de
la medición: así se ve si el prompt del IntentEngine se reutiliza (caché de
Ollama) de un mensaje al siguiente.

    .venv\\Scripts\\python.exe test\\manual\\check_speed.py
    .venv\\Scripts\\python.exe test\\manual\\check_speed.py --sin-archivo

--sin-archivo omite "explica @ROADMAP.md" (la más larga: unos 3 minutos).
--escritura S simula S segundos tecleando cada mensaje: se le pasa el texto a
la precarga anticipada del modelo de código (core/early_load.py), como hace
prompt_toolkit mientras se escribe, y se espera S antes de mandarlo.
Al final imprime una tabla con la línea de tiempos de cada mensaje.
"""
import argparse
import io
import subprocess
import sys
import time
from contextlib import redirect_stderr
from pathlib import Path

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from config.settings_manager import SettingsManager
from core.paths import PROJECT_ROOT
from core.session import Session

Session.set_paths(project_root=PROJECT_ROOT, user_cwd=ROOT)

import launcher
from core import programas
from core.brain import Brain
from core.timing import SETTING
from providers.ollama_provider import make_repeatable

MESSAGES = ["hola", "qué es un grafo bipartito", "si", "explica @ROADMAP.md"]


class Tee(io.StringIO):
    """Guarda stderr y lo sigue mostrando."""

    def write(self, text):
        sys.__stderr__.write(text)
        return super().write(text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sin-archivo", action="store_true", help='omite "explica @ROADMAP.md"')
    parser.add_argument("--mensajes", nargs="+", help="mensajes en lugar de los de siempre")
    parser.add_argument("--descargar", action="store_true",
                        help="descarga el modelo del IntentEngine antes de empezar (ollama stop), como al encender")
    parser.add_argument("--espera", type=float, default=0,
                        help="segundos antes del primer mensaje (lo que tarda en escribirse)")
    parser.add_argument("--escritura", type=float, default=0,
                        help="segundos tecleando cada mensaje, con la precarga anticipada viéndolo")
    args = parser.parse_args()

    messages = args.mensajes or [m for m in MESSAGES if not (args.sin_archivo and m.startswith("explica @"))]
    SettingsManager.set_overrides({**SettingsManager.overrides, SETTING: True})
    make_repeatable()

    if args.descargar:
        ollama = programas.buscar("ollama")

        if not ollama:
            raise SystemExit("check_speed: no encuentro ollama en el PATH")

        subprocess.run([ollama, "stop", SettingsManager().get("intent_model")], check=False)

    lines = iter([*messages, "salir"])
    first = [True]
    err = Tee()
    brain = Brain()

    def read(prompt):
        print(prompt, end="")

        if first[0] and args.espera:
            time.sleep(args.espera)

        first[0] = False
        line = next(lines)

        if args.escritura and line != "salir":
            brain.early_load.typing(line)
            time.sleep(args.escritura)

        return line

    with redirect_stderr(err):
        launcher.interactive_mode(brain, read=read)

    timings = [line for line in err.getvalue().splitlines() if line.startswith("[tiempos]")]

    print("\n\n=== Resumen")
    for message, line in zip(messages, timings):
        print(f"{message!r}\n  {line}")

    if len(timings) != len(messages):
        print(f"(faltan líneas de tiempos: {len(timings)} de {len(messages)})")


if __name__ == "__main__":
    main()
