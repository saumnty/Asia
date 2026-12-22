"""2.x, Z5: el texto en vivo enganchado a la escucha de la reunión del launcher. Audio simulado, sin micrófono ni Whisper."""
import numpy as np

import launcher
from config.settings_manager import SettingsManager
from core.actions.voice import SILENT_SETTING
from core.voice import meeting as z3
from core.voice import vivo
from core.voice.audio import FRAME
from test_z3_reunion import FakeMeeting
from test_launcher import FakeBrain


class Reunion(FakeMeeting):
    """Oye «a mano»: 12 tramos con voz y 25 de silencio, y avisa a on_level de cada uno."""

    def __init__(self):
        super().__init__("hola a todos")
        self.on_level_visto = "no llamado"
        self.stt = type("S", (), {"transcribir": [], "transcribe": lambda s, audio, prompt="": "hola a todos"})()

    def listen(self, stop_requested=lambda: False, on_level=None):
        self.on_level_visto = on_level

        if on_level:
            voz = (np.ones(FRAME, dtype=np.float32) * 0.3)
            nada = np.zeros(FRAME, dtype=np.float32)

            for frame in [voz] * 12 + [nada] * 25:
                on_level(frame)

        return super().listen(stop_requested)


def ajustes(**extra):
    return {SILENT_SETTING: True, z3.MEETING_SETTING: True, "asia_2_x": True, **extra}


def test_apagado_por_defecto_la_escucha_es_la_de_siempre(capsys):
    reunion = Reunion()
    launcher.hear_meeting(FakeBrain(**ajustes()), reunion)
    assert reunion.on_level_visto is None
    assert "[sin revisar" not in capsys.readouterr().err


def test_encendido_enseña_el_tramo_sin_revisar_y_cierra(capsys):
    reunion = Reunion()
    launcher.hear_meeting(FakeBrain(**ajustes(**{vivo.CLAVE: True})), reunion)
    assert callable(reunion.on_level_visto)
    assert "🎧 hola a todos [sin revisar" in capsys.readouterr().err


def test_sin_asia_2_x_o_fuera_de_silencio_no_hay_texto_en_vivo(capsys):
    for extra in ({"asia_2_x": False}, {SILENT_SETTING: False}):
        reunion = Reunion()
        launcher.hear_meeting(FakeBrain(**ajustes(**{vivo.CLAVE: True, **extra})), reunion)
        assert reunion.on_level_visto is None, extra
    assert "[sin revisar" not in capsys.readouterr().err


def test_con_la_ventanita_la_terminal_no_enseña_nada(capsys):
    reunion = Reunion()
    launcher.hear_meeting(FakeBrain(**ajustes(**{vivo.CLAVE: True})), reunion, on_level=lambda f: None)
    assert "[sin revisar" not in capsys.readouterr().err


# ---- Z5 con traducción (inglés → español), con Whisper y qwen3 falsos

class SttIngles:
    config = {"language": "es"}

    def load(self):
        pass

    def transcribe(self, audio, prompt=""):
        return "hello everyone" if self.config["language"] == "en" else "hola"


def con_traduccion(monkeypatch):
    from core.x2 import traduccion_vivo as tv

    monkeypatch.setattr(tv, "chat_local", lambda settings, **kw: (lambda prompt: "hola a todos"))
    reunion = Reunion()
    reunion.stt = SttIngles()
    return reunion, tv


def test_traduccion_apagada_por_defecto_no_hay_subtitulos(capsys, monkeypatch):
    reunion, _ = con_traduccion(monkeypatch)
    launcher.hear_meeting(FakeBrain(**ajustes()), reunion)
    assert "🌐" not in capsys.readouterr().err


def test_traduccion_en_terminal_va_a_stderr_y_en_espanol(capsys, monkeypatch):
    reunion, tv = con_traduccion(monkeypatch)
    launcher.hear_meeting(FakeBrain(**ajustes(**{tv.CLAVE: True})), reunion)
    salida = capsys.readouterr()
    assert "🌐 hola a todos [traducido en vivo · sin revisar]" in salida.err and "🌐" not in salida.out


def test_traduccion_con_la_ventanita_va_a_stdout_y_la_onda_sigue(capsys, monkeypatch):
    reunion, tv = con_traduccion(monkeypatch)
    niveles = []
    launcher.hear_meeting(FakeBrain(**ajustes(**{tv.CLAVE: True})), reunion, on_level=niveles.append)
    assert len(niveles) == 37 and "🌐 hola a todos" in capsys.readouterr().out


def test_traduccion_fuera_de_silencio_o_sin_flag_no_hace_nada(capsys, monkeypatch):
    for extra in ({"asia_2_x": False}, {SILENT_SETTING: False}):
        reunion, tv = con_traduccion(monkeypatch)
        launcher.hear_meeting(FakeBrain(**ajustes(**{tv.CLAVE: True, **extra})), reunion)
        assert reunion.on_level_visto is None, extra
    assert "🌐" not in capsys.readouterr().out


def test_con_timing_la_terminal_cierra_con_la_tabla_de_latencia(capsys, monkeypatch):
    reunion, tv = con_traduccion(monkeypatch)
    launcher.hear_meeting(FakeBrain(**ajustes(**{tv.CLAVE: True, "traduccion_2x": {"timing": True}})), reunion)
    assert "Latencia por etapa" in capsys.readouterr().err
