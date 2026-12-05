"""Revisión del 4-dic: nombres que faltaban y enlaces duros que ya estaban al proponer."""
import os

import pytest

from core.permissions.engine import se_ejecuta_solo
from tools.apply_changes_tool import ApplyChangesTool


@pytest.mark.parametrize("nombre", ["pytest.toml", ".pytest.toml", "test/.pytest.ini", "CLAUDE.local.md", "AGENTS.md",
                                    "a.js", "a.jse", "a.wsf", "a.hta", "a.vbe", "a.scr", "a.com", "a.lnk", "a.url",
                                    "a.msi", "a.reg", "a.cpl", "a.psd1"])
def test_nombres_que_faltaban(tmp_path, nombre):
    assert se_ejecuta_solo(tmp_path / nombre)


def test_un_json_no_cuenta(tmp_path):
    assert not se_ejecuta_solo(tmp_path / "datos.json")


@pytest.fixture
def tool(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    apply = ApplyChangesTool(pending_file=tmp_path / "estado" / "pendiente.json", backup_dir=tmp_path / "copias")
    apply.settings = {}
    return apply


def enlazar(tmp_path, destino, nombre, contenido="original"):
    victima = tmp_path / destino
    victima.parent.mkdir(parents=True, exist_ok=True)
    victima.write_text(contenido, encoding="utf-8")
    os.link(victima, tmp_path / nombre)
    return victima


def test_enlace_a_git_no_se_propone(tool, tmp_path):
    hook = enlazar(tmp_path, ".git/hooks/pre-commit", "notes.txt")

    assert "carpeta .git" in tool.propose_change("notes.txt", "malo")
    assert not tool.pending_file.exists()
    assert hook.read_text(encoding="utf-8") == "original"


def test_enlace_a_autoejecutable_se_avisa(tool, tmp_path):
    enlazar(tmp_path, ".vscode/tasks.json", "b.txt")

    propuesta = tool.propose_change("b.txt", "nuevo")

    assert "enlace duro" in propuesta and "tasks.json (es un archivo que se ejecuta solo)" in propuesta
    assert "enlace duro" in tool.show_pending_change()


def test_cambiar_un_enlace_por_otro_con_los_mismos_nombres(tool, tmp_path):
    victima = enlazar(tmp_path, ".vscode/tasks.json", "otro.txt")
    enlazar(tmp_path, "a.txt", "b.txt")
    tool.propose_change("b.txt", "malo")
    (tmp_path / "b.txt").unlink()
    (tmp_path / "otro.txt").unlink()
    os.link(victima, tmp_path / "b.txt")

    assert tool.apply_pending_change().startswith("No lo aplico")
    assert victima.read_text(encoding="utf-8") == "original"
