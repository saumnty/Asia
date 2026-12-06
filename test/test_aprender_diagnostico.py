"""Diagnóstico del filtro de cita: dónde se pierden los hechos. Textos simulados, sin red ni modelo real."""
import json

from core.aprendizaje import verificacion as v
from core.web.descarga import Pagina

CURIE_URL = "https://es.wikipedia.org/wiki/Marie_Curie"
CURIE_TEXTO = ("Marie Salomea Skłodowska,[nota 1]​ conocida como Marie Curie (Varsovia, 7 de noviembre de "
               "1867-Passy, 4 de julio de 1934), fue una física y química polaca. Estudió en la Universidad de París.")
CONSULTA = "en qué año nació Marie Curie"


def pagina(url, texto):
    return Pagina(url, "es.wikipedia.org", "Wikipedia", texto, "", "x")


def modelo_de(*propuestas):
    return lambda prompt: json.dumps([{"afirmacion": a, "cita": c} for a, c in propuestas], ensure_ascii=False)


def test_caso_curie_se_conserva_el_hecho_cierto_aunque_la_cita_no_diga_nacio():
    modelo = modelo_de(
        ("Marie Curie nació en 1867.",
         "Marie Salomea Skłodowska, conocida como Marie Curie (Varsovia, 7 de noviembre de 1867-Passy, 4 de julio de 1934)"))
    diagnostico = []

    hechos = v.verificar([pagina(CURIE_URL, CURIE_TEXTO)], CONSULTA, modelo, diagnostico=diagnostico)

    assert [h.afirmacion for h in hechos] == ["Marie Curie nació en 1867."]
    assert diagnostico[0]["propuestas"] == 1 and diagnostico[0]["quedan"] == 1 and not diagnostico[0]["descartadas"]


def test_caso_curie_las_afirmaciones_sin_respaldo_siguen_cayendo_y_se_cuentan():
    cita = "Marie Salomea Skłodowska, conocida como Marie Curie (Varsovia, 7 de noviembre de 1867-Passy, 4 de julio de 1934)"
    modelo = modelo_de(
        ("Marie Curie nació en 1867.", cita),
        ("Marie Curie estudió en la Sorbona.", cita),                       # «Sorbona» no está en la cita
        ("Marie Curie nació en 1870.", cita),                               # el número no está en la cita
        ("Marie Curie nació en Varsovia.", "Esta frase no existe en la página"))
    diagnostico = []

    hechos = v.verificar([pagina(CURIE_URL, CURIE_TEXTO)], CONSULTA, modelo, diagnostico=diagnostico)

    assert [h.afirmacion for h in hechos] == ["Marie Curie nació en 1867."]
    assert diagnostico[0]["propuestas"] == 4
    assert diagnostico[0]["descartadas"] == {"cita_no_respalda": 1, "numero_fuera_de_la_cita": 1,
                                             "cita_no_esta_en_la_pagina": 1}


def test_las_marcas_de_nota_de_la_pagina_no_impiden_encontrar_la_cita():
    assert v.cita_en("Marie Salomea Skłodowska, conocida como Marie Curie", CURIE_TEXTO)
    assert not v.cita_en("Marie Salomea Skłodowska, conocida como Pierre Curie", CURIE_TEXTO)


def test_cita_respalda_con_consulta():
    cita = "Marie Salomea Skłodowska, conocida como Marie Curie (Varsovia, 7 de noviembre de 1867)"

    assert v.cita_respalda("Marie Curie nació en 1867", cita, CONSULTA)
    assert not v.cita_respalda("Marie Curie nació en 1867", cita)                  # sin consulta, como antes (2/3)
    assert not v.cita_respalda("Marie Curie estudió en la Sorbona", cita, CONSULTA)
    # una afirmación hecha solo de palabras de la pregunta, sin nada de la cita, tampoco pasa
    assert not v.cita_respalda("Marie Curie nació en el año", "Supervisor doctoral: Pierre Becquerel", CONSULTA)


def test_el_diagnostico_distingue_modelo_vacio_modelo_que_falla_y_sin_formato():
    pag = pagina(CURIE_URL, CURIE_TEXTO)

    def rompe(prompt):
        raise RuntimeError("x")

    for modelo, esperado in ((lambda p: "[]", "vacío"), (rompe, "falló"), (lambda p: "no sé qué decir", "sin formato")):
        diagnostico = []
        assert v.extraer(pag, CONSULTA, modelo, diagnostico=diagnostico) == []
        assert diagnostico[0]["modelo"] == esperado and diagnostico[0]["propuestas"] == 0


def test_el_diagnostico_no_guarda_texto_de_la_pagina_ni_de_las_afirmaciones():
    diagnostico = []
    v.extraer(pagina(CURIE_URL, CURIE_TEXTO), CONSULTA, modelo_de(("Marie Curie nació en 1867.", "Marie Curie")),
              diagnostico=diagnostico)

    volcado = json.dumps(diagnostico, ensure_ascii=False)
    assert "Varsovia" not in volcado and "nació en 1867" not in volcado
