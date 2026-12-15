"""Secretos en lo que sale hacia un proveedor externo (fase G, paso 4).

Se revisa todo envío externo, aunque esté autorizado: claves de API,
tokens, contraseñas de un .env, llaves privadas, códigos de
verificación, PIN/CVV/NIP y números de tarjeta. Según
external_secret_policy se redactan (por defecto) o se bloquea el envío.
El valor de las variables de entorno con nombre de secreto se busca además
tal cual (la clave de Gemini entre ellas): no debe aparecer en un prompt,
en un mensaje de error ni en la bitácora.
"""
import os
import re

REDACTED = "[SECRETO REDACTADO: {kind}]"

# En estos tipos el patrón pide contexto y solo se tapa el grupo «secreto», no la frase.
CODIGO, PIN, TARJETA = "código de verificación", "PIN/CVV/NIP", "número de tarjeta"
# Datos de una persona, no claves de un programa: la auditoría de repos del laboratorio no los busca.
PERSONALES = frozenset({CODIGO, PIN, TARJETA})
# 4 a 8 cifras, seguidas o en dos grupos («123 456», «123-456»), que no sean parte de algo más largo.
_CIFRAS = r"(?<![\w.,-])(?:G-)?(?P<secreto>\d{3}[ -]\d{3}|\d{4,8})(?![\w]|[.,-]\d)"
_CONECTOR = r"[ \t]*(?:(?:es|is)\b)?[ \t]*[:=]?[ \t]*"
# Lo que convierte «código» en un código de un solo uso (un «código postal» o «de error» no lo es).
_PROPOSITO = (r"(?:verificaci[oó]n|confirmaci[oó]n|seguridad|acceso|autenticaci[oó]n|activaci[oó]n|"
              r"un[ \t]+solo[ \t]+uso|verification|security|login|one[- ]time)")

# Variables de entorno cuyo valor nunca debe salir en un prompt ni en un error: las que lleven esto en el nombre.
NOMBRE_SECRETO = re.compile(r"(?i)KEY|TOKEN|SECRET|PASSWORD")
CLAVES_GEMINI = ("GEMINI_API_KEY", "GOOGLE_API_KEY")
# Un valor corto («1», «true», «4096») o la ruta de un archivo de claves no son el secreto, y taparlos
# estropearía cualquier texto que los contenga.
MINIMO_ENTORNO = 8
RUTA_WINDOWS = re.compile(r"[A-Za-z]:[\\/]")

