"""La hora local dicha en voz alta, sin pasar por el modelo ("qué hora es").

Se escribe con palabras ("Son las 2 con 35 minutos de la tarde.") y no "14:35": Piper lee mal los
dos puntos. now() es el reloj del equipo; las pruebas lo cambian.
"""
from datetime import datetime


def now() -> datetime:
    return datetime.now()


def day_period(hour: int) -> str:
    if hour < 6:
        return "de la madrugada"

    if hour < 12:
        return "de la mañana"

    if hour < 19:
        return "de la tarde"

    return "de la noche"


def spoken_time(moment: datetime | None = None) -> str:
    """"Son las 2 con 35 minutos de la tarde."; "Es la 1 en punto de la tarde."; "Son las 12 en punto del mediodía"."""
    moment = moment or now()
    hour12 = moment.hour % 12 or 12
    minutes = moment.minute
    verb = "Es la" if hour12 == 1 else "Son las"

    if hour12 == 12 and moment.hour == 12:
        period = "del mediodía"
    elif hour12 == 12:
        period = "de la medianoche"
    else:
        period = day_period(moment.hour)

    if minutes == 0:
        clock = f"{hour12} en punto"
    elif minutes == 1:
        clock = f"{hour12} con 1 minuto"
    else:
        clock = f"{hour12} con {minutes} minutos"

    return f"{verb} {clock} {period}."
