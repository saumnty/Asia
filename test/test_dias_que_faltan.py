"""«cuántos días faltan para <fecha>» se calcula en código con la fecha local."""
from datetime import date, datetime

import pytest

from core import clock
from core.clock import days_until
from test_confidencial import make_brain

HOY = date(2026, 12, 29)


@pytest.mark.parametrize("pregunta, respuesta", [
    ("¿cuántos días faltan para el 31 de diciembre?",
     "Faltan 2 días para el 31 de diciembre (jueves 31 de diciembre de 2026)."),
    ("cuánto falta para año nuevo", "Faltan 3 días para Año Nuevo (viernes 1 de enero de 2027)."),
    ("¿Cuántos días quedan para el 30/12?", "Falta 1 día para el 30 de diciembre (miércoles 30 de diciembre de 2026)."),
    ("cuánto falta para el día 29 de diciembre", "Es hoy: martes 29 de diciembre de 2026."),
    ("cuántos días faltan para el viernes", "Faltan 3 días para el viernes (viernes 1 de enero de 2027)."),
    ("cuántos días faltan para el 28 de diciembre de 2026",
     "Esa fecha ya pasó, hace 1 día (lunes 28 de diciembre de 2026)."),
    ("cuántos días faltan para el 31 de febrero", "Esa fecha no existe: el 31 de febrero."),
])
def test_cuenta_con_la_fecha_local(pregunta, respuesta):
    assert days_until(pregunta, HOY) == respuesta


@pytest.mark.parametrize("pregunta", [
    "cuánto falta para mi cumpleaños", "cuánto falta para que termine la descarga",
    "cuántos días tiene diciembre", "cuánto falta para el 3 de mayo y qué hago ese día",
])
def test_lo_que_no_es_una_fecha_sigue_su_camino(pregunta):
    assert days_until(pregunta, HOY) is None


def test_brain_contesta_sin_modelo_y_hoy_dice_hoy(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 31, 10, 0))
    brain = make_brain()

    assert brain.process("¿cuántos días faltan para el 31 de diciembre?") == "Es hoy: jueves 31 de diciembre de 2026."
    assert brain.last_action == "show_time"
