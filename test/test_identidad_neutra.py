"""Decisión de Santiago (11-dic): Asia no se identifica como mujer; el prompt de identidad es neutro."""
import re

from providers.provider_router import SYSTEM_PROMPT

FEMENINAS = re.compile(r"\b(encantada|contenta|preparada|dispuesta|agradecida)\b", re.IGNORECASE)


def test_el_prompt_pide_no_marcar_genero():
    assert "No tienes género" in SYSTEM_PROMPT
    assert "mujer" in SYSTEM_PROMPT and "sin género" in SYSTEM_PROMPT


def test_el_prompt_no_se_presenta_en_femenino():
    # Las formas femeninas solo aparecen entre comillas, como lo que hay que evitar.
    sin_citas = re.sub(r"«[^»]*»", "", SYSTEM_PROMPT)
    assert not FEMENINAS.search(sin_citas)
    assert "una asistente" not in SYSTEM_PROMPT.lower()


def test_el_prompt_de_sistema_sigue_siendo_fijo_para_la_cache():
    assert SYSTEM_PROMPT == SYSTEM_PROMPT.strip() and "\n" not in SYSTEM_PROMPT
