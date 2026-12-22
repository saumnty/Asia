"""Z3: lo oído en una reunión no sale a un proveedor externo sin autorizar ese envío, ni en modo abierto,
y no se reenvía en mensajes posteriores (ni lo que el modelo local respondió viéndolo).

Proveedores falsos (test_confidencial.make_brain): se mira qué texto recibe el Gemini falso.
"""
import json

import pytest

import launcher
from config.settings_manager import SettingsManager
from core import paths
from core.actions.voice import SILENT_SETTING
from core.permissions import PermissionEngine, Request
from core.permissions.rules import LIBRE, PREGUNTAR
from core.provenance import ADJUNTO, USUARIO, Fragment, request_sources
from core.voice import meeting as z3
from core.voice.session import Heard
from core.voice.vad import DONE
from providers.provider_router import MEETING_CONFIRM_NOTE
from test_confidencial import interactive, make_brain

@pytest.fixture(autouse=True)
def con_si_por_sesion():
    """Desde el 21-dic lo exportable sale solo con tu «sí» (por envío o por sesión): estas pruebas son de lo que pasa CON el sí por sesión."""
    from core.confidential import exportable_en_sesion
    exportable_en_sesion(True)
    yield
    exportable_en_sesion(False)


SAID = "DICHO_EN_LA_REUNION"
OTHER = "DICHO_EN_OTRA_REUNION"
HINT = 'Para enviarlo una sola vez: "envía esto a Gemini".'


class Meeting:
    def __init__(self, *texts):
        self.texts = list(texts)

    def listen(self, stop_requested=lambda: False):
        return Heard(self.texts.pop(0), DONE)


class Echo:
    """Un modelo local que repite lo oído si lo ve en el prompt (como podría hacerlo el 7B)."""

    def __init__(self):
        self.received = []

    def complete(self, messages, on_chunk=None, **options):
        self.received.append(messages)
        seen = any(SAID in m["content"] for m in messages)
        answer = f"repito: {SAID}" if seen else "respuesta local"

        if on_chunk:
            on_chunk(answer)

        return answer


@pytest.fixture
def meeting(monkeypatch):
    holder = {}
    monkeypatch.setattr(launcher, "open_meeting", lambda settings, voice=None: holder["meeting"])
    return holder


def use(mode="normal", **extra):
    SettingsManager.set_overrides({"default_provider": "gemini", SILENT_SETTING: True, z3.MEETING_SETTING: True,
                                   "confidential_mode": mode, **extra})


def sent(brain):
    return ["\n".join(m["content"] for m in messages) for messages in brain.provider_router.providers["gemini"].received]


def hear(brain, said=SAID):
    with request_sources(Fragment(z3.MEETING_LABEL, z3.meeting_prompt(said))):
        return brain.provider_router.chat(z3.meeting_prompt(said))


def say(brain, text):
    with request_sources(Fragment(USUARIO, text)):
        return brain.provider_router.chat(text)


# --- Sin autorización para ese envío, responde el modelo local ------------------------------

@pytest.mark.parametrize("mode, extra", [("normal", {}), ("abierto", {}), ("abierto", {"external_allow_memory": True})])
def test_lo_oido_no_sale_sin_autorizar_ni_en_modo_abierto(meeting, capsys, mode, extra):
    use(mode, **extra)
    meeting["meeting"] = Meeting(SAID)
    brain = make_brain()

    out = interactive(brain, ["", "salir"], capsys)

    assert sent(brain) == []
    assert "No envié esto a gemini" in out and "respuesta de ollama" in out and HINT in out


def test_un_todos_ya_contestado_no_vale_y_se_pregunta_con_aviso():
    use("normal", allow_external=True)
    brain = make_brain()
    router = brain.provider_router
    router.allow_all_this_run = True
    asked = []
    router.confirm = lambda summary: asked.append(summary) or False

    answer = hear(brain)

    assert sent(brain) == [] and "respuesta de ollama" in answer
    assert len(asked) == 1 and asked[0].endswith(MEETING_CONFIRM_NOTE)
    assert router.allow_all_this_run is True

    # Lo demás sigue con su "todos".
    with request_sources(Fragment(USUARIO, "explica"), Fragment(ADJUNTO, "x = 1")):
        router.chat("explica x = 1")

    assert len(sent(brain)) == 1 and len(asked) == 1


def test_un_si_a_la_confirmacion_vale_solo_para_ese_envio():
    use("normal", allow_external=True)
    brain = make_brain()
    router = brain.provider_router
    answers = ["all", False]
    router.confirm = lambda summary: answers.pop(0)

    hear(brain, OTHER)
    hear(brain, SAID)

    [first] = sent(brain)
    assert OTHER in first and SAID not in first
    assert router.allow_all_this_run is False and answers == []


