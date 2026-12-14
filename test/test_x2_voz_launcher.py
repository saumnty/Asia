"""2.x: conversación seguida y pulsar-y-hablar en el launcher, detrás de asia_2_x. Sin micrófono ni teclado."""
import time
from types import SimpleNamespace

import pytest

import launcher
from config.settings_manager import SettingsManager
from core.actions.voice import VOICE_SETTING
from core.permissions import PermissionEngine
from core.voice import vivo
from core.x2 import cableado, voz_manos
from test_launcher import FakeBrain
from test_voice_input import session, silence, speech
from test_voice_output import patient

ON = {"asia_2_x": True, VOICE_SETTING: True, voz_manos.CONVERSACION: True}


@pytest.fixture(autouse=True)
def sin_sesion(monkeypatch):
    monkeypatch.setattr(SettingsManager, "overrides", {})


def voz(*frases):
    """Una sesión de voz falsa que «oye» esas frases, una por escucha; luego, «gracias»."""
    sesion, stt = session(speech(1) + silence(1))
    quedan = list(frases)
    stt.transcribe = lambda audio, prompt="": quedan.pop(0) if quedan else "gracias"
    return sesion


def correr(brain, sesion, lineas):
    launcher.interactive_mode(brain, read=patient([*lineas, "salir"], sesion), voice=sesion)
    return brain.processed


def test_tras_un_turno_de_voz_sigue_escuchando_hasta_la_despedida(capsys):
    brain = FakeBrain("Hecho.", **ON)

    assert correr(brain, voz("abre notas", "y la calculadora"), [""]) == ["abre notas", "y la calculadora"]
    assert "y la calculadora" in capsys.readouterr().out


@pytest.mark.parametrize("cambio", [{"asia_2_x": False}, {voz_manos.CONVERSACION: False}, {"silent_mode": True}])
def test_sin_flag_apagada_o_en_silencio_no_sigue(cambio):
    brain = FakeBrain("Hecho.", **{**ON, **cambio})
    oidas = correr(brain, voz("abre notas", "otra"), [""])

    assert "otra" not in oidas


def test_con_una_confirmacion_pendiente_no_escucha_solo():
    brain = FakeBrain("¿Seguro? s/N", **ON)
    brain.pending_file = ("x",)

    assert correr(brain, voz("abre notas", "sí"), [""]) == ["abre notas"]


def test_lo_tecleado_no_abre_el_microfono():
    brain = FakeBrain("Hecho.", **ON)

    assert correr(brain, voz("otra"), ["hola"]) == ["hola"]


def test_la_tecla_graba_mientras_se_mantiene(capsys):
    brain = FakeBrain("Hecho.", **{"asia_2_x": True, VOICE_SETTING: True, voz_manos.PULSAR: True})
    estados = iter([True] * 200)          # la tecla se mantiene y luego se suelta
    brain.tecla_2x = lambda: next(estados, False)

    assert correr(brain, voz("qué hora es"), [launcher.TALK_LINE]) == ["qué hora es"]


def test_la_tecla_avisa_una_vez_y_solo_si_se_pulsa_despues():
    avisos, estados = [], iter([True, True, False, True, True])
    vigia = voz_manos.VigiaTecla(lambda: next(estados, False), lambda: avisos.append(1), cada=0.001).start()

    for _ in range(500):
        if avisos:
            break
        time.sleep(0.002)

    vigia.stop()
    assert avisos == [1]


def test_solo_teclas_de_funcion():
    for mala in (None, "", "a", "F13", "enter", "F0"):
        assert voz_manos.tecla_pulsada(mala) is None, mala


def test_los_comandos_piden_tu_si_y_la_tecla_la_pones_tu(tmp_path):
    engine = PermissionEngine(folders=[tmp_path])
    brain = SimpleNamespace(settings=SettingsManager(), sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                            correr_con_permisos=lambda nombre, fn: fn(lambda p, d: ("sí", "texto")))
    SettingsManager.set_overrides({"asia_2_x": True})

    assert cableado.comando(brain, "/pulsar on") == voz_manos.SIN_TECLA
    assert "Activado" in cableado.comando(brain, "/conversacion on")
    assert brain.settings.get(voz_manos.CONVERSACION) is True
    assert "Apagado" in cableado.comando(brain, "/conversacion off")
    assert not brain.settings.get(voz_manos.CONVERSACION)

    brain.correr_con_permisos = lambda nombre, fn: fn(None)        # nadie que conteste
    assert "Activado" not in cableado.comando(brain, "/conversacion on")
    assert cableado.comando(SimpleNamespace(settings={}), "/pulsar on") is None


def test_el_enganche_del_texto_en_vivo_no_carga_nada():
    on = SimpleNamespace(get=lambda clave, defecto=None: True if clave == "asia_2_x" else defecto)

    assert vivo.enganche({}, True, lambda a: "x")[0] is None
    assert vivo.enganche(on, False, lambda a: "x")[0] is None
    assert vivo.enganche(on, True) == (None, "Sin transcriptor conectado: no cargo Whisper.")
    assert isinstance(vivo.enganche(on, True, lambda a: "x")[0], vivo.TextoEnVivo)
