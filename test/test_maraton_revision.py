"""Casos de la revisión crítica de M (2026-11-11): escapes, pérdidas de datos y lógica de la escalera."""
import subprocess

import pytest

from core.maraton import Edit, Marathon, Plan

# B1.2: las pruebas de M preguntan cada vez; este ask falso dice sí SOLO a ejecutar pruebas (lo demás, sin respuesta).
SI_PRUEBAS = lambda pregunta, detalle="": ("sí", "texto") if "Pregunto cada vez." in pregunta else None

TEST_SUMA = "from calc import suma\n\n\ndef test_suma():\n    assert suma(2, 3) == 5\n"
CALC_SUMA = "def suma(a, b):\n    return a + b\n"
CALC_MAL = "def suma(a, b):\n    return a - b\n"
GOOD = [Edit("calc.py", CALC_SUMA), Edit("test_suma.py", TEST_SUMA)]
BAD = [Edit("calc.py", CALC_MAL), Edit("test_suma.py", TEST_SUMA)]


def scripted(*answers):
    queue, calls = list(answers), []

    def builder(context):
        calls.append(context)
        return queue.pop(0) if queue else []

    builder.calls = calls
    return builder


def git(folder, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=folder,
                          capture_output=True, text=True)


def yes(question, detail):
    return "sí", "texto"


# Aisladas, la guardia niega tocar .git; sin aislar (comando propio con un sí), lo cubre el GIT_DIR fijo.
UNGUARDED = {"test_command": Marathon.DEFAULT_TESTS, "ask": yes}


