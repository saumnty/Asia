"""El Laboratorio respeta el .bandit de la raíz (exclude y skips), solo con rutas sencillas y códigos B###."""
import importlib.util
import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from core.laboratorio import adaptadores as a

RAIZ = Path(__file__).resolve().parent.parent
CODIGO_MALO = "import subprocess\nsubprocess.call('x', shell=True)\nassert True\n"


def repo_de(tmp_path, bandit=None, carpetas=("core", "test", "scripts/b8", "logs")):
    for carpeta in carpetas:
        (tmp_path / carpeta).mkdir(parents=True, exist_ok=True)
        (tmp_path / carpeta / "m.py").write_text(CODIGO_MALO, encoding="utf-8")
    if bandit is not None:
        (tmp_path / ".bandit").write_text(bandit, encoding="utf-8")
    return tmp_path


def test_el_bandit_de_la_raiz_excluye_lo_del_triage_y_no_salta_pruebas():
    excluidas, saltadas, malas = a.config_bandit(RAIZ)

    assert {"test", "logs", "data"} <= set(excluidas) and malas == 0
    assert saltadas == []                       # B404, B603, B607… se quedan: dicen dónde se lanzan subprocesos


def test_sin_bandit_todo_como_antes(tmp_path):
    repo = repo_de(tmp_path)

    plan = a.planear_bandit(repo)

    assert plan.comando.startswith("bandit -f json -q -x '<>' --ini ") and "./test" in plan.comando
    assert "Respeté" not in plan.alcance


def test_exclude_quita_las_rutas_y_lo_dice_en_el_alcance(tmp_path):
    repo = repo_de(tmp_path, "[bandit]\nexclude = ./test,./logs\nskips = B101,b404\n")

    plan = a.planear_bandit(repo)

    assert " -s B101,B404 -r " in plan.comando
    assert "-x '<>' " in plan.comando and "/*" not in plan.comando      # ningún nombre del repo va a -x
    revisadas = shlex.split(plan.comando)[shlex.split(plan.comando).index("-r") + 1:]
    assert "./core" in revisadas and "./test" not in revisadas and "./logs" not in revisadas
    assert "sin revisar ./test, ./logs" in plan.alcance and "B101, B404".replace(" ", "") in plan.alcance.replace(" ", "")


@pytest.mark.parametrize("malo", ["../fuera", "/abs", "C:/x", "a/../b", "*.py", "x;y", "$(x)", "a b\nc"])
def test_las_entradas_que_no_son_una_ruta_sencilla_se_ignoran_y_se_cuentan(tmp_path, malo):
    texto = "[bandit]\nexclude = ./test,%s\nskips = ; rm\n" % malo.replace("\n", "")
    repo = repo_de(tmp_path, texto)

    excluidas, saltadas, malas = a.config_bandit(repo)

    assert "test" in excluidas and saltadas == [] and malas >= 1
    assert all(".." not in e and not e.startswith(("/", "*")) for e in excluidas)
    assert "Ignoré" in a.planear_bandit(repo).alcance


def test_un_bandit_ilegible_enorme_o_enlace_no_se_usa(tmp_path):
    repo = repo_de(tmp_path)
    (repo / ".bandit").write_bytes(b"\xff\xfe[bandit\nexclude")
    assert a.config_bandit(repo) == ([], [], 0)

    (repo / ".bandit").write_text("[bandit]\nexclude = ./core\n" + "# x\n" * 20000, encoding="utf-8")
    assert a.config_bandit(repo) == ([], [], 0)

    (repo / ".bandit").write_text("[otra]\nexclude = ./core\n", encoding="utf-8")
    assert a.config_bandit(repo) == ([], [], 0)


def test_si_todo_el_codigo_esta_excluido_no_hay_falso_limpio(tmp_path):
    repo = repo_de(tmp_path, "[bandit]\nexclude = ./core,./test,./scripts,./logs\n", carpetas=("core", "test"))

    resultado = a.planear_bandit(repo)

    assert isinstance(resultado, str) and "excluye el .bandit" in resultado       # no se corre: queda desconocido


@pytest.mark.skipif(importlib.util.find_spec("bandit") is None, reason="bandit no instalado")
def test_bandit_de_verdad_no_ve_lo_excluido_ni_dentro_de_una_carpeta_entera(tmp_path):
    repo = repo_de(tmp_path, "[bandit]\nexclude = ./test,./scripts/b8\nskips = B101\n")
    partes = shlex.split(a.planear_bandit(repo).comando)
    orden = [sys.executable, "-m", "bandit", *partes[1:]]

    salida = subprocess.run(orden, cwd=repo, capture_output=True, text=True, timeout=120).stdout
    hallados = {(r["filename"].replace("\\", "/").removeprefix("./"), r["test_id"]) for r in json.loads(salida)["results"]}

    assert ("core/m.py", "B602") in hallados and ("logs/m.py", "B602") in hallados
    assert not any(f.startswith(("test/", "scripts/b8/")) for f, _ in hallados)
    assert not any(t == "B101" for _, t in hallados)


def test_una_excluida_corta_no_salta_otras_rutas_por_subcadena(tmp_path):
    repo = repo_de(tmp_path, "[bandit]\nexclude = t\n")
    (repo / "tools").mkdir()
    (repo / "tools" / "m.py").write_text(CODIGO_MALO, encoding="utf-8")

    plan = a.planear_bandit(repo)
    revisadas = shlex.split(plan.comando)[shlex.split(plan.comando).index("-r") + 1:]

    assert "./tools" in revisadas and "-x '<>'" in plan.comando.replace('"', "'") or "<>" in plan.comando
    assert "./t," not in plan.comando and "./t/*" not in plan.comando


def test_una_excluida_dentro_de_una_carpeta_la_cambia_por_sus_hijos(tmp_path):
    repo = repo_de(tmp_path, "[bandit]\nexclude = scripts/b8\n")
    (repo / "scripts" / "b8").mkdir(parents=True, exist_ok=True)
    (repo / "scripts" / "b8" / "m.py").write_text(CODIGO_MALO, encoding="utf-8")
    (repo / "scripts" / "otro").mkdir()
    (repo / "scripts" / "otro" / "m.py").write_text(CODIGO_MALO, encoding="utf-8")

    plan = a.planear_bandit(repo)
    revisadas = shlex.split(plan.comando)[shlex.split(plan.comando).index("-r") + 1:]

    assert "./scripts" not in revisadas and "./scripts/otro" in revisadas and "./scripts/b8" not in revisadas


def test_bandit_usa_un_ini_propio_vacio_y_no_el_de_una_subcarpeta(tmp_path):
    repo = repo_de(tmp_path)
    (repo / "core" / ".bandit").write_text("[bandit]\nskips = B602,B101\n", encoding="utf-8")

    plan = a.planear_bandit(repo)

    assert "--ini " in plan.comando and plan.archivos and plan.archivos[0][1].startswith("[bandit]")
    assert Path(plan.archivos[0][0]).as_posix() in plan.comando
