"""Resumen de reunión con opiniones: cada postura es una cita textual, sin modelo.

La transcripción es la real de la prueba del 12-dic, con sus errores de Whisper («Ertoloca», «doja»).
El resumen del modelo decía «incorrecta», hablaba de un «narrador» y daba la pregunta del conductor por postura.
"""
import pytest

import launcher
from core.voice import meeting as z3
from core.voice import posturas
from core.voice.session import DONE, Heard

TRANSCRIPT = (
    "Lo que vamos a hablar es el día de hoy de Ertoloca. Ertoloca hizo bien en llevar a su equipo antes a catar o "
    "hizo las cosas mal. ¿Qué es lo que pienso? Bueno, yo para empezar te voy a decir algo. Yo no me llevaré un "
    "equipo de fútbol a tomar vino para saber si es bueno o malo. ¿Qué es eso? Los llevaron a catar. ¡No! ¡No, a "
    "ver! ¡Por favor! ¡Por favor! ¡A qué cabeza le cabe llevarnos a tomar! ¡Qué es que eres una maquina, una "
    "maquina! ¡Eres un atleta! ¡El país! ¡A ver! ¡Mira, a ver lo que dice! ¡Está doja catar con cu! ¿Está doja "
    "catar? ¡No! ¡Por Dios! ¡Pues a la voz que te pidió! ¡A ver! ¡Pues a los putos casos tú canto! Tú que "
    "piensas, tú que piensas. Yo creo que fue la decisión correcta separar el equipo para irse así matando El "
    "fútbol mexicano, el fútbol mexicano es el mucho más importante, carajo!"
)
QUOTES = ["«Yo no me llevaré un equipo de fútbol a tomar vino para saber si es bueno o malo»",
          "«Yo creo que fue la decisión correcta separar el equipo para irse así matando El fútbol mexicano, el fútbol "
          "mexicano es el mucho más importante, carajo!»"]


def known(name):
    return name != "Ertoloca"


def test_cada_postura_es_una_cita_textual_de_lo_oido():
    reply = posturas.summary(TRANSCRIPT, known)

    for quoted in QUOTES:
        assert quoted.strip("«»") in TRANSCRIPT

    positions = reply.split(posturas.QUESTIONS)[0].splitlines()[1:]
    assert [p.removeprefix("• ") for p in positions] == QUOTES


def test_no_invierte_la_opinion_ni_habla_de_narrador():
    reply = posturas.summary(TRANSCRIPT, known)

    assert "fue la decisión correcta" in reply
    assert "incorrecta" not in reply and "narrador" not in reply.lower()


def test_la_pregunta_del_conductor_va_aparte_aunque_llegue_sin_signos():
    positions, rest = posturas.summary(TRANSCRIPT, known).split(posturas.QUESTIONS)

    assert "hizo las cosas mal" not in positions
    assert "«Ertoloca hizo bien en llevar a su equipo antes a catar o hizo las cosas mal»" in rest
    assert "¿Qué es eso?" not in rest


def test_marca_el_nombre_que_no_conoce():
    reply = posturas.summary(TRANSCRIPT, known)

    assert reply.endswith(f"{posturas.DOUBTFUL} Ertoloca.")
    assert posturas.DOUBTFUL not in posturas.summary(TRANSCRIPT, None)


def test_un_nombre_escrito_de_dos_formas_es_dudoso():
    heard = "Yo creo que hoy juega Villalba. Dicen que Villalva está lesionado."

    assert posturas.doubtful_names(heard) == ["Villalba", "Villalva"]


def test_sin_opiniones_resume_el_modelo():
    assert posturas.summary("¿Cuándo entregamos el informe? El viernes hay reunión.") is None


@pytest.mark.parametrize("sentence", [
    "Fue la decisión correcta separar el equipo.", "Me parece que no.", "Para mí, es lo mejor.",
    "Eso ha sido un error.", "Deberíamos esperar.",
])
def test_reconoce_una_opinion(sentence):
    assert posturas.is_opinion(sentence)


@pytest.mark.parametrize("sentence", [
    "El viernes hay reunión.", "Compré un regalo para mi hermano.", "¿Crees que fue un error?",
])
def test_lo_que_no_es_una_opinion(sentence):
    assert not posturas.is_opinion(sentence)


def test_una_cita_muy_larga_se_corta_y_se_ve():
    quoted = posturas.quote("Yo creo que " + "palabra " * 80)

    assert quoted.endswith("…»") and len(quoted.split()) == posturas.MAX_WORDS


class Router:
    def __init__(self):
        self.remembered = []

    def chat(self, *args, **kwargs):
        raise AssertionError("con opiniones no se llama al modelo")

    def remember_action(self, text, answer, fragments):
        self.remembered.append((answer, [f.label for f in fragments]))


def test_el_launcher_contesta_sin_modelo_y_lo_guarda_como_reunion(capsys, monkeypatch):
    brain = type("B", (), {})()
    brain.provider_router = Router()
    monkeypatch.setattr(posturas, "local_names", lambda: known)

    reply = launcher.answer_meeting(brain, Heard(TRANSCRIPT, DONE))
    out = capsys.readouterr().out

    assert f"{z3.MEETING_MARK} Asia: {posturas.HEADER}" in out and QUOTES[0] in out
    assert brain.provider_router.remembered == [(reply, [z3.MEETING_LABEL])]
