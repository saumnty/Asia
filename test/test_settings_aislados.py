"""Las pruebas no leen el config/settings.json real ni dependen de asia_2_0."""
import pytest

from config.settings_manager import SettingsManager
from conftest import REAL_SETTINGS, _real_settings_opened


def test_el_settings_por_defecto_es_temporal(settings_in_tmp):
    assert SettingsManager().path == settings_in_tmp
    assert not SettingsManager().get("asia_2_0", False)

    SettingsManager().set("asia_2_0", True)

    assert SettingsManager().get("asia_2_0") is True


def test_abrir_el_real_falla():
    with pytest.raises(PermissionError):
        open(REAL_SETTINGS, "rb")

    _real_settings_opened.clear()      # esta lo hacía a propósito
