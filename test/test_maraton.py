import subprocess

import pytest

from core.maraton import Edit, Marathon, Plan
from core.maraton.plan import HECHO, PARADO, Step, add_note, read_notes
from core.permissions import PermissionEngine, Request
from core.permissions import audit

# B1.2: las pruebas de M preguntan cada vez; este ask falso dice sí SOLO a ejecutar pruebas (lo demás, sin respuesta).
SI_PRUEBAS = lambda pregunta, detalle="": ("sí", "texto") if "Pregunto cada vez." in pregunta else None

TEST_SUMA = "from calc import suma\n\n\ndef test_suma():\n    assert suma(2, 3) == 5\n"
TEST_RESTA = "from calc import resta\n\n\ndef test_resta():\n    assert resta(5, 3) == 2\n"
CALC_SUMA = "def suma(a, b):\n    return a + b\n"
CALC_AMBAS = CALC_SUMA + "\n\ndef resta(a, b):\n    return a - b\n"
CALC_MAL = "def suma(a, b):\n    return a - b\n"


def scripted(*answers):
    """Constructor falso: cada llamada devuelve la siguiente lista de ediciones."""
    calls = []
    queue = list(answers)

    def builder(context):
        calls.append(context)
        return queue.pop(0) if queue else []

    builder.calls = calls
    return builder


def git_log(folder):
    done = subprocess.run(["git", "log", "--format=%s"], cwd=folder, capture_output=True, text=True)
    return done.stdout.splitlines()


def tracked(folder):
    done = subprocess.run(["git", "ls-files"], cwd=folder, capture_output=True, text=True)
    return set(done.stdout.split())


# ---------------------------------------------------------------- PLAN.md

def test_plan_ida_y_vuelta(tmp_path):
    plan = Plan("Calc", "Haz una calculadora.\nCon dos funciones.",
                [Step("suma", HECHO), Step("resta"), Step("división", PARADO, "escalera agotada")])
    plan.save(tmp_path)
    loaded = Plan.load(tmp_path)
    assert loaded == plan
    assert loaded.next_pending() == 1 and loaded.done == 1
    assert "- [!] 3. división (parado: escalera agotada)" in (tmp_path / "PLAN.md").read_text(encoding="utf-8")


def test_plan_sin_pasos_es_error():
    with pytest.raises(ValueError):
        Plan.parse("# PLAN · x\n\nnada")


def test_notas(tmp_path):
    assert read_notes(tmp_path) == ""
    add_note(tmp_path, "uno")
    add_note(tmp_path, "dos")
    assert read_notes(tmp_path) == "# NOTAS\n\nuno\n\ndos\n"


# ---------------------------------------------------------------- el ciclo

