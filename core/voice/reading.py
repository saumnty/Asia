"""Lectura frase por frase (J2): la respuesta suena mientras el modelo sigue escribiendo.

SentenceSplitter corta el texto del streaming en frases completas (nunca
dentro de un bloque de código ni de una línea de tabla). Reading las pasa a
voz en un hilo y las reproduce en otro, en orden: mientras suena una frase
ya se está generando la siguiente. stop() corta la lectura y vacía la cola
(Enter, Ctrl+C o volver a escuchar).
"""
import queue
import re
import sys
import threading
import time

from core.voice.normalizar import porcentajes
from core.voice.pronunciation import ends_in_abbreviation
from core.voice.speakable import screen_note, to_speakable

# Fin de frase: punto, "!", "?" o "…" seguido de espacio (no "3.5" ni "1. " de
# una lista numerada, ni "archivo.py"), o un salto de línea.
# Se empieza solo al principio de la racha: desde cada punto de "Te amo......" no acababa nunca.
BOUNDARY = re.compile(r"(?:(?<=[^\d\s.!?…])[.!?…]|(?<=[\d\s])[.!?…](?=[.!?…]))[.!?…]*[\"')\]»]*(?=\s)|\n")
# Topes de lo que va a la voz: lo dicho por respuesta, cada tramo que se le pasa a Piper, las letras seguidas y
# el texto escrito que se mira (con "di te amo lo más alargado posible" se colgaba).
MAX_SPOKEN_CHARS = 2000
PIECE_CHARS = 300
FORCE_CUT_CHARS = 240
MAX_RAW_CHARS = 8000
REPEATED = re.compile(r"(\D)\1{7,}")
REST_ON_SCREEN = "El resto está en pantalla."
TOO_LONG = "[Voz: leí solo el principio; la respuesta completa está en pantalla.]"
FENCE = "```"
END = object()
# En la cola del altavoz, en vez del texto: un aviso fijo, que no es la primera frase.
NOTICE = object()
# Un hallazgo de una revisión: un punto de lista o "Línea N" con algo de texto. "1. Bugs
# posibles" es un título de sección (corto), no un hallazgo.
FINDING_LINE = re.compile(r"^[ \t>]*(?:[-*•]|\d+[.)]|\**l[ií]nea\s+\d+)[ \t*]*(?P<rest>\S.*)$", re.IGNORECASE)
MIN_FINDING_CHARS = 30
# Avisos que, además, hacen esperar al primer hallazgo completo (core/voice/notices.py).
WAITS_FOR_FINDING = {"review"}


def first_finding(text: str):
    """Dónde empieza el primer hallazgo ya completo (con su salto de línea), o None.

    Una revisión empieza con un preámbulo ("Revisión del archivo…") y títulos de
    sección: leerlos en voz alta no dice nada. Se lee desde el primer hallazgo.
    """
    offset = 0

    for line in text.splitlines(keepends=True):
        match = FINDING_LINE.match(line.rstrip("\n"))

        if match and len(match.group("rest").strip("*` ")) >= MIN_FINDING_CHARS:
            return offset if line.endswith("\n") else None

        offset += len(line)

    return None


def table_or_code_line(line: str) -> bool:
    return line.lstrip().startswith("|") or line.startswith(("    ", "\t"))


def pieces(text: str) -> list:
    """text en tramos de PIECE_CHARS como mucho, cortando en un espacio si lo hay."""
    parts = []

    while len(text) > PIECE_CHARS:
        cut = text.rfind(" ", 1, PIECE_CHARS + 1)
        cut = cut if cut > 0 else PIECE_CHARS
        parts.append(text[:cut])
        text = text[cut:].lstrip()

    return [*parts, text] if text else parts


