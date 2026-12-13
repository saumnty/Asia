"""Z1: modo silencioso ("/silencio", "modo silencioso", "/sin silencio")."""
import pytest

import launcher
from config.settings_manager import SettingsManager, read_json
from core.actions.explore import ExploreActions
from core.actions.voice import (
    SILENT_BLOCKS,
    SILENT_PREVIOUS_SETTING,
    SILENT_SETTING,
    VOICE_SETTING,
    WAKE_SETTING,
    voice_command,
)
from core.commands import options_text, resolve
from core.paths import DEFAULTS_FILE
from providers.provider_router import BRIEF_REMINDER, SILENT_REMINDER, VOICE_REMINDER
from test_chat_brevity import chat
from test_confidencial import make_brain
from test_launcher import FakeBrain, reader

LIMITS = read_json(DEFAULTS_FILE)["answer_limits"]
SILENT = LIMITS["chat"]["silent_tokens"]


# --- Comandos ------------------------------------------------------------------------

@pytest.mark.parametrize("text, name", [
    ("modo silencioso", "silent_on"),
    ("Modo silencioso.", "silent_on"),  # como lo transcribe Whisper
    ("activa el modo silencioso", "silent_on"),
    ("sin silencio", "silent_off"),
    ("quita el modo silencioso", "silent_off"),
    ("qué es el modo silencioso del celular", None),
])
def test_frases(text, name):
    assert voice_command(text) == name


@pytest.mark.parametrize("slash, name", [("/silencio", "silent_on"), ("/sin silencio", "silent_off")])
def test_comandos_en_la_tabla(slash, name):
    assert voice_command(resolve(slash).phrase) == name
    assert slash in options_text()


@pytest.mark.parametrize("on", ["/silencio", "modo silencioso"])
def test_apaga_voz_y_escucha_y_al_quitarlo_vuelven(on):
    brain = make_brain()
    SettingsManager.set_overrides({VOICE_SETTING: True, WAKE_SETTING: True})

    answer = brain.process(on)

    assert "Modo silencioso" in answer
    assert SettingsManager.overrides[SILENT_SETTING] is True
    assert VOICE_SETTING not in SettingsManager.overrides
    assert WAKE_SETTING not in SettingsManager.overrides

    answer = brain.process("/sin silencio")

    assert "la voz y la escucha" in answer
    assert SettingsManager.overrides == {VOICE_SETTING: True, WAKE_SETTING: True}


def test_sin_voz_antes_sigue_sin_voz_despues():
    brain = make_brain()
    SettingsManager.set_overrides({})

    brain.process("/silencio")
    answer = brain.process("/sin silencio")

    assert answer == "Modo silencioso desactivado."
    assert SettingsManager.overrides == {}


def test_repetirlo_no_pierde_lo_que_habia():
    brain = make_brain()
    SettingsManager.set_overrides({VOICE_SETTING: True})

    brain.process("/silencio")
    brain.process("modo silencioso")
    brain.process("/sin silencio")

    assert SettingsManager.overrides == {VOICE_SETTING: True}


def test_quitarlo_sin_estar_no_toca_la_voz():
    brain = make_brain()
    SettingsManager.set_overrides({VOICE_SETTING: True})

    assert brain.process("/sin silencio") == "No estás en modo silencioso."
    assert SettingsManager.overrides == {VOICE_SETTING: True}


# "/escucha" en silencio es la de la reunión (Z3, test/test_z3_reunion.py): no enciende la palabra.
@pytest.mark.parametrize("command", ["/voz", "/escucha"])
def test_en_silencio_no_se_enciende_la_voz_ni_la_escucha(command, monkeypatch):
    from core.voice import loopback

    monkeypatch.setattr(loopback, "find_backend", lambda: (None, "sin audio de la PC"))
    brain = make_brain()
    SettingsManager.set_overrides({})
    brain.process("/silencio")

    answer = brain.process(command)

    assert answer == SILENT_BLOCKS if command == "/voz" else "No puedo escuchar la reunión" in answer
    assert VOICE_SETTING not in SettingsManager.overrides
    assert WAKE_SETTING not in SettingsManager.overrides


