"""Respuestas a una pregunta de permiso, escritas o dichas.

Una sola respuesta para todo: "sí" / "no" (decisión abierta 3, opción b), con las
frases de 1.0 como sinónimos ("confirmar cambio", "confirmar ejecución",
"confirmar envío"). El alcance va en la misma frase:

    sí                          una vez
    sí en esta sesión           este objetivo, hasta cerrar la sesión
    sí a todo                   esta herramienta y acción, cualquier objetivo, en la sesión
    sí a todo en core/          dentro de esa carpeta, en la sesión
    sí, siempre                 se guarda (solo por texto y niveles leer/escribir/ejecutar)

Cualquier otra cosa no es una respuesta: el motor la cuenta como "no".
"""
import re
from dataclasses import dataclass

from core.actions.models import command_text
from core.confirm import confirmation

BS = chr(92)
UNA_VEZ, SESION, CARPETA, SIEMPRE = "una vez", "sesion", "carpeta", "siempre"

SYNONYMS = {"confirmar cambio", "confirmar ejecucion", "confirmar envio", "confirmo", "adelante", "hazlo"}
YES_WORDS = r"(?:si|s|dale|ok|vale|claro|confirmo|adelante)"
SESSION = re.compile(rf"^{YES_WORDS}\s+(?:en|por|durante)\s+(?:esta|la)\s+sesion$")
ALL = re.compile(rf"^{YES_WORDS}\s+a\s+todo(?:\s+(?:en|por|durante)\s+(?:esta|la)\s+sesion)?$")
ALWAYS = re.compile(rf"^{YES_WORDS}\s+(?:para\s+)?siempre$")
FOLDER = re.compile(r"^\s*(?:s[ií]|s|dale|ok|vale|claro)[\s,]+a\s+todo\s+en\s+(?:la\s+carpeta\s+)?(?P<carpeta>\S+?)[\s!]*$",
                    re.IGNORECASE)


@dataclass(frozen=True)
class Answer:
    si: bool
    alcance: str = UNA_VEZ
    todo: bool = False          # "sí a todo": cualquier objetivo de esa herramienta y acción
    carpeta: str | None = None  # "sí a todo en core/"


def folder_text(text: str) -> str:
    """La carpeta dicha, con barras normales, sin la barra ni el punto final de la frase ("core/." → "core")."""
    text = text.replace(BS, "/")
    if text.endswith(".") and set(text) != {"."}:
        text = text.rstrip(".")
    stripped = text.rstrip("/")
    return stripped or text


def _parse(text) -> Answer | None:
    """Answer con sí o no y su alcance; None si el mensaje no responde a la pregunta."""
    words = " ".join(re.findall(r"\w+", command_text(text or "")))

    folder = FOLDER.match(text or "")
    if folder:
        return Answer(True, CARPETA, todo=True, carpeta=folder_text(folder.group("carpeta")))

    if ALWAYS.match(words):
        return Answer(True, SIEMPRE)

    if ALL.match(words):
        return Answer(True, SESION, todo=True)

    if SESSION.match(words):
        return Answer(True, SESION)

    answer = confirmation(text, yes=SYNONYMS)
    return None if answer is None else Answer(answer)


def parse_answer(text) -> Answer | None:
    """Como _parse, pero un "¿sí?" es una duda, no un sí."""
    answer = _parse(text)
    if answer is not None and answer.si and "?" in (text or ""):
        return None
    return answer
