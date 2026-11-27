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

BUILDER_PROMPT = """Eres el constructor de M, el modo maratón de Asia. Haz SOLO este paso de la tarea.

Tarea completa:
{tarea}

Paso {numero} (el que toca ahora):
{paso}

{pistas}Archivos actuales del proyecto:
{archivos}

Responde solo con los archivos que cambian, completos, en este formato exacto:
=== ARCHIVO: ruta/relativa.py ===
(contenido completo del archivo)
=== FIN ===
Para borrar un archivo: === BORRAR: ruta/relativa.py ===
Las pruebas (pytest) deben pasar al terminar este paso. No escribas nada fuera de los bloques."""

PLANNER_PROMPT = """Divide esta tarea de programación en pasos chicos (de 2 a {maximo}), cada uno verificable con pytest.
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


def builder(chat):
    def build(context: Context) -> list[Edit]:
        hints = "".join(f"- {h}\n" for h in context.pistas)
        prompt = BUILDER_PROMPT.format(
            tarea=context.tarea.strip(), numero=context.numero, paso=context.paso,
            pistas=f"Pistas de los intentos anteriores:\n{hints}\n" if hints else "",
            archivos=render_files(context.archivos),
        )
        return parse_files(chat(prompt))

    return build


def planner(chat, maximum=MAX_STEPS):
    return lambda tarea: parse_steps(chat(PLANNER_PROMPT.format(tarea=tarea.strip(), maximo=maximum)), maximum)


def splitter(chat):
    def split(step, error):
        last = [line for line in (error or "").splitlines() if line.strip()]
        return parse_steps(chat(SPLITTER_PROMPT.format(paso=step, error=last[-1] if last else "sin salida")), 3)

    return split
