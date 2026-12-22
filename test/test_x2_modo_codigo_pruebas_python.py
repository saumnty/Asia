"""Las pruebas sobre la copia: sin .venv en el proyecto usan el Python de Asia, con aviso."""
import sys
from types import SimpleNamespace

from core import delegar
from core.x2 import modo_codigo as mc


def _prep(tmp_path, con_venv):
    repo, contenedor = tmp_path / "repo", tmp_path / "cont"
    (repo / ".venv" / "Scripts").mkdir(parents=True)
    (contenedor / "proyecto").mkdir(parents=True)

    if con_venv:
        (repo / ".venv" / "Scripts" / "python.exe").write_text("")

    return SimpleNamespace(repo=repo, contenedor=contenedor, worktree=contenedor / "proyecto")


def _capturar(monkeypatch):
    llamadas = []
    monkeypatch.setattr(delegar, "entorno_delegado", lambda prep, extra, sesion=None: {"BASE": "1"})
    monkeypatch.setattr(delegar, "ejecutor_real", lambda cmd, cwd, env, tope: llamadas.append((cmd, env)) or (0, "1 passed"))
    return llamadas


def test_sin_venv_usa_el_python_de_asia_con_aviso(tmp_path, monkeypatch):
    llamadas = _capturar(monkeypatch)
    salida = mc._correr_pytest(_prep(tmp_path, con_venv=False), 60)
    cmd = llamadas[0][0]
    assert cmd[0] == sys.executable and "AVISO" in salida and "no tiene .venv" in salida and "código de salida 0" in salida


def test_con_venv_usa_el_del_proyecto_sin_aviso(tmp_path, monkeypatch):
    llamadas = _capturar(monkeypatch)
    salida = mc._correr_pytest(_prep(tmp_path, con_venv=True), 60)
    cmd = llamadas[0][0]
    assert cmd[0].endswith("python.exe") and ".venv" in cmd[0] and "AVISO" not in salida
