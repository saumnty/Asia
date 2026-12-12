"""«Repite tal cual: X»: la respuesta es X y nada más, sin pasar por el modelo.

El modelo añadía frases («Espero que estén bien…») o se negaba con «Te amo». Se toma el texto
cuando la orden dice que sea literal (tal cual, textualmente…) o cuando es «di X» / «repite X»
con X una frase corta que no pide nada («di qué hora es», «di un chiste» van al modelo).
«di X lo más alargado posible» alarga las vocales de X. Ante cualquier duda, None: decide el modelo.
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

# Sin la marca, una frase afectiva o una corta que no pida nada (REQUEST_START, REQUEST_ANY).
AFFECTIVE = re.compile(
    r"(?:te\s+(?:amo|quiero|adoro|extrano|felicito)(?:\s+(?:mucho|muchisimo|un\s+monton))?|te\s+echo\s+de\s+menos"
    r"|(?:muchas\s+|mil\s+)?gracias|hola|buenos\s+dias|buenas\s+tardes|buenas\s+noches|feliz\s+cumpleanos"
    r"|feliz\s+navidad|feliz\s+ano\s+nuevo|buen\s+provecho|felicidades|lo\s+siento|perdon|adios|hasta\s+luego)"
)
BARE = re.compile(rf"{START}(?P<verb>di|dilo|repite|repiteme){POLITE}(?P<sep>\s*[:,]\s*|\s+)(?P<x>.+)")
BARE_MAX_WORDS = 8
BARE_MAX_CHARS = 80

TAIL_POLITE = re.compile(r"(?:\s*,)?\s+por\s+favor\s*[.!]*$")
STRETCH = re.compile(
    r"(?:\s*,)?\s+(?:(?:(?:lo\s+mas|muy|bien|super)\s+)?(?:alargad|estirad)[oa](?:\s+posible)?"
    r"|lo\s+mas\s+larg[oa](?:\s+posible)?|alargando(?:\s+mucho)?(?:\s+las\s+vocales)?)\s*[.!]*$"
)
# Letras alargadas como mucho, entre todas las vocales, y veces que se repite cada una.
STRETCH_TOTAL = 240
STRETCH_MIN, STRETCH_MAX = 3, 12
VOWELS = re.compile(r"[aeiouáéíóúü]", re.IGNORECASE)

# X que pide algo en vez de ser la frase: «di la hora», «di algo bonito», «di hola en inglés».
REQUEST_START = re.compile(
    r"(?:un|una|unos|unas|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|\d|el|la|los|las|lo|le|les|me|nos"
    r"|algo|algun[oa]?s?|otr[oa]s?|mas|menos|tod[oa]s?|est[eao]s?|es[eao]s?|aquel\w*|mis?|tus?|sus?|nuestr[oa]s?"
    r"|en|de|del|al|a|con|sin|y|o|por|para|entonces|primero|solo)\b"
)
REQUEST_ANY = re.compile(
    r"\b(?:chistes?|nombres?|palabras?|frases?|numeros?|ejemplos?|cosas?|color(?:es)?|adivinanzas?|trabalenguas"
    r"|poemas?|cuentos?|abecedario|alfabeto|refran(?:es)?|veces|al\s+reves"
    r"|en\s+(?:ingles|frances|aleman|italiano|portugues|japones|chino|coreano|ruso|latin|voz|mayusculas|minusculas"
    r"|morse|binario)|despacio|rapido|susurrando|gritando|cantando|rimando|deletre\w+|alargad\w+|estirad\w+)\b"
)

# «repite lo que dije tal cual» pide otra cosa: repetir algo que ya salió, no este texto.
REFERENCE = re.compile(
    r"(?:lo|eso|esto|aquello|todo|ello)\b|(?:la|el)\s+(?:ultim[ao]|anterior|respuesta|pregunta|mensaje|texto|frase\s+(?:que|de))\b"
    r"|(?:la|el)\s+(?:palabra|letra|nombre)\b|(?:tu|mi|su)\s+(?:respuesta|pregunta|mensaje|ultim[ao])\b|lo\s+que\b|otra\s+vez\b"
)
# Sin dos puntos, «di tal cual qué piensas» pide franqueza, no un eco.
QUESTION_WORD = re.compile(r"(?:que|como|cual(?:es)?|quien(?:es)?|cuando|donde|cuanto|por\s+que|si|lo\s+que|sobre)\b")
UNWRAP = "«»\"'“”‘’ "


# «repite lo que dije (tal cual)»: el mensaje anterior del usuario, sin modelo.
SAID_BEFORE = re.compile(
    rf"{START}(?:repite|repiteme|repetir|di|dime|dilo){POLITE}(?:\s+{MARK})?\s+"
    r"(?:lo\s+que\s+(?:(?:yo\s+)?(?:te\s+)?(?:acabo\s+de\s+decir|dije|he\s+dicho))(?:\s+antes)?"
    r"|mi\s+(?:ultimo\s+mensaje|mensaje\s+anterior|ultima\s+frase))"
    rf"(?:\s+{MARK})?{POLITE}\s*[.!?]*"
)
NOTHING_SAID = "Todavía no me has dicho nada que repetir."

# «mucho gusto» el modelo lo contestaba como una despedida.
GREETING = re.compile(
    rf"(?:(?:oye|hola)[,\s]+)?(?:asia[,\s]+)?(?:mucho\s+gusto|un\s+gusto|encantad[oa](?:\s+de\s+conocerte)?)"
    r"(?:\s+en\s+conocerte)?(?:[,\s]+asia)?\s*[.!]*"
)
GREETING_REPLY = "El gusto es mío. ¿En qué te ayudo?"


def normalized(text: str) -> str:
    """En minúsculas, sin acentos, sin «¿¡» y con un solo espacio."""
    return same_length_plain(" ".join((text or "").replace("¿", " ").replace("¡", " ").split()))


def asks_what_i_said(text: str) -> bool:
    return bool(SAID_BEFORE.fullmatch(normalized(text)))


def greeting_reply(text: str):
    return GREETING_REPLY if GREETING.fullmatch(normalized(text)) else None


def stretched(x: str) -> str:
    """«Te amo» → cada vocal repetida; el total queda acotado para que se pueda leer en voz alta."""
    count = len(VOWELS.findall(x))
    times = max(STRETCH_MIN, min(STRETCH_MAX, STRETCH_TOTAL // count)) if count else 1
    return VOWELS.sub(lambda m: m[0] + m[0].lower() * (times - 1), x)


# Cuánto más despacio habla la voz una frase «lo más alargado posible» (1 = lo normal de la voz).
STRETCH_SPEECH = 2.5


class Alargado(str):
    """En pantalla, la versión con las vocales repetidas; la voz dice .voz (la frase sin repetir letras, que
    Piper deformaba: «amoodoro») más despacio (.lentitud)."""

    lentitud = STRETCH_SPEECH

    def __new__(cls, screen: str, voz: str):
        made = super().__new__(cls, screen)
        made.voz = voz
        return made


def is_quoted(x: str) -> bool:
    return x[:1] in "«\"“'‘" and x[-1:] in "»\"”'’"


def is_short_phrase(x: str, said_literally: bool) -> bool:
    """X (en minúsculas y sin acentos) es la frase que se quiere oír. said_literally: con comillas o dos puntos."""
    words = x.strip(UNWRAP + ".,!?")

    if AFFECTIVE.fullmatch(words):
        return True

    if len(words) > BARE_MAX_CHARS or len(words.split()) > BARE_MAX_WORDS:
        return False

    if said_literally:
        return True

    return not (REFERENCE.match(words) or QUESTION_WORD.match(words)
                or REQUEST_START.match(words) or REQUEST_ANY.search(words))


def literal_text(text: str):
    """El texto que hay que devolver (tal cual o alargado), o None si el mensaje no pide eso."""
    if not text or "\n" in text.strip() or len(text) > MAX_CHARS + 80:
        return None

    # same_length_plain mantiene las posiciones: el texto devuelto sale del original.
    # Espacios colapsados (acota el coste de las regex) y sin «¿¡».
    original = " ".join(text.replace("¿", " ").replace("¡", " ").split())
    plain = same_length_plain(original)

    if len(plain) != len(original):
        return None

    marked = stretch = False

    if match := BEFORE.fullmatch(plain):
        marked = True
    elif match := AFTER.fullmatch(plain):
        # Con la marca al final solo vale una frase entre comillas o una afectiva: «repite el informe tal cual» no.
        dicho = original[match.start("x"):match.end("x")].strip()
        entre_comillas = is_quoted(dicho)

        if not (entre_comillas or AFFECTIVE.fullmatch(same_length_plain(dicho).strip(" .!,"))):
            return None

        marked = True
    else:
        # «… lo más alargado posible» y «por favor» del final no son parte de la frase.
        # «por favor» puede ir antes o después de «alargado».
        for tail_of in (TAIL_POLITE, STRETCH, TAIL_POLITE):
            if tail := tail_of.search(plain):
                stretch = stretch or tail_of is STRETCH
                plain, original = plain[:tail.start()], original[:tail.start()]

        if not (match := BARE.fullmatch(plain)):
            return None

        literally = ":" in match["sep"] or is_quoted(original[match.start("x"):match.end("x")].strip(" .!,"))

        if not is_short_phrase(match["x"], literally):
            return None

    x = original[match.start("x"):match.end("x")].strip()
    colon = bool(re.match(rf"{START}{VERB}{POLITE}\s+{MARK}\s*:", plain))

    if marked and not colon:
        # Sin dos puntos, la orden solo vale si lo que sigue es una frase para decir, no una consulta.
        first = same_length_plain(x)

        if REFERENCE.match(first) or QUESTION_WORD.match(first) or len(x.split()) > 30:
            return None

    if not marked and is_quoted(x.rstrip(" .!,")):
        x = x.rstrip(" .!,")

    x = x.strip(UNWRAP) if is_quoted(x) else x.strip()

    if not any(c.isalnum() for c in x) or len(x) > MAX_CHARS:
        return None

    return Alargado(stretched(x), x) if stretch else x
