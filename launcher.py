import argparse
import re
import signal
import sys
import textwrap
import threading
import time
from collections import deque
from contextlib import contextmanager, nullcontext, redirect_stderr, redirect_stdout
from functools import wraps
from pathlib import Path

# No se cambia de carpeta: los datos internos de Asia usan rutas absolutas
# (core/paths.py) y las rutas que da el usuario se resuelven contra la
# carpeta desde la que llamó a Asia.
from core.attachments import (
    STDIN_LABEL,
    MissingAttachment,
    at_path,
    build_chat_prompt,
    corrected_message,
    decode,
    extract_attachments,
    file_attachments,
    history_prompt,
    is_image,
    make_attachment,
    quote_path,
    read_stdin,
    truncation_warnings,
)
from config.settings_manager import SettingsManager
from core.path_completion import make_completer
from core import timing
from core import diagnostico as registro_fallos
from core.voice import diagnostico
from core.actions.models import command_text, set_session
from core.actions.voice import SILENT_BLOCKS, SILENT_SETTING, VOICE_SETTING, WAKE_SETTING, voice_command
from core.voice import meeting as z3
from core.voice import posturas
from core.commands import is_launcher_command, launcher_argument, looks_like_exit, options_text, resolve
from core.recent_facts import is_affirmative
from core.confidential import LOCAL_MODE, OPEN_MODE, current_mode
from core.model_selection import model_for
from core.provenance import ADJUNTO, CIFRADO, IMAGEN, USUARIO, Fragment, request_sources
from core.memory_review import find_proposals
from core.reflection import DEFAULT_SUMMARY_IDLE, SessionLog, SessionSummarizer, close_session, local_model, opening_text
from core.paths import PROJECT_ROOT
from core.permissions import puente
from core.permissions.audit import log_decision
from providers.ollama_models import full_name, installed_models as ollama_installed_models
from core.session import Session
from core import flag_2x
from core.window import CaptureWindow, WindowError, WindowOutput
from core.window_session import window_conversation
from core.brain import Brain
from providers.provider_router import ProviderRouter

Session.set_paths(
    project_root=PROJECT_ROOT,
    user_cwd=Path.cwd(),
)


DEFAULT_ATTACHMENT_MAX_CHARS = 20000

# Instrucción cuando solo llegan archivos (--file) sin texto.
DEFAULT_FILE_REQUEST = "Explica el contenido de los archivos adjuntos."
# "/pegar" sin pregunta.
PASTED_IMAGE_REQUEST = "Lee el texto de esta imagen y dime qué dice"

# Modo multilínea del modo interactivo: "explica esto <<", líneas, "FIN".
MULTILINE_START = "<<"
MULTILINE_END = "FIN"
# FIN como última palabra de una línea ("return x FIN").
TRAILING_END = re.compile(rf"\s+{MULTILINE_END}\s*$")
PASTED_LABEL = "texto pegado"


def warn(messages):
    for message in messages:
        print(message, file=sys.stderr)


def publica_estado(estado):
    """La app de escritorio ve qué hace Asia mientras dura la función (no hace nada con el servicio apagado)."""
    def envolver(funcion):
        @wraps(funcion)
        def envuelta(*args, **kwargs):
            show_state(None, estado)
            try:
                return funcion(*args, **kwargs)
            finally:
                show_state(None, "libre")
        return envuelta
    return envolver


@publica_estado("pensando")
def respond(brain, text, prefix="", attachments=(), use_actions=True, text_label=USUARIO, speak=None, heard=None,
            voice=None, cuttable=False, via=None):
    """Procesa un mensaje e imprime la respuesta.

    Si Brain no reconoce una acción (devuelve None), el mensaje se trata
    como conversación normal con el provider, con el contenido de los
    adjuntos. use_actions=False va directo al chat (p. ej. contenido por
    stdin, que no tiene una ruta que una acción pueda leer).

    El texto y los adjuntos quedan registrados con su procedencia
    (core/provenance.py) para que el router no los mande afuera sin
    autorización.

    voice (modo voz interactivo): la respuesta se lee frase por frase
    mientras se escribe y sigue sonando al volver al prompt. speak (una sola
    ejecución, asia --voz "mensaje"): se lee entera al final.

    cuttable (modo interactivo): Ctrl+C corta la respuesta y se vuelve al
    prompt; el turno cortado no queda en el historial. Con voz, si algo
    suena, el primer Ctrl+C corta solo la lectura (ctrl_c_stops).
    """
    print(prefix, end="", flush=True)
    # Por dónde llegó el mensaje: así la bitácora de permisos dice "usuario:voz" o "usuario:texto".
    puente.entrada(via or ("voz" if heard is not None else "texto"))

    sources = [Fragment(text_label, text)] + [Fragment(ADJUNTO, a.content) for a in attachments]

    # Un adjunto que cifraste o descifraste con Asia marca todo el turno como «cifrado»: no sale a ningún proveedor.
    from core.x2 import cifrado_registro

    if any(getattr(a, "path", None) and cifrado_registro.es_confidencial(a.path) for a in attachments) \
            or cifrado_registro.menciona_confidencial(text):
        sources.append(Fragment(CIFRADO, "adjunto cifrado con Asia"))

    # 2.x: lo que sale de una imagen es confidencial; el turno entero no puede salir de este equipo.
    if flag_2x.activo(brain.settings) and any(is_image(getattr(a, "path", None)) for a in attachments):
        sources.append(Fragment(IMAGEN, "adjunto de imagen"))

    # Con --timing o "/tiempos", una línea de tiempos al final (por stderr,
    # para no mezclarla con la respuesta si la salida va a un archivo). Si
    # el mensaje los activa o los quita, esa vez no se muestra.
    measuring = timing.enabled(brain.settings)
    measurement = timing.measure_request() if measuring else nullcontext()

    with measurement as timings, request_sources(*sources):
        remember = getattr(brain, "remember_said", None)

        if not use_actions and text_label == USUARIO and remember:
            remember(text)

        if heard is not None:
            timing.record_voice("stt", heard.stt_seconds, heard.audio_seconds, heard.recorded_seconds)

        reading = start_reading(voice)
        notice = CutNotice()

        # Con --timing, los tiempos por etapa de la voz van a logs/voz_diagnostico.jsonl (sin texto).
        if measuring and reading is not None:
            reading.on_done = lambda: diagnostico.anota(timings, reading, "lectura")

        with ctrl_c_stops(reading, notice):
            try:
                answer = respond_in_context(brain, text, attachments, use_actions, reading, notice)
            except KeyboardInterrupt:
                if not cuttable:
                    raise

                print(RESPONSE_CUT, file=sys.stderr)
                answer = None

            notice.flush()

            timing.mark_answered()

            if reading is not None:
                reading.finish(answer or "")

                # La línea de tiempos lleva cuándo empezó a sonar la primera frase.
                if measuring:
                    reading.wait_first_audio(timeout=FIRST_AUDIO_WAIT)

                    # La lectura sigue: queda esta línea (momento «turno»); al terminar se anota la «lectura».
                    if reading.active:
                        diagnostico.anota(timings, reading, "turno")

            speak_answer(speak, answer)

    if measuring and timing.enabled(brain.settings):
        print_timing(timings)

    return answer


def print_timing(timings):
    """La línea de tiempos es un extra: si la consola no la admite (WinError 1), la sesión sigue."""
    try:
        print(timing.summary(timings), file=sys.stderr, flush=True)
    except (OSError, ValueError):     # ValueError: el flujo ya cerrado
        pass


# Lo más que se espera a la primera frase para la línea de --timing.
FIRST_AUDIO_WAIT = 20
READING_CUT = "\n(Lectura cortada.)"
RESPONSE_CUT = "\n(Respuesta cortada.)"


class CutNotice:
    """"(Lectura cortada.)" mientras se escribe la respuesta: sale al terminarla, en su
    propia línea. Impreso al momento partía el texto ("Lo / (Lectura cortada.) / s subtítulos")."""

    def __init__(self):
        self.pending = False

    def cut(self):
        self.pending = True

    def flush(self):
        if self.pending:
            sys.stdout.flush()
            print(READING_CUT.strip(), file=sys.stderr, flush=True)
            self.pending = False


def start_reading(voice):
    """La lectura frase por frase de esta respuesta, o None. Un fallo de la voz no pierde la respuesta."""
    if voice is None:
        return None

    try:
        return voice.start_reading()
    except Exception as e:
        print(f"No pude leer la respuesta en voz alta: {e}", file=sys.stderr)
        return None


@contextmanager
def ctrl_c_stops(reading, notice=None):
    """Mientras se escribe la respuesta, Ctrl+C corta la lectura (no la respuesta ni Asia).

    Si no hay nada sonando, Ctrl+C hace lo de siempre. notice (CutNotice): el aviso
    espera a que termine la respuesta; sin él, sale al momento.
    """
    if reading is None or threading.current_thread() is not threading.main_thread():
        yield
        return

    def handler(signum, frame):
        if not reading.active:
            raise KeyboardInterrupt

        reading.stop()

        if notice is not None:
            notice.cut()
        else:
            print(READING_CUT, file=sys.stderr)

    previous = signal.signal(signal.SIGINT, handler)

    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)


def speak_answer(speak, answer):
    """asia --voz "mensaje": lee la respuesta (ya mostrada en pantalla). Un fallo de la voz no la pierde."""
    if speak is None or not answer:
        return

    try:
        speak(answer)
    except Exception as e:
        print(f"No pude leer la respuesta en voz alta: {e}", file=sys.stderr)


