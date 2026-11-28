"""Z2: la ventanita del modo silencioso ("/ventana" y "/sin ventana").

Ninguna prueba muestra una ventana en la pantalla.
"""
import sys
import textwrap
import threading
from collections import deque

import pytest

import launcher
from core import window_app
from core.actions.voice import SILENT_BLOCKS, SILENT_SETTING
from core.brain import WINDOW_ONLY_INTERACTIVE
from core.commands import options_text, resolve
from core.window import CaptureWindow, WindowError, WindowOutput, app_command
from test_confidencial import make_brain
from test_launcher import FakeBrain

SECRET = "respuesta del chat"
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="SetWindowDisplayAffinity es de Windows")


@pytest.mark.parametrize("command, special", [("/ventana", "ventana"), ("/sin ventana", "sin_ventana")])
def test_comandos_en_la_tabla(command, special):
    assert resolve(command).command.special == special
    assert command in options_text()


@pytest.mark.parametrize("command", ["/ventana", "/sin ventana"])
def test_fuera_del_modo_interactivo_lo_dice(command):
    assert make_brain().process(command) == WINDOW_ONLY_INTERACTIVE


# --- Dónde se puede ------------------------------------------------------------------

@pytest.mark.parametrize("platform, name", [("linux", "Linux"), ("darwin", "macOS")])
def test_en_linux_y_mac_avisa_que_no_se_puede(platform, name):
    reason = window_app.unsupported_reason(platform)

    assert name in reason and "no puedo ocultar" in reason


def test_windows_antiguo_no_vale():
    assert "19041" in window_app.unsupported_reason("win32", 18363)
    assert window_app.unsupported_reason("win32", 19041) is None


def test_donde_no_se_puede_ni_se_arranca_el_proceso(monkeypatch):
    from core import window

    monkeypatch.setattr(window, "unsupported_reason", lambda: "en Linux no puedo")
    monkeypatch.setattr(window.subprocess, "Popen", lambda *a, **k: pytest.fail("no se arranca nada"))

    with pytest.raises(WindowError, match="en Linux no puedo"):
        CaptureWindow().start()


# --- Cerrar ante la duda -------------------------------------------------------------

class FakeUser32:
    def __init__(self, accepts=True, reads=window_app.WDA_EXCLUDEFROMCAPTURE):
        self.accepts, self.reads, self.log = accepts, reads, []

    def GetAncestor(self, hwnd, flag):
        return 100

    def SetWindowDisplayAffinity(self, hwnd, value):
        self.log.append(("set", hwnd, value))
        return self.accepts

    def GetWindowDisplayAffinity(self, hwnd, pointer):
        pointer._obj.value = self.reads
        return 1


class FakeRoot:
    def __init__(self, log):
        self.log = log

    def winfo_id(self):
        return 1

    def __getattr__(self, name):
        return lambda *args: self.log.append((name,))


def test_primero_la_exclusion_y_despues_se_muestra():
    user32 = FakeUser32()

    assert window_app.show_protected(FakeRoot(user32.log), window_app.Shield(user32)) == 100

    names = [entry[0] for entry in user32.log]
    assert names.index("set") < names.index("deiconify")
    assert ("set", 100, 0x11) in user32.log


@pytest.mark.parametrize("user32", [
    FakeUser32(accepts=False),
    FakeUser32(reads=0),     # dice que sí, pero no quedó
    FakeUser32(reads=1),     # WDA_MONITOR: saldría un rectángulo negro
])
def test_sin_confirmacion_no_se_muestra(user32):
    with pytest.raises(window_app.NotProtected):
        window_app.show_protected(FakeRoot(user32.log), window_app.Shield(user32))

    assert ("deiconify",) not in user32.log


