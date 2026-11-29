"""B2, paso 5: /programar y el tick de 30 s, solo recordatorios. Todo en tmp_path."""
from datetime import datetime, timedelta

import pytest

import launcher
from core import paths
from core.actions.voice import SILENT_SETTING
from core.commands import unknown_message
from core.programacion import Almacen, Programado
from test_comandos_2_0_brain import brain, work  # noqa: F401 (fixtures)
from test_confidencial import make_brain
from test_sesion_permisos import encender, sin_hilos

LUEGO = timedelta(minutes=11)


def programar(brain, texto="sacar la ropa"):  # noqa: F811
    answer = brain.process(f"/programar en 10 minutos: {texto}")

    for _ in range(4):
        if not brain.pending_permiso:
            break
        answer = brain.process("sí")

    return answer


def test_sin_el_flag_no_hay_comando_ni_tick(work):  # noqa: F811
    brain = make_brain()

    assert brain.process("/programados") == unknown_message("/programados")
    assert brain.reminder_tick(datetime.now() + LUEGO) == [] and getattr(brain, "permisos", None) is None


def test_programar_pregunta_y_el_tick_avisa_una_sola_vez(brain):  # noqa: F811
    assert "Programado #1" in programar(brain) and sin_hilos()
    assert "sacar la ropa" in brain.process("/programados")
    assert brain.reminder_tick() == []

    assert brain.reminder_tick(datetime.now() + LUEGO) == ["Recordatorio: sacar la ropa"]
    assert brain.reminder_tick(datetime.now() + LUEGO) == []


def test_con_un_no_no_se_programa(brain):  # noqa: F811
    assert "s/N" in brain.process("/programar en 10 minutos: algo")
    brain.process("no")

    assert not paths.SCHEDULE_FILE.exists()


def test_desprogramar(brain):  # noqa: F811
    programar(brain)
    brain.process("/desprogramar 1")
    brain.process("sí")

    assert brain.reminder_tick(datetime.now() + LUEGO) == []


def test_el_tick_no_toca_la_pregunta_pendiente_ni_corre_acciones(brain):  # noqa: F811
    now = datetime.now()
    Almacen().guardar([Programado("1", "accion", "correr pruebas", now - timedelta(minutes=1), None,
                                  ("comando", "ejecutar", "python -m pytest"), now)])
    pregunta = brain.process("/programar en 10 minutos: algo")
    pendiente = brain.pending_permiso

    avisos = brain.reminder_tick(now)

    assert avisos == ["No hay ejecutor para: correr pruebas"]          # el tick de Brain no ejecuta nada
    assert "s/N" in pregunta and pendiente.engine.pending is not None
    assert pendiente.engine.pending.id == pendiente.id


def test_en_silencio_no_avisa_y_lo_hace_al_salir(brain):  # noqa: F811
    programar(brain)
    encender(**{SILENT_SETTING: True})

    assert brain.reminder_tick(datetime.now() + LUEGO) == []

    encender()
    assert brain.reminder_tick(datetime.now() + LUEGO) == ["Recordatorio: sacar la ropa"]


class Falso:
    def __init__(self):
        self.quiet, self.queue = False, [["uno"], ["dos"]]

    def reminder_tick(self):
        return self.queue.pop(0)

    def silent(self):
        return self.quiet


def test_el_vigilante_muestra_al_momento_solo_si_se_espera_una_linea():
    falso, shown = Falso(), []
    watcher = launcher.ReminderWatcher(falso, 30, show=shown.append)

    watcher.once()
    assert shown == []

    watcher.waiting = True
    watcher.once()
    assert shown == ["\nuno", "\ndos"]


def test_el_vigilante_no_imprime_en_silencio_y_un_fallo_no_lo_para():
    falso, shown = Falso(), []
    falso.quiet = True
    watcher = launcher.ReminderWatcher(falso, 30, show=shown.append)
    watcher.waiting = True

    watcher.once()
    assert shown == []

    falso.quiet, falso.queue = False, []
    watcher.once()                                   # reminder_tick falla (lista vacía): no lanza
    watcher.flush()
    assert shown == ["\nuno"]


@pytest.mark.parametrize("brain_sin", [object()])
def test_sin_reminder_tick_no_hay_vigilante(brain_sin):
    assert launcher.start_reminder_watcher(brain_sin) is None
