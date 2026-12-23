"""Elegir el nivel SOLO por el tipo de tarea (2x_DISENO.md, 17.2 y 17.4 puntos 2 y 3). Flag asia_2_x. Sin modelo, sin red.

Quien llama dice qué manejador de Brain es (la acción) y, para la charla, el dominio; una tabla fija en código lo vuelve un
**tipo de tarea** y de ahí salen el nivel con que empieza, el techo y si cae en la ruta de Claude para lo sensible y difícil. El
modelo no se autoclasifica y lo que venga de una página, un correo o un archivo no puede subir el nivel: aquí solo entran la
acción, el dominio, las etiquetas de procedencia y el texto (con las mismas reglas de core/x2/sensible.py).
Una acción que no está en la tabla es «no declarada»: nivel 1.
"""
from dataclasses import dataclass

from core.x2 import niveles, sensible

# Acciones de core/brain.py (Brain.HANDLERS) → tipo de la tabla de niveles. Lo que no está aquí no sale de tu PC.
ACCION_A_TIPO = {
    "remember": "memoria", "recall": "memoria", "forget": "memoria", "update_project_memory": "memoria",
    "ask_project_memory": "memoria", "show_glossary": "memoria",
    "add_task": "recordatorios", "close_task": "recordatorios", "list_tasks": "recordatorios",
    "show_time": "ordenes", "show_settings": "ordenes", "set_provider": "ordenes", "set_public": "ordenes",
    "set_active_project": "ordenes", "show_active_project": "ordenes", "list_sources": "ordenes", "add_source": "ordenes",
    "show_pending_change": "ordenes", "cancel_change": "ordenes", "apply_change": "ordenes",
    "map_project": "archivos", "find_dependencies": "archivos", "find_references": "archivos", "detect_dead_code": "archivos",
    "index_project_rag": "archivos", "search_project_rag": "archivos",
    "summarize_file": "resumen_propio", "summarize_folder": "resumen_propio", "summarize_and_save_project": "resumen_propio",
    "explain_file": "codigo", "explain_symbol": "codigo", "review_file": "codigo", "review_file_deep": "codigo",
    "review_project": "codigo", "debug_project": "codigo", "generate_code": "codigo", "smart_refactor": "codigo",
    "run_sandbox": "codigo",
}
DOMINIO_A_TIPO = {"general": "conocimiento", "code": "codigo", "math": "conocimiento"}      # la charla suelta, sin datos tuyos
CHARLA = "charla"
NO_DECLARADO = "no_declarado"


@dataclass(frozen=True)
class Plan:
    tipo: str
    empieza: int
    techo: int
    niveles: tuple          # lo que esta tarea, con ese contenido, podría usar (siempre incluye el 1)
    claude_directo: bool    # sensible Y difícil: va a Claude sin preguntar (si el local falla)
    porque: str = ""


def tipo_de(accion=None, dominio=None, *, charla=False) -> str:
    """El tipo declarado: por la acción de Brain; sin acción, por el dominio de una pregunta de conocimiento; si no, no declarado."""
    if accion in ACCION_A_TIPO:
        return ACCION_A_TIPO[accion]

    if accion:
        return NO_DECLARADO

    if charla:
        return CHARLA

    return DOMINIO_A_TIPO.get(str(dominio), NO_DECLARADO)


def etiquetas_de(fragmentos) -> frozenset:
    """Las etiquetas de procedencia (core/provenance.Fragment) que mira la jerarquía. Sin fragmentos: no se sabe → vacío, que no
    deja pasar nada más allá del nivel 1."""
    return frozenset(str(getattr(f, "label", f) or "").strip().lower() for f in fragmentos or () if getattr(f, "label", f))


def planear(accion=None, dominio=None, *, etiquetas=("usuario",), texto="", modo="normal", charla=False, local_fallo=False) -> Plan:
    tipo = tipo_de(accion, dominio, charla=charla)
    empieza, techo = niveles.TAREAS.get(tipo, (1, 1))
    permitidos, porque = niveles.permitidos(tipo, etiquetas, texto, modo)
    directo, motivo_claude = niveles.ruta_claude(tipo, etiquetas, texto, modo, dificil=local_fallo)
    return Plan(tipo, empieza, min(techo, max(permitidos)), permitidos, directo, "" if directo else (porque or motivo_claude))


def sensible_de(texto) -> str:
    return sensible.motivo(texto)
