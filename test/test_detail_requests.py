"""Punto 1 de 1.0: "explica/resume X a fondo" (la frase del aviso de recorte) da una respuesta útil.

El IntentEngine la mandaba a review_file_deep y el archivo entero iba al 7B (un ROADMAP de ~56 000
tokens en un contexto de 16 384: 228 s y un reporte vacío). Ahora va a explain_file/summarize_file, y
review_file_deep, si el archivo no cabe, lo revisa por trozos.
"""
import pytest

from config.settings_manager import SettingsManager
from core.fixed_intents import fixed_intent
from tools.debug_agent_tool import MAX_CHUNKS, DebugAgentTool, chunk_note, split_for_context
from tools.review_findings import numbered


@pytest.mark.parametrize("text, action, key, value", [
    ("explica ROADMAP.md a fondo", "explain_file", "file_path", "ROADMAP.md"),
    ("Explica docs/CONTEXTO.md a fondo.", "explain_file", "file_path", "docs/CONTEXTO.md"),
    ("resume core/brain.py a fondo", "summarize_file", "file_path", "core/brain.py"),
    ("Explica el archivo ROADMAP a fondo.", "explain_file", "file_path", "ROADMAP"),
    ("resume el archivo contexto a fondo", "summarize_file", "file_path", "contexto"),
    ("oye Asia, explica el fichero Notas a fondo", "explain_file", "file_path", "Notas"),
    ("resume la carpeta docs a fondo", "summarize_folder", "folder_path", "docs"),
])
def test_a_fondo_va_directo_a_explicar_o_resumir(text, action, key, value):
    assert fixed_intent(text) == {"action": action, "params": {key: value}}


@pytest.mark.parametrize("text", [
    "explica python a fondo",                # sin "el archivo" ni extensión: puede ser un tema
    "explica qué es un grafo a fondo",
    "revisa a fondo a.py",                   # esa sí es review_file_deep
    "analiza a fondo pruebas/buggy_calculator.py",
    "explica ROADMAP.md a fondo y luego bórralo",
    "explica ROADMAP.md",                    # sin "a fondo": lo decide el flujo de siempre
])
def test_lo_que_no_es_a_fondo_sigue_igual(text):
    intent = fixed_intent(text)
    assert intent is None or intent["action"] not in ("explain_file", "summarize_file", "summarize_folder")


def test_a_fondo_por_voz_no_llama_al_intent_engine_ni_a_la_revision(tmp_path, monkeypatch):
    from core.brain import Brain

    (tmp_path / "ROADMAP.md").write_text("# Hoja de ruta\nUna frase.\n", encoding="utf-8")
    monkeypatch.setattr("core.session.Session.user_cwd", tmp_path)
    brain = Brain.__new__(Brain)
    seen = []

    class Engine:
        def detect(self, *args, **kwargs):
            raise AssertionError("no debía llamar al IntentEngine")

    brain.intent_engine = Engine()
    brain.settings = SettingsManager()
    monkeypatch.setattr(Brain, "app_names", lambda self: [])
    monkeypatch.setattr(Brain, "handle_explain_file", lambda self, text, params: seen.append(params) or "explicado")
    monkeypatch.setattr(Brain, "handle_review_file_deep", lambda self, text, params: seen.append("review") or "mal")

    assert brain.process("Explica el archivo ROADMAP a fondo.") == "explicado"
    assert seen == [{"file_path": "ROADMAP.md"}]


# --- review_file_deep por trozos ---------------------------------------------------------------

class Settings(dict):
    def get(self, key, default=None):
        return super().get(key, default)


def settings(num_ctx):
    return Settings({"ollama_num_ctx": num_ctx, "ollama_model": "m", "intent_model": "m", "ollama_model_options": {}})


def long_file(lines, width=60):
    return "\n".join(f"línea {n} " + "x" * width for n in range(1, lines + 1))


def test_un_archivo_que_cabe_va_entero():
    content = long_file(10)
    assert split_for_context("a.py", content, settings(16384)) == [(1, content)]
    assert chunk_note([(1, content)], 10) == ""


def test_un_archivo_que_no_cabe_se_parte_en_trozos_que_si_caben():
    content = long_file(900)
    chunks = split_for_context("a.py", content, settings(4096))

    assert 1 < len(chunks) <= MAX_CHUNKS
    assert chunks[0][0] == 1
    # Los trozos son contiguos, sin huecos ni repetidos, y cada uno cabe en el contexto.
    expected = 1

    for first, text in chunks:
        assert first == expected
        expected += len(text.splitlines())
        assert len(numbered(text, first, 900)) < 4096 * 3.3

    assert expected - 1 <= 900


def test_el_trozo_conserva_los_numeros_de_linea_del_archivo():
    content = long_file(900)
    first, text = split_for_context("a.py", content, settings(4096))[1]

    assert numbered(text, first, 900).splitlines()[0].lstrip().startswith(f"{first} | línea {first} ")


def test_mas_de_los_trozos_maximos_avisa_de_lo_que_no_reviso():
    content = long_file(9000)
    chunks = split_for_context("a.py", content, settings(4096))

    assert len(chunks) == MAX_CHUNKS
    note = chunk_note(chunks, 9000)
    assert f"{MAX_CHUNKS} trozos" in note and "no se revisaron" in note


class Registry:
    def __init__(self, content):
        self.content = content

    def execute(self, action, **kwargs):
        return self.content


class Router:
    def __init__(self):
        self.prompts = []

    def ask(self, prompt, review=False):
        self.prompts.append(prompt)
        number = len(self.prompts)
        claim = ["alfa se pierde", "bravo queda corrupto", "charlie oculta un fallo", "delta devuelve None", "eco lanza"][number - 1]
        return f"HALLAZGO:\nLINEA: {number * 80}\nCITA: línea {number * 80} {'x' * 60}\nCLAIM: {claim}\n"


def test_review_file_deep_de_un_archivo_largo_manda_varios_prompts_que_caben(monkeypatch):
    content = long_file(900)
    monkeypatch.setattr("tools.debug_agent_tool.SettingsManager", lambda: settings(4096))
    router = Router()
    report = DebugAgentTool(Registry(content), router).review_file_deep("a.py")

    assert len(router.prompts) > 1
    assert all(len(prompt) < 4096 * 3.3 for prompt in router.prompts)
    assert "Solo ves las líneas 1 a" in router.prompts[0]
    assert "lo revisé en" in report and "trozos" in report
    # Los hallazgos de todos los trozos se verifican contra el archivo entero.
    assert "alfa se pierde" in report and "bravo queda corrupto" in report
    assert "Línea 80:" in report and "Línea 160:" in report


def test_review_file_deep_de_un_archivo_corto_sigue_con_un_solo_prompt(monkeypatch):
    monkeypatch.setattr("tools.debug_agent_tool.SettingsManager", lambda: settings(16384))
    router = Router()
    report = DebugAgentTool(Registry(long_file(10)), router).review_file_deep("a.py")

    assert len(router.prompts) == 1
    assert "Solo ves" not in router.prompts[0]
    assert "trozos" not in report
