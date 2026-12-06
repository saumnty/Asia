"""Aprender: los hechos de la página del tema consultado se prefieren sobre los de parientes u otras páginas.
Textos simulados, sin red ni modelo real."""
import json

from core.aprendizaje import verificacion as v
from core.web.descarga import Pagina

CONSULTA = "en qué año nació Charles Hermite"
HERMITE = Pagina("https://es.wikipedia.org/wiki/Charles_Hermite", "es.wikipedia.org", "Charles Hermite - Wikipedia",
                 "Charles Hermite (Dieuze, 24 de diciembre de 1822-París, 14 de enero de 1901) fue un matemático francés.",
                 "", "x")
POINCARE = Pagina("https://es.wikipedia.org/wiki/Henri_Poincar%C3%A9", "es.wikipedia.org", "Henri Poincaré - Wikipedia",
                  "Henri Poincaré fue alumno de Charles Hermite en la Escuela Politécnica y nació en 1854 en Nancy.",
                  "", "x")
CITA_H = "Charles Hermite (Dieuze, 24 de diciembre de 1822-París, 14 de enero de 1901)"
CITA_P = "Henri Poincaré fue alumno de Charles Hermite en la Escuela Politécnica y nació en 1854 en Nancy"


def modelo(prompt):
    if "Poincaré" in prompt:
        return json.dumps([{"afirmacion": "Poincaré nació en 1854 en Nancy, alumno de Hermite.", "cita": CITA_P}])
    return json.dumps([{"afirmacion": "Charles Hermite nació en 1822.", "cita": CITA_H}])


def textos(hechos):
    return [h.afirmacion for h in hechos]


def test_con_la_pagina_del_sujeto_los_hechos_de_otra_persona_no_entran():
    hechos = v.verificar([HERMITE, POINCARE], CONSULTA, modelo)

    assert textos(hechos) == ["Charles Hermite nació en 1822."]


def test_el_orden_de_las_paginas_no_importa():
    assert textos(v.verificar([POINCARE, HERMITE], CONSULTA, modelo)) == ["Charles Hermite nació en 1822."]


def test_sin_la_pagina_del_sujeto_no_cambia_nada():
    hechos = v.verificar([POINCARE], CONSULTA, modelo)

    assert textos(hechos) == ["Poincaré nació en 1854 en Nancy, alumno de Hermite."]     # límite conocido: ver la nota


def test_otra_pagina_que_corrobora_a_la_del_sujeto_sigue_sumando():
    britannica = Pagina("https://www.britannica.com/biography/Charles-Hermite", "www.britannica.com",
                        "Charles Hermite | Britannica",
                        "Biografía de un algebrista y analista del siglo XIX, profesor en la Sorbona y en la Escuela "
                        "Politécnica, conocido por sus polinomios, por demostrar que e es trascendente y por sus "
                        "matrices. " + CITA_H + " dejó discípulos como Stieltjes y Picard en toda Europa.",
                        "", "y")
    hechos = v.verificar([HERMITE, britannica, POINCARE], CONSULTA, modelo)

    assert textos(hechos) == ["Charles Hermite nació en 1822."] and hechos[0].fuentes == 2


def test_sin_nombre_propio_en_la_consulta_no_se_prefiere_nada():
    hechos = v.verificar([HERMITE, POINCARE], "en qué año nació", modelo)

    assert len(hechos) == 2 and v.preferir_pagina_del_sujeto([[1], [2]], "en qué año nació") == [[1], [2]]


def test_es_del_sujeto_mira_titulo_y_url():
    sujeto = v.entidades(CONSULTA)

    assert v.es_del_sujeto(v.Afirmacion("x", "y", HERMITE.url, HERMITE.dominio, HERMITE.titulo), sujeto)
    assert v.es_del_sujeto(v.Afirmacion("x", "y", "https://a.org/Charles_Hermite", "a.org"), sujeto)
    assert not v.es_del_sujeto(v.Afirmacion("x", "y", POINCARE.url, POINCARE.dominio, POINCARE.titulo), sujeto)
