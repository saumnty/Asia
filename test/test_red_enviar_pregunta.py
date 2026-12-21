"""Lote 21-dic (red sin sí) · engine.py:989: un «enviar» sin importe, con etiquetas solo de usuario o públicas, ya no sale sin preguntar
(salvo en el modo abierto, que eliges tú)."""
import pytest

from core.permissions.engine import PermissionEngine
from core.permissions.rules import LIBRE, PREGUNTAR, Request

ETIQUETAS = [frozenset({"usuario"}), frozenset({"publica"}), frozenset({"usuario", "publica"}), frozenset()]


@pytest.mark.parametrize("etiquetas", ETIQUETAS)
@pytest.mark.parametrize("herramienta,objetivo", [("proveedor", "gemini"), ("proveedor", "openrouter"), ("web", "ejemplo.org")])
def test_enviar_sin_importe_pregunta_en_modo_normal(tmp_path, etiquetas, herramienta, objetivo):
    motor = PermissionEngine(folders=[tmp_path])
    assert motor.check(Request(herramienta, "enviar", objetivo, etiquetas=etiquetas)).efecto == PREGUNTAR


@pytest.mark.parametrize("respuesta,sale", [("no", False), ("sí", True)])
def test_authorize_solo_deja_salir_con_tu_si(tmp_path, respuesta, sale):
    vistas = []
    motor = PermissionEngine(folders=[tmp_path])
    r = motor.authorize(Request("proveedor", "enviar", "gemini", etiquetas=frozenset({"usuario"})), lambda p, d: vistas.append(p) or (respuesta, "texto"))
    assert bool(r.permitido) is sale and len(vistas) == 1


def test_el_modo_abierto_lo_elegiste_tu_y_no_pregunta_lo_tuyo_pero_si_lo_local(tmp_path):
    motor = PermissionEngine(folders=[tmp_path], mode="abierto")
    assert motor.check(Request("proveedor", "enviar", "gemini", etiquetas=frozenset({"usuario"}))).efecto == LIBRE
    assert motor.check(Request("proveedor", "enviar", "gemini", etiquetas=frozenset({"usuario", "memoria"}))).efecto == PREGUNTAR


def test_en_modo_local_no_sale_nada_de_red(tmp_path):
    motor = PermissionEngine(folders=[tmp_path], mode="local")
    assert motor.check(Request("proveedor", "enviar", "gemini", etiquetas=frozenset({"usuario"}))).efecto != LIBRE


def test_un_siempre_o_en_esta_sesion_no_deja_libre_wikipedia_sesion(tmp_path):
    from core.permissions.rules import Request as R
    motor = PermissionEngine(folders=[tmp_path])
    pedido = R("web", "wikipedia-sesion", "wikipedia.org", nivel="red", etiquetas=frozenset({"publica"}), origen="asia", pregunta="¿Dejo?")
    for respuesta in ("sí, siempre", "sí, en esta sesión"):
        assert motor.authorize(pedido, lambda p, d, r=respuesta: (r, "texto")).permitido
        vistas = []
        motor.authorize(pedido, lambda p, d: vistas.append(p) or ("no", "texto"))
        assert len(vistas) == 1                                     # sigue preguntando cada vez que se teclea el comando
