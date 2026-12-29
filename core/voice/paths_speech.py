"""Rutas, nombres de archivo y fracciones, dichos de forma natural.

"config/settings.json" se lee entero ("config barra settings punto yeison");
una ruta larga se resume en lo último ("el archivo te te ese punto pai").
"""
import re

PATH = re.compile(
    r'"[A-Za-z]:[\\/][^"\n]*"'
    r"|(?<![\w\\/])(?:(?:[A-Za-z]:|~|\.{1,2})[\\/](?:[\w.-]+[\\/]?)*"
    r"|/?(?:[\w.-]+[\\/])+[\w.-]*)"
)
FRACTION = re.compile(r"(?<![\w/.,])(\d+)/(\d+)(?![\w/]|[.,]\d)")
DATE = re.compile(r"(?<![\w/])(\d{1,2})/(\d{1,2})/(\d{2,4})(?![\w/])")
# "1,200" (coma de millares, como en México): Piper decía "uno coma doscientos". "0,125" sí es un decimal.
THOUSANDS = re.compile(r"(?<![\d.,])[1-9]\d{0,2}(?:,\d{3})+(?!\d|,\d)")
PARTS_OF = {2: "medio", 3: "tercio", 4: "cuarto", 5: "quinto", 6: "sexto", 7: "séptimo", 8: "octavo", 9: "noveno", 10: "décimo"}
NAMED = re.compile(r"\b(?:archivo|carpeta|fichero|directorio)\s+$", re.IGNORECASE)
ARTICLE = re.compile(r"\b(?:el|la|un|una|del|al)\s+$", re.IGNORECASE)


def fraction(match) -> str:
    top, bottom = int(match.group(1)), int(match.group(2))

    if 0 < top < bottom and bottom in PARTS_OF:
        return f"{'un' if top == 1 else top} {PARTS_OF[bottom]}{'' if top == 1 else 's'}"

    return f"{top} sobre {bottom}"


# «2.026» es un año con punto de millar: se leía «dos punto cero veintiséis». Sin el punto suena igual si era una cantidad.
DOTTED_YEAR = re.compile(r"(?<![\d.,])(1|2)\.(?=(?:(?<=1\.)9\d\d|(?<=2\.)0\d\d)(?!\d|[.,]\d))")


def speak_numbers(text: str) -> str:
    """"3/4" es "3 cuartos", "04/12/2026" es "04 del 12 del 2026" (no son rutas) y "1,200" es "1200"."""
    text = THOUSANDS.sub(lambda m: m.group().replace(",", ""), text)
    text = DOTTED_YEAR.sub(r"\1", text)
    return FRACTION.sub(fraction, DATE.sub(r"\1 del \2 del \3", text))


def filename_pattern(extensions: dict):
    """Un nombre de archivo suelto ("launcher.py"), solo con las extensiones del diccionario."""
    if not extensions:
        return None

    endings = "|".join(re.escape(key) for key in sorted(extensions, key=len, reverse=True))
    return re.compile(rf"(?<![\w.@\\/-])[\w-]+(?:\.[\w-]+)*\.(?:{endings})(?![\w-]|\.\w)")


def speak_name(name: str, extensions: dict) -> str:
    parts = name.split(".")

    if len(parts) > 1:
        parts[-1] = extensions.get(parts[-1].lower(), parts[-1])

    return " punto ".join(parts).strip().replace("_", " ")


def speak_path(match, extensions: dict) -> str:
    raw = match.group().strip('"')
    # El punto final es el de la frase.
    body = raw.rstrip(".") or raw
    end = raw[len(body):]
    segments = [part for part in re.split(r"[\\/]", body) if part not in ("", ".", "..", "~")]

    if segments and re.fullmatch(r"[A-Za-z]:", segments[0]):
        segments = segments[1:] or segments

    if not segments:
        return end

    rooted = re.match(r"[A-Za-z]:|[\\/~.]", body) or body[-1] in "\\/"

    if len(segments) == 2 and not rooted:
        return " barra ".join(speak_name(part, extensions) for part in segments) + end

    last = segments[-1]
    is_file = bool(re.search(r"\.[A-Za-z][A-Za-z0-9]{0,7}$", last))
    name = speak_name(last, extensions)
    before = match.string[:match.start()]

    if NAMED.search(before):
        return name + end

    noun = "archivo" if is_file else "carpeta"

    if not ARTICLE.search(before):
        noun = f"{'el' if is_file else 'la'} {noun}"

    return f"{noun} {name}{end}"


def speak_paths(text: str, extensions: dict) -> str:
    text = PATH.sub(lambda match: speak_path(match, extensions), text)
    pattern = filename_pattern(extensions)
    return pattern.sub(lambda match: speak_name(match.group(), extensions), text) if pattern else text


def is_readable_code(code: str, extensions: dict) -> bool:
    """True si lo que va entre comillas invertidas es una ruta o un nombre de archivo."""
    pattern = filename_pattern(extensions)
    return bool(PATH.fullmatch(code) or pattern and pattern.fullmatch(code))
