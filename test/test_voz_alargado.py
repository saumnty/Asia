"""«di X lo más alargado posible»: en pantalla se estira; la voz dice la frase sin repetir letras, más despacio."""
import numpy as np

from core.eco import STRETCH_SPEECH, literal_text
from core.voice.reading import Reading
from core.voice.tts import PiperTTS


class Voz:
    def __init__(self):
        self.said = []

    def synthesize(self, text, lentitud=None):
        self.said.append((text, lentitud))
        return np.zeros(10, dtype=np.float32), 22050


class Altavoz:
    def play(self, audio, rate):
        pass

    def stop(self):
        pass


def leer(answer):
    voz = Voz()
    reading = Reading(voz, Altavoz())
    reading.finish(answer)
    assert reading.wait(5)
    return voz.said


def test_la_voz_dice_la_frase_sin_letras_repetidas_y_mas_despacio():
    answer = literal_text("di Te amo lo más alargado posible")

    assert answer.startswith("Teeeee")
    assert leer(answer) == [("Te amo.", STRETCH_SPEECH)]


def test_las_demas_respuestas_se_leen_a_la_velocidad_de_siempre():
    assert leer(literal_text("di Te amo")) == [("Te amo.", None)]


def test_piper_recibe_un_length_scale_mayor_solo_cuando_se_pide():
    configs = []

    class Falsa:
        class config:
            length_scale = 1.1

        def synthesize(self, text, syn_config):
            configs.append(syn_config)
            return []

    tts = PiperTTS({"tts_speaker": None})
    tts.voice = Falsa()
    tts.synthesize("Te amo", lentitud=STRETCH_SPEECH)
    tts.synthesize("Te amo")

    assert configs[0].length_scale == 1.1 * STRETCH_SPEECH
    assert configs[1].length_scale is None
