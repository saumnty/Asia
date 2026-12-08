"""El recorrido previo de /cli no entra en las junctions."""
import subprocess
import sys

import pytest

from core.x2 import cli_anything, skills


@pytest.mark.skipif(sys.platform != "win32", reason="junctions de Windows")
def test_no_cuenta_lo_que_hay_detras_de_una_junction(tmp_path, monkeypatch):
    carpeta, fuera = tmp_path / "cli", tmp_path / "fuera"
    carpeta.mkdir()
    fuera.mkdir()
    for i in range(5):
        (fuera / f"{i}.txt").write_text("x", encoding="utf-8")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(carpeta / "union"), str(fuera)], check=True, capture_output=True)
    monkeypatch.setattr(cli_anything, "MAX_ARCHIVOS", 2)

    assert not cli_anything._demasiado_grande(carpeta)
    with pytest.raises(skills.ErrorSkill, match="junctions"):
        cli_anything._leer(carpeta)
