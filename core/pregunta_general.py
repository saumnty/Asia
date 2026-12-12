"""Preguntas del mundo que no son de Asia ni del repo: no se buscan en la biblioteca del proyecto.

"Cómo quitarle el pitido de encendido a la PS5" iba a la biblioteca y enseñaba trozos de ROADMAP.md y de la
documentación de Python. Ahora: "No lo sé" y la oferta de buscarlo en internet; solo con un "sí" sale algo, y
solo la consulta que se enseñó. Sin resultados que traten de lo preguntado, "No lo sé".

/buscar y "busca en la biblioteca X" no pasan por aquí: son una petición expresa de la biblioteca.
"""
import re

from core import wikipedia_dual
from core.permissions import puente
from core.provenance import WEB, Fragment, current_fragments, record
from core.rag.library import named_in_question, questions_group
from core.rag.tokens import without_accents
from core.web.consulta import con_contenido, preparar_consulta

# Palabras con que se habla de Asia, del repo o de la biblioteca (sin acentos).
ABOUT_PROJECT = re.compile(
    r"\b(asia|jarvis|proyectos?|repos?|repositorio|codigo|archivos?|ficheros?|carpetas?|funcion|modulo|variable"
    r"|clase(?! de\b)|pruebas?|tests?|pytest|commits?|ramas?|roadmap|readme|biblioteca|fuentes?|documentacion"
    r"|documentos?|apuntes|notas|reportes?|provider|proveedor|router|brain|intent|ollama|sandbox"
    r"|launcher|python|ros ?2?|gazebo|simulink|matlab)\b"
)
# Un archivo (x.py), un identificador (snake_case, CamelCase) o una llamada (foo()): se mira con mayúsculas.
CODE_NAME = re.compile(
    r"\w\.(py|md|json|toml|txt|yaml|yml|ini|ps1|bat|js|ts|cpp|slx|m)\b|\w_\w|[a-záéíóúñ][A-Z]\w|\w\(\)"
)

# Una pregunta que sigue a la anterior ("¿y cuánto se tarda en aprenderlo?", "¿y eso para qué sirve?"): no trae su
# tema, lo trae la charla; buscarla sola en internet no tiene sentido y se contesta con el historial.
FOLLOW_UP = re.compile(
    r"^\W*y\s|\b(?:eso|esto|ello|aquello)\b(?!\s+(?:de|del)\b)|\b\w{3,}(?:ar|er|ir)(?:lo|la|los|las)\b")

CALLED = re.compile(r"^\W*(?:(?:oye|hola|hey)\W+asia|asia\s*[,:])\W*", re.IGNORECASE)

DONT_KNOW = "No lo sé."
OFFER = "No lo sé. ¿Lo busco en internet? {mensaje} Responde «sí» para buscarlo."
UNVERIFIED = "Esto encontré en internet (sin verificar):"
# Verbos y muletillas de la pregunta, que no dicen de qué trata.
FILLER = frozenset("como que cual puedo puede hago hacer quitar quitarle poner ponerle cambiar saber sabes dime "
                   "explica explicame funciona sirve tiene mejor".split())
RESULTS = 3


def about_project(question: str, sources: list, project: str = "") -> bool:
    """True si la pregunta trata de Asia, del repo o nombra una fuente de la biblioteca."""
    if named_in_question(question, sources) or questions_group(question, sources):
        return True

    # "Oye Asia, ..." la llama; no es una pregunta sobre Asia.
    question = CALLED.sub("", question)
    plain = without_accents(question.lower())

    if ABOUT_PROJECT.search(plain) or CODE_NAME.search(question):
        return True

    names = [project] + [source.name for source in sources]
    return any(name and re.search(rf"\b{re.escape(without_accents(name.lower()))}\b", plain) for name in names)


def is_follow_up(question: str) -> bool:
    """True si la pregunta depende de lo anterior en la charla (empieza con «y…» o se refiere a «eso», «aprenderlo»…)."""
    plano = without_accents(CALLED.sub("", question).lower())
    return len(plano.split()) < 9 and bool(FOLLOW_UP.search(plano))   # una frase larga trae su propio tema


