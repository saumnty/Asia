"""Lectura frase por frase (J2): suena mientras se escribe; Enter, Ctrl+C o escuchar la cortan."""
import io
import signal
import sys
import threading
import time

import pytest

import launcher
from core import timing
from core.timing import Timings, summary
from core.voice.reading import END, Reading, SentenceSplitter
from test_launcher import FakeBrain
from test_voice_input import FakeSpeaker, FakeTTS, session, silence, speech
from test_voice_output import patient


def split(*chunks):
    splitter = SentenceSplitter()
    parts = [part for chunk in chunks for part in splitter.feed(chunk)]
    return parts, splitter.flush()


class BlockingSpeaker(FakeSpeaker):
    """Cada frase "suena" hasta stop(); con blocking=False, al momento.

    stop() deja el evento puesto y play() lo consume: si stop() llega antes de que empiece
    la frase, no se pierde (con un evento nuevo por frase, esa esperaba los 5 s del tope),
    y la frase siguiente vuelve a sonar hasta otro stop().
    """

    def __init__(self, blocking=True):
        super().__init__()
        self.blocking = blocking
        self.playing = threading.Event()
        self.released = threading.Event()
        self.stops = 0

    def play(self, audio, rate):
        self.played.append((len(audio), rate))
        self.playing.set()

        if self.blocking:
            self.released.wait(5)
            self.released.clear()

    def stop(self):
        self.stops += 1
        self.released.set()


class StreamingRouter:
    """Escribe frase a frase; antes de la última espera a que suene la primera."""

    def __init__(self, chunks, speaker=None):
        self.chunks = chunks
        self.speaker = speaker
        self.sounded_before_end = None

    def chat(self, prompt, on_chunk=None, history_prompt=None):
        for i, chunk in enumerate(self.chunks):
            if i == len(self.chunks) - 1 and self.speaker is not None:
                self.sounded_before_end = self.speaker.playing.wait(5)

            on_chunk(chunk)

        return "".join(self.chunks)


# --- Cortar en frases ------------------------------------------------------------

def test_corta_cada_frase_en_cuanto_termina():
    parts, rest = split("Un grafo bipar", "tito tiene dos lados. Las aris", "tas van de uno al otro. Fin")

    assert parts == ["Un grafo bipartito tiene dos lados.", " Las aristas van de uno al otro."]
    assert rest == " Fin"


def test_no_corta_numeros_listas_ni_archivos():
    parts, rest = split("Pesa 3.5 GB. ", "1. Abre brain.py y mira. ", "2. Listo")

    assert parts == ["Pesa 3.5 GB.", " 1. Abre brain.py y mira."]
    assert rest == " 2. Listo"


def test_espera_a_que_se_cierre_el_bloque_de_codigo():
    parts, _ = split("Usa esto:\n```\nx = 1. ", "y = 2\n", "```\nY listo. ")

    # Nada dentro del bloque: el bloque entero va en un solo tramo.
    assert parts[0] == "Usa esto:\n"
    assert "```\nx = 1. y = 2\n```\n" in "".join(parts[1:])
    assert not any(part.startswith("x = 1") for part in parts)


def test_una_fila_de_tabla_no_se_corta_por_un_punto():
    parts, _ = split("| a. b | c. d |\n", "Sigue. ")

    assert parts == ["| a. b | c. d |\n", "Sigue."]


# --- Leer en orden -----------------------------------------------------------------

def test_lee_en_orden_y_dice_lo_del_codigo_al_final():
    tts, speaker = FakeTTS(), FakeSpeaker()
    reading = Reading(tts, speaker)

    for chunk in ["Primera. ", "Segunda.\n```\nx = 1\n```\n", "Tercera."]:
        reading.feed(chunk)

    reading.finish("Primera. Segunda.\n```\nx = 1\n```\nTercera.")
    assert reading.wait(5)

    assert tts.texts == ["Primera.", "Segunda.", "Tercera.", "Te dejo el código en pantalla."]
    assert reading.spoken == tts.texts and len(speaker.played) == 4


def test_genera_la_siguiente_mientras_suena_la_anterior():
    tts, speaker = FakeTTS(), BlockingSpeaker()
    reading = Reading(tts, speaker)

    reading.feed("Primera. Segunda. ")
    assert speaker.playing.wait(5)

    # La primera sigue sonando y la segunda ya está generada.
    for _ in range(100):
        if len(tts.texts) == 2:
            break
        threading.Event().wait(0.01)

    assert tts.texts == ["Primera.", "Segunda."] and len(speaker.played) == 1
    reading.stop()


