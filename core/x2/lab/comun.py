"""Piezas comunes de los lectores estáticos: resultado, entropía, cadenas e indicadores."""
import math
import re
from dataclasses import dataclass, field

ALTA, MEDIA, BAJA, INFO = "alta", "media", "baja", "info"
ORDEN = {ALTA: 0, MEDIA: 1, BAJA: 2, INFO: 3}
MAX_CADENAS = 400            # cadenas guardadas por archivo
MIN_CADENA = 6
MAX_ESCANEO = 64 * 1024 * 1024   # bytes que se recorren buscando cadenas


@dataclass
class Hallazgo:
    nivel: str
    texto: str


@dataclass
class Analisis:
    tipo: str                                   # pe | apk | firmware | elf
    ruta: str
    tamano: int = 0
    sha256: str = ""
    datos: dict = field(default_factory=dict)   # cifras y tablas que pone el código
    hallazgos: list = field(default_factory=list)
    no_visto: list = field(default_factory=list)    # lo que NO se pudo ver
    errores: list = field(default_factory=list)

    def hallazgo(self, nivel, texto):
        self.hallazgos.append(Hallazgo(nivel, texto))

    def ordenados(self):
        return sorted(self.hallazgos, key=lambda h: ORDEN.get(h.nivel, 9))


def entropia(datos) -> float:
    """Entropía de Shannon en bits por byte (0 a 8)."""
    if not datos:
        return 0.0
    cuentas = [0] * 256
    for b in datos:
        cuentas[b] += 1
    total = len(datos)
    return -sum(c / total * math.log2(c / total) for c in cuentas if c) + 0.0


ASCII = re.compile(rb"[\x20-\x7e]{%d,}" % MIN_CADENA)
UTF16 = re.compile(rb"(?:[\x20-\x7e]\x00){%d,}" % MIN_CADENA)
URL = re.compile(r"\b(?:https?|ftp)://[^\s\"'<>\\]{4,200}", re.I)
IPV4 = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
CORREO = re.compile(r"\b[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63})+\b")
REGISTRO = re.compile(r"\b(?:HKEY_[A-Z_]+|HKLM|HKCU)\\[\w\\ .{}-]{3,150}", re.I)
RUTA_WIN = re.compile(r"\b[A-Za-z]:\\[\w\\ .$-]{3,150}")


def cadenas(datos, maximo=MAX_CADENAS):
    """Cadenas ASCII y UTF-16LE legibles (hasta `maximo`), en orden de aparición, y si se cortó la lista."""
    datos = bytes(datos[:MAX_ESCANEO])
    halladas = [(m.start(), m.group().decode("ascii")) for m in ASCII.finditer(datos)]
    halladas += [(m.start(), m.group().decode("utf-16le", "ignore")) for m in UTF16.finditer(datos)]
    halladas.sort()
    cortado = len(halladas) > maximo
    return [t for _, t in halladas[:maximo]], len(halladas), cortado


def indicadores(textos) -> dict:
    """URL, IPv4, correos, claves del registro y rutas que aparecen en las cadenas (sin repetir, con tope)."""
    salida = {"url": [], "ip": [], "correo": [], "registro": [], "ruta": []}
    patrones = (("url", URL), ("ip", IPV4), ("correo", CORREO), ("registro", REGISTRO), ("ruta", RUTA_WIN))
    for texto in textos:
        for clave, patron in patrones:
            for m in patron.finditer(texto):
                valor = m.group()[:200]
                if valor not in salida[clave] and len(salida[clave]) < 40:
                    salida[clave].append(valor)
    # Direcciones sin interés (versiones tipo 1.0.0.0, máscaras y bucle local) fuera.
    salida["ip"] = [i for i in salida["ip"] if not i.startswith(("0.", "127.", "255.")) and i.count(".") == 3
                    and not i.endswith(".0.0")]
    return salida
