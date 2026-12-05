"""Cómo se dice en voz alta lo que Piper (espeak-ng) lee mal.

El diccionario es config/pronunciacion.json, editable sin tocar el código: se
relee cuando cambia. Si falta o está mal escrito, Asia habla sin él y lo avisa.
"""
import json
import re
import sys

from core.paths import PRONUNCIATION_FILE

# {ruta: (fecha de modificación, secciones)}
_cache = {}


def load(path=None) -> dict:
    """Las secciones del diccionario, solo con entradas texto -> texto."""
    path = path or PRONUNCIATION_FILE

    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return {}

    cached = _cache.get(path)

    if cached and cached[0] == stamp:
        return cached[1]

    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        sections = {
            name: {key: value for key, value in entries.items() if key and isinstance(value, str)}
            for name, entries in data.items()
            if isinstance(entries, dict)
        }
    except (OSError, ValueError, AttributeError) as error:
        print(f"No pude leer {path.name}; hablo sin él: {error}", file=sys.stderr)
        sections = {}

    _cache[path] = (stamp, sections)
    return sections


def alternation(keys) -> str:
    """Las claves para una regex, las largas primero."""
    return "|".join(re.escape(key) for key in sorted(keys, key=len, reverse=True))


def abbreviation_forms(entries: dict) -> dict:
    """Cada abreviatura y, si empieza en minúscula, también con mayúscula (núm. y Núm.)."""
    forms = dict(entries)

    for key, value in entries.items():
        forms.setdefault(key[0].upper() + key[1:], value)

    return forms


def expand_abbreviations(text: str, entries: dict) -> str:
    forms = abbreviation_forms(entries)

    if not forms:
        return text

    def spoken(match):
        # Al final del texto, su punto era también el de la frase.
        end = "." if not match.string[match.end():].strip() else ""
        return forms[match.group()] + end

    return re.sub(rf"(?<!\w)(?:{alternation(forms)})", spoken, text)


def replace_words(text: str, entries: dict) -> str:
    """Palabras completas; "16GB" también (con su espacio)."""
    if not entries:
        return text

    exact = {key: value for key, value in entries.items() if key.isupper()}
    loose = {key.lower(): value for key, value in entries.items() if not key.isupper()}
    parts = []

    if exact:
        parts.append(f"(?:{alternation(exact)})")
    if loose:
        parts.append(f"(?i:{alternation(loose)})")

    def spoken(match):
        word = match.group()
        value = exact.get(word) or loose.get(word.lower(), word)
        glued = match.start() and match.string[match.start() - 1].isdigit()
        return f" {value}" if glued else value

    return re.sub(rf"(?<![^\W\d])(?:{'|'.join(parts)})(?!\w)", spoken, text)


def replace_expressions(text: str, entries: dict) -> str:
    """"km/h", "y/o", "24/7": enteras, antes de que parezcan rutas."""
    if not entries:
        return text

    def spoken(match):
        glued = match.start() and match.string[match.start() - 1].isdigit()
        return f" {entries[match.group()]}" if glued else entries[match.group()]

    return re.sub(rf"(?<![^\W\d]|[\\/])(?:{alternation(entries)})(?![\w\\/])", spoken, text)


def replace_symbols(text: str, entries: dict) -> str:
    if not entries:
        return text

    # "~50" es "aproximadamente 50"; "~~tachado~~" o "~/carpeta" no.
    parts = [r"(?<!~)~(?=\s?\d)" if key == "~" else re.escape(key) for key in sorted(entries, key=len, reverse=True)]
    return re.sub("|".join(parts), lambda match: f" {entries[match.group()]} ", text)


def ends_in_abbreviation(text: str, path=None) -> bool:
    """True si text acaba en una abreviatura: ese punto no termina la frase."""
    forms = abbreviation_forms(load(path).get("abreviaturas", {}))
    return bool(forms) and bool(re.search(rf"(?<!\w)(?:{alternation(forms)})$", text))
