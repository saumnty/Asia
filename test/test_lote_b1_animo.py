"""Lote b1 · punto 5: «/animo borrar» pide confirmación (no se puede deshacer) y «animo soy cansado» sin barra explica cómo escribirlo."""
from types import SimpleNamespace

import pytest

from core.permissions import PermissionEngine
from core.x2 import animo, cableado

ON = {"asia_2_x": True, "animo_registro": True}


@pytest.fixture
def cosas(tmp_path):
    registro = animo.Registro(tmp_path / "animo.jsonl")
    brain = SimpleNamespace(settings=ON, registro_animo=registro)
    engine = PermissionEngine(folders=[tmp_path])
    assert animo.comando_animo(brain, "soy cansado", engine, None) == "Anotado."
    return brain, registro, engine


def test_borrar_todo_pregunta_y_sin_si_no_borra(cosas):
    brain, registro, engine = cosas
    preguntas = []

    def no(p, d):
        preguntas.append(p)
        return "no", "texto"

    assert animo.comando_animo(brain, "borrar todo", engine, no).startswith("No") and registro.ver()
    assert preguntas == ["¿Borro todo tu registro de ánimo? No se puede deshacer: no guardo copias."]
    assert animo.comando_animo(brain, "borrar todo", engine, None).startswith("No") and registro.ver()


def test_borrar_con_si_borra(cosas):
    brain, registro, engine = cosas
    assert animo.comando_animo(brain, "borrar todo", engine, lambda p, d: ("sí", "texto")) == "Borradas: 1." and not registro.ver()


def test_borrar_un_mes_tambien_pregunta_y_dice_cual(cosas):
    brain, registro, engine = cosas
    preguntas = []
    animo.comando_animo(brain, "borrar 2026-12", engine, lambda p, d: preguntas.append(p) or ("no", "texto"))
    assert preguntas and "2026-12" in preguntas[0] and registro.ver()


def test_animo_sin_barra_explica_y_no_hace_nada(cosas):
    brain, registro, _ = cosas

    for texto in ("animo soy cansado", "Ánimo borrar todo", "animo on"):
        respuesta = cableado.comando(brain, texto)
        assert respuesta and "con la barra" in respuesta and "/animo" in respuesta

    assert registro.ver()                                        # «borrar todo» sin barra no borró nada
    assert cableado.comando(brain, "ánimo, que tú puedes") is None and cableado.comando(brain, "animo") is None
    assert cableado.comando(SimpleNamespace(settings={}), "animo soy cansado") is None          # sin asia_2_x, nada
