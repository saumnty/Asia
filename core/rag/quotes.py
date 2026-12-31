"""Citas literales de los fragmentos, verificadas por código (fase H).

El modelo copia las líneas que responden la pregunta y el código comprueba que
existan; responde solo con las que sobreviven. Es lo mismo que hace la revisión
de código con sus citas (tools/review_findings.py).
"""
import re
import textwrap
from dataclasses import dataclass

from core import prompts
from core.rag.library import FRAGMENT_HEADER, ORIGIN_PREFIX, QA_SUFFIX, WIKI_SUFFIX, Library, without_source
from core.rag.tokens import tokenize
from tools.review_findings import clean_quote, locate_quote, squash

# "- [core/brain.py:40-55] línea copiada". La etiqueta es opcional: sin ella, la
# línea se busca en todos los fragmentos.
QUOTE = re.compile(r"^[\s*>-]*(?:\[([^\]\n]+)\]\s*:?\s*)?(.+)$", re.MULTILINE)
FIRST_LINE = re.compile(r":(\d+)(?:-\d+)?$")
# Lo que la redacción del modelo puede citar o nombrar, para comprobarlo.
CITED_LINES = re.compile(r"[\[`]([\w./\\-]+\.\w+):(\d+(?:[-–]\d+)?(?:,\s*\d+(?:[-–]\d+)?)*)[\]`]")
CITED_FILE = re.compile(r"\[([\w./\\-]+\.\w+)\]")
FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
FENCE_BLOCK = re.compile(r"(```[^\n]*\n.*?```)", re.DOTALL)
BACKTICKED = re.compile(r"`([^`\n]+)`")
DOUBLE_QUOTED = re.compile(r'["“]([^"”\n]+)["”]')
WORD = re.compile(r"\w+")
FILE_PATH = re.compile(r"[\w./\\-]+\.\w+")
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?!\w)")
# "`1.2`" o "`0.7 m/s`" entre comillas invertidas es un dato, no un nombre de código.
VALUE = re.compile(r"\d+(?:\.\d+)?(?:\s*[^\W\d]+(?:/[^\W\d]+)?)?")
TIME_UNITS = r"segundos?|seg|s|minutos?|min|horas?|h|milisegundos?|ms"
# "3 segundos": el número puede estar en la línea sin que la línea diga segundos.
TIMED = re.compile(rf"(?<![\w.])(\d+(?:\.\d+)?)\s*({TIME_UNITS})\b", re.IGNORECASE)
TIME_UNIT = re.compile(rf"\b(?:{TIME_UNITS})\b|_(?:s|ms)\b", re.IGNORECASE)
# "drop_client se define en...": decirlo exige citar su definición, no una llamada.
DEFINES = re.compile(r"\bdefin\w*|\bse encuentra\b|\bdeclar\w*|\bimplementad\w*", re.IGNORECASE)
# "Frase. [a.py:4] Otra.": la etiqueta es de la frase de antes.
TAG_AFTER_END = re.compile(rf"([.!?])((?:\s*{CITED_LINES.pattern})+)")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
LIST_MARKER = re.compile(r"\s*(?:\d+[.)]\s+|[-*]\s+)?")
CAMEL_CASE = re.compile(r"[a-z][a-z0-9]*[A-Z]")
# Una línea de código suelta, no una frase.
CODE_LINE = re.compile(r"\s*(?:import|from|def|class|return|if|for|while)\b|\s*[\w.]+\s*=[^=]")
# Una línea que es solo adorno: "=====" (subrayado RST), "-----", "*****", "~~~~", "####".
DECORATION = re.compile(r"^[ \t]*([=\-*~#])\1{2,}[ \t]*$", re.MULTILINE)
MIN_DRAFT_WORDS = 4
# "[a.py] 1-900": un rango así no es una cita, es el fragmento entero.
MAX_RANGE_LINES = 12
FALLBACK_FRAGMENTS = 3
FALLBACK_CHARS = 600
# Qué le pasa a una frase. Solo UNKNOWN_NAME la elimina; lo demás la deja marcada.
BAD_TAG = "etiqueta"
UNKNOWN_NAME = "nombre"
UNKNOWN_FIGURE = "dato"
NOT_DEFINED = "definición"


@dataclass
class Fragment:
    tag: str
    label: str
    text: str
    origin: str = ""


@dataclass(frozen=True)
class Quote:
    path: str
    line: int
    label: str
    text: str
    origin: str = ""

    @property
    def cite(self) -> str:
        return f"{self.path}:{self.line}" if self.line else self.path


