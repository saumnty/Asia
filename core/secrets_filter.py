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

# Los espacios de «dos grupos de cifras» y de los conectores: además del espacio y el tabulador, el espacio duro
# (U+00A0), los de ancho fijo y el de ancho cero (U+2000-200B), U+2028, U+2060, U+FEFF, el estrecho (U+202F), el medio (U+205F) y el ideográfico (U+3000).
_ESP = "\\t\u00a0\u2000-\u200b\u2028\u202f\u205f\u2060\u3000\ufeff "

# En estos tipos el patrón pide contexto y solo se tapa el grupo «secreto», no la frase.
CODIGO, PIN, TARJETA = "código de verificación", "PIN/CVV/NIP", "número de tarjeta"
# Datos de una persona, no claves de un programa: la auditoría de repos del laboratorio no los busca.
PERSONALES = frozenset({CODIGO, PIN, TARJETA})
# 4 a 8 cifras, seguidas o en dos grupos («123 456», «123-456»), que no sean parte de algo más largo ni una cantidad
# («1234 veces», «2024 compliant», «1234 de 5000»).
_CIFRAS = (r"(?<![\w.,-])(?:G-)?(?P<secreto>\d{3}[ -]\d{3}|\d{4,8})(?![\w]|[.,-]\d)"
           r"(?![ \t]+(?:veces|l[ií]neas|lines|pasos|steps|compliant|de[ \t]+\d))")
# Cada tramo de espacios tiene un solo dueño: con varios «[ \t]*» seguidos el tiempo crecía al cubo.
_CONECTOR = r"(?:[ \t]*(?:es|is)\b)?['\"]?(?:[ \t]*[:=])?[ \t]*['\"]?(?:el[ \t]+)?"
# Lo que convierte «código» en un código de un solo uso (un «código postal» o «de error» no lo es).
_PROPOSITO = (r"(?:verificaci[oó]n|confirmaci[oó]n|seguridad|acceso|autenticaci[oó]n|activaci[oó]n|"
              r"un[ \t]+solo[ \t]+uso|verification|security|login|one[- ]time|2FA)")