@windows_only
def test_windows_aplica_la_exclusion_a_una_ventana_de_tk():
    """Con la ventana real de Asia, oculta todo el tiempo."""
    tk = pytest.importorskip("tkinter")

    if window_app.unsupported_reason():
        pytest.skip("este Windows no admite la exclusión")

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("sin escritorio")

    try:
        root.withdraw()
        shield = window_app.Shield(window_app.load_user32())
        sent = []
        window = window_app.AsiaWindow(root, shield, sent.append)
        root.update_idletasks()
        root.wm_frame()
        window.hwnd = shield.top_level(root)

        assert shield.protect(window.hwnd)
        assert shield.affinity(window.hwnd) == 0x11
        assert root.attributes("-topmost") and root.attributes("-toolwindow")

        window.handle({"type": "append", "text": "hola"})
        window.entry.insert(0, "  qué hora es  ")
        window.submit()
        assert "hola" in window.text.get("1.0", "end") and "Tú: qué hora es" in window.text.get("1.0", "end")
        assert sent == [{"type": "message", "text": "qué hora es"}]
        assert str(window.text.cget("state")) == "disabled"

        # Si la exclusión se pierde, no escribe: avisa y se cierra.
        shield.user32.SetWindowDisplayAffinity(window.hwnd, 0)
        window.entry.insert(0, "sin protección")
        window.submit()
        assert len(sent) == 1 + 2 and sent[-1] == {"type": "closed"}  # solo el aviso y el cierre
        window.handle({"type": "append", "text": "privado"})
        assert window.closed
        assert {"type": "error", "text": window_app.LOST} in sent
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


# --- El proceso hijo ------------------------------------------------------------------

def fake_app(tmp_path, body):
    script = tmp_path / "app.py"
    script.write_text("import json, sys\n"
                      "def send(**e): print(json.dumps(e), flush=True)\n" + textwrap.dedent(body), encoding="utf-8")
    return [sys.executable, "-I", str(script)]


ECHO = """
send(type="ready")
send(type="message", text="¿qué hora es?")
for line in sys.stdin:
    event = json.loads(line)
    if event["type"] == "close":
        break
    send(type="message", text="eco " + event["text"])
"""


def test_ida_y_vuelta_con_el_proceso(tmp_path):
    activity = threading.Semaphore(0)
    window = CaptureWindow(activity.release, command=fake_app(tmp_path, ECHO)).start()

    try:
        assert activity.acquire(timeout=10)
        assert window.next_message() == "¿qué hora es?"
        window.write("año ñandú\n")
        assert activity.acquire(timeout=10)
        assert window.next_message() == "eco año ñandú\n"
        assert window.next_message() is None
    finally:
        window.close()

    window.close()  # dos veces no falla
    assert not window.alive and window.process.poll() is not None


@pytest.mark.parametrize("body, reason", [
    ('send(type="error", text="Windows no confirmó")', "Windows no confirmó"),
    ("sys.exit(1)", "no respondió"),
    ("import time; time.sleep(30)", "no respondió"),
])
def test_si_no_queda_protegida_no_abre_y_no_deja_el_proceso(tmp_path, body, reason):
    window = CaptureWindow(command=fake_app(tmp_path, body), timeout=3)

    with pytest.raises(WindowError, match=reason):
        window.start()

    window.process.wait(10)
    assert not window.alive


def test_cerrada_descarta_lo_que_se_iba_a_escribir(tmp_path, capsys):
    activity = threading.Semaphore(0)
    closes_when_told = 'send(type="ready")\nsys.stdin.readline()\nsend(type="closed")'
    window = CaptureWindow(activity.release, command=fake_app(tmp_path, closes_when_told)).start()
    window.write("hola")
    assert activity.acquire(timeout=10)

    WindowOutput(window).write("privado")
    window.close()

    assert not window.alive
    assert capsys.readouterr() == ("", "")


def test_el_proceso_real_va_aislado():
    command = app_command()

    assert command[1] == "-I" and command[2].endswith("window_app.py")


def test_el_proceso_de_la_ventana_solo_usa_la_biblioteca_estandar():
    import ast

    tree = ast.parse(open(window_app.__file__, encoding="utf-8").read())
    names = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    names |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}

    assert names <= set(sys.stdlib_module_names)


# --- Modo interactivo ----------------------------------------------------------------

class FakeWindow:
    def __init__(self, on_activity, error=None):
        self.on_activity = on_activity
        self.start_error = error
        self.error = None
        self.alive = False
        self.closed = 0
        self.text = ""
        self.inbox = deque()
        self.conversation = {}

    def start(self):
        if self.start_error:
            raise WindowError(self.start_error)

        self.alive = True
        return self

    def write(self, text):
        if self.alive:
            self.text += text

    def next_message(self):
        return self.inbox.popleft() if self.inbox else None

    def close(self):
        self.alive = False
        self.closed += 1

    def type(self, text):
        self.inbox.append(text)
        self.on_activity()


class Reader:
    """Pasos del teclado: un texto es una línea; una función hace algo y la línea la corta la ventana."""

    def __init__(self, *steps):
        self.steps = list(steps)
        self.signals = []
        self.prompts = []

    def interrupt(self, result):
        self.signals.append(result)

    def __call__(self, prompt=""):
        self.prompts.append(prompt)
        step = self.steps.pop(0)

        if callable(step):
            step()
            return self.signals.pop(0)

        return step


