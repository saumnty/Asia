"""Arreglos de las pruebas 2.1, bloque 2: aprender y búsqueda (R22-R25, R28, L30). Sin red ni modelos."""
import importlib.util
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from core import pregunta_general, timing
from core.aprendizaje import verificacion as V
from core.permissions import puente
from core.provenance import USUARIO, Fragment, request_sources
from core.web.busqueda import Resultado
from core.web.descarga import Pagina
from core.x2 import claude_delegado as cd
from providers import ollama_models
from test_comandos_2_0_aprender import aprende, con_aprendizaje, salio  # noqa: F401 (fixtures)
from test_comandos_2_0_brain import brain, work  # noqa: F401 (fixtures)
from test_x2_claude_delegado import Ejecutor, cliente, sesion  # noqa: F401 (fixtures)

PREGUNTA = "¿En qué año nació Hermite?"


# ------------------------------------------------------------ R24: formatos de la respuesta del modelo

PAR = [("Nació en 1822", "nació en 1822 en Dieuze")]


@pytest.mark.parametrize("respuesta", [
    '{"afirmacion": "Nació en 1822", "cita": "nació en 1822 en Dieuze"}',
    '{"afirmaciones": [{"afirmación": "Nació en 1822", "cita textual": "nació en 1822 en Dieuze"}]}',
    '```json\n[{"Afirmacion": "Nació en 1822", "Cita": "nació en 1822 en Dieuze"},]\n```',
    '[{"claim": "Nació en 1822", "quote": "nació en 1822 en Dieuze"}, {"claim": "Cort',
    '[{"afirmacion": "Nació en 1822", "cita": "nació en 1822 en Dieuze"}, {"afirmacion": "Y."}]\n\n'
    "[Respuesta recortada en 1024 tokens (answer_limits en config).]",
    "1. **Afirmación:** Nació en 1822\n   **Cita:** «nació en 1822 en Dieuze»",
    "- Nació en 1822 || nació en 1822 en Dieuze",
])
def test_se_leen_las_variantes_de_formato(respuesta):
    assert V.leer_respuesta(respuesta)[:1] == PAR


def test_el_formato_tolerante_no_relaja_la_cita():
    pagina = Pagina("https://es.wikipedia.org/wiki/Charles_Hermite", "wikipedia.org", "Charles Hermite",
                    "Charles Hermite nació en 1822 en Dieuze.", "", "x")
    inventada = '{"afirmacion": "Hermite nació en 1830", "cita": "Hermite nació en 1830 en Dieuze"}'
    assert V.extraer(pagina, "en qué año nació Hermite", lambda _: inventada) == []
    assert V.leer_respuesta("no sé nada") == [] and V.leer_respuesta("[]") == []


# ------------------------------------------------------------ R22: homónimos

def pagina(titulo, texto, dominio):
    return Pagina(f"https://{dominio}/{titulo.replace(' ', '_')}", dominio, titulo, texto, "", "x")


def test_no_mezcla_homonimos():
    charles = pagina("Charles Hermite - Wikipedia", "Charles Hermite nació en 1822.", "es.wikipedia.org")
    otro = pagina("Gustave Hermite", "Gustave Hermite nació en 1863.", "otro.test")
    mismo = pagina("Hermite, Charles", "Biografía del matemático francés. Charles Hermite nació en 1822. Estudió en París.", "mactutor.test")

    def modelo(prompt):
        anio = "1863" if "Gustave" in prompt else "1822"
        nombre = "Gustave" if "Gustave" in prompt else "Charles"
        frase = f"{nombre} Hermite nació en {anio}."
        return f'[{{"afirmacion": "{frase}", "cita": "{frase}"}}]'

    apartados = []
    hechos = V.verificar([charles, otro, mismo], "en qué año nació Hermite", modelo, homonimos=apartados)

    assert [h.afirmacion for h in hechos] == ["Charles Hermite nació en 1822."]
    assert hechos[0].fuentes == 2 and apartados == ["Charles Hermite - Wikipedia", "Gustave Hermite"]


def test_con_el_nombre_completo_o_sin_ser_de_una_persona_no_se_aparta_nada():
    paginas = [pagina("Historia UNAM", "x", "a.test"), pagina("Fundación UNAM", "x", "b.test")]
    assert V.una_sola_persona(paginas, "cuándo se fundó la UNAM") == paginas


# ------------------------------------------------------------ R22 y R23: «No lo sé» investiga y propone

def test_con_el_aprendizaje_activo_el_no_lo_se_investiga_y_cada_salida_se_pregunta(aprende, monkeypatch):
    con_aprendizaje(asia_2_x=True)
    monkeypatch.setattr(puente, "via_actual", lambda: "texto")
    investigadas = []

    def investigate(engine, question, sources, ask):
        investigadas.append((question, sources))
        return "informe del aprendiz"

    aprende._investigate = investigate
    with request_sources(Fragment(USUARIO, PREGUNTA)):
        oferta = pregunta_general.offer(aprende, PREGUNTA)

    assert "¿Lo busco en internet?" in oferta and "buscador grabado" in oferta and not investigadas

    final = pregunta_general.search(aprende, aprende.pending_web)

    assert "informe del aprendiz" in final and investigadas[0][0] == PREGUNTA
    assert aprende.pending_investigation is None and salio(aprende) == []


