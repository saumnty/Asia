"""B3: M usa un solo modelo local por corrida Sin Ollama: el cliente es falso."""
import pytest

from core.maraton import llm
from core.maraton.modelo import MAX_TOKENS, ChatLocal, ModeloNoLocal
from providers.ollama_provider import OllamaProvider

SIETE = "qwen2.5-coder:7b"
TRES = "qwen3:4b-instruct-2507-q4_K_M"


class Ajustes(dict):
    def get(self, clave, defecto=None):
        return super().get(clave, defecto)


def ajustes(**extra):
    base = {"ollama_host": "http://localhost:11434", "ollama_model": SIETE, "ollama_num_ctx": 16384,
            "models_by_domain": {"code": SIETE}, "intent_model": TRES, "ollama_one_model_at_a_time": True,
            "ollama_model_options": {SIETE: {"num_gpu": 16}}}
    base.update(extra)
    return Ajustes(base)


class ClienteFalso:
    """ps y chat de Ollama: anota cargas, descargas y cuántos modelos hubo a la vez."""

    def __init__(self, cargados=()):
        self.cargados, self.llamadas, self.descargas, self.maximo = list(cargados), [], [], len(cargados)

    def ps(self):
        modelos = [type("M", (), {"model": m})() for m in self.cargados]
        return type("R", (), {"models": modelos})()

    def generate(self, model, keep_alive=None, **_):
        if keep_alive == 0 and model in self.cargados:
            self.cargados.remove(model)
            self.descargas.append(model)

    def show(self, model):
        return type("S", (), {"capabilities": []})()

    def chat(self, model, messages, options=None, **_):
        if model not in self.cargados:
            self.cargados.append(model)
        self.maximo = max(self.maximo, len(self.cargados))
        self.llamadas.append((model, {k: v for k, v in (options or {}).items() if k != "num_predict"},
                              (options or {}).get("num_predict")))
        return {"model": model, "message": {"content": "1. Un paso"}, "prompt_eval_count": 100, "eval_count": 20,
                "done_reason": "stop"}


def chat_de_prueba(cliente, **extra):
    configurados = ajustes(**extra)
    proveedor = OllamaProvider()
    proveedor.settings, proveedor.client = configurados, cliente
    return ChatLocal(configurados, proveedor=proveedor)


def test_planear_construir_y_dividir_usan_un_solo_modelo_con_las_mismas_opciones():
    cliente = ClienteFalso([TRES])
    chat = chat_de_prueba(cliente)

    llm.planner(chat)("tarea")
    chat("constructor")
    llm.splitter(chat)("paso", "error")

    assert {m for m, _, _ in cliente.llamadas} == {SIETE} and len(cliente.llamadas) == 3
    opciones = [o for _, o, _ in cliente.llamadas]
    assert opciones[0] == opciones[1] == opciones[2] and opciones[0]["num_gpu"] == 16
    assert opciones[0]["num_ctx"] == 16384 and {t for _, _, t in cliente.llamadas} == {MAX_TOKENS}
    assert cliente.descargas == [TRES] and cliente.maximo == 1


def test_si_entre_dos_pasos_se_cargo_otro_modelo_se_descarga_antes_de_seguir():
    cliente = ClienteFalso()
    chat = chat_de_prueba(cliente)
    chat("uno")
    cliente.cargados = [TRES]           # mientras esperaba tu "sí" se volvió a cargar qwen3

    chat("dos")

    assert cliente.descargas == [TRES] and cliente.cargados == [SIETE]


def test_cuenta_llamadas_y_tokens():
    chat = chat_de_prueba(ClienteFalso())
    chat("uno")
    chat("dos")

    assert chat.uso["llamadas"] == 2 and chat.uso["tokens_in"] == 200 and chat.uso["tokens_out"] == 40


@pytest.mark.parametrize("extra, modelo", [({"ollama_host": "http://192.168.1.20:11434"}, None),
                                           ({"ollama_host": "https://ollama.example.com"}, None),
                                           ({}, "qwen3-coder:480b-cloud")])
def test_se_niega_si_el_modelo_no_es_local(extra, modelo):
    with pytest.raises(ModeloNoLocal):
        ChatLocal(ajustes(**extra), modelo=modelo, proveedor=OllamaProvider())
