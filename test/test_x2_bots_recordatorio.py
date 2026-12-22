"""Lote 21-dic · grupo 4: el contexto (una sola persona, nada de «usuarios») va reforzado en cada prompt de cada bot y en el cierre."""
from types import SimpleNamespace

from core.x2 import bots_reunion as br


def test_cada_bot_ve_el_recordatorio_en_el_sistema_y_al_final_del_turno():
    for bot in br.ejemplos():
        m = br._mensajes(bot, "tema", [("otro", "algo dicho antes")], 2, 2)
        assert br.RECORDATORIO in m[0]["content"]
        usuario = m[1]["content"]
        assert br.RECORDATORIO in usuario and usuario.rstrip().endswith("Ahora te toca a ti.")
        assert usuario.index(br.RECORDATORIO) > usuario.index("Tema:")


def test_el_recordatorio_prohibe_usuarios_y_la_persona_que_utiliza_asia():
    for frase in ("UNA sola persona", "los usuarios", "la persona que utiliza Asia", "clientes", "Windows"):
        assert frase in br.RECORDATORIO


def test_el_cierre_tambien_lo_lleva_y_un_bot_propio_igual():
    visto = []
    br.cerrar(SimpleNamespace(completar=lambda m, **k: visto.append(m) or SimpleNamespace(texto="Acuerdos: x.")), "t", [("a", "algo")])
    assert br.RECORDATORIO in visto[0][0]["content"]
    propio = br.ejemplos()[0].__class__(**{**br.ejemplos()[0].__dict__, "nombre": "mio", "instrucciones": "Habla de cocina."})
    assert br.RECORDATORIO in br._mensajes(propio, "t", [])[0]["content"]
