"""Punto 4: Whisper oyó "con texto" por "contexto"; el vocabulario y la búsqueda aproximada lo toleran."""
import json
from pathlib import Path

import pytest

from core import file_lookup
from core.paths import PROJECT_ROOT
from core.voice.vocabulary import vocabulary_prompt


def make(tmp_path, *names):
    for name in names:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")


def test_contexto_esta_en_el_vocabulario_de_whisper():
    defaults = json.loads((PROJECT_ROOT / "config" / "defaults.json").read_text(encoding="utf-8"))
    words = defaults["voice"]["stt_vocabulary"] if "voice" in defaults else defaults["stt_vocabulary"]

    assert "contexto" in words and "CONTEXTO.md" in words
    prompt = vocabulary_prompt([], [], [], words)
    assert "contexto" in prompt.lower() and "CONTEXTO.md" in prompt


def test_con_texto_encuentra_contexto_md(tmp_path):
    make(tmp_path, "docs/CONTEXTO.md", "ROADMAP.md", "core/timing.py")

    assert file_lookup.find_similar(tmp_path, ["texto", "con texto"]) == ["docs/CONTEXTO.md"]


@pytest.mark.parametrize("heard", ["roadmaps", "road map", "Roadmap"])
def test_otras_confusiones_de_whisper(tmp_path, heard):
    make(tmp_path, "ROADMAP.md", "core/timing.py")

    assert file_lookup.find_similar(tmp_path, [heard]) == ["ROADMAP.md"]


def test_lo_que_no_se_parece_no_coincide(tmp_path):
    make(tmp_path, "docs/CONTEXTO.md", "ROADMAP.md", "core/timing.py")

    assert file_lookup.find_similar(tmp_path, ["texto"]) == []
    assert file_lookup.find_similar(tmp_path, ["notas"]) == []
    assert file_lookup.find_similar(tmp_path, ["", None]) == []


def test_ignora_entornos_y_extensiones_raras(tmp_path):
    make(tmp_path, ".venv/CONTEXTO.md", "data/CONTEXTO.md", "contexto.exe")

    assert file_lookup.find_similar(tmp_path, ["con texto"]) == []


def test_lo_dicho_despues_de_el_archivo():
    assert file_lookup.spoken_name("Resume el archivo con texto.") == "con texto"
    assert file_lookup.spoken_name("explica el fichero ROADMAP") == "roadmap"
    assert file_lookup.spoken_name("qué hora es") == ""


def test_process_resume_el_archivo_con_texto_usa_contexto_md(tmp_path, monkeypatch):
    from config.settings_manager import SettingsManager
    from core.brain import Brain

    make(tmp_path, "docs/CONTEXTO.md")
    monkeypatch.setattr("core.session.Session.user_cwd", tmp_path)
    brain = Brain.__new__(Brain)
    seen = []

    class Engine:
        def detect(self, *args, **kwargs):
            # Como en la corrida real: se llevó "texto" y perdió el "con".
            return {"action": "summarize_file", "params": {"file_path": "texto"}}

    brain.intent_engine = Engine()
    brain.settings = SettingsManager()
    monkeypatch.setattr(Brain, "app_names", lambda self: [])
    monkeypatch.setattr(Brain, "handle_summarize_file", lambda self, text, params: seen.append(params) or "resumido")

    assert brain.process("Resume el archivo con texto.") == "resumido"
    assert seen == [{"file_path": "docs/CONTEXTO.md"}]
