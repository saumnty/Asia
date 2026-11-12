from pathlib import Path

from config.settings_manager import SettingsManager
from core.model_selection import model_for
from core.provenance import ARCHIVO, Fragment, record
from providers.ollama_provider import CHARS_PER_TOKEN, RESPONSE_RESERVE_TOKENS, model_options
from providers.provider_router import SYSTEM_PROMPT
from tools.debug_context import (
    SPECULATIVE_WARNING,
    build_debug_context,
    context_note,
    mark_speculative,
    verify_citations,
)
from tools.review_findings import FINDING_FORMAT, HONESTY_RULES, numbered, render_report
from tools.write_safety import find_truncating_rewrites

TRUNCATED_PREVIEW_MARK = "... [archivo recortado]"

# Un problema más largo no deja sitio para los archivos.
MAX_ISSUE_CHARS = 2000

UNVERIFIED_DIAGNOSIS = (
    "Diagnóstico NO verificado: es el análisis del modelo. Solo las citas de "
    "EVIDENCIA se comprobaron contra los archivos."
)


# Un archivo que no cabe en el contexto se revisa por trozos; más de esto tardaría minutos.
MAX_CHUNKS = 5
# La estimación de tokens se queda corta con código denso (como BRIEF_ESTIMATE_MARGIN).
ESTIMATE_MARGIN = 1.2


def deep_prompt(file_path: str, numbered_text: str, where: str = "") -> str:
    """El prompt de review_file_deep; where ("líneas 1 a 90 de 400") si es un trozo del archivo."""
    portion = f"\nSolo ves {where}; revisa solo esas líneas.\n" if where else ""

    return f"""
Actúa como Senior Debugger.

Analiza profundamente este archivo buscando errores reales y casos límite.

Archivo:
{file_path}
{portion}
Contenido (cada línea empieza con su número):
{numbered_text}

Busca especialmente:
- datos que se pierden o quedan corruptos si algo falla a la mitad
- colecciones vacías y valores None
- errores lógicos y retornos inconsistentes
- excepciones capturadas que ocultan un fallo

{HONESTY_RULES}

{FINDING_FORMAT}
"""


def chunk_where(first: int, text: str, total: int) -> str:
    return f"las líneas {first} a {first + len(text.splitlines()) - 1} de {total}"


def split_for_context(file_path: str, content: str, settings) -> list:
    """[(primera línea, texto)]: el archivo entero si cabe en el contexto del modelo; si no, trozos que sí caben.

    Mandarlo entero hacía que Ollama descartara el principio del prompt sin avisar (un ROADMAP
    de ~56 000 tokens en un contexto de 16 384) y la respuesta no valía. Los trozos conservan
    los números de línea del archivo. Se revisan como mucho MAX_CHUNKS.
    """
    lines = content.splitlines()
    num_ctx = model_options(settings, model_for(settings, "code")).get("num_ctx") or 0
    overhead = len(deep_prompt(file_path, "", chunk_where(1, "x", len(lines))))
    room = int((num_ctx - RESPONSE_RESERVE_TOKENS) * CHARS_PER_TOKEN / ESTIMATE_MARGIN) - overhead
    # Cada línea lleva "123 | " delante.
    width = len(str(len(lines))) + 3
    cost = [len(line) + width + 1 for line in lines]

    if not num_ctx or room <= 0 or sum(cost) <= room:
        return [(1, content)]

    chunks, start, used = [], 0, 0

    for index, size in enumerate(cost):
        if used and used + size > room:
            chunks.append((start + 1, "\n".join(lines[start:index])))
            start, used = index, 0

        used += min(size, room)

    chunks.append((start + 1, "\n".join(lines[start:])))
    # Una sola línea más larga que el contexto se recorta.
    return [(first, "\n".join(line[:max(room - width, 1)] for line in text.splitlines())) for first, text in chunks[:MAX_CHUNKS]]


def chunk_note(chunks: list, total: int) -> str:
    """Aviso del reporte cuando el archivo se revisó por trozos; vacío si cabía entero."""
    if len(chunks) <= 1:
        return ""

    first, last = chunks[0][0], chunks[-1][0] + len(chunks[-1][1].splitlines()) - 1
    note = f"El archivo no cabe en el contexto del modelo: lo revisé en {len(chunks)} trozos (líneas {first} a {last} de {total})."

    return f"{note} Las {total - last} líneas siguientes no se revisaron." if last < total else note


