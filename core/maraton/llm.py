"""Adaptadores de M para un modelo de verdad: planear, construir y dividir con chat(prompt) -> texto.

chat es cualquier función de texto a texto (ProviderRouter.chat, un modelo de Ollama, un fake en
las pruebas). El modelo nunca decide permisos: solo propone archivos, que M pasa por el motor.

Formato que se le pide al constructor (fácil de leer para un 7B y de comprobar sin LLM):

    === ARCHIVO: calc.py ===
    def suma(a, b):
        return a + b
    === FIN ===
    === BORRAR: viejo.py ===
"""
import re

from core.maraton.runner import Context, Edit

FILE_BLOCK = re.compile(r"^=== ARCHIVO: (?P<path>[^=\n]+?) ===[ \t]*\n(?P<body>.*?)^=== FIN ===[ \t]*$",
                        re.MULTILINE | re.DOTALL)
DELETE = re.compile(r"^=== BORRAR: (?P<path>[^=\n]+?) ===[ \t]*$", re.MULTILINE)
NUMBERED = re.compile(r"^\s*(?:\d+[.)]|[-*])\s+(?P<text>.+?)\s*$", re.MULTILINE)
FENCE = re.compile(r"^```[a-zA-Z0-9_+-]*[ \t]*\n(?P<code>.*?)^```[ \t]*\n?", re.MULTILINE | re.DOTALL)

MAX_STEPS = 12
MAX_FILE_CHARS = 6000
MAX_CONTEXT_CHARS = 24000

BUILDER_PROMPT = """Eres un programador de Python. Haz SOLO este paso de la tarea, y siempre con su prueba.

Tarea completa:
{tarea}

Paso {numero} (el que toca ahora):
{paso}

{pistas}Archivos actuales del proyecto:
{archivos}

Reglas obligatorias:
1. El PRIMER bloque es siempre la prueba: un archivo test_<modulo>.py con funciones test_...() y assert (pytest).
   Una respuesta sin prueba falla, aunque el paso no la mencione. Si la prueba ya existe, devuélvela completa.
2. Después, el código que hace pasar esa prueba.
3. Conserva lo que ya existe: al devolver un archivo, incluye todas sus funciones y clases anteriores, aunque
   el paso no las nombre. No borres ni renombres ninguna salvo que la tarea lo pida.
4. Pon los archivos en la raíz (suma.py, test_suma.py), salvo que la tarea o los archivos actuales usen carpetas.

Responde solo con bloques, en este formato exacto. Ejemplo para un paso "crea doble(x)":
=== ARCHIVO: test_doble.py ===
from doble import doble


def test_doble():
    assert doble(2) == 4
=== FIN ===
=== ARCHIVO: doble.py ===
def doble(x):
    return x * 2
=== FIN ===
Cada archivo va completo. Para borrar un archivo: === BORRAR: ruta.py ===
No escribas nada fuera de los bloques."""

PLANNER_PROMPT = """Divide esta tarea de programación en pasos (de 1 a {maximo}). Usa el MENOR número posible.
Cada paso es una función o un cambio completo CON su prueba pytest. Nunca hagas un paso solo para escribir
pruebas, un paso por cada caso de prueba, ni pasos para crear, guardar o ejecutar archivos.
Si la tarea es una sola función pequeña, responde con UN solo paso.

Ejemplo. Tarea: "crea doble(x) con su prueba". Respuesta:
1. Crear doble(x) con su prueba.

Responde solo con una lista numerada, un paso por línea, sin explicaciones.

Tarea:
{tarea}"""

SPLITTER_PROMPT = """Este paso de una tarea falló varias veces. Divídelo en 2 o 3 pasos más chicos, cada uno
verificable con pytest. Responde solo con una lista numerada.

Paso: {paso}
Último error: {error}"""


def parse_files(text: str) -> list[Edit]:
    """Los bloques ARCHIVO/BORRAR de la respuesta; un bloque con ``` dentro se queda con el código."""
    edits = []

    for match in FILE_BLOCK.finditer(text or ""):
        body = match["body"]
        fenced = FENCE.search(body)
        if fenced and not body[:fenced.start()].strip():
            body = fenced["code"]
        edits.append(Edit(match["path"].strip(), body if body.endswith("\n") else body + "\n"))

    edits += [Edit(m["path"].strip(), None) for m in DELETE.finditer(text or "")]
    return edits


def parse_steps(text: str, maximum=MAX_STEPS) -> list[str]:
    return [m["text"] for m in NUMBERED.finditer(text or "")][:maximum]


def render_files(files: dict, limit=MAX_CONTEXT_CHARS) -> str:
    parts, total = [], 0

    for path, content in files.items():
        shown = content if len(content) <= MAX_FILE_CHARS else content[:MAX_FILE_CHARS] + "\n… (recortado)\n"
        if total + len(shown) > limit:
            parts.append(f"--- {path} (no cabe en el contexto) ---")
            continue
        parts.append(f"--- {path} ---\n{shown}")
        total += len(shown)

    return "\n".join(parts) or "(ninguno todavía)"


# El 7B inventó "maratón/suma_numeros.py": tomó el nombre del modo por una carpeta.
INVENTED_DIR = re.compile(r"^(?:[.]/)?marat[oó]n/", re.IGNORECASE)


