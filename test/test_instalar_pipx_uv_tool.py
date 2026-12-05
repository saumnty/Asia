"""pipx install y uv tool install también piden confirmar el nombre del paquete."""
import pytest

from tools.run_command import paquetes_a_instalar


@pytest.mark.parametrize("comando,paquetes", [
    ("pipx install requestz", ["requestz"]),
    ("pipx.exe install --force requestz", ["requestz"]),
    ("pipx inject entorno requestz", None),
    ("python -m pipx install requestz", ["requestz"]),
    ("uv tool install requestz", ["requestz"]),
    ("uv --quiet tool install requestz", ["requestz"]),
    ("uv --quiet pip install requestz", ["requestz"]),
    ("uv tool list", None),
    ("uv run pytest", None),
    ("pipx list", None),
])
def test_paquetes(comando, paquetes):
    assert paquetes_a_instalar(comando.split()) == paquetes
