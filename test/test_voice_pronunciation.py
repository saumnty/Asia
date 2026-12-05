"""Cómo se prepara el texto para Piper: diccionario de pronunciación, rutas y símbolos."""
import json
import os

import pytest

from core.voice.reading import SentenceSplitter
from core.voice.speakable import to_speakable


@pytest.mark.parametrize(
    "answer, expected",
    [
        ("Tienes 1.7 GB de RAM y 16GB.", "Tienes 1.7 yi be de ram y 16 yi be."),
        ("La GPU, la CPU y el SSD.", "La ge pe u, la ce pe u y el ese ese de."),
        ("La API devuelve JSON al RAG.", "La a pe i devuelve yeison al rag."),
        ("GitHub, el smartphone, Whisper y Piper.", "guit jab, el esmart fon, güisper y páiper."),
        # Las siglas solo en mayúsculas y las palabras enteras.
        ("Una rapidez de api.", "Una rapidez de api."),
        (
            "El Dr. Pérez vive en la Av. Juárez núm. 45, Col. Centro.",
            "El doctor Pérez vive en la avenida Juárez número 45, colonia Centro.",
        ),
        ("Pregunta por el Dr.", "Pregunta por el doctor."),
    ],
)
def test_diccionario_del_proyecto(answer, expected):
    assert to_speakable(answer) == expected


def test_se_edita_sin_tocar_el_codigo(tmp_path):
    file = tmp_path / "pronunciacion.json"
    file.write_text(json.dumps({"palabras": {"push": "puch"}}), encoding="utf-8")
    assert to_speakable("Haz push.", dictionary=file) == "Haz puch."

    file.write_text(json.dumps({"palabras": {"push": "pus"}}), encoding="utf-8")
    stamp = file.stat().st_mtime_ns + 1_000_000
    os.utime(file, ns=(stamp, stamp))
    assert to_speakable("Haz push.", dictionary=file) == "Haz pus."


@pytest.mark.parametrize("content", [None, "{ roto", "[1, 2]", '{"palabras": {"RAM": 3}}'])
def test_sin_diccionario_valido_habla_igual(tmp_path, content):
    file = tmp_path / "pronunciacion.json"

    if content is not None:
        file.write_text(content, encoding="utf-8")

    assert to_speakable("La RAM.", dictionary=file) == "La RAM."


def test_la_lectura_no_corta_en_una_abreviatura():
    splitter = SentenceSplitter()
    parts = []

    for char in "Vive en la Av. Juárez núm. 45 con el Dr. Pérez. Y ya. ":
        parts += splitter.feed(char)

    assert [part.strip() for part in parts] == ["Vive en la Av. Juárez núm. 45 con el Dr. Pérez.", "Y ya."]


@pytest.mark.parametrize(
    "answer, expected",
    [
        ("Abre config/settings.json y revisa num_ctx.", "Abre config barra settings punto yeison y revisa num contexto."),
        ("Revisa core/voice/tts.py.", "Revisa el archivo te te ese punto pai."),
        ("Abre el archivo core/voice/tts.py hoy.", "Abre el archivo te te ese punto pai hoy."),
        ("Está en `core/voice/`.", "Está en la carpeta voice."),
        ("Mira el core/voice/tts.py.", "Mira el archivo te te ese punto pai."),
        ("Cambia `settings.json` y `num_ctx`.", "Cambia settings punto yeison y num contexto."),
        ("Atiende 24/7 y/o por cita.", "Atiende veinticuatro siete y o por cita."),
        ("Va a 25 km/h y ganó 3/4, no 1/2.", "Va a 25 kilómetros por hora y ganó 3 cuartos, no un medio."),
        ("Sacó 18/20 el 04/12/2026.", "Sacó 18 sobre 20 el 04 del 12 del 2026."),
        ("Elige entrada/salida.", "Elige entrada barra salida."),
        ("Si x >= 5 y y != 0, son ~50 en el #1.", "Si x mayor o igual 5 y y distinto de 0, son aproximadamente 50 en el numeral 1."),
        (">= 5 sirve.", "mayor o igual 5 sirve."),
        ("Usa Ctrl + P o `!=`.", "Usa control + P o distinto de."),
        ("Escribe /gastos y llama a `f(x)`.", "Escribe /gastos y llama a."),
    ],
)
def test_rutas_y_simbolos(answer, expected):
    assert to_speakable(answer) == expected
