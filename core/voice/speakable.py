"""Lo que se lee en voz alta de una respuesta.

Solo el texto normal: sin bloques de código, tablas, URLs ni marcas de
markdown. Las rutas se leen o se resumen (core/voice/paths_speech.py). Si había código o tablas, se añade "te dejo el código en
pantalla" (o "la tabla"). La respuesta completa se sigue mostrando.

Siglas, palabras, símbolos y abreviaturas se dicen como indique config/pronunciacion.json
(core/voice/pronunciation.py).
"""
import re

from core.voice import normalizar as medidas_2x
from core.voice import paths_speech, pronunciation

FENCE = re.compile(r"```.*?(?:```|\Z)", re.DOTALL)
TABLE_LINE = re.compile(r"^\s*\|.*\|\s*$")
TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}")
INDENTED_CODE = re.compile(r"^(?: {4}|\t)\S")
URL = re.compile(r"https?://\S+|www\.\S+")
# "num_ctx" se lee "num ctx", sin confundir sus guiones con cursivas.
UNDERSCORE = re.compile(r"(?<=[^\W_])_+(?=[^\W_])")
INLINE_CODE = re.compile(r"`([^`\n]*)`")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
HEADER = re.compile(r"^\s{0,3}#{1,6}\s*")
BULLET = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+")
QUOTE = re.compile(r"^\s*>(?!=)\s?")
EMPHASIS = re.compile(r"(\*\*|__|\*|_)(?=\S)(.+?)(?<=\S)\1")
# Avisos de Asia entre corchetes ("[Respuesta recortada en 150 tokens ...]").
NOTICE = re.compile(r"^\s*\[[^\]]*\]\s*$")


def to_speakable(text: str, note=True, dictionary=None, normalizar=False) -> str:
    """Texto para leer en voz alta.

    note=False: sin "te dejo el código en pantalla" (la lectura frase por
    frase lo dice una vez al final, con screen_note).
    dictionary: otro archivo de pronunciación (por defecto, el de config/).
    normalizar: lo de asia_2_x (core/voice/normalizar.py).
    """
    spoken = pronunciation.load(dictionary)
    had_code = bool(FENCE.search(text or ""))
    text = FENCE.sub("\n", text or "")
    lines = []
    had_table = False

    for line in text.splitlines():
        if TABLE_LINE.match(line) or TABLE_RULE.match(line):
            had_table = True
            continue

        if INDENTED_CODE.match(line):
            had_code = True
            continue

        if NOTICE.match(line):
            continue

        line = HEADER.sub("", line)
        line = BULLET.sub("", line)
        line = QUOTE.sub("", line)
        lines.append(line)

    text = "\n".join(lines)
    text = LINK.sub(r"\1", text)
    text = URL.sub("", text)
    extensions = spoken.get("extensiones", {})
    symbols = spoken.get("simbolos", {})
    expressions = spoken.get("expresiones", {})

    # Código en línea: se lee una palabra, una ruta o un símbolo conocido; una expresión, no.
    def inline(match):
        code = match.group(1)
        known = code in symbols or code in expressions or paths_speech.is_readable_code(code, extensions)
        return code if known or re.fullmatch(r"[\w áéíóúñü-]+", code) else ""

    text = INLINE_CODE.sub(inline, text)
    # En este orden: "km/h" y "3/4" antes de que parezcan rutas.
    text = pronunciation.replace_expressions(text, expressions)
    text = pronunciation.replace_symbols(text, symbols)
    text = medidas_2x.medidas(text) if normalizar else text
    text = paths_speech.speak_numbers(text)
    text = paths_speech.speak_paths(text, extensions)
    text = UNDERSCORE.sub(" ", text)
    text = EMPHASIS.sub(r"\2", text)
    text = re.sub(r"[*_#`|]+", " ", text)
    text = pronunciation.expand_abbreviations(text, spoken.get("abreviaturas", {}))
    text = pronunciation.replace_words(text, spoken.get("palabras", {}))
    text = medidas_2x.siglas(text) if normalizar else text
    text = sentences(text)

    if note:
        text = f"{text} {note_for(had_code, had_table)}".strip()

    return text


def note_for(had_code: bool, had_table: bool) -> str:
    notes = [what for what, had in (("el código", had_code), ("la tabla", had_table)) if had]
    return f"Te dejo {' y '.join(notes)} en pantalla." if notes else ""


def screen_note(text: str) -> str:
    """"Te dejo el código (y la tabla) en pantalla." si la respuesta los tenía; si no, ""."""
    text = text or ""
    lines = FENCE.sub("\n", text).splitlines()
    had_code = bool(FENCE.search(text)) or any(INDENTED_CODE.match(line) for line in lines)
    had_table = any(TABLE_LINE.match(line) or TABLE_RULE.match(line) for line in lines)
    return note_for(had_code, had_table)


def sentences(text: str) -> str:
    """Una sola línea, con punto entre las líneas que no lo tenían (para las pausas)."""
    parts = []

    for line in text.splitlines():
        line = " ".join(line.split()).strip(" ,;")

        if not line:
            continue

        if line[-1] not in ".!?:…":
            line += "."

        parts.append(line)

    return re.sub(r"\s+([.,;:!?])", r"\1", " ".join(parts))