def searcher(brain):
    """El BuscadorWeb con los motores configurados que no cuestan dinero: el "sí" de aquí no autoriza un gasto."""
    engine = puente.motor(getattr(brain, "settings", None))
    factory = getattr(brain, "web_searcher_factory", None)

    if factory is not None:
        return factory(engine)

    from core.gastos.libro import LibroGastos
    from core.web.busqueda import MOTORES_POR_DEFECTO, BuscadorWeb
    from core.web.transporte import Transporte

    config = dict(brain.settings.get("aprendizaje") or {})
    libro = LibroGastos.desde_config({"gastos": brain.settings.get("gastos")})
    names = [name for name in config.get("motores", MOTORES_POR_DEFECTO) if name != "brave"]
    return BuscadorWeb(names, engine, libro, Transporte(), config)


def offer(brain, question: str) -> str:
    """"No lo sé", con la oferta si la consulta puede salir (no en modo confidencial local ni con datos tuyos)."""
    brain.last_action = "chat"

    if puente.modo(getattr(brain, "settings", None)) == "local":
        return DONT_KNOW

    try:
        names = searcher(brain).nombres_previstos()
        # La procedencia es la del mensaje que trae la duda, no la del "sí" del turno siguiente.
        outgoing = preparar_consulta(question, current_fragments(), None, brain.personal_data(), motores=names)
    except Exception:
        return DONT_KNOW

    if not names or not outgoing.ok:
        return DONT_KNOW

    brain.pending_web = outgoing.consulta
    shown = outgoing.mensaje.removesuffix(" ¿Lo investigo?")
    return OFFER.format(mensaje=shown)


def relevant_results(question: str, results: list) -> list:
    """Los que dicen al menos la mitad de las palabras que dan el tema de la pregunta."""
    wanted = {word for word in con_contenido(question) if word not in FILLER}

    if not wanted:
        return []

    return [result for result in results
            if 2 * len(wanted & set(con_contenido(f"{result.titulo} {result.resumen}"))) >= len(wanted)]


def covers(question: str, result) -> bool:
    """El resultado dice todas las palabras que dan el tema: la copia local basta y no se sale a la web."""
    wanted = {word for word in con_contenido(question) if word not in FILLER}
    return bool(wanted) and wanted <= set(con_contenido(f"{result.titulo} {result.resumen}"))


def search(brain, query) -> str:
    """Tras el "sí": la copia local de Wikipedia y, si no basta, la consulta que se enseñó, en la web. Sin nada
    que trate de ella, "No lo sé"; sin internet, lo dice."""
    # Lo que viene de la web no entra en el historial de la charla.
    brain.last_action = None

    local = wikipedia_dual.local_results(brain, query.texto)
    enough = [result for result in local if covers(query.texto, result)]

    if enough:
        answer = f"{wikipedia_dual.FROM_LOCAL}\n\n{wikipedia_dual.blocks(enough, with_url=False)}"
        record(Fragment(WEB, answer))
        return answer

    try:
        # El "sí" del usuario es la respuesta a lo que pregunte el motor de permisos por esta consulta.
        found = searcher(brain).buscar(query, ask=lambda *args: ("sí", puente.via_actual()))
        results = relevant_results(query.texto, found.resultados)[:RESULTS]
    except Exception:
        return DONT_KNOW

    if not results:
        if not wikipedia_dual.offline(found):
            return DONT_KNOW

        # Sin internet, lo que la copia local tenga del tema, aunque sea a medias.
        partial = relevant_results(query.texto, local)[:RESULTS]

        if not partial:
            return f"{DONT_KNOW} {wikipedia_dual.OFFLINE}"

        answer = f"{wikipedia_dual.OFFLINE}\n\n{wikipedia_dual.FROM_LOCAL}\n\n" \
                 + wikipedia_dual.blocks(partial, with_url=False)
        record(Fragment(WEB, answer))
        return answer

    answer = f"{UNVERIFIED}\n\n{wikipedia_dual.blocks(results)}"
    record(Fragment(WEB, answer))
    return answer
