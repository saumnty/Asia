"""Wikipedia offline (fase H, capa 3): se busca en el .zim, no se indexa.

La búsqueda de texto del .zim elige los artículos y los embeddings solo ordenan sus
fragmentos, en el momento y con caché. Da Hit como una colección, para que lo
demás de la cadena (filtro, extracción, verificación) no sepa de dónde viene.
"""
import re
from pathlib import Path

from core.rag.article import article_chunks
from core.rag.embedder import OllamaEmbedder
from core.rag.embedding_cache import EmbeddingCache
from core.rag.library import ENGLISH_SOURCE, WIKI_SUFFIX
from core.rag.retriever import CANDIDATES, Hit, merge
from core.rag.tokens import ASKING, WORD, tokenize
from core.rag.word_index import ENGLISH, SPANISH, inverse_frequency

ARTICLES = 3
# Lo que da la búsqueda antes de seguir redirecciones, que pueden repetir artículo.
SEARCH_RESULTS = 10
# Títulos por palabra clave: con más, "Yen" trae "Donnie_Yen".
TITLE_RESULTS = 2
# Fusión de rangos recíprocos: el valor habitual; entre 1 y 60 da lo mismo en check_rag.
FUSION_K = 60
# Por artículo: 40 fragmentos por pregunta. Un artículo largo pasa de 500.
ARTICLE_FRAGMENTS = 13
NOT_IN_TAG = re.compile(r"_*[^\w.-]+_*")
FALLBACK_SLUG = "articulo"


def slug_of(path: str) -> str:
    """Una etiqueta que la verificación reconoce: "Mercurio_(planeta)" da "Mercurio_planeta.wiki"."""
    return (NOT_IN_TAG.sub("_", path).strip("_") or FALLBACK_SLUG) + WIKI_SUFFIX


def zim_summary(path: str) -> dict:
    """{"articles": n, "searchable": bool}: lo que hay que saber antes de registrar el archivo."""
    from libzim.reader import Archive

    archive = Archive(str(path))
    return {"articles": archive.article_count, "searchable": archive.has_fulltext_index}


def edition_of(archive) -> str:
    """"2026-10", del metadato Date. Vacía si no lo tiene."""
    return archive.get_metadata("Date").decode("utf-8")[:7] if "Date" in archive.metadata_keys else ""


def search_for(archive, question: str):
    """La búsqueda de las palabras con contenido de question, o None si no hay resultados.

    El .zim exige todas las palabras (y OR no es un operador): con "cuál" o una palabra
    que no sale en ningún artículo, una pregunta se quedaría sin nada. Con varias que no
    coinciden en ninguno, se quita la más común, que es la que menos dice.
    """
    from libzim.search import Query, Searcher

    searcher = Searcher(archive)

    def search(text):
        return searcher.search(Query().set_query(text))

    matches = {word: search(word).get_estimated_matches() for word in WORD.findall(question) if tokenize(word)}
    words = [word for word, found in matches.items() if found]

    while words:
        found = search(" ".join(words))

        if found.get_estimated_matches():
            return found

        words.remove(max(words, key=matches.get))

    return None


def title_paths(archive, text: str, limit: int = TITLE_RESULTS) -> list:
    """Rutas de los títulos que empiezan como text (SuggestionSearcher): "Monte Everest", "Apolo 11"."""
    from libzim.suggestion import SuggestionSearcher

    found = SuggestionSearcher(archive).suggest(text)
    return [getattr(result, "path", result) for result in found.get_results(0, limit)]


def candidate_lists(archive, question: str, keywords=()) -> list:
    """Listas de rutas, cada una en su orden: los títulos de las palabras clave, la búsqueda de
    texto de cada una, la de todas juntas y la de la pregunta original."""
    lists = [[path for keyword in keywords for path in title_paths(archive, keyword)]]
    texts = [*keywords, " ".join(keywords)] if keywords else []

    for text in dict.fromkeys(texts + [question]):
        found = search_for(archive, text)
        lists.append([result.path for result in found.get_results(0, SEARCH_RESULTS)] if found else [])

    return lists


