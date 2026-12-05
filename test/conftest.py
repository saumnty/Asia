import os
import sys

import pytest

from config import settings_manager
from config.settings_manager import SettingsManager
from core import paths

# Ninguna prueba lee ni escribe el config/settings.json real: sus valores (asia_2_0…) cambiarían el resultado.
REAL_SETTINGS = os.path.normcase(os.path.abspath(paths.SETTINGS_FILE))
_real_settings_opened: list = []


def _watch_real_settings(event, args):
    if event == "open" and isinstance(args[0], (str, os.PathLike)):
        if os.path.normcase(os.path.abspath(os.fspath(args[0]))) == REAL_SETTINGS:
            _real_settings_opened.append(args[0])
            raise PermissionError("una prueba intentó abrir el config/settings.json real")


sys.addaudithook(_watch_real_settings)


@pytest.fixture(autouse=True)
def settings_in_tmp(tmp_path, monkeypatch):
    """SettingsManager() usa un settings.json temporal (no existe: valen los de defaults.json). La prueba que
    quiera un valor lo escribe con SettingsManager().set(...). Devuelve esa ruta."""
    path = tmp_path / "ajustes" / "settings.json"
    defaults = SettingsManager.__init__.__defaults__

    monkeypatch.setattr(paths, "SETTINGS_FILE", path)
    monkeypatch.setattr(settings_manager, "SETTINGS_FILE", path)
    monkeypatch.setattr(SettingsManager.__init__, "__defaults__", (defaults[0], path, defaults[2]))
    _real_settings_opened.clear()
    yield path
    # También si el código se tragó el error.
    assert not _real_settings_opened, "una prueba intentó abrir el config/settings.json real"


@pytest.fixture(autouse=True)
def no_session_overrides(monkeypatch):
    """Los flags de la CLI (SettingsManager.overrides) no pasan de una prueba a otra."""
    monkeypatch.setattr(SettingsManager, "overrides", {})


@pytest.fixture(autouse=True)
def good_config_copy_in_tmp(tmp_path, monkeypatch):
    """La última copia buena de la config (data/config_buena) va a la carpeta temporal, no a la real."""
    from config import settings_manager

    monkeypatch.setattr(settings_manager, "GOOD_COPY_DIR", tmp_path / "config_buena")
    monkeypatch.setattr(SettingsManager, "_warned", set())
    monkeypatch.setattr(SettingsManager, "_saved", {})


@pytest.fixture(autouse=True)
def audit_in_tmp(tmp_path, monkeypatch):
    """La bitácora de envíos externos de las pruebas no va a logs/ real."""
    from core import paths

    monkeypatch.setattr(paths, "EXTERNAL_AUDIT_FILE", tmp_path / "logs" / "external_audit.jsonl")
    monkeypatch.setattr(paths, "PERMISSIONS_AUDIT_FILE", tmp_path / "logs" / "permisos.jsonl")
    monkeypatch.setattr(paths, "MCP_AUDIT_FILE", tmp_path / "logs" / "mcp.jsonl")
    monkeypatch.setattr(paths, "SPEND_FILE", tmp_path / "logs" / "gastos.jsonl")
    monkeypatch.setattr(paths, "SCHEDULE_LOG_FILE", tmp_path / "logs" / "programacion.jsonl")
    monkeypatch.setattr(paths, "DELEGATE_LOG_FILE", tmp_path / "logs" / "delegaciones.jsonl")
    monkeypatch.setattr(paths, "SCHEDULE_FILE", tmp_path / "programacion" / "programados.json")
    monkeypatch.setattr(paths, "PERMISSIONS_FILE", tmp_path / "config" / "permisos.json")
    monkeypatch.setattr(paths, "CHECKS_DIR", tmp_path / "logs" / "checks")
    # Ninguna prueba toca la sesión propia del delegado.
    monkeypatch.setattr(paths, "DELEGATE_SESSION_DIR", tmp_path / "sesion-delegado")


