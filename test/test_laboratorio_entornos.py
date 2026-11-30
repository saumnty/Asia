"""Decisión 3: una carpeta venv o .venv solo se deja fuera si es un entorno (tiene pyvenv.cfg). Sin él puede ser
código del repo y los analizadores la miran. node_modules y las cachés siguen fuera por su nombre."""
import re
from pathlib import Path

import pytest

from core.laboratorio import adaptadores as lab
from core.permissions import PermissionEngine

POR_NOMBRE = {a.nombre: a for a in lab.ADAPTADORES}
# Se forma al correr: ningún secreto falso queda escrito en el repositorio.
FALSO = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
CODIGO = f'import subprocess\nT = "{FALSO}"\nsubprocess.call("ls", shell=True)\n'
ENTORNOS = ("venv", "sub/.venv", "con espacio (x)/venv")
CODIGO_SUYO = ("sub/venv", "otro/.venv", "venvs")


@pytest.fixture
def repo(tmp_path):
    raiz = tmp_path / "repo"
    for relativa in (*ENTORNOS, *CODIGO_SUYO, "node_modules", "sub/node_modules"):
        carpeta = raiz / relativa
        carpeta.mkdir(parents=True)
        (carpeta / "a.py").write_text(CODIGO, encoding="utf-8")
    for relativa in ENTORNOS:
        (raiz / relativa / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    return raiz


def motor(tmp_path, repo):
    return PermissionEngine(folders=[repo], project_root=tmp_path / "asia", audit_path=tmp_path / "b.jsonl",
                            config_path=tmp_path / "p.json")


def test_solo_las_que_tienen_pyvenv_cfg_quedan_fuera(repo):
    assert sorted(lab.entornos(repo)) == sorted(ENTORNOS)
    assert sorted(lab.carpetas_excluidas(repo)) == sorted([*ENTORNOS, "node_modules", "sub/node_modules"])


def test_las_rutas_del_proyecto_incluyen_la_venv_sin_pyvenv_cfg(repo):
    rutas = " ".join(f"{r}/" for r in lab.rutas_del_proyecto(repo)[0])

    for relativa in CODIGO_SUYO:
        assert any(f"./{relativa}/".startswith(r) for r in rutas.split()), relativa
    assert "node_modules" not in rutas and "./venv/" not in rutas and ".venv/ " not in rutas.replace("otro/.venv", "")


def test_un_archivo_que_se_llama_venv_es_codigo(tmp_path):
    (tmp_path / "venv").write_text("x\n", encoding="utf-8")

    assert lab.rutas_del_proyecto(tmp_path)[0] == ["./venv"]
    assert lab.carpetas_excluidas(tmp_path) == []


def test_el_informe_no_corta_los_entornos_que_se_pasan_a_las_herramientas(tmp_path):
    for i in range(45):
        (tmp_path / f"p{i:02}" / "venv").mkdir(parents=True)
        (tmp_path / f"p{i:02}" / "venv" / "pyvenv.cfg").write_text("", encoding="utf-8")

    assert len(lab.entornos(tmp_path)) == 45
    assert lab.carpetas_excluidas(tmp_path)[-1] == "y más"


def test_la_configuracion_fija_de_gitleaks_ya_no_excluye_venv():
    texto = lab.GITLEAKS_CONFIG.read_text(encoding="utf-8")
    patron = re.compile(re.search(r"paths = \['''(.+)'''\]", texto)[1])

    assert patron.search("a/node_modules/b.js") and patron.search(".git/config")
    assert not patron.search("sub/venv/a.py") and not patron.search(".venv/a.py")


def test_sin_entornos_gitleaks_usa_la_configuracion_fija(tmp_path):
    plan = lab.planear_gitleaks(tmp_path)

    assert plan.archivos == () and lab.GITLEAKS_CONFIG.as_posix() in plan.comando


def test_la_configuracion_generada_tiene_un_nombre_que_sale_de_su_contenido(repo):
    uno, otro = lab.planear_gitleaks(repo), lab.planear_gitleaks(repo)

    assert uno.comando == otro.comando and Path(uno.archivos[0][0]).as_posix() in uno.comando
    (repo / "sub" / "venv" / "pyvenv.cfg").write_text("", encoding="utf-8")
    assert lab.planear_gitleaks(repo).comando != uno.comando


@pytest.mark.parametrize("nombre", ["bandit", "gitleaks", "detect-secrets"])
def test_la_herramienta_real_mira_la_venv_sin_pyvenv_cfg_y_no_los_entornos(tmp_path, repo, nombre):
    adaptador = POR_NOMBRE[nombre]
    if not adaptador.instalada(repo):
        pytest.skip(f"{nombre} no está instalado")

    hallazgos, nota = adaptador.fijado(repo).correr(repo, motor(tmp_path, repo),
                                                    lambda pregunta, detalle="": ("sí", "texto"), timeout=150)

    assert nota == ""
    vistas = {h.archivo.removeprefix("./").rsplit("/", 1)[0] for h in hallazgos}
    assert set(CODIGO_SUYO) <= vistas
    assert not vistas & set(ENTORNOS)