def respond_in_context(brain, text, attachments, use_actions, reading=None, notice=None):
    """Imprime la respuesta y la devuelve. reading: cada trozo del streaming se lee en cuanto completa una frase.
    notice (CutNotice): dónde va el aviso si Enter corta la lectura."""
    def on_chunk(chunk):
        print(chunk, end="", flush=True)

        if reading is not None and reading.active:
            reading.feed(chunk)

            # Enter mientras escribe corta la lectura (la respuesta sigue).
            if enter_pressed():
                reading.stop()

                if notice is not None:
                    notice.cut()
                else:
                    print(READING_CUT, file=sys.stderr)

    streamed = []

    def on_action_chunk(chunk):
        streamed.append(chunk)
        on_chunk(chunk)

    try:
        # Con voz, explain_file y summarize_file escriben y leen a medida que llega la respuesta.
        response = process_streaming(
            brain, text, on_action_chunk if reading is not None else None, reading.notice if reading is not None else None
        ) if use_actions else None

        if response is not None:
            print(rest_of(response, "".join(streamed)))
            return response

        prompt = build_chat_prompt(text, attachments)
        history = history_prompt(text, attachments)

        if brain.settings.get("stream_output", False):
            answer = brain.provider_router.chat(
                prompt,
                on_chunk=on_chunk,
                history_prompt=history
            )
            print()
            return answer

        answer = brain.provider_router.chat(prompt, history_prompt=history)
        print(answer)
        return answer
    except Exception as e:
        print(f"Error inesperado: {e}")
        return None


def process_streaming(brain, text, on_chunk, on_notice=None):
    """brain.process con on_chunk para las acciones que lo usan (core/actions/explore.py).

    on_notice(clave): el aviso fijo de una tarea larga (core/voice/notices.py), con voz.
    """
    if on_chunk is None:
        return brain.process(text)

    previous = getattr(brain, "action_stream", None), getattr(brain, "action_notice", None)
    brain.action_stream, brain.action_notice = on_chunk, on_notice

    try:
        return brain.process(text)
    finally:
        brain.action_stream, brain.action_notice = previous


def rest_of(response, streamed):
    """Lo que falta por escribir: la respuesta entera, o lo que sigue a lo que ya salió a trozos
    ("[Para la explicación completa: …]")."""
    if not streamed:
        return response

    # Lo escrito a trozos no acaba en salto de línea: print lo pone tras lo que falte.
    if response.startswith(streamed):
        return response[len(streamed):]

    return "\n" + response


def prepare_message(brain, text, files=(), block=None, block_label=STDIN_LABEL, missing=None):
    """Resuelve @ruta, --file y un bloque de texto (stdin o pegado con <<).

    Devuelve (texto, adjuntos, use_actions). En el texto, cada @ruta y cada
    --file quedan como ruta absoluta para que las acciones de Brain (revisar,
    explicar...) encuentren el archivo.

    También devuelve la etiqueta del texto (core/provenance.py): "usuario",
    salvo que el mensaje sea un bloque pegado o stdin sin instrucción, que
    es "adjunto".

    Si un adjunto no existe devuelve None: el mensaje no se envía (el modelo
    respondería sobre un archivo que no vio) y el aviso sugiere nombres
    parecidos de la carpeta.
    """
    cwd = Session.get_user_cwd()
    max_chars = brain.settings.get("attachment_max_chars", DEFAULT_ATTACHMENT_MAX_CHARS)

    # "/pegar <pregunta>": la imagen del portapapeles, guardada en una carpeta temporal, como @ruta.
    question = launcher_argument(text, "pegar") if block is None else None

    if question is not None:
        from core.ocr import pasted_image

        image = pasted_image()

        if image is None:
            warn(["No hay una imagen en el portapapeles (copia una captura y vuelve a escribir /pegar)."])
            return None

        text = f"{question.strip() or PASTED_IMAGE_REQUEST} {at_path(str(image))}"

    text, attachments, warnings = extract_attachments(text, cwd, max_chars)
    extra, extra_warnings = file_attachments(files, cwd, max_chars)
    warnings += extra_warnings

    not_found = [w for w in warnings if isinstance(w, MissingAttachment)]

    if not_found:
        # missing: el modo interactivo los guarda para reenviar con un "sí".
        if missing is not None:
            missing.extend(not_found)

        warn(warnings + ["Mensaje no enviado: corrige la ruta y vuelve a intentarlo."])
        return None

    if extra:
        text = (text.strip() or DEFAULT_FILE_REQUEST) + " " + " ".join(
            quote_path(a.path) for a in extra
        )
        attachments += extra

    # El texto de una imagen va al chat: las acciones (explicar, revisar) leerían el archivo.
    use_actions = not any(is_image(a.path) for a in attachments)
    text_label = USUARIO

    if block is not None:
        if text.strip():
            attachments.append(make_attachment(block_label, block, max_chars))
            use_actions = False
        else:
            # Sin instrucción, el bloque (stdin o pegado) es el mensaje.
            text = block
            text_label = ADJUNTO

    warn(warnings + truncation_warnings(attachments))

    return text, attachments, use_actions, text_label


def make_reader(on_text=None):
    """input() con autocompletado de @ruta si prompt_toolkit está disponible.

    Sin terminal (p. ej. salida redirigida) o sin prompt_toolkit, input().
    on_text(texto) recibe lo que se va escribiendo (la precarga anticipada,
    core/early_load.py); con input() no hay forma de verlo.
    """
    if not sys.stdin.isatty():
        return input

    try:
        from prompt_toolkit import PromptSession

        session = PromptSession(
            completer=make_completer(Session.get_user_cwd),
            complete_while_typing=True
        )
    except Exception:
        return input

    if on_text:
        session.default_buffer.on_text_changed += lambda buffer: on_text(buffer.text)

    return PromptReader(session)


# Lo que devuelve la lectura cuando la corta la palabra de activación, no el usuario.
WAKE_LINE = "\x00palabra de activación"
# Y cuando la corta la ventanita: llegó un mensaje o se cerró.
WINDOW_LINE = "\x00ventana"
# Y cuando la corta la tecla de pulsar-y-hablar (2.x).
TALK_LINE = "\x00tecla de hablar"
TALK_NOTHING = "(No te oí. Mantén la tecla mientras hablas y suéltala al terminar.)"


class PromptReader:
    """session.prompt, con interrupt(): la palabra de activación o la ventanita cortan la línea
    desde otro hilo.

    Si llega antes de que empiece el prompt, la siguiente lectura la devuelve sin esperar.
    Con la ventanita, la línea cortada se borra de la terminal y lo escrito a medias vuelve
    en la lectura siguiente.
    """

    def __init__(self, session):
        self.session = session
        self.pending = None
        self.draft = ""
        self.lock = threading.Lock()

    def __call__(self, prompt=""):
        with self.lock:
            pending, self.pending = self.pending, None

        if pending is not None:
            return pending

        app = getattr(self.session, "app", None)

        if app is not None:
            app.erase_when_done = False

        draft, self.draft = self.draft, ""
        return self.session.prompt(prompt, default=draft, pre_run=self.deliver_pending)

    def deliver_pending(self):
        """Lo que llegó mientras el prompt arrancaba: sin esto esperaría a la siguiente línea."""
        with self.lock:
            pending, self.pending = self.pending, None

        if pending is not None:
            self.leave(pending)

    def leave(self, result):
        """Cierra la línea que se está leyendo con result (en el hilo del prompt)."""
        app = self.session.app

        if not app.is_running or app.is_done:
            return

        if result in (WINDOW_LINE, TALK_LINE):
            self.draft = app.current_buffer.text
            app.erase_when_done = True

        app.exit(result=result)

    def print_above(self, text):
        """Imprime desde otro hilo SOBRE el prompt y deja el texto en el historial de la terminal. Un print suelto en
        mitad de un prompt de prompt_toolkit se borra al pulsar Enter (el prompt repinta lo suyo); run_in_terminal
        oculta el prompt, imprime y lo vuelve a pintar debajo."""
        app = getattr(self.session, "app", None)
        loop = getattr(app, "loop", None)

        if loop is None or not app.is_running:
            print(text, flush=True)
            return

        def mostrar():
            from prompt_toolkit.application import run_in_terminal
            from prompt_toolkit.application.current import set_app

            with set_app(app):
                run_in_terminal(lambda: print(text, flush=True), in_executor=False)

        try:
            loop.call_soon_threadsafe(mostrar)
        except RuntimeError:                    # el bucle se cerró justo ahora: sin prompt, un print basta
            print(text, flush=True)

    def discard(self, result):
        """Olvida un aviso que llegó tarde (la línea ya se había cerrado) y quedó para la lectura siguiente."""
        with self.lock:
            if self.pending == result:
                self.pending = None

    def interrupt(self, result=WAKE_LINE):
        app = self.session.app
        loop = getattr(app, "loop", None)

        if loop is None or not app.is_running:
            with self.lock:
                self.pending = result

            return

        loop.call_soon_threadsafe(self.leave, result)