def run(reader, brain=None, **window_options):
    brain = brain or FakeBrain(**{SILENT_SETTING: True})
    made = []

    def factory(on_activity):
        made.append(FakeWindow(on_activity, **window_options))
        return made[-1]

    launcher.interactive_mode(brain, read=reader, window_factory=factory)
    return brain, made


def test_lo_de_la_ventana_no_aparece_en_la_terminal(capsys):
    made = []
    brain = FakeBrain(**{SILENT_SETTING: True})

    def factory(on_activity):
        made.append(FakeWindow(on_activity))
        return made[-1]

    reader = Reader("/ventana", lambda: made[0].type("pregunta privada"), "salir")
    launcher.interactive_mode(brain, read=reader, window_factory=factory)

    out, err = capsys.readouterr()
    assert brain.processed == ["pregunta privada"]
    assert f"Asia: {SECRET}" in made[0].text
    assert SECRET not in out + err and "pregunta privada" not in out + err
    assert launcher.WINDOW_OPENED in out
    # Ni en el resumen de la sesión, que se guarda y se muestra en la terminal.
    assert "Resumen de la sesión" not in out
    assert not made[0].alive


def test_avisos_errores_y_tiempos_tambien_van_a_la_ventana(capsys):
    class Noisy(FakeBrain):
        def process(self, text):
            print("aviso privado", file=sys.stderr)
            print("traza privada")
            raise RuntimeError("fallo privado")

    window = FakeWindow(lambda: None).start()

    assert launcher.answer_window(Noisy(**{SILENT_SETTING: True}), window, "algo")
    assert launcher.answer_window(FakeBrain(), window, "mira @no_existe_zz.py")

    out, err = capsys.readouterr()
    assert out == "" and err == ""
    for text in ("aviso privado", "traza privada", "fallo privado", "no_existe_zz.py"):
        assert text in window.text


def test_un_fallo_antes_de_responder_no_sale_en_la_terminal(monkeypatch, capsys):
    def broken(*args, **kwargs):
        raise OSError("ruta privada")

    monkeypatch.setattr(launcher, "prepare_message", broken)
    window = FakeWindow(lambda: None).start()

    assert launcher.answer_window(FakeBrain(), window, "algo")
    assert "ruta privada" in window.text
    assert capsys.readouterr() == ("", "")


def test_desde_la_ventana_no_se_confirma_un_envio_externo(capsys):
    answers = []

    class Sending(FakeBrain):
        def process(self, text):
            answers.append(self.provider_router.confirm("resumen privado"))
            return "ok"

    brain = Sending()
    original = brain.provider_router.confirm = lambda summary: pytest.fail("preguntaría en la terminal")
    window = FakeWindow(lambda: None).start()

    launcher.answer_window(brain, window, "envía algo")

    assert answers == [False]
    assert brain.provider_router.confirm is original
    assert "no se envió" in window.text
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("command", ["/sin ventana", "/salir", "salir"])
def test_pedir_cerrar_desde_la_ventana(command):
    assert launcher.answer_window(FakeBrain(), FakeWindow(lambda: None).start(), command) is False


@pytest.mark.parametrize("command, expected", [
    ("/ventana", "ya está abierta"),
    ("/calibrar voz", SILENT_BLOCKS),
    ("/revisar memoria", "en la terminal"),
])
def test_comandos_del_launcher_desde_la_ventana(command, expected):
    brain = FakeBrain()
    window = FakeWindow(lambda: None).start()

    assert launcher.answer_window(brain, window, command)
    assert expected in window.text and brain.processed == []


def test_sin_ventana_la_cierra_y_la_terminal_sigue(capsys):
    brain, made = run(Reader("/ventana", "/sin ventana", "hola desde la terminal", "salir"))

    out = capsys.readouterr().out
    assert made[0].closed >= 1 and not made[0].alive
    assert "Ventana cerrada." in out
    assert brain.processed == ["hola desde la terminal"] and SECRET in out


def test_con_la_ventana_abierta_la_terminal_sigue(capsys):
    brain, made = run(Reader("/ventana", "en la terminal", "salir"))

    assert brain.processed == ["en la terminal"]
    assert SECRET in capsys.readouterr().out
    assert SECRET not in made[0].text


