"""Los demás lanzamientos (git, powershell, nvidia-smi, abrir apps y MCP) tampoco toman programas de la
carpeta actual. Los señuelos son una copia de whoami.exe con el nombre del programa: si llegaran a correr, la
salida o el código no serían los del verdadero."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from core import delegar, model_explorer, ocr, programas, project_history
from core.maraton import runner
from tools import app_resolver

solo_windows = pytest.mark.skipif(os.name != "nt", reason="el caso es de Windows")


def senuelo(carpeta: Path, nombre: str) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = carpeta / nombre
    shutil.copy(Path(os.environ["SYSTEMROOT"]) / "System32" / "whoami.exe", archivo)
    return archivo


@pytest.fixture
def aqui(tmp_path, monkeypatch):
    """La carpeta actual, y sin la variable que ya impediría buscar en ella."""
    carpeta = tmp_path / "actual"
    carpeta.mkdir()
    monkeypatch.chdir(carpeta)
    monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath", raising=False)
    return carpeta


@pytest.fixture
def lanzado(monkeypatch):
    """Las órdenes que llegan a subprocess.run, sin dejar de correrlas."""
    ordenes, original = [], subprocess.run

    def anotar(orden, *args, **kwargs):
        ordenes.append((orden, kwargs))
        return original(orden, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", anotar)
    return ordenes


# ------------------------------------------------------------ git


def repo_con_commit(carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    git = programas.git()
    for args in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                                  "commit", "-q", "--allow-empty", "-m", "el verdadero"]):
        subprocess.run([git, "-C", str(carpeta), *args], check=True, capture_output=True)
    return carpeta


def test_el_delegado_no_toma_un_git_de_la_carpeta_actual_ni_del_repo(aqui, tmp_path, monkeypatch, lanzado):
    repo = repo_con_commit(tmp_path / "repo")
    if os.name == "nt":
        senuelo(aqui, "git.exe")
        senuelo(repo / "bin", "git.exe")
    monkeypatch.setenv("PATH", os.pathsep.join([str(repo / "bin"), os.environ["PATH"]]))
    lanzado.clear()

    assert "el verdadero" in delegar.git(repo, "log", "--format=%s")

    programa = Path(lanzado[-1][0][0])
    assert programa.is_absolute() and not programa.is_relative_to(tmp_path)
    assert str(repo / "bin") not in lanzado[-1][1]["env"]["PATH"]


def test_sin_git_en_el_path_el_delegado_no_lanza_nada(aqui, tmp_path, monkeypatch, lanzado):
    if os.name == "nt":
        senuelo(aqui, "git.exe")
    monkeypatch.setenv("PATH", str(tmp_path / "vacia"))

    with pytest.raises(delegar.DelegacionError, match="no encuentro git"):
        delegar.git(tmp_path, "status")

    assert lanzado == []


def test_m_no_corre_un_git_escrito_en_su_sandbox(aqui, tmp_path, monkeypatch, lanzado):
    sandbox = tmp_path / "sb"
    m = runner.Marathon(sandbox, builder=None, log=lambda *a: None)
    m.sandbox.mkdir(parents=True, exist_ok=True)
    m._git("init", "-q", repo_check=False)
    if os.name == "nt":
        senuelo(m.sandbox, "git.exe")
        senuelo(aqui, "git.exe")
    monkeypatch.setenv("PATH", os.pathsep.join([str(m.sandbox), os.environ["PATH"]]))
    lanzado.clear()

    assert "--is-inside-work-tree" not in m._git("rev-parse", "--is-inside-work-tree").stdout

    programa = Path(lanzado[-1][0][0])
    assert programa.is_absolute() and not programa.is_relative_to(tmp_path)
    assert lanzado[-1][1]["env"]["NoDefaultCurrentDirectoryInExePath"] == "1"


def test_sin_git_en_el_path_m_se_detiene_sin_lanzar_nada(aqui, tmp_path, monkeypatch, lanzado):
    m = runner.Marathon(tmp_path / "sb", builder=None, log=lambda *a: None)
    m.sandbox.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        senuelo(m.sandbox, "git.exe")
    monkeypatch.setenv("PATH", str(tmp_path / "vacia"))

    with pytest.raises(runner.StepFailed, match="no encuentro git"):
        m._git("init", "-q", repo_check=False)

    assert lanzado == []


def test_un_comando_de_pruebas_propio_no_sale_del_sandbox(aqui, tmp_path):
    m = runner.Marathon(tmp_path / "sb", builder=None, log=lambda *a: None)
    if os.name == "nt":
        senuelo(m.sandbox, "asia-sonda-xyz.exe")
        senuelo(aqui, "asia-sonda-xyz.exe")

    assert m._test_program("asia-sonda-xyz") is None
    assert m._test_program("python") == sys.executable


def test_el_historial_no_toma_el_git_del_proyecto(aqui, tmp_path, monkeypatch, lanzado):
    repo = repo_con_commit(tmp_path / "repo")
    if os.name == "nt":
        senuelo(aqui, "git.exe")
        senuelo(repo / "bin", "git.exe")
    monkeypatch.setenv("PATH", os.pathsep.join([str(repo / "bin"), os.environ["PATH"]]))
    lanzado.clear()

    assert "el verdadero" in project_history.recent_commits(repo)
    assert not Path(lanzado[-1][0][0]).is_relative_to(tmp_path)

    monkeypatch.setenv("PATH", str(repo / "bin"))
    lanzado.clear()

    assert project_history.recent_commits(repo) == "" and lanzado == []


# ------------------------------------------------------------ powershell y nvidia-smi


@solo_windows
def test_powershell_es_el_de_windows_aunque_haya_otros(aqui, tmp_path, monkeypatch):
    senuelo(aqui, "powershell.exe")
    otro = senuelo(tmp_path / "en_path", "powershell.exe")
    monkeypatch.setenv("PATH", str(otro.parent))

    hallado = Path(programas.powershell())

    assert hallado.is_absolute() and hallado.is_relative_to(Path(os.environ["SYSTEMROOT"]) / "System32")


@solo_windows
def test_el_menu_inicio_y_el_ocr_lanzan_el_powershell_de_windows(aqui, tmp_path, monkeypatch):
    ordenes = []

    def anotar(orden, **kwargs):
        ordenes.append((orden, kwargs))
        return subprocess.CompletedProcess(orden, 0, stdout=b"texto" if "-File" in orden else "[]", stderr=b"")

    monkeypatch.setattr(subprocess, "run", anotar)

    app_resolver.get_start_apps()
    assert ocr.image_text(tmp_path / "captura.png") == "texto"

    for orden, kwargs in ordenes:
        assert orden[0] == programas.powershell()
        assert kwargs["env"]["NoDefaultCurrentDirectoryInExePath"] == "1"


def test_sin_powershell_no_se_lanza_el_nombre_suelto(tmp_path, monkeypatch, lanzado):
    monkeypatch.setattr(programas, "powershell", lambda: None)
    monkeypatch.setattr(ocr.sys, "platform", "win32")

    assert app_resolver.get_start_apps() == "" and app_resolver.find_start_app("word") is None
    with pytest.raises(ocr.OcrError, match="no encuentro"):
        ocr.image_text(tmp_path / "captura.png")
    assert lanzado == []


def test_nvidia_smi_nunca_el_de_la_carpeta_actual(aqui, tmp_path, monkeypatch, lanzado):
    if os.name == "nt":
        senuelo(aqui, "nvidia-smi.exe")
    monkeypatch.setenv("PATH", str(tmp_path / "vacia"))

    assert model_explorer._nvidia_smi() is None and lanzado == []