def without_invented_dir(edits: list, context: Context) -> list:
    """Quita una carpeta maratón/ que ni la tarea nombra ni existe entre los archivos."""
    if "marat" in context.tarea.casefold() or any(INVENTED_DIR.match(path.replace(chr(92), "/")) for path in context.archivos):
        return edits

    return [Edit(INVENTED_DIR.sub("", edit.path.replace(chr(92), "/")), edit.content) for edit in edits]


def builder(chat):
    def build(context: Context) -> list[Edit]:
        hints = "".join(f"- {h}\n" for h in context.pistas)
        prompt = BUILDER_PROMPT.format(
            tarea=context.tarea.strip(), numero=context.numero, paso=context.paso,
            pistas=f"Pistas de los intentos anteriores:\n{hints}\n" if hints else "",
            archivos=render_files(context.archivos),
        )
        return without_invented_dir(parse_files(chat(prompt)), context)

    return build


# Un paso que solo escribe pruebas sobra: cada paso ya sale con la suya (el 7B los repite por cada caso).
TEST_ONLY = re.compile(r"^(escrib|cre|añad|agreg|implement)\w*\s+(una?\s+|unas\s+|la\s+|las\s+)?(pruebas?|tests?)\b",
                       re.IGNORECASE)


def without_test_only(steps: list) -> list:
    """Sin los pasos que solo escriben pruebas, salvo que todos lo sean (la tarea es escribirlas)."""
    return [step for step in steps if not TEST_ONLY.match(step)] or steps


# Una función y su prueba son un solo paso (el 7B las parte: crearla, validarla, probarla…).
FUNCTION_NAME = re.compile(r"\b([A-Za-z_]\w*)\(|\bfunci[oó]n\s+(?:llamada\s+)?[`«\"']([A-Za-z_]\w*)", re.IGNORECASE)
# Pasos que no nombran función y solo rematan el anterior: probarlo, ejecutarlo o guardarlo.
FOLLOW_UP = re.compile(r"^(prob|verific|comprob|valid|ejecut|corr|guard)\w*\b.*\b(pruebas?|tests?|funci[oó]n|archivo|"
                       r"c[oó]digo|pytest|funcione)\b|^(escrib|cre|añad|agreg)\w*\s+(su|sus)\s+(pruebas?|tests?)\b",
                       re.IGNORECASE)


def one_step_per_function(steps: list) -> list:
    """Junta con el primero los pasos que hablan de las mismas funciones, y con el anterior los que solo lo
    prueban, ejecutan o guardan. El texto de los juntados se conserva, separado por «; »."""
    merged: list = []       # [textos, funciones]

    for step in steps:
        names = {a or b for a, b in FUNCTION_NAME.findall(step)}
        same = next((m for m in merged if names and names <= m[1]), None)

        if same is None and not names and merged and FOLLOW_UP.match(step):
            same = merged[-1]

        if same is None:
            merged.append([[step], names])
        else:
            same[0].append(step)

    return ["; ".join(text.rstrip(". ") if len(texts) > 1 else text for text in texts) for texts, _ in merged]


# Pasos sin nada que programar ni probar: con ellos cada intento acaba en "no hay pruebas" (ensayo del 2-dic).
NO_CODE = re.compile(r"^(verific|comprueb|comprob|revis|asegur|aseg[úu]r)\w*\s+(si|de que|que)\b.*"
                     r"\b(archivo|carpeta|directorio)\b.*\b(exist|vac[ií])", re.IGNORECASE)


def without_no_code(steps: list) -> list:
    return [step for step in steps if not NO_CODE.match(step)] or steps


def function_names(text: str) -> set:
    """Las funciones que nombra un texto: sin métodos (str.translate), clases ni excepciones, ni pruebas."""
    names = set()

    for match in FUNCTION_NAME.finditer(text):
        name = match[1] or match[2]
        method = match.start() and text[match.start() - 1] == "."
        if not method and name[0].islower() and not name.startswith("test_"):
            names.add(name)

    return names


def whole_task(steps: list, task: str) -> list:
    """Si la tarea nombra una sola función y el plan ninguna otra, es un paso, aunque los pasos no la nombren."""
    names = function_names(task)

    if len(steps) < 2 or len(names) != 1 or any(function_names(step) - names for step in steps):
        return steps

    return [f"Haz toda la tarea en este paso: {names.pop()}() y su prueba."]


def plan_steps(text: str, maximum=MAX_STEPS, task: str = "") -> list[str]:
    """Los pasos de la respuesta del planificador (o del divisor), ya sin los que sobran."""
    steps = without_no_code(without_test_only(parse_steps(text, maximum)))
    return one_step_per_function(whole_task(steps, task))


def planner(chat, maximum=MAX_STEPS):
    return lambda tarea: plan_steps(chat(PLANNER_PROMPT.format(tarea=tarea.strip(), maximo=maximum)), maximum, tarea)


def splitter(chat):
    def split(step, error):
        last = [line for line in (error or "").splitlines() if line.strip()]
        return plan_steps(chat(SPLITTER_PROMPT.format(paso=step, error=last[-1] if last else "sin salida")), 3, step)

    return split
