"""Escritores de formatos (2.x, flag asia_2_x): texto, JSON, CSV y un DXF mínimo. Sin comando todavía.

- **Nunca sobrescriben a ciegas.** Un archivo que ya existe solo se reemplaza con el sha256 de lo que hay ahora *y* tu
  confirmación, cada vez (ni «en esta sesión» ni «siempre»). Si cambia mientras contestas, no se toca.
- Un archivo nuevo se crea en exclusiva: si aparece entretanto, no se pisa.
- Todo pasa por el motor de permisos (protegidos, rutas de red, reglas). Sin enlaces.
- El contenido es dato: en CSV, una celda que una hoja de cálculo leería como fórmula sale con un apóstrofo delante.
- DXF: solo líneas, círculos y textos, en ASCII (R12). Probado contra su propia gramática; **sin abrir en un CAD**.
"""
import csv
import io
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path

from core import flag_2x
from core.atomic_write import write_bytes_atomic
from core.permissions import Request
from core.x2 import comun

MAX_BYTES = 1024 * 1024
MAX_ENTIDADES = 5000
MAX_TEXTO_DXF = 250
SOBRESCRIBIR = "x2-sobrescribir"                 # el motor la trata como «solo una vez»
EXTENSIONES = {"texto": (".txt", ".md"), "json": (".json",), "csv": (".csv",), "dxf": (".dxf",)}
FORMULA = ("=", "+", "-", "@", "\t", "\r")


class ErrorEscritor(ValueError):
    pass


@dataclass
class Resultado:
    ok: bool
    mensaje: str
    ruta: Path | None = None
    sha256: str = ""


def a_texto(contenido) -> bytes:
    if not isinstance(contenido, str) or "\x00" in contenido:
        raise ErrorEscritor("El texto tiene que ser texto, sin bytes nulos.")

    return contenido.encode("utf-8")


def a_json(dato) -> bytes:
    try:
        texto = json.dumps(dato, ensure_ascii=False, indent=2, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as error:
        raise ErrorEscritor(f"Eso no se puede escribir como JSON ({type(error).__name__}).") from None

    return (texto + "\n").encode("utf-8")


def _celda(valor) -> str:
    if valor is None:
        return ""

    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return str(valor)

    texto = str(valor)
    return "'" + texto if texto.startswith(FORMULA) else texto


def a_csv(filas) -> bytes:
    if not isinstance(filas, (list, tuple)) or not all(isinstance(f, (list, tuple)) for f in filas):
        raise ErrorEscritor("El CSV es una lista de filas, y cada fila una lista.")

    salida = io.StringIO()
    csv.writer(salida, lineterminator="\r\n").writerows([[_celda(v) for v in fila] for fila in filas])
    return salida.getvalue().encode("utf-8-sig")          # con BOM: Excel lee bien los acentos


def _numero(valor) -> str:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor) or abs(valor) > 1e12:
        raise ErrorEscritor("Las coordenadas y medidas del DXF son números finitos.")

    return format(float(valor), ".6f")


def _texto_dxf(valor) -> str:
    texto = " ".join(str(valor or "").split())
    texto = "".join(c for c in texto if c.isprintable())[:MAX_TEXTO_DXF]
    return "".join(c if ord(c) < 128 else f"\\U+{ord(c):04X}" for c in texto if ord(c) <= 0xFFFF)


