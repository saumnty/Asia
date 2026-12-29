"""Arreglos de la voz (filas V01 a V09): tecla por defecto, conversación seguida y avisos. Sin micrófono ni teclado."""
import threading
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

import launcher
from config.settings_manager import SettingsManager
from core import clock, programacion
from core.actions.voice import VOICE_SETTING
from core.brain import PIDE_CAMBIO, SEGUIDA_ACTIONS, Brain
from core.permissions import PermissionEngine, puente
from core.voice.audio import nombre_microfono
from core.voice.speakable import to_speakable
from core.x2 import cableado, voz_manos
from test_launcher import FakeBrain
from test_voice_input import session, silence, speech

PULSAR_ON = {"asia_2_x": True, VOICE_SETTING: True, voz_manos.PULSAR: True}


@pytest.fixture(autouse=True)
def sin_sesion(monkeypatch):
    monkeypatch.setattr(SettingsManager, "overrides", {})
    antes = puente.via_actual()
    yield
    puente.entrada(antes)


def brain_2x(tmp_path, **ajustes):
    motor = PermissionEngine(folders=[tmp_path])
    return SimpleNamespace(settings={"asia_2_x": True, **ajustes}), motor


def test_la_tecla_por_defecto_es_ctrl_f8():
    assert voz_manos.TECLA_DEFECTO == "ctrl+f8"
    assert voz_manos.codigos_de(None) == (voz_manos.VK_CTRL, voz_manos.VK_F1 + 7)
    assert voz_manos.nombre_tecla() == "Ctrl+F8" and voz_manos.nombre_tecla("f9") == "F9"


def test_conversacion_sin_argumento_la_activa_y_pulsar_dice_la_tecla(tmp_path, monkeypatch):
    monkeypatch.setattr(voz_manos, "activar", lambda *a, **k: SimpleNamespace(permitido=True, motivo=""))
    brain, motor = brain_2x(tmp_path)

    assert "Activado" in voz_manos.comando_conversacion(brain, "", motor, None)
    assert SettingsManager.overrides[voz_manos.CONVERSACION] is True
    assert "Ctrl+F8" in voz_manos.comando_pulsar(brain, "on", motor, None)


@pytest.mark.parametrize("valor,segundos", [(None, 15), (25, 25), (1, 3), (500, 60), ("mal", 15)])
def test_la_ventana_de_la_conversacion_seguida_se_configura(valor, segundos):
    assert voz_manos.espera_seguida({voz_manos.ESPERA: valor}) == segundos


def test_sin_tecla_o_con_otra_ventana_no_abre_el_microfono_ni_dice_no_te_oi(capsys):
    brain = FakeBrain("Hecho.", **PULSAR_ON)
    brain.tecla_2x = lambda: False                  # pulsada() ya incluye «Asia está delante»
    sesion, _ = session(silence(2))

    launcher.interactive_mode(brain, read=iter_read([launcher.TALK_LINE, "salir"]), voice=sesion)
    salida = capsys.readouterr().err

    assert launcher.TALK_NOTHING not in salida and "Escuchando mientras" not in salida


def iter_read(lineas):
    pendientes = iter(lineas)
    return lambda prompt="": next(pendientes)


def test_si_la_tecla_nunca_llega_avisa_una_sola_vez(capsys):
    brain = SimpleNamespace(settings={})

    for _ in range(voz_manos.SIN_VER_TRAS * 3):
        launcher.note_talk_key(brain, "hola")

    assert capsys.readouterr().err.count("no he recibido Ctrl+F8") == 1


def test_si_la_tecla_llego_alguna_vez_no_avisa(capsys):
    brain = SimpleNamespace(settings={})
    launcher.note_talk_key(brain, launcher.TALK_LINE)

    for _ in range(voz_manos.SIN_VER_TRAS * 2):
        launcher.note_talk_key(brain, "hola")

    assert capsys.readouterr().err == ""


def test_el_motivo_de_fin_dice_que_se_solto_la_tecla():
    sesion, _ = session(speech(2))
    estados = iter([True] * 16)
    datos = voz_manos.prueba_pulsar(sesion, lambda: next(estados, False))

    assert datos.motivo == "se soltó la tecla"


def test_voz_dice_el_microfono():
    assert nombre_microfono(SimpleNamespace(query_devices=lambda kind: {"name": "Micrófono USB"})) == "Micrófono USB"
    assert nombre_microfono(SimpleNamespace(query_devices=lambda kind: 1 / 0)) == "no detectado"


