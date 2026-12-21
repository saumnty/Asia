"""Lote 21-dic (red sin sí) · alta 1 y 2: con la opción apagada por defecto, «¿quién es X?» y «… en wikipedia» preguntan antes de salir;
un «sí en esta sesión» vale para el resto de la sesión y un «no» no deja salir nada."""
from types import SimpleNamespace

import pytest

from config.settings_manager import SettingsManager
from core.actions.comandos_2_0 import Comandos2Actions
from core.permissions import puente
from core.permissions.engine import PermissionEngine
from core.provenance import USUARIO
from core.web.busqueda import BuscadorWeb, MotorWikipedia
from core.web.transporte import TransporteGrabado

ES = "https://es.wikipedia.org/w/api.php"
EN = "https://en.wikipedia.org/w/api.php"


class Preguntas:
    def __init__(self, respuesta):
        self.respuesta, self.hechas = respuesta, []

    def __call__(self, pregunta, detalle=""):
        self.hechas.append(pregunta)
        return self.respuesta, "texto"


def wiki():
    return {"query": {"search": [{"title": "Everest", "snippet": "montaña"}]}}


def buscar(motor, ask, t, texto="altura everest"):
    return BuscadorWeb(["wikipedia"], motor, None, t, ask=ask).buscar(texto, etiquetas={USUARIO})


def test_el_motor_por_defecto_pregunta_antes_de_consultar_wikipedia():
    motor = puente.motor(SettingsManager())
    ask, t = Preguntas("no"), TransporteGrabado({ES: wiki(), EN: wiki()})
    hecho = buscar(motor, ask, t)
    assert len(ask.hechas) >= 1 and t.llamadas == [] and not hecho.usados


@pytest.fixture(autouse=True)
def sin_sesion():
    puente.wikipedia_en_sesion(False)
    yield
    puente.wikipedia_en_sesion(False)


def comando(texto, respuesta, tmp_path):
    """/wikipedia con el motor real; ask contesta `respuesta`."""
    cerebro = SimpleNamespace(settings=SettingsManager())
    motor = PermissionEngine(folders=[tmp_path])
    ask = Preguntas(respuesta)
    return Comandos2Actions.run_wikipedia(cerebro, texto, motor, ask), ask


def test_wikipedia_sesion_pide_un_si_y_luego_no_vuelve_a_preguntar(tmp_path):
    texto, ask = comando("/wikipedia sesion", "sí", tmp_path)
    assert "Listo" in texto and len(ask.hechas) == 1 and ask.hechas[0] == "¿Dejo que Asia consulte Wikipedia (es y en) esta sesión sin volver a preguntar?"
    t = TransporteGrabado({ES: wiki(), EN: wiki()})
    sin_preguntar = Preguntas("no")
    assert buscar(puente.motor(SettingsManager()), sin_preguntar, t).usados == ["wikipedia"] and sin_preguntar.hechas == []   # el sí por sesión vale


def test_wikipedia_sesion_con_no_no_deja_nada_y_no_la_quita(tmp_path):
    texto, _ = comando("/wikipedia sesion", "no", tmp_path)
    assert texto.startswith("No:") and not puente.wikipedia_en_sesion()
    comando("/wikipedia sesion", "sí", tmp_path)
    assert puente.wikipedia_en_sesion()
    assert "preguntar cada vez" in comando("/wikipedia no", "sí", tmp_path)[0] and not puente.wikipedia_en_sesion()


def test_el_estado_dice_la_verdad_y_no_pregunta(tmp_path):
    texto, ask = comando("/wikipedia", "sí", tmp_path)
    assert "pregunta cada vez" in texto and ask.hechas == [] and not puente.wikipedia_en_sesion()


def test_sin_el_si_quien_es_y_wikipedia_dual_lo_dicen_y_no_salen():
    from core import quien_es, wikipedia_dual
    assert "no consulto sin tu sí" in quien_es.NOT_LOCAL and "/wikipedia sesion" in quien_es.NOT_LOCAL
    assert "falta tu sí" in wikipedia_dual.SIN_SI and "/wikipedia sesion" in wikipedia_dual.SIN_SI
    ask, t = Preguntas("no"), TransporteGrabado({ES: wiki(), EN: wiki()})
    buscado = wikipedia_dual.web_search(SimpleNamespace(settings=SettingsManager()), "altura everest", t)
    assert t.llamadas == [] and buscado.negados and not buscado.usados          # sin ask: se niega, nada sale