def parse_fragments(context: str) -> list:
    """Los fragmentos del contexto. La primera línea de text dice dónde vive, no es del archivo."""
    headers = list(FRAGMENT_HEADER.finditer(context))
    fragments = []

    for i, header in enumerate(headers):
        end = headers[i + 1].start() if i + 1 < len(headers) else len(context)
        head, _, text = context[header.end():end].partition("Contenido:\n")
        origin = next((line.removeprefix(ORIGIN_PREFIX) for line in head.splitlines() if line.startswith(ORIGIN_PREFIX)), "")
        fragments.append(Fragment(header.group(1), header.group(2) or "", text.strip(), origin))

    return fragments


def without_decoration(context: str) -> str:
    """El contexto con las líneas de adorno vacías.

    El 7B repetía un subrayado RST de 70 "=" sin parar, y una línea así se
    verificaba como cita. Se vacían en vez de quitarse para que los números de
    línea de las citas sigan siendo los del archivo.
    """
    return DECORATION.sub("", context)


def parse_quotes(response: str) -> list:
    """[(etiqueta o None, línea)] de la respuesta del modelo."""
    return [(tag, clean_quote(text)) for tag, text in QUOTE.findall(response)]


def quote_at(fragment: Fragment, number: int) -> Quote:
    """La línea number de fragment.text tal como está en el archivo, no como la copió el modelo."""
    text = fragment.text.splitlines()[number - 1].rstrip()
    first = FIRST_LINE.search(fragment.tag)

    if not first:
        return Quote(fragment.tag, None, fragment.label, text, fragment.origin)

    # number cuenta la primera línea de text, que no es del archivo.
    return Quote(fragment.tag[:first.start()], int(first.group(1)) + number - 2, fragment.label, text, fragment.origin)


def first_line_of(fragment: Fragment) -> int:
    """El número en el archivo de la segunda línea de text (la primera dice de dónde es)."""
    first = FIRST_LINE.search(fragment.tag)
    return int(first.group(1)) if first else 1


def numbered_context(context: str) -> str:
    """El contexto con el número de cada línea citable delante ("41| texto").

    Para que el modelo devuelva solo números (extract_quote_numbers) y el código copie
    el texto exacto: copiar líneas enteras era lo más lento de /buscar en el 7B. La
    línea de origen (la primera de cada Contenido) y las vacías no llevan número.
    """
    fragments = parse_fragments(context)
    headers = list(FRAGMENT_HEADER.finditer(context))
    parts = [context[:headers[0].start()]] if headers else [context]

    for i, (header, fragment) in enumerate(zip(headers, fragments)):
        end = headers[i + 1].start() if i + 1 < len(headers) else len(context)
        head, _, _ = context[header.start():end].partition("Contenido:\n")
        lines = fragment.text.splitlines()
        start = first_line_of(fragment)
        numbered = lines[:1] + [
            f"{start + index}| {line}" if line.strip() else line for index, line in enumerate(lines[1:])
        ]
        parts.append(f"{head}Contenido:\n" + "\n".join(numbered) + "\n\n")

    return "".join(parts)


NUMBERS_ONLY = re.compile(r"[\d\s,;y–-]+")


def quoted_numbers(text: str):
    """[(primera, última)] si la cita son solo números de línea ("41, 43-45"); si no, None."""
    if not NUMBERS_ONLY.fullmatch(text) or not re.search(r"\d", text):
        return None

    spec = re.sub(r"\s*(?:;|\by\b)\s*", ",", text.strip()).strip(",")

    try:
        return line_ranges(spec)
    except ValueError:
        return None


def fragment_for(tag, fragments: list):
    """El fragmento de esa etiqueta: exacta, o el mismo archivo ("a.py" por "a.py:40-55")."""
    if tag is None:
        return None

    exact = next((f for f in fragments if f.tag == tag), None)

    if exact is not None:
        return exact

    path = FIRST_LINE.sub("", tag)
    return next((f for f in fragments if FIRST_LINE.sub("", f.tag) == path), None)


def numbered_quotes(tag, ranges, fragments: list) -> list:
    """Las líneas de esos números en su fragmento, tal como están; los que no existen se ignoran."""
    if tag is None:
        return []

    path = FIRST_LINE.sub("", tag)
    candidates = []

    # Primero el de la etiqueta; después los demás del mismo archivo. Sin repetir (por identidad:
    # Fragment no es hashable).
    for fragment in [fragment_for(tag, fragments)] + [f for f in fragments if FIRST_LINE.sub("", f.tag) == path]:
        if fragment is not None and all(fragment is not other for other in candidates):
            candidates.append(fragment)

    found = []

    for first, last in ranges:
        for number in range(first, min(last, first + MAX_RANGE_LINES - 1) + 1):
            for fragment in candidates:
                index = number - first_line_of(fragment) + 2
                lines = fragment.text.splitlines()

                if 1 < index <= len(lines) and lines[index - 1].strip():
                    found.append(quote_at(fragment, index))
                    break

    return found


