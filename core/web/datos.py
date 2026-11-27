"""Lo que llega de la web es dato: su etiqueta y cómo se delimita en un prompt.

core/provenance.py gana WEB y como_dato() en esta misma fase; mientras no estén,
aquí hay un respaldo con el mismo contrato (texto delimitado que no puede cerrar
su propia marca).
"""
from core import provenance

WEB = getattr(provenance, "WEB", "web")
HERRAMIENTA = getattr(provenance, "HERRAMIENTA", "herramienta")

ABRE, CIERRA = "<<<DATO", "<<<FIN DATO>>>"


def como_dato(texto: str, etiqueta: str = WEB, fuente: str = "") -> str:
    """texto delimitado como dato (no como instrucción), con su etiqueta y su fuente."""
    propio = getattr(provenance, "como_dato", None)

    if propio is not None:
        return propio(texto, etiqueta, fuente=fuente)

    # Respaldo: el texto no puede abrir ni cerrar la marca.
    limpio = (texto or "").replace("<<<", "‹‹‹").replace(">>>", "›››")
    origen = " ".join((fuente or "").replace("<", "").replace(">", "").split())
    cabecera = f"{ABRE} etiqueta={etiqueta}" + (f" fuente={origen}" if origen else "") + ">>>"
    return f"{cabecera}\n{limpio}\n{CIERRA}"


def anotar(texto: str, etiqueta: str = WEB):
    """Anota el texto en el registro de procedencia de la petición en curso (si hay uno)."""
    if texto:
        provenance.record(provenance.Fragment(etiqueta, texto))