class MessageReader:
    """Lee mensajes del modo interactivo, de una línea o en bloque (<< ... FIN).

    Una lectura puede traer varias líneas: con prompt_toolkit, un pegado
    (bracketed paste) llega entero en una sola llamada, con sus saltos de
    línea; con input() llega línea por línea. Por eso cada lectura se parte en
    líneas y las que sobran quedan para lo siguiente: así FIN cierra el bloque
    aunque venga dentro del mismo pegado.
    """

    def __init__(self, read, prompt=lambda: "\nTú: "):
        self.read = read
        self.prompt = prompt
        self.pending = deque()

    def closes_read(self, remainder=None):
        """True si lo que queda de la lectura actual cierra un bloque: una
        línea FIN sola, o FIN como última palabra de la última línea."""
        lines = list(self.pending) or [remainder or ""]
        return any(line.strip() == MULTILINE_END for line in lines) or bool(TRAILING_END.search(lines[-1]))

    def next_line(self, prompt):
        if not self.pending:
            chunk = self.read(prompt).replace("\r\n", "\n").replace("\r", "\n")
            lines = chunk.split("\n")

            # El salto final de un pegado no es una línea vacía más.
            if len(lines) > 1 and lines[-1] == "":
                lines.pop()

            self.pending.extend(lines)

        return self.pending.popleft()

    def next_message(self):
        """Devuelve (texto, bloque), con bloque None si no es un mensaje con <<.

        Si la primera línea termina en << (con o sin espacios al final), lo que
        sigue hasta el cierre es el bloque y lo escrito antes de << es la
        instrucción. Cierra una línea FIN sola o FIN al final de la última
        línea de una lectura, tras un espacio ("return x FIN"): así una
        variable FIN en medio de un pegado no corta el bloque.

        Si se pegó justo después de << sin pulsar Enter, el bloque empieza en
        la misma línea: cuenta si la misma lectura trae el cierre (así
        "x = 1 << 3" en un pegado sigue siendo código). Si no, y llegaron más
        líneas en la misma lectura (un pegado sin <<), todo el pegado es un
        solo mensaje.
        """
        first = self.next_line(self.prompt())
        stripped = first.rstrip()
        marker = first.find(MULTILINE_START)

        if stripped.endswith(MULTILINE_START):
            instruction = stripped[: -len(MULTILINE_START)].rstrip()
        elif marker != -1 and self.closes_read(first[marker + len(MULTILINE_START):]):
            instruction = first[:marker].rstrip()
            # El resto de la línea es la primera del bloque; los espacios de
            # "<< " antes del pegado no son parte del código.
            self.pending.appendleft(first[marker + len(MULTILINE_START):].lstrip(" "))
        else:
            rest = list(self.pending)
            self.pending.clear()
            return "\n".join([first, *rest]), None

        lines = []

        while True:
            try:
                current = self.next_line("... ")
            except EOFError:
                break

            # La ventanita no escribe en el bloque: su mensaje se atiende después.
            if current == WINDOW_LINE:
                continue

            if current.strip() == MULTILINE_END:
                break

            # FIN como última palabra solo cierra en la última línea leída.
            end = TRAILING_END.search(current) if not self.pending else None

            if end:
                lines.append(current[:end.start()])
                break

            lines.append(current)

        return instruction, "\n".join(lines)


YES_REPLIES = {"si", "s", "yes", "y", "claro", "dale", "ok", "vale", "si por favor", "si gracias", "correcto", "eso"}


def is_yes(text: str) -> bool:
    return command_text(text) in YES_REPLIES


def fixed_paths(missing) -> str:
    return ", ".join(at_path(w.suggestions[0]) for w in missing)


def user_prompt(settings) -> str:
    """"Tú: ", o "Tú [abierto]: " / "Tú [local]: " si el modo confidencial no es el normal.

    Con "/escucha", también lo que se espera: "Tú [esperando «Hey Jarvis»]: ".
    """
    mode = current_mode(settings)
    marks = [mode] if mode in {OPEN_MODE, LOCAL_MODE} else []

    if settings.get(SILENT_SETTING):
        marks.append("silencio")

    if meeting_enabled(settings):
        marks.append(f"{z3.MEETING_MARK} reunión")

    if wake_enabled(settings):
        marks.append(f"esperando «{wake_label(settings)}»")

    return "\nTú" + "".join(f" [{mark}]" for mark in marks) + ": "


def wake_enabled(settings) -> bool:
    """Valor de sesión: lo activa "/escucha" (core/voice/wake.py)."""
    return bool(settings.get(WAKE_SETTING))


def wake_label(settings) -> str:
    from core.voice import voice_settings

    return voice_settings(settings)["wake_label"]


def start_wake(voice, read, settings):
    """Escucha la palabra mientras se espera el mensaje; None si no toca o no se puede.

    Al oírla corta la lectura del prompt (read.interrupt) con el micrófono ya libre.
    """
    if not wake_enabled(settings) or voice is None or not hasattr(read, "interrupt"):
        return None

    try:
        listener = voice.wake_listener(read.interrupt)
        listener.on_error = lambda e: wake_failed(voice, settings, e)
        listener.on_audio = lambda: setattr(voice, "wake_warned", False)
        return listener.start()
    except Exception as e:
        wake_failed(voice, settings, e)
        return None


def hands_free(settings, key) -> bool:
    """2.x: /conversacion o /pulsar valen solo con asia_2_x, en modo voz y fuera del silencioso."""
    return bool(flag_2x.activo(settings) and settings.get(key) and voice_enabled(settings)
                and not settings.get(SILENT_SETTING))


def talk_key(brain):
    """La función pulsada() de tu tecla (o la que pongan las pruebas), o None."""
    from core.x2 import voz_manos

    return getattr(brain, "tecla_2x", None) or voz_manos.tecla_pulsada(brain.settings.get(voz_manos.TECLA),
                                                                       brain.settings.get(voz_manos.VENTANA))


def start_talk_key(voice, read, brain):
    """Mira la tecla de pulsar-y-hablar mientras se espera el mensaje; None si no toca."""
    from core.x2 import voz_manos

    if not hands_free(brain.settings, voz_manos.PULSAR) or voice is None or not hasattr(read, "interrupt"):
        return None

    if awaiting_confirmation(brain):       # el «sí» se contesta escribiendo o con Enter, no con la tecla
        registro_fallos.anotar("V06", "tecla_desarmada", settings=brain.settings, pendientes=pending_names(brain))
        return None

    pulsada = talk_key(brain)
    return voz_manos.VigiaTecla(pulsada, lambda: read.interrupt(TALK_LINE)).start() if pulsada else None


def note_talk_key(brain, line):
    """Con /pulsar encendido: si tras varias líneas escritas la tecla no se vio nunca, se avisa una vez."""
    from core.x2 import voz_manos

    if line == TALK_LINE:
        brain.talk_key_seen = True
    elif line and line.strip() and line not in (WAKE_LINE, WINDOW_LINE) and not getattr(brain, "talk_key_seen", False):
        brain.lines_without_talk_key = getattr(brain, "lines_without_talk_key", 0) + 1

        if brain.lines_without_talk_key == voz_manos.SIN_VER_TRAS:
            print(voz_manos.aviso_sin_tecla(brain.settings.get(voz_manos.TECLA)), file=sys.stderr)


def awaiting_confirmation(brain) -> bool:
    """Si algo espera un «sí»: entonces no se escucha solo (una voz de la sala no puede aprobar nada)."""
    from core import paths

    app_tool = getattr(getattr(brain, "tool_registry", None), "app_tool", None)

    return any(getattr(brain, name, None) for name in
               ("pending_permiso", "pending_hide", "pending_forget", "pending_repropose", "pending_file",
                "pending_web", "offered_search")) \
        or bool(getattr(app_tool, "pending", None)) \
        or paths.PENDING_CHANGE_FILE.exists() or paths.PENDING_RUN_FILE.exists()


def pending_names(brain) -> list:
    """Para el diagnóstico de la voz: los nombres (nunca el contenido) de lo que hay pendiente."""
    try:
        # Copia: otro hilo (los recordatorios) puede añadir un atributo mientras se recorre.
        return sorted(name for name, value in dict(vars(brain)).items() if name.startswith(("pending_", "offered_")) and value)
    except Exception:           # solo es para el log: no puede tumbar la charla
        return []


def follow_up(brain, voice, turns, correction, quiet=False):
    """2.x, conversación seguida: la siguiente frase sin Enter ni palabra de activación, o None."""
    from core.x2 import voz_manos

    if voice is None or turns >= voz_manos.MAX_TURNOS or not hands_free(brain.settings, voz_manos.CONVERSACION):
        if brain.settings.get(voz_manos.CONVERSACION):
            registro_fallos.anotar("V05", "seguida_no_armada", settings=brain.settings, turnos=turns, hay_voz=voice is not None,
                                   modo_voz=voice_enabled(brain.settings), silencio=bool(brain.settings.get(SILENT_SETTING)))

        return None

    print("[Sigo escuchando unos segundos; Enter corta]", file=sys.stderr, flush=True)

    try:
        heard = voz_manos.escuchar_seguido(voice, lambda: bool(correction) or awaiting_confirmation(brain),
                                           enter_pressed, espera=voz_manos.espera_seguida(brain.settings))
    except KeyboardInterrupt:
        registro_fallos.anotar("V05", "seguida_cortada", settings=brain.settings)
        stop_speaking(voice)
        return None
    except Exception as e:
        registro_fallos.anotar("V05", "seguida_excepcion", settings=brain.settings, error=registro_fallos.excepcion(e))
        print(f"No pude escuchar: {e}", file=sys.stderr)
        return None

    registro_fallos.anotar("V05", "seguida_turno", settings=brain.settings, turno=turns + 1, entra=heard is not None,
                           pendientes=pending_names(brain), correccion=bool(correction))

    if heard is not None and not quiet:         # con la ventanita abierta, la terminal no enseña lo oído
        print(f"{user_prompt(brain.settings).strip()} {heard.text}")

    return heard


def wake_failed(voice, settings, error):
    """La palabra de activación falló: se avisa y se anota una sola vez, hasta que vuelva a llegar audio."""
    if getattr(voice, "wake_warned", False):
        return

    voice.wake_warned = True
    reason = " ".join(str(error).split()) or type(error).__name__
    print(f"No puedo escuchar «{wake_label(settings)}»: {reason}. Revisa el micrófono; mientras tanto, "
          "escribe o pulsa Enter en una línea vacía.", file=sys.stderr, flush=True)

    try:
        log_decision({"origen": "voz", "herramienta": "voz", "accion": "palabra_de_activacion",
                      "parametros": {"objetivo": reason}, "nivel": "—", "decision": "error", "decidio": "sistema"})
    except OSError:
        pass


