"""«recuérdame en N minutos / mañana a las H que X» programa un recordatorio (no lo guarda en memoria). Todo en tmp_path."""
from datetime import datetime, timedelta

import pytest

from core import paths
from core.fixed_intents import reminder_command
from test_comandos_2_0_brain import brain, work  # noqa: F401 (fixtures)


@pytest.mark.parametrize("frase, comando", [
    ("recuérdame en 20 minutos que apague la estufa", "/programar en 20 minutos: apague la estufa"),
    ("Recuérdame en una hora que llame a mamá.", "/programar en 1 hora: llame a mamá"),
    ("recuérdame en media hora de sacar la ropa", "/programar en 30 minutos: sacar la ropa"),
    ("Oye Asia, recuérdame mañana a las 9 que revise el correo", "/programar manana a las 9:00: revise el correo"),
    ("recuérdame mañana a las 9:30 de la noche que riegue", "/programar manana a las 21:30: riegue"),
    ("avísame hoy a las 6 pm: cenar", "/programar hoy a las 18:00: cenar"),
])
def test_la_frase_se_traduce_a_programar(frase, comando):
    assert reminder_command(frase) == comando


@pytest.mark.parametrize("frase", [
    "recuerda que mi color favorito es el azul",
    "recuérdame que tengo una cita",
    "recuérdame en media minuto que salte",
    "¿qué me recuerdas de mi universidad?",
])
def test_sin_hora_no_es_un_recordatorio(frase):
    assert reminder_command(frase) is None


def test_pide_la_misma_confirmacion_que_programar_y_no_toca_la_memoria(brain):  # noqa: F811
    answer = brain.process("recuérdame en 20 minutos que apague la estufa")

    assert "¿Creo recordatorio?" in answer and "apague la estufa" in answer
    assert not paths.SCHEDULE_FILE.exists()

    for _ in range(4):
        if not brain.pending_permiso:
            break

        answer = brain.process("sí")

    assert "Programado #1" in answer
    assert brain.reminder_tick(datetime.now() + timedelta(minutes=21)) == ["Recordatorio: apague la estufa"]
    assert not paths.MEMORY_FILE.exists() or "estufa" not in paths.MEMORY_FILE.read_text(encoding="utf-8")
