"""Wikipedia: la copia local primero; la web (es. y en.wikipedia.org) solo si la local no basta.

Sin internet queda la copia local y se dice. La respuesta dice siempre de dónde salió. A la web solo sale la
consulta limpia (core/web/consulta.py) y solo si el motor de permisos lo deja sin preguntar, o si ya dijiste
«sí» a esa búsqueda (core/pregunta_general.py): en modo local o confidencial no sale nada.
"""
import hashlib
from dataclasses import replace

from core import prompts
from core.permissions import puente
from core.provenance import WEB, Fragment, record
from core.rag.library import ENCYCLOPEDIA, Library, named_in_question, without_source
from core.web.consulta import con_contenido, preparar_consulta

FROM_LOCAL = "De la copia local de Wikipedia (sin verificar que siga vigente):"
FROM_WEB = "De la Wikipedia en la web (sin verificar), porque la copia local no lo tenía:"
OFFLINE = "[Sin internet: solo miré la copia local de Wikipedia.]"
SIN_SI = "[No consulté la Wikipedia web: falta tu sí (o una regla tuya lo prohíbe). /wikipedia sesion lo deja libre hasta que cierres Asia.]"
NOT_ON_WEB = "[Tampoco lo encontré en la Wikipedia web.]"
RESULTS = 3


def not_good(answer: str) -> bool:
    """La respuesta de la copia local no contesta."""
    return (answer in (prompts.NOT_FOUND_IN_WIKIPEDIA, prompts.WIKIPEDIA_MISSING)
            or answer.startswith((*prompts.FRAGMENT_HEADERS, prompts.NO_INFO_ABOUT)))


def offline(found) -> bool:
    """Ningún motor respondió y alguno falló: no hay conexión (o el servidor no contesta)."""
    return bool(found.errores) and not found.usados


def blocks(results, with_url: bool = True) -> str:
    return "\n\n".join(f"{r.titulo}\n{r.resumen}" + (f"\n{r.url}" if with_url else "") for r in results)


def local_factory(brain):
    """La copia local (las pruebas la sustituyen en test/conftest.py)."""
    from core.web.busqueda import MotorWikipediaLocal

    return getattr(brain, "local_wiki_factory", None) or MotorWikipediaLocal


def transport(brain):
    """La salida a la red; None, sin salida (así quedan las pruebas, test/conftest.py)."""
    from core.web.transporte import Transporte

    return getattr(brain, "web_transport", None) or Transporte()


def local_results(brain, query: str) -> list:
    """Lo que la copia local tiene de query; [] si no está instalada o falla."""
    try:
        return local_factory(brain)().buscar(query, RESULTS)
    except Exception:
        return []


def web_search(brain, outgoing, via):
    """La Wikipedia web, solo si el motor lo deja libre: aquí no se pregunta nada."""
    from core.web.busqueda import BuscadorWeb, MotorWikipedia
    engine = puente.motor(getattr(brain, "settings", None))
    return BuscadorWeb([MotorWikipedia(via)], engine).buscar(outgoing, n=RESULTS)


def with_web_fallback(brain, question: str, answer: str, sources) -> str:
    """Tras «… en wikipedia»: si la copia local no contestó, la web. sources: la procedencia de la pregunta."""
    from core.pregunta_general import FILLER, relevant_results

    # En modo local el buscador usaría la copia del disco y la respuesta diría «en la web»: ni se intenta.
    if not not_good(answer) or puente.modo(getattr(brain, "settings", None)) != "normal":
        return answer

    try:
        source = named_in_question(question, Library().all())

        if source is None or source.kind != ENCYCLOPEDIA:
            return answer

        # Los filtros miran la pregunta entera («mi jefe» no sale); afuera van solo las palabras del tema,
        # porque la búsqueda de Wikipedia exige que estén todas.
        outgoing = preparar_consulta(without_source(question, source), sources, None, brain.personal_data(),
                                     motores=["Wikipedia"])
        via = transport(brain)

        if not outgoing.ok or via is None:
            return answer

        words = " ".join(w for w in con_contenido(outgoing.consulta.texto) if w not in FILLER)

        if not words:
            return answer

        query = replace(outgoing.consulta, texto=words, sha256=hashlib.sha256(words.encode("utf-8")).hexdigest())
        found = web_search(brain, query, via)
        results = relevant_results(words, [r for r in found.resultados if r.motor == "wikipedia"])[:RESULTS]
    except Exception:
        return answer

    if results:
        text = f"{FROM_WEB}\n\n{blocks(results)}"
        brain.last_action = None      # lo de la web no entra en el historial de la charla
        record(Fragment(WEB, text))
        return text

    if offline(found):
        return f"{answer}\n\n{OFFLINE}"

    if found.negados and not found.usados:
        return f"{answer}\n\n{SIN_SI}"

    return f"{answer}\n\n{NOT_ON_WEB}" if found.usados else answer