@pytest.mark.parametrize("command, restored", [
    ("/sin voz", {}),
    ("/sin escucha", {VOICE_SETTING: True}),
])
def test_apagar_en_silencio_vale_para_despues(command, restored):
    brain = make_brain()
    SettingsManager.set_overrides({VOICE_SETTING: True, WAKE_SETTING: True})
    brain.process("/silencio")

    brain.process(command)

    assert SettingsManager.overrides[SILENT_SETTING] is True
    assert SettingsManager.overrides[SILENT_PREVIOUS_SETTING][WAKE_SETTING] is None

    brain.process("/sin silencio")
    assert SettingsManager.overrides == restored


def test_no_guarda_nada_en_el_historial_ni_la_memoria():
    brain = make_brain()
    SettingsManager.set_overrides({})

    class Untouchable:
        def __getattr__(self, name):
            raise AssertionError(f"el modo silencioso no usa la memoria ({name})")

    brain.memory = brain.provider_router.memory = Untouchable()

    brain.process("/silencio")
    brain.process("/sin silencio")

    assert brain.provider_router.history == []
    assert brain.last_action is None


# --- Respuestas cortas ---------------------------------------------------------------

def test_chat_corto_con_tope():
    messages, kwargs = chat("qué es un grafo bipartito", **{SILENT_SETTING: True})

    assert messages[-1]["content"].endswith(SILENT_REMINDER)
    assert "1 o 2 frases" in SILENT_REMINDER
    assert BRIEF_REMINDER not in messages[-1]["content"] and VOICE_REMINDER not in messages[-1]["content"]
    assert kwargs["max_tokens"] == SILENT == 120


def test_el_prompt_de_sistema_no_cambia():
    silent, _ = chat("qué es un grafo", **{SILENT_SETTING: True})
    normal, _ = chat("qué es un grafo")

    assert silent[0] == normal[0]


@pytest.mark.parametrize("text", ["explica a fondo qué es un grafo", "explica con detalle qué es un grafo"])
def test_con_detalle_se_amplia_solo_esa_vez(text):
    messages, kwargs = chat(text, **{SILENT_SETTING: True})

    assert kwargs["max_tokens"] == LIMITS["chat"]["detail_tokens"]
    assert SILENT_REMINDER not in messages[-1]["content"]

    _, kwargs = chat("y qué es un árbol", **{SILENT_SETTING: True})
    assert kwargs["max_tokens"] == SILENT


class FileAsia(ExploreActions):
    """explain_file y summarize_file con la tool y el modelo falsos."""

    def __init__(self):
        self.settings = SettingsManager()
        self.asked = []
        self.tool_registry = self
        self.provider_router = self

    def execute(self, name, **params):
        return "contenido"

    def ask(self, prompt, **options):
        self.asked.append((prompt, options))
        return "respuesta"

    def limit(self, name):
        return 1000


@pytest.mark.parametrize("handler", ["handle_explain_file", "handle_summarize_file"])
def test_acciones_de_archivo_cortas(handler):
    SettingsManager.set_overrides({SILENT_SETTING: True})
    asia = FileAsia()

    answer = getattr(asia, handler)("explica a.py", {"file_path": "a.py"})

    prompt, options = asia.asked[-1]
    assert options["max_tokens"] == SILENT
    assert "1 o 2 frases" in prompt and "voz alta" not in prompt
    assert "a fondo" in answer


@pytest.mark.parametrize("handler", ["handle_explain_file", "handle_summarize_file"])
def test_acciones_de_archivo_a_fondo_largas(handler):
    SettingsManager.set_overrides({SILENT_SETTING: True})
    asia = FileAsia()

    getattr(asia, handler)("explica a.py a fondo", {"file_path": "a.py"})

    prompt, options = asia.asked[-1]
    assert options["max_tokens"] > SILENT
    assert "1 o 2 frases" not in prompt


