"""/buscar no dice «No encontré una respuesta directa» si los fragmentos traen el término buscado."""
import pytest

from core import prompts, wikipedia_dual
from core.rag import quotes
from core.rag.library import Library, fragment_header
from core.rag.quotes import best_fragments


def context(text):
    header = fragment_header({"file_path": "Fotosíntesis.wiki", "start_line": 1, "end_line": 2, "section": "Fotosíntesis"})
    return f"\n{header}\nFuente: wikipedia (enciclopedia)\nContenido:\nFotosíntesis\n{text}\n"


@pytest.fixture(autouse=True)
def fuentes(tmp_path, monkeypatch):
    library = Library(tmp_path / "fuentes.json")
    library.save("wikipedia", "enciclopedia", "wiki.zim", 1, named_only=True)
    monkeypatch.setattr(quotes, "Library", lambda: library)


@pytest.mark.parametrize("pregunta", ["qué es la fotosíntesis", "¿Qué es la fotosíntesis en wikipedia?",
                                      "explícame la fotosíntesis"])
def test_con_el_termino_no_dice_que_no_encontro(pregunta):
    shown = best_fragments(context("La fotosíntesis convierte la luz en energía."), pregunta)

    assert shown.startswith(prompts.FRAGMENTS_WITH_TERM) and "convierte la luz" in shown
    assert prompts.NO_DIRECT_ANSWER not in shown
    # Lo demás lo sigue tratando como fragmentos sin respuesta redactada.
    assert wikipedia_dual.not_good(shown)


@pytest.mark.parametrize("pregunta", ["qué es el teorema de Pitágoras", "quién descubrió la fotosíntesis", ""])
def test_sin_el_termino_entero_lo_dice_como_antes(pregunta):
    assert best_fragments(context("La fotosíntesis convierte la luz en energía."), pregunta) \
        .startswith(prompts.NO_DIRECT_ANSWER)
