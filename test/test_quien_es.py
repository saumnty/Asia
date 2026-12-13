"""«quién es X»: la copia local primero (con tolerancia a erratas), la web solo si no basta. Sin red."""
import json

import pytest

from core import quien_es, wikipedia_dual
from core.brain import Brain
from core.provenance import USUARIO, Fragment, request_sources
from core.quien_es import Article
from core.rag.library import Library, Source
from core.web.transporte import ErrorTransporte, TransporteGrabado

EPSTEIN = Article("Jeffrey Epstein", "Jeffrey Epstein fue un magnate financiero.", 0, 0)


class Settings:
    values = {"active_project": "asia", "context_limits": {}, "web": {"wikipedia_sin_preguntar": True}}

    def get(self, key, default=None):
        return self.values.get(key, default)


class Web:
    def __init__(self, title="Ada Lovelace", snippet="Ada Lovelace, matemática británica"):
        self.queries = []
        self.body = json.dumps({"query": {"search": [{"title": title, "snippet": snippet}]}})

    def get(self, url, params=None, **kwargs):
        assert url.split("/")[2] in ("es.wikipedia.org", "en.wikipedia.org")
        self.queries.append(params["srsearch"])
        assert "srenablerewrites" not in params      # la tolerancia a erratas es solo de la copia local
        return TransporteGrabado._respuesta(self.body, url)


class SinRed:
    def get(self, url, **kwargs):
        raise ErrorTransporte("es.wikipedia.org: URLError")


@pytest.fixture(autouse=True)
def library(monkeypatch):
    monkeypatch.setattr(Library, "all", lambda self: [Source("wikipedia", "enciclopedia", "w.zim", "wikipedia")])


def make_brain(transport=None, local=False, personal=()):
    brain = Brain.__new__(Brain)
    brain.settings = Settings()
    brain.web_transport = transport
    brain.asked = []
    brain.name_lookup = lambda name: brain.asked.append(name) or local
    brain.personal_data = lambda: list(personal)
    return brain


def ask(brain, text):
    with request_sources(Fragment(USUARIO, text)):
        return quien_es.answer(brain, text)


@pytest.mark.parametrize("text, name", [
    ("quién es Jeffry Epstein", "Jeffry Epstein"),
    ("¿Quién fue Marie Curie?", "Marie Curie"),
    ("quien es jeffry epstein", "jeffry epstein"),
    ("Oye Asia, ¿quién fue el Che Guevara?", "Che Guevara"),
    ("quién fue Juana de Arco", "Juana de Arco"),
])
def test_reconoce_el_nombre(text, name):
    assert quien_es.asked_name(text) == name


@pytest.mark.parametrize("text", [
    "quién es el presidente de Francia", "quién es mi jefe", "quién eres", "quién es él", "quién es ese",
    "quién fue el primer hombre en la luna", "quién es Einstein y qué hizo", "quién es Epstein en wikipedia",
    "quién es el autor del Quijote", "busca quién es Ada", "qué es Python", "quién es mamá", "quién es Papá",
])
def test_lo_que_no_es_un_nombre_sigue_como_antes(text):
    assert quien_es.asked_name(text) is None


def test_la_copia_local_contesta_y_dice_de_donde_salio():
    web = Web()
    brain = make_brain(web, EPSTEIN)
    reply = ask(brain, "quién es Jeffrey Epstein")

    assert reply.startswith(wikipedia_dual.FROM_LOCAL) and "magnate" in reply
    assert web.queries == [] and brain.last_action == "search_project_rag"


def test_una_errata_la_salva_la_local_y_lo_dice():
    web = Web()
    reply = ask(make_brain(web, Article("Jeffrey Epstein", "Fue un magnate.", 1, 0)), "quién es Jeffry Epstein")

    assert "Jeffrey Epstein" in reply and "«Jeffry Epstein»" in reply and web.queries == []


def test_si_la_local_no_lo_tiene_va_a_la_web_con_el_nombre_tal_cual():
    web = Web()
    brain = make_brain(web)
    reply = ask(brain, "quién fue Ada Lovelace")

    assert reply.startswith(wikipedia_dual.FROM_WEB) and "es.wikipedia.org/wiki/Ada_Lovelace" in reply
    assert web.queries[0] == "ada lovelace" and brain.last_action is None


def test_la_web_no_cambia_la_ortografia_ni_cuela_otro_nombre():
    web = Web()
    reply = ask(make_brain(web), "quién es Ada Lovelase")

    assert web.queries == ["ada lovelase"] * len(web.queries) and web.queries
    assert reply == quien_es.NOT_ANYWHERE.format(name="Ada Lovelase")


@pytest.mark.parametrize("data, text", [
    ("Ada Lovelace", "quién es Ada Lovelace"),
    ("mi hermana se llama Ada", "quién es Ada Lovelace"),
    ("Zacarías", "quién es Zacarias Ortiz"),
])
def test_un_nombre_de_la_memoria_no_sale(data, text):
    web = Web()
    brain = make_brain(web, personal=[data])

    assert ask(brain, text) is None
    assert web.queries == []


def test_un_nombre_suelto_de_la_memoria_lo_contesta_la_charla():
    brain = make_brain(Web(), Article("Ana", "Ana es un nombre.", 0, 0), personal=["Ana"])

    assert ask(brain, "quién es Ana") is None and brain.asked == []


