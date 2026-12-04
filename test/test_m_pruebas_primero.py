"""M pide la prueba primero, no admite la carpeta inventada maratón/ y no toma un número por tarea."""
from core.maraton import comandos, llm
from core.maraton.agente import PROMPT_PASO
from core.maraton.runner import Context


def contexto(tarea="crea suma(a, b)", archivos=None):
    return Context(tarea, "crea suma", 1, "", "", archivos or {}, [], 1)


def responde(*rutas):
    return lambda prompt: "".join(f"=== ARCHIVO: {r} ===\nx = 1\n=== FIN ===\n" for r in rutas)


def test_el_prompt_exige_la_prueba_antes_que_el_codigo():
    vistos = []
    llm.builder(lambda p: vistos.append(p) or "")(contexto())

    assert "El PRIMER bloque es siempre la prueba" in vistos[0]
    assert vistos[0].index("=== ARCHIVO: test_doble.py") < vistos[0].index("=== ARCHIVO: doble.py")
    assert "maratón" not in vistos[0]
    assert "Primero escribe la prueba" in PROMPT_PASO
    # El ejemplo del prompt lo entiende el propio lector.
    assert [e.path for e in llm.parse_files(vistos[0])] == ["test_doble.py", "doble.py"]


def test_quita_la_carpeta_maraton_inventada():
    edits = llm.builder(responde("maratón/suma_numeros.py", "test_suma.py"))(contexto())

    assert [e.path for e in edits] == ["suma_numeros.py", "test_suma.py"]


def test_respeta_una_carpeta_maraton_de_verdad():
    for ctx in (contexto(tarea="arregla maraton/ritmo.py"), contexto(archivos={"maraton/ritmo.py": ""})):
        assert llm.builder(responde("maraton/ritmo.py"))(ctx)[0].path == "maraton/ritmo.py"


def test_un_numero_no_es_una_tarea(tmp_path, monkeypatch):
    monkeypatch.setattr(comandos.trabajo, "comprobar_carpeta", lambda carpeta: tmp_path)

    salida = comandos.hacer("1", None, tmp_path, None, None, None, None)

    assert "no describe una tarea" in salida


def test_el_plan_no_deja_pasos_que_solo_escriben_pruebas():
    respuesta = ("1. Crear la función `suma(a, b)`.\n2. Escribir la prueba `test_suma_cero`.\n"
                 "3. Escribe una prueba para `suma(1, 2)`.\n")

    assert llm.planner(lambda p: respuesta)("crea suma") == ["Crear la función `suma(a, b)`."]


def test_una_tarea_de_solo_pruebas_conserva_sus_pasos():
    respuesta = "1. Escribir pruebas de leer().\n2. Escribir pruebas de guardar().\n"

    assert len(llm.planner(lambda p: respuesta)("escribe las pruebas que faltan")) == 2