PATTERNS = [
    ("llave privada", re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL)),
    ("clave de Google/Gemini", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("clave de Anthropic", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("clave de OpenAI", re.compile(r"sk-(?:proj-)?[A-Za-z0-9_\-]{20,}")),
    ("token de GitHub", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}|\bgithub_pat_[A-Za-z0-9_]{22,}")),
    ("clave de AWS", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("token de Slack", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    ("token Bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{20,}")),
    ("token de Telegram", re.compile(r"(?<!\d)\d{6,12}:[A-Za-z0-9_\-]{35}(?![A-Za-z0-9_\-])")),
    ("token de NVIDIA", re.compile(r"\bnvapi-[A-Za-z0-9_\-]{20,}")),
    # «tu código es 123456», «código de verificación: 1234», «OTP 123456».
    (CODIGO, re.compile(
        r"(?i)(?:\b(?:tu|su|your)[ \t]+(?:c[oó]digo|code|clave)\b"
        r"|\b(?:c[oó]digo|clave)[ \t]+(?:de[ \t]+)?" + _PROPOSITO + r"\b"
        r"|\b" + _PROPOSITO + r"[ \t]+code\b|\bOTP\b)" + _CONECTOR + _CIFRAS)),
    # «123456 es tu código de …», «G-123456 is your verification code».
    (CODIGO, re.compile(
        r"(?i)" + _CIFRAS + r"(?=[ \t]+(?:es|is)[ \t]+(?:tu|su|your)[ \t]+(?:\w+[ \t]+){0,2}"
        r"(?:c[oó]digo|code|clave)\b)")),
    # «PIN: 1234», «mi NIP es 4821», «CVV 123». Desde 3 cifras: «pin 13» (un GPIO) no.
    (PIN, re.compile(
        r"(?i)\b(?:PIN|NIP|CVV2?|CVC2?)\b(?:[ \t]+(?:de|del)(?:[ \t]+(?:la|el|mi|tu|su))?[ \t]+\w+)?"
        + _CONECTOR + r"(?<![\w.,-])(?P<secreto>\d{3,8})(?![\w]|[.,-]\d)")),
    # Tarjetas: 13 a 19 cifras seguidas, o en los grupos habituales; además pasan Luhn (_es_tarjeta).
    (TARJETA, re.compile(
        r"(?<![\w.-])(?:\d{4}([ -])\d{4}\1\d{4}\1\d{4}(?:\1\d{3})?|\d{4}([ -])\d{6}\2\d{4,5}|\d{13,19})"
        r"(?![\w]|[.-]\d)")),
    # Línea de un .env: NOMBRE_CON_KEY/TOKEN/SECRET/PASSWORD = valor.
    ("variable secreta (.env)", re.compile(
        r"(?m)^[ \t]*(?:export[ \t]+)?[A-Za-z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|PWD)[A-Za-z0-9_]*"
        r"[ \t]*=[ \t]*\S+")),
    ("contraseña", re.compile(
        r"(?i)\b(?:password|passwd|pwd|contrase[nñ]a|clave|secret|api[_-]?key|token)\b[ \t]*[:=][ \t]*"
        r"['\"]?[^\s'\"]{6,}")),
]


def env_secrets() -> list[tuple[str, str]]:
    """(valor, tipo) de cada variable secreta del entorno, la más larga primero: un valor dentro de otro
    no deja el resto a la vista."""
    valores = {}

    for nombre, valor in os.environ.items():
        if not NOMBRE_SECRETO.search(nombre) or len(valor) < MINIMO_ENTORNO or RUTA_WINDOWS.match(valor):
            continue

        tipo = "clave de Gemini del entorno" if nombre.upper() in CLAVES_GEMINI else "variable de entorno secreta"
        valores.setdefault(valor, tipo)

    return sorted(valores.items(), key=lambda par: -len(par[0]))


def _es_tarjeta(numero: str) -> bool:
    """Luhn, y además un principio y un largo de tarjeta: así un ID o una marca de tiempo no cuentan."""
    cifras = [int(c) for c in numero if c.isdigit()]
    texto = "".join(map(str, cifras))
    largos = {
        r"4": (13, 16, 19),                        # Visa
        r"5[1-5]|2[2-7]": (16,),                   # Mastercard
        r"3[47]": (15,),                           # American Express
        r"3[068]": (14,),                          # Diners
        r"35|6": (16, 17, 18, 19),                 # JCB, Discover, UnionPay
    }

    if len(set(cifras)) == 1 or not any(re.match(p, texto) and len(texto) in n for p, n in largos.items()):
        return False

    dobles = (sum(divmod(2 * c, 10)) for c in cifras[-2::-2])
    return (sum(cifras[-1::-2]) + sum(dobles)) % 10 == 0


def redact(text: str) -> tuple[str, list[str]]:
    """Texto con los secretos redactados y la lista de tipos encontrados."""
    found = []

    for value, kind in env_secrets():
        if value in text:
            found.append(kind)
            text = text.replace(value, REDACTED.format(kind=kind))

    for kind, pattern in PATTERNS:
        def replace(match, kind=kind):
            entero = match.group()

            if kind == TARJETA and not _es_tarjeta(entero):
                return entero

            found.append(kind)

            if "secreto" not in match.re.groupindex:
                return REDACTED.format(kind=kind)

            inicio, fin = (i - match.start() for i in match.span("secreto"))
            return entero[:inicio] + REDACTED.format(kind=kind) + entero[fin:]

        text = pattern.sub(replace, text)

    return text, found


def redact_messages(messages: list) -> tuple[list, list[str]]:
    result, found = [], []

    for message in messages:
        content, kinds = redact(message.get("content") or "")
        result.append({**message, "content": content})
        found += kinds

    return result, found


def safe_error(error) -> str:
    """Texto de un error sin secretos (p. ej. la clave de Gemini)."""
    return redact(str(error))[0]


def describe(found: list[str]) -> str:
    counts = {}

    for kind in found:
        counts[kind] = counts.get(kind, 0) + 1

    return ", ".join(f"{kind} ×{n}" if n > 1 else kind for kind, n in counts.items())
