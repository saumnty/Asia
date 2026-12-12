"""Ninguna instrucción interna de Asia sale en una respuesta.

Los recordatorios que van pegados al mensaje («Responde en 1 a 3 frases… se va a leer en voz alta») el modelo
los tomaba a veces por texto del usuario y los devolvía. Se quitan de la respuesta, también a trozos: lo que
pueda ser el principio de una instrucción se retiene hasta saber si lo es. Solo se quitan las frases exactas
(con o sin paréntesis, con otros espacios o mayúsculas), no paráfrasis.
"""
import re

EMPTIED = "No tengo una respuesta para eso."


def core_of(instruction: str) -> str:
    """La frase sin los paréntesis ni los espacios de alrededor, en una línea."""
    text = " ".join((instruction or "").split())
    return text[1:-1].strip() if text.startswith("(") and text.endswith(")") else text


class Filtro:
    """on_chunk: a dónde va el texto ya limpio. feed(trozo) y, al final, flush()."""

    def __init__(self, instructions, on_chunk):
        cores = sorted({c for c in map(core_of, instructions) if len(c) >= 12}, key=len, reverse=True)
        self.on_chunk = on_chunk
        self.pattern = re.compile("|".join(
            r"(?<!\w)\(?" + r"\s+".join(map(re.escape, c.rstrip(".").split())) + r"(?!\w)(?:\.(?!\.))?\)?" for c in cores
        ), re.IGNORECASE) if cores else None
        self.starts = [form.lower() for c in cores for form in (c, "(" + c)]
        self.longest = max(map(len, self.starts), default=0) + 20
        self.buffer = ""

    def held_from(self) -> int:
        """Desde dónde el final del búfer puede ser una instrucción a medias (o completa sin su cierre)."""
        first = max(len(self.buffer) - self.longest, 0)

        for i in range(first, len(self.buffer)):
            if i and self.buffer[i - 1].isalnum() and self.buffer[i].isalnum():
                continue

            tail = re.sub(r"\s+", " ", self.buffer[i:]).lower()

            if not tail.isspace() and any(start.startswith(tail) or tail == start + ")" for start in self.starts):
                return i

        return len(self.buffer)

    def emit(self, text):
        if text:
            self.on_chunk(text)

    def feed(self, chunk: str):
        self.buffer += chunk or ""

        if self.pattern is None:
            self.emit(self.buffer)
            self.buffer = ""
            return

        cut = self.held_from()
        head = self.buffer[:cut]
        tail = self.buffer[cut:]
        self.buffer = tail
        self.emit(self.pattern.sub("", head))

    def flush(self):
        rest, self.buffer = self.buffer, ""
        self.emit(self.pattern.sub("", rest) if self.pattern else rest)


def limpia(text: str, instructions) -> str:
    """text sin las instrucciones; si no quedaba nada más, EMPTIED."""
    parts = []
    filtro = Filtro(instructions, parts.append)
    filtro.feed(text)
    filtro.flush()
    cleaned = "".join(parts)

    if cleaned == text:
        return text

    return cleaned if cleaned.strip() else EMPTIED
