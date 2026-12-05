"""La vigilancia de test/conftest.py: settings.json, apps.json y memory/*.json reales no se tocan."""
import os

import pytest

from core import paths


@pytest.mark.parametrize("real", [paths.SETTINGS_FILE.parent / "settings.json", paths.MEMORY_FILE,
                                  paths.PENDING_CHANGE_FILE, paths.MEMORY_DIR / "projects.json"])
def test_real_files_are_blocked(real, tmp_path, memory_in_tmp):
    from conftest import _real_files_opened, is_real_private

    # settings_in_tmp cambia paths.SETTINGS_FILE: el real es el de config/.
    real = paths.CONFIG_DIR / "settings.json" if real.name == "settings.json" else real
    assert is_real_private(real)

    with pytest.raises(PermissionError):
        open(real, encoding="utf-8")

    source = tmp_path / "nuevo.json"
    source.write_text("{}", encoding="utf-8")

    # La escritura atómica renombra encima del destino sin abrirlo.
    with pytest.raises(PermissionError):
        os.replace(source, real)

    _real_files_opened.clear()     # los intentos de esta prueba son a propósito


def test_apps_json_can_be_read_but_not_written(tmp_path):
    from conftest import _real_files_opened

    paths.APPS_FILE.read_bytes()
    source = tmp_path / "apps.json"
    source.write_text("{}", encoding="utf-8")

    with pytest.raises(PermissionError):
        open(paths.APPS_FILE, "a", encoding="utf-8")

    with pytest.raises(PermissionError):
        os.replace(source, paths.APPS_FILE)

    _real_files_opened.clear()


def test_defaults_point_to_tmp(memory_in_tmp):
    from memory.memory_manager import MemoryManager

    assert MemoryManager().memory_file.parent == memory_in_tmp