def test_sin_silencio_no_abre(capsys):
    _, made = run(Reader("/ventana", "salir"), brain=FakeBrain())

    assert made == []
    assert launcher.WINDOW_NEEDS_SILENCE in capsys.readouterr().out


def test_sin_terminal_interactiva_no_abre(capsys):
    lines = iter(["/ventana", "salir"])

    launcher.interactive_mode(FakeBrain(**{SILENT_SETTING: True}), read=lambda prompt: next(lines),
                              window_factory=lambda on_activity: pytest.fail("no se crea"))

    assert launcher.WINDOW_NEEDS_TERMINAL in capsys.readouterr().out


def test_si_no_se_puede_avisa_y_la_terminal_sigue(capsys):
    brain, _ = run(Reader("/ventana", "sigo aquí", "salir"), error="en Linux no puedo ocultar una ventana")

    out = capsys.readouterr().out
    assert "No abro la ventana: en Linux no puedo ocultar una ventana" in out
    assert "sí se ve al compartir pantalla" in out
    assert brain.processed == ["sigo aquí"]


def test_dos_veces_no_abre_dos(capsys):
    _, made = run(Reader("/ventana", "/ventana", "salir"))

    assert len(made) == 1
    assert "ya está abierta" in capsys.readouterr().out


def test_sin_ventana_sin_ninguna(capsys):
    run(Reader("/sin ventana", "salir"))

    assert "No hay ninguna ventana abierta." in capsys.readouterr().out


def test_quitar_el_silencio_la_cierra(capsys):
    class Unsilencing(FakeBrain):
        def process(self, text):
            self.settings.values[SILENT_SETTING] = None
            return "Modo silencioso desactivado."

    _, made = run(Reader("/ventana", "/sin silencio", "salir"), brain=Unsilencing(**{SILENT_SETTING: True}))

    assert not made[0].alive
    assert "saliste del modo silencioso" in capsys.readouterr().out


def test_cerrada_con_la_x_se_dice_y_se_puede_volver_a_abrir(capsys):
    made = []

    def factory(on_activity):
        made.append(FakeWindow(on_activity))
        return made[-1]

    def press_x():
        made[0].alive = False
        made[0].on_activity()

    reader = Reader("/ventana", press_x, "/ventana", "salir")
    launcher.interactive_mode(FakeBrain(**{SILENT_SETTING: True}), read=reader, window_factory=factory)

    assert len(made) == 2
    assert "Ventana cerrada." in capsys.readouterr().out


def test_la_ventana_no_contesta_las_preguntas_de_la_terminal():
    lines = iter([launcher.WINDOW_LINE, launcher.WINDOW_LINE, "s"])

    assert launcher.ask(lambda prompt: next(lines), "¿Quieres salir? ") == "s"


def test_la_ventana_no_se_mete_en_un_bloque_de_la_terminal():
    lines = iter(["explica <<", "x = 1", launcher.WINDOW_LINE, "FIN"])

    assert launcher.MessageReader(lambda prompt: next(lines)).next_message() == ("explica", "x = 1")


# --- El prompt de verdad -------------------------------------------------------------

def test_la_ventana_corta_el_prompt_sin_dejar_rastro_ni_perder_lo_escrito():
    """PromptReader con una PromptSession real, sin terminal (entrada por tubería)."""
    from prompt_toolkit import PromptSession
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    with create_pipe_input() as keys:
        session = PromptSession(input=keys, output=DummyOutput())
        reader = launcher.PromptReader(session)
        keys.send_text("a medio escribir")

        def interrupt_when_typed(buffer):
            if buffer.text == "a medio escribir":
                threading.Thread(target=reader.interrupt, args=(launcher.WINDOW_LINE,)).start()

        session.default_buffer.on_text_changed += interrupt_when_typed

        assert reader("Tú: ") == launcher.WINDOW_LINE
        assert session.app.erase_when_done is True

        session.default_buffer.on_text_changed -= interrupt_when_typed
        keys.send_text(" y sigo\r")

        assert reader("Tú: ") == "a medio escribir y sigo"
        assert session.app.erase_when_done is False


def test_un_aviso_que_llega_antes_del_prompt_real_no_se_queda_esperando():
    from prompt_toolkit import PromptSession
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    with create_pipe_input() as keys:
        session = PromptSession(input=keys, output=DummyOutput())
        reader = launcher.PromptReader(session)
        original = session.prompt

        def prompt_with_late_signal(*args, **kwargs):
            # Llega justo después de mirar lo pendiente y antes de que arranque el prompt.
            reader.interrupt(launcher.WINDOW_LINE)
            return original(*args, **kwargs)

        session.prompt = prompt_with_late_signal

        assert reader("Tú: ") == launcher.WINDOW_LINE