def meeting_enabled(settings) -> bool:
    """Z3: "/escucha" en modo silencioso (core/voice/meeting.py)."""
    return bool(settings.get(SILENT_SETTING) and settings.get(z3.MEETING_SETTING))


def open_meeting(settings, voice=None):
    """La sesión que oye el audio de la PC; None (con aviso) si no se puede. Reusa el Whisper de voice."""
    from core.voice import loopback

    backend, problem = loopback.find_backend()

    if backend is None:
        print(f"No puedo escuchar la reunión. {problem}", file=sys.stderr)
        return None

    return z3.meeting_session(settings, loopback.LoopbackSource(backend), stt=getattr(voice, "_stt", None))


def listen_meeting(meeting, stop_requested=None, on_level=None):
    """Graba la reunión hasta un silencio, Enter o el tope; lo oído o None."""
    print(z3.LISTENING_NOTICE, file=sys.stderr, flush=True)

    try:
        # on_level solo existe con la ventanita y el flag asia_2_x: sin él, la llamada es la de siempre.
        heard = (meeting.listen(stop_requested or enter_pressed) if on_level is None
                 else meeting.listen(stop_requested or enter_pressed, on_level=on_level))
    except KeyboardInterrupt:
        # Corta la escucha, no Asia.
        print(z3.LISTENING_CUT, file=sys.stderr)
        return None
    except Exception as e:
        print(f"No pude escuchar la reunión: {e}", file=sys.stderr)
        return None

    if not heard.text:
        print(z3.NOTHING_HEARD, file=sys.stderr)
        return None

    return heard


def answer_meeting(brain, heard):
    """Lo oído va como dato al chat, sin acciones ni comandos, y la respuesta sale en texto (sin voz)."""
    text = z3.fix_heard(heard.text)
    z3.show_meeting(text)
    known = posturas.local_names()      # para marcar los nombres que quizá se oyeron mal
    quoted = posturas.summary(text, known)

    # Con opiniones, las posturas se citan tal cual, sin modelo (core/voice/posturas.py).
    if quoted is not None:
        print(f"\n{z3.MEETING_MARK} Asia: {quoted}")
        remember = getattr(getattr(brain, "provider_router", None), "remember_action", None)

        if remember:
            remember(z3.meeting_prompt(text), quoted, [Fragment(z3.MEETING_LABEL, text)])

        return quoted

    with not_my_words(brain):
        answer = respond(
            brain, z3.meeting_prompt(text), prefix=f"\n{z3.MEETING_MARK} Asia: ", use_actions=False,
            text_label=z3.MEETING_LABEL, cuttable=True, via=puente.REUNION,
        )

    if note := posturas.names_note(text, known):
        print(note)

    return answer


@contextmanager
def overridden(target, **values):
    """Atributos de target cambiados mientras dura; después quedan como estaban."""
    missing = object()
    previous = {name: vars(target).get(name, missing) for name in values}

    for name, value in values.items():
        setattr(target, name, value)

    try:
        yield
    finally:
        for name, value in previous.items():
            if value is missing:
                delattr(target, name)
            else:
                setattr(target, name, value)


@contextmanager
def not_my_words(brain):
    """Lo de la reunión son voces de otras personas: no entra en un "todos" ya contestado a
    --allow-external (el router tampoco lo deja, por su etiqueta) ni se usa para estimar el
    ánimo del usuario."""
    router = getattr(brain, "provider_router", None)

    if router is None:
        yield
        return

    with overridden(router, allow_all_this_run=False, affect_tone=lambda *args, **kwargs: None):
        yield


def live_text(brain, meeting, con_ventana=False):
    """Z5 (2.x): el texto en vivo de la reunión en la terminal. Solo con asia_2_x, en /silencio y con la opción
    «texto_en_vivo_2x» (apagada por defecto); usa el Whisper que la reunión ya tiene cargado. None si no toca."""
    from core.voice import vivo

    if not flag_2x.activo(brain.settings):
        return None

    if brain.settings.get("traduccion_en_vivo_2x"):          # Z5 con traducción: inglés → Whisper → qwen3 local → subtítulos
        from core.x2 import traduccion_vivo

        traduccion, motivo = traduccion_vivo.enganche(
            brain.settings, bool(brain.settings.get(SILENT_SETTING)), meeting.stt,
            (lambda linea: print(linea, flush=True)) if con_ventana else (lambda linea: print(linea, file=sys.stderr, flush=True)),
            timing=bool((brain.settings.get("traduccion_2x") or {}).get("timing")))

        if traduccion is None:
            print(motivo, file=sys.stderr, flush=True)

        return traduccion

    if not brain.settings.get(vivo.CLAVE):
        return None

    live, _ = vivo.enganche(brain.settings, bool(brain.settings.get(SILENT_SETTING)),
                            lambda audio: meeting.stt.transcribe(audio),
                            lambda parcial: print(parcial.linea(), file=sys.stderr, flush=True))
    return live


def hear_meeting(brain, meeting, voice=None, stop_requested=None, still_open=lambda: True, on_level=None):
    """Un turno de reunión: oye y responde. Devuelve la sesión (para reusarla), o None si no se pudo abrir.
    still_open: si deja de cumplirse mientras se oye, ya no se responde."""
    if meeting is None:
        meeting = open_meeting(brain.settings, voice)

    if meeting is None:
        return None

    live = live_text(brain, meeting) if on_level is None else None       # con la ventanita, la terminal no enseña nada

    if on_level is not None and brain.settings.get("traduccion_en_vivo_2x"):
        live = live_text(brain, meeting, con_ventana=True)               # los subtítulos traducidos sí van a la ventanita

        if live is not None:
            nivel, subtitulos = on_level, live.feed

            def on_level(frame):
                nivel(frame)
                subtitulos(frame)

    try:
        heard = listen_meeting(meeting, stop_requested, live.feed if (live and on_level is None) else on_level)
    finally:
        if live is not None:
            try:
                live.cerrar()

                if getattr(live, "timing", False):           # Z5 con traducción: la latencia por etapa
                    print(live.resumen_timing(), file=sys.stderr, flush=True)
            except Exception as e:                       # el texto en vivo nunca tumba la reunión
                print(f"El texto en vivo se detuvo: {e}", file=sys.stderr)

    if heard is not None and still_open():
        answer_meeting(brain, heard)

    drop_enters()
    return meeting


def drop_enters():
    """Un Enter pulsado en la terminal mientras se transcribía o respondía no abre otra captura."""
    while enter_pressed():
        pass


def show_state(window, state, levels=()):
    """2.x (asia_2_x): el estado y la onda de la ventanita. Sin el flag o con una ventana sin esa función, nada."""
    send = getattr(window, "estado", None)

    if send is not None and getattr(window, "con_estado", False):
        send(state, levels)

    try:        # la app de escritorio de 2.x sigue a la voz (no hace nada si el servicio está apagado)
        # Si nadie cargó el módulo, no hay servicio encendido: no se importa nada (antes de abrir el micrófono cuenta).
        escritorio = sys.modules.get("core.x2.escritorio")

        if escritorio is not None:
            escritorio.publicar_estado(state)
    except Exception:
        pass


LEVEL_EVERY = 0.12      # segundos entre una onda y la siguiente (no se manda cada tramo de 32 ms)


def level_meter(window, now=time.monotonic):
    """El on_level de la escucha de la reunión, o None si la ventana no muestra estado. Guarda los últimos niveles y
    manda la onda cada LEVEL_EVERY segundos."""
    if not getattr(window, "con_estado", False):
        return None

    from collections import deque
    from core import estado_ventana

    levels, last = deque(maxlen=estado_ventana.ANCHO), [0.0]

    def on_level(frame):
        levels.append(estado_ventana.nivel_de(frame))

        if now() - last[0] >= LEVEL_EVERY:
            last[0] = now()
            show_state(window, "escuchando", list(levels))

    return on_level


def window_meeting(brain, window, meeting, voice=None):
    """El turno de reunión con la ventanita abierta: lo oído, la respuesta y los avisos salen solo ahí.

    Deja de oír con otro Enter (en la ventana o en la terminal) o si la ventana se cierra. Con
    la ventana cerrada no se oye nada.
    """
    if not window.alive:
        return meeting

    def stop_requested():
        return not window.alive or window.take_enter() or enter_pressed()

    with in_window(brain, window):
        show_state(window, "escuchando")
        try:
            meeting = hear_meeting(brain, meeting, voice, stop_requested, still_open=lambda: window.alive,
                                   on_level=level_meter(window))
        finally:
            show_state(window, "libre")

    # Un Enter que sobró (pulsado mientras respondía) no vuelve a abrir la captura solo.
    while window.take_enter():
        pass

    return meeting


def stop_wake(listener):
    if listener is not None:
        listener.stop()




def voice_enabled(settings) -> bool:
    """Valor de sesión (como --timing): lo activan "/voz" y --voz."""
    return bool(settings.get(VOICE_SETTING))


def asks_silence(text) -> bool:
    """"/silencio" o "modo silencioso": su respuesta ya no se lee en voz alta."""
    resolved = resolve(text)
    phrase = resolved.phrase if resolved and resolved.command is not None else None
    return voice_command(phrase or text) == "silent_on"


