"""Decisión de Santiago (11-dic, registrada en 2_0_PLAN.md): Asia se identifica como mujer.

Es una instrucción al modelo, no una garantía: aquí solo se prueba el texto fijo (el prompt de sistema y
las cadenas fijas de Asia), no lo que el modelo conteste.
"""
import re
from pathlib import Path

from providers.provider_router import SYSTEM_PROMPT

RAIZ = Path(__file__).resolve().parent.parent
MASCULINAS = re.compile(
    r"\b(?:estoy|soy|quedo|me siento|me encuentro)\s+(?:listo|encantado|contento|preparado|dispuesto|agradecido|atento)\b"
    r"|\bencantado\b",
    re.IGNORECASE,
)


def test_el_prompt_se_identifica_como_mujer():
    assert "una asistente" in SYSTEM_PROMPT
    assert "Eres mujer" in SYSTEM_PROMPT and "femenino" in SYSTEM_PROMPT
    assert "un asistente local" not in SYSTEM_PROMPT


def test_el_prompt_no_manda_evitar_el_genero():
    assert "No tienes género" not in SYSTEM_PROMPT
    assert "sin género" not in SYSTEM_PROMPT


def test_el_prompt_de_sistema_sigue_siendo_fijo_para_la_cache():
    assert SYSTEM_PROMPT == SYSTEM_PROMPT.strip() and "\n" not in SYSTEM_PROMPT


def test_las_cadenas_fijas_de_asia_no_se_hablan_en_masculino():
    """Ningún .py de core/, providers/ ni launcher.py tiene «estoy listo», «encantado»… como habla de Asia."""
    archivos = [RAIZ / "launcher.py", *sorted((RAIZ / "core").rglob("*.py")), *sorted((RAIZ / "providers").rglob("*.py"))]
    hallazgos = []
    for archivo in archivos:
        for n, linea in enumerate(archivo.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if linea.lstrip().startswith("#"):
                continue
            if MASCULINAS.search(linea):
                hallazgos.append(f"{archivo.relative_to(RAIZ)}:{n}")
    assert not hallazgos, hallazgos
