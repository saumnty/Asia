"""Lote 21-dic · grupo 3: sin etiquetas <dato> en la salida y sin copiar a otro bot."""
from types import SimpleNamespace

from core.x2 import bots_reunion as br


class Modelo:
    def __init__(self, respuestas):
        self.respuestas, self.recibidos = list(respuestas), []

    def completar(self, mensajes, **kw):
        self.recibidos.append(mensajes)
        return SimpleNamespace(texto=self.respuestas.pop(0) if self.respuestas else "Algo propio y distinto sobre el asunto en cuestión.")


def correr(respuestas, rondas=2):
    modelo, lineas = Modelo(respuestas), []
    dichos = br.reunion(SimpleNamespace(), modelo, br.ejemplos(), "tema", rondas, lambda p, d: ("sí", "texto"), lineas.append)
    return modelo, lineas, dichos


def test_las_etiquetas_dato_no_salen_en_el_dialogo_ni_pasan_al_otro():
    modelo, lineas, dichos = correr(['<dato de="critico">Hay que probar el caché.</dato> Y medir.', "Riesgo: el disco se llena; compruébalo con df.", "Cierre."], 1)
    assert dichos[0][1] == "Hay que probar el caché. Y medir."
    for l in lineas:
        assert "dato de=" not in l and "‹dato" not in l and "</dato" not in l
    texto = modelo.recibidos[1][1]["content"]
    assert "Hay que probar el caché. Y medir." in texto and texto.count("<dato") == 1       # solo la marca del montaje


def test_tambien_se_quitan_las_ya_neutralizadas():
    assert br.sin_marcas('Dice ‹dato de="investigador"> que sí ‹/dato> y fin.') == "Dice que sí y fin."
    assert br.sin_marcas("Texto limpio.") == "Texto limpio."


def test_copiar_a_otro_bot_se_detecta_y_se_pide_otra_respuesta():
    original = "Hay que medir el tiempo de arranque antes de cambiar nada porque sin datos no se sabe qué mejora."
    modelo, lineas, dichos = correr([original, "Hay que medir el tiempo de arranque antes de cambiar nada, porque sin datos no se sabe qué mejora.",
                                     "Riesgo propio: el medidor altera el resultado; compáralo con un cronómetro externo.", "Cierre."], 1)
    assert "copiaba lo que dijo «investigador»" in modelo.recibidos[2][1]["content"]
    assert dichos[1] == ("critico", "Riesgo propio: el medidor altera el resultado; compáralo con un cronómetro externo.")


def test_si_insiste_en_copiar_calla():
    original = "Hay que medir el tiempo de arranque antes de cambiar nada porque sin datos no se sabe qué mejora."
    modelo, lineas, dichos = correr([original, original, original, "Cierre."], 1)
    assert [q for q, _ in dichos] == ["investigador"] and any("[critico]" in l and "calla" in l for l in lineas)


def test_copia_de_ignora_lo_propio_y_el_tema():
    bot = br.ejemplos()[0]
    previos = [("tema (tú)", "Hay que medir el arranque con calma y con datos reales"), (bot.nombre, "Hay que medir el arranque con calma y con datos reales")]
    assert br.copia_de("Hay que medir el arranque con calma y con datos reales", previos, bot) == ""
    assert br.copia_de("Hay que medir el arranque con calma y con datos reales", [("critico", previos[1][1])], bot) == "critico"
