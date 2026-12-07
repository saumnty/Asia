"""La skill piloto de planos con ezdxf real: auditar, aprobar, correr aislada y leer el DXF. En tmp_path."""
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("ezdxf")
sys.path.insert(0, str(Path(__file__).parent / "manual"))

from check_skill_planos import correr          # noqa: E402

pytestmark = pytest.mark.skipif(os.name != "nt", reason="el aislamiento de M solo existe en Windows")


def test_de_punta_a_punta(tmp_path):
    hecho = correr(tmp_path, lambda p, d: ("sí", "texto"))

    assert hecho["aprobacion"].startswith("Aprobada") and hecho["corrida"]["ok"]
    assert hecho["dxf"]["circulos"] == 4 and hecho["dxf"]["radios"] == [4.0]
    assert hecho["dxf"]["capas"] == ["PLACA", "TALADROS"] and hecho["dxf"]["errores_audit"] == 0


def test_sin_si_no_corre(tmp_path):
    hecho = correr(tmp_path, lambda p, d: None)
    assert not hecho["corrida"]["ok"] and not hecho["dxf"]
