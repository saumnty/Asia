"""Los clientes de Ollama conectan a 127.0.0.1: "localhost" costaba ~2 s por conexión nueva."""
import pytest

from core.intent_engine import IntentEngine
from providers.ollama_provider import OllamaProvider


class Settings:
    def __init__(self, host):
        self.host = host

    def get(self, key, default=None):
        return self.host if key == "ollama_host" else default


def host_of(client):
    return str(client._client.base_url)


@pytest.mark.parametrize("make", [IntentEngine, OllamaProvider])
def test_localhost_se_conecta_como_127(make):
    owner = make()
    owner.settings = Settings("http://localhost:11434")
    assert "127.0.0.1:11434" in host_of(owner.client)
    assert "localhost" not in host_of(owner.client)


@pytest.mark.parametrize("make", [IntentEngine, OllamaProvider])
def test_host_remoto_no_cambia(make):
    owner = make()
    owner.settings = Settings("http://192.168.1.50:11434")
    assert "192.168.1.50:11434" in host_of(owner.client)


def test_fuentes_en_utf8():
    from pathlib import Path

    for name in ("core/intent_engine.py", "providers/ollama_provider.py"):
        Path(name).read_bytes().decode("utf-8")
