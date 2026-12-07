"""Una pregunta del mundo no se busca en la biblioteca del proyecto; internet solo con un sí. Sin red."""
import pytest

from core import pregunta_general
from core.brain import Brain
from core.pregunta_general import DONT_KNOW, UNVERIFIED, about_project
from core.rag.library import Source
from core.web.busqueda import BuscadorWeb, Motor, Resultado

PS5 = "cómo quitarle el pitido de encendido a la ps5"
SOURCES = [Source("Bolitabot", "proyecto", ".", 1), Source("Gazebo", "documentacion", ".", 1)]


class FakeEngine(Motor):
    nombre = titulo = "falso"
    dominio = "ejemplo.org"
    red = True

    def __init__(self, results):
        self.results, self.asked = results, []

    def disponible(self):
        return True

    def buscar(self, consulta, n=5):
        self.asked.append(consulta)
        return self.results


class FakeIntent:
    def detect(self, text):
        return {"action": "search_project_rag", "params": {"question": text}}


class FakeSettings:
    values = {"active_project": "asia", "context_limits": {}}

    def get(self, key, default=None):
        return self.values.get(key, default)


class FakeTools:
    def __init__(self):
        self.calls = []

    def execute(self, action, **kwargs):
        self.calls.append(action)
        raise AssertionError("la biblioteca no se consulta")


def result(title, summary):
    return Resultado(title, "https://ejemplo.org/a", "ejemplo.org", summary, "falso")


def make_brain(results):
    brain = Brain.__new__(Brain)
    brain.intent_engine, brain.settings, brain.tool_registry = FakeIntent(), FakeSettings(), FakeTools()
    engine = FakeEngine(results)
    brain.web_searcher_factory = lambda permissions: BuscadorWeb([engine], permissions)
    return brain, engine


@pytest.mark.parametrize("question", [PS5, "Oye Asia, " + PS5, "dónde está la torre Eiffel"])
def test_world_questions_are_not_about_the_project(question):
    assert not about_project(question, SOURCES, "asia")


@pytest.mark.parametrize("question", [
    "dónde se usa ollama", "cómo funciona el PID en Bolitabot", "qué dice el roadmap",
    "qué hace load_settings", "para qué sirve brain.py", "qué sabe hacer Asia",
])
def test_project_questions(question):
    assert about_project(question, SOURCES, "asia")


def test_offers_internet_and_searches_only_after_yes():
    brain, engine = make_brain([result("PS5: pitido de encendido", "Cómo silenciar el pitido al encendido.")])

    offered = brain.process(PS5)

    assert offered.startswith("No lo sé. ¿Lo busco en internet?") and "pitido" in offered
    assert not engine.asked and not brain.tool_registry.calls

    answer = brain.process("sí")

    assert answer.startswith(UNVERIFIED) and "https://ejemplo.org/a" in answer
    assert len(engine.asked) == 1 and brain.last_action is None


def test_irrelevant_results_are_not_shown():
    brain, engine = make_brain([result("ROADMAP", "Fases del asistente y documentación de Python.")])
    brain.process(PS5)

    assert brain.process("si") == DONT_KNOW
    assert engine.asked


def test_without_yes_nothing_goes_out_and_the_offer_expires():
    brain, engine = make_brain([])
    brain.process(PS5)
    brain.process("qué hora es")

    assert brain.pending_web is None and not engine.asked


def test_local_mode_does_not_offer(monkeypatch):
    brain, engine = make_brain([])
    monkeypatch.setattr(pregunta_general.puente, "modo", lambda settings: "local")

    assert brain.process(PS5) == DONT_KNOW
    assert not brain.pending_web and not engine.asked


@pytest.mark.parametrize("question", [
    "¿y cuánto se tarda en aprenderlo?", "y eso para qué sirve", "¿y cómo se usa esto?", "¿cuánto cuesta comprarla?",
])
def test_follow_up_goes_to_the_chat_not_to_the_web(question):
    brain, engine = make_brain([])

    assert pregunta_general.is_follow_up(question)
    assert brain.process(question) is None
    assert not brain.pending_web and not engine.asked


@pytest.mark.parametrize("question", [PS5, "dónde está la torre Eiffel", "cuál es la capital de Australia"])
def test_a_world_question_is_not_a_follow_up(question):
    assert not pregunta_general.is_follow_up(question)


class _Intent:
    def __init__(self, action, params):
        self.action, self.params = action, params

    def detect(self, text):
        return {"action": self.action, "params": self.params}


def test_un_resumen_sin_decir_de_que_archivo_pide_el_archivo():
    brain, _ = make_brain([])
    brain.intent_engine = _Intent("read_file_preview", {"file_path": "."})

    assert "ruta del archivo" in brain.process("muéstrame un resumen")


def test_proyecto_activo_sin_ruta_responde_sin_modelo():
    brain, _ = make_brain([])
    brain.intent_engine = _Intent("show_active_project", {})

    assert brain.process("proyecto activo") == "Proyecto activo: asia"


def test_una_pregunta_de_charla_con_un_archivo_inventado_sigue_siendo_charla():
    brain, _ = make_brain([])
    brain.intent_engine = _Intent("explain_file", {"file_path": "inventado.py"})

    assert brain.process("explica qué es una closure") is None


def test_una_frase_larga_no_es_un_seguimiento():
    assert not pregunta_general.is_follow_up("y qué es esto de la fotosíntesis en las plantas del desierto de Sonora")


def test_esto_de_un_tema_no_es_seguimiento():
    from core.pregunta_general import is_follow_up
    assert not is_follow_up("¿qué es esto de la fotosíntesis?")
    assert is_follow_up("¿y eso para qué sirve?")
