"""/buscar con voz precarga el 7B; si no lo usa, qwen3 vuelve en segundo plano: descargar el 7B y luego cargar qwen3."""
from types import SimpleNamespace

from core import prompts
from test_recarga_charla import SEVEN_B, Client, brain_with


class Router:
    def __init__(self):
        self.last_request = None
        self.asked = 0

    def ask(self, prompt, **kwargs):
        self.asked += 1
        self.last_request = (prompt, {"model": SEVEN_B})
        return ""


class SearchClient(Client):
    """Como Client, pero el 7B de la precarga aún no está cargado: la precarga lo carga."""

    def __init__(self, chat_model):
        super().__init__()
        self.loaded = [chat_model]


def search_brain(rag_context):
    probe = Client()
    _, chat_model = brain_with(probe)
    client = SearchClient(chat_model)
    brain, chat_model = brain_with(client)
    brain.provider_router = Router()
    brain.tool_registry = SimpleNamespace(execute=lambda *args, **kwargs: rag_context)
    brain.active_project = lambda: "proyecto"
    brain.zim_search_inputs = lambda question: (question, question, [])
    brain.voice_brief = lambda text: True
    brain.settings = brain.intent_engine.settings
    return brain, client, chat_model


def test_sin_respuesta_el_7b_se_descarga_y_qwen3_vuelve():
    brain, client, chat_model = search_brain(prompts.NOTHING_TO_ANSWER[0] if isinstance(prompts.NOTHING_TO_ANSWER, (list, tuple, set)) else prompts.NOTHING_TO_ANSWER)

    answer = brain.handle_search_project_rag("/buscar algo raro", {"question": "algo raro"})
    brain.restoring.join(10)

    assert answer and brain.provider_router.asked == 0
    # Primero la precarga del 7B (descarga qwen3), después la vuelta: descargar 7B y luego cargar qwen3.
    assert client.events == [("descarga", chat_model), ("carga", SEVEN_B), ("descarga", SEVEN_B), ("carga", chat_model)]
    assert client.max_loaded == 1 and client.loaded == [chat_model]


def test_si_el_7b_respondio_qwen3_vuelve_igual():
    brain, client, chat_model = search_brain("contexto relevante")
    brain.search_project_rag_answer = lambda text, params: (
        brain.preload_answer_model().join(10), brain.provider_router.ask("citas"), "respuesta")[-1]

    assert brain.handle_search_project_rag("/buscar algo", {"question": "algo"}) == "respuesta"
    brain.restoring.join(10)
    assert client.max_loaded == 1 and client.loaded == [chat_model]
    assert client.events[-2:] == [("descarga", SEVEN_B), ("carga", chat_model)]


def test_sin_voz_no_hay_precarga_ni_recarga(flag_apagado):
    brain, client, chat_model = search_brain(prompts.NOTHING_TO_ANSWER[0] if isinstance(prompts.NOTHING_TO_ANSWER, (list, tuple, set)) else prompts.NOTHING_TO_ANSWER)
    del brain.action_notice

    brain.handle_search_project_rag("/buscar algo raro", {"question": "algo raro"})

    assert client.events == [] and getattr(brain, "restoring", None) is None