class SentenceSplitter:
    """feed(chunk) devuelve los tramos de texto que ya terminaron; flush(), el resto."""

    def __init__(self, prepare=None):
        self.buffer = ""
        self.pos = 0
        # prepare(texto) -> texto: se aplica a lo que aún no se ha cortado, antes de buscar frases.
        self.prepare = prepare

    def feed(self, chunk: str) -> list:
        self.buffer += chunk

        if self.prepare:
            self.buffer = self.buffer[:self.pos] + self.prepare(self.buffer[self.pos:])

        parts = []

        while (cut := self.next_cut()) is not None:
            parts.append(self.buffer[self.pos:cut])
            self.pos = cut

        return parts

    def next_cut(self):
        for match in BOUNDARY.finditer(self.buffer, self.pos):
            end = match.end()

            # Dentro de un bloque de código: se espera a que se cierre.
            if self.buffer.count(FENCE, self.pos, end) % 2:
                continue

            # Un punto dentro de una fila de tabla o de código indentado no corta la línea.
            line_start = self.buffer.rfind("\n", 0, match.start()) + 1

            if match.group() != "\n" and table_or_code_line(self.buffer[line_start:end]):
                continue

            # "Dr. Pérez": el punto de una abreviatura no termina la frase.
            if match.group() == "." and ends_in_abbreviation(self.buffer[self.pos:end]):
                continue

            return end

        return self.forced_cut()

    def forced_cut(self):
        """Sin fin de frase en FORCE_CUT_CHARS («Teeee amoooo…», una lista sin puntos): se corta en el
        último espacio, o a media palabra si no hay. Sin esto no sonaba nada hasta el final de la respuesta."""
        if len(self.buffer) - self.pos <= FORCE_CUT_CHARS or self.buffer.count(FENCE, self.pos) % 2:
            return None

        limit = self.pos + FORCE_CUT_CHARS
        line_start = self.buffer.rfind("\n", 0, limit) + 1

        # Una fila de tabla o de código larga no se parte: la voz no la lee y, partida, su segunda mitad
        # (sin la «|» del principio) sí se leería. Se espera al salto de línea; MAX_RAW_CHARS acota la espera.
        if table_or_code_line(self.buffer[line_start:limit]):
            return None
        cut = self.buffer.rfind(" ", self.pos + 1, limit)

        return cut + 1 if cut > self.pos else limit

    def flush(self) -> str:
        rest = self.buffer[self.pos:]
        self.pos = len(self.buffer)
        return rest


