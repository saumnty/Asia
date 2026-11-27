"""La biblioteca: fuentes con nombre, una colección por fuente (fase H).

Cada fuente es un proyecto, un reporte o unas notas, en
data/biblioteca/fuentes.json. La búsqueda recorre todas, salvo que la pregunta
diga "en <fuente>".
"""
import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import PurePosixPath

from core import paths
from core.atomic_write import write_json_atomic
from core.rag.tokens import without_accents
from core.rag.vector_store import safe_collection_name

ENCYCLOPEDIA = "enciclopedia"
# Un sitio de Stack Exchange en .zim (fase H, capa 4).
QUESTIONS = "preguntas"
KINDS = ("proyecto", "reporte", "notas", "documentacion", ENCYCLOPEDIA, QUESTIONS)
# Las que son un .zim: no se indexan, se busca en el archivo.
ZIM_KINDS = (ENCYCLOPEDIA, QUESTIONS)
DEFAULT_KIND = "proyecto"
LANGUAGES = ("es", "en")
DEFAULT_LANGUAGE, ENGLISH_SOURCE = LANGUAGES
ORIGIN_PREFIX = "Página: "
# Las etiquetas de un artículo de Wikipedia: "Camberra.wiki:12".
WIKI_SUFFIX = ".wiki"
# Las de una página de pregunta: "robotics_103415.qa:12".
QA_SUFFIX = ".qa"
FRAGMENT_HEADER = re.compile(r"^--- \[(.+?)\](?: (.+))? ---$", re.MULTILINE)
REFUSAL = re.compile(
    r"\bno (lo |la |se )?(encontr|encuentr|hay informacion|tengo informacion|dispongo|puedo (responder|determinar))"
    r"|fragmentos( \w+)? no (responden|contienen|mencionan|incluyen|dicen|hablan|tienen)"
)
# Con esto ya hay algo de contenido: es una respuesta parcial.
PARTIAL = re.compile(r"\[[^\]]+:\d|\bpero\b|\bsin embargo\b")
MAX_TRANSLATION_CHARS = 300
REFUSAL_MAX_CHARS = 300
REFUSAL_OPENING = 150


@dataclass
class Source:
    name: str
    kind: str
    path: str
    collection: str
    fragments: int = 0
    indexed: str = ""
    # Para documentación con página pública: "https://docs.ros.org/en/jazzy/{}.html".
    url: str = ""
    license: str = ""
    # Solo se consulta con "en <fuente>".
    named_only: bool = False
    language: str = DEFAULT_LANGUAGE
    # Sus fragmentos pueden salir hacia un proveedor externo (/publica).
    publica: bool = False


class Library:
    def __init__(self, path=None):
        self.path = path or paths.SOURCES_FILE

    def all(self) -> list:
        if not self.path.exists():
            return []

        return [Source(**source) for source in json.loads(self.path.read_text(encoding="utf-8"))]

    def get(self, name: str):
        return next((s for s in self.all() if s.name.lower() == name.lower()), None)

    def save(
        self, name: str, kind: str, path: str, fragments: int, url: str = "", license: str = "",
        named_only: bool = False, language: str = DEFAULT_LANGUAGE, publica: bool = False,
    ) -> Source:
        """Añade la fuente o actualiza la que ya tiene ese nombre."""
        source = Source(
            name, kind, path, safe_collection_name(name), fragments,
            datetime.now().isoformat(timespec="seconds"), url, license, named_only, language, publica,
        )
        self.write([s for s in self.all() if s.name.lower() != name.lower()] + [source])
        return source

    def set_public(self, name: str, publica: bool):
        """Marca la fuente como pública o privada. None si no existe."""
        source = self.get(name)

        if source is None:
            return None

        source.publica = publica
        self.write([source if s.name == source.name else s for s in self.all()])
        return source

    def write(self, sources: list):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(self.path, [asdict(s) for s in sources])


def source_pattern(source) -> str:
    """"en <fuente>" o "in <fuente>". El número puede ir separado: "ROS 2" es la fuente ros2."""
    name = re.sub(r"(?<=[A-Za-z])(?=\d)", " ?", re.escape(source.name))
    return rf"\b(?:en|in)\s+(?:la\s+fuente\s+|el\s+proyecto\s+|las\s+notas\s+|el\s+reporte\s+)?{name}\b"


def named_in_question(question: str, sources: list):
    """La fuente de "en <fuente>" en la pregunta, o None."""
    for source in sorted(sources, key=lambda s: -len(s.name)):
        if re.search(source_pattern(source), question, re.IGNORECASE):
            return source

    return None


