"""La fecha y la hora locales: dichas sin el modelo ("qué hora es", "qué día es hoy") y para su prompt.

Se escribe con palabras ("Son las 2 con 35 minutos de la tarde.") y no "14:35": Piper lee mal los
dos puntos. now() es el reloj del equipo; las pruebas lo cambian.
"""
from datetime import datetime


def now() -> datetime:
    return datetime.now()


DAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
          "octubre", "noviembre", "diciembre")
# Zonas de Windows con un nombre claro; las demás se dicen como desfase ("UTC-03:00").
ZONES = {
    "Central Standard Time (Mexico)": "Ciudad de México",
    "Mountain Standard Time (Mexico)": "Mazatlán",
    "Pacific Standard Time (Mexico)": "Tijuana",
    "Eastern Standard Time (Mexico)": "Cancún",
}


def windows_zone() -> str:
    """El nombre interno de la zona de Windows; "" si no se puede leer."""
    try:
        import winreg

        path = r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation"

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            return str(winreg.QueryValueEx(key, "TimeZoneKeyName")[0]).split("\0")[0]
    except (ImportError, OSError):
        return ""


def zone_name(moment: datetime) -> str:
    known = ZONES.get(windows_zone())

    if known:
        return known

    offset = moment.astimezone().strftime("%z")
    return f"UTC{offset[:3]}:{offset[3:5]}"


def spoken_date(moment: datetime | None = None) -> str:
    """"Hoy es viernes 25 de diciembre de 2026."."""
    moment = moment or now()
    return f"Hoy es {DAYS[moment.weekday()]} {moment.day} de {MONTHS[moment.month - 1]} de {moment.year}."


def prompt_date(with_zone: bool = True) -> str:
    """Lo que el chat le dice al modelo en cada turno: sin esto inventaba la fecha."""
    moment = now()
    zone = f" (hora de {zone_name(moment)})" if with_zone else ""
    # El modelo llamaba «Año Nuevo» al último día del año.
    new_year = "El 31 de diciembre es Nochevieja (fin de año); Año Nuevo es el 1 de enero.\n" \
        if moment.month in (12, 1) else ""
    return (
        f"{spoken_date(moment)[:-1]}, {moment:%H:%M}{zone}.\n{new_year}"
        "Para fecha u hora usa SOLO ese dato; nunca digas que no tienes acceso al reloj; tu conocimiento "
        "puede ser viejo, pero la fecha de arriba es la real."
    )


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
