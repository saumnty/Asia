"""Correcciones de lo que Whisper entiende mal de "explica el archivo X a fondo" (core/voice/corrections.py)."""
import pytest

from config.settings_manager import read_json
from core.paths import DEFAULTS_FILE
from core.voice.corrections import fix_commands
from core.voice.vocabulary import vocabulary_prompt
from test_voice_input import session, silence, speech

VOCABULARY = ["ROADMAP", "contexto", "CONTEXTO.md"]


@pytest.mark.parametrize("heard, fixed", [
    ("Explica el archivo ROADMAP en Fondant.", "Explica el archivo ROADMAP a fondo."),
    ("Explica el archivo ROADMAP en fondo", "Explica el archivo ROADMAP a fondo"),
    ("Resume la carpeta docs en fondán?", "Resume la carpeta docs a fondo?"),
    ("explica ROADMAP.md an fondo.", "explica ROADMAP.md a fondo."),
])
def test_en_fondo_al_final_pasa_a_a_fondo(heard, fixed):
    assert fix_commands(heard, VOCABULARY) == fixed


@pytest.mark.parametrize("phrase", [
    "Pon la imagen en fondo negro",             # no es el final de la frase
    "En fondo hay una ventana abierta, ábrela",  # al principio
    "Explica el archivo ROADMAP a fondo.",       # ya está bien
    "Muestra el proyecto activo",
])
def test_frases_legitimas_no_cambian(phrase):
    assert fix_commands(phrase, VOCABULARY) == phrase


@pytest.mark.parametrize("heard, fixed", [
    ("Explica el actual ROADMAP", "Explica el archivo ROADMAP"),
    ("Explica el activo ROADMAP en fondo.", "Explica el archivo ROADMAP a fondo."),
    ("Resume el actual CONTEXTO.md", "Resume el archivo CONTEXTO.md"),
    ("Resume el activo contexto", "Resume el archivo contexto"),
    ("Oye Asia, explica el actual ROADMAP", "Oye Asia, explica el archivo ROADMAP"),
])
def test_el_actual_o_el_activo_pasan_a_el_archivo(heard, fixed):
    assert fix_commands(heard, VOCABULARY) == fixed


@pytest.mark.parametrize("phrase", [
    "Explica el actual estado del proyecto",  # "estado" no parece un archivo
    "Explica el activo fijo",
    "Dime el actual ROADMAP",                  # otro verbo
])
def test_el_actual_sin_archivo_no_cambia(phrase):
    assert fix_commands(phrase, VOCABULARY) == phrase


def test_el_vocabulario_de_whisper_trae_a_fondo_y_explica_el_archivo():
    words = read_json(DEFAULTS_FILE)["voice"]["stt_vocabulary"]

    assert "a fondo" in words and "explica el archivo" in words
    assert "a fondo" in vocabulary_prompt([], [], [], words)


def test_listen_entrega_la_frase_corregida():
    voice, stt = session(silence(0.3) + speech(1.5) + silence(1), text="Explica el actual ROADMAP en Fondant.")

    assert voice.listen().text == "Explica el archivo ROADMAP a fondo."
