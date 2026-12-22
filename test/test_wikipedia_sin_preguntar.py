"""web.wikipedia_sin_preguntar: consultas y descargas a es/en.wikipedia.org sin pregunta, anotadas en la bitácora."""
import hashlib

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.permissions import puente
from core.permissions.audit import recent_entries
from core.permissions.engine import PermissionEngine
from core.permissions.rules import LIBRE, PREGUNTAR, PROHIBIDO, Request, Rule, wikipedia_exacta
from core.permissions.sesion import SesionPermisos
from core.provenance import MEMORIA, PUBLICA, USUARIO
from core.web.busqueda import BuscadorWeb, MotorWikipedia
from core.web.descarga import DescargaNegada, Descargador
from core.web.transporte import Respuesta, TransporteGrabado

ES = "https://es.wikipedia.org/w/api.php"
EN = "https://en.wikipedia.org/w/api.php"
PAGINA = "https://es.wikipedia.org/wiki/Everest"
PARECIDAS = [
    "http://es.wikipedia.org/wiki/X", "https://es.wikipedia.org.evil.com/wiki/X", "https://evil-es.wikipedia.org/",
    "https://xes.wikipedia.org/", "https://a.es.wikipedia.org/", "https://wikipedia.org/",
    "https://www.es.wikipedia.org/", "https://es.m.wikipedia.org/", "https://fr.wikipedia.org/",
    "https://es.wikipedia.org./wiki/X", "https://es.wikipedia.org:443/", "https://es.wikipedia.org:8443/",
    "https://es.wikipedia.org@evil.com/", "https://evil.com@es.wikipedia.org/", "https://evil.com\\@es.wikipedia.org/",
    "https://evil.com/es.wikipedia.org", "https://evil.com#@es.wikipedia.org", "https://evil.com?@es.wikipedia.org",
    "https://en.wiKipedia.org/", "https://es.wikipediа.org/", "https://es.wikipedia%2Eorg/",
    "https://es.wiki\tpedia.org/", " https://es.wikipedia.org/", "//es.wikipedia.org/", "es.wikipedia.org", "", None,
]


def motor(tmp_path, **extra):
    extra.setdefault("wikipedia_sin_preguntar", True)
    return PermissionEngine(folders=[tmp_path], **extra)


class Preguntas:
    def __init__(self, respuesta="no"):
        self.respuesta, self.hechas = respuesta, []

    def __call__(self, pregunta, detalle=""):
        self.hechas.append(pregunta)
        return self.respuesta, "texto"


def descarga(url, urls=None, etiquetas=(PUBLICA,), **extra):
    return Request("web", "descargar", "es.wikipedia.org", etiquetas=frozenset(etiquetas),
                   urls=(url,) if urls is None else urls, **extra)


def wiki():
    return {"query": {"search": [{"title": "Everest", "snippet": "montaña"}]}}


def descargador(engine, respuestas, ask):
    t = TransporteGrabado(respuestas)
    return Descargador(engine, t, resolver=lambda s: ["93.184.216.34"], ask=ask), t


def resultado(url=PAGINA):
    return type("R", (), {"url": url})()


def redirige(destino):
    return Respuesta(301, b"", "text/html", "", False, destino)


@pytest.mark.parametrize("url", [ES, EN, PAGINA, "https://ES.Wikipedia.org/wiki/X", "HTTPS://en.wikipedia.org/a?b=1"])
def test_las_exactas(url):
    assert wikipedia_exacta(url)


@pytest.mark.parametrize("url", PARECIDAS)
def test_las_parecidas_no_y_preguntan(tmp_path, url):
    assert not wikipedia_exacta(url)
    assert motor(tmp_path).check(descarga(url)).efecto == PREGUNTAR