def without_source(question: str, source) -> str:
    """La pregunta sin "en <fuente>": el nombre de la fuente no es lo que se busca."""
    return " ".join(re.sub(source_pattern(source), " ", question, flags=re.IGNORECASE).split())


# "en preguntas": todos los sitios de tipo preguntas a la vez.
QUESTIONS_GROUP = re.compile(r"\ben (?:las )?preguntas(?: y respuestas)?\b", re.IGNORECASE)


def questions_group(question: str, sources: list) -> list:
    """Las fuentes de tipo preguntas si la pregunta dice "en preguntas" y no nombra otra fuente."""
    if named_in_question(question, sources) or not QUESTIONS_GROUP.search(question):
        return []

    return [source for source in sources if source.kind == QUESTIONS]


def without_group(question: str) -> str:
    return " ".join(QUESTIONS_GROUP.sub(" ", question).split())


def searched_sources(question: str, sources: list) -> list:
    """Las fuentes que consulta una pregunta: la de "en <fuente>" o todas las generales."""
    named = named_in_question(question, sources)
    return [named] if named else [source for source in sources if not source.named_only]


# Palabras que solo una de las dos lenguas usa a menudo: deciden si una pregunta ya está en inglés.
ENGLISH_WORDS = {
    "how", "what", "which", "why", "where", "when", "who", "the", "do", "does", "can", "should", "is", "are",
    "to", "of", "with", "from", "for", "and", "or", "my", "an", "use", "using", "set", "get", "in", "on", "it",
}
SPANISH_WORDS = {
    "como", "que", "cual", "cuales", "por", "para", "el", "la", "los", "las", "un", "una", "unos", "de", "del",
    "se", "en", "con", "es", "son", "puedo", "hago", "uso", "usar", "mi", "y", "o", "al", "lo", "su", "donde",
}


def is_english(text: str) -> bool:
    """True si la pregunta ya está en inglés: más palabras típicas del inglés que del español."""
    from core.rag.tokens import without_accents

    words = re.findall(r"[a-z]+", without_accents(text.lower()))
    english = sum(word in ENGLISH_WORDS for word in words)
    spanish = sum(word in SPANISH_WORDS for word in words)
    return english > spanish


def needs_translation(question: str, sources: list) -> bool:
    """True si nombra una fuente en inglés y la pregunta no está ya en inglés.

    Un nombre suelto se dice igual en los dos idiomas.
    """
    named = named_in_question(question, sources)
    group = questions_group(question, sources)

    if group:
        text = without_group(question)
        return any(source.language == ENGLISH_SOURCE for source in group) and len(text.split()) > 1 and not is_english(text)

    if not named or named.language != ENGLISH_SOURCE:
        return False

    text = without_source(question, named)
    return len(text.split()) > 1 and not is_english(text)


def clean_translation(answer: str) -> str:
    """La primera línea de la traducción del modelo, sin comillas. Vacía si no parece una pregunta."""
    lines = [line.strip(" \t\"'`*") for line in answer.splitlines() if line.strip()]
    return lines[0] if lines and len(lines[0]) <= MAX_TRANSLATION_CHARS else ""


def is_refusal(answer: str) -> bool:
    """True si la respuesta entera es una negativa, no si le falta una parte."""
    text = without_accents(answer.strip().lower())

    if len(text) > REFUSAL_MAX_CHARS or PARTIAL.search(text):
        return False

    return bool(REFUSAL.search(text[:REFUSAL_OPENING]))


def citation(metadata: dict) -> str:
    """"core/brain.py:40-55". Los índices viejos no guardan líneas."""
    file_path = metadata.get("relative_path") or metadata.get("file_path", "archivo desconocido")
    start, end = metadata.get("start_line"), metadata.get("end_line")

    if not start:
        return file_path

    return f"{file_path}:{start}" if start == end else f"{file_path}:{start}-{end}"


def origin_of(relative_path: str, url: str, license: str) -> str:
    """La página pública de un archivo: "https://.../Tutorials/Foo.html · CC BY 4.0"."""
    if not url:
        return ""

    page = url.format(PurePosixPath(relative_path).with_suffix("").as_posix())
    return f"{page} · {license}" if license else page


def fragment_header(metadata: dict) -> str:
    """"--- [core/brain.py:40-55] Brain.process ---": la etiqueta que cita el modelo."""
    label = f" {metadata['label']}" if metadata.get("label") else ""
    return f"--- [{citation(metadata)}]{label} ---"
