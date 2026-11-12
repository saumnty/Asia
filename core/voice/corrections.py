"""Correcciones de lo que Whisper entiende mal de las órdenes de Asia.

"Explica el archivo ROADMAP a fondo" salió como "Explica el actual ROADMAP en Fondant":
sin "a fondo" la orden iba a una búsqueda en las fuentes. Son pocas y acotadas a donde
cada error aparece, para no cambiar frases legítimas ("pon la imagen de fondo").
"""
import re

from core.voice.stt import plain_words

# "a fondo" al FINAL de la frase (con su puntuación): "en fondo", "en fondant", "an fondo"...
DETAIL_END = re.compile(r"\b(?:en|an|un)\s+fond(?:o|ant|an|án|ón|u|ú|ue)(?P<end>[\s.!?…¿¡\"')]*)$", re.IGNORECASE)

# "explica el actual ROADMAP": "el archivo" por "el actual" / "el activo", solo al principio y
# si lo que sigue parece un archivo (extensión, SIGLAS, o una palabra de voice.stt_vocabulary).
FILE_VERB = re.compile(
    r"^(?P<lead>\W*(?:oye\s+asia[\s,]+)?(?:explica|explicame|explícame|resume|resumeme|resúmeme)\s+)el\s+(?:actual|activo)\s+(?P<name>[\w.:/\-]+)",
    re.IGNORECASE,
)


def looks_like_file(name: str, vocabulary) -> bool:
    if re.search(r"\.[A-Za-z0-9]{1,5}$", name) or (len(name) > 1 and name.isupper()):
        return True

    return plain_words(name) in {plain_words(word) for word in vocabulary or []}


def fix_commands(text: str, vocabulary=()) -> str:
    """text con "en fondo"/"en fondant" finales cambiados por "a fondo" y "el actual X" por "el archivo X"."""
    text = DETAIL_END.sub(lambda match: "a fondo" + match.group("end"), text.strip())
    match = FILE_VERB.match(text)

    if match and looks_like_file(match.group("name"), vocabulary):
        text = f"{match.group('lead')}el archivo {text[match.start('name'):]}"

    return text