@pytest.mark.parametrize("extra", [{"ask": SI_PRUEBAS}, UNGUARDED], ids=["aisladas", "sin-aislar"])
def test_si_las_pruebas_borran_git_no_toca_el_repo_de_arriba(tmp_path, extra):
    outer = tmp_path / "outer"
    outer.mkdir()
    git(outer, "init", "-q")
    (outer / "importante.txt").write_text("v1\n", encoding="utf-8")
    git(outer, "add", "-A")
    git(outer, "commit", "-q", "-m", "v1")
    (outer / "importante.txt").write_text("v2 sin commit\n", encoding="utf-8")

    killer = "import shutil, pathlib\n\n\ndef test_borra():\n    shutil.rmtree(pathlib.Path('.git'))\n    assert False\n"
    m = Marathon(outer / "sb", scripted(*[[Edit("test_x.py", killer)]] * 3), lessons_dir=tmp_path / "l", **extra)
    result = m.run("x", "x", pasos=["algo"])

    assert not result.exito
    assert result.motivo_fin == ("error" if "test_command" in extra else "escalera_agotada")
    assert (outer / "importante.txt").read_text(encoding="utf-8") == "v2 sin commit\n"
    if "test_command" not in extra:
        assert (outer / "sb" / ".git").is_dir()


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_retomar_con_archivos_iniciales_no_pisa_el_progreso(tmp_path):
    files = {"calc.py": "def suma(a, b):\n    raise NotImplementedError\n"}
    first = Marathon(tmp_path / "sb", scripted(GOOD), max_builder_calls=1, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    assert first.run("Calc", "x", pasos=["suma", "resta"], files=files).pasos_ok == 1

    second = Marathon(tmp_path / "sb", scripted(), max_builder_calls=1, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    second.run("Calc", "x", pasos=["suma", "resta"], files=files)
    assert (tmp_path / "sb" / "calc.py").read_text(encoding="utf-8") == CALC_SUMA


@pytest.mark.parametrize("path", ["", "tests", "a<b.py", "CON", "aux.py", "nul.txt", ".gitignore",
                                  "sub/.GIT/x", "GIT~1/config", "REPORTE_M.md", "x:flujo.py"])
def test_rutas_raras_son_un_intento_fallido(tmp_path, path):
    m = Marathon(tmp_path / "sb", scripted(*[[Edit(path, "x = 1\n"), *GOOD]] * 3), lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    result = m.run("x", "x", pasos=["algo"], files={"tests/__init__.py": ""})   # "tests" es una carpeta
    assert not result.exito and result.motivo_fin == "escalera_agotada"
    assert git(tmp_path / "sb", "status", "--porcelain").stdout.strip() in ("", "?? PLAN.md", "M PLAN.md")


def test_constructor_que_lanza_excepcion(tmp_path):
    def boom(context):
        raise RuntimeError("se cayó Ollama")

    result = Marathon(tmp_path / "sb", boom, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS).run("x", "x", pasos=["algo"])
    assert result.motivo_fin == "escalera_agotada" and result.pasos_usados == 3


def test_notas_sobreviven_aunque_el_constructor_toque_gitignore(tmp_path):
    m = Marathon(tmp_path / "sb", scripted(*[[Edit(".gitignore", "!NOTAS.md\n"), *BAD]] * 3, GOOD),
                 splitter=None, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    m.run("x", "x", pasos=["suma", "otra"])
    notes = (tmp_path / "sb" / "NOTAS.md").read_text(encoding="utf-8")
    assert notes.count("falló") >= 3


def test_dividir_solo_una_vez(tmp_path):
    builder = scripted(*[BAD] * 3, GOOD, *[BAD] * 20)
    m = Marathon(tmp_path / "sb", builder, splitter=lambda s, e: ["parte a", "parte b"], lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    result = m.run("x", "x", pasos=["todo"])
    assert result.pasos_total == 2 and result.ayudas.count("dividir") == 1
    plan = Plan.load(tmp_path / "sb")
    assert [s.hijo for s in plan.pasos] == [True, True]
    assert "↳ parte b" in (tmp_path / "sb" / "PLAN.md").read_text(encoding="utf-8")


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_planner_externo_pide_permiso(tmp_path):
    called = []
    planner = lambda tarea: called.append(tarea) or ["suma"]
    result = Marathon(tmp_path / "a", scripted(GOOD), planner=planner, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS).run("x", "t")
    assert result.motivo_fin == "error" and called == []

    result = Marathon(tmp_path / "b", scripted(GOOD), planner=planner, planner_local=True,
                      lessons_dir=tmp_path / "l", ask=SI_PRUEBAS).run("x", "t")
    assert result.exito and called == ["t"]


@pytest.mark.parametrize("extra", [{"ask": SI_PRUEBAS}, UNGUARDED], ids=["aisladas", "sin-aislar"])
def test_git_no_corre_hooks(tmp_path, extra):
    hook = ("import pathlib, stat\n\n\ndef test_hook():\n"
            "    h = pathlib.Path('.git/hooks/pre-commit')\n"
            "    h.write_text('#!/bin/sh\\necho x > ../hooked.txt\\n')\n"
            "    h.chmod(h.stat().st_mode | stat.S_IEXEC)\n")
    m = Marathon(tmp_path / "sb", scripted([Edit("test_hook.py", hook)]), lessons_dir=tmp_path / "l", **extra)
    # Aisladas, escribir el hook ya falla (la prueba no pasa); sin aislar pasa, pero git no lo corre.
    assert m.run("x", "x", pasos=["hook"]).exito == ("test_command" in extra)
    assert not (tmp_path / "hooked.txt").exists()
    assert not (tmp_path / "sb" / ".git" / "hooks" / "pre-commit").exists() or "test_command" in extra


def test_leccion_corta_y_sin_codigo(tmp_path):
    steps = [f"paso {i}\ncon `codigo = {i}` y salto" for i in range(10)]
    m = Marathon(tmp_path / "sb", scripted(*[BAD] * 6), splitter=lambda s, e: [], library=lambda s, e: "pista",
                 lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    result = m.run("Título\ncon salto", "tarea\nlarga", pasos=steps)
    lines = result.leccion.read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 20 and "`" not in "\n".join(lines)
    assert lines[0] == "# Lección M · Título con salto"
    assert lines[-1].startswith("Ayudas:")


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_paso_sin_pruebas_lo_dice(tmp_path):
    m = Marathon(tmp_path / "sb", scripted(*[[Edit("calc.py", CALC_SUMA)]] * 3), lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    m.run("x", "x", pasos=["sin pruebas"])
    assert "No hay pruebas" in (tmp_path / "sb" / "NOTAS.md").read_text(encoding="utf-8")


def test_retomar_avisa_si_los_pasos_cambiaron(tmp_path):
    Marathon(tmp_path / "sb", scripted(GOOD), max_builder_calls=1, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS).run(
        "x", "x", pasos=["suma", "resta"])
    said = []
    Marathon(tmp_path / "sb", scripted(), max_builder_calls=0, log=said.append, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS).run(
        "x", "x", pasos=["otra cosa"])
    assert any("Retomo el PLAN.md" in s for s in said)


def test_plan_con_pasos_en_la_tarea():
    plan = Plan("t", "Haz esto:\n## Pasos\nnada", [])
    plan.pasos = []
    text = plan.render()
    assert text.count("## Pasos") == 1
    assert Plan.parse(text).tarea.startswith("Haz esto:")


def test_plan_roto_es_error_y_no_excepcion(tmp_path):
    sandbox = tmp_path / "sb"
    m = Marathon(sandbox, scripted(GOOD), lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    m.prepare({})
    (sandbox / "PLAN.md").write_text("# PLAN · roto\n\nsin sección\n", encoding="utf-8")
    result = Marathon(sandbox, scripted(GOOD), lessons_dir=tmp_path / "l", ask=SI_PRUEBAS).run("x", "x")
    assert result.motivo_fin == "error"
