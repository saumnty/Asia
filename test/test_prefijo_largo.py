"""El prefijo largo de Windows se quita al normalizar rutas, en cualquier forma."""
import os

import pytest

from core import paths
from core.permissions.engine import PermissionEngine, escritura_protegida

BS = chr(92)
LARGO = BS * 2 + "?" + BS
PREFIJOS = (LARGO, "//?/", BS * 2 + "?/", "//?" + BS, BS * 2 + "." + BS, LARGO * 2, LARGO + "//?/")

pytestmark = pytest.mark.skipif(os.name != "nt", reason="rutas de Windows")


@pytest.mark.parametrize("prefijo", PREFIJOS)
def test_normaliza_sin_prefijo(tmp_path, prefijo):
    engine = PermissionEngine(folders=[tmp_path], config_path=tmp_path / "permisos.json")
    ruta = str(tmp_path / "x.py")

    assert engine._raw(prefijo + ruta) == ruta
    assert engine._absolute(prefijo + ruta) == engine._absolute(ruta)


@pytest.mark.parametrize("prefijo", PREFIJOS)
def test_protegido_con_prefijo(tmp_path, monkeypatch, prefijo):
    monkeypatch.setattr(paths, "PROJECT_ROOT", tmp_path)
    (tmp_path / "config").mkdir()
    archivo = tmp_path / "config" / "defaults.json"
    archivo.write_text("{}", encoding="utf-8")

    assert escritura_protegida(prefijo + str(archivo)) == "config/defaults.json"