def verify_quotes(response: str, context: str) -> list:
    """Las citas que existen en los fragmentos, sin repetir, normalizando espacios.

    Si la etiqueta es de otro fragmento, vale el fragmento donde está de verdad. Una
    cita de solo números ("[a.py:40-55] 41, 43") toma esas líneas del fragmento: el
    texto lo copia el código, no el modelo.
    """
    fragments = parse_fragments(context)
    verified = []

    for tag, text in parse_quotes(response):
        ranges = quoted_numbers(text)

        if ranges is not None:
            verified += numbered_quotes(tag, ranges, fragments)
            continue

        for fragment in sorted(fragments, key=lambda f: f.tag != tag):
            number = locate_quote(text, fragment.text)

            if number and number > 1:
                verified.append(quote_at(fragment, number))
                break

    return list(dict.fromkeys(verified))


def quotes_text(quotes: list) -> str:
    return "\n".join(f"[{quote.cite}] {quote.text.strip()}" for quote in quotes)


def is_thin(answer: str) -> bool:
    """True si la redacción no llega a una frase: es solo una etiqueta o una línea de código."""
    text = BACKTICKED.sub(" ", FENCE.sub(" ", CITED_FILE.sub(" ", CITED_LINES.sub(" ", answer))))
    lines = [line for line in text.splitlines() if line.strip()]

    if len(WORD.findall(text)) < MIN_DRAFT_WORDS:
        return True

    return len(lines) == 1 and bool(CODE_LINE.match(lines[0]))


def without_tags(text: str) -> str:
    return CITED_FILE.sub(" ", CITED_LINES.sub(" ", text))


def prose_sentences(text: str):
    """Las frases de un tramo sin bloques de código; el número de una lista no acaba una frase."""
    for line in TAG_AFTER_END.sub(r"\2\1", text).splitlines():
        if line.strip():
            marker = LIST_MARKER.match(line).group()
            first, *rest = SENTENCE_END.split(line[len(marker):].rstrip())
            yield marker + first
            yield from rest


def draft_sentences(answer: str) -> list:
    """Las frases de la redacción. Un bloque de código o una etiqueta suelta son de la frase de antes."""
    sentences = []

    def attach(text):
        if sentences:
            sentences[-1] += f"\n{text}"
        else:
            sentences.append(text)

    for i, part in enumerate(FENCE_BLOCK.split(answer)):
        if i % 2:
            attach(part)
            continue

        for sentence in prose_sentences(part):
            if WORD.search(without_tags(sentence)):
                sentences.append(sentence)
            else:
                attach(sentence)

    return sentences


def line_ranges(spec: str) -> list:
    """"289, 290-292" -> [(289, 289), (290, 292)]."""
    ranges = []

    for part in spec.split(","):
        first, _, last = part.strip().replace("–", "-").partition("-")
        ranges.append((int(first), int(last or first)))

    return ranges


def cited_lines(sentence: str, quotes: list) -> tuple:
    """(las líneas verificadas que cita la frase, sus etiquetas que no tocan ninguna)."""
    own, unverified = [], []

    for match in CITED_LINES.finditer(sentence):
        ranges = line_ranges(match.group(2))
        found = [
            quote for quote in quotes
            if quote.path == match.group(1) and quote.line and any(first <= quote.line <= last for first, last in ranges)
        ]
        own += found

        if not found:
            unverified.append(match.group(0))

    own += [quote for quote in quotes if not quote.line and quote.path in CITED_FILE.findall(sentence)]
    return own, unverified


def is_identifier(word: str) -> bool:
    # Solo camelCase: "PowerShell" o "ChromaDB" son nombres, no código.
    return "_" in word or bool(CAMEL_CASE.match(word))


def unknown_names(answer: str, context: str) -> list:
    """Los archivos, el código y los identificadores de la redacción que no están en los fragmentos."""
    text = CITED_LINES.sub(" ", answer)
    code = [line for block in FENCE.findall(text) for line in block.splitlines() if line.strip()]
    text = FENCE.sub(" ", text)
    code += CITED_FILE.findall(text) + [item for item in BACKTICKED.findall(text) if not VALUE.fullmatch(item.strip())]
    known = squash(context)
    words = set(WORD.findall(context))

    # "os.replace()" nombra lo que el código llama con argumentos.
    unknown = [item.strip() for item in code if squash(item.strip(" .,:;").removesuffix("()")) not in known]
    unknown += [word for word in WORD.findall(BACKTICKED.sub(" ", text)) if is_identifier(word) and word not in words]
    return list(dict.fromkeys(unknown))