# --- Modo interactivo ----------------------------------------------------------------

class SpyVoice:
    """Falla si en silencio se lee, se escucha o se abre el micrófono."""

    def __init__(self):
        self.calls = []

    def preload_voice(self):
        self.calls.append("preload_voice")

    def preload_stt(self):
        self.calls.append("preload_stt")

    def start_reading(self):
        self.calls.append("start_reading")

    def listen(self, *args):
        self.calls.append("listen")

    def wake_listener(self, on_wake):
        self.calls.append("wake_listener")

    def calibrate(self, seconds):
        self.calls.append("calibrate")

    def unload(self):
        self.calls.append("unload")


class SilencingBrain(FakeBrain):
    """FakeBrain que, como Brain, activa el silencio y apaga la voz."""

    def process(self, text):
        self.processed.append(text)
        self.settings.values.update({SILENT_SETTING: True, VOICE_SETTING: None, WAKE_SETTING: None})
        return "Modo silencioso."


@pytest.mark.parametrize("command", ["/silencio", "modo silencioso"])
def test_la_confirmacion_no_se_lee_en_voz_alta(command):
    voice = SpyVoice()
    brain = SilencingBrain(**{VOICE_SETTING: True})

    launcher.interactive_mode(brain, read=reader([command, "salir"]), voice=voice)

    assert "start_reading" not in voice.calls
    assert voice.calls[-1] == "unload"


def test_en_silencio_enter_no_escucha_ni_se_calibra(capsys):
    voice = SpyVoice()
    brain = FakeBrain(**{SILENT_SETTING: True})
    read = reader(["", "/calibrar voz", "salir"])

    launcher.interactive_mode(brain, read=read, voice=voice)

    assert voice.calls == []
    assert brain.processed == []
    assert SILENT_BLOCKS in capsys.readouterr().out
    assert read.prompts[0] == "\nTú [silencio]: "


def test_asia_voz_con_un_mensaje_no_lee_la_confirmacion(monkeypatch):
    from core.voice import session

    def no_voice(*args, **kwargs):
        raise AssertionError("no se crea la sesión de voz")

    monkeypatch.setattr(session, "VoiceSession", no_voice)
    brain = FakeBrain("Modo silencioso.", **{VOICE_SETTING: True})
    from test_launcher import TTY

    launcher.main(["--voz", "modo silencioso"], stdin=TTY, brain_factory=lambda: brain)

    assert brain.processed == ["modo silencioso"]


def test_lo_oido_pide_las_mismas_palabras_y_atribuir_las_opiniones():
    from core.voice.meeting import meeting_prompt

    prompt = meeting_prompt("Para mí fue el mejor partido.")

    assert "Para mí fue el mejor partido." in prompt
    assert "sin cambiarles el género" in prompt and "cita textual" in prompt


def test_el_resumen_de_escucha_no_anade_nada_ajeno_y_atribuye_toda_opinion():
    from core.voice.meeting import meeting_prompt

    prompt = meeting_prompt("Qué mal árbitro.")

    assert "1 o 2 frases" in prompt
    assert "Di solo lo que está en ese texto" in prompt and "opiniones tuyas" in prompt
    assert "sin cambiar ni una palabra" in prompt and "narrador" not in prompt
    assert "error del reconocimiento de voz" in prompt


def test_catarra_oido_por_whisper_vuelve_a_ser_catar_antes_de_resumir():
    from core.voice.meeting import fix_heard

    assert fix_heard("El mundial en catarra fue largo y Catarra gana.") == "El mundial en Catar fue largo y Catar gana."
    assert fix_heard("Un catarro fuerte") == "Un catarro fuerte"
