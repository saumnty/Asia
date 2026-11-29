"""/indexar, /fuentes y /publica: la biblioteca de conocimiento (core/rag/library.py)."""
import shlex

from core.permissions import puente
from core.rag.glossary import glossary_path, read_glossary
from core.rag.library import DEFAULT_LANGUAGE, ENCYCLOPEDIA, KINDS, LANGUAGES, QUESTIONS, Library
from core.rag.tokens import without_accents

NAMED_ONLY = "solo-nombrada"
LANGUAGE_OPTION = "idioma="
USAGE = (
    f"Uso: /indexar <nombre> [ruta] [tipo] [url] [licencia] [{NAMED_ONLY}] [{LANGUAGE_OPTION}en]. "
    f"El tipo es {', '.join(KINDS)}. "
    "En la url, {} es la ruta del archivo sin extensión: https://docs.ros.org/en/jazzy/{}.html. "
    f"Con {NAMED_ONLY}, la fuente solo se consulta con \"en <fuente>\". "
    f"Una {ENCYCLOPEDIA} o un sitio de {QUESTIONS} (Stack Exchange) es un archivo .zim: no se indexa, "
    f"es {NAMED_ONLY} y pública salvo /publica. "
    f"El idioma es {' o '.join(LANGUAGES)}: si es en, una pregunta con \"en <fuente>\" también se busca traducida."
)
PUBLIC_USAGE = "Uso: /publica <fuente> sí|no. Una búsqueda solo en fuentes públicas puede salir a un proveedor externo en modo normal."
GLOSSARY_EXAMPLE = '{"punto desplazado": ["x_front", "y_front"]}'


def parse_source(spec: str):
    """(nombre, ruta, tipo, url, licencia, opciones) de "/indexar", o None si no se entiende.

    Sin ruta ni tipo, None: los conserva la fuente que ya exista.
    """
    try:
        words = shlex.split(spec, posix=False)
    except ValueError:
        return None

    words = [word.strip('"') for word in words]
    options = {"named_only": True} if NAMED_ONLY in words else {}
    languages = [word.removeprefix(LANGUAGE_OPTION) for word in words if word.startswith(LANGUAGE_OPTION)]

    if languages:
        options["language"] = languages[-1]

        if languages[-1] not in LANGUAGES:
            return None

    words = [word for word in words if word != NAMED_ONLY and not word.startswith(LANGUAGE_OPTION)]
    url_at = next((i for i, word in enumerate(words) if word.lower().startswith("http")), None)
    url, license = "", ""

    if url_at is not None:
        url, license = words[url_at], " ".join(words[url_at + 1:])
        words = words[:url_at]

        if "{}" not in url:
            return None

    if not words or len(words) > 3:
        return None

    name, rest = words[0], words[1:]
    kind = rest.pop().lower() if rest and rest[-1].lower() in KINDS else None

    if len(rest) > 1:
        return None

    return name, rest[0] if rest else None, kind, url, license, options


def source_line(source) -> str:
    notes = [source.kind]

    if source.language != DEFAULT_LANGUAGE:
        notes.append(f"en {source.language}")

    if source.named_only:
        notes.append("solo si se nombra")

    if source.publica:
        notes.append("pública")

    units = {ENCYCLOPEDIA: "artículos", QUESTIONS: "páginas"}.get(source.kind, "fragmentos")

    return (
        f"- {source.name} ({', '.join(notes)}): {source.fragments} {units}, "
        f"{source.url or source.path}, indexada {source.indexed.replace('T', ' ')[:16]}"
    )


class LibraryActions:
    HANDLERS = {
        "add_source": "handle_add_source",
        "list_sources": "handle_list_sources",
        "show_glossary": "handle_show_glossary",
        "set_public": "handle_set_public",
    }

    def handle_set_public(self, text, params):
        words = params.get("spec", "").split()
        answer = without_accents(words[-1]).lower() if len(words) == 2 else ""

        if answer not in ("si", "no"):
            return PUBLIC_USAGE

        source = Library().set_public(words[0], answer == "si")

        if source is None:
            return f"No conozco la fuente '{words[0]}'. Mira /fuentes."

        if source.publica:
            return f"'{source.name}' es pública: una búsqueda solo en fuentes públicas puede salir a un proveedor externo."

        return f"'{source.name}' es privada: sus fragmentos no salen sin tu autorización."

    def handle_show_glossary(self, text, params):
        name = params.get("source", "").strip()
        source = Library().get(name)

        if source is None:
            return f"No conozco la fuente '{name}'. Mira /fuentes." if name else "Uso: /glosario <fuente>."

        path = glossary_path(source.name)

        try:
            glossary = read_glossary(source.name)
        except (ValueError, TypeError) as error:
            return f"No puedo leer {path}: {error}"

        if not glossary:
            return f"{source.name} no tiene glosario. Si lo quieres, créalo a mano en {path}:\n{GLOSSARY_EXAMPLE}"

        lines = [f"- {term} = {', '.join(values)}" for term, values in glossary.items()]
        return f"Glosario de {source.name} ({path}):\n" + "\n".join(lines)

    def handle_add_source(self, text, params):
        parsed = parse_source(params.get("spec", ""))

        if parsed is None:
            return USAGE

        name, path, kind, url, license, options = parsed

        # Con el flag asia_2_0, una regla prohibido lo para antes de indexar o registrar el .zim.
        vetoed = puente.vetado_indexar("add_source", name, path, getattr(self, "settings", None))

        if vetoed:
            return vetoed

        return self.tool_registry.execute(
            "index_project_rag",
            project_path=path,
            project_name=name,
            kind=kind,
            url=url,
            license=license,
            **options
        )

    def handle_list_sources(self, text, params):
        sources = Library().all()

        if not sources:
            return "Aún no hay fuentes. Agrega una con /indexar <nombre> [ruta] [tipo]."

        return "Fuentes:\n" + "\n".join(source_line(source) for source in sources)