def unknown_quoted(sentence: str, context: str) -> list:
    """Lo entrecomillado que no está en context, como palabra entera: "w" no está en "write"."""
    text = FENCE.sub(" ", without_tags(sentence))
    return [item for item in DOUBLE_QUOTED.findall(text) if not re.search(rf"(?<!\w){re.escape(item)}(?!\w)", context)]


def prose_of(sentence: str) -> str:
    """La frase sin etiquetas, sin número de lista y sin código, que se comprueba como nombre."""
    text = BACKTICKED.sub(" ", FENCE.sub(" ", without_tags(sentence)))
    return LIST_MARKER.sub("", text, count=1)


def unknown_figures(sentence: str, own: list) -> list:
    """Los números que no están en las líneas citadas y las unidades de tiempo que esas líneas no dicen."""
    values = [item for item in BACKTICKED.findall(without_tags(sentence)) if VALUE.fullmatch(item.strip())]
    prose = " ".join([prose_of(sentence), *values])
    lines = "\n".join(quote.text for quote in own)
    known = set(NUMBER.findall(lines)) | {str(quote.line) for quote in own}
    unknown = [number for number in NUMBER.findall(prose) if number not in known]

    if not TIME_UNIT.search(lines):
        unknown += [f"{number} {unit}" for number, unit in TIMED.findall(prose)]

    return unknown


def is_defined(name: str, own: list) -> bool:
    name = re.escape(name)
    definition = rf"\b(?:def|class)\s+{name}\b|\b{name}[\"']?\s*[:=]"
    return any(re.search(definition, quote.text) for quote in own)


def undefined_names(sentence: str, own: list) -> list:
    """Los nombres que la frase dice definidos sin que ninguna línea citada los defina."""
    prose = prose_of(sentence)

    if not DEFINES.search(prose):
        return []

    names = [item.removesuffix("()") for item in BACKTICKED.findall(without_tags(sentence))]
    names = [name for name in names if WORD.fullmatch(name)]
    names += [word for word in WORD.findall(FILE_PATH.sub(" ", prose)) if is_identifier(word)]
    return [name for name in dict.fromkeys(names) if not is_defined(name, own)]


def sentence_problems(sentence: str, quotes: list, question: str = "") -> list:
    """[(motivo, detalle)] de la frase, comprobada contra sus líneas citadas.

    Sin ninguna línea citada, sus nombres se comprueban contra todas las verificadas:
    no llevar etiqueta no puede ser la forma de colar un nombre inventado. Un nombre
    de la pregunta lo puso el usuario: repetirlo no es inventarlo.
    """
    own, unverified = cited_lines(sentence, quotes)
    lines = "\n".join(f"{quote.path} {quote.label} {quote.text}" for quote in own or quotes)
    known = f"{lines}\n{question}"
    problems = [(UNKNOWN_NAME, name) for name in unknown_names(sentence, known)]
    problems += [(BAD_TAG, tag) for tag in unverified]

    if not own:
        return problems + ([] if unverified else [(BAD_TAG, "sin etiqueta")])

    problems += [(UNKNOWN_FIGURE, item) for item in unknown_quoted(sentence, known)]
    problems += [(UNKNOWN_FIGURE, figure) for figure in unknown_figures(sentence, own)]
    problems += [(NOT_DEFINED, name) for name in undefined_names(sentence, own)]
    return problems


def marked(sentence: str) -> str:
    return f"{sentence}\n{prompts.UNCITED}" if sentence.endswith("```") else f"{sentence} {prompts.UNCITED}"


def check_draft(answer: str, quotes: list, question: str = "") -> tuple:
    """(frases que se muestran, [(marcada, problemas)], [(eliminada, problemas)])."""
    shown, uncited, removed = [], [], []

    for sentence in draft_sentences(answer):
        problems = sentence_problems(sentence, quotes, question)

        if any(kind == UNKNOWN_NAME for kind, _ in problems):
            removed.append((sentence, problems))
        elif problems:
            uncited.append((sentence, problems))
            shown.append(marked(sentence))
        else:
            shown.append(sentence)

    return shown, uncited, removed


