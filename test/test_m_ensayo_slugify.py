"""El ensayo del 2-dic (03_slugify, 0 de 13 pasos) con modelo simulado: el plan es el que escribió el 7B.

Su primer paso no tenía nada que probar, así que cada intento terminaba en "no tests ran"."""
import json
from pathlib import Path

import pytest

from core.maraton import Marathon, llm

TAREA = json.loads((Path(__file__).parent / "manual" / "check_m_tasks" / "03_slugify.json")
                   .read_text(encoding="utf-8"))

PLAN_DEL_7B = """1. Verifica si el archivo `texto_util.py` existe. Si no existe, crea el archivo `texto_util.py` en el directorio actual.
2. Asegúrate de que el archivo `texto_util.py` esté vacío. Si no está vacío, realiza una copia de seguridad y luego vacía el archivo.
3. Define la función `slugify(texto)` dentro de `texto_util.py`.
4. Implementa el paso de convertir el texto a minúsculas.
5. Implementa la eliminación de tildes usando un diccionario de sustituciones.
6. Implementa la eliminación de signos de puntuación usando `str.translate` y `str.maketrans`.
7. Implementa el reemplazo de espacios por guiones.
8. Implementa la eliminación de guiones dobles usando un bucle y `str.replace`.
9. Implementa la eliminación de guiones al principio usando `str.lstrip`.
10. Implementa la eliminación de guiones al final usando `str.rstrip`.
11. Escribe la función de prueba `test_slugify_básico` en `test_slugify.py`.
12. Escribe la función de prueba `test_slugify_espacios_multiples` en `test_slugify.py`.
13. Ejecuta los tests con `pytest` para verificar que pasan.
"""

CON_PRUEBA = """=== ARCHIVO: test_slugify.py ===
from texto_util import slugify


def test_slugify():
    assert slugify("Hola Mundo") == "hola-mundo"
=== FIN ===
=== ARCHIVO: texto_util.py ===
def capitalizar_palabras(texto):
    return " ".join(p.capitalize() for p in texto.split())


def slugify(texto):
    return "-".join(texto.lower().split())
=== FIN ===
"""

SIN_PRUEBA = "=== ARCHIVO: texto_util.py ===\n=== FIN ===\n"


def modelo(prompt):
    """Como el 7B del ensayo: a un paso sin nada que programar responde sin prueba."""
    if prompt.startswith("Divide esta tarea"):
        return PLAN_DEL_7B
    paso = prompt.split("(el que toca ahora):", 1)[1].split("\n")[1]
    return SIN_PRUEBA if paso.startswith(("Verifica", "Asegúrate")) else CON_PRUEBA


def test_el_plan_del_ensayo_queda_en_un_paso():
    pasos = llm.planner(modelo)(TAREA["prompt"])

    assert pasos == ["Haz toda la tarea en este paso: slugify() y su prueba."]


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_el_ensayo_termina_con_exito(tmp_path):
    m = Marathon(tmp_path / "sb", llm.builder(modelo), planner=llm.planner(modelo), planner_local=True,
                 splitter=llm.splitter(modelo), lessons_dir=tmp_path / "l", ask=lambda *a: ("sí", "texto"),
                 log=lambda m: None)

    r = m.run(TAREA["titulo"], TAREA["prompt"], files=TAREA["archivos_iniciales"])

    assert (r.motivo_fin, r.pasos_ok, r.pasos_total, r.pasos_usados) == ("exito", 1, 1, 1)


def test_el_divisor_no_parte_una_sola_funcion():
    partir = llm.splitter(lambda p: "1. Verifica si `texto_util.py` existe.\n"
                                    "2. Asegúrate de que `texto_util.py` esté vacío.\n"
                                    "3. Implementa las minúsculas.")

    assert len(partir("Haz toda la tarea en este paso: slugify() y su prueba.", "no tests ran")) < 2


def test_los_pasos_sin_codigo_se_quitan_aunque_no_haya_funcion():
    respuesta = ("1. Verifica si el archivo ventas.csv existe.\n2. Asegúrate de que la carpeta esté vacía.\n"
                 "3. Crear totales.py.\n4. Verificar que totales.py sume por mes.")

    assert llm.planner(lambda p: respuesta)("crea totales.py") == [
        "Crear totales.py.", "Verificar que totales.py sume por mes."]


def test_dos_funciones_en_la_tarea_no_se_juntan():
    respuesta = "1. Crear sumar(a, b).\n2. Crear restar(a, b)."

    assert len(llm.planner(lambda p: respuesta)("crea sumar(a, b) y restar(a, b)")) == 2


def test_una_funcion_nueva_en_el_plan_no_se_pierde():
    respuesta = "1. Crear sumar(a, b).\n2. Crear restar(a, b)."

    assert len(llm.planner(lambda p: respuesta)("crea sumar(a, b) y su contraria")) == 2
