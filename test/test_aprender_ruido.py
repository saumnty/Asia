"""Aprender: no guarda hechos de parientes del sujeto y descarta el orden invertido («antes» / «después»).
Textos simulados, sin red ni modelo real."""
import json

import pytest

from core.aprendizaje import verificacion as v
from core.web.descarga import Pagina

CONSULTA = "en qué año nació Charles Hermite"
CITA_PADRE = "Su padre Hermite Herbert nació en 1790 y trabajó como comerciante en Dieuze durante muchos años"
CITA_H = "Charles Hermite nació en 1822 en Dieuze, Lorena, y fue un matemático francés de gran influencia"


def pagina(texto, titulo="Charles Hermite - Wikipedia"):
    return Pagina("https://es.wikipedia.org/wiki/Charles_Hermite", "es.wikipedia.org", titulo, texto, "", "x")


@pytest.mark.parametrize("afirmacion", [
    "Su padre nació en 1790.", "su madre se llamaba Marie", "El padre de Hermite nació en 1790.",
    "Sus hermanos nacieron en 1820.", "La esposa de Hermite era Louise.",
])
def test_un_hecho_de_un_pariente_es_ruido(afirmacion):
    assert v.habla_de_pariente(afirmacion, CONSULTA)


@pytest.mark.parametrize("afirmacion", [
    "Charles Hermite nació en 1822.", "Hermite, hijo de un comerciante, nació en 1822.", "Nació en 1822 en Dieuze.",
    "El matemático Hermite nació en 1822.",
])
def test_un_hecho_del_sujeto_no_es_de_un_pariente(afirmacion):
    assert not v.habla_de_pariente(afirmacion, CONSULTA)


def test_si_la_consulta_pregunta_por_parientes_se_conservan():
    assert not v.habla_de_pariente("Su padre nació en 1790.", "en qué año nació el padre de Charles Hermite")


def test_el_extractor_descarta_al_pariente_y_conserva_al_sujeto():
    texto = f"{CITA_PADRE}. {CITA_H}."

    def modelo(prompt):
        return json.dumps([{"afirmacion": "Su padre nació en 1790.", "cita": CITA_PADRE},
                           {"afirmacion": "Charles Hermite nació en 1822.", "cita": CITA_H}])

    diagnostico = []
    hechos = v.extraer(pagina(texto), CONSULTA, modelo, diagnostico=diagnostico)

    assert [h.texto for h in hechos] == ["Charles Hermite nació en 1822."]
    assert diagnostico[0]["descartadas"] == {"pariente": 1}


@pytest.mark.parametrize("afirmacion, cita", [
    ("Hermite publicó su tesis antes de demostrar que e es trascendente.",
     "Hermite demostró que e es trascendente antes de publicar su tesis en París"),
    ("La reforma de Poincaré fue antes de la guerra mundial.",
     "La guerra mundial estalló antes de la reforma de Poincaré según el texto"),
    ("La tesis se publicó después de la demostración.",
     "La demostración llegó después de la tesis, según el texto"),
    ("Alpha stage came before beta stage.", "Beta stage came before alpha stage in the sequence"),
])
def test_el_orden_invertido_se_detecta(afirmacion, cita):
    assert v.orden_invertido(afirmacion, cita)


@pytest.mark.parametrize("afirmacion, cita", [
    ("Hermite demostró que e es trascendente antes de publicar su tesis.",
     "Hermite demostró que e es trascendente antes de publicar su tesis en París"),
    ("La tesis se publicó después de la demostración.",
     "Hermite demostró que e es trascendente antes de publicar su tesis en París"),
    ("Hermite nació en 1822.", "Charles Hermite nació en 1822 en Dieuze"),
    ("Hermite publicó su tesis.", "Hermite demostró antes de publicar su tesis"),
])
def test_el_mismo_orden_o_sin_conectores_no_se_descarta(afirmacion, cita):
    assert not v.orden_invertido(afirmacion, cita)


def test_el_extractor_descarta_la_afirmacion_con_el_orden_invertido():
    cita = "Hermite demostró que e es trascendente antes de publicar su tesis doctoral en Paris"
    texto = f"{cita}. Fue profesor de Hermite en Paris durante años."

    def modelo(prompt):
        return json.dumps([{"afirmacion": "Hermite publicó su tesis doctoral antes de demostrar que e es trascendente.",
                            "cita": cita},
                           {"afirmacion": "Hermite demostró que e es trascendente antes de publicar su tesis doctoral.",
                            "cita": cita}])

    diagnostico = []
    hechos = v.extraer(pagina(texto), "qué demostró Hermite", modelo, diagnostico=diagnostico)

    assert [h.texto for h in hechos] == ["Hermite demostró que e es trascendente antes de publicar su tesis doctoral."]
    assert diagnostico[0]["descartadas"] == {"orden_invertido": 1}


def test_la_familia_de_protocolos_no_es_un_pariente():
    assert not v.habla_de_pariente("La familia de protocolos TCP/IP se definió en 1983.", "cuándo se definió TCP/IP")
