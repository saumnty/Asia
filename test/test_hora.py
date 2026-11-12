"""Punto 3: "qué hora es" da la hora local con un atajo, sin pasar por el modelo."""
from datetime import datetime

import pytest

from core import clock
from core.brain import Brain
from core.clock import spoken_time
from core.fixed_intents import fixed_intent


@pytest.mark.parametrize("text", [
    "qué hora es", "¿Qué hora es?", "Hola, Asia. ¿Qué hora es?", "Oye Asia, qué hora es ahora",
    "qué horas son", "dime la hora", "me dices la hora", "¿Puedes decirme la hora actual?", "la hora",
])
def test_la_pregunta_de_la_hora_es_un_atajo(text):
    assert fixed_intent(text) == {"action": "show_time", "params": {}}


@pytest.mark.parametrize("text", [
    "a qué hora es la reunión", "qué hora es en Tokio", "cuántas horas tiene un día", "pon una alarma a la hora de comer",
    "la hora de Asia", "qué es una hora extra",
])
def test_lo_que_no_es_la_hora_sigue_al_modelo(text):
    intent = fixed_intent(text)
    assert intent is None or intent["action"] != "show_time"


@pytest.mark.parametrize("hour, minute, expected", [
    (14, 35, "Son las 2 con 35 minutos de la tarde."),
    (13, 0, "Es la 1 en punto de la tarde."),
    (1, 1, "Es la 1 con 1 minuto de la madrugada."),
    (9, 5, "Son las 9 con 5 minutos de la mañana."),
    (12, 30, "Son las 12 con 30 minutos del mediodía."),
    (0, 0, "Son las 12 en punto de la medianoche."),
    (23, 59, "Son las 11 con 59 minutos de la noche."),
])
def test_la_hora_se_dice_con_palabras(hour, minute, expected):
    assert spoken_time(datetime(2026, 11, 12, hour, minute)) == expected


def test_process_responde_la_hora_local_sin_llamar_al_modelo(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 11, 12, 16, 20))
    brain = Brain.__new__(Brain)

    class Engine:
        def detect(self, *args, **kwargs):
            raise AssertionError("no debía llamar al IntentEngine")

    from config.settings_manager import SettingsManager

    brain.intent_engine = Engine()
    brain.settings = SettingsManager()
    monkeypatch.setattr(Brain, "app_names", lambda self: [])

    assert brain.process("Hola, Asia. ¿Qué hora es?") == "Son las 4 con 20 minutos de la tarde."
