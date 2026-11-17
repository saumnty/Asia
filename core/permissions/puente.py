"""Puente entre Asia 1.0 y el motor de permisos (fase F1).

Brain no usa todavía el motor para decidir (decisión 1 del maratón): sus confirmaciones siguen
siendo las de 1.0. Este módulo es lo poco que las une con 2.0, sin cambiar lo que el usuario ve:

- `frase(texto, settings)`: frases fijas de 2.0, por texto exacto y solo con el flag `asia_2_0`
  ("qué has hecho hoy" → resumen de hoy de logs/permisos.jsonl).

Nada de aquí rompe a quien llama: sin flag o sin ajustes, `frase` devuelve None.
"""
import uuid

from core.actions.models import command_text
from core.permissions import audit

FLAG = "asia_2_0"
# Una sesión por proceso: la misma en la bitácora y en el diario de deshacer.
SESION = uuid.uuid4().hex[:8]

FRASES_HOY = {
    "que has hecho hoy", "que hiciste hoy", "que has hecho hoy asia", "que hiciste hoy asia",
    "muestra lo que has hecho hoy", "dime que has hecho hoy",
}


def activo(settings) -> bool:
    """El flag asia_2_0 está encendido (sin ajustes, o si fallan, no)."""
    getter = getattr(settings, "get", None)

    try:
        return bool(getter(FLAG, False)) if getter else False
    except Exception:
        return False


def frase(texto, settings=None) -> str | None:
    """La respuesta a una frase fija de 2.0, o None si el texto no es una (o el flag está apagado)."""
    if not activo(settings):
        return None

    comando = command_text(texto)

    if comando in FRASES_HOY:
        return audit.today_summary()

    return None
