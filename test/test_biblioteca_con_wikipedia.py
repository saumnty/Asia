"""«busca en la biblioteca X» consulta también la enciclopedia, no solo los archivos de tus proyectos."""
import pytest

from core import prompts
from core.actions import explore
from core.fixed_intents import says_library
from core.rag.library import Library
from test_confidencial import make_brain

WIKI = f"{prompts.NO_DIRECT_ANSWER}\n\nTeorema de Pitágoras: hipotenusa y catetos."
PROYECTO = f"{prompts.NO_DIRECT_ANSWER}\n\n[ROADMAP.md] Pendientes."


@pytest.fixture
def biblioteca(tmp_path, monkeypatch):
    zim = tmp_path / "wikipedia.zim"
    zim.write_bytes(b"x")
    library = Library(tmp_path / "fuentes.json")
    library.save("asia", "proyecto", str(tmp_path), 1)
    library.save("wikipedia", "enciclopedia", str(zim), 1, named_only=True)
    monkeypatch.setattr(explore, "Library", lambda: library)
    brain = make_brain()
    asked, found = [], {"wikipedia": WIKI}

    class Tools:
        def execute(self, name, **kwargs):
            asked.append(kwargs["question"])
            return found["wikipedia"] if kwargs["question"].endswith(" en wikipedia") else PROYECTO

    brain.tool_registry = Tools()
    brain.zim_search_inputs = lambda question: (question, "", {})
    brain.preload_answer_model = lambda: None
    return brain, asked, found


def test_una_pregunta_del_mundo_va_a_la_enciclopedia(biblioteca):
    brain, asked, _ = biblioteca

    assert brain.process("busca en la biblioteca qué es el teorema de Pitágoras") == WIKI
    assert asked == ["qué es el teorema de Pitágoras en wikipedia"]


def test_si_la_enciclopedia_no_trae_nada_se_mira_el_resto(biblioteca):
    brain, asked, found = biblioteca
    found["wikipedia"] = prompts.NOT_FOUND_IN_WIKIPEDIA

    assert brain.process("busca en la biblioteca qué es el teorema de Pitágoras") == PROYECTO
    assert len(asked) == 2


@pytest.mark.parametrize("frase", ["busca en la biblioteca cómo funciona el brain de asia",
                                   "busca en mis fuentes qué es el teorema de Pitágoras"])
def test_lo_de_tus_proyectos_y_tus_fuentes_no_cambia(biblioteca, frase):
    brain, asked, _ = biblioteca

    assert brain.process(frase) == PROYECTO
    assert len(asked) == 1 and not asked[0].endswith(" en wikipedia")


def test_solo_la_palabra_biblioteca():
    assert says_library("busca en la biblioteca el PID") and says_library("busca el PID en mi biblioteca")
    assert not says_library("busca el PID en wikipedia")
