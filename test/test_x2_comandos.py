"""2.x: /reunion y /auditar desde Brain. Ventanas simuladas; sin red ni modelos."""
from types import SimpleNamespace

import pytest

from core.permissions import PermissionEngine
from core.x2 import cableado
from core.x2.pantalla_compartida import Ventana

ON = {"asia_2_x": True}


def si(p, d):
    return "sí", "texto"


def cerebro(tmp_path, ask=si, settings=ON, ventanas=(), silencio=False):
    engine = PermissionEngine(folders=[tmp_path])
    return SimpleNamespace(settings=settings, lector_ventanas=lambda: list(ventanas), silent=lambda: silencio,
                           sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                           correr_con_permisos=lambda nombre, fn: fn(ask))


ZOOM = [Ventana("Zoom.exe", "Zoom Meeting"), Ventana("code.exe", "mi diario secreto")]


def test_reunion_propone_y_no_activa(tmp_path):
    brain = cerebro(tmp_path, ventanas=ZOOM)
    respuesta = cableado.comando(brain, "/reunion")
    assert "Zoom" in respuesta and "/silencio" in respuesta and "diario" not in respuesta
    assert brain.settings == ON


def test_reunion_sin_si_no_mira(tmp_path):
    def lector():
        raise AssertionError("no debía mirar")

    brain = cerebro(tmp_path, ask=lambda p, d: None)
    brain.lector_ventanas = lector
    assert "Zoom" not in cableado.comando(brain, "/reunion")


def test_sin_reunion_o_ya_en_silencio(tmp_path):
    assert cableado.comando(cerebro(tmp_path), "/reunion") == cableado.SIN_REUNION
    assert "ya está activo" in cableado.comando(cerebro(tmp_path, ventanas=ZOOM, silencio=True), "/reunion")


@pytest.mark.parametrize("settings, texto", [({}, "/reunion"), (ON, "reunion"), (ON, "/reuniones")])
def test_lo_demas_no_es_suyo(tmp_path, settings, texto):
    assert cableado.comando(cerebro(tmp_path, settings=settings), texto) is None


def test_desde_brain_pregunta_y_el_si_del_turno_siguiente_mira():
    from test_ayuda_2x import brain

    b = brain(asia_2_x=True)
    b.permisos_interactivos = True
    b.lector_ventanas = lambda: list(ZOOM)

    pregunta = b.process("/reunion")
    assert "Zoom" not in pregunta                       # primero pide tu sí
    respuesta = b.process("sí")
    assert "Zoom" in respuesta and "/silencio" in respuesta


def test_desde_brain_sin_flag_es_desconocido():
    from test_ayuda_2x import brain

    assert brain(asia_2_x=False).process("/reunion").startswith("No conozco el comando /reunion")
