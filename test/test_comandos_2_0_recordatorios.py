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


@pytest.mark.usefixtures("flag_apagado")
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
    assert "IndexError" in shown.pop()                # y lo dice
    watcher.flush()
    assert shown == ["\nuno"]


@pytest.mark.parametrize("brain_sin", [object()])
def test_sin_reminder_tick_no_hay_vigilante(brain_sin):
    assert launcher.start_reminder_watcher(brain_sin) is None


class Roto:
    """reminder_tick falla mientras fallos tenga errores; None = una vuelta que va bien."""

    def __init__(self, *fallos):
        self.fallos, self.quiet = list(fallos), False

    def reminder_tick(self):
        error = self.fallos.pop(0)

        if error is not None:
            raise error

        return []

    def silent(self):
        return self.quiet


def vigilar(falso, vueltas):
    shown = []
    watcher = launcher.ReminderWatcher(falso, 30, show=shown.append)
    watcher.waiting = True

    for _ in range(vueltas):
        watcher.once()

    return watcher, shown


def test_un_fallo_de_los_recordatorios_se_avisa_una_vez_con_su_tipo_y_sin_su_texto():
    _, shown = vigilar(Roto(*[TypeError("sacar la ropa de C:/privado")] * 3), 3)

    assert len(shown) == 1 and "TypeError" in shown[0] and "recordatorios" in shown[0]
    assert "ropa" not in shown[0] and "privado" not in shown[0]


def test_otro_fallo_distinto_o_uno_que_vuelve_tras_ir_bien_se_avisan_otra_vez():
    _, shown = vigilar(Roto(TypeError(), OSError(), None, OSError()), 4)

    assert ["TypeError" in shown[0], "OSError" in shown[1], "OSError" in shown[2]] == [True] * 3 and len(shown) == 3


def test_en_silencio_el_aviso_del_fallo_espera():
    falso = Roto(TypeError(), TypeError(), TypeError())       # al salir del silencio se mira otra vez
    falso.quiet = True
    watcher, shown = vigilar(falso, 2)
    assert shown == []

    falso.quiet = False
    watcher.flush()
    assert len(shown) == 1


def test_un_programados_roto_se_avisa_en_vez_de_desaparecer_en_silencio(brain):  # noqa: F811
    programar(brain)
    paths.SCHEDULE_FILE.write_text("{esto no es json", encoding="utf-8")

    avisos = brain.reminder_tick(datetime.now() + LUEGO)

    assert len(avisos) == 1 and "estaba roto" in avisos[0] and "programados.json.roto" in avisos[0]
    assert brain.reminder_tick(datetime.now() + LUEGO) == []


def test_de_punta_a_punta_con_reloj_simulado_suena_solo_y_en_silencio_sale_despues(brain):  # noqa: F811
    """/programar -> sí -> el vigilante (cada 30 s, aquí a mano) -> se muestra sin que escribas nada; en /silencio no
    sale, y al salir del silencio sale una sola vez."""
    assert "Programado #1" in programar(brain) and sin_hilos()
    ahora, shown = [datetime.now()], []
    vigilante = launcher.ReminderWatcher(brain, 30, show=shown.append, reloj=lambda: ahora[0])
    vigilante.waiting = True                                  # el prompt está esperando

    ahora[0] += timedelta(minutes=5)
    vigilante.once()
    assert shown == []                                        # todavía no toca

    ahora[0] += timedelta(minutes=6)
    vigilante.once()
    assert shown == ["\nRecordatorio: sacar la ropa"]         # suena solo, sin escribir nada
    vigilante.once()
    assert len(shown) == 1                                    # una sola vez

    # segundo recordatorio, ahora en /silencio
    programar(brain, "llamar a mamá")
    ahora[0] += timedelta(minutes=11)
    encender(**{SILENT_SETTING: True})
    vigilante.once()
    vigilante.flush()
    assert len(shown) == 1                                    # la terminal puede estar compartida: nada sale

    encender()
    vigilante.once()
    assert shown[1:] == ["\nRecordatorio: llamar a mamá"]
    vigilante.once()
    assert len(shown) == 2