def run_cite(run: list) -> str:
    """"40" o "40-45": las líneas de un tramo."""
    first, last = run[0], run[-1]
    return str(first.line) if first.line == last.line else f"{first.line}-{last.line}"


def run_text(run: list) -> str:
    return textwrap.indent(textwrap.dedent("\n".join(quote.text for quote in run)), "  ")


def block_of(runs: list) -> list:
    """Los tramos de un archivo y sección bajo una cabecera: ["core/brain.py:40-45, 60 (Brain.process)", texto].

    Con números de línea, los tramos van separados por una línea en blanco. En una
    página web los números no significan nada para quien lee: la cabecera es la
    página y "…" marca lo que se salta entre tramos.
    """
    first = runs[0][0]
    label = f" ({first.label})" if first.label else ""

    if first.origin:
        return [f"{first.origin}{label}", "\n  …\n".join(run_text(run) for run in runs)]

    lines = ", ".join(run_cite(run) for run in runs if run[0].line)
    cite = f"{first.path}:{lines}" if lines else first.path
    return [f"{cite}{label}", "\n\n".join(run_text(run) for run in runs)]


def verified_lines(quotes: list) -> str:
    """Las citas verificadas por archivo, juntando las seguidas. Las escribe el código.

    Una cabecera por archivo, sección y origen (antes se repetía en cada tramo: en la
    documentación de Python salían 8 iguales seguidas).
    """
    by_file = {}

    for quote in quotes:
        by_file.setdefault(quote.path, []).append(quote)

    blocks = []

    for group in by_file.values():
        runs = []

        for quote in sorted(group, key=lambda q: q.line or 0):
            # Con la misma etiqueta: los bloques de un modelo numeran sus líneas por separado.
            run = next((r for r in runs if quote.line and r[-1].line == quote.line - 1 and r[-1].label == quote.label), None)

            if run:
                run.append(quote)
            else:
                runs.append([quote])

        by_header = {}

        for run in runs:
            by_header.setdefault((run[0].label, run[0].origin), []).append(run)

        for header, text in map(block_of, by_header.values()):
            # Dos archivos con la misma página y sección (los fragmentos de una página web): una cabecera.
            if blocks and blocks[-1][0] == header:
                blocks[-1][1] += f"\n  …\n{text}"
            else:
                blocks.append([header, text])

    # Lo que viene de fuera no se puede confundir con lo que hay en sus proyectos.
    outside = from_outside([quote.path for quote in quotes])
    return f"{prompts.VERIFIED_LINES}\n\n" + "\n\n".join(outside + [f"{h}\n{t}" for h, t in blocks])


def from_outside(tags: list) -> list:
    """El aviso de que viene de Wikipedia o de Stack Exchange, no de sus proyectos."""
    notices = [(WIKI_SUFFIX, prompts.FROM_WIKIPEDIA), (QA_SUFFIX, prompts.FROM_QA)]
    return [notice for suffix, notice in notices if any(suffix in tag for tag in tags)]


# Lo que dice cómo se pregunta, no qué se busca.
ASKING = "dime explica explicame sirve hace hacer puedo significa definicion sabes what how does"


def has_term(shown: list, questions) -> bool:
    """True si en algún fragmento mostrado están todas las palabras con contenido de alguna de las preguntas."""
    texts = [set(tokenize(text)) for text in shown]
    asking = set(tokenize(ASKING))
    sources = Library().all()

    for question in questions:
        for source in sources:                  # «en wikipedia» nombra la fuente, no es lo buscado
            question = without_source(question, source)

        wanted = set(tokenize(question)) - asking

        if wanted and any(wanted <= text for text in texts):
            return True

    return False


def best_fragments(context: str, *questions: str) -> str:
    """Los mejores fragmentos tal cual: lo que se muestra si no hay citas verificadas. Con questions, la cabecera no
    dice que no hubo respuesta si alguno trae lo que se buscó."""
    fragments = parse_fragments(context)[:FALLBACK_FRAGMENTS]
    blocks = from_outside([fragment.tag for fragment in fragments])

    shown = []

    for fragment in fragments:
        text = fragment.text.partition("\n")[2].strip()
        cut = "…" if len(text) > FALLBACK_CHARS else ""
        place = f"[{fragment.origin or fragment.tag}] {fragment.label}".strip()
        blocks.append(f"{place}\n{text[:FALLBACK_CHARS]}{cut}")
        shown.append(f"{fragment.label}\n{text[:FALLBACK_CHARS]}")

    header = prompts.FRAGMENTS_WITH_TERM if has_term(shown, questions) else prompts.NO_DIRECT_ANSWER
    return f"{header}\n\n" + "\n\n".join(blocks)
