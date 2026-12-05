"""Más archivos que se ejecutan o se cargan solos: crearlos pide confirmación."""
import pytest

from tools.apply_changes_tool import ApplyChangesTool
from tools.file_tool import FileTool


@pytest.mark.parametrize("nombre", [".pdbrc", "x.vbs", "X.VBS", "x.psm1", ".pre-commit-config.yaml", ".mcp.json",
                                    ".gitattributes", "CLAUDE.md", "sub/claude.md"])
def test_crear_pide_confirmacion(tmp_path, monkeypatch, nombre):
    monkeypatch.chdir(tmp_path)
    apply = ApplyChangesTool(pending_file=tmp_path / "estado" / "pendiente.json", backup_dir=tmp_path / "copias")
    apply.settings = {}
    tool = FileTool.__new__(FileTool)
    tool.base_dir, tool.settings, tool.apply_changes_tool = tmp_path, {}, apply

    respuesta = tool.create_file(nombre, "x")

    assert "confirmar cambio" in respuesta
    assert not (tmp_path / nombre).exists()
    assert apply.apply_pending_change().startswith("Cambio aplicado")
    assert (tmp_path / nombre).read_text(encoding="utf-8") == "x"
