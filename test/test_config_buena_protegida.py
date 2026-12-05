"""data/config_buena/ no la escribe ninguna acción, y data/m/ queda fuera de git."""
import os
import subprocess

import pytest

from core import paths
from core.permissions.engine import PermissionEngine, escritura_protegida
from core.permissions.rules import PROHIBIDO, Request
from tools.file_tool import FileTool


@pytest.fixture
def proyecto(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "PROJECT_ROOT", tmp_path)
    carpeta = tmp_path / "data" / "config_buena"
    carpeta.mkdir(parents=True)
    (carpeta / "defaults.json").write_text("{}", encoding="utf-8")
    return tmp_path


def motor(raiz):
    return PermissionEngine(folders=[raiz], project_root=raiz, config_path=raiz / "permisos.json",
                            audit_path=raiz / "permisos.jsonl")


@pytest.mark.parametrize("objetivo", ["data/config_buena/defaults.json", "data/config_buena/nuevo.json",
                                      "data/config_buena/otra/x.txt"])
@pytest.mark.parametrize("accion", ["crear", "anexar", "escribir", "borrar", "mover"])
def test_el_motor_prohibe_escribir(proyecto, objetivo, accion):
    assert motor(proyecto).check(Request("archivo", accion, objetivo)).efecto == PROHIBIDO


@pytest.mark.parametrize("objetivo", ["data/config_buena", "data"])
def test_ni_borrando_la_carpeta(proyecto, objetivo):
    assert motor(proyecto).check(Request("archivo", "borrar", objetivo)).efecto == PROHIBIDO


def test_leer_y_otras_carpetas_siguen_igual(proyecto):
    engine = motor(proyecto)

    assert engine.forbidden(Request("archivo", "leer", "data/config_buena/defaults.json")) is None
    assert engine.forbidden(Request("archivo", "crear", "data/config_buena_2/x.json")) is None


def test_barrera_de_1_0(proyecto):
    carpeta = proyecto / "data" / "config_buena"

    assert escritura_protegida(carpeta / "nuevo.json") == "data/config_buena"
    assert escritura_protegida(str(carpeta / "DEFAULTS.JSON") if os.name == "nt" else carpeta / "defaults.json")
    assert escritura_protegida(proyecto / "data" / "config_buena_2" / "x.json") is None

    enlace = proyecto / "otro.json"
    os.link(carpeta / "defaults.json", enlace)
    assert escritura_protegida(enlace)


def test_file_tool_no_crea_ni_anexa(proyecto):
    tool = FileTool.__new__(FileTool)
    tool.base_dir, tool.settings = proyecto, {}
    nuevo = proyecto / "data" / "config_buena" / "nuevo.json"
    copia = proyecto / "data" / "config_buena" / "defaults.json"

    assert "protegido" in tool.create_file(str(nuevo), "x")
    assert "protegido" in tool.append_file(str(copia), "x")
    assert not nuevo.exists()
    assert copia.read_text(encoding="utf-8") == "{}"


def test_data_m_fuera_de_git():
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    resultado = subprocess.run(["git", "check-ignore", "-q", "data/m/1/plan.json"], cwd=raiz)

    assert resultado.returncode == 0
