"""Punto 3: "qué hora es" y "qué día es hoy" salen del reloj del equipo; el chat recibe la fecha en cada turno."""
from datetime import datetime

import pytest

from core import clock
from core.brain import Brain
from core.clock import spoken_time
from core.fixed_intents import fixed_intent
from test_chat_memory import say, setup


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


def brain_sin_modelo(monkeypatch, moment):
    monkeypatch.setattr(clock, "now", lambda: moment)
    brain = Brain.__new__(Brain)

    class Engine:
        def detect(self, *args, **kwargs):
            raise AssertionError("no debía llamar al IntentEngine")

    from config.settings_manager import SettingsManager

    brain.intent_engine = Engine()
    brain.settings = SettingsManager()
    monkeypatch.setattr(Brain, "app_names", lambda self: [])
    return brain


def test_process_responde_la_hora_local_sin_llamar_al_modelo(monkeypatch):
    brain = brain_sin_modelo(monkeypatch, datetime(2026, 11, 12, 16, 20))

    assert brain.process("Hola, Asia. ¿Qué hora es?") == "Son las 4 con 20 minutos de la tarde."


VIERNES = datetime(2026, 12, 25, 17, 2)
HOY = "Hoy es viernes 25 de diciembre de 2026."


@pytest.mark.parametrize("text", [
    "qué día es hoy", "¿Qué día es?", "a qué día estamos", "fecha", "la fecha", "dime la fecha", "qué fecha es hoy",
    "¿Cuál es la fecha de hoy?", "Oye Asia, qué día es hoy",
])
def test_la_fecha_sale_del_reloj_sin_modelo(monkeypatch, text):
    assert brain_sin_modelo(monkeypatch, VIERNES).process(text) == HOY


@pytest.mark.parametrize("text", ["con fecha", "qué hora es con fecha", "dime la hora con fecha", "fecha y hora"])
def test_con_fecha_dice_fecha_y_hora(monkeypatch, text):
    assert brain_sin_modelo(monkeypatch, VIERNES).process(text) == f"{HOY} Son las 5 con 2 minutos de la tarde."


@pytest.mark.parametrize("text", [
    "qué día es la reunión", "a qué fecha quedó la entrega", "fecha de nacimiento de Juárez", "un archivo con fecha",
])
def test_otras_preguntas_con_fecha_siguen_su_camino(text):
    intent = fixed_intent(text)
    assert intent is None or intent["action"] != "show_time"


def test_el_chat_lleva_la_fecha_de_cada_turno(monkeypatch):
    monkeypatch.setattr(clock, "windows_zone", lambda: "Central Standard Time (Mexico)")
    monkeypatch.setattr(clock, "now", lambda: VIERNES)
    router, provider = setup()

    say(router, "hola")
    first = provider.calls[-1][0][0]["content"]
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 26, 9, 5))
    say(router, "hola otra vez")
    second = provider.calls[-1][0][0]["content"]

    assert "Hoy es viernes 25 de diciembre de 2026, 17:02 (hora de Ciudad de México)." in first
    assert "Para fecha u hora usa SOLO ese dato; nunca digas que no tienes acceso al reloj" in first
    assert "Hoy es sábado 26 de diciembre de 2026, 09:05" in second and "25 de diciembre" not in second
    # La versión para fuera lleva la fecha, sin decir dónde está el equipo.
    external = router.last_request[0].external_messages[0]["content"]
    assert "26 de diciembre de 2026, 09:05." in external and "Ciudad de México" not in external
