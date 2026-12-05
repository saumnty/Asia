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
