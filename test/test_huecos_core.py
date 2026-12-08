"""Módulos de core/ que ninguna prueba importaba directamente. Sin red ni modelos; archivos en tmp_path."""
import json
from types import SimpleNamespace

import pytest

from core import confirm
from core.actions import review, timing
from core.maraton import mediciones
from core.permissions import EJECUTAR, LEER, PermissionEngine, Request
from core.permissions.engine import AGENT_CODE_MARK
from core.voice import paths_speech as habla
from core.x2 import comun

EXTENSIONES = {"py": "pai", "json": "yeison"}


@pytest.mark.parametrize("texto, esperado", [
    ("sí", True), ("Sí.", True), ("no", False), ("No, gracias.", False), ("n", False), ("déjalo", False),
    ("¿qué hora es?", None), ("no sé qué hacer", None), ("", None), (None, None),
])
def test_confirmation(texto, esperado):
    assert confirm.confirmation(texto) is esperado


def test_confirmation_con_frases_propias_de_la_pregunta():
    assert confirm.confirmation("bórralo") is None
    assert confirm.confirmation("bórralo", yes={"borralo"}) is True


@pytest.mark.parametrize("texto, esperado", [
    ("muestra tiempos", "on"), ("Muestra los tiempos.", "on"), ("oculta tiempos", "off"),
    ("muestra tiempos de la reunión", None), ("tiempos", None),
])
def test_timing_command_solo_la_frase_exacta(texto, esperado):
    assert timing.timing_command(texto) == esperado


def test_los_tiempos_son_de_sesion(monkeypatch):
    puestos = []
    monkeypatch.setattr(timing, "set_session", lambda **valores: puestos.append(valores))
    acciones = timing.TimingActions()

    assert "activados" in acciones.handle_timing_command("on")
    assert acciones.handle_timing_command("off") == "Tiempos ocultos."
    assert puestos == [{timing.SETTING: True}, {timing.SETTING: None}]


@pytest.mark.parametrize("texto, parametros, defecto, esperado", [
    ("revisa el proyecto sin síntesis", {"synthesis": True}, True, False),      # la frase manda
    ("revisa el proyecto", {"synthesis": "false"}, True, False),
    ("revisa el proyecto", {"synthesis": "sí"}, False, True),
    ("revisa el proyecto", {"synthesis": "  "}, False, False),                  # texto vacío: el default
    ("revisa el proyecto", {}, True, True),
])
def test_wants_synthesis(texto, parametros, defecto, esperado):
    assert review.wants_synthesis(texto, parametros, defecto) is esperado


def test_contar_preguntas_cuenta_solo_las_de_ejecutar_codigo():
    ask, contador = mediciones.contar_preguntas(lambda pregunta, detalle="": ("sí", "texto"))

    assert ask("¿Escribo? ") == ("sí", "texto")
    ask(f"¿Ejecuto pytest? {AGENT_CODE_MARK}")
    assert contador == {"pytest": 1}
    assert mediciones.contar_preguntas(None) == (None, {"pytest": 0})


def test_guardar_mediciones_en_la_ruta_dada(tmp_path):
    ruta = mediciones.guardar("check_m", {"exito": True}, tmp_path / "sub" / "r.json")
    datos = json.loads(ruta.read_text(encoding="utf-8"))

    assert datos["exito"] is True and datos["fecha"]


@pytest.mark.parametrize("texto, dicho", [
    ("3/4", "3 cuartos"), ("1/2", "un medio"), ("7/3", "7 sobre 3"), ("04/12/2026", "04 del 12 del 2026"),
])
def test_las_fracciones_y_fechas_no_son_rutas(texto, dicho):
    assert habla.speak_numbers(texto) == dicho


def test_rutas_dichas():
    assert habla.speak_paths("abre config/settings.json", EXTENSIONES) == "abre config barra settings punto yeison"
    assert habla.speak_paths("el archivo C:\\a\\b\\tts.py.", EXTENSIONES) == "el archivo tts punto pai."
    assert habla.speak_paths("mira launcher.py", EXTENSIONES) == "mira launcher punto pai"
    assert habla.is_readable_code("core/brain.py", EXTENSIONES)
    assert not habla.is_readable_code("x = 1", EXTENSIONES)


# --- la puerta de 2.x: flag, modo local y motor, en ese orden ------------------

def peticion():
    return Request("laboratorio", "ejecutar", "algo", nivel=EJECUTAR, origen="laboratorio")


def test_la_puerta_sin_flag_ni_pregunta(tmp_path):
    def ask(pregunta, detalle):
        raise AssertionError("no debía preguntar")

    paso = comun.puerta({}, PermissionEngine(folders=[tmp_path]), peticion(), ask)

    assert not paso and paso.motivo == comun.FLAG_APAGADO


def test_la_puerta_en_modo_local_corta_la_red_sin_preguntar(tmp_path):
    engine = SimpleNamespace(mode="local", authorize=lambda *a: pytest.fail("no debía llegar al motor"))
    paso = comun.puerta({"asia_2_x": True}, engine, peticion(), None, red=True)

    assert not paso and paso.motivo == comun.MODO_LOCAL


def test_la_puerta_sin_nadie_que_conteste_niega_lo_que_pregunta(tmp_path):
    engine = PermissionEngine(folders=[tmp_path])

    assert not comun.puerta({"asia_2_x": True}, engine, peticion(), None)
    assert comun.puerta({"asia_2_x": True}, engine, peticion(), lambda p, d: ("sí", "texto"))
    libre = Request("archivo", "leer", str(tmp_path / "a.txt"), nivel=LEER)
    assert comun.puerta({"asia_2_x": True}, engine, libre, None)
