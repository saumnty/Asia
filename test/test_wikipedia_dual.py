"""Wikipedia: la copia local primero; la web solo si no basta; sin internet se avisa. Sin red."""
import json

import pytest

from core import pregunta_general, prompts, wikipedia_dual
from core.brain import Brain
from core.provenance import USUARIO, Fragment, request_sources
from core.pregunta_general import DONT_KNOW, UNVERIFIED
from core.rag.library import Library, Source
from core.web.busqueda import BuscadorWeb, MotorWikipedia, Resultado
from core.web.consulta import preparar_consulta
from core.web.transporte import ErrorTransporte, TransporteGrabado

QUESTION = "quién es Jeffrey Epstein en wikipedia"


class Settings:
    values = {"active_project": "asia", "context_limits": {}, "web": {"wikipedia_sin_preguntar": True}}

    def get(self, key, default=None):
        return self.values.get(key, default)


def api(title, snippet):
    return json.dumps({"query": {"search": [{"title": title, "snippet": snippet}]}})


class SinRed:
    def __init__(self):
        self.urls = []

    def get(self, url, **kwargs):
        self.urls.append(url)
        raise ErrorTransporte("es.wikipedia.org: URLError")


def online(title="Jeffrey Epstein", snippet="Financiero estadounidense Jeffrey Epstein"):
    class Web:
        def __init__(self):
            self.urls, self.queries = [], []

        def get(self, url, params=None, **kwargs):
            self.urls.append(url)
            self.queries.append(params["srsearch"])
            return TransporteGrabado._respuesta(api(title, snippet), url)

    return Web()


class Local:
    def __init__(self, results):
        self.results, self.asked = results, []

    def __call__(self):
        return self

    def buscar(self, query, n):
        self.asked.append(query)
        return self.results


def result(title, summary):
    return Resultado(title, "https://es.wikipedia.org/wiki/X", "es.wikipedia.org", summary, "wikipedia_local")


@pytest.fixture(autouse=True)
def library(monkeypatch):
    source = Source("wikipedia", "enciclopedia", "w.zim", "wikipedia")
    monkeypatch.setattr(Library, "all", lambda self: [source])


def make_brain(transport, local=()):
    brain = Brain.__new__(Brain)
    brain.settings = Settings()
    brain.web_transport = transport
    brain.local_wiki_factory = Local(list(local))
    brain.personal_data = lambda: []
    brain.last_action = "search_project_rag"
    return brain


def fallback(brain, answer, question=QUESTION):
    return wikipedia_dual.with_web_fallback(brain, question, answer, [Fragment(USUARIO, question)])


def test_si_la_copia_local_contesta_no_se_sale():
    web = online()
    answer = f"{prompts.FROM_WIKIPEDIA}\n\nJeffrey Epstein fue un financiero."

    assert fallback(make_brain(web), answer) == answer
    assert web.urls == [] and "copia local" in answer


@pytest.mark.parametrize("local_answer", [prompts.NOT_FOUND_IN_WIKIPEDIA, f"{prompts.NO_DIRECT_ANSWER}\n\nLyon"])
def test_si_no_contesta_sale_a_wikipedia_y_lo_dice(local_answer):
    web = online()
    brain = make_brain(web)
    answer = fallback(brain, local_answer)

    assert answer.startswith(wikipedia_dual.FROM_WEB) and "https://es.wikipedia.org/wiki/Jeffrey_Epstein" in answer
    assert web.urls and all(u.split("/")[2] in ("es.wikipedia.org", "en.wikipedia.org") for u in web.urls)
    assert web.queries[0] == "jeffrey epstein"
    assert brain.last_action is None


def test_sin_internet_se_queda_con_la_local_y_lo_avisa():
    answer = fallback(make_brain(SinRed()), prompts.NOT_FOUND_IN_WIKIPEDIA)

    assert answer == f"{prompts.NOT_FOUND_IN_WIKIPEDIA}\n\n{wikipedia_dual.OFFLINE}"


def test_con_internet_y_sin_resultados_lo_dice():
    answer = fallback(make_brain(online("Lyon", "ciudad")), prompts.NOT_FOUND_IN_WIKIPEDIA)

    assert answer == f"{prompts.NOT_FOUND_IN_WIKIPEDIA}\n\n{wikipedia_dual.NOT_ON_WEB}"


