"""«repite lo que dije tal cual» devuelve lo dicho, sin modelo; ninguna instrucción interna sale en la respuesta."""
import pytest

from config.settings_manager import SettingsManager
from core.brain import Brain
from core.eco import GREETING_REPLY, NOTHING_SAID, asks_what_i_said, greeting_reply
from core.instrucciones import EMPTIED, Filtro, limpia
from core.voice.meeting import MEETING_RULES, meeting_prompt
from providers.provider_router import BRIEF_REMINDER, SILENT_REMINDER, VOICE_REMINDER

RULES = [VOICE_REMINDER, BRIEF_REMINDER, SILENT_REMINDER]


class Boom:
    def detect(self, *args, **kwargs):
        raise AssertionError("no debía llamar al IntentEngine")

    def chat(self, *args, **kwargs):
        raise AssertionError("no debía llamar al modelo")


@pytest.fixture
def brain(monkeypatch):
    made = Brain.__new__(Brain)
    made.intent_engine = made.provider_router = Boom()
    made.settings = SettingsManager()
    monkeypatch.setattr(Brain, "app_names", lambda self: [])
    return made


@pytest.mark.parametrize("text", [
    "repite lo que dije tal cual", "Repite lo que te dije", "repíteme lo que acabo de decir",
    "repite tal cual lo que dije", "di lo que dije antes, por favor".replace(",", ""), "repite mi último mensaje",
])
def test_reconoce_el_pedido_de_repetir_lo_dicho(text):
    assert asks_what_i_said(text)


@pytest.mark.parametrize("text", [
    "repite lo que dijiste", "repite la respuesta anterior", "repite lo que dije y tradúcelo", "repite tal cual: hola",
])
def test_otros_pedidos_no_son_repetir_lo_dicho(text):
    assert not asks_what_i_said(text)


def test_repite_el_mensaje_anterior_del_usuario_sin_modelo(brain):
    assert brain.process("di Te amo") == "Te amo"
    assert brain.process("repite textualmente: Espero que estén bien") == "Espero que estén bien"
    assert brain.process("repite lo que dije tal cual") == "repite textualmente: Espero que estén bien"
    assert brain.process("repite lo que dije") == "repite textualmente: Espero que estén bien"
    assert brain.last_action is None


def test_sin_nada_anterior_lo_dice(brain):
    assert brain.process("repite lo que dije tal cual") == NOTHING_SAID


@pytest.mark.parametrize("text", ["mucho gusto", "Mucho gusto, Asia", "encantado de conocerte", "un gusto"])
def test_mucho_gusto_no_se_despide(brain, text):
    assert brain.process(text) == GREETING_REPLY


@pytest.mark.parametrize("text", ["mucho gusto en el ajedrez me da ganar", "con mucho gusto lo haría", "gusto"])
def test_otras_frases_con_gusto_van_al_modelo(text):
    assert greeting_reply(text) is None


LEAK = "Encantada, repito lo que dijiste tal cual: (Responde en 1 a 3 frases, en un solo párrafo, sin listas: se va a leer en voz alta.)"


@pytest.mark.parametrize("answer", [
    LEAK,
    "Claro. Responde en 1 a 3 frases, en un solo párrafo, sin listas: se va a leer en voz alta.",
    "Claro. (responde en 2 a 5  frases)",
    "Vale.\n\n(Responde en 1 o 2 frases cortas, sin listas.)",
])
def test_la_instruccion_no_sale(answer):
    cleaned = limpia(answer, RULES)

    assert "esponde en" not in cleaned
    assert cleaned.split()[0] == answer.split()[0]


def test_una_respuesta_que_solo_era_la_instruccion_lo_dice():
    assert limpia(VOICE_REMINDER.strip(), RULES) == EMPTIED


def test_una_respuesta_normal_no_cambia():
    text = "  Responde el servidor en 3 frases (o más).\n\nResponde en inglés si quieres.  "
    assert limpia(text, RULES) == text


@pytest.mark.parametrize("size", [1, 3, 7, 40])
def test_a_trozos_sale_lo_mismo_que_de_una_vez(size):
    for answer in (LEAK, "Responder es fácil (claro). Responde en inglés.", "a (Responde en 2 a 5 frases.) b"):
        out = []
        filtro = Filtro(RULES, out.append)

        for i in range(0, len(answer), size):
            filtro.feed(answer[i:i + size])
            assert "frases" not in "".join(out) or "frases" not in answer

        filtro.flush()
        assert "".join(out) == limpia(answer, RULES)


def test_lo_que_se_pide_sobre_la_reunion_tampoco_sale():
    prompt = meeting_prompt("Qué mal árbitro.")

    for rule in MEETING_RULES:
        assert rule in prompt
        assert rule not in limpia(f"Vale. {rule}", MEETING_RULES)


@pytest.mark.parametrize("voice", [False, True])
def test_el_router_no_deja_salir_la_instruccion_ni_en_el_historial(monkeypatch, voice):
    from providers.provider_router import ProviderRouter

    router = ProviderRouter()
    monkeypatch.setattr(router, "voice_mode", lambda: voice)

    def complete(request, on_chunk=None, **_):
        if on_chunk:
            for i in range(0, len(LEAK), 4):
                on_chunk(LEAK[i:i + 4])

        return LEAK

    monkeypatch.setattr(router, "_complete", complete)
    chunks = []
    answer = router.chat("hola, cuéntame algo", on_chunk=chunks.append)

    assert "Responde" not in answer and "Responde" not in "".join(chunks)
    assert "".join(chunks) == answer
    assert router.history[-1]["content"] == answer


def test_el_resumen_de_varias_voces_pide_cada_postura_y_no_inventar_relaciones():
    prompt = meeting_prompt("Hay que entregar el viernes. No, yo digo que el lunes.")

    assert "si hay dos posturas o más, resume cada una" in prompt
    assert "uno dice que" in prompt and "otro responde que" in prompt
    assert "relaciones que no se dijeron" in prompt


def test_no_corta_dentro_de_una_palabra():
    text = "Corresponde en 2 a 5 frases. Fin"
    out = []
    filtro = Filtro(RULES, out.append)

    for char in text:
        filtro.feed(char)

    filtro.flush()
    assert limpia(text, RULES) == text == "".join(out)


def test_lo_dicho_incluye_las_respuestas_que_no_llegan_al_final(brain):
    brain.pending_forget = None
    brain.pending_file = ("explain_file", {}, "explica x", ["a/x.py"])
    assert brain.process("no") == "Vale, lo dejo."

    assert brain.process("repite lo que dije") == "no"


def test_un_bloque_pegado_no_es_algo_que_dijiste(brain):
    from core.provenance import ADJUNTO, Fragment, request_sources

    brain.process("di Te amo")
    block = "CLAVE=abc123"

    with request_sources(Fragment(ADJUNTO, block)):
        brain.remember_said(block)

    assert brain.process("repite lo que dije") == NOTHING_SAID
