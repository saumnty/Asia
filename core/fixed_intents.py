"""Órdenes inequívocas que no necesitan el IntentEngine (~4 s por mensaje).

- "abre X" / "abrir X": open_app con X, si X parece el nombre de una app
  (pocas palabras, sin rutas, extensiones ni palabras de archivo o carpeta,
  sin una segunda orden). open_app ya tolera nombres aproximados y pide
  aclaración si no conoce la app.
- Consultas fijas: proyecto activo, configuración/provider y probar el
  cambio pendiente, con las frases exactas de abajo.
- "revisa el archivo X" / "revisa X", con X un archivo (ruta o nombre con
  extensión) y nada más: review_file. Por voz es una tarea larga, con su aviso
  fijo: sin el IntentEngine suena antes de 1 s. "a fondo", "la carpeta" o
  "y luego…" siguen al IntentEngine.
- "explica/resume X a fondo" (X con extensión o "el archivo X") y "resume la carpeta X a
  fondo": explain_file, summarize_file y summarize_folder; la frase del aviso de recorte.
- "recuérdame en N minutos / mañana a las H que X": /programar, con su misma confirmación (antes iba a remember).
- "busca en la biblioteca X", "busca X en mis fuentes", "consulta en
  Wikipedia X": search_project_rag con X, como /buscar. Por voz, el
  IntentEngine las mandaba a search_text (grep en el proyecto).

Ante cualquier duda, None: decide el IntentEngine.
"""
import re
import unicodedata

from core.actions.models import command_text

OPEN = re.compile(r"(abre|abrir|abreme|abrime|abrirme)\s+(?:(?:el|la|los|las|un|una|mi)\s+)?(?P<name>.+)")

# Con alguna de estas, "abre" no es abrir una app ("abre el archivo x", "abre la carpeta").
NOT_AN_APP = re.compile(
    r"\b(archivo|fichero|carpeta|directorio|proyecto|documento|script|codigo|pagina|web|url|link|enlace"
    r"|sesion|conversacion|chat|cambio|puerta|ventana|pestana|y|e|luego|despues|para|con|en|que|de mi)\b"
)
APP_NAME = re.compile(r"[a-z0-9+ ]+")
MAX_APP_WORDS = 4

# "qué hora es", "dime la hora", "qué horas son": la hora local sin el modelo (que decía no tenerla).
TIME_QUESTION = re.compile(
    r"(?:(?:hola|oye)\s+asia\s+)?(?:"
    r"que\s+hora\s+es(?:\s+ahora|\s+ahorita)?|que\s+horas\s+son|"
    r"(?:me\s+)?(?:dices|dime|podrias\s+decirme|puedes\s+decirme|sabes)\s+(?:la\s+)?hora(?:\s+actual)?|"
    r"la\s+hora(?:\s+actual)?|hora\s+actual)"
)

# "qué día es hoy", "fecha", "dime la fecha": igual, sin el modelo (inventaba la fecha).
DATE_QUESTION = re.compile(
    r"(?:(?:hola|oye)\s+asia\s+)?(?:"
    r"que\s+dia\s+es(?:\s+hoy)?|(?:a\s+)?que\s+dia\s+estamos(?:\s+hoy)?|a\s+cuantos\s+estamos(?:\s+hoy)?|"
    r"(?:que|cual\s+es\s+la)\s+fecha(?:\s+es)?(?:\s+(?:de\s+)?hoy)?|"
    r"(?:(?:me\s+)?(?:dices|dime|podrias\s+decirme|puedes\s+decirme|sabes)\s+)?(?:la\s+)?fecha(?:\s+(?:actual|de\s+hoy))?)"
)
# "con fecha", "qué hora es con fecha", "fecha y hora": las dos cosas.
DATE_AND_TIME = re.compile(
    r"(?:(?:hola|oye)\s+asia\s+)?(?:"
    r"(?:(?:que\s+hora\s+es|(?:dime|dame)\s+la\s+hora|la\s+hora|hora)\s+)?con\s+(?:la\s+)?fecha|"
    r"(?:(?:dime|dame)\s+)?(?:la\s+)?(?:fecha\s+y\s+(?:la\s+)?hora|hora\s+y\s+(?:la\s+)?fecha)(?:\s+actual)?)"
)

def clock_question(text: str):
    """"time", "date", "both" o None: el texto entero, no "a qué hora es la reunión"."""
    # Sin puntuación interior: "Hola, Asia. ¿Qué hora es?" llega así del micrófono.
    plain = " ".join(re.sub(r"[¿?¡!,.;:]", " ", command_text(text or "")).split())

    for kind, pattern in (("time", TIME_QUESTION), ("date", DATE_QUESTION), ("both", DATE_AND_TIME)):
        if pattern.fullmatch(plain):
            return kind

    return None


