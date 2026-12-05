"""M: una función y su prueba son un paso, lo decida como lo decida el modelo (respuestas grabadas)."""
import pytest

from core.maraton.llm import one_step_per_function, planner


def pasos(*lineas):
    return planner(lambda prompt: "\n".join(f"{i}. {t}" for i, t in enumerate(lineas, 1)))("tarea")


@pytest.mark.parametrize("lineas", [
    ("Crear la función slugify(texto)", "Validar la entrada de slugify()", "Probar la función"),
    ("Crear suma(a, b)", "Ejecutar las pruebas con pytest", "Guardar el archivo"),
    ("Implementar la función «es_par»", "Agregar su prueba"),
    ("Crear doble(x)", "Añadir casos negativos a doble(x)"),
])
def test_una_funcion_es_un_paso(lineas):
    resultado = pasos(*lineas)

    assert len(resultado) == 1
    assert lineas[0].rstrip(".") in resultado[0]


def test_dos_funciones_siguen_siendo_dos_pasos():
    assert pasos("Crear sumar(a, b)", "Probar la función", "Crear restar(a, b)", "Validar restar()") == [
        "Crear sumar(a, b); Probar la función", "Crear restar(a, b); Validar restar()"]


def test_lo_demas_no_se_toca():
    lineas = ["Crear Inventario con agregar() y existencias()", "Quitar unidades (si hay)", "Reporte CSV",
              "Validar los datos de entrada del reporte"]

    assert one_step_per_function(lineas) == lineas
    assert one_step_per_function([]) == []