def fused(lists: list) -> list:
    """Las claves de todas las listas, sin duplicados, por fusión de rangos recíprocos.

    Lo que sale en varias búsquedas sube: con palabras clave que se desvían, la pregunta
    original todavía aporta su artículo ("Esqueleto_humano" para "cuántos huesos…").
    Con una sola lista, el orden no cambia. Empate: el que apareció antes.
    """
    score, first = {}, {}

    for found in lists:
        for rank, key in enumerate(dict.fromkeys(found)):
            score[key] = score.get(key, 0.0) + 1.0 / (FUSION_K + rank + 1)
            first.setdefault(key, len(first))

    return sorted(score, key=lambda key: (-score[key], first[key]))


def found_articles(archive, question: str, count: int = ARTICLES, path_pattern=None, keywords=()) -> list:
    """[(ruta, título, html)] de los mejores artículos, siguiendo redirecciones.

    path_pattern: solo rutas que encajan (una regex compilada; en un .zim de Stack
    Exchange, las páginas de pregunta: la búsqueda también trae usuarios y etiquetas).
    keywords: búsquedas cortas de core/rag/keywords.py; se unen con la de la pregunta
    (fused), con el mismo número final de artículos.
    """
    entries = {}
    lists = []

    for paths in candidate_lists(archive, question, keywords):
        resolved = []

        for path in paths:
            try:
                entry = archive.get_entry_by_path(path)
            except KeyError:
                continue

            entry = entry.get_redirect_entry() if entry.is_redirect else entry

            if path_pattern is None or path_pattern.match(entry.path):
                entries.setdefault(entry.path, entry)
                resolved.append(entry.path)

        lists.append(resolved)

    return [
        (path, entries[path].title, bytes(entries[path].get_item().content).decode("utf-8"))
        for path in fused(lists)[:count]
    ]


def closest_chunks(chunks: list, question: str, count: int = ARTICLE_FRAGMENTS, language: str = SPANISH) -> list:
    """El principio del artículo y los fragmentos que más palabras comparten con la pregunta.

    Embeber todo un artículo largo no cabe en el tiempo de una pregunta.
    """
    wanted = set(tokenize(question, language))
    shared = {id(chunk): len(wanted.intersection(tokenize(chunk.text, language))) for chunk in chunks}
    return chunks[:1] + sorted(chunks[1:], key=lambda chunk: -shared[id(chunk)])[:count - 1]


def coverage_of(question: str, documents: list, language: str = SPANISH) -> list:
    """Qué parte de la pregunta está en cada documento, pesando las palabras raras entre ellos.

    Como WordIndex.coverage, sin tabla: estos fragmentos no están en ningún índice.
    """
    tokens = set(tokenize(question, language))
    words = [set(tokenize(document, language)) for document in documents]
    weights = {token: inverse_frequency(len(words), sum(token in word for word in words)) for token in tokens}
    whole = sum(weights.values())
    return [sum(weights[t] for t in word if t in weights) / whole if whole else 0.0 for word in words]


def distance(one: list, other: list) -> float:
    """La de Chroma por defecto, para que valga el mismo umbral: L2 al cuadrado."""
    return sum((a - b) ** 2 for a, b in zip(one, other))


def origin_of_article(source, path: str, edition: str) -> str:
    parts = ["Wikipedia", source.url.format(path), source.license, f"edición {edition}" if edition else ""]
    return " · ".join(part for part in parts if part)


def zim_pages(archive, source, question: str, translated="", keywords=(), count=ARTICLES, path_pattern=None) -> tuple:
    """(texto, idioma, [(ruta, título, html)]): lo que /buscar lee del .zim de source.

    En un .zim en inglés se busca con la pregunta traducida. check_rag mide con esta
    misma función, para que encuentre lo mismo que /buscar.
    """
    text, language = searches_for(question, source, translated)[-1]
    return text, language, found_articles(archive, text, count, path_pattern, keywords)