def test_sin_el_aprendizaje_activo_la_oferta_es_la_de_siempre(aprende):
    con_aprendizaje(asia_2_x=True)
    aprende.permisos_interactivos = False
    assert aprende.learning_offer_engine() is None


# ------------------------------------------------------------ R28: artículos que no son de quien se pregunta

def articulo(titulo, resumen):
    return Resultado(titulo, "https://es.wikipedia.org/wiki/x", "es.wikipedia.org", resumen, "wikipedia")


def test_se_descarta_el_articulo_que_solo_menciona_el_apellido():
    senuelo = articulo("Derecho de propiedad", "Epstein explica quién es el dueño y dónde nació la idea")
    bueno = articulo("Jeffrey Epstein", "Jeffrey Epstein nació en Nueva York")

    for pregunta in ("quién es Jeffry Epstein", "¿Dónde nació Jeffry Epstein?", "quién fue jeffrey epstein"):
        assert pregunta_general.relevant_results(pregunta, [senuelo, bueno]) == [bueno], pregunta


def test_el_check_detecta_un_articulo_que_no_corresponde():
    ruta = Path(__file__).parent / "manual" / "check_wikipedia_local_web.py"
    spec = importlib.util.spec_from_file_location("check_wikipedia_local_web", ruta)
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    cabecera = pregunta_general.UNVERIFIED

    assert not check.right_article(f"{cabecera}\n\nDerecho de propiedad\nEpstein…", True)
    assert check.right_article(f"{cabecera}\n\nJeffrey Epstein\ntexto", True)


# ------------------------------------------------------------ R25: un aviso de sesión no es una respuesta

@pytest.mark.parametrize("aviso", ["Not logged in · Please run /login", "You've hit your session limit · resets 4:56pm",
                                   "Claude AI usage limit reached|1756000000", "Invalid API key · Please run /login"])
def test_el_aviso_de_sesion_no_cuenta_como_respuesta(tmp_path, sesion, aviso):
    c, _ = cliente(tmp_path, sesion, Ejecutor(salida=aviso))

    with pytest.raises(cd.ClaudeNoDisponible, match="avisó"):
        c("cuánto es 7 por 8", etiquetas=("publica",))


def test_el_script_real_solo_aprueba_el_numero():
    ruta = Path(__file__).parent / "manual" / "probar_claude_real.py"
    spec = importlib.util.spec_from_file_location("probar_claude_real", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)

    assert modulo.acierta("56") and modulo.acierta("**56.**")
    assert not modulo.acierta("Session limit reached, resets at 4:56pm")


# ------------------------------------------------------------ L30: una sola carga a la vez y desglose

def test_una_carga_espera_a_que_acabe_la_otra():
    dentro, soltar, orden = threading.Event(), threading.Event(), []

    def calentar():
        with ollama_models.turno_de_carga():
            dentro.set()
            soltar.wait(5)
            orden.append("charla cargada")

    def buscar():
        with ollama_models.turno_de_carga():
            orden.append("descargar y cargar el de código")

    primero, segundo = threading.Thread(target=calentar), threading.Thread(target=buscar)
    primero.start()
    assert dentro.wait(5)
    segundo.start()
    segundo.join(0.2)
    assert orden == []
    soltar.set()
    primero.join(5)
    segundo.join(5)
    assert orden == ["charla cargada", "descargar y cargar el de código"]


def test_el_calentamiento_entero_va_en_un_solo_turno(monkeypatch):
    from core.intent_engine import IntentEngine

    libre = []

    def otro_puede_cargar():
        def intentar():
            tomado = ollama_models._carga.acquire(blocking=False)
            libre.append(tomado)
            if tomado:
                ollama_models._carga.release()

        hilo = threading.Thread(target=intentar)
        hilo.start()
        hilo.join(5)

    motor = IntentEngine.__new__(IntentEngine)
    monkeypatch.setattr(motor, "_warm", otro_puede_cargar, raising=False)
    motor.warm()

    assert libre == [False]


def test_tiempos_con_desglose_por_etapa():
    with timing.measure_request() as medicion:
        with timing.step("sacar citas"):
            pass
        with timing.step("responder"):
            pass
        medicion.calls += [timing.ModelCall("ollama", "a", 2.0, load=1.5), timing.ModelCall("ollama", "b", 3.0)]

    linea = timing.summary(medicion)

    assert "etapas: sacar citas" in linea and "responder" in linea
    assert "llamadas: a 2,0 s (carga 1,5 s), b 3,0 s" in linea