@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_tarea_completa_con_commits_y_leccion(tmp_path):
    builder = scripted([Edit("calc.py", CALC_SUMA), Edit("test_suma.py", TEST_SUMA)],
                       [Edit("calc.py", CALC_AMBAS), Edit("test_resta.py", TEST_RESTA)])
    m = Marathon(tmp_path / "sb", builder, lessons_dir=tmp_path / "lecciones", ask=SI_PRUEBAS)
    result = m.run("Calculadora", "Suma y resta.", pasos=["suma", "resta"])

    assert result.exito and result.motivo_fin == "exito"
    assert (result.pasos_ok, result.pasos_total, result.fraccion) == (2, 2, 1.0)
    assert result.pasos_usados == 2 and result.ultimo_ok == "resta"
    assert git_log(tmp_path / "sb") == ["M: tarea terminada (sin PLAN.md ni NOTAS.md)", "M paso 2: resta",
                                        "M paso 1: suma", "M: plan"]
    assert not (tmp_path / "sb" / "PLAN.md").exists() and not (tmp_path / "sb" / "NOTAS.md").exists()
    assert "PLAN.md" not in tracked(tmp_path / "sb")

    lesson = result.leccion.read_text(encoding="utf-8").splitlines()
    assert lesson[0] == "# Lección M · Calculadora" and len(lesson) <= 20
    assert builder.calls[1].numero == 2 and "calc.py" in builder.calls[1].archivos


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_plan_va_en_el_mismo_commit_que_el_codigo(tmp_path):
    builder = scripted([Edit("calc.py", CALC_SUMA), Edit("test_suma.py", TEST_SUMA)], [])
    m = Marathon(tmp_path / "sb", builder, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    m.run("Calc", "x", pasos=["suma", "resta"])
    files = subprocess.run(["git", "show", "--name-only", "--format=", "HEAD~0"], cwd=tmp_path / "sb",
                           capture_output=True, text=True).stdout.split()
    first_step = subprocess.run(["git", "log", "--format=%h", "--grep", "M paso 1"], cwd=tmp_path / "sb",
                                capture_output=True, text=True).stdout.split()[0]
    files = subprocess.run(["git", "show", "--name-only", "--format=", first_step], cwd=tmp_path / "sb",
                           capture_output=True, text=True).stdout.split()
    assert set(files) == {"PLAN.md", "calc.py", "test_suma.py"}


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_fallo_se_revierte_y_se_anota(tmp_path):
    builder = scripted([Edit("calc.py", CALC_MAL), Edit("test_suma.py", TEST_SUMA)],
                       [Edit("calc.py", CALC_SUMA), Edit("test_suma.py", TEST_SUMA)])
    m = Marathon(tmp_path / "sb", builder, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    result = m.run("Calc", "x", pasos=["suma"])

    assert result.exito and result.pasos_usados == 2 and result.ayudas == ["reintento"]
    assert "Falló el intento anterior" in builder.calls[1].pistas[0]
    assert "calc.py" not in builder.calls[1].archivos   # el intento malo se revirtió
    assert "Fallos:" in result.leccion.read_text(encoding="utf-8")


def test_escalera_completa_y_parar_con_reporte(tmp_path):
    seen = []

    def library(step, error):
        seen.append("biblioteca")
        return "usa return a + b"

    def splitter(step, error):
        seen.append("dividir")
        return []

    builder = scripted(*[[Edit("calc.py", CALC_MAL), Edit("test_suma.py", TEST_SUMA)]] * 10)
    m = Marathon(tmp_path / "sb", builder, library=library, splitter=splitter, strong=lambda *a: "x",
                 lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    result = m.run("Calc", "x", pasos=["suma", "resta"])

    assert not result.exito and result.motivo_fin == "escalera_agotada"
    assert result.pasos_usados == 4                     # 3 reintentos + 1 con la biblioteca
    assert seen == ["biblioteca", "dividir"]
    assert "De la biblioteca: usa return a + b" in builder.calls[-1].pistas
    report = (tmp_path / "sb" / "REPORTE_M.md").read_text(encoding="utf-8")
    assert "Hasta dónde llegó: 0 de 2 pasos (0%)" in report
    assert Plan.load(tmp_path / "sb").pasos[0].estado == PARADO
    assert (tmp_path / "sb" / "NOTAS.md").exists()


def test_modelo_fuerte_sin_nadie_presente_se_niega(tmp_path):
    strong_calls = []
    builder = scripted(*[[Edit("calc.py", CALC_MAL), Edit("test_suma.py", TEST_SUMA)]] * 5)
    # B3: sin respuesta a pytest M para; aquí las pruebas sí se permiten y lo que queda sin respuesta es el envío.
    solo_pruebas = lambda q, d: ("sí", "texto") if "Pregunto cada vez." in q else None
    m = Marathon(tmp_path / "sb", builder, strong=lambda *a: strong_calls.append(a) or "pista",
                 strong_name="Claude", lessons_dir=tmp_path / "l", ask=solo_pruebas)
    m.run("Calc", "x", pasos=["suma"])

    assert strong_calls == []
    sends = [e for e in audit.recent_entries(limit=0) if e["herramienta"] == "proveedor"]
    assert sends[-1]["decision"] == "preguntar→no" and sends[-1]["decidio"] == "sin-respuesta"


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_modelo_fuerte_con_permiso(tmp_path):
    asked = []

    def ask(question, detail):
        asked.append(question)
        return "sí", "texto"

    builder = scripted(*[[Edit("calc.py", CALC_MAL), Edit("test_suma.py", TEST_SUMA)]] * 3,
                       [Edit("calc.py", CALC_SUMA), Edit("test_suma.py", TEST_SUMA)])
    m = Marathon(tmp_path / "sb", builder, strong=lambda step, error, notes: "suma, no restes",
                 strong_name="Claude", ask=ask, lessons_dir=tmp_path / "l")
    result = m.run("Calc", "x", pasos=["suma"])

    assert result.exito and "fuerte" in result.ayudas
    assert [q for q in asked if "Pregunto cada vez." not in q] == ["Esto no se puede deshacer. M pide: ¿Lo envío a Claude?"]
    assert len([q for q in asked if "Pregunto cada vez." in q]) == 4      # B1.2: una pregunta por cada corrida de pruebas
    assert "Del Claude: suma, no restes" in builder.calls[-1].pistas


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_dividir_un_paso(tmp_path):
    builder = scripted(*[[Edit("calc.py", CALC_MAL), Edit("test_suma.py", TEST_SUMA)]] * 3,
                       [Edit("calc.py", CALC_SUMA), Edit("test_suma.py", TEST_SUMA)],
                       [Edit("calc.py", CALC_AMBAS), Edit("test_resta.py", TEST_RESTA)])
    m = Marathon(tmp_path / "sb", builder, splitter=lambda s, e: ["solo suma", "solo resta"],
                 lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    result = m.run("Calc", "x", pasos=["suma y resta"])
    assert result.exito and result.pasos_total == 2 and "dividir" in result.ayudas


def test_tope_de_intentos(tmp_path):
    builder = scripted(*[[Edit("calc.py", CALC_MAL), Edit("test_suma.py", TEST_SUMA)]] * 5)
    m = Marathon(tmp_path / "sb", builder, max_builder_calls=2, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    result = m.run("Calc", "x", pasos=["suma"])
    assert result.motivo_fin == "tope_pasos" and result.pasos_usados == 2


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_retomar_desde_el_plan(tmp_path):
    first = scripted([Edit("calc.py", CALC_SUMA), Edit("test_suma.py", TEST_SUMA)])
    m = Marathon(tmp_path / "sb", first, max_builder_calls=1, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    assert m.run("Calc", "x", pasos=["suma", "resta"]).motivo_fin == "tope_pasos"

    second = scripted([Edit("calc.py", CALC_AMBAS), Edit("test_resta.py", TEST_RESTA)])
    result = Marathon(tmp_path / "sb", second, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS).run("Calc", "x")
    assert result.exito and result.pasos_ok == 2 and len(second.calls) == 1


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_planner_da_los_pasos(tmp_path):
    builder = scripted([Edit("calc.py", CALC_SUMA), Edit("test_suma.py", TEST_SUMA)])
    m = Marathon(tmp_path / "sb", builder, planner=lambda task: ["suma"], planner_local=True,
                 lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    assert m.run("Calc", "x").exito


def test_sin_pasos(tmp_path):
    result = Marathon(tmp_path / "sb", scripted(), lessons_dir=tmp_path / "l", ask=SI_PRUEBAS).run("Calc", "x")
    assert result.motivo_fin == "error" and "sin pasos" in result.reporte


# ---------------------------------------------------------------- límites del sandbox

@pytest.mark.parametrize("path", ["../fuera.py", "PLAN.md", "NOTAS.md", ".git/config"])
def test_no_escribe_fuera_ni_lo_de_m(tmp_path, path):
    builder = scripted(*[[Edit(path, "x = 1\n")]] * 3)
    m = Marathon(tmp_path / "sb", builder, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    result = m.run("Calc", "x", pasos=["algo"])
    assert not result.exito
    assert not (tmp_path / "fuera.py").exists()


def test_no_escribe_fuera_aunque_digan_que_si(tmp_path):
    builder = scripted(*[[Edit(str(tmp_path / "fuera.py"), "x = 1\n")]] * 3)
    m = Marathon(tmp_path / "sb", builder, ask=lambda q, d: ("sí", "texto"), lessons_dir=tmp_path / "l")
    m.run("Calc", "x", pasos=["algo"])
    assert not (tmp_path / "fuera.py").exists()


def test_politica_del_motor_gana_dentro_del_sandbox(tmp_path):
    builder = scripted(*[[Edit(".env", "CLAVE=1\n")]] * 3)
    m = Marathon(tmp_path / "sb", builder, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    m.run("Calc", "x", pasos=["algo"])
    assert not (tmp_path / "sb" / ".env").exists()
    assert any(e["regla"] == "secretos" for e in audit.recent_entries(limit=0))


def test_reglas_del_sandbox_no_salen_al_motor_de_asia(tmp_path):
    engine = PermissionEngine(folders=[tmp_path], mode="local")
    m = Marathon(tmp_path / "sb", scripted(), engine=engine, ask=lambda q, d: None, lessons_dir=tmp_path / "l")
    assert engine.check(Request("comando", "ejecutar", "git reset --hard HEAD")).efecto == "preguntar"
    assert engine.check(Request("archivo", "escribir", "core/x.py", existe=True)).efecto == "preguntar"
    assert engine.rules == []
    assert m.engine.mode == "local" and m.engine.session == engine.session and m.engine.folders == [m.sandbox]
    assert m.engine.check(Request("archivo", "escribir", "x.py", existe=True)).efecto == "libre"


def test_bitacora_marca_origen_m(tmp_path):
    builder = scripted([Edit("calc.py", CALC_SUMA), Edit("test_suma.py", TEST_SUMA)])
    Marathon(tmp_path / "sb", builder, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS).run("Calc", "x", pasos=["suma"])
    entries = audit.recent_entries(limit=0)
    assert entries and all(e["origen"] == "M" for e in entries)
    assert {e["decision"] for e in entries} == {"permitir", "preguntar→si"}          # B1.2: las pruebas preguntan
    assert [e["herramienta"] for e in entries if e["decision"] == "preguntar→si"] == ["pruebas-aisladas-m"]