def enter_pressed() -> bool:
    """True si se pulsó Enter mientras se escucha (Windows, sin bloquear)."""
    try:
        import msvcrt
    except ImportError:
        return False

    while msvcrt.kbhit():
        if msvcrt.getwch() in "\r\n":
            return True

    return False


@publica_estado("escuchando")
def listen(voice, settings, stop_requested=enter_pressed, notice="[Escuchando: habla; termina con un silencio o con Enter]"):
    """Escucha una frase y la muestra como si se hubiera escrito. None si no se oyó nada."""
    print(notice, file=sys.stderr, flush=True)

    try:
        heard = voice.listen(stop_requested)
    except Exception as e:
        registro_fallos.anotar("V05", "escucha_excepcion", settings=settings, error=registro_fallos.excepcion(e))
        print(f"No pude escuchar: {e}", file=sys.stderr)
        return None

    registro_fallos.anotar("V05", "escucha", settings=settings, fin=heard.reason, largo=len(heard.text or ""),
                           grabado_s=heard.recorded_seconds)

    if not heard.text:
        print("(No te oí. Pulsa Enter en una línea vacía y vuelve a hablar.)", file=sys.stderr)
        return None

    print(f"{user_prompt(settings).strip()} {heard.text}")
    return heard


def review_memory(brain, read, deep=False):
    """/revisar memoria: propone cada caso y solo borra lo que se confirma. Devuelve cuántas entradas borró.

    deep ("a fondo"): además de las reglas, pregunta al modelo local.
    """
    memory = brain.memory
    timeout = (brain.settings.get("reflection") or {}).get("memory_review_timeout_s", 60)
    print("[Revisando la memoria]", file=sys.stderr, flush=True)

    try:
        model = local_model(brain) if deep else None
        proposals, model_used = find_proposals(memory.load(), model, timeout)
    except Exception as e:
        print(f"No pude revisar la memoria: {e}")
        return 0

    if deep and not model_used:
        print("(Revisé solo con reglas: el modelo local no estuvo disponible.)", file=sys.stderr)

    if not proposals:
        print("No encontré entradas duplicadas ni contradictorias.")
        return 0

    deleted = 0

    for number, proposal in enumerate(proposals, 1):
        data = memory.load()

        # Un caso anterior ya borró una de las dos.
        if proposal.first not in data or proposal.second not in data:
            continue

        print(f"\n{number} de {len(proposals)}. Entradas {proposal.kind}s:")
        print(f"  1. {proposal.first}: {data[proposal.first]}")
        print(f"  2. {proposal.second}: {data[proposal.second]}")

        try:
            answer = read("Borrar la 1, la 2, dejar las dos (n) o terminar (s): ").strip().lower()
        except (KeyboardInterrupt, EOFError):
            break

        if answer == "s":
            break

        # Cualquier otra respuesta deja las dos: nunca se borra por defecto.
        target = {"1": proposal.first, "2": proposal.second}.get(answer)

        if target is None:
            print("Las dejo como están.")
            continue

        memory.forget(target)
        deleted += 1
        print(f"Borrada: {target}")

    print(f"\nRevisión terminada: {deleted} entradas borradas.")
    return deleted


def calibrate(voice, seconds=3):
    """/calibrar voz: mide el ruido del cuarto y sube el umbral del VAD si el ruido parece voz."""
    print(f"[Calibrando: quédate en silencio {seconds} s]", file=sys.stderr, flush=True)

    try:
        result = voice.calibrate(seconds)
    except Exception as e:
        print(f"No pude calibrar: {e}", file=sys.stderr)
        return None

    print(calibration_message(result))
    return result


def calibration_message(result) -> str:
    def n(value):
        return f"{value:.2f}".replace(".", ",")

    noise = (f"Ruido del cuarto: probabilidad de voz {n(result.p95)} (máx. {n(result.peak)}); "
             f"el {result.over_threshold:.0%} de los tramos pasaba el umbral de {n(result.threshold_before)}.")

    if result.threshold > result.threshold_before:
        return f"{noise}\nUmbral de voz para esta sesión: {n(result.threshold)}."

    return f"{noise}\nEl umbral de {n(result.threshold)} ya deja fuera ese ruido; no lo cambio."


def ask(read, prompt):
    """read(prompt) para una pregunta (sí o no, qué borrar): la ventanita no la contesta."""
    answer = read(prompt)

    while answer == WINDOW_LINE:
        answer = read(prompt)

    return answer


WINDOW_OPENED = (
    "Ventana abierta: no sale al compartir pantalla ni en grabaciones, y lo que escribas ahí no aparece "
    'en esta terminal. La terminal sí se ve: minimízala. "/sin ventana" cierra la ventana.\n'
    "No quedan ocultos los paneles de Windows (emojis, Win+V, sugerencias de teclado) ni las apps que abras."
)
WINDOW_NEEDS_SILENCE = "La ventana es del modo silencioso: escribe /silencio y luego /ventana."
WINDOW_NEEDS_TERMINAL = "La ventana necesita la terminal interactiva (con prompt_toolkit)."


def open_window(brain, read, factory):
    """"/ventana": la abre y la devuelve, o None (con el motivo en pantalla)."""
    settings = getattr(brain, "settings", None)   # un brain sin ajustes (de prueba o a medio crear) no tumba el launcher

    if not getattr(settings, "get", lambda *_: None)(SILENT_SETTING):
        print(WINDOW_NEEDS_SILENCE)
        return None

    if not hasattr(read, "interrupt"):
        print(WINDOW_NEEDS_TERMINAL)
        return None

    try:
        window = factory(lambda: read.interrupt(WINDOW_LINE)).start()
        window.con_estado = flag_2x.activo(settings)
        show_state(window, "libre")
    except WindowError as e:
        print(f"No abro la ventana: {e}. La terminal sigue funcionando, pero sí se ve al compartir pantalla.")
        return None

    print(WINDOW_OPENED)
    return window


@contextmanager
def no_external_confirm(brain):
    """Desde la ventana no se confirma un envío externo: la pregunta se haría en la terminal."""
    router = getattr(brain, "provider_router", None)

    if getattr(router, "confirm", None) is None:
        yield
        return

    def refuse(summary):
        print("[Modo confidencial] Los envíos externos se confirman en la terminal: no se envió.")
        return False

    # Un "todos" contestado en la terminal tampoco vale aquí: sin esto no se preguntaría.
    with overridden(router, confirm=refuse, allow_all_this_run=False):
        yield


@contextmanager
def in_window(brain, window):
    """Dentro, todo va a la ventanita: lo que se imprima, su conversación (core/window_session.py)
    y sin confirmar envíos externos. Un error o Ctrl+C se quedan ahí y no cierran Asia."""
    out = WindowOutput(window)

    # Mientras dura, nada de lo que se imprima llega a la terminal.
    with redirect_stdout(out), redirect_stderr(out), no_external_confirm(brain), \
            window_conversation(brain, window.conversation):
        try:
            yield
        except KeyboardInterrupt:
            # Fuera de la respuesta (p. ej. el OCR de /pegar): se corta esto, no Asia.
            print(RESPONSE_CUT.strip())
        except Exception as e:
            print(f"Error inesperado: {e}")


@contextmanager
def one_message(brain):
    """Z4 y B2: una pregunta de /ocultar o del motor de permisos vale solo para el mensaje siguiente; si este
    no llega a Brain, se olvida."""
    asked = getattr(brain, "pending_hide", None)
    permission = getattr(brain, "pending_permiso", None)

    try:
        yield
    finally:
        if asked is not None and brain.pending_hide is asked:
            brain.expire_hide_question()

        if permission is not None and brain.pending_permiso is permission:
            brain.olvidar_permiso()


def answer_window(brain, window, text) -> bool:
    """Un mensaje escrito en la ventanita; la respuesta sale solo ahí. False si pide cerrarla.

    Va con la conversación de la ventana (core/window_session.py) y no entra en el resumen
    de la sesión, que se guarda y se muestra en la terminal.
    """
    if is_launcher_command(text, "sin_ventana") or is_launcher_command(text, "salir"):
        return False

    show_state(window, "pensando")

    try:
        with in_window(brain, window), one_message(brain):
            if is_launcher_command(text, "ventana"):
                print("La ventana ya está abierta.")
            elif is_launcher_command(text, "calibrar"):
                print(SILENT_BLOCKS)
            elif is_launcher_command(text, "revisar_memoria") or is_launcher_command(text, "revisar_memoria_a_fondo"):
                print("La revisión de la memoria se hace en la terminal.")
            else:
                prepared = prepare_message(brain, text)

                if prepared is not None and prepared[0].strip():
                    message, attachments, use_actions, text_label = prepared
                    respond(brain, message, prefix="Asia: ", attachments=attachments,
                            use_actions=use_actions, text_label=text_label, cuttable=True)
    finally:
        show_state(window, "libre")
    return True


MEETING_STOPPED_WITH_WINDOW = (
    "La escucha de la reunión también se desactivó, para que no salga en esta terminal. "
    'Si la quieres, escribe /ventana y /escucha.'
)


def stop_meeting_with_window(brain):
    """Al cerrarse la ventanita (como sea), la escucha se apaga: el siguiente Enter la mostraría aquí."""
    if meeting_enabled(brain.settings):
        set_session(**{z3.MEETING_SETTING: None})
        print(MEETING_STOPPED_WITH_WINDOW)


class HideWatcher:
    """Z4: cada intervalo_s, la vuelta de la vigilancia de ventanas nuevas (brain.hide_tick), en su
    hilo para que siga mientras se espera lo que escribes. Sin un "sí" no hace nada, y no imprime."""

    def __init__(self, brain, interval):
        self.brain, self.interval = brain, interval
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self.run, name="asia-ocultar", daemon=True)

    def start(self):
        self.thread.start()
        return self

    def run(self):
        while not self.stopping.wait(self.interval):
            try:
                self.brain.hide_tick()
            except Exception:
                pass

    def stop(self):
        self.stopping.set()
        self.thread.join(timeout=HIDE_STOP_TIMEOUT)


