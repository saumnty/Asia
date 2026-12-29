"""«quién es X» / «quién fue X»: la copia local de Wikipedia primero; la web solo si la local no lo tiene.

En la copia local se perdona una errata («Jeffry» → «Jeffrey»). A la web va el nombre tal como se escribió, y
nunca si coincide con algo de la memoria (contactos y datos personales). La respuesta dice de dónde salió.
"""
import hashlib
import html
import re
from dataclasses import dataclass, replace
from pathlib import Path

from core import wikipedia_dual
from core.permissions import puente
from core.pregunta_general import about_project, names_in
from core.provenance import WEB, Fragment, current_fragments, record
from core.rag.library import Library
from core.rag.tokens import without_accents
from core.web.consulta import con_contenido, datos_de, palabras, preparar_consulta

QUESTION = re.compile(
    r"^\W*(?:(?:oye|hola|hey)\W+asia\W+|asia\s*[,:]\s*)?¿?\s*qui[eé]n\s+(?:es|fue|era)\s+([^?¿!\n]+?)[\s?.!]*$",
    re.IGNORECASE)
NAME_WORD = re.compile(r"^[^\W_][\w'.-]*$")
ARTICLES = frozenset({"el", "la", "los", "las"})
PARTICLES = ARTICLES | {"de", "del", "da", "di", "van", "von", "y", "san", "santa"}
# Con una de estas, lo preguntado no es el nombre de alguien (sin acentos).
NOT_A_NAME = frozenset(
    "yo tu ella ellos ellas ese esa eso este esta esto aquel aquella quien que como cuando donde para por en con "
    "sin mi mis su sus un una unos unas mas menos mejor peor mayor menor primer primero primera ultimo ultima "
    "actual ahora hoy presidente presidenta rey reina asia jarvis nuestro nuestra mio mia".split())
# Solas («quién es mamá») son alguien tuyo, no un artículo. «Madre Teresa» sí es un nombre.
RELATIVES = frozenset(
    "mama papa madre padre hermano hermana jefe jefa novio novia pareja esposo esposa marido abuelo abuela tio tia "
    "hijo hija primo prima sobrino sobrina amigo amiga vecino vecina profe profesor profesora".split())
MAX_NAME_WORDS = 6
MAX_LOWER_WORDS = 4
MAX_EXTRA_WORDS = 1
CANDIDATES = 60
SUMMARY_CHARS = 400
MIN_PARAGRAPH = 40
MIN_ALONE = 6

NOT_LOCAL = ("No encontré «{name}» en la copia local de Wikipedia. No lo busqué en la web: no consulto sin tu sí "
             "(/wikipedia sesion lo deja libre hasta que cierres Asia).")
LOCAL_OFFLINE = "No encontré «{name}» en la copia local de Wikipedia."
NOT_ANYWHERE = "No encontré «{name}» en la Wikipedia, ni en la copia local ni en la web."
# Sin copia local que mirar, no se dice que se miró.
WEB_ONLY = "De la Wikipedia en la web (sin verificar); no tengo copia local:"
WEB_ONLY_NOTHING = "No encontré «{name}» en la Wikipedia web (no tengo copia local)."
WEB_ONLY_OFFLINE = "No pude buscar «{name}»: sin internet y sin copia local de Wikipedia."
CORRECTED = "(No hay «{name}» en la copia local; te doy «{title}».)"

# La copia local no está (sin libzim, sin fuente o rota): distinto de «no tiene ese nombre».
UNAVAILABLE = None


@dataclass(frozen=True)
class Article:
    title: str
    summary: str
    distance: int      # letras de diferencia con lo preguntado
    extra: int         # palabras del título que no se preguntaron


def _plain(word: str) -> str:
    return without_accents(word.lower())


def asked_name(text: str):
    """El nombre por el que pregunta «quién es X», o None si no es una pregunta por alguien."""
    found = QUESTION.match(text or "")

    if not found:
        return None

    words = found.group(1).split()

    if len(words) > 1 and _plain(words[0]) in ARTICLES:
        if not words[1][0].isupper():
            return None                    # «el autor del Quijote» es una descripción, no un nombre
        words = words[1:]

    if not words or len(words) > MAX_NAME_WORDS or not all(NAME_WORD.match(w) for w in words):
        return None

    named = [w for w in words if _plain(w) not in PARTICLES]

    if not named or any(_plain(w) in NOT_A_NAME for w in words):
        return None

    if len(named) == 1 and _plain(named[0]) in RELATIVES:
        return None

    # En minúsculas vale («quién es jeffry epstein»), si es corto.
    if not named[0][0].isupper() and (len(words) > MAX_LOWER_WORDS or any(w[0].isupper() for w in named)):
        return None

    return " ".join(words)


