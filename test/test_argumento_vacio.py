"""Un argumento vacío es un error, no «la carpeta actual»."""
import pytest

from core.x2 import cifrado_registro
from tools.tool_registry import ToolRegistry


@pytest.mark.parametrize("accion,parametros", [
    ("list_folder", {"folder_path": ""}),
    ("read_file", {"file_path": "   "}),
    ("search_files", {"query": "", "folder_path": "."}),
    ("review_project_files", {"file_paths": []}),
    ("review_project_files", {"file_paths": [""]}),
    ("open_app", {"app_name": ""}),
])
def test_argumento_vacio_es_error_y_no_abre_nada(accion, parametros, monkeypatch):
    registro = ToolRegistry()
    llamadas = []
    monkeypatch.setattr(cifrado_registro, "toca_confidencial", lambda *a, **k: llamadas.append(a))
    registro.tools[accion] = lambda **k: llamadas.append(k)

    assert "está vacío" in registro.execute(accion, **parametros)
    assert llamadas == []


def test_texto_vacio_no_recorre_la_carpeta_actual(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cifrado_registro, "es_confidencial", lambda *a, **k: pytest.fail("abrió un archivo"))

    assert cifrado_registro.toca_confidencial("") is False


def test_el_contenido_vacio_si_vale(tmp_path):
    registro = ToolRegistry()
    registro.tools["create_file"] = lambda file_path, content="": "creado"

    assert registro.execute("create_file", file_path=str(tmp_path / "a.txt"), content="") == "creado"