def a_dxf(entidades) -> bytes:
    """entidades: ("linea", x1, y1, x2, y2), ("circulo", x, y, radio) o ("texto", x, y, alto, texto)."""
    if not isinstance(entidades, (list, tuple)) or len(entidades) > MAX_ENTIDADES:
        raise ErrorEscritor(f"El DXF es una lista de como mucho {MAX_ENTIDADES} entidades.")

    pares = [(0, "SECTION"), (2, "ENTITIES")]

    for e in entidades:
        tipo, *v = e if isinstance(e, (list, tuple)) and e else (None,)

        if tipo == "linea" and len(v) == 4:
            pares += [(0, "LINE"), (8, "0"), (10, _numero(v[0])), (20, _numero(v[1])), (11, _numero(v[2])),
                      (21, _numero(v[3]))]
        elif tipo == "circulo" and len(v) == 3 and isinstance(v[2], (int, float)) and v[2] > 0:
            pares += [(0, "CIRCLE"), (8, "0"), (10, _numero(v[0])), (20, _numero(v[1])), (40, _numero(v[2]))]
        elif tipo == "texto" and len(v) == 4 and isinstance(v[2], (int, float)) and v[2] > 0:
            pares += [(0, "TEXT"), (8, "0"), (10, _numero(v[0])), (20, _numero(v[1])), (40, _numero(v[2])),
                      (1, _texto_dxf(v[3]))]
        else:
            raise ErrorEscritor("Entidad no válida: solo linea, circulo (radio > 0) y texto (alto > 0).")

    pares += [(0, "ENDSEC"), (0, "EOF")]
    return "".join(f"{codigo}\n{valor}\n" for codigo, valor in pares).encode("ascii")


ESCRITORES = {"texto": a_texto, "json": a_json, "csv": a_csv, "dxf": a_dxf}


def escribir(settings, engine, ruta, formato: str, contenido, ask=None, sha256_previo: str | None = None) -> Resultado:
    if not flag_2x.activo(settings):
        return Resultado(False, comun.FLAG_APAGADO)

    if formato not in ESCRITORES:
        return Resultado(False, "Formatos: " + ", ".join(ESCRITORES) + ".")

    ruta = Path(ruta)

    if ruta.suffix.lower() not in EXTENSIONES[formato]:
        return Resultado(False, f"Para {formato} la extensión es {' o '.join(EXTENSIONES[formato])}.")

    try:
        datos = ESCRITORES[formato](contenido)

        if len(datos) > MAX_BYTES:
            return Resultado(False, "Pasa de 1 MB: no lo escribo.")

        if ruta.is_symlink():
            return Resultado(False, "No escribo a través de un enlace.")

        nuevo = not os.path.lexists(ruta)
        nueva_huella = comun.sha256(datos)

        if nuevo:
            permiso = engine.authorize(Request("archivo", "crear", str(ruta), existe=False, sha256=nueva_huella), ask)

            if not permiso.permitido:
                return Resultado(False, permiso.mensaje or "No tengo permiso para crearlo.")

            with open(ruta, "xb") as f:                   # en exclusiva: nunca pisa lo que apareciera entretanto
                f.write(datos)

            return Resultado(True, f"Creé {ruta.name}.", ruta, nueva_huella)

        if not ruta.is_file():
            return Resultado(False, "Eso no es un archivo.")

        actual = comun.sha256(ruta.read_bytes())

        if (sha256_previo or "").lower() != actual:
            return Resultado(False, f"{ruta.name} ya existe y no lo sobrescribo sin el sha256 de lo que hay ahora "
                                    f"({actual[:12]}…).", sha256=actual)

        vetado = engine.veto(Request("archivo", "escribir", str(ruta)))

        if vetado is not None:
            return Resultado(False, vetado.motivo)

        permiso = engine.authorize(Request(SOBRESCRIBIR, "escribir", str(ruta), sha256=nueva_huella,
                                           detalle=f"reemplaza {actual[:12]}… por {nueva_huella[:12]}… "
                                                   f"({len(datos)} bytes)"), ask)

        if not permiso.permitido:
            return Resultado(False, permiso.mensaje or "No lo sobrescribo sin tu sí.")

        if ruta.is_symlink() or comun.sha256(ruta.read_bytes()) != actual:
            return Resultado(False, f"{ruta.name} cambió mientras preguntaba: no lo toco.")

        write_bytes_atomic(ruta, datos)
        return Resultado(True, f"Sobrescribí {ruta.name}.", ruta, nueva_huella)
    except ErrorEscritor as error:
        return Resultado(False, str(error))
    except OSError as error:
        return Resultado(False, f"No pude escribir ({type(error).__name__}).")
