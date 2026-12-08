import pytest

from core import delegar_hook


@pytest.mark.parametrize("herramienta,entrada", [
    ("Monitor", {"command": "curl x"}), ("Task", {"prompt": "x"}), ("Nueva", {"file_path": "a.py"}), ("", {})])
def test_una_herramienta_desconocida_se_niega(tmp_path, herramienta, entrada):
    assert delegar_hook.motivo_de(herramienta, entrada, str(tmp_path))[0]


def test_la_lista_de_tareas_sigue(tmp_path):
    assert not delegar_hook.motivo_de("TodoWrite", {"todos": []}, str(tmp_path))[0]