# «de Google», «de WhatsApp»: hasta dos palabras detrás de la palabra del código.
_DE_QUIEN = r"(?:[ \t]+(?:de|del)(?:[ \t]+[^\W\d]\w*){1,2}?)?"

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
    ("token de Telegram", re.compile(r"(?<!\d)\d{6,12}:[A-Za-z0-9_\-]{35}(?![A-Za-z_\-])")),
    ("token de NVIDIA", re.compile(r"\bnvapi-[A-Za-z0-9_\-]{20,}")),
    # «tu código es 123456», «código de verificación de Google es 1234», «OTP 123456».
    (CODIGO, re.compile(
        r"(?i)(?:\b(?:tu|su|your)[ \t]+(?:c[oó]digo|code|clave|token)\b" + _DE_QUIEN +
        r"|\b(?:c[oó]digo|clave)[ \t]+(?:de[ \t]+)?" + _PROPOSITO + r"\b" + _DE_QUIEN +
        r"|\b" + _PROPOSITO + r"[ \t]+code\b|\bone[- ]time[ \t]+pass(?:word|code)\b|\bOTP\b)" + _CONECTOR + _CIFRAS)),
    # «Código: 123456», «code = 4821»: la palabra sola, pero con «:» o «=» (sin ellos, «código 1234» no dice nada).
    (CODIGO, re.compile(r"(?i)\b(?:c[oó]digo|code)\.?['\"]?[ \t]*[:=][ \t]*['\"]?" + _CIFRAS)),
    # «123456 es tu código de …», «482913 es el código de verificación», «G-123456 is your verification code».
    (CODIGO, re.compile(
        r"(?i)" + _CIFRAS + r"(?=[ \t]+(?:es|is)[ \t]+(?:(?:tu|su|your)[ \t]+(?:\w+[ \t]+){0,2}"
        r"(?:c[oó]digo|code|clave)\b|el[ \t]+(?:c[oó]digo|clave)[ \t]+de[ \t]+" + _PROPOSITO + r"\b))")),
    # «PIN: 1234», «mi NIP es 4821», «CVV 123». Desde 3 cifras: «pin 13» (un GPIO) no. «pin» en minúsculas solo
    # cuenta si es de alguien («mi pin»), de una tarjeta o va con «es»/«:»/«=»: en electrónica es una patilla.
    (PIN, re.compile(
        r"(?:\b(?:PIN|(?i:NIP|CVV2?|CVC2?))\b|(?i:\b(?:mi|tu|su|my|your)[ \t]+pin\b)"
        r"|(?i:\bpin\b)(?=['\"]?[ \t]*[:=]|[ \t]+(?:es|is)\b|[ \t]+de[ \t]+(?:la[ \t]+|mi[ \t]+)?tarjeta\b)"
        r"|(?i:\bc[oó]digo[ \t]+de[ \t]+seguridad[ \t]+de[ \t]+(?:la|mi|tu|su)[ \t]+tarjeta\b))"
        r"\)?['\"]?"
        # «de la tarjeta de débito»: con palabras en medio hace falta «es», «:» o «=» (así «CVV del lote 2024» no).
        r"(?:(?:[ \t]+(?:de|del)(?:[ \t]+[^\W\d]\w*){1,4}?)?(?:[ \t]+(?i:es|is)\b|[ \t]*[:=])(?:[ \t]*[:=])?"
        r"(?:[ \t]*(?i:el)\b)?)?"
        r"[ \t]*['\"]?(?<![\w.,-])(?P<secreto>\d{3,8})(?![\w]|[.,-]\d)(?![ \t]+(?:de[ \t]+\d|del\b))")),
    # Tarjetas: 13 a 19 cifras seguidas, o en los grupos habituales (con espacio, guion o punto); además pasan Luhn (_es_tarjeta).
    (TARJETA, re.compile(
        r"(?<![\w.-])(?:\d{4}([ .-])\d{4}\1\d{4}\1\d{4}(?:\1\d{3})?|\d{4}([ .-])\d{6}\2\d{4,5}|\d{13,19})"
        r"(?![\w]|[.-]\d)")),
    # Línea de un .env: NOMBRE_CON_KEY/TOKEN/SECRET/PASSWORD = valor.
    ("variable secreta (.env)", re.compile(
        r"(?m)^[ \t]*(?:export[ \t]+)?(?=[A-Za-z0-9_]*?(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|PWD))[A-Za-z0-9_]++"
        r"[ \t]*=[ \t]*(?!\[SECRETO REDACTADO)\S+")),
    ("contraseña", re.compile(
        r"(?i)\b(?:password|passwd|pwd|contrase[nñ]a|clave|secret|api[_-]?key|token)\b['\"]?[ \t]*[:=][ \t]*"
        r"['\"]?(?!\[SECRETO REDACTADO|REDACTED\b)[^\s'\"]{6,}")),   # REDACTED: lo que ya tapó gitleaks --redact
    # «mi contraseña es hunter2hunter2», «my password is …» (solo con estas palabras: «la clave es importante» no).
    ("contraseña", re.compile(
        r"(?i)\b(?:password|contrase[nñ]a)\b[ \t]+(?:es|is)[ \t]+['\"]?(?!\[SECRETO REDACTADO)[^\s'\"]{6,}")),
]


_DEFINE = re.compile(r"#[ \t]*define[ \t]+$")


def _con_espacios_duros(patron):
    """El mismo patrón, con el espacio y el tabulador ampliados a los espacios Unicode (U+00A0 y compañía)."""
    fuente = patron.pattern.replace("[ \\t]", f"[{_ESP}]").replace("[ -]", f"[{_ESP}-]").replace("[ .-]", f"[{_ESP}.-]")
    return re.compile(fuente, patron.flags)


PATTERNS = [(tipo, _con_espacios_duros(patron)) for tipo, patron in PATTERNS]