def test_stop_corta_y_vacia_la_cola():
    tts, speaker = FakeTTS(), BlockingSpeaker()
    reading = Reading(tts, speaker)

    reading.feed("Una. Dos. Tres. Cuatro. ")
    assert speaker.playing.wait(5)
    reading.stop()
    reading.feed("Cinco. ")
    reading.finish()

    assert reading.wait(5) and not reading.active
    # Se espera a que acaben los dos hilos, no un tiempo: stop() y finish() dejan cada uno
    # su marca de fin, y la de la síntesis puede seguir en la cola cuando acaba el altavoz.
    for thread in reading.threads:
        thread.join(5)

    assert not any(thread.is_alive() for thread in reading.threads)
    assert speaker.stops >= 1 and len(speaker.played) == 1
    assert all(item is END for item in drained(reading.texts)) and "Cinco." not in tts.texts


def drained(pending) -> list:
    items = []

    while not pending.empty():
        items.append(pending.get_nowait())

    return items


def test_primer_audio_en_la_linea_de_tiempos():
    timings = Timings(start=0.0, intent=1.0, answered=9.0, first_audio=2.4)

    assert "total 9,0 s · primer audio 2,4 s" in summary(timings)


# --- En el modo interactivo ------------------------------------------------------

def voice_brain(chunks, speaker=None, **settings):
    brain = FakeBrain(None, stream_output=True, **{launcher.VOICE_SETTING: True, **settings})
    brain.provider_router = StreamingRouter(chunks, speaker)
    return brain


def test_la_primera_frase_suena_antes_de_que_termine_la_respuesta(capsys):
    voice, _ = session([])
    voice._speaker = speaker = BlockingSpeaker(blocking=False)
    brain = voice_brain(["Un grafo bipartito tiene dos lados. ", "Las aristas cruzan. ", "Fin."], speaker,
                        **{timing.SETTING: True})

    launcher.interactive_mode(brain, read=patient(["qué es un grafo bipartito", "salir"], voice), voice=voice)

    assert brain.provider_router.sounded_before_end is True
    assert voice.tts.texts == ["Un grafo bipartito tiene dos lados.", "Las aristas cruzan.", "Fin."]
    [line] = [l for l in capsys.readouterr().err.splitlines() if l.startswith("[tiempos]")]
    assert " · primer audio " in line


def test_una_linea_nueva_corta_la_lectura():
    voice, _ = session([])
    voice._speaker = speaker = BlockingSpeaker()
    brain = voice_brain(["Una. ", "Dos. ", "Tres."])
    lines = ["hola", "otra", "salir"]
    sent = []

    def read(prompt):
        # Después de la primera, cada línea llega mientras suena "Una.".
        if sent:
            assert speaker.playing.wait(5)
            speaker.playing.clear()

        sent.append(lines[len(sent)])
        return sent[-1]

    launcher.interactive_mode(brain, read=read, voice=voice)

    # Cada línea cortó la lectura: no sonó el resto.
    assert speaker.stops >= 2 and len(speaker.played) == 2
    assert brain.processed == ["hola", "otra"]


def test_enter_mientras_escribe_corta_la_lectura(monkeypatch, capsys):
    monkeypatch.setattr(launcher, "enter_pressed", lambda: True)
    voice, _ = session([])
    brain = voice_brain(["Una. ", "Dos. ", "Tres."])

    launcher.interactive_mode(brain, read=patient(["hola", "salir"], voice), voice=voice)

    out = capsys.readouterr()
    assert "(Lectura cortada.)" in out.err
    # La respuesta se escribe entera.
    assert "Una. Dos. Tres." in out.out
    assert len(voice.tts.texts) <= 1


def test_el_aviso_de_lectura_cortada_no_parte_la_respuesta(monkeypatch):
    # Caso real: "Lo / (Lectura cortada.) / s subtítulos…". Pantalla = stdout y stderr juntos.
    screen = io.StringIO()
    monkeypatch.setattr(sys, "stdout", screen)
    monkeypatch.setattr(sys, "stderr", screen)
    monkeypatch.setattr(launcher, "enter_pressed", lambda: True)
    voice, _ = session([])
    brain = voice_brain(["Lo", "s subtítulos salen. ", "Fin."])

    launcher.interactive_mode(brain, read=patient(["hola", "salir"], voice), voice=voice)

    assert "Los subtítulos salen. Fin.\n(Lectura cortada.)\n" in screen.getvalue()
    assert screen.getvalue().count("(Lectura cortada.)") == 1


def test_ctrl_c_mientras_escribe_avisa_al_terminar_la_respuesta(capsys):
    notice = launcher.CutNotice()
    reading = Reading(FakeTTS(), BlockingSpeaker())
    reading.feed("Una. ")

    with launcher.ctrl_c_stops(reading, notice):
        signal.raise_signal(signal.SIGINT)

    assert not reading.active and "(Lectura cortada.)" not in capsys.readouterr().err
    notice.flush()
    notice.flush()
    assert capsys.readouterr().err == "(Lectura cortada.)\n"