class Reading:
    """Una respuesta que se lee frase por frase. timings: la medición del mensaje (--timing)."""

    def __init__(self, tts, speaker, timings=None, notices=None, normalizar=False, max_chars=MAX_SPOKEN_CHARS):
        try:
            self.max_chars = max(int(max_chars), 0)
        except (TypeError, ValueError):
            self.max_chars = MAX_SPOKEN_CHARS
        self.said_chars = self.raw_chars = 0
        # Diagnóstico (core/voice/diagnostico.py, solo con --timing): segundos y conteos, nunca texto.
        self.split_seconds = self.tts_max_seconds = self.play_seconds = self.play_max_seconds = 0.0
        self.pieces_said = self.synth_count = 0
        self.first_piece_at = self.finished_at = None
        self.on_done = None
        self.truncated = False
        self.tts = tts
        self.normalizar = normalizar          # asia_2_x
        # Avisos ya sintetizados (core/voice/notices.py).
        self.notices = notices
        # Texto guardado hasta el primer hallazgo completo (review), o None.
        self.waiting = None
        # Más despacio solo en esta respuesta (core/eco.py, «lo más alargado posible»); None, lo normal.
        self.lentitud = None
        self.speaker = speaker
        self.timings = timings
        # Con asia_2_x, «50%» se expande antes de separar frases (si no, el «%» suelto sonaba con una pausa).
        self.splitter = SentenceSplitter(porcentajes if normalizar else None)
        self.texts = queue.Queue()
        self.audios = queue.Queue()
        self.stopped = threading.Event()
        self.first_audio = threading.Event()
        self.done = threading.Event()
        self.spoken = []
        self.tts_seconds = 0.0
        self.audio_seconds = 0.0
        self.error = None
        self.threads = [
            threading.Thread(target=self.synthesize_all, name="asia-tts", daemon=True),
            threading.Thread(target=self.play_all, name="asia-speaker", daemon=True),
        ]

        for thread in self.threads:
            thread.start()

    # --- Entrada (hilo principal) -----------------------------------------------

    def feed(self, chunk: str):
        # Revisión con voz: lo de antes del primer hallazgo completo no se lee.
        if self.waiting is not None:
            self.waiting += chunk or ""
            start = first_finding(self.waiting)

            if start is None:
                return

            chunk, self.waiting = self.waiting[start:], None

        chunk = chunk or ""
        room = max(MAX_RAW_CHARS - self.raw_chars, 0)
        self.raw_chars += len(chunk)

        if len(chunk) > room:
            self.truncated = True
            chunk = chunk[:room]
            corte = max(chunk.rfind(" "), chunk.rfind("\n"))

            # Sin partir una palabra (o una clave larga) por la mitad.
            if corte > 0:
                chunk = chunk[:corte]

        split_start = time.perf_counter()
        parts = self.splitter.feed(chunk)
        self.split_seconds += time.perf_counter() - split_start

        for part in parts:
            self.say(to_speakable(part, note=False, normalizar=self.normalizar))

    def finish(self, answer: str | None = None):
        """Fin de la respuesta: lo que quedaba y "te dejo el código en pantalla" si hacía falta.

        Una respuesta con .voz (core/eco.py) se oye así, no como está escrita."""
        if spoken := getattr(answer, "voz", None):
            self.lentitud, answer = answer.lentitud, spoken

        # Sin un hallazgo completo (una revisión sin puntos), se lee todo, como antes.
        if self.waiting is not None:
            waited, self.waiting = self.waiting, None
            answer = answer if answer and not waited else None
            self.feed(waited)

        if answer and not self.splitter.buffer:
            self.feed(answer)

        self.say(to_speakable(self.splitter.flush(), note=False, normalizar=self.normalizar))
        self.say(screen_note(answer if answer is not None else self.splitter.buffer))

        if self.truncated and not self.stopped.is_set():
            self.texts.put(REST_ON_SCREEN)
            print(TOO_LONG, file=sys.stderr)

        self.texts.put(END)

    def say(self, text: str):
        """A la cola de Piper, en tramos y hasta max_chars por respuesta."""
        for piece in pieces(REPEATED.sub(lambda m: m.group(1) * 8, text or "")):
            if self.stopped.is_set():
                return

            if self.said_chars + len(piece) > self.max_chars:
                self.truncated = True
                self.said_chars = self.max_chars
                return

            self.said_chars += len(piece)
            self.pieces_said += 1
            self.first_piece_at = self.first_piece_at or time.perf_counter()
            self.texts.put(piece)

    def notice(self, key: str):
        """El aviso fijo, sin pasar por Piper: va directo a la cola del altavoz.

        Antes de la respuesta: lo que se sintetice después suena detrás.
        """
        if key in WAITS_FOR_FINDING:
            self.waiting = ""

        if self.notices is None or self.stopped.is_set():
            return

        try:
            audio, rate = self.notices.audio(key)
        except Exception as e:
            self.fail(e)
            return

        self.audios.put((NOTICE, audio, rate))

    def stop(self):
        """Corta la lectura: vacía las colas y para el audio que suena."""
        self.stopped.set()

        for pending in (self.texts, self.audios):
            while True:
                try:
                    pending.get_nowait()
                except queue.Empty:
                    break

        self.texts.put(END)
        self.audios.put(END)

        try:
            self.speaker.stop()
        except Exception:
            pass

    @property
    def active(self) -> bool:
        return not self.done.is_set() and not self.stopped.is_set()

    def wait(self, timeout=None) -> bool:
        return self.done.wait(timeout)

    def wait_first_audio(self, timeout=None) -> bool:
        """Espera a que suene la primera frase (o a que termine sin nada que leer)."""
        start = time.perf_counter()

        while not self.first_audio.wait(0.05):
            if self.done.is_set() or timeout is not None and time.perf_counter() - start > timeout:
                return False

        return True

    # --- Hilos ------------------------------------------------------------------

    def synthesize_all(self):
        while (text := self.texts.get()) is not END:
            if self.stopped.is_set():
                break

            try:
                start = time.perf_counter()
                audio, rate = (self.tts.synthesize(text) if self.lentitud is None
                               else self.tts.synthesize(text, lentitud=self.lentitud))
                spent = time.perf_counter() - start
                self.tts_seconds += spent
                self.tts_max_seconds = max(self.tts_max_seconds, spent)
                self.synth_count += 1
            except Exception as e:
                self.fail(e)
                break

            self.audios.put((text, audio, rate))

        self.audios.put(END)

    def play_all(self):
        try:
            while (item := self.audios.get()) is not END:
                if self.stopped.is_set():
                    break

                text, audio, rate = item

                if text is NOTICE:
                    if self.timings is not None and self.timings.notice_audio is None:
                        self.timings.notice_audio = time.perf_counter()

                    try:
                        self.speaker.play(audio, rate)
                    except Exception as e:
                        self.fail(e)
                        break

                    continue

                if not self.first_audio.is_set():
                    if self.timings is not None and self.timings.first_audio is None:
                        self.timings.first_audio = time.perf_counter()

                    self.first_audio.set()

                self.spoken.append(text)
                self.audio_seconds += len(audio) / rate if rate else 0.0

                play_start = time.perf_counter()

                try:
                    self.speaker.play(audio, rate)
                except Exception as e:
                    self.fail(e)
                    break
                finally:
                    spent = time.perf_counter() - play_start
                    self.play_seconds += spent
                    self.play_max_seconds = max(self.play_max_seconds, spent)
        finally:
            self.finished_at = time.perf_counter()
            self.done.set()

            if self.on_done is not None:
                try:
                    self.on_done()
                except Exception:
                    pass

    def fail(self, error):
        """Un fallo de la voz no pierde la respuesta: ya está en pantalla."""
        if self.error is None:
            self.error = error
            print(f"No pude leer la respuesta en voz alta: {error}", file=sys.stderr)

        self.stopped.set()
