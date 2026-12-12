"""«Repite tal cual: X»: la respuesta es X y nada más, sin pasar por el modelo.

El modelo añadía frases («Espero que estén bien…») o se negaba con «Te amo». Solo se toma el
texto cuando la orden dice que sea literal (tal cual, textualmente…) o cuando es una frase
afectiva corta y conocida («di te amo»). Ante cualquier duda, None: decide el modelo.
"""
import re

from core.fixed_intents import same_length_plain

MAX_CHARS = 500

MARK = (
    r"(?:tal\s+cual|textualmente|literalmente|palabra\s+por\s+palabra|al\s+pie\s+de\s+la\s+letra"
    r"|exactamente\s+(?:como\s+(?:esta|lo\s+escribo)|igual))"
)
START = r"(?:(?:oye\s+)?asia[,\s]+)?(?:(?:por\s+favor|puedes|podrias)\s+)*"
VERB = r"(?P<verb>repite|repiteme|repetir|di|dilo)"
POLITE = r"(?:\s+por\s+favor)?"

BEFORE = re.compile(rf"{START}{VERB}{POLITE}\s+{MARK}\s*[:,\-]?\s*(?P<x>.+)")
AFTER = re.compile(rf"{START}{VERB}{POLITE}\s+(?P<x>.+?)\s+{MARK}")

# Sin la marca, solo estas frases: «di te amo». Cualquier otra cosa («di qué hora es») sigue al modelo.
AFFECTIVE = re.compile(
    r"(?:te\s+(?:amo|quiero|adoro|extrano|felicito)(?:\s+(?:mucho|muchisimo|un\s+monton))?|te\s+echo\s+de\s+menos"
    r"|(?:muchas\s+|mil\s+)?gracias|hola|buenos\s+dias|buenas\s+tardes|buenas\s+noches|feliz\s+cumpleanos"
    r"|feliz\s+navidad|feliz\s+ano\s+nuevo|buen\s+provecho|felicidades|lo\s+siento|perdon|adios|hasta\s+luego)"
)
BARE = re.compile(rf"{START}(?P<verb>di|dilo|repite|repiteme){POLITE}\s+(?P<x>.+)")

# «repite lo que dije tal cual» pide otra cosa: repetir algo que ya salió, no este texto.
REFERENCE = re.compile(
    r"(?:lo|eso|esto|aquello|todo|ello)\b|(?:la|el)\s+(?:ultim[ao]|anterior|respuesta|pregunta|mensaje|texto|frase\s+(?:que|de))\b"
    r"|(?:la|el)\s+(?:palabra|letra|nombre)\b|(?:tu|mi|su)\s+(?:respuesta|pregunta|mensaje|ultim[ao])\b|lo\s+que\b|otra\s+vez\b"
)
# Sin dos puntos, «di tal cual qué piensas» pide franqueza, no un eco.
QUESTION_WORD = re.compile(r"(?:que|como|cual(?:es)?|quien(?:es)?|cuando|donde|cuanto|por\s+que|si|lo\s+que|sobre)\b")
UNWRAP = "«»\"'“”‘’ "


def literal_text(text: str):
    """El texto que hay que devolver tal cual, o None si el mensaje no pide eso."""
    if not text or "\n" in text.strip() or len(text) > MAX_CHARS + 80:
        return None

    # same_length_plain mantiene las posiciones: el texto devuelto sale del original.
    # Espacios colapsados (acota el coste de las regex) y sin «¿¡».
    original = " ".join(text.replace("¿", " ").replace("¡", " ").split())
    plain = same_length_plain(original)

    if len(plain) != len(original):
        return None

    marked = False

    if match := BEFORE.fullmatch(plain):
        marked = True
    elif match := AFTER.fullmatch(plain):
        # Con la marca al final solo vale una frase entre comillas o una afectiva: «repite el informe tal cual» no.
        dicho = original[match.start("x"):match.end("x")].strip()
        entre_comillas = dicho[:1] in "«\"“'‘" and dicho[-1:] in "»\"”'’"

        if not (entre_comillas or AFFECTIVE.fullmatch(same_length_plain(dicho).strip(" .!,"))):
            return None

        marked = True
    elif (match := BARE.fullmatch(plain)) and AFFECTIVE.fullmatch(match.group("x").strip(" .!,")):
        pass
    else:
        return None

    x = original[match.start("x"):match.end("x")].strip()
    colon = bool(re.match(rf"{START}{VERB}{POLITE}\s+{MARK}\s*:", plain))

    if marked and not colon:
        # Sin dos puntos, la orden solo vale si lo que sigue es una frase para decir, no una consulta.
        first = same_length_plain(x)

        if REFERENCE.match(first) or QUESTION_WORD.match(first) or len(x.split()) > 30:
            return None

    x = x.strip(UNWRAP) if x[:1] in "«\"“'‘" and x[-1:] in "»\"”'’" else x.strip()

    if not any(c.isalnum() for c in x) or len(x) > MAX_CHARS:
        return None

    return x
