"""Los guiones de pruebas manuales dicen lo que Asia hace de verdad al abrir apps.

La frase que "pregunta" se lee del documento y se pasa por el Brain; el menú Inicio y apps.json son simulados.
"""
import re
from pathlib import Path

from test_app_resolver import OUTLOOK, brain_with, tool  # noqa: F401  (tool es un fixture)

PLANES = Path(__file__).resolve().parent.parent / "docs" / "planes"


def test_a1_de_b8_orden_pregunta_lo_que_dice(tool):  # noqa: F811
    texto = (PLANES / "B8_ORDEN.md").read_text(encoding="utf-8")
    frase, pregunta, negativa = re.search(
        r'- Abrir app: "([^"]+)" → «([^»]+)»; con "no": «([^»]+)»', texto).groups()
    tool.start_menu["look"] = OUTLOOK
    brain = brain_with(tool)

    assert brain.process(frase) == pregunta
    assert brain.process("no") == negativa
    assert tool.launched == []
    # "no" y "sí" no la aprenden: la frase vuelve a preguntar (texto y después voz).
    assert brain.process(frase) == pregunta
    assert brain.process("Sí.") == "Abriendo Outlook."
    assert brain.process(frase) == pregunta


def test_el_nombre_exacto_abre_sin_preguntar(tool):  # noqa: F811
    assert brain_with(tool).process("abre el bloc de notas") == "Abriendo bloc de notas."
    assert tool.launched == ["notepad"]
