"""Los ajustes y la memoria del usuario no se versionan."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("ruta", ["config/settings.json", "memory/preferences.json", "memory/memory.json"])
def test_ignorados_por_git(ruta, tmp_path):
    shutil.copy(RAIZ / ".gitignore", tmp_path / ".gitignore")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    assert subprocess.run(["git", "check-ignore", "-q", ruta], cwd=tmp_path).returncode == 0


def test_el_ejemplo_de_ajustes_es_json_y_no_lleva_rutas():
    texto = (RAIZ / "config" / "settings.example.json").read_text(encoding="utf-8")
    assert json.loads(texto)["default_provider"] == "ollama"
    assert "Users" not in texto
