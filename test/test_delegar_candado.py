"""Una sola delegación a la vez sobre la sesión del delegado."""
import os
import time

import pytest

from core import delegar


def test_la_segunda_no_entra_y_al_salir_se_suelta(tmp_path):
    sesion = tmp_path / "sesion"

    with delegar.candado_de_sesion(sesion):
        with pytest.raises(delegar.DelegacionError, match="en marcha"):
            with delegar.candado_de_sesion(sesion):
                pass

    with delegar.candado_de_sesion(sesion):
        pass

    assert list(tmp_path.iterdir()) == []


def test_se_suelta_aunque_falle(tmp_path):
    with pytest.raises(RuntimeError):
        with delegar.candado_de_sesion(tmp_path / "sesion"):
            raise RuntimeError

    assert list(tmp_path.iterdir()) == []


def test_uno_viejo_no_bloquea(tmp_path):
    candado = tmp_path / "sesion.candado"
    candado.touch()
    viejo = time.time() - delegar.CANDADO_VIEJO - 60
    os.utime(candado, (viejo, viejo))

    with delegar.candado_de_sesion(tmp_path / "sesion"):
        pass


def test_sin_sesion_no_hay_candado():
    with delegar.candado_de_sesion(None), delegar.candado_de_sesion(None):
        pass