def test_un_personaje_publico_de_la_memoria_solo_con_el_titulo_exacto():
    web = Web()
    exact = make_brain(web, Article("Ada Lovelace", "Matemática.", 0, 0), personal=["Ada Lovelace"])
    close = make_brain(web, Article("Ada Lovelase", "Otra.", 1, 0), personal=["Ada Lovelace"])

    assert ask(exact, "quién es Ada Lovelace").startswith(wikipedia_dual.FROM_LOCAL)
    assert ask(close, "quién es Ada Lovelace") is None and web.queries == []


def test_sin_internet_lo_avisa():
    reply = ask(make_brain(SinRed()), "quién es Ada Lovelace")

    assert reply == f"{quien_es.LOCAL_OFFLINE.format(name='Ada Lovelace')}\n\n{wikipedia_dual.OFFLINE}"


def test_en_modo_local_no_sale(monkeypatch):
    web = Web()
    monkeypatch.setattr(quien_es.puente, "modo", lambda settings: "local")

    assert ask(make_brain(web), "quién es Ada Lovelace") == quien_es.NOT_LOCAL.format(name="Ada Lovelace")
    assert web.queries == []


def test_sin_la_opcion_de_wikipedia_sin_preguntar_no_sale():
    web = Web()
    brain = make_brain(web)
    brain.settings = type("S", (Settings,), {"values": {**Settings.values, "web": {}}})()

    assert ask(brain, "quién es Ada Lovelace") == quien_es.NOT_LOCAL.format(name="Ada Lovelace")
    assert web.queries == []


def test_sin_copia_ni_salida_contesta_la_charla():
    assert ask(make_brain(None, quien_es.UNAVAILABLE), "quién es Ada Lovelace") is None


def test_una_pregunta_del_proyecto_no_es_de_wikipedia():
    brain = make_brain(Web(), EPSTEIN)

    assert ask(brain, "quién es Brain") is None and brain.asked == []


def test_brain_la_manda_a_wikipedia_antes_que_la_charla():
    brain = make_brain(Web(), EPSTEIN)
    text = "quién es Jeffrey Epstein"

    with request_sources(Fragment(USUARIO, text)):
        assert brain.process_labeled(text).startswith(wikipedia_dual.FROM_LOCAL)


class Memory:
    def __init__(self, data):
        self.data = data

    def load(self):
        return self.data


@pytest.mark.parametrize("memory, text", [
    ({"cumpleaños_de_Zoraida": "3 de mayo"}, "quién es Zoraida Ortiz"),
    ({"amiga": "Jimena"}, "quién es Gimena Ortiz"),
])
def test_un_nombre_en_una_clave_o_casi_igual_tampoco_sale(memory, text):
    web = Web()
    brain = make_brain(web, personal=list(memory.values()))
    brain.memory = Memory(memory)

    assert ask(brain, text) is None and web.queries == []


def test_sin_copia_local_no_dice_que_la_miro():
    web = Web()
    found = ask(make_brain(web, quien_es.UNAVAILABLE), "quién es Ada Lovelace")
    missing = ask(make_brain(Web("Lyon", "ciudad"), quien_es.UNAVAILABLE), "quién es Ada Lovelace")
    offline = ask(make_brain(SinRed(), quien_es.UNAVAILABLE), "quién es Ada Lovelace")

    assert found.startswith(quien_es.WEB_ONLY)
    assert missing == quien_es.WEB_ONLY_NOTHING.format(name="Ada Lovelace")
    assert offline == quien_es.WEB_ONLY_OFFLINE.format(name="Ada Lovelace")


# --- la tolerancia a erratas, solo sobre títulos de la copia local ----------------------------------

@pytest.mark.parametrize("name, title", [
    ("Jeffry Epstein", "Jeffrey Epstein"), ("Einstien", "Albert Einstein"), ("Mari Curi", "Marie Curie"),
    ("simon bolivar", "Simón Bolívar"), ("Messi", "Lionel Messi"),
])
def test_un_titulo_cercano_vale(name, title):
    assert quien_es.match(name, title)


@pytest.mark.parametrize("name, title", [
    ("Jeffry Epstein", "Jeffry Miranda"), ("Jeffry Epstein", "Albert Einstein"), ("Ana Roa", "Ana Rey"),
    ("Jeffrey Epstein", "Muerte de Jeffrey Epstein"), ("Epstein", "Anexo:Epstein"), ("Curie", "Curia"),
])
def test_un_titulo_de_otro_no_vale(name, title):
    assert quien_es.match(name, title) is None


def test_gana_el_titulo_exacto_y_se_siguen_las_redirecciones():
    candidates = [("A", "Museo Curie", "Museo Curie"), ("B", "Curie", "Curie"), ("C", "Jeffry Miranda", "X")]
    assert quien_es.best_title("Curie", candidates)[1] == "Curie"

    redirect = [("Ernesto_Guevara", "Che Guevara", "Ernesto Guevara")]
    assert quien_es.best_title("Che Guevara", redirect)[:2] == ("Ernesto_Guevara", "Ernesto Guevara")


def test_el_resumen_salta_la_ficha_y_las_notas():
    page = ("<table><tr><td><table><tr><td><p>" + "ficha " * 20 + "</p></td></tr></table></td></tr></table>"
            "<p>Marie Curie fue una científica polaca nacionalizada francesa.<sup>[1]</sup></p>")

    assert quien_es.summary_of(page) == "Marie Curie fue una científica polaca nacionalizada francesa."


def test_el_resumen_largo_no_corta_en_una_abreviatura():
    page = "<p>Juana de Arco (c. " + "palabra " * 80 + "</p>"

    assert quien_es.summary_of(page).endswith("…") and len(quien_es.summary_of(page)) > 300