SEARCH_VERB = r"(?:(?:puedes|podrias|me\s+puedes)\s+)?(?:busca|buscame|buscar|buscarme|consulta|consultar|mira|investiga)"
# Dónde: la biblioteca de /fuentes. "en wikipedia" queda en la pregunta: elige la fuente.
LIBRARY_PLACE = (
    r"(?:(?:en|dentro de)\s+)(?P<place>(?:la|mi|tu)\s+biblioteca|(?:mis|las|tus)\s+fuentes"
    r"|(?:la|mi|tu)\s+documentacion(?:\s+(?:offline|local|que\s+te\s+di|de\s+(?P<topic>ros\s*2|gazebo|python)))?"
    r"|(?:los|mis)\s+documentos\s+que\s+te\s+di|wikipedia)"
)
LIBRARY_BEFORE = re.compile(rf"(?:oye\s+asia\s+)?{SEARCH_VERB}\s+{LIBRARY_PLACE}\s+(?:sobre\s+|acerca\s+de\s+)?(?P<question>.+)")
LIBRARY_AFTER = re.compile(rf"(?:oye\s+asia\s+)?{SEARCH_VERB}\s+(?P<question>.+?)\s+{LIBRARY_PLACE}")

FIXED_PHRASES = {
    **dict.fromkeys(
        ["muestra el proyecto activo", "muestrame el proyecto activo", "dime el proyecto activo",
         "que proyecto esta activo", "cual es el proyecto activo", "proyecto activo"],
        "show_active_project",
    ),
    **dict.fromkeys(
        ["que provider estas usando", "que proveedor estas usando", "que provider usas",
         "que proveedor usas", "muestra la configuracion", "muestrame la configuracion",
         "configuracion actual"],
        "show_settings",
    ),
    **dict.fromkeys(["prueba el cambio pendiente"], "run_sandbox"),
}


REVIEW_FILE = re.compile(
    r"(?:oye\s+asia\s+)?(?:revisa|revisame|revisar|revise)\s+(?:el\s+archivo\s+|el\s+fichero\s+)?"
    r"(?P<path>[\w.:/\\-]+\.[a-z0-9]{1,5})",
    re.IGNORECASE,
)


def review_file(text: str):
    """{"action": "review_file", "params": {"file_path"}} o None (ver arriba)."""
    if not text or "\n" in text.strip():
        return None

    original = text.strip().strip(" .!¡?¿,")
    match = REVIEW_FILE.fullmatch(same_length_plain(original.replace(",", " ")))

    if not match:
        return None

    return {"action": "review_file", "params": {"file_path": original[match.start("path"):match.end("path")]}}


DETAIL_VERBS = {"explica": "explain_file", "explicame": "explain_file", "explicar": "explain_file",
                "resume": "summarize_file", "resumeme": "summarize_file", "resumir": "summarize_file"}
# "explica ROADMAP.md a fondo" (la frase que sugiere el aviso de recorte): el archivo lleva extensión,
# o "el archivo" delante. "la carpeta docs a fondo" también.
DETAIL_FILE = re.compile(
    r"(?:oye\s+asia\s+)?(?P<verb>explica|explicame|explicar|resume|resumeme|resumir)\s+"
    r"(?:(?P<word>el\s+archivo\s+|el\s+fichero\s+)(?P<stem>[\w.:/\\-]+)|(?P<path>[\w.:/\\-]+\.[a-z0-9]{1,5}))\s+a\s+fondo",
)
DETAIL_FOLDER = re.compile(
    r"(?:oye\s+asia\s+)?(?:resume|resumeme|resumir)\s+(?:la\s+carpeta|el\s+directorio)\s+(?P<path>[\w.:/\\-]+)\s+a\s+fondo"
)


def detail_request(text: str):
    """{"action", "params"} de "explica/resume X a fondo" o None.

    El IntentEngine lo mandaba a review_file_deep (por "a fondo") y mandaba el archivo entero al 7B.
    """
    if not text or "\n" in text.strip():
        return None

    original = text.strip().strip(" .!¡?¿,")
    plain = same_length_plain(original.replace(",", " "))
    match = DETAIL_FILE.fullmatch(plain)

    if match:
        group = "stem" if match.group("stem") else "path"
        path = original[match.start(group):match.end(group)]
        return {"action": DETAIL_VERBS[match.group("verb")], "params": {"file_path": path}}

    match = DETAIL_FOLDER.fullmatch(plain)

    if match:
        return {"action": "summarize_folder", "params": {"folder_path": original[match.start("path"):match.end("path")]}}

    return None


