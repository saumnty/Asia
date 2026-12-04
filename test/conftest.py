import pytest

from config.settings_manager import SettingsManager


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
