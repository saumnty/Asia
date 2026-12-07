"""El golden de 2.x: los "/" cableados con asia_2_x apagado y encendido.

Apagado: son comandos desconocidos (o /buscar de la biblioteca), igual que antes. Encendido: cada uno responde lo suyo,
y los casos de 1.0 salen idénticos. Se guarda en test/golden/brain_process_2_x.json.

Para regenerar a propósito:
    $env:ASIA_UPDATE_GOLDEN_2_X = "1"; .venv\Scripts\python.exe -m pytest test/test_brain_golden_2_x.py
"""
import json
import os

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.session import Session
from test_brain_golden import CASES, GOLDEN, FakeSettings, project, run_case, step  # noqa: F401 (project: fixture)

GOLDEN_2_X = GOLDEN.with_name("brain_process_2_x.json")
# Los que no necesitan red, git ni carpetas tuyas: su uso, o que no hay nada.
CASES_2_X = {
    "skills_sin_carpeta": [step("/skills ejecutar algo")],
    "vigia_sin_git": [step("/vigia alta algo")],
    "vigia_aplicar_no_existe": [step("/vigia aplicar algo")],
    "buscar_web_sin_pregunta": [step("/buscar --web")],
    "reversa_uso": [step("/reversa")],
    "modelos_uso": [step("/modelos")],
    "auditar_uso": [step("/auditar")],
}


@pytest.fixture
def flag(monkeypatch, project):  # noqa: F811
    monkeypatch.setattr(Session, "user_cwd", project)
    monkeypatch.setattr(paths, "SKILLS_DIR", project / "skills")
    monkeypatch.setattr(paths, "VIGIA_DIR", project / "vigia")
    monkeypatch.setattr(paths, "VIGIA_LIST_FILE", project / "vigia" / "lista.json")
    original = FakeSettings.get

    def poner(encendido):
        SettingsManager.set_overrides({"asia_2_x": encendido, "asia_2_0": False})
        monkeypatch.setattr(FakeSettings, "get", lambda self, key, default=None:
                            encendido if key == "asia_2_x" else
                            False if key == "asia_2_0" else original(self, key, default))

    return poner, project


def run(cases, folder):
    return json.loads(json.dumps({n: run_case(n, s, folder) for n, s in cases.items()}, ensure_ascii=False)
                      .replace(json.dumps(str(folder))[1:-1], "<proyecto>"))


def test_golden_de_2_x(flag):
    poner, folder = flag
    poner(False)
    apagado = run(CASES_2_X, folder)
    poner(True)
    encendido = run(CASES_2_X, folder)
    actual = {"apagado": apagado, "encendido": encendido}

    if os.environ.get("ASIA_UPDATE_GOLDEN_2_X") == "1":
        GOLDEN_2_X.write_text(json.dumps(actual, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    assert actual == json.loads(GOLDEN_2_X.read_text(encoding="utf-8"))


def test_con_asia_2_x_los_casos_de_1_0_no_cambian(flag):
    poner, folder = flag
    base = json.loads(GOLDEN.read_text(encoding="utf-8"))
    poner(True)
    actual = run(CASES, folder)

    for name in CASES:
        assert actual[name] == json.loads(json.dumps(base[name]).replace(
            json.dumps(str(folder))[1:-1], "<proyecto>")), name