def same_length_plain(text: str) -> str:
    """Minúsculas y sin acentos, letra por letra: cada posición es la misma que en text."""
    plain = []

    for char in text.lower():
        base = "".join(c for c in unicodedata.normalize("NFKD", char) if not unicodedata.combining(c))
        plain.append(base[:1] if len(base) >= 1 else char)

    return "".join(plain)


def library_search(text: str):
    """{"action": "search_project_rag", "params": {"question"}} o None.

    La pregunta sale del texto original (con acentos y mayúsculas), sin el verbo ni el
    lugar; con "en wikipedia" termina en " en wikipedia", que en /buscar elige la fuente.
    """
    if not text or "\n" in text.strip():
        return None

    original = text.strip().strip(" .!¡¿").replace(",", " ")
    plain = same_length_plain(original)
    match = LIBRARY_BEFORE.fullmatch(plain) or LIBRARY_AFTER.fullmatch(plain)

    if not match:
        return None

    question = " ".join(original[match.start("question"):match.end("question")].split()).strip(" ?")

    if not question:
        return None

    question = question.lstrip("¿")
    question = f"{question} en wikipedia" if match.group("place") == "wikipedia" else question

    if match.group("topic"):
        question = f"{question} en {original[match.start('topic'):match.end('topic')]}"

    return {"action": "search_project_rag", "params": {"question": question}}


# "recuérdame en 20 minutos que X", "recuérdame mañana a las 9 de la noche que X": un recordatorio a una hora,
# no un dato para la memoria. "recuérdame que X" (sin cuándo) no es de aquí.
REMINDER = re.compile(
    r"(?:(?:oye|hola)\s+asia[\s,]+)?(?:(?:puedes|podrias)\s+)?(?:recuerdame|recordarme|recuerda me|avisame|me recuerdas)\s+"
    r"(?:en\s+(?P<n>\d+|un|una|media)\s+(?P<unit>minutos?|horas?)"
    r"|(?P<day>hoy|manana)\s+a\s+las?\s+(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?"
    r"(?:\s+(?:de la\s+(?P<part>manana|tarde|noche)|(?P<ampm>am|pm)))?)"
    r"(?:\s*[,:]\s*|\s+)(?:(?:que|de)\s+)?(?P<what>.+)"
)


def reminder_command(text: str):
    """"/programar <cuándo>: <qué>" de un "recuérdame…" con hora, o None."""
    if not text or "\n" in text.strip():
        return None

    original = text.strip().strip(" .!¡?¿,")
    match = REMINDER.fullmatch(same_length_plain(original))

    if not match:
        return None

    what = original[match.start("what"):match.end("what")].strip()

    if match.group("unit"):
        n, unit = match.group("n"), match.group("unit")

        if n == "media":
            if not unit.startswith("hora"):
                return None

            n, unit = "30", "minutos"

        return f"/programar en {1 if n in ('un', 'una') else int(n)} {unit}: {what}"

    hour, part = int(match.group("hour")), match.group("part") or match.group("ampm")

    # "las 9 de la noche" son las 21; "las 12 de la noche" o "12 am", las 0.
    if part in ("tarde", "noche", "pm") and hour < 12:
        hour += 12
    elif part in ("noche", "am") and hour == 12:
        hour = 0

    day = "manana" if match.group("day") == "manana" else "hoy"
    return f"/programar {day} a las {hour}:{match.group('minute') or '00'}: {what}"


def says_library(text: str) -> bool:
    """True si la frase dice «la/mi/tu biblioteca»: toda ella, también la enciclopedia, no solo los proyectos."""
    plain = same_length_plain((text or "").strip().strip(" .!¡¿").replace(",", " "))
    match = LIBRARY_BEFORE.fullmatch(plain) or LIBRARY_AFTER.fullmatch(plain)
    return bool(match) and match.group("place").endswith("biblioteca")


def fixed_intent(text: str):
    """{"action", "params"} como el IntentEngine, o None si hay duda."""
    if not text or "\n" in text.strip():
        return None

    if clock_question(text):
        return {"action": "show_time", "params": {}}

    library = library_search(text)

    if library:
        return library

    review = review_file(text)

    if review:
        return review

    detail = detail_request(text)

    if detail:
        return detail

    # Una ruta o un nombre de archivo ("abre a.py", "abre C:\\x") va al IntentEngine.
    if re.search(r"[@/\\]|\.[a-z0-9]{1,5}\b", text.lower()):
        return None

    command = command_text(text)
    action = FIXED_PHRASES.get(command)

    if action:
        return {"action": action, "params": {}}

    match = OPEN.fullmatch(command)

    if not match:
        return None

    name = match.group("name").strip()

    if not APP_NAME.fullmatch(name) or len(name.split()) > MAX_APP_WORDS or NOT_AN_APP.search(name):
        return None

    return {"action": "open_app", "params": {"app_name": name}}