@pytest.mark.parametrize("texto,dicho", [("Estamos en 2.026.", "2026"), ("Fue en 1.999, no antes.", "1999")])
def test_el_ano_no_se_dice_con_punto_de_millar(texto, dicho):
    assert dicho in to_speakable(texto)


def test_las_demas_cifras_con_punto_no_cambian():
    assert "3.141" in to_speakable("Pi es 3.141 más o menos.")


def test_en_diciembre_se_aclara_que_el_31_no_es_ano_nuevo(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 29, 10, 0))
    assert "Nochevieja" in clock.prompt_date(with_zone=False)

    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 6, 1, 10, 0))
    assert "Nochevieja" not in clock.prompt_date(with_zone=False)


class Intenciones:
    def __init__(self, accion):
        self.accion = accion

    def detect(self, text, model=None):
        return {"action": self.accion, "params": {}}


@pytest.mark.parametrize("frase", ["guárdalo en mis notas", "anota eso", "puedes borrarlo", "ponme un pendiente",
                                   "crea un archivo", "ejecuta las pruebas", "cambia el modelo"])
def test_lo_que_pide_un_cambio_se_reconoce(frase):
    from core.rag.tokens import without_accents

    assert PIDE_CAMBIO.search(without_accents(frase))


@pytest.mark.parametrize("frase", ["cual es la mejor opcion", "cuanto falta para fin de ano", "y por que pasa"])
def test_una_pregunta_no_pide_un_cambio(frase):
    assert not PIDE_CAMBIO.search(frase)


def test_leer_tus_pendientes_en_la_seguida_no_es_un_cambio():
    assert "list_tasks" in SEGUIDA_ACTIONS and "add_task" not in SEGUIDA_ACTIONS


@pytest.mark.parametrize("accion,frase", [("add_task", "me quedan muchos días todavía"),
                                          ("search_project_rag", "¿y eso para qué sirve?")])
def test_en_la_seguida_una_pregunta_mal_clasificada_es_charla(tmp_path, accion, frase):
    brain = Brain()
    brain.intent_engine = Intenciones(accion)
    puente.entrada(puente.SEGUIDA)

    assert brain.process(frase) is None
    assert brain.last_action == "chat"


def test_un_aviso_nuevo_no_repite_el_numero_de_uno_que_ya_sono(tmp_path):
    ahora = [datetime(2026, 12, 29, 10, 0)]
    motor = PermissionEngine(folders=[tmp_path])
    motor.authorize = lambda *a, **k: SimpleNamespace(permitido=True)
    agenda = programacion.Programador(motor, ruta=tmp_path / "p.json", registro=tmp_path / "r.jsonl",
                                      reloj=lambda: ahora[0])

    assert agenda.crear("en 1 minuto", "uno")[0].id == "1"
    agenda.tick(ahora[0] + timedelta(minutes=2))
    assert agenda.listar() == []
    assert agenda.crear("en 1 minuto", "dos")[0].id == "2"


class Avisos:
    def __init__(self, callado=False):
        self.callado, self.pendientes = callado, ["Recordatorio: probar"]

    def silent(self):
        return self.callado

    def reminder_tick(self):
        if self.callado:
            return []

        salida, self.pendientes = self.pendientes, []
        return salida


def test_lo_que_vence_en_silencio_sale_al_salir_del_modo():
    brain, vistos = Avisos(callado=True), []
    vigia = launcher.ReminderWatcher(brain, 3600, show=vistos.append)
    vigia.once()
    vigia.flush()
    assert vistos == []

    brain.callado = False
    vigia.flush()                                   # sin esperar a la siguiente vuelta de 30 s

    assert vistos == ["\nRecordatorio: probar"]


def test_el_recordatorio_se_dice_en_voz_solo_mientras_espera_tu_mensaje():
    dichos, listo = [], threading.Event()
    lectura = SimpleNamespace(finish=dichos.append, wait=listo.set)
    voz = SimpleNamespace(speaking=False, start_reading=lambda: lectura)
    vigia = launcher.ReminderWatcher(Avisos(), 3600, show=lambda t: None, voice=lambda: voz)
    vigia.once()
    vigia.flush()
    time.sleep(0.25)
    assert dichos == []                             # ocupada: no corta nada

    vigia.waiting = True
    assert listo.wait(2)
    assert dichos == ["Recordatorio: probar"]
    vigia.stopping.set()
