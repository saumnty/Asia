"""Whisper se calienta al arrancar con voz: la primera frase hablada no paga la carga."""
import sys
import threading
import types

import numpy as np

import launcher
from core.voice import DEFAULT_VOICE_SETTINGS
from core.voice.stt import FasterWhisperSTT
from test_launcher import FakeBrain, reader
from test_voice_input import FakeSTT, session
from test_voice_output import patient


class WarmingSTT(FakeSTT):
    def __init__(self):
        super().__init__()
        self.warms = []

    def warm(self, prompt=""):
        self.warms.append((threading.current_thread().name, prompt))


def voice_session():
    voice, _ = session([])
    voice._stt = WarmingSTT()
    return voice


def test_con_voz_desde_el_arranque_se_calienta_en_otro_hilo():
    voice = voice_session()
    brain = FakeBrain("hecho", **{launcher.VOICE_SETTING: True})

    launcher.interactive_mode(brain, read=patient(["salir"], voice), voice=voice)
    voice.stt_preload.join(5)

    assert voice._stt.warms == [("asia-whisper", "Órdenes para Asia: abre.")]


def test_sin_voz_no_se_calienta():
    voice = voice_session()

    launcher.interactive_mode(FakeBrain("hecho"), read=reader(["hola", "salir"]), voice=voice)

    assert voice.stt_preload is None and voice._stt.warms == []


def test_se_calienta_una_vez_y_liberar_permite_otra():
    voice = voice_session()
    stt = voice._stt

    first = voice.preload_stt()

    assert voice.preload_stt() is first
    first.join(5)
    voice.unload()
    assert voice.stt_preload is None and len(stt.warms) == 1


def test_un_motor_sin_calentamiento_no_falla():
    voice, _ = session([])

    assert voice.preload_stt() is None


def test_un_fallo_del_calentamiento_no_se_muestra(capsys):
    class Broken(WarmingSTT):
        def warm(self, prompt=""):
            raise RuntimeError("falta el modelo")

    voice, _ = session([])
    voice._stt = Broken()

    voice.preload_stt().join(5)

    assert capsys.readouterr().err == ""


def test_el_calentamiento_transcribe_un_segundo_de_silencio(monkeypatch):
    stt = FasterWhisperSTT(DEFAULT_VOICE_SETTINGS)
    heard = []
    monkeypatch.setattr(stt, "transcribe", lambda audio, prompt="": heard.append((audio, prompt)))

    stt.warm("vocabulario")

    audio, prompt = heard[0]
    assert len(audio) == 16000 and not audio.any() and prompt == "vocabulario"


def test_whisper_carga_una_sola_vez_aunque_la_frase_llegue_con_el_calentamiento(monkeypatch, tmp_path):
    (tmp_path / "model.bin").write_bytes(b"x")
    builds = []

    class FakeModel:
        def __init__(self, *args, **kwargs):
            builds.append(1)
            threading.Event().wait(0.05)

        def transcribe(self, audio, **kwargs):
            return [types.SimpleNamespace(text=" hola ")], None

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeModel))
    stt = FasterWhisperSTT(DEFAULT_VOICE_SETTINGS)
    monkeypatch.setattr(stt, "model_path", lambda: tmp_path)
    texts = []
    threads = [
        threading.Thread(target=stt.warm),
        threading.Thread(target=lambda: texts.append(stt.transcribe(np.zeros(16000, dtype=np.float32)))),
    ]

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join(5)

    assert builds == [1] and texts == ["hola"]
