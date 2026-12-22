"""Guardia de bucles de /m (2.x, flag asia_2_x): corta si el agente repite la misma herramienta con lo mismo o
alterna entre dos acciones (A, B, A, B). Mira la herramienta y una huella de sus argumentos, nunca el contenido."""
import hashlib

REPETIDAS = 2           # la misma acción dos veces seguidas en una herramienta = bucle
VENTANA = 4             # A, B, A, B


def huella(*partes) -> str:
    h = hashlib.sha256()

    for p in partes:
        h.update(str(p).encode("utf-8", "replace") + b"\x00")

    return h.hexdigest()[:16]


class GuardiaBucles:
    def __init__(self, repetidas=REPETIDAS):
        self.repetidas = max(2, int(repetidas))
        self.historial = {}                     # herramienta -> [huella, ...]

    def registrar(self, herramienta, *argumentos) -> str:
        """Anota la acción; devuelve el motivo si ya es un bucle, o '' si sigue bien."""
        h = self.historial.setdefault(str(herramienta), [])
        h.append(huella(*argumentos))

        if len(h) >= self.repetidas and len(set(h[-self.repetidas:])) == 1:
            return f"bucle: repite {herramienta} con lo mismo"

        if len(h) >= VENTANA:
            a, b, c, d = h[-VENTANA:]

            if a == c and b == d and a != b:
                return f"bucle: alterna entre dos acciones de {herramienta}"

        return ""
