"""B2, paso 4: la oferta de investigar tras /buscar, lo aprendido aparte y /aprender, /aprendido. Con buscador y
transporte grabados: sin red, sin modelos y sin data/ real."""
import json

import pytest

from config.settings_manager import SettingsManager
from core import prompts
from core.actions.comandos_2_0 import NO_EXTRACTOR
from core.aprendizaje.almacen import Almacen
from core.aprendizaje.aprender import Aprendiz
from core.aprendizaje.comandos import TITULO_BUSCAR
from core.aprendizaje.verificacion import Hecho
from core.commands import unknown_message
from core.gastos.libro import LibroGastos
from core.provenance import ADJUNTO, Fragment, request_sources
from core.web.busqueda import BuscadorWeb, Motor, Resultado
from core.web.descarga import Descargador
from core.web.transporte import TransporteGrabado, servidor_de
from test_comandos_2_0_brain import brain, work  # noqa: F401 (fixtures)
from test_confidencial import make_brain
from test_sesion_permisos import encender, sin_hilos

DUDA = "quién inventó la interpolación de Hermite"


class MotorGrabado(Motor):
    nombre, dominio, titulo = "grabado", "buscador.test", "el buscador grabado"

    def __init__(self):
        self.consultas = []

    def buscar(self, consulta, n=5):
        self.consultas.append(str(consulta))
        url = "https://ejemplo.test/hermite"
        return [Resultado("Hermite", url, servidor_de(url), "", self.nombre)]


def con_aprendizaje(**extra):
    encender(aprendizaje={"activo": True, "paginas_por_busqueda": 1}, **extra)


@pytest.fixture
def aprende(brain):  # noqa: F811
    """Brain cuyo /buscar no encuentra nada y cuyo buscador web está grabado."""
    con_aprendizaje()
    motor = MotorGrabado()
    transporte = TransporteGrabado({})

    def new_learner(engine):
        config = {"activo": True, "paginas_por_busqueda": 1}
        return Aprendiz(engine, BuscadorWeb([motor], engine, LibroGastos(limites={"usd_dia": 1, "usd_mes": 5, "busquedas_dia": 30}), transporte, config),
                        Descargador(engine, transporte, config, resolver=lambda s: ["93.184.216.34"]), None,
                        config=config)

    brain.new_learner = new_learner
    brain.search_project_rag_answer = lambda text, params: prompts.NOT_FOUND
    brain.motor_web, brain.transporte_web = motor, transporte
    return brain


def salio(brain):
    return brain.motor_web.consultas + brain.transporte_web.urls()


@pytest.mark.usefixtures("flag_apagado")
def test_sin_el_flag_ni_oferta_ni_comandos(work):  # noqa: F811
    brain = make_brain()
    brain.search_project_rag_answer = lambda text, params: prompts.NOT_FOUND

    assert brain.process(f"/buscar {DUDA}") == prompts.NOT_FOUND
    assert brain.process("/aprendido") == unknown_message("/aprendido")


@pytest.mark.parametrize("caso", ["apagado", "local", "sin-nadie", "ventana"])
def test_cuando_no_se_ofrece(aprende, caso):
    if caso == "apagado":
        encender(aprendizaje={"activo": False})
    elif caso == "local":
        con_aprendizaje(confidential_mode="local")
    elif caso == "sin-nadie":
        aprende.permisos_interactivos = False
    else:
        aprende.in_window = True

    assert aprende.process(f"/buscar {DUDA}") == prompts.NOT_FOUND
    assert aprende.pending_permiso is None and salio(aprende) == []


def test_la_oferta_y_cada_consulta_se_preguntan(aprende):
    oferta = aprende.process(f"/buscar {DUDA}")

    assert oferta.startswith(prompts.NOT_FOUND) and "¿Lo investigo en la web?" in oferta
    assert "Buscaría: «" in oferta and salio(aprende) == []

    consulta = aprende.process("sí")

    assert "buscador.test" in consulta and "Buscaría: «" in consulta and salio(aprende) == []

    final = aprende.process("no")

    assert salio(aprende) == [] and aprende.pending_permiso is None and sin_hilos()
    assert "No encontré nada" in final