def article_fragments(archive, source, pages: list, question: str, language: str = SPANISH) -> list:
    """[(id, documento, metadatos)] de los fragmentos elegidos de pages, listos para ordenar."""
    edition = edition_of(archive)
    fragments = []

    for path, title, html in pages:
        slug = slug_of(path)
        metadata = {
            "file_path": slug,
            "relative_path": slug,
            "source": source.name,
            "kind": source.kind,
            "origin": origin_of_article(source, path, edition),
        }

        for chunk in closest_chunks(article_chunks(title, html), question, language=language):
            fragments.append((
                f"{slug}::{chunk.start_line}",
                chunk.text,
                {**metadata, "start_line": chunk.start_line, "end_line": chunk.end_line, "label": chunk.label},
            ))

    return fragments


def wikipedia_hits(question: str, source, n_results=5, embedder=None, translated="", keywords=()) -> list:
    """Los mejores fragmentos de los artículos que encuentra question en el .zim de source.

    translated es la pregunta en inglés: en un .zim en inglés los artículos se buscan con
    ella, y los fragmentos se ordenan con las dos, como en las colecciones en inglés.
    """
    from libzim.reader import Archive

    archive = Archive(str(Path(source.path)))
    text, language, pages = zim_pages(archive, source, question, translated, keywords)
    fragments = article_fragments(archive, source, pages, text, language)
    searches = searches_for(question, source, translated)
    return definition_first(rank_fragments(fragments, searches, len(fragments), embedder), fragments, searches)[:n_results]


def definition_first(hits: list, fragments: list, searches: list) -> list:
    """hits con la definición delante: el principio del artículo que se titula justo como lo que se pregunta.

    Sin esto, «qué es X» podía enseñar la historia de X: todos los fragmentos de su artículo comparten las palabras
    de la pregunta y los vectores no saben cuál define. Una pregunta con algo más («cuándo se descubrió X») no cambia.
    """
    for text, language in searches:
        asked = set(tokenize(text, language)) - set(tokenize(ASKING, language))

        for key, document, metadata in fragments:
            # El primero de cada artículo que casa es su principio (closest_chunks lo pone delante).
            if asked and set(tokenize(metadata["label"], language)) == asked:
                # Puede no haber pasado el corte de candidatos: entonces se añade.
                lead = next((hit for hit in hits if hit.document == document), None) or Hit(document, metadata, coverage=1.0)
                return [lead] + [hit for hit in hits if hit.document != document]

    return hits


def searches_for(question: str, source, translated: str) -> list:
    """[(pregunta, idioma)]: la de siempre y, en una fuente en inglés, también la traducida."""
    english = translated if source.language == ENGLISH_SOURCE else ""
    return [(question, SPANISH)] + ([(english, ENGLISH)] if english else [])


def rank_fragments(fragments: list, searches: list, n_results: int, embedder=None) -> list:
    """Hit de los mejores de fragments [(id, documento, metadatos)]: embeddings con caché y palabras, por RRF."""
    if not fragments:
        return []

    embedder = embedder or OllamaEmbedder()
    documents = [document for _, document, _ in fragments]
    vectors = EmbeddingCache().embed(documents, embedder)
    lists, coverages = [], []

    for text, language in searches:
        query = embedder.embed_query(text)
        found = coverage_of(text, documents, language)
        rows = list(zip(fragments, vectors, found))
        by_distance = sorted(((distance(query, vector), fragment) for fragment, vector, _ in rows), key=lambda row: row[0])
        by_words = sorted(((coverage, fragment) for fragment, _, coverage in rows if coverage), key=lambda row: -row[0])
        lists.append([(key, Hit(document, metadata, distance=near)) for near, (key, document, metadata) in by_distance[:CANDIDATES]])
        lists.append([(key, Hit(document, metadata, keyword_score=score)) for score, (key, document, metadata) in by_words[:CANDIDATES]])
        coverages.append(found)

    hits = merge(*lists, n_results=n_results)
    # La mejor de las dos, como en search_collections.
    covered = dict(zip(documents, (max(values) for values in zip(*coverages))))

    for hit in hits:
        hit.coverage = covered[hit.document]

    return hits
