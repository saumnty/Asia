"""B2, paso 6: el golden con asia_2_0 encendido.

Los mismos casos que test_brain_golden.py (1.0), con el flag, más los de 2.0. test/golden/brain_process_2_0.json
guarda SOLO lo que difiere del golden de 1.0 y los casos nuevos: ahí se lee qué cambia al encender el flag.
Un caso de 1.0 que no está en ese archivo tiene que salir idéntico.

Para regenerar a propósito:
    $env:ASIA_UPDATE_GOLDEN_2_0 = "1"; .venv\\Scripts\\python.exe -m pytest test/test_brain_golden_2_0.py
"""
import json
import os

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.session import Session
from test_brain_golden import CASES, GOLDEN, FakeSettings, project, run_case, step  # noqa: F401 (project: fixture)

GOLDEN_2_0 = GOLDEN.with_name("brain_process_2_0.json")

CASES_2_0 = {
    "opciones": [step("/opciones")],
    "permisos_uso": [step("/permisos otra cosa")],
    "permisos_revocar_sesion": [step("/permisos revocar sesion")],
    "deshacer_sin_nada": [step("/deshacer")],
    "deshaz_eso_sin_nada": [step("deshaz eso")],
    "gastos_uso": [step("/gastos de ayer")],
    "saber_uso": [step("/saber")],
    "arnes_uso": [step("/arnes")],
    "programar_uso": [step("/programar mañana")],
    # Las cuatro confirmaciones de 1.0 salen igual: están en CASES (forget_confirmado y las de cambios,
    # ejecución y envío).
}


@pytest.fixture
def with_flag(monkeypatch, project):  # noqa: F811
    SettingsManager.set_overrides({"asia_2_0": True})
    monkeypatch.setattr(Session, "user_cwd", project)
    original = FakeSettings.get
    monkeypatch.setattr(FakeSettings, "get",
                        lambda self, key, default=None: True if key == "asia_2_0" else original(self, key, default))
    return project


def run(cases, folder):
    results = {}

    for name, steps in cases.items():
        # Cada caso con su bitácora y su diario: lo de uno no cambia lo que responde otro.
        paths.UNDO_DIR = folder / "deshacer" / name
        results[name] = run_case(name, steps, folder)

    return json.loads(json.dumps(results, ensure_ascii=False))


def test_golden_con_el_flag(with_flag, monkeypatch):
    monkeypatch.setattr(paths, "UNDO_DIR", paths.UNDO_DIR)        # run() lo cambia: se restaura al terminar
    actual = run({**CASES, **CASES_2_0}, with_flag)
    base = json.loads(GOLDEN.read_text(encoding="utf-8"))

    if os.environ.get("ASIA_UPDATE_GOLDEN_2_0") == "1":
        changed = {name: value for name, value in actual.items() if value != base.get(name)}
        GOLDEN_2_0.write_text(json.dumps(changed, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    changed = json.loads(GOLDEN_2_0.read_text(encoding="utf-8"))

    assert set(changed) <= set(actual) and set(CASES_2_0) <= set(changed)

    for name in actual:
        assert actual[name] == changed.get(name, base.get(name)), name


def test_las_confirmaciones_de_1_0_no_cambian_con_el_flag():
    changed = json.loads(GOLDEN_2_0.read_text(encoding="utf-8"))
    confirmaciones = [name for name, steps in CASES.items()
                      if any(s["text"] in ("sí", "no") or "confirm" in s["text"] for s in steps)]

    assert confirmaciones and not set(confirmaciones) & set(changed)
