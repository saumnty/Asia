"""Tras "a fondo" (7B), qwen3 se recarga en segundo plano: primero se descarga el 7B, nunca hay dos cargados."""
import threading
import time
from types import SimpleNamespace

from config.settings_manager import SettingsManager
from core.actions import explore
from core.brain import Brain
from core.intent_engine import IntentEngine

SEVEN_B = "qwen2.5-coder:7b"


class Client:
    """Ollama falso: lleva la cuenta de qué modelos están cargados en cada paso."""

    def __init__(self):
        self.loaded = [SEVEN_B]
        self.events = []
        self.max_loaded = 1
        self.gate = None

    def ps(self):
        return SimpleNamespace(models=[SimpleNamespace(model=name) for name in self.loaded])

    def generate(self, model, keep_alive=None, options=None):
        if keep_alive == 0:
            self.events.append(("descarga", model))
            self.loaded.remove(model)
            return

        if self.gate is not None:
            self.gate.wait(5)

        self.events.append(("carga", model))
        self.loaded.append(model)
        self.max_loaded = max(self.max_loaded, len(self.loaded))


def brain_with(client, voice=True):
    settings = SettingsManager()
    brain = Brain.__new__(Brain)
    brain.settings = settings
    engine = IntentEngine.__new__(IntentEngine)
    engine.settings, engine.client = settings, client
    brain.intent_engine = engine

    if voice:
        brain.action_notice = lambda key: None

    return brain, settings.get("intent_model")


def test_orden_descargar_7b_y_luego_cargar_qwen3():
    client = Client()
    brain, chat_model = brain_with(client)

    assert brain.restoring_chat_model("respuesta") == "respuesta"
    brain.restoring.join(5)

    assert client.events == [("descarga", SEVEN_B), ("carga", chat_model)]
    assert client.max_loaded == 1


def test_el_siguiente_mensaje_espera_lo_que_falta():
    client = Client()
    client.gate = threading.Event()
    brain, chat_model = brain_with(client)
    brain.restoring_chat_model("respuesta")
    waited = []

    def next_message():
        brain.wait_for_restore()
        waited.append(chat_model in client.loaded)

    thread = threading.Thread(target=next_message)
    thread.start()
    time.sleep(0.3)
    assert thread.is_alive()  # sigue esperando: qwen3 aún no carga

    client.gate.set()
    thread.join(5)

    assert waited == [True]
    assert client.max_loaded == 1


def test_process_espera_la_recarga_antes_de_nada(monkeypatch):
    seen = []
    brain = Brain.__new__(Brain)
    brain.wait_for_restore = lambda: seen.append("espera")
    monkeypatch.setattr(Brain, "process_labeled", lambda self, text: seen.append("procesa") or None)

    brain.process("hola")

    assert seen[:2] == ["espera", "procesa"]


def test_sin_voz_no_recarga():
    client = Client()
    brain, _ = brain_with(client, voice=False)

    brain.restoring_chat_model("respuesta")

    assert getattr(brain, "restoring", None) is None
    assert client.events == []


def test_si_el_codigo_ya_es_el_modelo_de_charla_no_recarga(monkeypatch):
    client = Client()
    brain, chat_model = brain_with(client)
    monkeypatch.setattr(explore, "model_for", lambda settings, domain: chat_model)

    brain.restoring_chat_model("respuesta")

    assert getattr(brain, "restoring", None) is None
    assert client.events == []


def test_a_fondo_con_voz_recarga_al_terminar_de_generar(monkeypatch):
    client = Client()
    brain, chat_model = brain_with(client)
    brain.settings = SettingsManager()
    order = []
    monkeypatch.setattr(Brain, "limit", lambda self, name: 1000)
    monkeypatch.setattr(Brain, "answer_limits", lambda self, name: {"tokens": 100, "words": 50})
    monkeypatch.setattr(Brain, "is_document", lambda self, path: True)
    monkeypatch.setattr(Brain, "voice_brief", lambda self, text: False)
    monkeypatch.setattr(explore, "with_project_notes", lambda prompt, *a: prompt)
    monkeypatch.setattr(explore, "Library", lambda: SimpleNamespace(all=lambda: []))
    monkeypatch.setattr(Brain, "ask_streaming", lambda self, prompt, **kw: order.append("genera") or "texto")
    brain.tool_registry = SimpleNamespace(execute=lambda *a, **k: "contenido")
    real = brain.restoring_chat_model
    brain.restoring_chat_model = lambda answer: order.append("recarga") or real(answer)

    assert brain.handle_explain_file("explica a.md a fondo", {"file_path": "a.md"}) == "texto"
    brain.restoring.join(5)

    assert order == ["genera", "recarga"]
    assert client.events == [("descarga", SEVEN_B), ("carga", chat_model)]
