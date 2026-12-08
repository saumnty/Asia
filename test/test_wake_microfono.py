"""Si el micrófono falla, «Oye Asia» avisa una vez, lo anota y no se queda muda."""
from contextlib import contextmanager

import launcher
from core import paths
from core.actions.voice import WAKE_SETTING
from core.permissions.audit import entry_line, recent_entries
from core.voice.wake import NO_AUDIO, WakeListener
from test_wake import FakeMicrophone, FakeModel, InterruptibleRead


class BrokenMicrophone:
    @contextmanager
    def open(self):
        raise OSError("Invalid input device")
        yield


class Voice:
    speaking = False

    def __init__(self, microphone):
        self.microphone = microphone

    def wake_listener(self, on_wake):
        return WakeListener(FakeModel(), self.microphone, 0.5, on_wake)


def wake_once(voice):
    listener = launcher.start_wake(voice, InterruptibleRead([]), {WAKE_SETTING: True})
    listener.thread.join(5)
    assert not listener.thread.is_alive()
    return listener


def test_avisa_una_sola_vez_y_lo_anota(capsys):
    voice = Voice(BrokenMicrophone())

    wake_once(voice)
    wake_once(voice)

    err = capsys.readouterr().err
    assert err.count("No puedo escuchar") == 1 and "Invalid input device" in err
    entries = recent_entries(0, paths.PERMISSIONS_AUDIT_FILE)
    assert len(entries) == 1 and "Invalid input device" in entry_line(entries[0])


def test_un_microfono_sin_audio_tambien_avisa(capsys):
    wake_once(Voice(FakeMicrophone(frames=0)))

    assert NO_AUDIO in capsys.readouterr().err


def test_tras_volver_el_audio_un_fallo_nuevo_vuelve_a_avisar(capsys):
    voice = Voice(BrokenMicrophone())
    wake_once(voice)

    # Llega audio un rato y luego se corta: el aviso se rearma.
    class Unplugged(FakeMicrophone):
        @contextmanager
        def open(self):
            self.frames = 3 if self.opened == 0 else 0
            with super().open() as stream:
                yield stream

    voice.microphone = Unplugged()
    wake_once(voice)

    assert capsys.readouterr().err.count("No puedo escuchar") == 2
