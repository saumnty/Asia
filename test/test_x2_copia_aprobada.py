"""Lo que corre en el sandbox es una copia de lo aprobado, sin enlaces duros."""
import os

import pytest

from core.x2 import skills


def test_la_copia_no_cambia_aunque_cambie_la_carpeta(tmp_path):
    carpeta = tmp_path / "x"
    carpeta.mkdir()
    (carpeta / "a.py").write_text("uno", encoding="utf-8")

    with skills.copia_aprobada(carpeta, skills.hash_de(carpeta)) as copia:
        (carpeta / "a.py").write_text("dos", encoding="utf-8")
        assert (copia / "a.py").read_text(encoding="utf-8") == "uno"

    assert not copia.exists()


def test_si_ya_no_es_lo_aprobado_no_hay_copia(tmp_path):
    (tmp_path / "x").mkdir()

    with pytest.raises(skills.ErrorSkill):
        with skills.copia_aprobada(tmp_path / "x", "otro"):
            pass


def test_un_enlace_duro_cuenta_como_enlace(tmp_path):
    (tmp_path / "secreto").write_text("x", encoding="utf-8")
    carpeta = tmp_path / "x"
    carpeta.mkdir()
    os.link(tmp_path / "secreto", carpeta / "a.txt")

    assert skills.tiene_enlaces(carpeta)
