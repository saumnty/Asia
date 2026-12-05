"""B8, preparación: --asia-2-0 enciende el flag en las pruebas sin tocar config/defaults.json."""
import json

from conftest import defaults_with_flag
from config.settings_manager import SettingsManager
from core import paths


def test_la_copia_trae_el_flag_y_el_real_no_cambia(tmp_path):
    antes = paths.DEFAULTS_FILE.read_bytes()
    copia = defaults_with_flag(tmp_path)
    datos = json.loads(copia.read_text(encoding="utf-8"))
    real = json.loads(antes.decode("utf-8-sig"))

    assert datos == {**real, "asia_2_0": True}
    assert paths.DEFAULTS_FILE.read_bytes() == antes


def test_settings_manager_sigue_la_opcion(request, tmp_path):
    esperado = request.config.getoption("--asia-2-0") or json.loads(
        paths.DEFAULTS_FILE.read_text(encoding="utf-8-sig")).get("asia_2_0", False)

    assert SettingsManager().get("asia_2_0", False) is esperado


def test_apagarlo_en_settings_gana_sobre_la_opcion(settings_in_tmp):
    SettingsManager().set("asia_2_0", False)

    assert SettingsManager().get("asia_2_0") is False
