"""Lo que escribe 2.x con datos personales no se versiona (revisión del 11-dic: data/avisos/ no estaba ignorada)."""
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="sin git")


@pytest.mark.parametrize("ruta", ["data/avisos/avisos.json", "data/avisos/mapa_correo.json", "data/vigia/x.json",
                                  "data/skills/x", "data/cli/x", "logs/avisos.jsonl"])
def test_los_datos_de_2x_estan_ignorados(ruta):
    hecho = subprocess.run(["git", "check-ignore", "-q", ruta], cwd=RAIZ)
    assert hecho.returncode == 0, f"{ruta} no está en .gitignore"
