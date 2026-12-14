"""config/settings.json no se lee ni se muestra, tampoco en 1.0 sin asia_2_0, con ninguna forma de escribir su ruta."""
import json
import os
from pathlib import Path

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.actions.voice import VOICE_SETTING  # noqa: F401  (carga Brain en el mismo orden que la app)
from core.attachments import read_attachment
from core.brain import Brain
from core.permissions import puente
from core.permissions.engine import lectura_protegida
from core.session import Session
from tools.file_tool import FileTool

SECRETO = "valor-que-no-debe-salir"


@pytest.fixture
def proyecto(tmp_path, monkeypatch):
    raiz = tmp_path / "asia"
    (raiz / "config").mkdir(parents=True)
    (raiz / "data" / "config_buena").mkdir(parents=True)
    for ruta in (raiz / "config" / "settings.json", raiz / "data" / "config_buena" / "settings.json"):
        ruta.write_text(json.dumps({"clave": SECRETO}), encoding="utf-8")
    (raiz / "config" / "defaults.json").write_text('{"publico": 1}', encoding="utf-8")
    monkeypatch.setattr(paths, "PROJECT_ROOT", raiz)
    monkeypatch.chdir(raiz)
    monkeypatch.setattr(Session, "user_cwd", raiz)
    return raiz


def variantes(raiz):
    absoluta = str(raiz / "config" / "settings.json")
    formas = ["config/settings.json", "./config/settings.json", "config/../config/settings.json", absoluta,
              '"config/settings.json"', "data/config_buena/settings.json"]
    if os.name == "nt":
        formas += ["config\\settings.json", "CONFIG\\Settings.JSON", absoluta.replace("\\", "/"), absoluta.upper(),
                   "\\\\?\\" + absoluta, "//?/" + absoluta.replace("\\", "/"), "\\\\.\\" + absoluta,
                   absoluta + "::$DATA", absoluta + ".", absoluta + " ", "\\\\?\\" + absoluta.upper(),
                   "\\\\?\\Volume{00000000-0000-0000-0000-000000000000}\\config\\settings.json"]
    return formas


def test_todas_las_formas_de_escribir_la_ruta(proyecto):
    sin_detectar = [v for v in variantes(proyecto) if not lectura_protegida(v)]

    assert sin_detectar == []


def test_desde_dentro_de_config_y_por_un_enlace_duro(proyecto, monkeypatch):
    enlace = proyecto / "notas.txt"
    os.link(proyecto / "config" / "settings.json", enlace)
    assert lectura_protegida(enlace)

    monkeypatch.chdir(proyecto / "config")
    assert lectura_protegida("settings.json")


def test_lo_demas_se_lee(proyecto, tmp_path):
    otro = tmp_path / "otro" / "config"
    otro.mkdir(parents=True)
    (otro / "settings.json").write_text("{}", encoding="utf-8")

    for ruta in ("config/defaults.json", str(otro / "settings.json"), "config", "settings.json", "", None):
        assert lectura_protegida(ruta) is None, ruta


@pytest.mark.parametrize("flag", [False, True])
def test_file_tool_no_lo_lee_ni_lo_busca(proyecto, flag):
    SettingsManager.set_overrides({"asia_2_0": flag})
    tool = FileTool()

    for ruta in variantes(proyecto):
        if ruta.startswith('"'):
            assert SECRETO not in tool.read_file(ruta)     # FileTool la toma literal: no encuentra nada
            continue

        for texto in (tool.read_file(ruta), tool.read_file_preview(ruta)):
            assert SECRETO not in texto and "protegido" in texto, ruta

    assert SECRETO not in tool.search_text("valor-que", ".")
    assert SECRETO not in tool.read_folder_context("config")
    assert "publico" in tool.read_folder_context("config")
    assert "publico" in tool.read_file("config/defaults.json")


def test_la_negativa_queda_en_la_bitacora(proyecto):
    assert puente.protegido_lectura("config/settings.json")

    lineas = paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8").splitlines()
    assert json.loads(lineas[-1])["decision"] == "negar"
    assert SECRETO not in "".join(lineas)


def test_no_se_adjunta(proyecto):
    aviso = read_attachment(proyecto / "config" / "settings.json", 3000)

    assert isinstance(aviso, str) and "protegido" in aviso and SECRETO not in aviso


class Nada:
    def execute(self, *a, **k):
        raise AssertionError("no debía llegar a ninguna herramienta")


@pytest.mark.parametrize("action,params", [
    ("read_file", {"file_path": "config/settings.json"}),
    ("read_file_preview", {"file_path": "CONFIG/SETTINGS.JSON" if os.name == "nt" else "config/settings.json"}),
    ("explain_file", {"file_path": "config/settings.json"}),
    ("summarize_file", {"file_path": "config/settings.json"}),
    ("review_file", {"file_path": "config/settings.json"}),
    ("smart_refactor", {"file_path": "config/settings.json"}),
    ("open_app", {"app_name": "config/settings.json"}),
])
def test_brain_lo_niega_antes_de_herramientas_y_modelos(proyecto, action, params):
    brain = Brain.__new__(Brain)
    brain.settings = SettingsManager()
    brain.tool_registry = Nada()

    assert "protegido" in brain.run_file_action(action, f"{action} config/settings.json", params)


@pytest.mark.parametrize("orden", ["lee config/settings.json", "muestra config/settings.json",
                                   "abre config/settings.json"])
def test_brain_de_principio_a_fin(proyecto, monkeypatch, orden):
    brain = Brain()
    accion = ("open_app", {"app_name": "config/settings.json"}) if orden.startswith("abre") \
        else ("read_file", {"file_path": "config/settings.json"})
    monkeypatch.setattr(brain.intent_engine, "detect", lambda *a, **k: {"action": accion[0], "params": accion[1]})

    respuesta = brain.process(orden)

    assert "protegido" in respuesta and SECRETO not in respuesta


def test_ejecutar_tampoco_lo_muestra(proyecto):
    brain = Brain.__new__(Brain)
    brain.settings = SettingsManager()

    assert "protegido" in brain.handle_run_sandbox("corre config/settings.json", {"file_path": "config/settings.json"})


def test_el_depurador_no_lo_recoge(proyecto):
    from tools import debug_context

    hallados = debug_context.scan(Path(proyecto), ["clave", "publico"], set(), {".json"})

    assert [h.relative for h in hallados] == ["config/defaults.json"]
