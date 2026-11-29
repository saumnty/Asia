"""B4: investigar desde /buscar aprende de verdad con el extractor local. Buscador, transporte y modelo falsos:
sin red, sin Ollama y sin data/ real."""
import json

import pytest

from core import prompts
from core.actions.comandos_2_0 import NO_EXTRACTOR
from core.aprendizaje.almacen import Almacen
from core.aprendizaje.aprender import Aprendiz
from core.gastos.libro import LibroGastos
from core.web.busqueda import BuscadorWeb, Motor, Resultado
from core.web.descarga import Descargador
from core.web.transporte import TransporteGrabado, servidor_de
from test_comandos_2_0_brain import brain, work  # noqa: F401 (fixtures)
from test_sesion_permisos import encender, sin_hilos

DUDA = "quién inventó la interpolación de Hermite"
CITA = "La interpolación de Hermite la publicó Charles Hermite en 1878."
URLS = ["https://uno.test/hermite", "https://dos.example/hermite"]
PAGINAS = {
    URLS[0]: f"<html><body><p>{CITA} Fue un matemático francés que trabajó en análisis y álgebra.</p></body></html>",
    URLS[1]: f"<html><body><h1>Historia</h1><p>Sobre el método numérico: {CITA}</p></body></html>",
}


class DosResultados(Motor):
    nombre, dominio, titulo = "grabado", "buscador.test", "el buscador grabado"

    def buscar(self, consulta, n=5):
        return [Resultado("Hermite", url, servidor_de(url), "", self.nombre) for url in URLS]


def extractor(prompts_vistos):
    def chat(prompt):
        prompts_vistos.append(prompt)
        return json.dumps([{"afirmacion": "Charles Hermite publicó la interpolación de Hermite en 1878",
                            "cita": CITA}], ensure_ascii=False)

    return chat


@pytest.fixture
def investiga(brain):  # noqa: F811
    config = {"activo": True, "paginas_por_busqueda": 2, "dominios": {"uno.test": 0.9}}
    encender(aprendizaje=config)
    vistos = []
    brain.extraction_chat_factory = lambda: extractor(vistos)
    transporte = TransporteGrabado(PAGINAS)
    original = type(brain).new_learner

    def new_learner(engine):
        # El Aprendiz real de Brain, con el buscador y el transporte grabados.
        learner = original(brain, engine)
        libro = LibroGastos(limites={"usd_dia": 1, "usd_mes": 5, "busquedas_dia": 30})
        return Aprendiz(engine, BuscadorWeb([DosResultados()], engine, libro, transporte, config),
                        Descargador(engine, transporte, config, resolver=lambda s: ["93.184.216.34"]), None,
                        modelo_extraccion=learner.modelo_extraccion, config=config)

    brain.new_learner = new_learner
    brain.search_project_rag_answer = lambda text, params: prompts.NOT_FOUND
    brain.vistos = vistos
    return brain


def decir_que_si(brain, primera):
    answer = primera

    for _ in range(8):
        if not brain.pending_permiso:
            break
        answer = brain.process("sí")

    return answer


def test_con_los_si_aprende_con_cita_y_dos_fuentes(investiga):
    final = decir_que_si(investiga, investiga.process(f"/buscar {DUDA}"))

    assert "1878" in final and NO_EXTRACTOR not in final and sin_hilos()
    almacen = Almacen()
    entradas = almacen.listar()
    almacen.cerrar()
    assert len(entradas) == 1 and entradas[0]["confianza"] == "alta"
    assert entradas[0]["estado"] != "aprendido"                      # pendiente hasta que la aceptes
    assert len(investiga.vistos) == 2 and all("<<<DATO" in p or "dato" in p.lower() for p in investiga.vistos)


def test_con_ollama_remoto_no_hay_extractor_y_lo_dice(investiga):
    investiga.extraction_chat_factory = lambda: None

    final = decir_que_si(investiga, investiga.process(f"/buscar {DUDA}"))

    assert NO_EXTRACTOR in final and sin_hilos()


def test_el_extractor_de_brain_es_none_si_ollama_no_es_local(brain):  # noqa: F811
    encender(ollama_host="http://192.168.1.30:11434")

    assert brain.extraction_model() is None
