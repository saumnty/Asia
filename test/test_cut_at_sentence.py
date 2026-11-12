"""Una respuesta que llega a answer_limits se corta en la última frase completa, no a la mitad."""
import pytest

from config.settings_manager import SettingsManager
from providers.ollama_provider import CUT_NOTICE, OllamaProvider, until_last_sentence, without_cut_notice

TEXT = "Un grafo bipartito divide los vértices en dos grupos. Cada arista une uno de cada grupo. Sirve para empare"
COMPLETE = "Un grafo bipartito divide los vértices en dos grupos. Cada arista une uno de cada grupo."


class Client:
    def __init__(self, text, reason, size=4):
        self.text, self.reason, self.size = text, reason, size

    def ps(self):
        raise ConnectionError

    def show(self, model):
        raise ConnectionError

    def chat(self, model, messages, stream=False, options=None, **kwargs):
        if not stream:
            return {"message": {"content": self.text}, "done_reason": self.reason}

        pieces = [self.text[i:i + self.size] for i in range(0, len(self.text), self.size)]
        chunks = [{"message": {"content": piece}, "done": False} for piece in pieces]
        chunks.append({"message": {"content": ""}, "done": True, "done_reason": self.reason})
        return iter(chunks)


def provider(text, reason="length"):
    result = OllamaProvider.__new__(OllamaProvider)
    result.settings = SettingsManager()
    result.client = Client(text, reason)
    return result


def ask(text, reason="length", stream=True, max_tokens=150):
    chunks = []
    answer = provider(text, reason).complete(
        [{"role": "user", "content": "hola"}], max_tokens=max_tokens, on_chunk=chunks.append if stream else None
    )
    return answer, chunks


@pytest.mark.parametrize("stream", [False, True])
def test_cortada_por_el_tope_termina_en_la_ultima_frase_completa(stream):
    answer, chunks = ask(TEXT, stream=stream)

    assert without_cut_notice(answer) == (COMPLETE, CUT_NOTICE.format(150))
    assert "empare" not in answer

    if stream:
        assert "".join(chunks) == answer


def test_en_streaming_la_frase_a_medias_no_se_muestra_nunca():
    _, chunks = ask(TEXT)

    assert all("empare" not in chunk for chunk in chunks)
    # Se muestra frase por frase: lo mostrado siempre acaba donde acaba una frase.
    shown = "".join(chunks[:-1])
    assert shown == COMPLETE


@pytest.mark.parametrize("stream", [False, True])
def test_terminada_sin_llegar_al_tope_no_se_toca(stream):
    text = "Un grafo bipartito tiene dos grupos. Sirve para emparejar"
    answer, chunks = ask(text, reason="stop", stream=stream)

    assert answer == text
    assert stream is False or "".join(chunks) == text


def test_en_streaming_sin_tope_se_muestra_trozo_a_trozo():
    _, chunks = ask(TEXT, reason="stop", max_tokens=None)

    assert len(chunks) > 10 and len(chunks[0]) < len(COMPLETE.split(".")[0])
    assert "".join(chunks) == TEXT


@pytest.mark.parametrize("stream", [False, True])
def test_cortada_sin_ninguna_frase_completa_se_deja_entera(stream):
    answer, _ = ask("Una sola frase muy larga que no termina", stream=stream)

    assert without_cut_notice(answer)[0] == "Una sola frase muy larga que no termina"


@pytest.mark.parametrize("stream", [False, True])
def test_cortada_justo_despues_de_un_punto_no_pierde_la_frase(stream):
    answer, _ = ask("Primera frase. Segunda frase.", stream=stream)

    assert without_cut_notice(answer)[0] == "Primera frase. Segunda frase."


def test_los_decimales_y_las_abreviaturas_numericas_no_cortan_la_frase():
    assert until_last_sentence("La versión es 3.5 y sigue") == "La versión es 3.5 y sigue"
    assert until_last_sentence("Hecho. La versión es 3.5 y sig") == "Hecho."


def test_las_lineas_de_una_lista_cuentan_como_frases():
    assert until_last_sentence("Pasos:\n1. abrir\n2. cer") == "Pasos:\n1. abrir"
