"""Las rutas que no se pueden comparar (UNC, Volume, GLOBALROOT…) cuentan como protegidas."""
import os

import pytest

from core import paths
from core.permissions.engine import escritura_protegida

BS = chr(92)
LARGO = BS * 2 + "?" + BS
PUNTO = BS * 2 + "." + BS
RESTO = BS.join(["x", "config", "defaults.json"])

pytestmark = pytest.mark.skipif(os.name != "nt", reason="rutas de Windows")


@pytest.mark.parametrize("ruta", [
    LARGO + "UNC" + BS + "localhost" + BS + "c$" + BS + RESTO,
    PUNTO + "UNC" + BS + "localhost" + BS + "c$" + BS + RESTO,
    LARGO + "Volume{00000000-0000-0000-0000-000000000000}" + BS + RESTO,
    LARGO + "GLOBALROOT" + BS + "Device" + BS + "HarddiskVolume3" + BS + RESTO,
    "//?/GLOBALROOT/Device/HarddiskVolume3/x/config/defaults.json",
    BS + "??" + BS + "C:" + BS + RESTO,
    BS * 2 + "localhost" + BS + "c$" + BS + RESTO,
])
def test_se_niega_por_defecto(ruta):
    assert escritura_protegida(ruta)


def test_prefijo_con_unidad_sigue_comparando(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "PROJECT_ROOT", tmp_path)

    assert escritura_protegida(LARGO + str(tmp_path / "notas.txt")) is None
