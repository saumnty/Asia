"""/pulsar usa el mismo micrófono y session.listen que Enter; el modo nativo remuestrea y el informe dice el camino."""
import sys
from types import SimpleNamespace

import numpy as np

from core.voice import audio
from core.x2 import voz_manos


class FakeStream:
    latency = 0.05

    def __init__(self, **kw):
        self.kw = kw
        FakeSD.abiertos.append(kw)

    def __enter__(self):
        tasa, bloque = self.kw["samplerate"], self.kw["blocksize"]
        t = np.arange(bloque * 20) / tasa
        onda = (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)

        for i in range(20):
            self.kw["callback"](onda[i * bloque:(i + 1) * bloque, None], bloque, None, None)

        return self

    def __exit__(self, *a):
        return False


class FakeSD:
    abiertos = []
    InputStream = FakeStream

    @staticmethod
    def query_devices(kind=None):
        return {"index": 1, "name": "Micro falso", "default_samplerate": 44100.0, "max_input_channels": 2}


def leer(mic):
    FakeSD.abiertos = []

    with mic.open() as tramos:
        return [t for t in tramos]


def test_por_defecto_abre_a_16k_como_enter(monkeypatch):
    monkeypatch.setitem(sys.modules, "sounddevice", FakeSD)
    mic = audio.Microphone()
    tramos = leer(mic)

    assert FakeSD.abiertos[0]["samplerate"] == 16000 and FakeSD.abiertos[0]["blocksize"] == audio.FRAME
    assert len(tramos) == 20 and all(len(t) == audio.FRAME for t in tramos)
    assert mic.ruta["modo"] == "directo" and mic.ruta["frecuencia"] == 16000


def test_nativo_abre_a_la_frecuencia_propia_y_entrega_tramos_de_16k(monkeypatch):
    monkeypatch.setitem(sys.modules, "sounddevice", FakeSD)
    mic = audio.Microphone(nativo=True)
    tramos = leer(mic)
    señal = np.concatenate(tramos)

    assert FakeSD.abiertos[0]["samplerate"] == 44100 and mic.ruta["modo"].startswith("frecuencia propia")
    assert all(len(t) == audio.FRAME for t in tramos) and 19 <= len(tramos) <= 20     # 20 bloques de 32 ms a 44,1 kHz → ~20 tramos de 32 ms a 16 kHz
    assert 0.3 < float(np.abs(señal[2000:]).max()) < 0.6                              # la onda sigue ahí, sin saltos ni ceros
    cruces = int(np.sum(np.diff(np.sign(señal[2000:])) != 0))
    esperados = 2 * 440 * (len(señal) - 2000) / 16000
    assert abs(cruces - esperados) < 0.05 * esperados                                 # sigue siendo 440 Hz


def test_el_modo_nativo_de_pulsar_es_temporal_y_el_informe_dice_el_camino(monkeypatch):
    monkeypatch.setitem(sys.modules, "sounddevice", FakeSD)
    mic = audio.Microphone()
    sesion = SimpleNamespace(microphone=mic)

    with voz_manos.microfono_modo(sesion, True):
        assert mic.nativo is True
        leer(mic)

    assert mic.nativo is False
    with voz_manos.microfono_modo(sesion, False):
        assert mic.nativo is False

    leer(mic)
    texto = voz_manos.ruta_micro(sesion)
    assert "directo" in texto and "16000 Hz" in texto and f"blocksize {audio.FRAME}" in texto and "50 ms" in texto
    assert "el mismo session.listen que Enter" in texto
    assert "no se abrió" in voz_manos.ruta_micro(SimpleNamespace())


def test_audio_todo_ceros_sugiere_el_modo_nativo():
    datos = voz_manos.Prueba(vista=True, tramos=70, pico=0.0)

    assert "/pulsar prueba nativo" in voz_manos.informe_prueba(datos)
    assert "/pulsar prueba nativo" not in voz_manos.informe_prueba(voz_manos.Prueba(vista=True, tramos=70, pico=0.2))


def test_pulsar_prueba_nativo_enciende_y_off_apaga(tmp_path):
    from core.permissions import PermissionEngine
    from config.settings_manager import SettingsManager
    from core.x2 import cableado

    engine = PermissionEngine(folders=[tmp_path])
    brain = SimpleNamespace(settings=SettingsManager(), sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                            correr_con_permisos=lambda nombre, fn: fn(lambda p, d: ("sí", "texto")))
    SettingsManager.set_overrides({"asia_2_x": True})

    assert "frecuencia propia" in cableado.comando(brain, "/pulsar prueba nativo")
    assert brain.settings.get(voz_manos.NATIVO) is True and brain.settings.get(voz_manos.PRUEBA) is True
    cableado.comando(brain, "/pulsar prueba off")
    assert not brain.settings.get(voz_manos.NATIVO) and not brain.settings.get(voz_manos.PRUEBA)
