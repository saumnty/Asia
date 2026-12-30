"""M rechaza el intento que borra una función o clase que ya existía y que ninguna prueba usa."""

import pytest

from core.maraton import Edit, Marathon
from core.maraton import llm

SI_PRUEBAS = lambda pregunta, detalle="": ("sí", "texto") if "Pregunto cada vez." in pregunta else None

INICIAL = "def capitalizar(t):\n    return t.title()\n\n\nclass Caja:\n    pass\n"
NUEVA = "def doble(x):\n    return x * 2\n"
TEST = "from util import doble\n\n\ndef test_doble():\n    assert doble(2) == 4\n"


def corrida(tmp_path, tarea, *respuestas, files=None):
    cola, contextos, preguntas = list(respuestas), [], []

    def builder(context):
        contextos.append(context)
        return cola.pop(0) if cola else []

    def ask(pregunta, detalle=""):
        preguntas.append(pregunta)
        return SI_PRUEBAS(pregunta, detalle)

    m = Marathon(tmp_path / "s", builder, ask=ask, max_builder_calls=len(respuestas),
                 lessons_dir=tmp_path / "lecciones", log=lambda _: None)
    result = m.run("t", tarea, pasos=["doble"], files=files or {"util.py": INICIAL})
    return result, contextos, preguntas, (tmp_path / "s")


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_rechaza_el_borrado_y_acepta_al_conservar(tmp_path):
    result, contextos, preguntas, sandbox = corrida(
        tmp_path, "añade doble(x) a util.py",
        [Edit("test_util.py", TEST), Edit("util.py", NUEVA)],
        [Edit("test_util.py", TEST), Edit("util.py", INICIAL + "\n\n" + NUEVA)])
    assert result.exito and result.pasos_usados == 2
    assert len(preguntas) == 1          # el intento rechazado no llega a preguntar por pytest
    pista = contextos[1].pistas[0]
    assert "capitalizar (util.py)" in pista and "Caja (util.py)" in pista
    assert "def capitalizar" in (sandbox / "util.py").read_text(encoding="utf-8")


def test_borrar_el_archivo_tambien_se_rechaza(tmp_path):
    result, _, preguntas, sandbox = corrida(
        tmp_path, "añade doble(x)", [Edit("util.py", None), Edit("test_util.py", TEST)])
    assert not result.exito and not preguntas
    assert (sandbox / "util.py").read_text(encoding="utf-8") == INICIAL


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_se_puede_borrar_lo_que_la_tarea_pide(tmp_path):
    result, *_ = corrida(tmp_path, "Elimina capitalizar y Caja. Añade doble(x).",
                         [Edit("test_util.py", TEST), Edit("util.py", NUEVA)])
    assert result.exito


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_moverla_con_import_no_es_borrarla(tmp_path):
    result, *_ = corrida(tmp_path, "añade doble(x)",
                         [Edit("test_util.py", TEST), Edit("otro.py", INICIAL),
                          Edit("util.py", "from otro import Caja, capitalizar\n\n\n" + NUEVA)])
    assert result.exito


def test_si_una_prueba_la_usa_decide_pytest(tmp_path):
    previa = "from util import Caja, capitalizar\n\n\ndef test_previa():\n    assert Caja and capitalizar\n"
    result, contextos, preguntas, _ = corrida(
        tmp_path, "añade doble(x)", [Edit("test_util.py", TEST), Edit("util.py", NUEVA)],
        files={"util.py": INICIAL, "test_previa.py": previa})
    assert not result.exito and len(preguntas) == 1


def test_el_prompt_pide_conservar_lo_existente():
    assert "Conserva lo que ya existe" in llm.BUILDER_PROMPT
