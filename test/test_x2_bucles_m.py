"""2.x: guardia de bucles de /m (core/maraton/bucles.py), con chat simulado y todo en tmp_path."""
import pytest

from core.maraton.agente import FALLIDO, HECHO
from core.maraton.bucles import GuardiaBucles
from test_agente_m import TEST_MAL, TEST_OK, Chat, bloque, entorno  # noqa: F401

ON = {"asia_2_x": True}


def mal(n):
    return bloque("test_x.py", TEST_MAL + f"# {n}\n")


def test_la_guardia_corta_la_repeticion_y_la_alternancia():
    g = GuardiaBucles()
    assert g.registrar("escribir", "a") == ""
    assert "repite" in g.registrar("escribir", "a")
    g = GuardiaBucles()
    salidas = [g.registrar("escribir", x) for x in "abab"]
    assert salidas[:3] == ["", "", ""] and "alterna" in salidas[3]


def test_otra_herramienta_o_otros_argumentos_no_cuentan_como_bucle():
    g = GuardiaBucles()
    assert [g.registrar("escribir", 1), g.registrar("verificar", 1), g.registrar("escribir", 2),
            g.registrar("verificar", 2), g.registrar("escribir", 3)] == [""] * 5


def test_m_corta_si_repite_la_misma_edicion_sin_gastar_las_reparaciones(entorno):  # noqa: F811
    chat = Chat(pasos=[mal(1)])                                   # la última respuesta se repite
    resultado = entorno.agente(chat, settings=ON, reparaciones=5).correr("x")
    paso = resultado.plan.pasos[0]
    assert paso.estado == FALLIDO and paso.intentos == 2 and "bucle" in paso.nota
    assert not (entorno.carpeta / "test_x.py").exists()           # lo fallido se revierte


def test_m_corta_si_alterna_entre_dos_ediciones(entorno):  # noqa: F811
    chat = Chat(pasos=[mal(1), mal(2), mal(1), mal(2)])
    resultado = entorno.agente(chat, settings=ON, reparaciones=8).correr("x")
    paso = resultado.plan.pasos[0]
    assert paso.estado == FALLIDO and paso.intentos == 4 and "alterna" in paso.nota


def test_m_con_ediciones_distintas_sigue_y_termina(entorno):  # noqa: F811
    chat = Chat(pasos=[mal(1), mal(2), bloque("test_x.py", TEST_OK)])
    resultado = entorno.agente(chat, settings=ON, reparaciones=5).correr("x")
    assert resultado.plan.pasos[0].estado == HECHO


def test_sin_asia_2_x_todo_sigue_como_antes(entorno):  # noqa: F811
    chat = Chat(pasos=[mal(1)])
    resultado = entorno.agente(chat, settings={}, reparaciones=2).correr("x")
    paso = resultado.plan.pasos[0]
    assert paso.estado == FALLIDO and paso.intentos == 3 and "bucle" not in paso.nota


def test_una_reparacion_identica_corta_pero_deja_dividir_el_paso(entorno):  # noqa: F811
    chat = Chat(pasos=[mal(1)], dividir="1. mitad uno\n2. mitad dos")
    resultado = entorno.agente(chat, settings=ON, reparaciones=5).correr("x")
    assert [p.texto for p in resultado.plan.pasos][:2] == ["mitad uno", "mitad dos"]        # se dividió, no se rindió
    assert resultado.plan.pasos[0].intentos == 2 and "bucle" in resultado.plan.pasos[0].nota


def test_un_espacio_de_mas_no_burla_la_guardia(entorno):  # noqa: F811
    chat = Chat(pasos=[mal(1), mal(1).replace("# 1\n", "# 1   \n")])
    resultado = entorno.agente(chat, settings=ON, reparaciones=5).correr("x")
    assert resultado.plan.pasos[0].intentos == 2
