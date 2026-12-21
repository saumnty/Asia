"""Lote 21-dic · grupo 2: el crítico debe nombrar un riesgo concreto; si insiste con «no hay problemas», se marca «crítico sin aporte»."""
from types import SimpleNamespace

from core.x2 import bots_reunion as br

ON = {"asia_2_x": True}


class Modelo:
    def __init__(self, respuestas):
        self.respuestas, self.recibidos = list(respuestas), []

    def completar(self, mensajes, **kw):
        self.recibidos.append(mensajes)
        return SimpleNamespace(texto=self.respuestas.pop(0) if self.respuestas else "Otra cosa distinta sobre el tema, con detalle.")


def test_detecta_el_no_hay_problemas_sin_confundir_un_riesgo_real():
    for malo in ("No encuentro problemas.", "No encuentro ningún problema en lo dicho.", "no hay fallos, todo bien", "No veo riesgos."):
        assert br.sin_riesgo(malo), malo
    assert not br.sin_riesgo("El riesgo es que el caché quede viejo: bórralo y compruébalo. No hay problemas de memoria.")
    assert not br.sin_riesgo("")


def test_si_dice_no_hay_problemas_se_le_pide_otra_vez_un_riesgo_concreto():
    modelo = Modelo(["Dato del investigador.", "No encuentro problemas.", "El riesgo: el archivo se puede corromper; compruébalo con un hash.", "Cierre."])
    dichos = br.reunion(SimpleNamespace(), modelo, br.ejemplos(), "tema", 1, lambda p, d: ("sí", "texto"), lambda l: None)
    assert "al menos UN riesgo concreto" in modelo.recibidos[2][1]["content"]
    assert dichos[1] == ("critico", "El riesgo: el archivo se puede corromper; compruébalo con un hash.")


def test_si_insiste_se_marca_critico_sin_aporte_en_la_linea_y_en_el_cierre():
    modelo = Modelo(["Dato.", "No encuentro problemas.", "No encuentro problemas.", "Cierre."])
    lineas = []
    br.reunion(SimpleNamespace(), modelo, br.ejemplos(), "tema", 1, lambda p, d: ("sí", "texto"), lineas.append)
    assert any("crítico sin aporte" in l and l.startswith("[critico") for l in lineas)
    assert any(l.startswith("⚠ Crítico sin aporte: critico (ronda 1)") for l in lineas)


def test_un_bot_que_no_es_critico_no_se_toca():
    modelo = Modelo(["No encuentro problemas.", "Otra.", "Cierre."])
    lineas = []
    br.reunion(SimpleNamespace(), modelo, [br.ejemplos()[0], br.ejemplos()[0].__class__(**{**br.ejemplos()[0].__dict__, "nombre": "otro"})],
               "tema", 1, lambda p, d: ("sí", "texto"), lineas.append)
    assert not any("sin aporte" in l for l in lineas) and len(modelo.recibidos) == 3


def test_formas_en_pasado_si_y_un_riesgo_largo_con_no_veo_problemas_no():
    assert br.sin_riesgo("No encontré problemas.") and br.sin_riesgo("No he encontrado fallos.")
    assert not br.sin_riesgo("No veo problemas graves, pero el riesgo real es que el respaldo no se pruebe nunca: " + "restaura uno cada mes. " * 10)