def test_libre_y_en_la_bitacora(tmp_path):
    decision = motor(tmp_path).check(descarga(PAGINA))

    assert (decision.efecto, decision.regla) == (LIBRE, "wikipedia-sin-preguntar")
    ultima = recent_entries()[-1]
    assert (ultima["decision"], ultima["decidio"]) == ("permitir", "regla:wikipedia-sin-preguntar")
    assert ultima["parametros"]["objetivo"] == "es.wikipedia.org"


@pytest.mark.parametrize("extra, efecto", [
    ({"wikipedia_sin_preguntar": False}, PREGUNTAR), ({"wikipedia_sin_preguntar": "true"}, PREGUNTAR),
    ({"mode": "abierto"}, PREGUNTAR), ({"mode": "local"}, PROHIBIDO), ({"attended": False}, PROHIBIDO),
    ({"origin": "M"}, PREGUNTAR),
])
def test_fuera_del_modo_normal_como_siempre(tmp_path, extra, efecto):
    assert motor(tmp_path, **extra).check(descarga(PAGINA)).efecto == efecto


@pytest.mark.parametrize("peticion", [
    descarga(PAGINA, etiquetas=(MEMORIA,)), descarga(PAGINA, etiquetas=()), descarga(PAGINA, urls=()),
    descarga(PAGINA, urls=(PAGINA, "https://evil.com/")), descarga(PAGINA, origen="claude-code"),
    descarga(PAGINA, importe=0.1),
    Request("web", "enviar", "es.wikipedia.org", etiquetas=frozenset({MEMORIA}), urls=(PAGINA,)),
])
def test_lo_demas_pregunta(tmp_path, peticion):
    assert motor(tmp_path).check(peticion).efecto == PREGUNTAR


@pytest.mark.parametrize("efecto", [PREGUNTAR, PROHIBIDO])
def test_tu_regla_gana(tmp_path, efecto):
    regla = Rule("mia", efecto, "web", "descargar", "es.wikipedia.org")

    assert motor(tmp_path, rules=[regla]).check(descarga(PAGINA)).efecto == efecto


def test_buscar_no_pregunta_y_anota_la_consulta(tmp_path):
    ask, t = Preguntas(), TransporteGrabado({ES: wiki(), EN: wiki()})

    hecho = BuscadorWeb(["wikipedia"], motor(tmp_path), None, t, ask=ask).buscar("altura everest",
                                                                               etiquetas={USUARIO})

    assert hecho.usados == ["wikipedia"] and ask.hechas == []
    ultima = recent_entries()[-1]
    assert ultima["regla"] == "wikipedia-sin-preguntar" and len(ultima["sha256"]) == 64
    assert "everest" not in paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8")


def test_otro_idioma_pregunta(tmp_path):
    ask, t = Preguntas(), TransporteGrabado()
    buscador = BuscadorWeb([MotorWikipedia(t, ("es", "fr"))], motor(tmp_path), None, t, ask=ask)

    assert buscador.buscar("x", etiquetas={USUARIO}).negados and len(ask.hechas) == 1 and t.llamadas == []


def test_descargar_no_pregunta(tmp_path):
    ask = Preguntas()
    d, _ = descargador(motor(tmp_path), {PAGINA: "<p>hola</p>"}, ask)

    assert d.descargar_url(PAGINA, [resultado()]).texto == "hola" and ask.hechas == []


def test_redireccion_a_la_otra_wikipedia_no_pregunta_y_queda_anotada(tmp_path):
    ask, destino = Preguntas(), "https://en.wikipedia.org/wiki/Everest"
    d, _ = descargador(motor(tmp_path), {PAGINA: redirige(destino), destino: "<p>hi</p>"}, ask)

    assert d.descargar_url(PAGINA, [resultado()]).url == destino and ask.hechas == []
    assert recent_entries()[-1]["parametros"]["objetivo"] == "en.wikipedia.org"