def env_secrets() -> list[tuple[str, str]]:
    """(valor, tipo) de cada variable secreta del entorno, la más larga primero: un valor dentro de otro
    no deja el resto a la vista."""
    valores = {}

    for nombre, valor in os.environ.items():
        valor = valor.strip()                                 # con espacios alrededor, el valor pelado se escapaba

        if not NOMBRE_SECRETO.search(nombre) or len(valor) < MINIMO_ENTORNO or RUTA_WINDOWS.match(valor) \
                or valor.startswith(("/", "\\")) or re.match(r"(?i)[a-z][a-z0-9+.-]*://", valor):
            continue                                          # rutas y URL: taparlas estropearía textos normales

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
        r"35(?:2[89]|[3-8])": (16, 17, 18, 19),    # JCB
        r"6(?:011|4[4-9]|5|2)": (16, 17, 18, 19),  # Discover, UnionPay
    }

    if len(set(cifras)) == 1 or not any(re.match(p, texto) and len(texto) in n for p, n in largos.items()):
        return False

    dobles = (sum(divmod(2 * c, 10)) for c in cifras[-2::-2])
    return (sum(cifras[-1::-2]) + sum(dobles)) % 10 == 0


def redact(text: str) -> tuple[str, list[str]]:
    """Texto con los secretos redactados y la lista de tipos encontrados."""
    found = []

    for value, kind in env_secrets():
        patron = re.compile(r"(?<![\w-])" + re.escape(value) + r"(?![\w-])")      # no dentro de otra palabra o número

        if patron.search(text):
            found.append(kind)
            text = patron.sub(lambda _, kind=kind: REDACTED.format(kind=kind), text)

    for kind, pattern in PATTERNS:
        def replace(match, kind=kind):
            entero = match.group()

            if kind == TARJETA and not _es_tarjeta(entero):
                return entero

            # «#define PIN 1234» es una constante de código (una patilla), no el PIN de nadie.
            if kind == PIN and _DEFINE.search(match.string, max(0, match.start() - 64), match.start()):
                return entero

            found.append(kind)

            if "secreto" not in match.re.groupindex:
                return REDACTED.format(kind=kind)

            inicio, fin = (i - match.start() for i in match.span("secreto"))
            return entero[:inicio] + REDACTED.format(kind=kind) + entero[fin:]

        text = pattern.sub(replace, text)

    return text, found


PROFUNDIDAD = 20
INTACTOS = frozenset({"role", "images", "id", "tool_call_id", "type"})      # no son texto del usuario (images: base64)


def _tapar(valor, found: list, nivel: int = 0):
    """Los textos de un valor (cadena, lista, diccionario) con los secretos redactados; lo que no es texto, igual.
    Más hondo que PROFUNDIDAD no se envía tal cual: se tapa entero."""
    if isinstance(valor, str):
        valor, tipos = redact(valor)
        found += tipos
        return valor

    if isinstance(valor, (list, tuple, dict)) and nivel >= PROFUNDIDAD:
        found.append("estructura demasiado honda")
        return REDACTED.format(kind="estructura demasiado honda")

    if isinstance(valor, (list, tuple)):
        return [_tapar(v, found, nivel + 1) for v in valor]

    if isinstance(valor, dict):
        return {k: v if k in INTACTOS else _tapar(v, found, nivel + 1) for k, v in valor.items()}

    return valor


def redact_messages(messages: list) -> tuple[list, list[str]]:
    """Cada mensaje sin secretos en todo lo que lleva: el contenido (texto o partes), `name`, `tool_calls`…
    Solo `role` queda como estaba."""
    result, found = [], []

    for message in messages:
        limpio = {k: v if k in INTACTOS else _tapar("" if k == "content" and v is None else v, found)
                  for k, v in message.items()}
        limpio.setdefault("content", "")
        result.append(limpio)

    return result, found


def safe_error(error) -> str:
    """Texto de un error sin secretos (p. ej. la clave de Gemini)."""
    return redact(str(error))[0]


def describe(found: list[str]) -> str:
    counts = {}

    for kind in found:
        counts[kind] = counts.get(kind, 0) + 1

    return ", ".join(f"{kind} ×{n}" if n > 1 else kind for kind, n in counts.items())
