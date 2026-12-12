"""Una respuesta sin fin de frase («Teeee amoooo…») no deja la pantalla ni la voz vacías hasta el final."""
import queue

import numpy as np
import pytest

from config.settings_manager import SettingsManager
from core.voice.reading import FORCE_CUT_CHARS, Reading, SentenceSplitter
from providers.ollama_provider import HELD_MAX_CHARS, OllamaProvider

ALARGADO = ["T"] + ["e"] * 900 + [" a"] + ["m"] * 200 + ["o"] * 200


def test_el_troceador_corta_aunque_no_haya_fin_de_frase():
    splitter = SentenceSplitter()
    cortes = []

    for token in ALARGADO:
        cortes += splitter.feed(token)

    assert len(cortes) >= 4
    assert all(len(c) <= FORCE_CUT_CHARS for c in cortes)
    assert "".join(cortes) + splitter.flush() == "".join(ALARGADO)


def test_corta_en_el_ultimo_espacio_y_no_parte_una_palabra_si_puede():
    splitter = SentenceSplitter()
    texto = "palabra " * 80
    cortes = splitter.feed(texto)

    assert cortes and all(c.endswith(" ") for c in cortes)


def test_dentro_de_un_bloque_de_codigo_no_corta():
    splitter = SentenceSplitter()

    assert splitter.feed("```python\n" + "x = 1 " * 100) == []


class Altavoz:
    def play(self, audio, rate):
        pass

    def stop(self):
        pass


class Voz:
    def synthesize(self, text):
        return np.zeros(10, dtype="float32"), 22050


def test_la_voz_empieza_antes_de_que_acabe_la_respuesta():
    reading = Reading(Voz(), Altavoz())

    for token in ALARGADO[:600]:
        reading.feed(token)

    assert reading.wait_first_audio(timeout=5)
    reading.stop()


def test_el_streaming_con_tope_enseña_el_texto_sin_esperar_al_final():
    vistos = []

    class Client:
        def ps(self):
            raise ConnectionError

        def show(self, model):
            raise ConnectionError

        def chat(self, **kwargs):
            def trozos():
                for token in ALARGADO:
                    vistos.append("generado")
                    yield {"message": {"content": token}}

                yield {"message": {"content": ""}, "done": True, "done_reason": "stop"}

            return trozos()

    provider = OllamaProvider.__new__(OllamaProvider)
    provider.settings = SettingsManager()
    provider.client = Client()
    provider.complete([{"role": "user", "content": "x"}], on_chunk=lambda c: vistos.append("pantalla"), max_tokens=150)

    primero = vistos.index("pantalla")
    assert primero <= HELD_MAX_CHARS + 20
    assert vistos.count("pantalla") >= 3


# --- Los dos «baja» de Opus (12-dic) ---------------------------------------------------------------

def test_una_fila_de_tabla_larga_no_se_parte():
    splitter = SentenceSplitter()
    fila = "| " + " | ".join(f"columna{i} con bastante texto" for i in range(12)) + " |"
    assert len(fila) > FORCE_CUT_CHARS
    cortes = splitter.feed(fila)

    assert cortes == []
    cortes = splitter.feed("\nDespués de la tabla.\n")
    assert cortes[0] == fila + "\n"
    assert cortes[1].strip() == "Después de la tabla."


def test_una_fila_de_codigo_indentado_larga_tampoco_se_parte():
    splitter = SentenceSplitter()
    linea = "    " + "x = 1; " * 60

    assert splitter.feed(linea) == []
    assert splitter.feed("\n")[0] == linea + "\n"


def test_el_texto_normal_sigue_cortando_a_los_240_aun_con_una_tabla_antes():
    splitter = SentenceSplitter()
    splitter.feed("| a | b |\n")
    cortes = splitter.feed("palabra " * 80)

    assert cortes and all(len(c) <= FORCE_CUT_CHARS for c in cortes)


def _provider_con(tokens, done_reason):
    class Client:
        def ps(self):
            raise ConnectionError

        def show(self, model):
            raise ConnectionError

        def chat(self, **kwargs):
            def trozos():
                for token in tokens:
                    yield {"message": {"content": token}}

                yield {"message": {"content": ""}, "done": True, "done_reason": done_reason, "eval_count": 150}

            return trozos()

    provider = OllamaProvider.__new__(OllamaProvider)
    provider.settings = SettingsManager()
    provider.client = Client()
    return provider


def test_cortada_por_el_tope_a_media_frase_se_marca_con_puntos_suspensivos():
    provider = _provider_con(["palabra "] * 60, "length")
    pantalla = []
    respuesta = provider.complete([{"role": "user", "content": "x"}], on_chunk=pantalla.append, max_tokens=150)

    assert "…" in respuesta and "[Respuesta recortada" in respuesta
    antes_del_aviso = respuesta.split("[Respuesta recortada")[0].rstrip()
    assert antes_del_aviso.endswith("…")
    assert "".join(pantalla) == respuesta


def test_cortada_por_el_tope_en_una_frase_completa_no_se_marca():
    provider = _provider_con(["Primera frase. ", "Segunda frase. ", "Tercera a medi"], "length")
    respuesta = provider.complete([{"role": "user", "content": "x"}], on_chunk=lambda c: None, max_tokens=150)

    assert "…" not in respuesta
    assert respuesta.split("[Respuesta recortada")[0].rstrip().endswith("Segunda frase.")


def test_sin_corte_por_el_tope_no_se_añade_nada():
    provider = _provider_con(["palabra "] * 60, "stop")
    respuesta = provider.complete([{"role": "user", "content": "x"}], on_chunk=lambda c: None, max_tokens=150)

    assert "…" not in respuesta and "[Respuesta recortada" not in respuesta
