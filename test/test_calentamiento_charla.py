"""El calentamiento del arranque y la charla real cargan qwen3 con las mismas opciones.

Si cambian num_ctx o num_gpu, Ollama recarga el modelo (~6 s) y el calentamiento no sirve.
"""
from config.settings_manager import SettingsManager
from core.intent_engine import IntentEngine
from providers.ollama_provider import OllamaProvider

LOAD_KEYS = ("num_ctx", "num_gpu")


class Client:
    def __init__(self):
        self.generated = []
        self.chats = []

    def ps(self):
        raise ConnectionError

    def generate(self, **kwargs):
        self.generated.append(kwargs)

    def show(self, model):
        return {"capabilities": []}

    def chat(self, **kwargs):
        self.chats.append(kwargs)
        message = {"message": {"content": "Hola."}, "done": True}
        return iter([message]) if kwargs.get("stream") else message


def test_calentamiento_y_charla_cargan_con_las_mismas_opciones():
    settings = SettingsManager()
    model = settings.get("intent_model")
    client = Client()

    engine = IntentEngine.__new__(IntentEngine)
    engine.settings, engine.client = settings, client
    engine.warm()

    provider = OllamaProvider.__new__(OllamaProvider)
    provider.settings, provider.client = settings, client
    provider.complete([{"role": "user", "content": "¿Qué es un grafo bipartito?"}], on_chunk=lambda _: None,
                      model=model, max_tokens=350)

    loaded = {key: client.generated[0]["options"][key] for key in LOAD_KEYS if key in client.generated[0]["options"]}
    assert loaded and set(loaded) == {"num_ctx", "num_gpu"}

    # La intención de prueba y la charla, también.
    for chat in client.chats:
        assert {key: chat["options"][key] for key in LOAD_KEYS} == loaded
