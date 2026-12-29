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


def test_solo_teclas_validas():
    for mala in ("a", "F13", "enter", "F0", "espacio", "space", "ctrl+a", "ctrl+ctrl", "alt+f8", "ctrl+f8+f9", "ctrl+"):
        assert voz_manos.codigos_de(mala) == () and voz_manos.tecla_pulsada(mala) is None, mala


def test_la_tecla_por_defecto_es_ctrl_f8_y_ctrl_espacio_sigue_valiendo():
    assert voz_manos.codigos_de(None) == voz_manos.codigos_de("") == (voz_manos.VK_CTRL, 0x77)
    assert voz_manos.codigos_de("Ctrl+Espacio") == (voz_manos.VK_CTRL, voz_manos.VK_ESPACIO) \
        == voz_manos.codigos_de("control+space")
    assert voz_manos.codigos_de("F8") == (0x77,) and voz_manos.codigos_de("ctrl+f8") == (voz_manos.VK_CTRL, 0x77)


def test_ctrl_espacio_pide_las_dos_teclas_y_a_asia_delante(monkeypatch):
    abajo, delante = set(), [True]
    monkeypatch.setattr(voz_manos, "_abajo", lambda c: c in abajo)
    monkeypatch.setattr(voz_manos, "en_foco", lambda ventana: delante[0])
    monkeypatch.setattr(voz_manos.sys, "platform", "win32")
    pulsada = voz_manos.tecla_pulsada("ctrl+espacio")
    assert not pulsada()
    abajo.add(voz_manos.VK_ESPACIO)
    assert not pulsada()                                        # espacio solo no vale
    abajo.add(voz_manos.VK_CTRL)
    assert pulsada()
    delante[0] = False
    assert not pulsada()                                        # Asia no está delante: no escucha


def test_los_comandos_piden_tu_si_y_la_tecla_la_pones_tu(tmp_path):
    engine = PermissionEngine(folders=[tmp_path])
    brain = SimpleNamespace(settings=SettingsManager(), sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                            correr_con_permisos=lambda nombre, fn: fn(lambda p, d: ("sí", "texto")))
    SettingsManager.set_overrides({"asia_2_x": True})

    SettingsManager.set_overrides({"asia_2_x": True, voz_manos.TECLA: "F13"})
    assert cableado.comando(brain, "/pulsar on") == voz_manos.SIN_TECLA
    SettingsManager.set_overrides({"asia_2_x": True})
    assert "Activado" in cableado.comando(brain, "/pulsar on")              # sin tecla en settings: Ctrl+F8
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


def test_la_tecla_no_escucha_con_una_confirmacion_pendiente(capsys):
    brain = FakeBrain("Hecho.", **{"asia_2_x": True, VOICE_SETTING: True, voz_manos.PULSAR: True})
    brain.tecla_2x = lambda: True
    brain.pending_file = ("x",)

    assert launcher.start_talk_key(object(), SimpleNamespace(interrupt=lambda t: None), brain) is None
    assert correr(brain, voz("sí, borra todo"), [launcher.TALK_LINE]) == []         # nadie «contesta» desde la sala
    assert "por confirmar" in capsys.readouterr().err


def test_la_tecla_sin_voz_avisa_en_vez_de_callar(capsys):
    brain = FakeBrain("Hecho.", **{"asia_2_x": True, VOICE_SETTING: True, voz_manos.PULSAR: True})
    brain.tecla_2x = lambda: True
    sesion, _ = session(silence(2))

    assert correr(brain, sesion, [launcher.TALK_LINE]) == []
    assert launcher.TALK_NOTHING in capsys.readouterr().err


def test_un_aviso_de_la_tecla_que_llega_tarde_no_queda_para_la_siguiente_lectura():
    class Sesion:
        app = None

    lector = launcher.PromptReader(Sesion())
    lector.interrupt(launcher.TALK_LINE)             # sin prompt en marcha: queda pendiente
    assert lector.pending == launcher.TALK_LINE

    lector.discard(launcher.WAKE_LINE)               # otro aviso no se toca
    assert lector.pending == launcher.TALK_LINE

    lector.discard(launcher.TALK_LINE)
    assert lector.pending is None


def test_tras_hablar_con_la_tecla_se_vacia_el_teclado(monkeypatch):
    vaciadas = []
    monkeypatch.setattr(voz_manos, "vaciar_teclado", lambda: vaciadas.append(1) or 0)
    brain = FakeBrain("Hecho.", **{"asia_2_x": True, VOICE_SETTING: True, voz_manos.PULSAR: True})
    estados = iter([True] * 200)
    brain.tecla_2x = lambda: next(estados, False)

    assert correr(brain, voz("qué hora es"), [launcher.TALK_LINE]) == ["qué hora es"]
    assert vaciadas == [1]


@pytest.mark.parametrize("que,esperada", [("pulsar-y-hablar", "¿Enciendo la tecla para hablar en esta sesión?"),
                                          ("conversación seguida", None)])
def test_la_pregunta_de_encender_el_microfono_es_clara(tmp_path, que, esperada):
    engine = PermissionEngine(folders=[tmp_path])
    preguntas = []
    SettingsManager.set_overrides({"asia_2_x": True})

    puerta = voz_manos.activar(que, SettingsManager(), engine, lambda p, d: preguntas.append(p) or ("sí", "texto"))

    assert puerta.permitido and len(preguntas) == 1
    texto = preguntas[0]
    assert "deshacer" not in texto and "código" not in texto and "voz_manos" not in texto
    assert texto == esperada if esperada else texto.startswith("¿Dejo el micrófono abierto")


def test_pulsar_prueba_enciende_el_modo_y_off_lo_apaga(tmp_path):
    engine = PermissionEngine(folders=[tmp_path])
    brain = SimpleNamespace(settings=SettingsManager(), sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                            correr_con_permisos=lambda nombre, fn: fn(lambda p, d: ("sí", "texto")))
    SettingsManager.set_overrides({"asia_2_x": True})

    assert voz_manos.PRUEBA_TEXTO == cableado.comando(brain, "/pulsar prueba")
    assert brain.settings.get(voz_manos.PULSAR) is True and brain.settings.get(voz_manos.PRUEBA) is True
    assert "prueba" in cableado.comando(brain, "/pulsar prueba off") and not brain.settings.get(voz_manos.PRUEBA)
    assert brain.settings.get(voz_manos.PULSAR) is True                       # sigue encendido, solo sale de la prueba
    cableado.comando(brain, "/pulsar prueba")
    cableado.comando(brain, "/pulsar off")
    assert not brain.settings.get(voz_manos.PULSAR) and not brain.settings.get(voz_manos.PRUEBA)
    assert cableado.comando(brain, "/pulsar prueba otra").startswith("Uso:")


def test_pulsar_prueba_sin_tu_si_no_enciende_nada(tmp_path):
    engine = PermissionEngine(folders=[tmp_path])
    brain = SimpleNamespace(settings=SettingsManager(), sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                            correr_con_permisos=lambda nombre, fn: fn(None))
    SettingsManager.set_overrides({"asia_2_x": True})

    assert cableado.comando(brain, "/pulsar prueba") != voz_manos.PRUEBA_TEXTO
    assert not brain.settings.get(voz_manos.PULSAR) and not brain.settings.get(voz_manos.PRUEBA)
