"""Revisión de Opus sobre D3 (f6b820b) y los arreglos de pip-audit (ab687c7). Todo en tmp_path."""
import os
import shlex
import subprocess

import pytest

from core.laboratorio import adaptadores as lab
from core.permissions import PermissionEngine
from tools.run_command import paquetes_a_instalar

POR_NOMBRE = {a.nombre: a for a in lab.ADAPTADORES}
MALO = 'import subprocess\nsubprocess.call("ls", shell=True)\n'


def escribir(raiz, relativa, texto=MALO):
    archivo = raiz / relativa
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(texto, encoding="utf-8")


def correr_bandit(tmp_path, repo):
    adaptador = POR_NOMBRE["bandit"]
    if not adaptador.instalada(repo):
        pytest.skip("bandit no está instalado")
    motor = PermissionEngine(folders=[repo], project_root=tmp_path / "asia", audit_path=tmp_path / "b.jsonl",
                             config_path=tmp_path / "p.json")
    alcances = {}
    hallazgos, nota = adaptador.fijado(repo).correr(repo, motor, lambda p, d="": ("sí", "texto"), timeout=150,
                                                    alcances=alcances)
    return {h.archivo for h in hallazgos}, nota, alcances.get("bandit", "")


@pytest.mark.parametrize("rara, codigo", [
    (",", "src/evil.py"),              # -x partido por comas daba "./" y no se revisaba nada
    ("src,z", "src/evil.py"),          # se callaba todo src/
    ("[a-c]", "b/venv/evil.py"),       # el comodín se llevaba b/venv, que no es un entorno
])
def test_el_nombre_de_una_carpeta_no_cambia_lo_que_bandit_revisa(tmp_path, rara, codigo):
    repo = tmp_path / "repo"
    escribir(repo, codigo)
    escribir(repo, f"{rara}/venv/pyvenv.cfg", "home = x\n")
    escribir(repo, f"{rara}/venv/dentro.py")

    archivos, nota, _ = correr_bandit(tmp_path, repo)

    assert nota == "" and archivos == {f"./{codigo}"}


def test_bandit_mira_las_carpetas_con_punto_y_las_que_parecen_de_git(tmp_path):
    repo = tmp_path / "repo"
    suyas = {".github/x.py", ".tox/y.py", "venv/z.py", "raiz.py"}
    for relativa in suyas:
        escribir(repo, relativa)

    archivos, nota, _ = correr_bandit(tmp_path, repo)

    assert nota == "" and archivos == {f"./{r}" for r in suyas}


def union(enlace, destino):
    if os.name != "nt":
        os.symlink(destino, enlace, target_is_directory=True)
        return
    subprocess.run(["cmd", "/c", "mklink", "/J", str(enlace), str(destino)], check=True, capture_output=True)


def test_bandit_no_sigue_una_union_hacia_fuera_y_el_informe_la_nombra(tmp_path):
    repo = tmp_path / "repo"
    escribir(repo, "a.py")
    escribir(tmp_path / "fuera", "secreto_ajeno.py")
    union(repo / "ext", tmp_path / "fuera")

    archivos, nota, alcance = correr_bandit(tmp_path, repo)

    assert nota == "" and archivos == {"./a.py"}
    assert "No sigo enlaces ni uniones: ext." in alcance


@pytest.mark.parametrize("nombre", ["bandit", "detect-secrets"])
def test_la_orden_no_nombra_lo_que_hay_tras_un_enlace_y_el_plan_lo_dice(tmp_path, nombre):
    repo = tmp_path / "repo"
    escribir(repo, "a.py")
    (tmp_path / "fuera").mkdir()
    union(repo / "ext", tmp_path / "fuera")

    plan = POR_NOMBRE[nombre].planear(repo)

    assert "./ext" not in shlex.split(plan.comando) and "No sigo enlaces ni uniones: ext." in plan.alcance


def test_sin_codigo_python_bandit_no_dice_limpio(tmp_path):
    escribir(tmp_path, "LEEME.md", "hola\n")

    assert isinstance(lab.planear_bandit(tmp_path), str)


def test_lo_que_ejecuta_codigo_del_repo_corre_despues_de_todo_lo_demas():
    assert [a.nombre for a in lab.ADAPTADORES][-2:] == ["mypy", "hypothesis"]


@pytest.mark.parametrize("nombre, carpeta", [("mypy", "site-packages"), ("mypy", "empiezan por «.»"),
                                             ("ruff", "site-packages")])
def test_el_alcance_dice_lo_que_la_herramienta_se_salta_sola(nombre, carpeta):
    assert carpeta in POR_NOMBRE[nombre].alcance


@pytest.mark.parametrize("orden", [
    "pip3.exe install x", "pip3.11 install x", "pip3.11.exe install x", "PIP.EXE install x",
    "python3.11 -m pip install x", "python3.11.exe -I -m pip install x", "pythonw -m pip install x",
    ".venv/Scripts/pip3.11.exe install x",
])
def test_las_variantes_con_version_tambien_son_una_instalacion(orden):
    assert paquetes_a_instalar(orden.split()) == ["x"]


@pytest.mark.parametrize("orden", ["pipdeptree install x", "pip-audit install x", "python3.11 install.py x",
                                   "pytest install"])
def test_lo_que_no_es_pip_no_cuenta_como_instalacion(orden):
    assert paquetes_a_instalar(orden.split()) is None


def test_ningun_nombre_de_archivo_cae_en_el_x_fijo_de_bandit(tmp_path):
    """El -x también se compara como trozo de la ruta: con "__pycache__" se callaban estos dos."""
    repo = tmp_path / "repo"
    suyos = {"x__pycache__y.py", "sub/__pycache__.py"}
    for relativa in suyos:
        escribir(repo, relativa)

    archivos, nota, _ = correr_bandit(tmp_path, repo)

    assert nota == "" and archivos == {f"./{r}" for r in suyos}