def test_con_los_si_la_consulta_sale_una_vez(aprende):
    answer = aprende.process(f"/buscar {DUDA}")

    for _ in range(5):
        if not aprende.pending_permiso:
            break
        answer = aprende.process("sí")

    assert len(aprende.motor_web.consultas) == 1 and NO_EXTRACTOR in answer and sin_hilos()


def test_otra_cosa_no_sale_nada(aprende):
    aprende.process(f"/buscar {DUDA}")
    aprende.search_project_rag_answer = lambda text, params: "otra respuesta"
    aprende.process("qué hora es")
    aprende.process("sí")

    assert salio(aprende) == [] and sin_hilos()


def test_una_duda_que_viene_de_un_adjunto_no_se_ofrece(aprende):
    with request_sources(Fragment(ADJUNTO, DUDA)):
        assert aprende.process(f"/buscar {DUDA}") == prompts.NOT_FOUND

    assert aprende.pending_permiso is None


def aprendido(estado_aceptado=True):
    store = Almacen()
    hecho = Hecho(afirmacion="Hermite publicó su interpolación en 1878", cita="en 1878",
                  url="https://ejemplo.test/hermite", titulo="Hermite", dominio="ejemplo.test", confianza="alta",
                  fecha_pagina="")
    id_ = store.guardar(hecho, "interpolación de Hermite")

    if estado_aceptado:
        store.aceptar(id_)

    store.cerrar()
    return id_


def test_lo_aceptado_va_aparte_y_con_etiqueta_web(aprende):
    aprendido()
    aprende.search_project_rag_answer = lambda text, params: "respuesta de la biblioteca"

    answer = aprende.process("/buscar interpolación de Hermite 1878")

    assert answer.startswith("respuesta de la biblioteca\n\n" + TITULO_BUSCAR) and "ejemplo.test" in answer
    assert aprende.pending_permiso is None


def test_aprendido_lista_y_que_aprendiste_hoy(aprende):
    assert "no he aprendido" in aprende.process("/aprendido")
    assert "Hoy no aprendí" in aprende.process("qué aprendiste hoy")


@pytest.mark.parametrize("respuesta,queda", [("sí", False), ("no", True)])
def test_borrar_lo_aprendido_pregunta(aprende, respuesta, queda):
    id_ = aprendido()

    assert "s/N" in aprende.process(f"/aprendido borrar {id_}")
    aprende.process(respuesta)

    store = Almacen()
    assert (store.ver(id_) is not None) is queda
    store.cerrar()


@pytest.mark.parametrize("respuesta,encendido", [
    ("sí en esta sesión", True), ("sí", False), ("no", False), ("qué hora es", False),
])
def test_el_modo_autonomo_pide_si_en_esta_sesion_en_el_turno_siguiente(aprende, respuesta, encendido):
    pregunta = aprende.process("/aprender auto on")

    assert "modo autónomo" in pregunta and pregunta.count("¿Enciendo") == 1 and aprende.pending_permiso

    aprende.process(respuesta)

    assert aprende._learner.autonomo is encendido and sin_hilos()


def test_el_aprendiz_real_solo_extrae_con_el_modelo_local_y_quita_la_memoria(aprende):
    aprende.memory.remember("nombre", "Zutano")
    engine = aprende.sesion_permisos().motor()

    learner = type(aprende).new_learner(aprende, engine)

    assert learner.modelo_consulta is None and learner.modelo_extraccion.modelo == "qwen2.5-coder:7b"
    assert learner.modelo_extraccion.uso["llamadas"] == 0              # no se carga hasta que haga falta
    assert "Zutano" in learner.datos_personales
    assert SettingsManager().get("asia_2_0") is True and json.dumps(learner.config)
