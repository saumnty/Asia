"""Glosario de una fuente: lo que el usuario llama de una forma y el código de otra.

data/biblioteca/glosario_<fuente>.json, un archivo opcional que mantiene el usuario
a mano: Asia lo lee y nunca lo escribe.

    {"punto desplazado": ["x_front", "y_front"]}

Si la pregunta dice "punto desplazado", se le añaden esos nombres antes de buscar.

Las palabras comunes ("nodo", "tema", "servicio") van aparte, para que solo valgan
si la pregunta dice de qué habla; si no, "servicio" ampliaría cualquier búsqueda:

    {"_si_la_pregunta_dice": {"nombres": ["ROS 2", "ROS2"], "terminos": {"nodo": ["node"]}}}
"""
import json
import re

from core import paths
from core.rag.library import named_in_question
from core.rag.tokens import without_accents
from core.rag.vector_store import safe_collection_name


# La clave de las equivalencias que solo valen si la pregunta nombra el tema.
CONDITIONAL = "_si_la_pregunta_dice"


def as_terms(data) -> dict:
    if not isinstance(data, dict):
        raise ValueError("el glosario debe ser un objeto JSON")

    return {term: [values] if isinstance(values, str) else list(values) for term, values in data.items()}


def glossary_path(name: str):
    return paths.GLOSSARY_DIR / f"glosario_{safe_collection_name(name)}.json"


def read_parts(name: str) -> tuple:
    """(equivalencias de siempre, nombres de la condición, equivalencias con condición).

    Vacías si no hay archivo. ValueError si no se entiende.
    """
    path = glossary_path(name)

    if not path.exists():
        return {}, [], {}

    data = json.loads(path.read_text(encoding="utf-8-sig"))

    if not isinstance(data, dict) or CONDITIONAL not in data:
        return as_terms(data), [], {}

    condition = data.pop(CONDITIONAL)

    names = condition.get("nombres") if isinstance(condition, dict) else None

    if not isinstance(names, list) or not all(isinstance(said, str) and said.strip() for said in names):
        raise ValueError(f'{CONDITIONAL} debe tener "nombres" (una lista de textos) y "terminos"')

    return as_terms(data), names, as_terms(condition.get("terminos"))


def read_glossary(name: str, question: str | None = None) -> dict:
    """{término: [equivalentes]} que valen para question; sin question, todas (para /glosario)."""
    always, names, conditional = read_parts(name)

    if question is None or any(said_in(said, question) for said in names):
        return {**conditional, **always}

    return always


def normalized(text: str) -> str:
    return without_accents(text).lower()


def said_in(term: str, question: str) -> bool:
    return bool(re.search(rf"\b{re.escape(normalized(term))}\b", normalized(question)))


def glossary_terms(question: str, sources: list) -> list:
    """Los equivalentes del glosario de los términos que aparecen en question (la fuente nombrada o todas).

    A diferencia de expand, también los que ya están en la pregunta: con la
    pregunta expandida, son los que se buscan aparte para darles más peso.
    """
    named = named_in_question(question, sources)
    terms = []

    for source in [named] if named else sources:
        try:
            glossary = read_glossary(source.name, question)
        except (ValueError, TypeError):
            continue

        for term, values in glossary.items():
            if said_in(term, question):
                terms += values

    return list(dict.fromkeys(terms))


def expand(question: str, sources: list) -> str:
    """La pregunta con los equivalentes de sus términos, de la fuente nombrada o de todas."""
    named = named_in_question(question, sources)
    extra = []

    for source in [named] if named else sources:
        try:
            glossary = read_glossary(source.name, question)
        except (ValueError, TypeError):
            # /glosario dice qué le pasa al archivo; aquí solo no se usa.
            continue

        for term, values in glossary.items():
            if said_in(term, question):
                extra += [value for value in values if not said_in(value, question)]

    return f"{question} ({', '.join(dict.fromkeys(extra))})" if extra else question