def test_el_fallback_no_se_lleva_lo_oido():
    use("abierto", default_provider="ollama", fallback_provider="gemini")
    brain = make_brain(ollama_fail=RuntimeError("caído"))

    answer = hear(brain)

    assert sent(brain) == []
    assert "no usé el fallback gemini" in answer and "No salió nada" in answer


def test_en_modo_local_no_sale_ni_autorizado(meeting, capsys):
    use("local")
    meeting["meeting"] = Meeting(SAID)
    brain = make_brain()

    out = interactive(brain, ["", "envía esto a Gemini", "confirmar envío", "salir"], capsys)

    assert sent(brain) == []
    assert HINT not in out and "Estás en modo local: no envío nada afuera." in out


# --- Autorizado esa vez: sale solo lo de ese mensaje -------------------------------------------

@pytest.mark.parametrize("mode", ["normal", "abierto"])
def test_autorizar_un_envio_manda_solo_ese_mensaje(meeting, capsys, mode):
    use(mode)
    meeting["meeting"] = Meeting(OTHER, SAID)
    brain = make_brain()

    out = interactive(brain, ["hola, soy yo", "", "", "envía esto a Gemini", "confirmar envío", "salir"], capsys)

    first, authorized = sent(brain)
    assert "hola, soy yo" in first
    # La otra reunión y las respuestas locales a lo oído no van; lo escrito por el usuario, sí.
    assert SAID in authorized and OTHER not in authorized and "respuesta de ollama" not in authorized
    assert "hola, soy yo" in authorized
    assert "Saldría a gemini: reunion:" in out
    entries = [json.loads(line) for line in paths.EXTERNAL_AUDIT_FILE.read_text(encoding="utf-8").splitlines()]
    assert entries[-1]["autorizacion"] == "una vez" and "reunion" in entries[-1]["tipos"]


# --- En mensajes posteriores no se reenvía -----------------------------------------------------

@pytest.mark.parametrize("mode, extra", [("normal", {}), ("abierto", {}), ("abierto", {"external_allow_memory": True})])
def test_los_turnos_de_reunion_no_van_en_envios_posteriores(meeting, capsys, mode, extra):
    use(mode, **extra)
    meeting["meeting"] = Meeting(SAID)
    brain = make_brain()

    interactive(brain, ["", "y del clima qué opinas?", "envía esto a Gemini", "confirmar envío", "salir"], capsys)

    texts = sent(brain)
    assert len(texts) == 2 and all("y del clima qué opinas?" in text for text in texts)
    assert all(SAID not in text and "respuesta de ollama" not in text for text in texts)


@pytest.mark.parametrize("mode", ["normal", "abierto"])
def test_lo_que_el_local_respondio_viendo_la_reunion_no_sale_despues(mode):
    use(mode, default_provider="ollama")
    brain = make_brain()
    local = brain.provider_router.providers["ollama"] = Echo()

    hear(brain)
    answer = say(brain, "qué dijeron?")

    # En local la conversación sigue pudiendo referirse a lo oído.
    assert SAID in answer and any(SAID in m["content"] for m in local.received[-1])

    SettingsManager.set_overrides({**SettingsManager.overrides, "default_provider": "gemini"})
    say(brain, "y ahora qué hago?")

    [text] = sent(brain)
    # La pregunta del usuario sigue saliendo; la respuesta local que repetía lo oído, no.
    assert "qué dijeron?" in text and SAID not in text and "repito" not in text


def test_lo_que_respondio_el_externo_sin_ver_la_reunion_si_sigue_en_la_charla():
    use("abierto")
    brain = make_brain()

    hear(brain)
    say(brain, "hola")
    say(brain, "y ahora?")

    first, second = sent(brain)
    assert SAID not in first + second
    assert "respuesta de gemini" in second
    assert brain.provider_router.history_labels[2:4] == [USUARIO, USUARIO]


# --- Motor de permisos (2.0): tampoco sale sin preguntar en modo abierto ----------------------

def test_el_motor_pregunta_por_lo_oido_tambien_en_modo_abierto(tmp_path):
    engine = PermissionEngine(folders=[tmp_path], project_root=tmp_path, mode="abierto")

    assert engine.check(Request("proveedor", "enviar", "gemini", etiquetas=frozenset({z3.MEETING_LABEL}))).efecto == PREGUNTAR
    assert engine.check(Request("proveedor", "enviar", "gemini", etiquetas=frozenset({ADJUNTO}))).efecto == LIBRE
