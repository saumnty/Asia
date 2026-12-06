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


# ---------------------------------------------------------------- el sujeto tiene que ser el de la cita

PETROVIC_URL = "https://es.wikipedia.org/wiki/Mihailo_Petrovi%C4%87"
PETROVIC_TEXTO = ("Mihailo Petrović Alas defendió su tesis doctoral en 1894 en la Sorbona. Fue elegido miembro de la "
                  "Real Academia serbia en 1897. Era un matemático serbio. " + "Más datos de su vida. " * 5 +
                  "Supervisor doctoral\nCharles Hermite, Charles Émile Picard y Henri Poincaré")


LEJOS = PETROVIC_TEXTO          # contigua en la página: «Hermite» está al final, a 25+ palabras de «1894»


def test_caso_petrovic_una_frase_sobre_otro_no_respalda_al_sujeto():
    consulta = "en qué año nació Charles Hermite"
    modelo = modelo_de(
        ("Charles Hermite defendió su tesis doctoral en 1894.",
         "Mihailo Petrović Alas defendió su tesis doctoral en 1894 en la Sorbona"),
        ("Charles Hermite fue elegido miembro de la Real Academia serbia en 1897.",
         "Fue elegido miembro de la Real Academia serbia en 1897"),
        # el nombre del sujeto está en la cita (como supervisor), pero lejos de la cifra
        ("Charles Hermite defendió su tesis doctoral en 1894.", LEJOS))
    diagnostico = []

    hechos = v.verificar([pagina(PETROVIC_URL, PETROVIC_TEXTO)], consulta, modelo, diagnostico=diagnostico)

    assert hechos == []
    assert diagnostico[0]["propuestas"] == 3 and diagnostico[0]["quedan"] == 0


def test_caso_petrovic_el_nombre_del_sujeto_pegado_a_la_cifra_en_una_pagina_ajena_sigue_valiendo_si_lo_dice():
    # «Charles Hermite … 1822» dentro de la ficha de otro: el sujeto y la cifra están juntos en la cita
    texto = "Su maestro Charles Hermite nació en 1822 en Dieuze."
    hechos = v.verificar([pagina(PETROVIC_URL, texto)], "en qué año nació Charles Hermite",
                         modelo_de(("Charles Hermite nació en 1822.", "Su maestro Charles Hermite nació en 1822 en Dieuze")))

    assert [h.afirmacion for h in hechos] == ["Charles Hermite nació en 1822."]


def test_caso_unam_el_ano_de_fundacion_sale_si_la_cita_lo_trae():
    url = "https://es.wikipedia.org/wiki/Universidad_Nacional_Aut%C3%B3noma_de_M%C3%A9xico"
    texto = "La Universidad Nacional Autónoma de México (UNAM) fue fundada el 22 de septiembre de 1910."
    modelo = modelo_de(
        ("La UNAM se fundó en 1910.", "La Universidad Nacional Autónoma de México (UNAM) fue fundada el 22 de septiembre de 1910"),
        ("La UNAM se fundó en 1929.", "La Universidad Nacional Autónoma de México (UNAM) fue fundada el 22 de septiembre de 1910"))

    hechos = v.verificar([Pagina(url, "es.wikipedia.org", "Universidad Nacional Autónoma de México", texto, "", "x")],
                         "en qué año se fundó la UNAM", modelo)

    assert [h.afirmacion for h in hechos] == ["La UNAM se fundó en 1910."]


def test_el_sujeto_son_los_nombres_propios_de_la_consulta_y_no_los_verbos():
    assert v.entidades("en qué año nació Charles Hermite") == {"char", "herm"}
    assert v.entidades("en qué año se fundó la UNAM") == {"unam"}
    assert v.entidades("Cuándo nació Marie Curie") == {"mari", "curi"}      # la primera palabra no cuenta
    assert v.entidades("en qué año nació") == set()


# ---------------------------------------------------------------- huecos que encontró la revisión (Opus)

CONSULTA_H = "en qué año nació Charles Hermite"
AJENA = "Wikipedia Mihailo_Petrović"


def test_una_afirmacion_que_no_nombra_al_sujeto_tambien_necesita_su_nombre():
    cita = "Mihailo Petrović nació en 1856"
    assert not v.cita_respalda("Nació en 1856.", cita, CONSULTA_H, AJENA)
    assert v.cita_respalda("Nació en 1856.", "Charles Hermite nació en 1856", CONSULTA_H, AJENA)
    assert v.cita_respalda("Nació en 1867.", "Varsovia, 7 de noviembre de 1867", "en qué año nació Marie Curie",
                           "Wikipedia Marie_Curie")


def test_compartir_el_nombre_de_pila_con_la_pagina_no_basta():
    cita = "Publicó El origen de las especies en 1859"
    assert not v.cita_respalda("Charles Hermite publicó El origen de las especies en 1859.", cita, CONSULTA_H,
                               "Wikipedia Charles_Darwin")


def test_sin_cifras_la_cita_ajena_tambien_tiene_que_juntar_al_sujeto_con_lo_afirmado():
    assert not v.cita_respalda("Charles Hermite fue elegido miembro de la Real Academia serbia.", LEJOS,
                               CONSULTA_H, AJENA)
    cerca = "Su maestro Charles Hermite fue elegido miembro de la Real Academia serbia"
    assert v.cita_respalda("Charles Hermite fue elegido miembro de la Real Academia serbia.", cerca, CONSULTA_H, AJENA)


def test_las_cifras_con_punto_o_coma_se_comparan_enteras():
    cita = "En la página de otro, Charles Hermite tuvo 356.000 lectores y 1,5 premios"
    assert v.cita_respalda("Charles Hermite tuvo 356.000 lectores.", cita, CONSULTA_H, AJENA)
    assert v.cita_respalda("Charles Hermite tuvo 1,5 premios.", cita, CONSULTA_H, AJENA)