@pytest.mark.parametrize("destino", [
    "https://es.wikipedia.org.evil.com/x", "https://evil.com/x", "https://www.es.wikipedia.org/x",
    "https://es.wikipedia.org:443/x", "https://es.m.wikipedia.org/x", "//evil.com/x",
])
def test_redireccion_fuera_pregunta_y_con_no_no_sale(tmp_path, destino):
    ask = Preguntas("no")
    d, t = descargador(motor(tmp_path), {PAGINA: redirige(destino)}, ask)

    with pytest.raises(DescargaNegada):
        d.descargar_url(PAGINA, [resultado()])

    assert len(ask.hechas) == 1
    assert all(wikipedia_exacta(u) for u in t.urls())


def test_robots_que_redirige_fuera_tambien_pregunta(tmp_path):
    ask, robots = Preguntas("no"), "https://es.wikipedia.org/robots.txt"
    d, t = descargador(motor(tmp_path), {robots: redirige("https://evil.com/robots.txt")}, ask)

    with pytest.raises(DescargaNegada):
        d.descargar_url(PAGINA, [resultado()])

    assert len(ask.hechas) == 1 and t.urls() == [robots]


def test_wikipedia_que_resuelve_a_una_ip_privada_no_sale(tmp_path):
    t = TransporteGrabado()
    d = Descargador(motor(tmp_path), t, resolver=lambda s: ["127.0.0.1"])

    with pytest.raises(DescargaNegada):
        d.descargar_url(PAGINA, [resultado()])

    assert t.llamadas == []


def test_viene_apagada_y_los_motores_la_leen():
    """Regla del 21-dic: nada sale a la red sin tu sí. Para dejarla libre hay que ponerla en true en settings."""
    ajustes = SettingsManager()
    sesion = SesionPermisos(ajustes)

    assert not puente.motor(ajustes).wikipedia_sin_preguntar and not sesion.motor().wikipedia_sin_preguntar
    assert not puente.motor(None).wikipedia_sin_preguntar

    ajustes.set("web", {"wikipedia_sin_preguntar": True})

    assert puente.motor(ajustes).wikipedia_sin_preguntar and sesion.motor().wikipedia_sin_preguntar
    ajustes.set("web", {"wikipedia_sin_preguntar": False})

    assert not puente.motor(ajustes).wikipedia_sin_preguntar and not sesion.motor().wikipedia_sin_preguntar


@pytest.mark.parametrize("efecto", [PREGUNTAR, PROHIBIDO])
@pytest.mark.parametrize("accion, patron", [
    ("consultar", "es.wikipedia.org"), ("consultar", "*.wikipedia.org"), ("consultar", "https://en.wikipedia.org/*"),
    ("descargar", "https://es.wikipedia.org/*"), ("descargar", "es.wikipedia.org/wiki/**"),
    ("descargar", "wikipedia.org"),
])
def test_tu_regla_sobre_el_servidor_o_la_url_tambien_gana(tmp_path, efecto, accion, patron):
    peticion = descarga(PAGINA) if accion == "descargar" else \
        Request("web", "consultar", "wikipedia.org", etiquetas=frozenset({USUARIO}), urls=(ES, EN))
    engine = motor(tmp_path, rules=[Rule("mia", efecto, "web", accion, patron)])

    assert engine.check(peticion).efecto == efecto


def test_objetivo_que_no_es_el_de_las_url_pregunta(tmp_path):
    peticion = Request("web", "descargar", "evil.com", etiquetas=frozenset({PUBLICA}), urls=(PAGINA,))

    assert motor(tmp_path).check(peticion).efecto == PREGUNTAR


def test_cada_descarga_anota_el_hash_de_su_url(tmp_path):
    d, _ = descargador(motor(tmp_path), {PAGINA: "<p>hola</p>"}, Preguntas())
    d.descargar_url(PAGINA, [resultado()])

    assert recent_entries()[-1]["sha256"] == hashlib.sha256(PAGINA.encode()).hexdigest()
    assert PAGINA not in paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8")
