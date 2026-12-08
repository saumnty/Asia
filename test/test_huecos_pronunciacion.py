"""core/voice/pronunciation.py: cada reemplazo por separado, sin audio."""
import json

from core.voice import pronunciation as p


def test_abreviaturas_tambien_con_mayuscula_y_el_punto_final_se_conserva():
    entradas = {"núm.": "número"}

    assert p.expand_abbreviations("Núm. 3 y el núm. 4", entradas) == "número 3 y el número 4"
    assert p.expand_abbreviations("dime el núm.", entradas) == "dime el número."
    assert p.expand_abbreviations("núm.", {}) == "núm."


def test_palabras_completas_las_mayusculas_exigen_mayusculas():
    entradas = {"GB": "gigas", "wifi": "güifi"}

    assert p.replace_words("16GB de WiFi", entradas) == "16 gigas de güifi"
    assert p.replace_words("gb y GBA", entradas) == "gb y GBA"
    assert p.replace_words("nada", {}) == "nada"


def test_expresiones_enteras_pero_no_dentro_de_una_ruta():
    entradas = {"km/h": "kilómetros por hora"}

    assert p.replace_expressions("a 80km/h", entradas) == "a 80 kilómetros por hora"
    assert p.replace_expressions("src/km/h", entradas) == "src/km/h"
    assert p.replace_expressions("km/h/x", entradas) == "km/h/x"


def test_la_tilde_curva_solo_es_aproximadamente_ante_un_numero():
    entradas = {"~": "aproximadamente"}

    assert p.replace_symbols("~50", entradas).split() == ["aproximadamente", "50"]
    assert p.replace_symbols("~/notas y ~~no~~", entradas) == "~/notas y ~~no~~"


def test_el_punto_de_una_abreviatura_no_termina_la_frase(tmp_path):
    diccionario = tmp_path / "pronunciacion.json"
    diccionario.write_text(json.dumps({"abreviaturas": {"núm.": "número"}}), encoding="utf-8")

    assert p.ends_in_abbreviation("ver el núm.", diccionario)
    assert not p.ends_in_abbreviation("ver el piso.", diccionario)
