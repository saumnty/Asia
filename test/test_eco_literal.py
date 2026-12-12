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
    ("di Te amo.", "Te amo."),
    ('di "Te amo"', "Te amo"),
    ("di: Te amo", "Te amo"),
    ("Di, te amo", "te amo"),
    ("di te amo por favor", "te amo"),
    ("di Espero que estén bien", "Espero que estén bien"),
    ("di Santiago es genial", "Santiago es genial"),
    ('di "la verdad os hará libres"', "la verdad os hará libres"),
    ("repite textualmente: la casa es azul", "la casa es azul"),
])
def test_devuelve_solo_el_texto(text, esperado):
    assert literal_text(text) == esperado


@pytest.mark.parametrize("text", [
    "repite lo que dije tal cual",
    "repite la respuesta anterior tal cual",
    "di tal cual qué piensas",
    "dime tal cual qué opinas",
    "di qué hora es",
    "di algo bonito",
    "di algo lo más alargado posible",
    "di un chiste",
    "di la hora",
    "di mi nombre",
    "di cuánto es 2 más 2",
    "di 5 frutas",
    "di nombres de perro",
    "di hola en inglés",
    "di hola tres veces",
    "di que me quieres",
    "di por favor",
    "repite más despacio",
    "repite otra vez",
    "di una frase muy larga y con muchas palabras sobre el mar en calma",
    "repite la pregunta",
    "explícame tal cual cómo funciona",
    "hola",
    "repite tal cual:",
    "escribe un correo a Juan tal cual",
    "escribe textualmente: hola en notas.txt",
    "repite literalmente la palabra casa",
    "repite el informe tal cual",
    "",
])
def test_lo_demas_sigue_al_modelo(text):
    assert literal_text(text) is None


@pytest.mark.parametrize("text", [
    "di Te amo lo más alargado posible",
    "di Te amo, lo más alargado posible.",
    "di Te amo muy alargado",
    "di Te amo alargando las vocales",
    'di "Te amo" lo más largo posible por favor',
])
def test_alargado_estira_las_vocales(text):
    assert literal_text(text) == "T" + "e" * 12 + " " + "a" * 12 + "m" + "o" * 12


def test_alargar_una_frase_con_muchas_vocales_queda_acotado():
    assert len(literal_text("di " + "a" * 70 + " lo más alargado posible")) <= 70 * 3


def test_alargado_no_llama_al_modelo():
    from config.settings_manager import SettingsManager

    brain = Brain.__new__(Brain)
    brain.settings = SettingsManager()
    assert brain.process("di Te amo lo más alargado posible").startswith("Teeeee")
    assert brain.last_action is None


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


def test_el_eco_limpia_la_oferta_de_wikipedia_pendiente():
    from config.settings_manager import SettingsManager

    brain = Brain.__new__(Brain)
    brain.settings = SettingsManager()
    brain.offered_search = "Hermite"
    assert brain.process("di Te amo") == "Te amo"
    assert brain.offered_search is None


def test_muchos_espacios_no_cuestan_tiempo():
    import time

    inicio = time.perf_counter()
    assert literal_text("di" + " " * 570 + "x") == "x"
    assert time.perf_counter() - inicio < 0.2