def edits(one: str, other: str) -> int:
    """Letras de diferencia; dos vecinas cambiadas cuentan como una."""
    rows = [list(range(len(other) + 1))]

    for i, a in enumerate(one, 1):
        row = [i]

        for j, b in enumerate(other, 1):
            cost = min(rows[i - 1][j] + 1, row[j - 1] + 1, rows[i - 1][j - 1] + (a != b))

            if i > 1 and j > 1 and a == other[j - 2] and one[i - 2] == b:
                cost = min(cost, rows[i - 2][j - 2] + 1)

            row.append(cost)

        rows.append(row)

    return rows[-1][-1]


def allowed_edits(word: str) -> int:
    return 0 if len(word) < 4 else 1 if len(word) < 8 else 2


def match(name: str, title: str):
    """(letras de diferencia, palabras de más) si title nombra a name; None si no."""
    if ":" in title:
        return None                        # «Anexo:…», «Categoría:…»

    wanted = palabras(name)
    have = palabras(re.sub(r"\([^)]*\)", " ", title))
    total = 0
    # Un nombre suelto y corto no tiene con qué confirmarse: «Curie» no es «Curia».
    short_alone = len(wanted) == 1 and len(wanted[0]) < MIN_ALONE

    for word in wanted:
        if not have:
            return None

        best = min(have, key=lambda other: edits(word, other))
        distance = edits(word, best)

        if distance > (0 if short_alone else allowed_edits(word)) or (distance and best[:1] != word[:1]):
            return None

        total += distance
        have.remove(best)

    return (total, len(have)) if wanted and len(have) <= MAX_EXTRA_WORDS else None


def best_title(name: str, candidates: list):
    """candidates: [(ruta, título, título al que redirige)]. El que mejor nombra a name, o None."""
    scored = []

    for order, (path, title, target) in enumerate(candidates):
        hits = [hit for hit in (match(name, title), match(name, target)) if hit]

        if hits:
            scored.append((*min(hits), order, path, target))

    if not scored:
        return None

    distance, extra, _, path, target = min(scored)
    return path, target, distance, extra


def summary_of(page: str) -> str:
    """El primer párrafo del artículo, sin fichas ni notas, cortado en una frase."""
    page = re.sub(r"(?is)<(script|style|sup)\b.*?</\1>", "", page or "")
    innermost = re.compile(r"(?is)<table\b(?:(?!<table\b).)*?</table>")

    while innermost.search(page):
        page = innermost.sub("", page)

    paragraphs = (" ".join(html.unescape(re.sub(r"<[^>]+>", "", raw)).split())
                  for raw in re.findall(r"(?is)<p\b[^>]*>(.*?)</p>", page))
    text = next((p for p in paragraphs if len(p) >= MIN_PARAGRAPH), "")

    if len(text) <= SUMMARY_CHARS:
        return text

    cut = text[:SUMMARY_CHARS]
    end = cut.rfind(". ")
    # Un punto muy al principio suele ser una abreviatura («c. 1412»): entonces se corta por palabra.
    return cut[:end + 1] if end > SUMMARY_CHARS // 3 else cut.rsplit(" ", 1)[0] + "…"


def zim_candidates(archive, name: str) -> list:
    """[(ruta, título, título final)] de los títulos que podrían ser name: por el nombre entero y por cada
    palabra, para que una errata en una no lo esconda."""
    from libzim.suggestion import SuggestionSearcher

    from core.rag.wikipedia import search_for

    words = [w for w in name.split() if len(w) >= 4 and _plain(w) not in PARTICLES]
    queries = dict.fromkeys([name, *reversed(words), *(w[:4] for w in words)])
    suggester = SuggestionSearcher(archive)
    found = {}

    for query in queries:
        results = list(suggester.suggest(query).get_results(0, CANDIDATES))
        text = search_for(archive, query)
        results += list(text.get_results(0, CANDIDATES)) if text else []

        for result in results:
            found.setdefault(getattr(result, "path", result), None)

    candidates = []

    for path in found:
        try:
            entry = archive.get_entry_by_path(path)
        except KeyError:
            continue

        target = entry.get_redirect_entry() if entry.is_redirect else entry
        candidates.append((target.path, entry.title, target.title))

    return candidates


