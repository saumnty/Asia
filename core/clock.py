"""La fecha y la hora locales: dichas sin el modelo ("qué hora es", "qué día es hoy") y para su prompt.

Se escribe con palabras ("Son las 2 con 35 minutos de la tarde.") y no "14:35": Piper lee mal los
dos puntos. now() es el reloj del equipo; las pruebas lo cambian.
"""
import re
import unicodedata
from datetime import date, datetime

from core import plataforma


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
    return plataforma.zona_horaria()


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


# «cuántos días faltan para el 3 de mayo», «cuánto falta para Navidad»: la resta la hace el código (el modelo no
# sabía y ofrecía buscarlo en internet). Con otra cosa («para mi cumpleaños») no contesta: sigue su camino.
UNTIL = re.compile(
    r"(?:(?:hola|oye)\s+asia\s+)?(?:y\s+)?(?:(?:sabes|dime|me\s+dices)\s+)?"
    r"(?:cuantos\s+dias\s+(?:faltan|quedan|hay)|cuanto\s+(?:tiempo\s+)?(?:falta|queda))\s+(?:para|hasta)\s+"
    r"(?:que\s+(?:sea|llegue)\s+)?(?P<target>.+?)"
)
HOLIDAYS = {"navidad": (25, 12), "nochebuena": (24, 12), "nochevieja": (31, 12), "fin de ano": (31, 12),
            "ano nuevo": (1, 1)}


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _next_date(day: int, month: int, today: date):
    """La próxima vez que toca ese día y mes (hoy cuenta); None si no existe (31 de febrero)."""
    for year in range(today.year, today.year + 9):          # 29 de febrero: el próximo bisiesto
        try:
            found = date(year, month, day)
        except ValueError:
            continue

        if found >= today:
            return found

    return None


def days_until(text: str, today: date | None = None) -> str | None:
    """La respuesta a «cuántos días faltan para <fecha>», o None si no es eso o la fecha no se reconoce."""
    plain = " ".join(re.sub(r"[¿?¡!,;:.]", " ", _plain(text)).split())
    match = UNTIL.fullmatch(plain)

    if not match:
        return None

    today = today or now().date()
    target = re.sub(r"^(?:el|la)\s+(?:dia\s+(?:de\s+)?)?", "", match.group("target"))
    months = [_plain(m) for m in MONTHS]
    year, name = None, target

    if found := re.fullmatch(rf"(\d{{1,2}}) de ({'|'.join(months)})(?: (?:de|del) (\d{{4}}))?", target):
        day, month, year = int(found[1]), months.index(found[2]) + 1, found[3]
        name = f"el {day} de {MONTHS[month - 1]}" + (f" de {year}" if year else "")
    elif found := re.fullmatch(r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}))?", target):
        day, month, year = int(found[1]), int(found[2]), found[3]

        if not 1 <= month <= 12:
            return None

        name = f"el {day} de {MONTHS[month - 1]}" + (f" de {year}" if year else "")
    elif target in HOLIDAYS:
        day, month = HOLIDAYS[target]
        name = {"ano nuevo": "Año Nuevo", "fin de ano": "fin de año"}.get(target, target.capitalize())
    elif target in [_plain(d) for d in DAYS]:
        weekday = [_plain(d) for d in DAYS].index(target)
        when = date.fromordinal(today.toordinal() + (weekday - today.weekday()) % 7)
        day, month, year, name = when.day, when.month, when.year, f"el {DAYS[weekday]}"
    else:
        return None

    try:
        when = date(int(year), month, day) if year else _next_date(day, month, today)
    except ValueError:
        when = None

    if when is None:
        return f"Esa fecha no existe: {name}."

    left = (when - today).days
    full = f"{DAYS[when.weekday()]} {when.day} de {MONTHS[when.month - 1]} de {when.year}"

    if left == 0:
        return f"Es hoy: {full}."

    if left < 0:
        return f"Esa fecha ya pasó, hace {-left} {'día' if left == -1 else 'días'} ({full})."

    return f"{'Falta 1 día' if left == 1 else f'Faltan {left} días'} para {name} ({full})."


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
