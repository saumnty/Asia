"""B3: un "no" a pytest para a M, retomar descarta lo no probado, y el diff trae solo lo probado.
Todo en tmp_path; las pruebas del sandbox corren con la guardia real."""
import pytest

from core.maraton import Edit, Marathon

CALC = "def suma(a, b):\n    return a + b\n"
PRUEBA = "from calc import suma\n\n\ndef test_suma():\n    assert suma(2, 3) == 5\n"
BIEN = [Edit("calc.py", CALC), Edit("test_calc.py", PRUEBA)]


def contar(respuesta):
    preguntas = []

    def ask(pregunta, detalle=""):
        preguntas.append((pregunta, detalle))
        return None if respuesta is None else (respuesta, "texto")

    return preguntas, ask


class Constructor:
    def __init__(self, *respuestas):
        self.respuestas, self.llamadas = list(respuestas), 0

    def __call__(self, contexto):
        self.llamadas += 1
        return self.respuestas.pop(0) if self.respuestas else []


@pytest.mark.parametrize("respuesta", ["no", None])
def test_un_no_a_pytest_para_sin_reintentar_ni_volver_a_preguntar(tmp_path, respuesta):
    preguntas, ask = contar(respuesta)
    builder = Constructor(BIEN, BIEN, BIEN)
    divididos = []
    maraton = Marathon(tmp_path / "sb", builder, ask=ask, splitter=lambda p, e: divididos.append(p) or ["a", "b"],
                       lessons_dir=tmp_path / "l", log=lambda m: None)

    resultado = maraton.run("x", "x", pasos=["suma"])

    assert resultado.motivo_fin == "permiso_negado" and not resultado.exito
    assert builder.llamadas == 1 and len(preguntas) == 1 and divididos == []
    assert not (tmp_path / "sb" / "calc.py").exists()            # lo no probado se revirtió


def test_la_pregunta_dice_que_se_prueba_y_como_seguir(tmp_path):
    preguntas, ask = contar("no")
    maraton = Marathon(tmp_path / "sb", Constructor(BIEN), ask=ask, lessons_dir=tmp_path / "l",
                       log=lambda m: None, retomar_con="/m retomar abc")

    maraton.run("x", "x", pasos=["suma"])

    detalle = preguntas[0][1]
    assert "Cambios sin probar: calc.py, test_calc.py" in detalle and "/m retomar abc" in detalle


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_retomar_descarta_lo_que_quedo_sin_probar(tmp_path):
    class Cortada(BaseException):
        pass

    def cortar(pregunta, detalle=""):
        raise Cortada()                       # como la sesión al olvidar la pregunta: el hilo se deshace

    sandbox = tmp_path / "sb"
    primera = Marathon(sandbox, Constructor([Edit("colado.py", "X = 1\n"), *BIEN]), ask=cortar,
                       lessons_dir=tmp_path / "l", log=lambda m: None)

    with pytest.raises(Cortada):
        primera.run("x", "x", pasos=["suma"])

    assert (sandbox / "colado.py").exists()
    segunda = Marathon(sandbox, Constructor(BIEN), ask=lambda q, d="": ("sí", "texto"),
                       lessons_dir=tmp_path / "l", log=lambda m: None)

    assert segunda.run("x", "x").exito
    assert not (sandbox / "colado.py").exists()


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_un_paso_con_push_no_se_toma_por_git_push(tmp_path):
    maraton = Marathon(tmp_path / "sb", Constructor(BIEN), ask=lambda q, d="": ("sí", "texto"),
                       lessons_dir=tmp_path / "l", log=lambda m: None)

    resultado = maraton.run("Pila", "x", pasos=["Pila con git push y pop"])

    assert resultado.exito, resultado.reporte


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_el_diff_trae_solo_lo_probado_y_sin_plan(tmp_path):
    sandbox = tmp_path / "sb"
    maraton = Marathon(sandbox, Constructor(BIEN, [Edit("malo.py", "Y = 1\n")], [], []), max_builder_calls=2,
                       ask=lambda q, d="": ("sí", "texto"), lessons_dir=tmp_path / "l", log=lambda m: None)
    maraton.prepare({"LEEME.md": "hola\n"})
    base = maraton.head()
    respuestas = iter(["sí", "no"])
    maraton.ask = lambda q, d="": (next(respuestas), "texto")

    resultado = maraton.run("x", "x", pasos=["suma", "otro"])
    diff = maraton.diff(base)

    assert resultado.pasos_ok == 1
    assert "+++ b/calc.py" in diff and "+++ b/test_calc.py" in diff
    assert "malo.py" not in diff and "PLAN.md" not in diff and "LEEME.md" not in diff


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_diff_sin_archivos_iniciales_parte_del_arbol_vacio(tmp_path):
    maraton = Marathon(tmp_path / "sb", Constructor(BIEN), ask=lambda q, d="": ("sí", "texto"),
                       lessons_dir=tmp_path / "l", log=lambda m: None)
    maraton.prepare({})
    base = maraton.head()

    assert maraton.diff(base) == ""
    assert maraton.run("x", "x", pasos=["suma"]).exito
    assert "+++ b/calc.py" in maraton.diff(base)
