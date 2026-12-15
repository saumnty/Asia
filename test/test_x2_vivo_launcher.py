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
