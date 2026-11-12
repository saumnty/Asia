"""Punto 2 de 1.0: el modelo de intención se calienta al arrancar, en segundo plano.

Cargarlo no evalúa el prompt del sistema (~2100 tokens): la primera intención de la sesión lo hacía
(1,8 s contra 0,3 s las siguientes). warm() manda una intención de prueba para que ya esté en la caché.
"""
import threading
import time

from core import intent_engine as module
from core.brain import Brain
from core.intent_engine import INTENT_PROMPT, WARM_TEXT, WARM_TOKENS, IntentEngine
from providers.ollama_provider import model_options

# El de verdad: conftest lo cambia en cada prueba por uno que no hace nada.
REAL_PRELOAD = Brain.preload_in_background


class Client:
    def __init__(self, fail=False):
        self.generated = []
        self.chats = []
        self.fail = fail

    def list(self):
        return {"models": []}

    def ps(self):
        return {"models": []}

    def generate(self, **kwargs):
        self.generated.append(kwargs)

    def chat(self, **kwargs):
        self.chats.append(kwargs)

        if self.fail:
            raise ConnectionError("sin Ollama")

        return {"message": {"content": "{}"}}

    def show(self, model):
        return {"capabilities": []}


def engine(client, external=False, monkeypatch=None):
    made = IntentEngine()
    made.client = client
    made.preload = lambda model=None, keep=(): client.generate(model="m", options={})
    monkeypatch.setattr(module, "ollama_is_external", lambda settings: external)
    monkeypatch.setattr(module, "unload_others", lambda *args, **kwargs: None)
    return made


def test_warm_carga_el_modelo_y_manda_una_intencion_de_prueba(monkeypatch):
    client = Client()
    engine(client, monkeypatch=monkeypatch).warm()

    assert len(client.generated) == 1
    assert len(client.chats) == 1
    call = client.chats[0]
    assert call["messages"][0] == {"role": "system", "content": INTENT_PROMPT}
    assert call["messages"][1]["content"] == WARM_TEXT
    assert call["options"]["num_predict"] == WARM_TOKENS
    # Mismo num_ctx que las llamadas reales: otro valor recargaría el modelo.
    settings = IntentEngine().settings
    assert call["options"]["num_ctx"] == model_options(settings, settings.get("intent_model"))["num_ctx"]


def test_warm_no_manda_nada_si_ollama_es_externo(monkeypatch):
    client = Client()
    engine(client, external=True, monkeypatch=monkeypatch).warm()

    assert client.chats == []


def test_warm_sin_ollama_no_falla(monkeypatch):
    client = Client(fail=True)
    engine(client, monkeypatch=monkeypatch).warm()

    assert len(client.chats) == 1


def test_la_prueba_no_lleva_datos_del_usuario():
    assert "santiago" not in WARM_TEXT.lower() and len(WARM_TEXT) < 40


def test_el_arranque_calienta_en_un_hilo_y_no_espera():
    brain = Brain.__new__(Brain)
    seen = []
    gate = threading.Event()

    def slow():
        seen.append(threading.current_thread().name)
        gate.wait(5)

    brain.intent_engine = type("E", (), {"warm": staticmethod(slow), "preload": staticmethod(lambda: seen.append("preload"))})()
    start = time.perf_counter()
    thread = REAL_PRELOAD(brain)
    elapsed = time.perf_counter() - start

    assert elapsed < 0.5
    assert thread.is_alive()
    gate.set()
    thread.join(2)
    assert seen == ["asia-preload"]


def test_un_motor_sin_warm_solo_precarga():
    brain = Brain.__new__(Brain)
    seen = []
    brain.intent_engine = type("E", (), {"preload": staticmethod(lambda: seen.append("preload"))})()
    REAL_PRELOAD(brain).join(2)

    assert seen == ["preload"]
