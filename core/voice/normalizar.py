"""2.x (asia_2_x): porcentajes, grados, unidades, horas, dinero, ordinales y siglas sin vocales, dichos con palabras.

Solo cambia lo que oye Piper. Los números se quedan en cifras (Piper los lee bien). "km/h", "3/4", "24/7" y las
siglas del diccionario ya los resuelven config/pronunciacion.json y core/voice/paths_speech.py, que mandan.
"$" sin país se lee como pesos.
"""
import re

NUMERO = r"\d+(?:[.,]\d+)*"
# Sin esto, una racha larga de cifras se reintentaba desde cada una (10 000 dígitos: 18 s).
INICIO = r"(?<![\d])(?<!\d[.,])"

# unidad -> (una, varias). Distinguen mayúsculas: "m" son metros y "MB", megas.
UNIDADES = {
    "km": ("kilómetro", "kilómetros"), "m": ("metro", "metros"), "cm": ("centímetro", "centímetros"),
    "mm": ("milímetro", "milímetros"), "kg": ("kilo", "kilos"), "g": ("gramo", "gramos"),
    "mg": ("miligramo", "miligramos"), "ml": ("mililitro", "mililitros"), "L": ("litro", "litros"),
    "h": ("hora", "horas"), "min": ("minuto", "minutos"), "s": ("segundo", "segundos"),
    "ms": ("milisegundo", "milisegundos"), "KB": ("kilobyte", "kilobytes"), "MB": ("mega", "megas"),
    "TB": ("tera", "teras"), "Hz": ("hercio", "hercios"), "kHz": ("kilohercio", "kilohercios"),
    "MHz": ("megahercio", "megahercios"), "GHz": ("gigahercio", "gigahercios"), "V": ("voltio", "voltios"),
    "W": ("vatio", "vatios"),
}
UNIDAD = re.compile(rf"(?<![\w.,])({NUMERO})\s?({'|'.join(sorted(UNIDADES, key=len, reverse=True))})(?![\w/°])")
GRADOS = re.compile(rf"{INICIO}({NUMERO})\s?(?:°|º(?=\s?[CF]\b))(?:\s?([CF])\b)?")
PORCIENTO = re.compile(rf"{INICIO}({NUMERO})\s?%")
DOLARES = re.compile(rf"(?:US\$|USD\s?)\s?({NUMERO})|(?<![\w.,])({NUMERO})\s?USD\b")
PESOS = re.compile(rf"(?:(?<!\w)(?:MXN?)?\$\s?({NUMERO})(?:\s?MXN\b)?)|(?<![\w.,])({NUMERO})\s?MXN\b")
HORA = re.compile(r"(?<![\w:.,])([01]?\d|2[0-3]):([0-5]\d)(?![\w:]|[.,]\d)")
# "Juan 3:16" es capítulo y versículo. Un versículo no empieza por cero: "Juan 3:05" sigue siendo una hora.
LIBROS = ("Génesis|Éxodo|Levítico|Números|Deuteronomio|Josué|Jueces|Rut|Samuel|Reyes|Crónicas|Esdras|Nehemías|Ester|"
          "Job|Salmos?|Proverbios|Eclesiastés|Cantares|Isaías|Jeremías|Lamentaciones|Ezequiel|Daniel|Oseas|Joel|Amós|"
          "Abdías|Jonás|Miqueas|Nahúm|Habacuc|Sofonías|Hageo|Zacarías|Malaquías|Mateo|Marcos|Lucas|Juan|Hechos|"
          "Romanos|Corintios|Gálatas|Efesios|Filipenses|Colosenses|Tesalonicenses|Timoteo|Tito|Filemón|Hebreos|"
          "Santiago|Pedro|Judas|Apocalipsis")
