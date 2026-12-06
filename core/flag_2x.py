"""El flag de lo pequeño de 2.x (`asia_2_x`): apagado por defecto, aparte de `asia_2_0`.

La clave no está en config/defaults.json: «falta» significa apagado, como pasó con `asia_2_0` antes de B8. Se enciende
solo en tu config/settings.json. Cada mejora de 2.x que cuelga de él con la fecha en docs/planes/2x_*.md.
"""
FLAG = "asia_2_x"


def activo(settings) -> bool:
    """True solo si el ajuste es exactamente true (un texto «false» o un 1 no lo encienden)."""
    getter = getattr(settings, "get", None)

    if getter is None:
        return False

    try:
        return getter(FLAG, False) is True
    except (TypeError, ValueError):
        return False