@pytest.fixture(autouse=True)
def permissions_bridge_in_tmp(tmp_path, monkeypatch):
    """El puente 1.0 → motor (core/permissions/puente.py) nunca anota en logs/ real: escribe donde diga
    paths.PERMISSIONS_AUDIT_FILE (se fija aquí otra vez por si audit_in_tmp cambia) y cada prueba
    empieza con la entrada por texto."""
    from core import paths
    from core.permissions import puente

    monkeypatch.setattr(paths, "PERMISSIONS_AUDIT_FILE", tmp_path / "logs" / "permisos.jsonl")
    monkeypatch.setattr(puente, "_via", "texto")


@pytest.fixture(autouse=True)
def reflection_in_tmp(tmp_path, monkeypatch):
    """Los pendientes y el resumen de sesión de las pruebas no van a data/ real."""
    from core import paths

    monkeypatch.setattr(paths, "TASKS_FILE", tmp_path / "reflexion" / "pendientes.json")
    monkeypatch.setattr(paths, "SESSION_SUMMARY_FILE", tmp_path / "reflexion" / "ultima_sesion.json")
    monkeypatch.setattr(paths, "SOURCES_FILE", tmp_path / "biblioteca" / "fuentes.json")
    monkeypatch.setattr(paths, "GLOSSARY_DIR", tmp_path / "biblioteca")
    monkeypatch.setattr(paths, "WIKIPEDIA_CACHE_FILE", tmp_path / "wikipedia" / "embeddings.sqlite3")
    monkeypatch.setattr(paths, "TOOL_OUTPUT_DIR", tmp_path / "salidas")
    monkeypatch.setattr(paths, "LESSONS_DIR", tmp_path / "lecciones")
    monkeypatch.setattr(paths, "UNDO_DIR", tmp_path / "deshacer")
    monkeypatch.setattr(paths, "M_DIR", tmp_path / "m_datos")
    monkeypatch.setattr(paths, "M_WORK_DIR", tmp_path / "m_trabajo")
    monkeypatch.setattr(paths, "KNOWLEDGE_FILE", tmp_path / "conocimiento" / "base.sqlite3")


@pytest.fixture(autouse=True)
def learning_in_tmp(tmp_path, monkeypatch):
    """Lo aprendido de la web y su cola, en las pruebas, no van a data/ real."""
    from core.aprendizaje import almacen, aprender

    monkeypatch.setattr(almacen, "ruta_por_defecto", lambda: tmp_path / "aprendizaje" / "conocimiento.db")
    monkeypatch.setattr(aprender, "ruta_cola", lambda: tmp_path / "aprendizaje" / "cola.jsonl")


@pytest.fixture(autouse=True)
def no_real_windows(tmp_path, monkeypatch):
    """Z4: ninguna prueba toca ventanas reales ni data/ventanas/; la que lo necesite pone su API falsa."""
    from core import hide_windows, paths

    def forbidden():
        raise AssertionError("una prueba intentó usar las ventanas reales")

    monkeypatch.setattr(hide_windows, "default_api", forbidden)
    monkeypatch.setattr(paths, "HIDE_LIST_FILE", tmp_path / "ventanas" / "lista.json")
    monkeypatch.setattr(paths, "HIDE_STATE_FILE", tmp_path / "ventanas" / "minimizadas.json")


@pytest.fixture(autouse=True)
def no_preload(monkeypatch):
    """El modo interactivo precarga el modelo en Ollama: en las pruebas, no."""
    from core.brain import Brain

    monkeypatch.setattr(Brain, "preload_in_background", lambda self: None)


@pytest.fixture(autouse=True)
def no_unload_wait(monkeypatch):
    """Los clientes de prueba listan siempre lo mismo en ps: sin espera a la descarga."""
    from providers import ollama_models

    monkeypatch.setattr(ollama_models, "UNLOAD_WAIT", 0)
