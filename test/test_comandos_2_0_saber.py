"""B2, paso 3: /gastos, /saber y /arnes con el motor de la sesión. Todo en tmp_path: sin modelos ni red."""
import json

import pytest

from core import paths
from core.commands import unknown_message
from core.provenance import current_fragments, request_sources
from test_comandos_2_0_brain import brain, work  # noqa: F401 (fixtures)
from test_sesion_permisos import encender, sin_hilos
from test_confidencial import make_brain


def prohibir(**regla):
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text(json.dumps({"reglas": [{"id": "r", "efecto": "prohibido", **regla}]}),
                                      encoding="utf-8")


@pytest.mark.usefixtures("flag_apagado")
@pytest.mark.parametrize("comando", ["/gastos", "/saber fuentes", "/arnes"])
def test_sin_el_flag_no_existen(work, comando):  # noqa: F811
    assert make_brain().process(comando) == unknown_message(comando.split()[0])


def test_gastos(brain):  # noqa: F811
    assert "USD" in brain.process("/gastos")
    assert brain.process("/gastos todo") == "Uso: /gastos"


def test_saber_agrega_y_busca_con_la_etiqueta_rag(brain, work, monkeypatch):  # noqa: F811
    monkeypatch.chdir(work)
    (work / "notas").mkdir()
    (work / "notas" / "robot.md").write_text("El robot Bolitabot usa Hermite.", encoding="utf-8")

    assert brain.process("/saber agregar notas").startswith("Fuente 1:")

    with request_sources():
        assert "robot.md" in brain.process("/saber buscar Hermite")
        assert "rag" in {f.label for f in current_fragments()}

    assert brain.provider_router.history == []


@pytest.mark.parametrize("regla", [
    {"herramienta": "asia", "accion": "add_source"},
    {"herramienta": "archivo", "accion": "indexar", "objetivo": "notas/**"},
    {"herramienta": "archivo", "accion": "leer", "objetivo": "notas/**"},
])
@pytest.mark.parametrize("sub", ["agregar notas", "reindexar"])
def test_una_regla_prohibido_para_agregar_y_reindexar(brain, work, monkeypatch, regla, sub):  # noqa: F811
    monkeypatch.chdir(work)
    (work / "notas").mkdir()
    (work / "notas" / "a.md").write_text("uno", encoding="utf-8")

    if sub == "reindexar":
        brain.process("/saber agregar notas")
        (work / "notas" / "b.md").write_text("dos", encoding="utf-8")

    prohibir(**regla)

    assert brain.process("/saber " + sub).startswith("No lo hago:")
    assert "b.md" not in brain.process("/saber buscar dos")


def test_saber_fuera_de_la_carpeta_pregunta(brain, tmp_path):  # noqa: F811
    fuera = tmp_path / "otra"
    fuera.mkdir()
    (fuera / "x.md").write_text("dato de fuera", encoding="utf-8")

    assert "s/N" in brain.process(f"/saber agregar {fuera}")
    assert brain.process("sí").startswith("Fuente 1:")


EDICION = """/arnes aplicar
modulo.py
<<<<<<< BUSCAR
X = 1
=======
X = 2
>>>>>>> REEMPLAZAR
"""


@pytest.fixture
def modulo(work):  # noqa: F811
    target = work / "modulo.py"
    target.write_text("X = 1\n", encoding="utf-8")
    (work / "test_modulo.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    return target


def hasta_pytest(brain):  # noqa: F811
    """Contesta que sí a escribir y se para en la pregunta de ejecutar el código nuevo."""
    answer = brain.process(EDICION)

    for _ in range(4):
        if "codigo nuevo" in answer or not brain.pending_permiso:
            return answer
        answer = brain.process("sí")

    return answer


def test_arnes_no_deja_codigo_sin_verificar_si_no_contestas(brain, modulo):  # noqa: F811
    assert "s/N" in hasta_pytest(brain)
    assert modulo.read_text(encoding="utf-8") == "X = 2\n"

    brain.process("qué hora es")

    assert modulo.read_text(encoding="utf-8") == "X = 1\n" and sin_hilos()


def test_arnes_con_un_no_a_pytest_revierte(brain, modulo):  # noqa: F811
    hasta_pytest(brain)

    assert "Revertí" in brain.process("no")
    assert modulo.read_text(encoding="utf-8") == "X = 1\n"


def test_arnes_no_pisa_lo_que_cambio_mientras_preguntaba(brain, work):  # noqa: F811
    for name in ("a.py", "b.py"):
        (work / name).write_text("X = 1\n", encoding="utf-8")

    bloque = "{}\n<<<<<<< BUSCAR\nX = 1\n=======\nX = 2\n>>>>>>> REEMPLAZAR\n"
    pregunta = brain.process("/arnes aplicar\n" + bloque.format("a.py") + bloque.format("b.py"))
    assert "a.py" in pregunta
    (work / "b.py").write_text("Y = 9\n", encoding="utf-8")

    answer = brain.process("sí")

    assert "cambió mientras esperaba" in answer
    assert (work / "b.py").read_text(encoding="utf-8") == "Y = 9\n"
    assert (work / "a.py").read_text(encoding="utf-8") == "X = 1\n"


def test_arnes_olvidar_a_mitad_de_la_escritura_no_deja_un_lote_a_medias(brain, work):  # noqa: F811
    for name in ("a.py", "b.py"):
        (work / name).write_text("X = 1\n", encoding="utf-8")

    bloque = "{}\n<<<<<<< BUSCAR\nX = 1\n=======\nX = 2\n>>>>>>> REEMPLAZAR\n"
    brain.process("/arnes aplicar\n" + bloque.format("a.py") + bloque.format("b.py"))
    assert "b.py" in brain.process("sí")

    brain.olvidar_permiso()

    assert (work / "a.py").read_text(encoding="utf-8") == "X = 1\n" and sin_hilos()
    encender()
