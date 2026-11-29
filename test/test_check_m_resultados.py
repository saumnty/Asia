"""B3: los check_m miden en local, marcan openrouter y directo como 2.x y dejan su resultado en logs/checks/.
Modelo falso y todo en tmp_path."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from core import paths

RAIZ = Path(__file__).resolve().parents[1]


def cargar(nombre):
    if nombre in sys.modules:
        return sys.modules[nombre]
    spec = importlib.util.spec_from_file_location(nombre, RAIZ / "test" / "manual" / f"{nombre}.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@pytest.mark.parametrize("modo", ["openrouter", "directo"])
def test_los_modos_externos_quedan_para_2_x(modo, capsys):
    for nombre in ("check_m", "check_m_agente"):
        assert cargar(nombre).main(["--modo", modo], **({"chat": lambda p: ""} if nombre == "check_m" else {})) == 2
        assert "2.x" in capsys.readouterr().out


def test_check_m_agente_simulado_guarda_el_resultado_en_logs(monkeypatch, tmp_path):
    modulo = cargar("check_m_agente")
    monkeypatch.setattr(paths, "CHECKS_DIR", tmp_path / "checks")
    monkeypatch.setattr(modulo, "preguntar", lambda pregunta, detalle: ("sí", "texto"))

    assert modulo.main(["--simulado"]) == 0

    datos = json.loads(next((tmp_path / "checks").glob("check_m_agente_*.json")).read_text(encoding="utf-8"))
    assert datos["resumen"]["exitos"] == datos["resumen"]["de"] == 3
    fila = datos["tareas"][0]
    assert {"tarea", "exito", "segundos", "tokens_in", "tokens_out", "preguntas_pytest"} <= set(fila)
    assert fila["preguntas_pytest"] >= 1 and datos["modo"] == "simulado"


def test_check_m_guarda_tokens_tiempo_y_preguntas_en_logs(monkeypatch, tmp_path):
    modulo = cargar("check_m")
    monkeypatch.setattr(paths, "CHECKS_DIR", tmp_path / "checks")

    class Chat:
        uso = {"llamadas": 0, "tokens_in": 0, "tokens_out": 0, "segundos": 0.0}

        def __call__(self, prompt):
            self.uso["tokens_in"] += 10
            self.uso["tokens_out"] += 5
            return ""

    modulo.main(["--modo", "local", "--tarea", "01_division_cero", "--trabajo", str(tmp_path / "t")], chat=Chat(),
                ask=lambda pregunta, detalle="": ("sí", "texto"))

    datos = json.loads(next((tmp_path / "checks").glob("check_m_*.json")).read_text(encoding="utf-8"))
    fila = datos["tareas"][0]
    assert fila["tokens_entrada"] > 0 and fila["tokens_salida"] > 0 and datos["resumen"]["tokens"] > 0
    assert datos["preguntas_pytest"] >= 1
