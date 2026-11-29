"""Comando /gastos (Brain: core/actions/comandos_2_0.py, con asia_2_0)."""
import re

PATRON = re.compile(r"^\s*/gastos\s*$", re.IGNORECASE)


def manejar(texto, libro) -> str | None:
    """El resumen de gastos si el texto es /gastos; None si no es de este comando."""
    if not PATRON.match(texto or ""):
        return None
    return libro.resumen()
