"""Un test_*.py nuevo pide confirmación: pytest lo ejecuta solo."""
import pytest

from tools.apply_changes_tool import ApplyChangesTool
from tools.file_tool import FileTool


@pytest.mark.parametrize("nombre", ["test/test_nuevo.py", "test_x.py", "TEST_X.PY", "pkg/cosa_test.py"])
def test_crear_pide_confirmacion(tmp_path, monkeypatch, nombre):
    monkeypatch.chdir(tmp_path)
    apply = ApplyChangesTool(pending_file=tmp_path / "estado" / "pendiente.json", backup_dir=tmp_path / "copias")
    apply.settings = {}
    tool = FileTool.__new__(FileTool)
    tool.base_dir, tool.settings, tool.apply_changes_tool = tmp_path, {}, apply

    respuesta = tool.create_file(nombre, "x = 1")

    assert "confirmar cambio" in respuesta
    assert not (tmp_path / nombre).exists()
