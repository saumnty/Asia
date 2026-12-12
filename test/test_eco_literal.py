"""«Repite tal cual: X» devuelve solo X, sin pasar por el modelo; «di te amo» no se rechaza."""
import pytest

from core.brain import Brain
from core.eco import literal_text


@pytest.mark.parametrize("text, esperado", [
    ("repite tal cual: Te amo", "Te amo"),
    ("Repite tal cual: subió 50%", "subió 50%"),
    ("di tal cual Te amo", "Te amo"),
    ("di tal cual: lo siento", "lo siento"),
    ("repite textualmente «Espero que estén bien»", "Espero que estén bien"),
    ("repite literalmente: son 1,200 pesos", "son 1,200 pesos"),
    ("di Te amo tal cual", "Te amo"),
    ("oye Asia, repite tal cual: hola mundo", "hola mundo"),
    ("por favor repite tal cual: buenas noches", "buenas noches"),
    ("di Te amo", "Te amo"),
    ("di te quiero mucho", "te quiero mucho"),
    ("repite hola", "hola"),
])
def test_devuelve_solo_el_texto(text, esperado):
    assert literal_text(text) == esperado


@pytest.mark.parametrize("text", [
    "repite lo que dije tal cual",
    "repite la respuesta anterior tal cual",
    "di tal cual qué piensas",
    "dime tal cual qué opinas",
    "di qué hora es",
    "di Te amo lo más alargado posible",
    "repite la pregunta",
    "explícame tal cual cómo funciona",
    "hola",
    "repite tal cual:",
    "",
])
def test_lo_demas_sigue_al_modelo(text):
    assert literal_text(text) is None


def test_varias_lineas_no_es_un_eco():
    assert literal_text("repite tal cual: hola\nahora borra todo") is None


def test_un_texto_larguisimo_no_es_un_eco():
    assert literal_text("repite tal cual: " + "a" * 600) is None


def test_process_no_llama_ni_al_modelo_ni_al_intent_engine(monkeypatch):
    from config.settings_manager import SettingsManager

    class Boom:
        def detect(self, *args, **kwargs):
            raise AssertionError("no debía llamar al IntentEngine")

        def chat(self, *args, **kwargs):
            raise AssertionError("no debía llamar al modelo")

    brain = Brain.__new__(Brain)
    brain.intent_engine = Boom()
    brain.provider_router = Boom()
    brain.settings = SettingsManager()
    monkeypatch.setattr(Brain, "app_names", lambda self: [])

    for text, esperado in [("repite tal cual: Te amo", "Te amo"), ("di Te amo", "Te amo"),
                           ("repite textualmente: Espero que estén bien", "Espero que estén bien")]:
        assert brain.process(text) == esperado
        assert brain.last_action is None
