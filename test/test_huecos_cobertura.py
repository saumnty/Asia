"""Las dos funciones de core que la medición por llamadas no vio ejecutarse y no piden red ni hardware."""
import sys
from types import ModuleType, SimpleNamespace

from config.settings_manager import SettingsManager
from core import model_explorer
from core.rag import wikipedia
from core.web import busqueda


def test_la_busqueda_en_el_zim_abre_el_archivo_de_la_fuente(monkeypatch, tmp_path):
    lector = ModuleType("libzim.reader")
    lector.Archive = lambda ruta: ("zim", ruta)
    monkeypatch.setitem(sys.modules, "libzim.reader", lector)
    monkeypatch.setattr(wikipedia, "found_articles", lambda zim, consulta, n: [(zim, consulta, n)])

    buscar = busqueda.articulos_de_zim(SimpleNamespace(path=tmp_path / "w.zim"))

    assert buscar("hermite", 3) == [(("zim", str(tmp_path / "w.zim")), "hermite", 3)]


def test_el_explorador_de_modelos_lee_los_ajustes_de_asia(monkeypatch):
    monkeypatch.setattr(SettingsManager, "load", lambda self: {"ollama_model": "x"})

    assert model_explorer._cargar_settings() == {"ollama_model": "x"}
