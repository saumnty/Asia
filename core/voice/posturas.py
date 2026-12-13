"""Las opiniones de una reunión, citadas tal como se oyeron y sin modelo.

El modelo resumía «fue la decisión correcta» como «incorrecta», llamaba «narrador» a varias personas y daba una
pregunta por postura. Con opiniones en lo oído, la respuesta la arma este código: cada postura es la frase textual
(no se puede invertir), las preguntas van aparte y no se atribuye nada a nadie (no se sabe quién habla). Sin
ninguna opinión reconocida devuelve None y resume el modelo.
"""
import re
from pathlib import Path

from core.quien_es import allowed_edits, edits
from core.rag.tokens import without_accents
from core.web.consulta import palabras

HEADER = "Posturas, con las palabras que se oyeron:"
QUESTIONS = "Preguntas que se hicieron (no son posturas):"
DOUBTFUL = "Nombres que quizá oí mal (posible error de transcripción):"
MORE = "(Hay {n} más en lo que se oyó.)"
MAX_POSITIONS = 6
MAX_QUESTIONS = 3
MAX_WORDS = 45
MIN_QUESTION_WORDS = 4     # «¿Qué es eso?» no dice de qué se preguntaba

SENTENCE_END = re.compile(r"(?<=[.!?…])\s+|\s+(?=¿)")
ADJECTIVE = (r"(?:correct\w+|incorrect\w+|acertad\w+|equivocad\w+|buen[oa]?s?|mal[oa]?s?|mejor\w*|peor\w*|error"
             r"|acierto|just[oa]s?|injust\w+|necesari\w+|important\w+|fundamental\w*|decision)")
OPINION = re.compile(
    r"\b(?:creo|creemos|pienso|pensamos|opino|opinamos|considero|consideramos|me parece|nos parece|me parecio"
    r"|para mi(?=[,\s]+(?:que|fue|es|era|ha|no|si|lo|la|el)\b)|en mi opinion|desde mi punto de vista|yo digo|diria"
    r"|de acuerdo|en desacuerdo|no comparto|comparto|coincido|me gusta\w*|me encanta\w*|la verdad|sin duda"
    r"|deberia\w*|habria que|hay que|no hay que"
    r"|(?:fue|fueron|es|son|era|eran|sera|seria|ha sido|han sido)(?: \w+){0,2} " + ADJECTIVE + r")\b")
# Una pregunta que Whisper dejó sin signos: «X hizo bien en … o hizo las cosas mal».
DILEMMA = re.compile(r"\b(?:hizo|hicieron|fue|es|esta) (?:bien|mal|correct\w+|un error)\b.*\bo (?:hizo|hicieron|fue|es|esta|no)\b")
PROPER = re.compile(r"[A-ZÁÉÍÓÚÑ][a-záéíóúüñ'-]{2,}(?: [A-ZÁÉÍÓÚÑ][a-záéíóúüñ'-]+)*")


def sentences(heard: str) -> list:
    return [s.strip() for s in SENTENCE_END.split(" ".join((heard or "").split())) if s.strip()]


def is_question(sentence: str) -> bool:
    marked = "¿" in sentence or sentence.rstrip('»" ').endswith("?")
    return marked or bool(DILEMMA.search(without_accents(sentence.lower())))


def is_opinion(sentence: str) -> bool:
    return not is_question(sentence) and bool(OPINION.search(without_accents(sentence.lower())))


def quote(sentence: str) -> str:
    """La frase entre comillas, sin cambiar una palabra; si es muy larga, se corta y se ve que sigue."""
    words = sentence.strip(' «»"').split()
    text = " ".join(words[:MAX_WORDS]).rstrip(".,;:")
    return f"«{text}{'…' if len(words) > MAX_WORDS else ''}»"


def proper_names(heard: str) -> list:
    """Los nombres propios que se ven: con mayúscula y no al principio de una frase."""
    names = []

    for sentence in sentences(heard):
        rest = sentence.lstrip("¿¡«\" ").partition(" ")[2]
        names += PROPER.findall(rest)

    return list(dict.fromkeys(names))


def doubtful_names(heard: str, known=None) -> list:
    """Los que la copia local no conoce, y los que aparecen escritos de dos formas casi iguales.

    known: función(nombre) -> True, False o None (no se puede saber).
    """
    names = proper_names(heard)
    plain = {name: " ".join(palabras(name)) for name in names}
    doubtful = []

    for name in names:
        twin = any(plain[other] != plain[name] and edits(plain[name], plain[other]) <= allowed_edits(plain[name])
                   for other in names)

        if twin or (known is not None and known(name) is False):
            doubtful.append(name)

    return doubtful


def names_note(heard: str, known=None) -> str:
    names = doubtful_names(heard, known)
    return f"{DOUBTFUL} {', '.join(names)}." if names else ""


def summary(heard: str, known=None):
    """La respuesta con las posturas citadas, o None si no se reconoce ninguna."""
    found = sentences(heard)
    opinions = list(dict.fromkeys(s for s in found if is_opinion(s)))

    if not opinions:
        return None

    lines = [HEADER] + [f"• {quote(s)}" for s in opinions[:MAX_POSITIONS]]

    if len(opinions) > MAX_POSITIONS:
        lines.append(MORE.format(n=len(opinions) - MAX_POSITIONS))

    questions = [s for s in found if is_question(s) and len(s.split()) >= MIN_QUESTION_WORDS][:MAX_QUESTIONS]

    if questions:
        lines += [QUESTIONS] + [f"• {quote(s)}" for s in questions]

    if note := names_note(heard, known):
        lines.append(note)

    return "\n".join(lines)


def title_known(archive, name: str) -> bool:
    """Algún título de la copia local lleva todas las palabras del nombre."""
    from libzim.suggestion import SuggestionSearcher

    wanted = set(palabras(name))
    found = SuggestionSearcher(archive).suggest(name).get_results(0, 30)

    for result in found:
        path = getattr(result, "path", result)

        if wanted <= set(palabras(archive.get_entry_by_path(path).title)):
            return True

    return False


def local_names():
    """known() sobre la Wikipedia local, o None si no está instalada."""
    from core.web.busqueda import MotorWikipediaLocal

    try:
        from libzim.reader import Archive

        source = MotorWikipediaLocal()._fuente()

        if source is None:
            return None

        archive = Archive(str(Path(source.path)))
    except Exception:
        return None

    def known(name):
        try:
            return title_known(archive, name)
        except Exception:
            return None

    return known