def test_en_modo_local_no_sale_nada_ni_dice_que_salio(monkeypatch):
    web = online()
    monkeypatch.setattr(wikipedia_dual.puente, "modo", lambda settings: "local")

    assert fallback(make_brain(web), prompts.NOT_FOUND_IN_WIKIPEDIA) == prompts.NOT_FOUND_IN_WIKIPEDIA
    assert web.urls == []


def test_sin_la_opcion_de_wikipedia_sin_preguntar_no_sale():
    web = online()
    brain = make_brain(web)
    brain.settings = type("S", (Settings,), {"values": {**Settings.values, "web": {}}})()

    respuesta = fallback(brain, prompts.NOT_FOUND_IN_WIKIPEDIA)
    assert respuesta.startswith(prompts.NOT_FOUND_IN_WIKIPEDIA) and wikipedia_dual.SIN_SI in respuesta        # dice que falta tu sí
    assert web.urls == []


def test_un_busca_sin_nombrar_wikipedia_no_sale():
    web = online()

    assert fallback(make_brain(web), prompts.NOT_FOUND_IN_WIKIPEDIA, "quién es Jeffrey Epstein")
    assert web.urls == []


def test_un_dato_personal_no_va_en_la_consulta():
    web = online()
    brain = make_brain(web)
    brain.personal_data = lambda: ["Zacarías"]
    fallback(brain, prompts.NOT_FOUND_IN_WIKIPEDIA, "quién es Zacarías Epstein en wikipedia")

    assert all("zacarias" not in q.lower() for q in web.queries)


@pytest.mark.parametrize("question", ["quién es mi jefe Epstein en wikipedia", "dónde trabajo yo Epstein en wikipedia"])
def test_una_pregunta_sobre_ti_no_sale_aunque_solo_queden_las_palabras_del_tema(question):
    web = online()
    brain = make_brain(web)

    assert fallback(brain, prompts.NOT_FOUND_IN_WIKIPEDIA, question) == prompts.NOT_FOUND_IN_WIKIPEDIA
    assert web.urls == []


# --- «No lo sé, ¿lo busco en internet?» ------------------------------------------------------------

def general(brain, transport, question="quién es Jeffrey Epstein"):
    brain.web_searcher_factory = lambda engine: BuscadorWeb([MotorWikipedia(transport)], engine)
    query = preparar_consulta(question, [Fragment(USUARIO, question)], None, [], motores=["Wikipedia"]).consulta
    return pregunta_general.search(brain, query)


def test_la_pregunta_general_mira_primero_la_copia_local():
    web = online()
    answer = general(make_brain(web, [result("Jeffrey Epstein", "Jeffrey Epstein fue un financiero.")]), web)

    assert answer.startswith(wikipedia_dual.FROM_LOCAL) and web.urls == []


def test_la_pregunta_general_sale_si_la_local_no_basta():
    web = online()
    answer = general(make_brain(web, [result("Lyon - La Duchère", "barrio de Lyon")]), web)

    assert answer.startswith(UNVERIFIED) and web.urls


def test_la_pregunta_general_sin_internet_avisa():
    brain = make_brain(SinRed(), [result("Epstein", "apellido Epstein")])
    answer = general(brain, SinRed())

    assert answer.startswith(wikipedia_dual.OFFLINE) and wikipedia_dual.FROM_LOCAL in answer

    assert general(make_brain(SinRed()), SinRed()) == f"{DONT_KNOW} {wikipedia_dual.OFFLINE}"


def test_tras_lo_busco_en_wikipedia_y_si_la_web_usa_la_procedencia_de_la_pregunta(monkeypatch):
    web = online("Mundial de 2026", "campeón del mundial 2026")
    brain = make_brain(web)
    brain.offered_search = "quién fue el campeón del mundial 2026"
    brain.offered_sources = (Fragment(USUARIO, "¿quién fue el campeón del mundial 2026?"),)
    seen = []

    def library_answer(text, params):
        seen.append(params["question"])
        return wikipedia_dual.with_web_fallback(brain, params["question"], prompts.NOT_FOUND_IN_WIKIPEDIA,
                                                wikipedia_dual_sources())

    def wikipedia_dual_sources():
        from core.provenance import current_fragments

        return current_fragments()

    monkeypatch.setattr(brain, "handle_search_project_rag", library_answer, raising=False)

    with request_sources(Fragment(USUARIO, "sí")):
        answer = brain.process_labeled("sí")

    assert seen == ["quién fue el campeón del mundial 2026 en wikipedia"]
    assert answer.startswith(wikipedia_dual.FROM_WEB) and web.queries[0] == "campeon mundial 2026"
