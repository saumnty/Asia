"""Dónde se va el tiempo de IntentEngine.detect, con Whisper y Piper cargados y Ollama real.

uso: medir_tramos.py [repeticiones]
Escenarios: reposo | despues_de_whisper | despues_de_piper | durante_piper | pausa_8s
(pausa_8s: la conexión HTTP lleva más de 5 s inactiva, como entre dos turnos de voz).
Requiere Ollama con el modelo de intención y las voces de data/ (no es parte de pytest).
"""
import json
import statistics
import sys
import threading
import time

import numpy as np

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from config.settings_manager import SettingsManager  # noqa: E402
from core import intent_engine as module  # noqa: E402
from core.voice import build_stt, build_tts  # noqa: E402

RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 5
PHRASES = ["Explica el archivo ROADMAP.", "Resume el archivo contexto.", "¿Qué es un grafo bipartito?",
           "Hola Asia, cómo estás", "Muestra el proyecto activo"]

settings = SettingsManager()
stt, tts = build_stt(settings), build_tts(settings)
t = time.perf_counter()
stt.warm()
tts.load()
audio, rate = tts.synthesize("Explica el archivo ROADMAP a fondo, por favor, y dime qué contiene.")
print(f"cargado Whisper + Piper en {time.perf_counter() - t:.1f} s; audio de prueba {len(audio) / rate:.1f} s")
speech16 = np.interp(np.linspace(0, len(audio), int(len(audio) * 16000 / rate)), np.arange(len(audio)), audio).astype(np.float32)

engine = module.IntentEngine()
engine.warm()

parts = {}


def timed(name, fn):
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            parts[name] = parts.get(name, 0) + time.perf_counter() - start
    return wrapper


module.unload_others = timed("unload_others (ps)", module.unload_others)
module.ollama_options = timed("ollama_options", module.ollama_options)
module.think_kwargs = timed("think_kwargs (show)", module.think_kwargs)
module.interruptible_call = timed("interruptible_call (todo)", module.interruptible_call)
module.json.loads = timed("json.loads", json.loads)
real_chat = engine.client.chat
metrics = {}


def chat(**kwargs):
    start = time.perf_counter()
    response = real_chat(**kwargs)
    parts["HTTP chat"] = parts.get("HTTP chat", 0) + time.perf_counter() - start
    metrics["ollama"] = (response.get("total_duration", 0) / 1e9, response.get("load_duration", 0) / 1e9,
                         response.get("prompt_eval_duration", 0) / 1e9, response.get("eval_duration", 0) / 1e9,
                         response.get("eval_count", 0))
    return response


engine.client.chat = chat


def one(scenario, phrase):
    parts.clear()
    helper = None

    if scenario == "pausa_8s":
        time.sleep(8)
    elif scenario == "despues_de_whisper":
        stt.transcribe(speech16)
    elif scenario == "despues_de_piper":
        tts.synthesize("Esta es una respuesta larga de la voz para dejar la CPU caliente, con varias frases seguidas.")
    elif scenario == "durante_piper":
        helper = threading.Thread(target=lambda: [tts.synthesize("Otra frase larga que Piper está sintetizando mientras llega la intención.") for _ in range(4)])
        helper.start()
        time.sleep(0.05)

    start = time.perf_counter()
    intent = engine.detect(phrase)
    total = time.perf_counter() - start

    if helper:
        helper.join()

    other = total - parts.get("interruptible_call (todo)", 0)
    return total, dict(parts), other, metrics.get("ollama"), intent


for scenario in ("reposo", "despues_de_whisper", "despues_de_piper", "durante_piper", "pausa_8s"):
    totals, https, ollamas, others = [], [], [], []
    print(f"\n== {scenario} ==")

    for i in range(RUNS):
        time.sleep(1)
        total, p, other, ollama, intent = one(scenario, PHRASES[i % len(PHRASES)])
        totals.append(total)
        https.append(p.get("HTTP chat", 0))
        ollamas.append(ollama[0])
        others.append(total - p.get("HTTP chat", 0))
        detail = " · ".join(f"{k} {v * 1000:.0f} ms" for k, v in p.items() if k != "interruptible_call (todo)")
        print(f"#{i + 1} detect {total:.2f} s · HTTP {p.get('HTTP chat', 0):.2f} s · Ollama total {ollama[0]:.2f} s "
              f"(carga {ollama[1]:.2f}, prompt {ollama[2]:.2f}, gen {ollama[3]:.2f}, {ollama[4]} tokens) · "
              f"ps/show/opciones: {detail} · {intent.get('action')}")

    print(f"mediana: detect {statistics.median(totals):.2f} s · HTTP {statistics.median(https):.2f} s · "
          f"Ollama {statistics.median(ollamas):.2f} s · fuera de la llamada {statistics.median(others) * 1000:.0f} ms")
