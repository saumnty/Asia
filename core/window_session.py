"""La conversación de la ventanita (Z2), separada de la de la terminal.

La terminal se ve al compartir pantalla, así que nada de la ventana puede
llegar a ella más tarde:

- el historial del chat y lo que espera respuesta ("¿Abro X?", "¿Cuál
  archivo?", "confirmar envío"...) son propios de cada una: un "sí" en la
  terminal no contesta una pregunta de la ventana;
- lo que se guarda y la terminal mostraría después (pendientes al abrir,
  memoria, resumen del proyecto, cambios y ejecuciones pendientes, fuentes)
  no se hace desde la ventana.
"""
from contextlib import contextmanager

from core.model_selection import StickyModel

WINDOW_REFUSES = (
    "Eso no lo hago desde la ventana: quedaría guardado y la terminal, que se ve al compartir pantalla, "
    "podría mostrarlo. Hazlo en la terminal cuando no estés compartiendo."
)
# Métodos de Brain que guardan algo, o que actúan sobre lo guardado por la terminal.
TERMINAL_ONLY = (
    "handle_add_task",
    "handle_remember",
    "handle_summarize_and_save_project",
    "handle_update_project_memory",
    "handle_smart_refactor",
    "handle_generate_code",
    "handle_apply_change",
    "handle_cancel_change",
    "handle_run_sandbox",
    "confirm_run",
    "cancel_run",
    "handle_add_source",
    "handle_set_public",
    "handle_index_project_rag",
    "handle_affect_command",
    # B2: los comandos de 2.0 y "deshaz eso" cambian o enseñan lo guardado por la terminal.
    "handle_command_2_0",
    "deshacer_ultima",
)


def conversation_parts(brain):
    """(objeto, {atributo: cómo empieza}) de lo que es de cada conversación."""
    nothing = type(None)
    parts = [(brain, dict.fromkeys(
        ("pending_forget", "pending_repropose", "pending_file", "offered_search", "last_debug_report",
         "last_action", "pending_hide", "hide_listing", "pending_permiso"), nothing))]
    router = getattr(brain, "provider_router", None)

    if router is not None:
        parts.append((router, {
            "history": list, "history_labels": list, "last_fragments": nothing, "last_request": nothing,
            "pending_authorization": nothing, "pending_session": bool, "sticky_model": StickyModel,
        }))

    app_tool = getattr(getattr(brain, "tool_registry", None), "app_tool", None)

    if app_tool is not None:
        parts.append((app_tool, {"pending": nothing}))

    return parts


def refuse(*args, **kwargs):
    return WINDOW_REFUSES


@contextmanager
def window_conversation(brain, state: dict):
    """Dentro, brain habla con la conversación de la ventana (state, que vive con ella);
    al salir, la de la terminal queda como estaba."""
    missing = object()
    swapped = []
    blocked = []
    # Para /ocultar: lo escrito en la ventana no se ve al compartir pantalla.
    was_in_window = vars(brain).get("in_window", missing)
    brain.in_window = True

    try:
        for target, attributes in conversation_parts(brain):
            for name, start in attributes.items():
                key = (type(target).__name__, name)
                swapped.append((target, name, key, vars(target).get(name, missing)))
                setattr(target, name, state[key] if key in state else start())

        for name in TERMINAL_ONLY:
            if hasattr(brain, name):
                blocked.append((name, vars(brain).get(name, missing)))
                setattr(brain, name, refuse)

        yield
    finally:
        if was_in_window is missing:
            del brain.in_window
        else:
            brain.in_window = was_in_window

        for name, previous in blocked:
            if previous is missing:
                delattr(brain, name)
            else:
                setattr(brain, name, previous)

        for target, name, key, previous in swapped:
            state[key] = getattr(target, name, None)

            if previous is missing:
                delattr(target, name)
            else:
                setattr(target, name, previous)