def debug_prompt(issue: str, evidence: str, context: str) -> str:
    # El problema va al principio y se repite al final: si Ollama recortara
    # el principio del prompt, el final se conserva.
    return f"""
Actúa como DebugAgent senior para este proyecto Python.

Problema reportado:
{issue}

Evidencia encontrada (líneas con ruta:línea):
{evidence}

Archivos más relacionados con el problema (ordenados por coincidencias):
{context}

Tu tarea:
1. Identifica archivos sospechosos.
2. Explica la causa más probable.
3. NO propongas modificar archivos todavía.
4. NO inventes cambios.
5. Si no tienes evidencia suficiente, dilo claramente.
6. Prioriza archivos de entrada/salida como main.py, core/brain.py, providers/provider_router.py y tools/tool_registry.py si el bug menciona respuestas None, duplicadas o impresión en terminal.

Responde con:

SUMMARY:
resumen breve del bug

SUSPECT_FILES:
archivos sospechosos con motivo

LIKELY_CAUSE:
causa más probable

EVIDENCIA:
una línea por cada línea de código en que te basas, con el formato
ruta | línea copiada literalmente del archivo

RECOMMENDED_NEXT_STEP:
qué archivo revisar o corregir primero

Recuerda: el problema reportado es: {issue}
"""


class DebugAgentTool:
    name = "debug_project"
    description = "Investiga bugs buscando archivos relevantes y genera contexto para proponer fixes."

    def __init__(self, tool_registry, provider_router):
        self.tool_registry = tool_registry
        self.provider_router = provider_router

    def debug_project(self, issue: str, folder_path: str = "."):
        """Diagnóstico de un bug: una llamada al LLM, sin modificar archivos.

        El contexto entra en ollama_num_ctx (ver tools/debug_context.py) y
        las citas de EVIDENCIA se comprueban contra los archivos; el resto
        del diagnóstico no está verificado y el reporte lo dice.
        """
        base = Path(folder_path)

        if not base.is_absolute():
            base = Path.cwd() / base

        if not base.exists():
            return f"No encontré la carpeta: {base}"

        issue = issue[:MAX_ISSUE_CHARS]

        def render(evidence, context):
            return debug_prompt(issue, evidence, context)

        ctx = build_debug_context(issue, base, SettingsManager(), render, system_chars=len(SYSTEM_PROMPT))
        # scan() lee los archivos sin pasar por ToolRegistry: se anotan aquí.
        record(Fragment(ARCHIVO, ctx.prompt))
        # Opciones de revisión (temperatura baja): con las del chat el formato
        # de EVIDENCIA cambiaba de una ejecución a otra.
        response = self.provider_router.ask(ctx.prompt, review=True)

        # Sin ninguna cita encontrada, el aviso va primero y las secciones se
        # etiquetan como especulativas: no se presentan como un diagnóstico.
        diagnosis, speculative = mark_speculative(verify_citations(response, ctx.files))
        header = f"{SPECULATIVE_WARNING}\n{UNVERIFIED_DIAGNOSIS}" if speculative else UNVERIFIED_DIAGNOSIS

        return f"{header}\n{context_note(ctx)}\n\n{diagnosis}"
    
    # Las heurísticas de analyze_static (p. ej. "posible índice fuera de rango"
    # en cada df[col]) no entran en estos prompts: el modelo las repetía como
    # hallazgos y sus citas sí existen, así que pasaban la verificación.
    def review_file_deep(self, file_path: str, show_unverified: bool = False):
        content = self.tool_registry.execute(
            "read_file",
            file_path=file_path
        )

        if not content or content.startswith("No encontré"):
            return f"No pude leer el archivo: {file_path}"

        chunks = split_for_context(file_path, content, SettingsManager())
        total = len(content.splitlines())
        responses = [
            self.provider_router.ask(
                deep_prompt(file_path, numbered(text, first, total), chunk_where(first, text, total) if len(chunks) > 1 else ""),
                review=True,
            )
            for first, text in chunks
        ]

        return render_report(
            file_path, responses, content, show_unverified,
            auto_findings=self.automatic_findings(file_path, content),
            note=chunk_note(chunks, total)
        )

    def automatic_findings(self, file_path: str, content: str) -> list[dict]:
        """Avisos de reglas deterministas (sin LLM); solo para Python.

        Se analiza el archivo completo: si content es una vista previa
        recortada, ast no podría parsearlo.
        """
        if Path(file_path).suffix.lower() != ".py":
            return []

        if content.rstrip().endswith(TRUNCATED_PREVIEW_MARK):
            content = self.tool_registry.execute("read_file", file_path=file_path)

        return find_truncating_rewrites(content)

    def review_project_files(self, file_paths: list, max_chars: int = 3000, show_unverified: bool = False):
        if not file_paths:
            return "No hay archivos para revisar."

        full_report = ""

        for file_path in file_paths:
            content = self.tool_registry.execute(
                "read_file_preview",
                file_path=file_path,
                max_chars=max_chars
            )

            prompt = f"""
Actúa como Senior Debugger.

Revisa SOLO este archivo.

Archivo:
{file_path}

Contenido (cada línea empieza con su número):
{numbered(content)}

{HONESTY_RULES}
- No menciones otros archivos.
- No propongas código todavía.

{FINDING_FORMAT}
"""

            response = self.provider_router.ask(prompt, review=True)
            file_report = render_report(
                file_path, response, content, show_unverified,
                auto_findings=self.automatic_findings(file_path, content)
            )

            full_report += f"""

==============================
REPORTE POR ARCHIVO
==============================

{file_report}
"""

        return full_report