# --- La conversación de la ventana es aparte -------------------------------------------

def talk(brain, window, text):
    assert launcher.answer_window(brain, window, text)


class Chatty:
    """Un proveedor que apunta lo que recibe."""

    def __init__(self):
        self.seen = []

    def complete(self, messages, **kwargs):
        self.seen.append(" | ".join(m["content"] for m in messages))
        return f"respuesta {len(self.seen)}"


def test_el_historial_de_la_ventana_no_llega_a_la_terminal(capsys):
    brain = make_brain()
    provider = brain.provider_router.providers["ollama"] = Chatty()
    window = FakeWindow(lambda: None).start()
    brain.provider_router.chat("hola desde la terminal")
    terminal = list(brain.provider_router.history)
    before = brain.provider_router.last_request

    talk(brain, window, "hola secreto-ventana")
    talk(brain, window, "gracias otra-vez")

    assert brain.provider_router.history == terminal
    assert brain.provider_router.last_request is before
    # La ventana sí recuerda lo suyo, y no ve lo de la terminal.
    assert "secreto-ventana" in provider.seen[2] and "desde la terminal" not in provider.seen[2]

    brain.provider_router.chat("adiós")
    assert "secreto-ventana" not in provider.seen[-1]


@pytest.mark.parametrize("name, value", [
    ("pending_forget", "color"),
    ("pending_repropose", True),
    ("pending_file", ("explain_file", {}, "explica x.py", ["a/x.py"])),
    ("offered_search", "pregunta privada"),
])
def test_lo_que_espera_respuesta_no_cruza(name, value):
    from core.window_session import window_conversation

    brain = make_brain()
    state = {}

    with window_conversation(brain, state):
        setattr(brain, name, value)

    assert getattr(brain, name, None) is None

    with window_conversation(brain, state):
        assert getattr(brain, name) == value


def test_una_pregunta_de_la_terminal_no_la_contesta_la_ventana():
    from core.window_session import window_conversation

    brain = make_brain()
    brain.pending_forget = "color"

    with window_conversation(brain, {}):
        assert brain.pending_forget is None

    assert brain.pending_forget == "color"


def test_abrir_una_app_pendiente_tampoco_cruza():
    from types import SimpleNamespace

    from core.window_session import window_conversation

    brain = FakeBrain()
    app = SimpleNamespace(pending=None)
    brain.tool_registry = SimpleNamespace(app_tool=app)
    state = {}

    with window_conversation(brain, state):
        app.pending = ("Outlook", "outlook", [])

    assert app.pending is None


@pytest.mark.parametrize("text", [
    "/pendiente llamar a alguien", "/confirmar ejecución", "/cancelar ejecución", "/confirmar cambio",
    "/cancelar cambio", "/indexar privado", "/publica privado sí", "/afecto on",
])
def test_desde_la_ventana_no_se_guarda_nada_que_la_terminal_muestre(text, capsys):
    from core.window_session import TERMINAL_ONLY, WINDOW_REFUSES

    brain = make_brain()
    window = FakeWindow(lambda: None).start()

    talk(brain, window, text)

    assert WINDOW_REFUSES in window.text
    assert capsys.readouterr() == ("", "")
    # Y en la terminal todo vuelve a funcionar.
    assert not any(name in vars(brain) for name in TERMINAL_ONLY)


def test_los_nombres_bloqueados_existen_en_brain():
    from core.brain import Brain
    from core.window_session import TERMINAL_ONLY

    assert [name for name in TERMINAL_ONLY if not hasattr(Brain, name)] == []


def test_ctrl_c_fuera_de_la_respuesta_no_cierra_asia(monkeypatch, capsys):
    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(launcher, "prepare_message", interrupted)
    window = FakeWindow(lambda: None).start()

    assert launcher.answer_window(FakeBrain(), window, "/pegar qué dice")
    assert "Respuesta cortada" in window.text
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("taken", [False, True])
def test_la_ventana_dice_que_el_mensaje_esta_en_cola(taken):
    from core.window import QUEUED

    window = CaptureWindow(busy_after=60)
    written = []
    window.write = written.append
    window.alive = True
    window.receive({"type": "message", "text": "hola"})

    if taken:
        window.next_message()

    window.say_if_queued()

    assert written == ([] if taken else [QUEUED])