class ReminderWatcher:
    """B2: cada 30 s, los recordatorios que toquen (brain.reminder_tick, solo con el flag asia_2_0). Si se está
    esperando a que escribas, se muestran al momento; si no, al volver al prompt."""

    def __init__(self, brain, interval, show=print, reloj=None, voice=None):
        self.brain, self.interval, self.show = brain, interval, show
        # voice() -> la sesión de voz si los avisos se dicen en voz alta ahora; None, solo se escriben.
        self.voice, self.to_say, self.speaker_thread = voice, [], None
        self.held = False                   # el modo silencioso retuvo algo: al salir se mira enseguida
        self.reloj = reloj                  # un reloj simulado en las pruebas; sin él, la hora real
        self.notices, self.lock = [], threading.Lock()
        self.waiting = False
        # El tipo del último fallo ya avisado: el mismo error no se repite cada 30 s.
        self.failure = None
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self.run, name="asia-recordatorios", daemon=True)

    def start(self):
        self.thread.start()
        return self

    def run(self):
        while not self.stopping.wait(self.interval):
            self.once()

    def once(self, vigias=True):
        """vigias=False: solo recordatorios; los vigías buscan en la web y eso no se espera en el hilo principal."""
        try:
            found = list(self.brain.reminder_tick(self.reloj()) if self.reloj else self.brain.reminder_tick())
            tick = getattr(self.brain, "avisos_tick", None) if vigias else None
            found += list(tick()) if tick else []
        except Exception as error:
            # Solo el tipo: el mensaje de un error puede llevar el texto de un recordatorio o una ruta.
            kind = type(error).__name__

            if kind == self.failure:
                return

            self.failure, found = kind, [REMINDERS_FAILED.format(kind)]
        else:
            self.failure = None

        with self.lock:
            self.notices += found

        if self.waiting:
            self.flush()

    def flush(self):
        """Muestra lo pendiente (y lo dice, con la voz activada). En modo silencioso se guarda: la terminal puede
        estar compartida; al salir de él se mira en el momento lo que venció mientras tanto."""
        if getattr(self.brain, "silent", lambda: False)():
            if not self.held and self.notices:
                registro_fallos.anotar("V05", "avisos_retenidos", motivo="silencio", cuantos=len(self.notices))

            self.held = True
            return

        if self.held:
            self.held = False
            self.once(vigias=False)

        with self.lock:
            notices, self.notices = self.notices, []

        for notice in notices:
            self.show(f"\n{notice}")

        if notices and self.voice is not None:
            self.say(notices)

    def say(self, notices):
        """En otro hilo y solo mientras se espera tu mensaje: así no corta una respuesta ni suena mientras escucha."""
        with self.lock:
            self.to_say += [str(notice) for notice in notices]

            if self.speaker_thread is None or not self.speaker_thread.is_alive():
                self.speaker_thread = threading.Thread(target=self.speak_pending, name="asia-avisos-voz", daemon=True)
                self.speaker_thread.start()

    def speak_pending(self):
        while not self.stopping.is_set():
            with self.lock:
                if not self.to_say:
                    self.speaker_thread = None
                    return

            voice = self.voice() if self.waiting else None

            if self.waiting and voice is None:          # sin voz: ya están escritos
                with self.lock:
                    registro_fallos.anotar("V05", "avisos_no_dichos", motivo="sin voz", cuantos=len(self.to_say))
                    self.to_say.clear()

                continue

            if voice is None or voice.speaking:
                self.stopping.wait(0.1)
                continue

            with self.lock:
                text, self.to_say = " ".join(self.to_say), []

            try:
                reading = voice.start_reading()
                reading.finish(text)
                reading.wait()
            except Exception as error:
                registro_fallos.anotar("V05", "aviso_fallo", error=registro_fallos.excepcion(error))
                print(f"No pude decir el aviso en voz alta: {type(error).__name__}", file=sys.stderr)

    def stop(self):
        self.stopping.set()
        self.thread.join(timeout=HIDE_STOP_TIMEOUT)


REMINDER_INTERVAL = 30
REMINDERS_FAILED = ("Los recordatorios fallaron ({}): puede que alguno no haya sonado. Los sigo intentando; "
                    "revisa data/programacion/programados.json.")


def start_reminder_watcher(brain, read=None, voice=None):
    from core import flag_2x

    if not hasattr(brain, "reminder_tick") or not (puente.activo(getattr(brain, "settings", None))
                                                   or flag_2x.activo(getattr(brain, "settings", None))):
        return None

    # Con el prompt de prompt_toolkit, los avisos salen por encima de él y quedan en el historial.
    return ReminderWatcher(brain, REMINDER_INTERVAL, show=getattr(read, "print_above", print), voice=voice).start()


def forget_delegate_sessions(brain):
    """Con asia_2_0: borra de %TEMP% las copias de tu sesión de Claude Code que la delegación anterior a R1
    pudo dejar (core/delegar.py)."""
    if not puente.activo(getattr(brain, "settings", None)):
        return 0

    from core.delegar import borrar_sesiones_olvidadas

    return borrar_sesiones_olvidadas()


HIDE_STOP_TIMEOUT = 3
MIN_HIDE_INTERVAL = 0.5


def start_hide_watcher(brain):
    if not hasattr(brain, "hide_tick"):
        return None

    config = brain.settings.get("ocultar_ventanas") or {}

    if not config.get("vigilar_nuevas", True):
        return None

    return HideWatcher(brain, max(config.get("intervalo_s", 2), MIN_HIDE_INTERVAL)).start()


def print_hide_message(brain, name):
    """Lo que Z4 tenga que decir en la terminal: "offer_restore", "take_hide_notice" o "hidden_warning"."""
    message = getattr(brain, name, lambda: None)()

    if message:
        print(f"\n{message}")


