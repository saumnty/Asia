"""Punto 1: "a fondo" por voz avisa con una frase corta antes de cargar el 7B."""
import pytest

from core.brain import Brain
from core.voice.notices import NOTICES, Notices
from core.actions import explore
from test_voice_input import FakeTTS


def brain_with(monkeypatch, voice, heard):
    brain = Brain.__new__(Brain)
    brain.settings = {explore.VOICE_SETTING: voice}
    brain.tool_registry = type("R", (), {"execute": staticmethod(lambda *a, **k: "contenido")})()
    brain.action_notice = heard.append
    monkeypatch.setattr(Brain, "limit", lambda self, name: 1000)
    monkeypatch.setattr(Brain, "answer_limits", lambda self, name: {"tokens": 100, "words": 50})
    monkeypatch.setattr(Brain, "ask_streaming", lambda self, prompt, **kw: heard.append("7B") or "respuesta")
    monkeypatch.setattr(Brain, "is_document", lambda self, path: True)
    monkeypatch.setattr(explore, "with_project_notes", lambda prompt, *a: prompt)
    monkeypatch.setattr(explore, "Library", lambda: type("L", (), {"all": staticmethod(lambda: [])})())
    return brain


def test_el_aviso_es_una_frase_corta_y_se_sintetiza_al_calentar():
    assert NOTICES["detail"] == "Va, lo reviso a fondo, dame unos segundos."
    tts = FakeTTS()
    Notices(tts).warm()

    assert NOTICES["detail"] in tts.texts


@pytest.mark.parametrize("handler, params", [
    ("handle_explain_file", {"file_path": "a.md"}),
    ("handle_summarize_file", {"file_path": "a.md"}),
])
def test_a_fondo_por_voz_avisa_antes_de_llamar_al_modelo(monkeypatch, handler, params):
    heard = []
    brain = brain_with(monkeypatch, True, heard)

    getattr(brain, handler)("explica a.md a fondo", params)

    assert heard == ["detail", "7B"]


def test_la_version_breve_no_avisa(monkeypatch):
    heard = []
    brain = brain_with(monkeypatch, True, heard)
    monkeypatch.setattr(Brain, "brief_domain", lambda self, prompt, tokens: "general")

    brain.handle_explain_file("explica a.md", {"file_path": "a.md"})

    assert "detail" not in heard


def test_sin_voz_no_hay_aviso(monkeypatch):
    heard = []
    brain = brain_with(monkeypatch, False, heard)
    del brain.action_notice

    brain.handle_explain_file("explica a.md a fondo", {"file_path": "a.md"})

    assert heard == ["7B"]