def zim_article(archive, name: str):
    """El Article de name en el .zim, o False si no lo tiene."""
    best = best_title(name, zim_candidates(archive, name))

    if best is None:
        return False

    path, title, distance, extra = best
    content = bytes(archive.get_entry_by_path(path).get_item().content).decode("utf-8")
    summary = summary_of(content)
    return Article(title, summary, distance, extra) if summary else False


def lookup_in_library(name: str):
    """Article, False (la copia no lo tiene) o UNAVAILABLE."""
    from core.web.busqueda import MotorWikipediaLocal

    try:
        from libzim.reader import Archive

        source = MotorWikipediaLocal()._fuente()
        return UNAVAILABLE if source is None else zim_article(Archive(str(Path(source.path))), name)
    except Exception:
        return UNAVAILABLE


def local_lookup(brain):
    """La copia local (las pruebas la sustituyen en test/conftest.py)."""
    return getattr(brain, "name_lookup", None) or lookup_in_library


def _is_personal(brain, name: str) -> bool:
    """Alguna palabra del nombre está en la memoria (en un valor o en una clave), o casi: «Gimena» y «Jimena»."""
    load = getattr(getattr(brain, "memory", None), "load", None)
    keys = [str(key).replace("_", " ") for key in (load() if load else {})]
    data = datos_de([*brain.personal_data(), *keys])
    return any(edits(word, known) <= allowed_edits(known) for word in palabras(name) for known in data)


def _outgoing(brain, text: str, name: str):
    """(consulta que puede salir, transporte) o (None, None)."""
    if puente.modo(getattr(brain, "settings", None)) != "normal":
        return None, None

    outgoing = preparar_consulta(text, current_fragments(), None, brain.personal_data(), motores=["Wikipedia"])
    via = wikipedia_dual.transport(brain)
    words = " ".join(con_contenido(name))

    # Si el filtro tuvo que quitar algo, lo que queda ya no es lo preguntado: no sale.
    if not outgoing.ok or outgoing.quitado or via is None or not words:
        return None, None

    query = replace(outgoing.consulta, texto=words, sha256=hashlib.sha256(words.encode("utf-8")).hexdigest())
    return query, via


def _from_web(results, header) -> str:
    return f"{header}\n\n{wikipedia_dual.blocks(results)}"


def answer(brain, text: str):
    """La respuesta a «quién es X» desde Wikipedia, o None: que lo conteste la charla."""
    name = asked_name(text)

    if name is None:
        return None

    try:
        if about_project(text, Library().all(), brain.active_project()):
            return None

        personal = _is_personal(brain, name)

        # Un nombre suelto que está en tu memoria es alguien tuyo: lo sabe la charla, no Wikipedia.
        if personal and len(con_contenido(name)) < 2:
            return None

        local = local_lookup(brain)(name)

        if local and not (personal and (local.distance or local.extra)):
            note = CORRECTED.format(name=name, title=local.title) + "\n\n" if local.distance else ""
            reply = f"{wikipedia_dual.FROM_LOCAL}\n\n{note}{local.title}\n{local.summary}"
            brain.last_action = "search_project_rag"      # queda en el historial: «¿y cuándo murió?»
            record(Fragment(WEB, reply))
            return reply

        if personal:
            return None

        query, via = _outgoing(brain, text, name)

        if query is None:
            if local is UNAVAILABLE:
                return None
            brain.last_action = None
            return NOT_LOCAL.format(name=name)

        found = wikipedia_dual.web_search(brain, query, via)
    except Exception:
        return None

    brain.last_action = None      # lo de la web no entra en el historial de la charla
    wanted = set(con_contenido(name))
    results = [r for r in found.resultados
               if r.motor == "wikipedia" and wanted <= set(con_contenido(f"{r.titulo} {r.resumen}"))
               and names_in(list(wanted), r.titulo)]

    if results:
        reply = _from_web(results[:2], WEB_ONLY if local is UNAVAILABLE else wikipedia_dual.FROM_WEB)
        record(Fragment(WEB, reply))
        return reply

    offline = wikipedia_dual.offline(found)

    if local is UNAVAILABLE:
        if found.usados:
            return WEB_ONLY_NOTHING.format(name=name)
        return WEB_ONLY_OFFLINE.format(name=name) if offline else None

    if found.usados:
        return NOT_ANYWHERE.format(name=name)

    if offline:
        return f"{LOCAL_OFFLINE.format(name=name)}\n\n{wikipedia_dual.OFFLINE}"

    return NOT_LOCAL.format(name=name)      # el motor de permisos no la dejó salir
