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


def test_el_guion_de_pruebas_semana_pregunta_con_la_misma_frase():
    orden = (PLANES / "B8_ORDEN.md").read_text(encoding="utf-8")
    semana = (PLANES / "archivo" / "PRUEBAS_SEMANA.md").read_text(encoding="utf-8")
    frase, pregunta = re.search(r'- Abrir app: "([^"]+)" → «([^»]+)»', orden).groups()
    fila = next(linea for linea in semana.splitlines() if linea.startswith("| 5a |"))

    assert f"`{frase}`" in fila and f"«{pregunta}»" in fila


def test_las_ordenes_de_los_guiones_no_llevan_tabuladores_ni_retrocesos():
    for nombre in ("B8_ORDEN.md", "archivo/PRUEBAS_SEMANA.md", "PRUEBAS_2_1.md"):
        texto = (PLANES / nombre).read_text(encoding="utf-8")
        assert "\t" not in texto and "\b" not in texto, nombre