CITA = re.compile(rf"\b({LIBROS}) (\d{{1,3}}):([1-9]\d{{0,2}})(?:[-–](\d{{1,3}}))?(?![\w:]|[.,]\d)")
ORDINAL = re.compile(r"(?<![\w.,])(10|[1-9])(?:\.?([ºª])(?![CF]\b)|(er)(?!\w))")
# "º" también se teclea por "°": es de grados si el texto lo dice (temperatura, ángulo, bajo cero, negativo).
GRADO_DESPUES = re.compile(r"\s(?:bajo cero|sobre cero|de (?:temperatura|inclinación|ángulo|giro|latitud|longitud))\b")
GRADO_ANTES = re.compile(r"(?:(?<![\w])[-−]|\b(?:temperatura|ángulo|inclinación|gira|girar|giro|rota|rotar|inclina|hace|"
                         r"estamos a|está a|están a)(?:\s+(?:de|a|en|unos))?\s+)$", re.IGNORECASE)
CON_MASCULINA = re.compile(rf"{INICIO}({NUMERO})º(?![CF]\b)")
ORDINALES = ("primero", "segundo", "tercero", "cuarto", "quinto", "sexto", "séptimo", "octavo", "noveno", "décimo")
# Los romanos ("XV") no son siglas.
SIGLA = re.compile(r"(?<![\w.\/-])(?![IVX]+(?![\w]))[BCDFGHJKLMNPQRSTVWXZ]{2,5}(?![\w\/-]|\.\w)")
LETRAS = dict(zip("BCDFGHJKLMNPQRSTVWXZ", (
    "be", "ce", "de", "efe", "ge", "hache", "jota", "ka", "ele", "eme", "ene", "pe", "cu", "erre", "ese", "te", "uve",
    "doble uve", "equis", "zeta")))


def _con(numero: str, formas: tuple) -> str:
    return f"{numero} {formas[0] if numero == '1' else formas[1]}"


def _grados(match) -> str:
    escala = {"C": " centígrados", "F": " fahrenheit", None: ""}[match.group(2)]
    return _con(match.group(1), ("grado", "grados")) + escala


def _hora(match) -> str:
    horas, minutos = int(match.group(1)), int(match.group(2))
    return f"{horas} y {minutos}" if minutos else f"{horas} en punto"


def _ordinal(match) -> str:
    palabra = ORDINALES[int(match.group(1)) - 1]

    if match.group(3):                                  # "1er", "3er"
        return palabra[:-1] if palabra in ("primero", "tercero") else palabra

    return palabra[:-1] + "a" if match.group(2) == "ª" else palabra


def _de_grados(match) -> str:
    texto = match.string
    antes = texto[max(0, match.start() - 30):match.start()]

    if GRADO_DESPUES.match(texto, match.end()) or GRADO_ANTES.search(antes):
        return _con(match.group(1), ("grado", "grados"))

    return match.group()


def _cita(match) -> str:
    libro, capitulo, desde, hasta = match.groups()
    return f"{libro} {capitulo}, {desde}" + (f" al {hasta}" if hasta else "")


def porcentajes(text: str) -> str:
    """Solo «50%» → «50 por ciento». Se aplica a lo que aún no se ha separado en frases: si «50» y «%»
    caen en frases distintas, el «%» suelto se leía con una pausa tras el 50."""
    return PORCIENTO.sub(r"\1 por ciento", text)


def medidas(text: str) -> str:
    """Antes de mirar rutas y abreviaturas."""
    text = GRADOS.sub(_grados, text)
    text = CON_MASCULINA.sub(_de_grados, text)
    text = ORDINAL.sub(_ordinal, text)
    text = PORCIENTO.sub(r"\1 por ciento", text)
    text = DOLARES.sub(lambda m: _con(m.group(1) or m.group(2), ("dólar", "dólares")), text)
    text = PESOS.sub(lambda m: _con(m.group(1) or m.group(2), ("peso", "pesos")), text)
    text = CITA.sub(_cita, text)
    text = HORA.sub(_hora, text)
    return UNIDAD.sub(lambda m: _con(m.group(1), UNIDADES[m.group(2)]), text)


def siglas(text: str) -> str:
    """Después del diccionario: lo que quede en mayúsculas y sin vocales se deletrea ("PDF")."""
    return SIGLA.sub(lambda m: " ".join(LETRAS[letra] for letra in m.group()), text)