def test_ctrl_c_en_el_prompt_corta_la_lectura_y_asia_sigue(capsys):
    voice, _ = session([])
    voice._speaker = speaker = BlockingSpeaker()
    brain = voice_brain(["Una. ", "Dos."])
    lines = iter(["hola", KeyboardInterrupt, "otra", "salir"])

    def read(prompt):
        line = next(lines)

        if line is KeyboardInterrupt:
            assert speaker.playing.wait(5)
            raise KeyboardInterrupt

        return line

    launcher.interactive_mode(brain, read=read, voice=voice)

    out = capsys.readouterr()
    assert brain.processed == ["hola", "otra"]
    assert "(Lectura cortada.)" in out.err and speaker.stops >= 1


def test_ctrl_c_sin_lectura_cierra_asia(capsys):
    def read(prompt):
        raise KeyboardInterrupt

    launcher.interactive_mode(FakeBrain("hecho"), read=read)

    assert capsys.readouterr().out.rstrip().endswith("Asia apagada.")


def test_ctrl_c_mientras_escribe_corta_la_lectura_no_la_respuesta():
    reading = Reading(FakeTTS(), BlockingSpeaker())
    reading.feed("Una. ")

    with launcher.ctrl_c_stops(reading):
        signal.raise_signal(signal.SIGINT)

    assert not reading.active

    # Sin nada sonando, Ctrl+C es Ctrl+C.
    with pytest.raises(KeyboardInterrupt), launcher.ctrl_c_stops(reading):
        signal.raise_signal(signal.SIGINT)


def test_volver_a_escuchar_corta_la_lectura():
    voice, _ = session(speech(1) + silence(1))
    voice._speaker = speaker = BlockingSpeaker()
    reading = voice.start_reading()
    reading.feed("Una. Dos. ")
    assert speaker.playing.wait(5)

    voice.listen()

    assert not reading.active and speaker.stops >= 1


def test_asia_voz_con_mensaje_lee_todo_y_espera():
    voice, _ = session([])

    spoken = voice.speak("Hola. ¿Qué tal?")

    assert voice.tts.texts == ["Hola.", "¿Qué tal?"]
    assert spoken.text == "Hola. ¿Qué tal?" and len(voice.speaker.played) == 2


def read_all(answer, **options):
    reading = Reading(FakeTTS(), FakeSpeaker(), **options)
    reading.finish(answer)
    assert reading.wait(5)
    return reading


def test_la_voz_lee_hasta_el_tope_y_lo_dice(capsys):
    reading = read_all("Te amo mucho. " * 500, max_chars=200)

    assert reading.spoken[-1] == "El resto está en pantalla."
    assert sum(map(len, reading.spoken[:-1])) <= 200
    assert "[Voz: leí solo el principio" in capsys.readouterr().err


@pytest.mark.parametrize("answer", ["Te am" + "o" * 60000, "Te amo" + "." * 60000, "Te amo " * 9000], ids=["letras", "puntos", "palabras"])
def test_un_texto_alargadisimo_no_cuelga_la_voz(answer):
    start = time.perf_counter()
    reading = read_all(answer)

    assert time.perf_counter() - start < 5
    assert all(len(piece) <= 300 for piece in reading.spoken)
    assert sum(map(len, reading.spoken)) <= 2000 + len("El resto está en pantalla.")


def test_llegando_a_trozos_tampoco(capsys):
    reading = Reading(FakeTTS(), FakeSpeaker())
    start = time.perf_counter()

    for _ in range(5000):
        reading.feed("....")

    reading.finish()
    assert reading.wait(5) and time.perf_counter() - start < 5


def test_una_respuesta_normal_se_lee_entera_y_sin_aviso(capsys):
    reading = read_all("Un grafo bipartito tiene dos grupos. Las aristas van de uno al otro.")

    assert reading.spoken == ["Un grafo bipartito tiene dos grupos.", "Las aristas van de uno al otro."]
    assert "Voz:" not in capsys.readouterr().err


def test_los_puntos_suspensivos_separados_siguen_cortando_la_frase():
    assert SentenceSplitter().feed("Bueno ... sigue") == ["Bueno ..."]


def test_max_chars_invalido_usa_el_de_por_defecto():
    from core.voice import reading as r

    for malo in (None, "dos mil", [1]):
        assert r.Reading(None, None, max_chars=malo).max_chars == r.MAX_SPOKEN_CHARS

    assert r.Reading(None, None, max_chars="50").max_chars == 50
    assert r.Reading(None, None, max_chars=-3).max_chars == 0