def interactive_mode(brain=None, read=None, voice=None, window_factory=CaptureWindow):
    """voice: la sesión de voz (core/voice/session.py); se crea al primer uso.
    window_factory(on_activity): la ventanita de "/ventana" (core/window.py)."""
    brain = brain or Brain()
    early = getattr(brain, "early_load", None)
    read = read or make_reader(early.typing if early else None)

    print(startup_message(brain.settings))

    # Resumen de la sesión anterior y pendientes: solo lee archivos, sin modelo.
    opening = opening_text()

    if opening:
        print(f"\n{opening}")

    # Z4: si quedaron ventanas minimizadas (un cierre en silencio o una caída), pregunta si las restaura.
    print_hide_message(brain, "offer_restore")

    # Mientras se escribe el primer mensaje, Ollama carga el modelo (~15 s).
    if hasattr(brain, "preload_in_background"):
        brain.preload_in_background()

    messages = MessageReader(read, prompt=lambda: user_prompt(brain.settings))
    pending = None
    # Z3: la sesión que oye la reunión; se crea al primer Enter y se libera con "/sin escucha".
    meeting = None
    session_log = SessionLog()
    farewell = "Asia apagada."
    window = None

    def busy():
        """El resumen espera si suena una lectura o si el modelo en uso no es el suyo."""
        return getattr(voice, "speaking", False) or other_model_in_use(brain)

    summarizer = SessionSummarizer(
        session_log, local_model(brain), busy=busy,
        idle=(brain.settings.get("reflection") or {}).get("summary_idle_s", DEFAULT_SUMMARY_IDLE),
    )

    # Z4: la pregunta de /ocultar que había al leer la última línea de la terminal.
    hide_asked = None
    # B2: lo mismo con la del motor de permisos, que solo puede preguntar en el modo interactivo.
    permission_asked = None
    brain.permisos_interactivos = True
    # 2.x, conversación seguida: si el último turno fue de voz, y cuántos van seguidos.
    spoke, follow_turns = False, 0

    # 2.x: la capa de proveedores se engancha al arrancar (después de saber que hay quien conteste).
    if flag_2x.activo(getattr(brain, "settings", None)):
        from core.x2 import cableado

        if aviso := cableado.arrancar(brain):
            print(aviso)
    watcher = start_hide_watcher(brain)
    reminders = start_reminder_watcher(
        brain, read, voice=lambda: voice if voice_enabled(brain.settings) and not brain.settings.get(SILENT_SETTING) else None)
    forget_delegate_sessions(brain)

    try:
        while True:
            # Si esa línea no llegó a Brain (/ventana, Enter vacío, "salior"...), la pregunta ya no vale.
            if hide_asked is not None and brain.pending_hide is hide_asked:
                brain.expire_hide_question()

            hide_asked = None

            if permission_asked is not None and brain.pending_permiso is permission_asked:
                brain.olvidar_permiso()

            permission_asked = None
            print_hide_message(brain, "take_hide_notice")

            if reminders is not None:
                reminders.flush()

            if window is not None:
                closing = None

                if not window.alive:
                    closing = f"Ventana cerrada: {window.error}." if window.error else "Ventana cerrada."
                elif not brain.settings.get(SILENT_SETTING):
                    closing = "Ventana cerrada: saliste del modo silencioso."
                else:
                    typed = window.next_message()

                    if typed is not None:
                        summarizer.interrupt()

                        # Enter con el campo vacío: oír la reunión, si está activada.
                        if not typed:
                            with window_conversation(brain, window.conversation), one_message(brain):
                                pass

                            if meeting_enabled(brain.settings):
                                meeting = window_meeting(brain, window, meeting, voice)

                            continue

                        if answer_window(brain, window, typed):
                            continue

                        closing = "Ventana cerrada."

                if closing:
                    window.close()
                    window = None
                    print(closing)
                    stop_meeting_with_window(brain)

            # Mientras se lee la respuesta, se pone al día el resumen de la sesión.
            summarizer.schedule()

            # Con /voz o --voz, la voz de Piper y Whisper cargan mientras se escribe.
            if voice_enabled(brain.settings):
                if voice is None:
                    from core.voice.session import VoiceSession

                    voice = VoiceSession(brain.settings)

                if hasattr(voice, "preload_voice"):
                    voice.preload_voice()

                if hasattr(voice, "preload_stt"):
                    voice.preload_stt()

            # "/sin escucha" o "/sin silencio": se libera el Whisper de la reunión (si no es el de la voz).
            if meeting is not None and not meeting_enabled(brain.settings):
                if meeting._stt is not getattr(voice, "_stt", None):
                    meeting.unload()

                meeting = None

            followed = follow_up(brain, voice, follow_turns, pending, quiet=window is not None) if spoke else None
            spoke = False

            if followed is not None:
                follow_turns += 1
                user, block = followed.text, None
            else:
                follow_turns = 0
                # Con "/escucha", la palabra de activación se espera mientras se escribe
                # (no mientras suena la respuesta: el listener se pausa solo).
                wake = start_wake(voice, read, brain.settings)
                talk = start_talk_key(voice, read, brain)

                # La respuesta anterior puede seguir sonando: Ctrl+C la corta (sin
                # cerrar Asia) y cualquier Enter también, antes de atender la línea.
                if reminders is not None:
                    reminders.waiting = True

                user = None

                try:
                    user, block = messages.next_message()
                except KeyboardInterrupt:
                    if stop_speaking(voice):
                        print(READING_CUT, file=sys.stderr)
                        continue

                    raise
                finally:
                    if reminders is not None:
                        reminders.waiting = False

                    # El micrófono queda libre para Whisper.
                    stop_wake(wake)

                    if talk is not None:
                        talk.stop()

                        # Si la tecla se vio justo al cerrar la línea, no debe quedar un aviso viejo para la siguiente.
                        if user != TALK_LINE and hasattr(read, "discard"):
                            read.discard(TALK_LINE)

                        note_talk_key(brain, user)

            # Llegó algo de la ventanita (o se cerró): se atiende al empezar la vuelta.
            if block is None and user == WINDOW_LINE:
                continue

            hide_asked = getattr(brain, "pending_hide", None)
            permission_asked = getattr(brain, "pending_permiso", None)
            stop_speaking(voice)
            heard = followed
            woken = block is None and user == WAKE_LINE

            if block is None and user == TALK_LINE:
                from core.x2 import voz_manos

                summarizer.interrupt()

                if pending or awaiting_confirmation(brain):
                    registro_fallos.anotar("V06", "tecla_rechazada", settings=brain.settings, pendientes=pending_names(brain),
                                           correccion=bool(pending))
                    print("Hay algo por confirmar: contesta escribiendo o con Enter.", file=sys.stderr)
                    continue

                def escuchando():
                    print("Escuchando mientras mantienes la tecla…", file=sys.stderr, flush=True)

                if brain.settings.get(voz_manos.PRUEBA):
                    escuchando()
                    # /pulsar prueba: se mide la pulsación y se muestra, sin enviar nada al cerebro.
                    try:
                        print(voz_manos.prueba_de_pulsacion(voice, brain), file=sys.stderr)
                    except Exception as e:
                        print(f"No pude hacer la prueba: {type(e).__name__}: {e}", file=sys.stderr)
                    finally:
                        voz_manos.vaciar_teclado()

                    continue

                heard, failed = None, False
                pendientes_al_abrir = pending_names(brain)

                try:
                    heard = voz_manos.pulsar_y_hablar(voice, talk_key(brain), nativo=bool(brain.settings.get(voz_manos.NATIVO)),
                                                      al_abrir=escuchando)
                except Exception as e:
                    failed = True
                    registro_fallos.anotar("V06", "tecla_excepcion", settings=brain.settings, error=registro_fallos.excepcion(e))
                    print(f"No pude escuchar: {e}", file=sys.stderr)
                finally:
                    voz_manos.vaciar_teclado()      # la repetición de la tecla no debe llegar al siguiente mensaje

                # Qué ventana contaba como de Asia cuando se oyó (o no), y qué había pendiente.
                registro_fallos.anotar("V06", "tecla_turno", settings=brain.settings, abrio_el_micro=heard is not None,
                                       fin=getattr(heard, "reason", None), largo=len(getattr(heard, "text", "") or ""),
                                       pendientes_al_abrir=pendientes_al_abrir, pendientes_despues=pending_names(brain),
                                       ventana=voz_manos.info_ventana(brain.settings.get(voz_manos.VENTANA)))

                # None: la tecla ya no está o hay otra ventana delante; no se abrió el micrófono y no hay nada que decir.
                if heard is None and not failed:
                    continue

                if heard is None or not heard.text:
                    if not failed:
                        print(TALK_NOTHING, file=sys.stderr)

                    continue

                if awaiting_confirmation(brain):        # algo quedó pendiente mientras se escuchaba: no es un «sí»
                    print("Hay algo por confirmar: contesta escribiendo o con Enter.", file=sys.stderr)
                    continue

                user = heard.text

                if window is None:
                    print(f"{user_prompt(brain.settings).strip()} {user}")

            # Z3: en modo silencioso con "/escucha", Enter en una línea vacía oye la reunión.
            # Lo que se oye no es una orden: no pasa por "salir" ni por los comandos.
            if block is None and not user.strip() and meeting_enabled(brain.settings):
                summarizer.interrupt()

                # Con la ventanita abierta, la terminal (que se ve al compartir) no muestra nada.
                if window is not None:
                    meeting = window_meeting(brain, window, meeting, voice)
                else:
                    meeting = hear_meeting(brain, meeting, voice)

                continue

            # Modo voz: Enter en una línea vacía (o la palabra de activación) escucha;
            # lo dictado es "usuario", igual que lo tecleado.
            if woken or block is None and not user.strip() and voice_enabled(brain.settings):
                summarizer.interrupt()
                heard = listen(voice, brain.settings, notice="Escuchando…") if woken else listen(voice, brain.settings)
                user = heard.text if heard else ""

            if block is None and is_launcher_command(user, "salir"):
                break

            # "salior": casi salir. Se pregunta en vez de mandarlo al modelo.
            if block is None and looks_like_exit(user):
                if is_affirmative(ask(read, "¿Quieres salir? (s/N): ")):
                    break

                continue

            # El mensaje nuevo no compite con el resumen en marcha.
            summarizer.interrupt()

            if block is None and is_launcher_command(user, "calibrar"):
                # Calibrar abre el micrófono.
                if brain.settings.get(SILENT_SETTING):
                    print(SILENT_BLOCKS)
                    continue

                if voice is None:
                    from core.voice.session import VoiceSession

                    voice = VoiceSession(brain.settings)

                calibrate(voice)
                continue

            if block is None and is_launcher_command(user, "ventana"):
                if window is not None and window.alive:
                    print("La ventana ya está abierta.")
                else:
                    window = open_window(brain, read, window_factory)

                continue

            if block is None and is_launcher_command(user, "sin_ventana"):
                if window is None:
                    print("No hay ninguna ventana abierta.")
                else:
                    window.close()
                    window = None
                    print("Ventana cerrada.")
                    stop_meeting_with_window(brain)

                continue

            deep_review = block is None and is_launcher_command(user, "revisar_memoria_a_fondo")

            if deep_review or block is None and is_launcher_command(user, "revisar_memoria"):
                changes = review_memory(brain, lambda prompt: ask(read, prompt), deep=deep_review)
                session_log.add(user, f"{changes} entradas borradas de la memoria", "revisar_memoria")
                continue

            # "¿Quisiste decir @X?" seguido de "sí": el mensaje de antes con la ruta corregida.
            correction, pending = pending, None

            if correction and block is None and is_yes(user):
                user, block = correction
                print(f"Reenvío: {user}", file=sys.stderr)

            missing = []
            prepared = prepare_message(brain, user, block=block, block_label=PASTED_LABEL, missing=missing)

            # None: un adjunto no existe; el aviso ya se mostró y se vuelve al prompt.
            if prepared is None:
                fixed = corrected_message(user, missing)

                if fixed:
                    pending = (fixed, block)
                    print(f'(Escribe "sí" para enviarlo con {fixed_paths(missing)}.)', file=sys.stderr)

                continue

            if not prepared[0].strip():
                continue

            text, attachments, use_actions, text_label = prepared

            # Modo voz: la respuesta se muestra entera y se lee su texto normal,
            # frase por frase mientras se escribe.
            voice_on = voice_enabled(brain.settings)

            answer = respond(
                brain, text, prefix="\nAsia: ", attachments=attachments,
                use_actions=use_actions, text_label=text_label,
                heard=heard, voice=voice if voice_on and not asks_silence(text) else None, cuttable=True,
                via=puente.SEGUIDA if followed is not None else None
            )

            spoke = heard is not None

            # Para el resumen de la sesión; los comandos de sesión no cuentan.
            action = getattr(brain, "last_action", "chat") if use_actions else "chat"

            if action:
                session_log.add(user, answer, action)

            # "/sin voz": se liberan Whisper y la voz (~380 MB).
            if voice_on and not voice_enabled(brain.settings) and hasattr(voice, "unload"):
                voice.unload()

    except (KeyboardInterrupt, EOFError):
        farewell = "\nAsia apagada."
    finally:
        stop_speaking(voice)

        if window is not None:
            window.close()

        if watcher is not None:
            watcher.stop()

        if reminders is not None:
            reminders.voice = None          # lo que quedara por mostrar se escribe; al salir ya no se lee
            reminders.flush()
            reminders.stop()

        if getattr(brain, "pending_permiso", None) is not None:
            brain.olvidar_permiso()

        # El servidor MCP de /mcp es un proceso aparte.
        getattr(brain, "close_comandos2", lambda: None)()

    if session_log:
        summary = close_session(brain, session_log, summarizer)

        if summary:
            print(f"\nResumen de la sesión: {summary}")

    # Z4: saliendo en silencio no se restaura (la reunión puede seguir): se avisa.
    print_hide_message(brain, "hidden_warning")
    print(farewell)


