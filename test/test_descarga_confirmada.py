"""unload_others espera a que Ollama confirme la descarga: keep_alive=0 responde al instante, la descarga no."""
from types import SimpleNamespace

from providers import ollama_models
from providers.ollama_models import unload_others


class SlowClient:
    """Ollama cuya descarga surte efecto tras `delay` consultas a ps."""

    def __init__(self, loaded, delay):
        self.loaded, self.delay, self.requests, self.polls = list(loaded), delay, [], 0

    def ps(self):
        self.polls += 1
        return SimpleNamespace(models=[SimpleNamespace(model=m) for m in self.loaded])

    def generate(self, model, keep_alive=None):
        self.requests.append(model)

        if self.polls >= self.delay and model in self.loaded:
            self.loaded.remove(model)


class Settings:
    def get(self, key, default=None):
        return default


def test_espera_a_que_ps_confirme_la_descarga(monkeypatch):
    monkeypatch.setattr(ollama_models, "UNLOAD_WAIT", 5)
    monkeypatch.setattr(ollama_models, "UNLOAD_POLL", 0.01)
    client = SlowClient(["qwen3:4b", "qwen2.5-coder:7b"], delay=4)

    unload_others(client, "qwen2.5-coder:7b", Settings())

    assert client.loaded == ["qwen2.5-coder:7b"]
    assert client.polls >= 4
    assert client.requests.count("qwen3:4b") > 1


def test_no_espera_a_los_que_se_quedan(monkeypatch):
    monkeypatch.setattr(ollama_models, "UNLOAD_WAIT", 5)
    monkeypatch.setattr(ollama_models, "UNLOAD_POLL", 0.01)
    client = SlowClient(["nomic-embed-text:latest", "qwen3:4b", "qwen2.5-coder:7b"], delay=0)

    unload_others(client, "qwen2.5-coder:7b", Settings(), keep=["nomic-embed-text"])

    assert client.loaded == ["nomic-embed-text:latest", "qwen2.5-coder:7b"]


def test_si_no_se_descarga_se_rinde_al_plazo(monkeypatch):
    monkeypatch.setattr(ollama_models, "UNLOAD_WAIT", 0.1)
    monkeypatch.setattr(ollama_models, "UNLOAD_POLL", 0.01)
    client = SlowClient(["qwen3:4b"], delay=10**9)

    assert unload_others(client, "qwen2.5-coder:7b", Settings()) == ["qwen3:4b"]
