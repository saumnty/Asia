"""Lote de la semana, punto 3: un hecho se descarta si su cita (aunque exista en la página) no contiene lo
afirmado. Con la salida real de "en qué año nació Charles Hermite" (check_aprender --real, 5-dic): sin red."""
import json

from core.aprendizaje import verificacion as v
from core.web.descarga import Pagina

# (afirmación, cita, url): tal cual quedaron en logs/checks/check_aprender_real_20261205_203013.json
REAL = [
    ("Charles Hermite nació el 24 de diciembre de 1822.",
     "Charles Hermite (Dieuze, 24 de diciembre de 1822-París, 14 de enero de 1901)", "https://es.wikipedia.org/wiki/Charles_Hermite"),
    ("Charles Hermite fue nacido en Dieuze, Lorena.",
     "Charles Hermite nació el 24 de diciembre de 1822 en Dieuze, Lorena.", "https://es.wikipedia.org/wiki/Charles_Hermite"),
    ("Charles Hermite fue un matemático francés.",
     "Charles Hermite, c. 1887", "https://es.wikipedia.org/wiki/Charles_Hermite"),
    ("Charles Hermite falleció el 14 de enero de 1901.",
     "Charles Hermite (Dieuze, 24 de diciembre de 1822-París, 14 de enero de 1901)", "https://es.wikipedia.org/wiki/Charles_Hermite"),
    ("Stieltjes nació en Zwolle el 29 de diciembre de 1856.",
     "Nacimiento 29 de diciembre de 1856", "https://es.wikipedia.org/wiki/Thomas_Joannes_Stieltjes"),
    ("Hermite y el profesor David Bierens de Haan organizaron un doctorado honorario para Stieltjes en 1884.",
     "En 1884, Hermite y el profesor David Bierens de Haan organizaron un doctorado honorario para ser otorgado a "
     "Stieltjes por la Universidad de Leiden", "https://es.wikipedia.org/wiki/Thomas_Joannes_Stieltjes"),
    ("Charles Hermite fue mentor de Mihailo Petrović Alas.",
     "Supervisor doctoral\nCharles Hermite, Charles Émile Picard y Henri Poincaré", "https://es.wikipedia.org/wiki/Mihailo_Petrovi%C4%87"),
    ("Charles Hermite trabajó en la Universidad de París.",
     "Supervisor doctoral\nCharles Hermite, Charles Émile Picard y Henri Poincaré", "https://es.wikipedia.org/wiki/Mihailo_Petrovi%C4%87"),
    ("Charles Hermite contribuyó significativamente a las ecuaciones diferenciales.",
     "Charles Hermite, Charles Émile Picard y Henri Poincaré", "https://es.wikipedia.org/wiki/Mihailo_Petrovi%C4%87"),
    ("Charles Hermite fue una figura importante en la matemática de la época.",
     "Supervisor doctoral\nCharles Hermite, Charles Émile Picard y Henri Poincaré", "https://es.wikipedia.org/wiki/Mihailo_Petrovi%C4%87"),
    ("Charles Hermite estudió en la Sorbona de París.",
     "Charles Hermite, Charles Émile Picard y Henri Poincaré", "https://es.wikipedia.org/wiki/Mihailo_Petrovi%C4%87"),
]
CONSULTA = "en qué año nació Charles Hermite"


def paginas():
    """Una página por URL, con las citas dentro (como en la realidad: existen en la página)."""
    textos = {}
    for _, cita, url in REAL:
        textos[url] = textos.get(url, "") + "\n" + cita
    return [Pagina(url, "es.wikipedia.org", "Wikipedia", texto, "", "x") for url, texto in textos.items()]


def modelo(prompt):
    """El modelo falso devuelve lo que sacó de la página cuyo dato recibe (por su URL)."""
    return json.dumps([{"afirmacion": a, "cita": c} for a, c, u in REAL if u in prompt], ensure_ascii=False)


def test_con_la_salida_real_de_hermite_se_descartan_las_citas_que_no_dicen_lo_afirmado():
    hechos = v.verificar(paginas(), CONSULTA, modelo)
    textos = {h.afirmacion for h in hechos}

    assert "Charles Hermite nació el 24 de diciembre de 1822." in textos
    assert "Charles Hermite fue nacido en Dieuze, Lorena." in textos
    assert not any("Sorbona" in t or "matemático francés" in t or "mentor" in t or "Universidad de París" in t
                   for t in textos)
    assert not any("ecuaciones diferenciales" in t or "figura importante" in t for t in textos)


def test_cita_respalda_casos():
    assert v.cita_respalda("Charles Hermite estudió en la Sorbona de París.",
                           "Charles Hermite, Charles Émile Picard y Henri Poincaré") is False
    assert v.cita_respalda("Charles Hermite publicó la interpolación de Hermite en 1878",
                           "La interpolación de Hermite la publicó Charles Hermite en 1878.") is True
    assert v.cita_respalda("1822", "x") is True        # sin palabras con contenido: lo decide el chequeo de números