def other_model_in_use(brain) -> bool:
    """True si la sesión usa otro modelo (matemáticas): resumir lo descargaría."""
    last = getattr(getattr(brain, "provider_router", None), "last_request", None)
    model = last[1].get("model") if last else None
    summary_model = brain.settings.get("ollama_model")

    if bool(model) and model != summary_model:
        return True

    # Tras "a fondo", qwen3 vuelve a cargarse (core/actions/explore.py): resumir con el 7B lo
    # descargaría de nuevo y la intención del mensaje siguiente pagaría ~7 s de recarga.
    restoring = getattr(brain, "restoring", None)

    if restoring is not None and restoring.is_alive():
        return True

    try:
        loaded = [m.model for m in brain.intent_engine.client.ps().models]
    except Exception:
        return False

    return any(name != summary_model for name in loaded)


def stop_speaking(voice) -> bool:
    """Corta la lectura en curso, si la hay. True si algo sonaba."""
    stop = getattr(voice, "stop_speaking", None)
    return bool(stop()) if stop else False


# Lo que no es un comando de sesión; los comandos salen de core/commands.py,
# la misma tabla que "/opciones".
HELP_NOTES = """
cómo se elige el modelo:
  El chat elige el modelo según el tema (models_by_domain en config: código,
  matemáticas o general) y lo mantiene mientras siga la conversación. Las
  acciones de código usan el de código.

modo confidencial:
  Archivos, adjuntos (@ruta, --file, stdin, << ... FIN), RAG, resumen del
  proyecto y memoria no salen hacia un proveedor externo (Gemini, u Ollama en
  otra máquina) sin autorización: responde el modelo local y lo avisa.
  --allow-external autoriza los envíos de esa ejecución, confirmando cada uno.
  "/modo abierto" deja salir todo lo que entra al prompt en la sesión.

flags de sesión:
  --provider, --model y --timing valen solo para esa ejecución, como los
  comandos de sesión.
"""


def help_epilog() -> str:
    return options_text() + "\n" + HELP_NOTES


def startup_message(settings) -> str:
    """Modelo, modo y cómo ver los comandos."""
    provider = settings.get("default_provider") or "ollama"

    if provider == "ollama":
        model = model_for(settings, "general")
    else:
        model = settings.get(f"{provider}_model")

    used = f"{provider}/{model}" if model else provider
    voice = "\nVoz activa: pulsa Enter en una línea vacía y habla." if voice_enabled(settings) else ""

    return (
        "Asia iniciada\n"
        f"Modelo: {used} · modo {current_mode(settings)}\n"
        "Escribe /opciones para ver los comandos.\n"
        f"(Para pegar varias líneas termina el mensaje con {MULTILINE_START} y cierra con {MULTILINE_END}.)"
        f"{voice}"
    )


def build_parser():
    parser = argparse.ArgumentParser(
        prog="asia",
        # El epílogo va con su formato (RawDescription); la descripción se
        # reajusta a mano.
        description=textwrap.fill(
            "Asia, asistente local. Sin mensaje abre el modo interactivo. "
            "Adjunta archivos con @ruta dentro del mensaje o con --file; "
            "también acepta contenido por stdin (Get-Content a.py | asia \"explica esto\"). "
            "En el modo interactivo, un mensaje que termina en << sigue en varias "
            "líneas hasta una línea con FIN (o FIN al final de la última línea). "
            "Usa -- antes de un mensaje que empiece con guion."
        ),
        epilog=help_epilog(),
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("prompt", nargs="*", help="mensaje para Asia")
    parser.add_argument(
        "--file", "-f", action="append", default=[], metavar="RUTA",
        help="adjunta un archivo (se puede repetir)"
    )
    parser.add_argument(
        "--provider", metavar="NOMBRE",
        help="provider solo para esta ejecución (no cambia settings.json)"
    )
    parser.add_argument(
        "--project", metavar="NOMBRE",
        help="proyecto activo solo para esta ejecución (no cambia settings.json)"
    )
    parser.add_argument(
        "--no-stream", action="store_true",
        help="muestra la respuesta completa al final en vez de en streaming"
    )
    parser.add_argument(
        "--model", metavar="NOMBRE",
        help="modelo de Ollama (p. ej. qwen3:4b) para el chat y las acciones de "
             "esta ejecución; debe estar descargado, Asia no descarga modelos. "
             "No cambia settings.json"
    )
    parser.add_argument(
        "--timing", action="store_true",
        help="después de cada respuesta muestra los tiempos: IntentEngine, carga del modelo, "
             "prompt, tokens generados, tokens por segundo, total y modelo usado"
    )
    parser.add_argument(
        "--voz", action="store_true",
        help="modo voz: en el modo interactivo, Enter en una línea vacía escucha; las "
             "respuestas se leen en voz alta (Whisper y Piper, en esta máquina)"
    )
    parser.add_argument(
        "--allow-external", action="store_true",
        help="autoriza en esta ejecución que contenido local (archivos, adjuntos...) "
             "salga a un proveedor externo; cada envío se confirma en la terminal "
             "y la autorización no se guarda"
    )
    return parser


def confirm_external(summary):
    """Confirmación de --allow-external: True, False o "all" (todos en esta ejecución)."""
    print(f"\n[Modo confidencial] {summary}", file=sys.stderr)

    if not sys.stdin or not sys.stdin.isatty():
        print("No se puede confirmar sin una terminal: no se envió.", file=sys.stderr)
        return False

    try:
        answer = input("¿Enviar? [s = sí, una vez / t = todos en esta ejecución / N = no]: ")
    except EOFError:
        return False

    answer = answer.strip().lower()
    return "all" if answer == "t" else answer in {"s", "si", "sí"}


def installed_models():
    """Modelos descargados en Ollama, o None si Ollama no responde."""
    return ollama_installed_models(SettingsManager().get("ollama_host"))


def session_overrides(args, parser) -> dict:
    """Valores de los flags, normalizados igual que set_provider y set_active_project."""
    settings = SettingsManager()
    overrides = {}

    if args.provider:
        name = args.provider.lower().strip()
        name = settings.get("provider_aliases", {}).get(name, name)

        if name not in ProviderRouter.provider_factories:
            available = ", ".join(ProviderRouter.provider_factories)
            parser.error(f"provider no disponible: {args.provider} (disponibles: {available})")

        overrides["default_provider"] = name

    if args.project:
        name = args.project.lower().strip()
        overrides["active_project"] = settings.get("project_aliases", {}).get(name, name)

    if args.no_stream:
        overrides["stream_output"] = False

    if args.allow_external:
        overrides["allow_external"] = True

    if args.timing:
        overrides[timing.SETTING] = True

    if args.voz:
        overrides[VOICE_SETTING] = True

    if args.model:
        # Se comprueba que esté descargado: Asia nunca descarga modelos.
        installed = installed_models()

        if installed is not None and full_name(args.model) not in {full_name(m) for m in installed}:
            parser.error(
                f"el modelo {args.model} no está descargado en Ollama "
                f"(descargados: {', '.join(installed) or 'ninguno'})"
            )

        overrides["forced_model"] = args.model

    return overrides


def with_confirmation(brain):
    """--allow-external confirma cada envío externo en la terminal."""
    router = getattr(brain, "provider_router", None)

    if router is not None and hasattr(router, "confirm"):
        router.confirm = confirm_external

    return brain


def main(argv=None, stdin=None, brain_factory=Brain):
    """Devuelve el código de salida: 1 si un adjunto no existe, 0 si no."""
    parser = build_parser()
    args = parser.parse_intermixed_args(argv)
    SettingsManager.set_overrides(session_overrides(args, parser))

    prompt = " ".join(args.prompt)
    stdin_data = read_stdin(stdin)

    if not prompt and not args.file and stdin_data is None:
        interactive_mode(with_confirmation(brain_factory()))
        return

    if is_launcher_command(prompt, "carpeta") and not args.file and stdin_data is None:
        print(f"Carpeta desde donde llamaste a Asia: {Session.get_user_cwd()}")
        return

    # "asia salir" no tiene nada que hacer: no se crea Brain ni se llama al modelo.
    if is_launcher_command(prompt, "salir") and not args.file and stdin_data is None:
        print("Asia apagada.")
        return

    brain = with_confirmation(brain_factory())
    block = decode(stdin_data) if stdin_data is not None else None
    prepared = prepare_message(brain, prompt, args.file, block)

    if prepared is None:
        return 1

    text, attachments, use_actions, text_label = prepared

    if not text.strip():
        print("No recibí ningún mensaje.", file=sys.stderr)
        return

    speak = None

    # asia --voz "mensaje": se lee la respuesta (escuchar es del modo interactivo).
    if voice_enabled(brain.settings) and not asks_silence(text):
        from core.voice.session import VoiceSession

        speak = VoiceSession(brain.settings).speak

    respond(brain, text, attachments=attachments, use_actions=use_actions, text_label=text_label, speak=speak)


if __name__ == "__main__":
    sys.exit(main())
