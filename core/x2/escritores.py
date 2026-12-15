"""Escritores de formatos (2.x, flag asia_2_x): texto, Markdown, YAML, JSON, CSV, un DXF mínimo y, si están instalados
openpyxl y python-docx, XLSX y DOCX (sin ellos dicen qué falta; no se instala nada solo). Sin comando todavía.

- **Nunca sobrescriben a ciegas.** Un archivo que ya existe solo se reemplaza con el sha256 de lo que hay ahora *y* tu
  confirmación, cada vez (ni «en esta sesión» ni «siempre»). Si cambia mientras contestas, no se toca.
- Un archivo nuevo se crea en exclusiva: si aparece entretanto, no se pisa.
- Todo pasa por el motor de permisos (protegidos, rutas de red, reglas). Sin enlaces.
- Texto y Markdown admiten otra codificación (CODIFICACIONES); si algo no cabe en ella no se escribe: nunca se cambia
  una letra por «?». YAML, JSON y DXF van siempre igual.
- El contenido es dato: en Markdown por bloques, el HTML, las barras de las tablas y las vallas de código no se
  interpretan. En CSV, una celda que una hoja de cálculo leería como fórmula sale con un apóstrofo delante.
- DXF: solo líneas, círculos y textos, en ASCII (R12). Probado contra su propia gramática; **sin abrir en un CAD**.
"""
import csv
import io
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path

import yaml

from core import flag_2x
from core.atomic_write import write_bytes_atomic
from core.permissions import Request
from core.x2 import comun

MAX_BYTES = 1024 * 1024
MAX_ENTIDADES = 5000
MAX_TEXTO_DXF = 250
SOBRESCRIBIR = "x2-sobrescribir"                 # el motor la trata como «solo una vez»
EXTENSIONES = {"texto": (".txt", ".md"), "markdown": (".md", ".markdown"), "yaml": (".yaml", ".yml"),
               "json": (".json",), "csv": (".csv",), "dxf": (".dxf",), "xlsx": (".xlsx",), "docx": (".docx",)}
CON_CODIFICACION = ("texto", "markdown")
CODIFICACIONES = ("utf-8", "utf-8-sig", "utf-16", "cp1252", "latin-1")
FORMULA = ("=", "+", "-", "@", "\t", "\r")
# Nombres de dispositivo de Windows: con o sin extensión pueden ir al dispositivo y no a un archivo.
RESERVADOS = frozenset({"CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)),
                        *(f"LPT{n}" for n in range(1, 10))})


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


def _linea_md(valor) -> str:
    """Una sola línea de texto corriente: sin saltos, controles, HTML, enlaces ni imágenes (una imagen remota
    «llamaría a casa» al abrir la vista previa)."""
    texto = " ".join(str("" if valor is None else valor).split())
    texto = "".join(c for c in texto if c.isprintable()).replace("&", "&amp;").replace("<", "&lt;")
    return texto.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


def _bloque_md(bloque) -> str:
    tipo, *v = bloque if isinstance(bloque, (list, tuple)) and bloque else (None,)

    if tipo == "titulo" and len(v) == 2 and v[0] in range(1, 7):
        return "#" * v[0] + " " + _linea_md(v[1])

    if tipo == "parrafo" and len(v) == 1:
        texto = _linea_md(v[0])
        return "\\" + texto if texto.startswith(("#", ">", "-", "+", "*", "=", "`", "~", "|")) else texto

    if tipo == "lista" and len(v) == 1 and isinstance(v[0], (list, tuple)):
        return "\n".join(f"- {_linea_md(x)}" for x in v[0])

    if tipo == "tabla" and len(v) == 1 and isinstance(v[0], (list, tuple)) and v[0] \
            and all(isinstance(f, (list, tuple)) and len(f) == len(v[0][0]) > 0 for f in v[0]):
        filas = ["| " + " | ".join(_linea_md(c).replace("|", "\\|") for c in f) + " |" for f in v[0]]
        return "\n".join([filas[0], "|" + " --- |" * len(v[0][0]), *filas[1:]])

    if tipo == "codigo" and len(v) == 2 and isinstance(v[1], str) and str(v[0]).replace("+", "").isalnum() | (v[0] == ""):
        valla = "```"

        while valla in v[1]:                    # la valla siempre más larga que cualquiera de dentro
            valla += "`"

        return f"{valla}{v[0]}\n{v[1].rstrip(chr(10))}\n{valla}"

    raise ErrorEscritor("Bloque no válido: titulo (1 a 6), parrafo, lista, tabla (filas del mismo ancho) o codigo.")


def a_markdown(contenido) -> bytes:
    """Un texto ya en Markdown, o una lista de bloques: ("titulo", nivel, texto), ("parrafo", texto),
    ("lista", [...]), ("tabla", [cabecera, fila...]) y ("codigo", lenguaje, texto)."""
    if isinstance(contenido, str):
        return a_texto(contenido)

    if not isinstance(contenido, (list, tuple)):
        raise ErrorEscritor("El Markdown es un texto o una lista de bloques.")

    return a_texto("\n\n".join(_bloque_md(b) for b in contenido) + "\n")


def a_yaml(dato) -> bytes:
    """Solo tipos sencillos (safe_dump): nada de etiquetas que construyan objetos al leerlo."""
    try:
        texto = yaml.safe_dump(dato, allow_unicode=True, sort_keys=False, default_flow_style=False)
    except (yaml.YAMLError, TypeError, ValueError, RecursionError) as error:
        raise ErrorEscritor(f"Eso no se puede escribir como YAML ({type(error).__name__}).") from None

    return texto.encode("utf-8")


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


MAX_FILAS = 5000
MAX_COLUMNAS = 100
FALTA = "Para {formato} hace falta instalar {paquete} (pip install {paquete}); no lo instalo por mi cuenta."


def _libreria(nombre, paquete, formato):
    try:
        return __import__(nombre)
    except ImportError:
        raise ErrorEscritor(FALTA.format(formato=formato, paquete=paquete)) from None


def a_xlsx(filas) -> bytes:
    """Una hoja (openpyxl, si está instalado): lista de filas. Las celdas que una hoja leería como fórmula salen como
    texto (apóstrofo delante, igual que en CSV); sin macros, vínculos ni imágenes."""
    if not isinstance(filas, (list, tuple)) or not all(isinstance(f, (list, tuple)) for f in filas):
        raise ErrorEscritor("El XLSX es una lista de filas, y cada fila una lista.")

    if len(filas) > MAX_FILAS or any(len(f) > MAX_COLUMNAS for f in filas):
        raise ErrorEscritor(f"El XLSX admite hasta {MAX_FILAS} filas y {MAX_COLUMNAS} columnas.")

    openpyxl = _libreria("openpyxl", "openpyxl", "XLSX")
    libro = openpyxl.Workbook()
    hoja = libro.active

    for fila in filas:
        hoja.append([_celda_xlsx(v) for v in fila])

    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def _celda_xlsx(valor):
    if valor is None or isinstance(valor, bool):
        return valor

    if isinstance(valor, (int, float)):
        return valor if math.isfinite(valor) else None

    texto = "".join(c for c in str(valor) if c.isprintable() or c in "\n\t")[:32000]
    return "'" + texto if texto.startswith(FORMULA) else texto


def a_docx(contenido) -> bytes:
    """Los mismos bloques que el Markdown (titulo, parrafo, lista, tabla, codigo), con python-docx si está instalado.
    Sin imágenes, enlaces ni campos: todo es texto."""
    if not isinstance(contenido, (list, tuple)):
        raise ErrorEscritor("El DOCX es una lista de bloques.")

    for bloque in contenido:
        _bloque_md(bloque)                                    # valida con las mismas reglas que Markdown

    _libreria("docx", "python-docx", "DOCX")
    from docx import Document

    documento = Document()
    limpio = lambda x: "".join(c for c in str("" if x is None else x) if c.isprintable() or c in "\n\t")

    for tipo, *v in contenido:
        if tipo == "titulo":
            documento.add_heading(limpio(v[1]), level=v[0])
        elif tipo == "parrafo":
            documento.add_paragraph(limpio(v[0]))
        elif tipo == "lista":
            for x in v[0]:
                documento.add_paragraph(limpio(x), style="List Bullet")
        elif tipo == "tabla":
            tabla = documento.add_table(rows=len(v[0]), cols=len(v[0][0]))

            for i, fila in enumerate(v[0]):
                for j, celda in enumerate(fila):
                    tabla.cell(i, j).text = limpio(celda)
        elif tipo == "codigo":
            parrafo = documento.add_paragraph()
            parrafo.add_run(limpio(v[1])).font.name = "Consolas"

    salida = io.BytesIO()
    documento.save(salida)
    return salida.getvalue()


ESCRITORES = {"texto": a_texto, "markdown": a_markdown, "yaml": a_yaml, "json": a_json, "csv": a_csv, "dxf": a_dxf,
              "xlsx": a_xlsx, "docx": a_docx}


def _codificar(datos: bytes, formato: str, codificacion: str) -> bytes:
    nombre = str(codificacion).strip().lower()

    if nombre == "utf-8":
        return datos

    if formato not in CON_CODIFICACION or nombre not in CODIFICACIONES:
        raise ErrorEscritor(f"Para {formato} no puedo usar esa codificación. Solo texto y Markdown admiten: "
                            + ", ".join(CODIFICACIONES) + ".")

    try:
        return datos.decode("utf-8").encode(nombre)
    except UnicodeEncodeError as error:
        raise ErrorEscritor(f"Hay un carácter que no existe en {nombre} (posición {error.start}): no lo escribo.") from None


def escribir(settings, engine, ruta, formato: str, contenido, ask=None, sha256_previo: str | None = None,
             codificacion: str = "utf-8") -> Resultado:
    if not flag_2x.activo(settings):
        return Resultado(False, comun.FLAG_APAGADO)

    if formato not in ESCRITORES:
        return Resultado(False, "Formatos: " + ", ".join(ESCRITORES) + ".")

    ruta = Path(ruta)

    if ruta.suffix.lower() not in EXTENSIONES[formato]:
        return Resultado(False, f"Para {formato} la extensión es {' o '.join(EXTENSIONES[formato])}.")

    try:
        datos = _codificar(ESCRITORES[formato](contenido), formato, codificacion)

        if len(datos) > MAX_BYTES:
            return Resultado(False, "Pasa de 1 MB: no lo escribo.")

        if ruta.name.split(".")[0].strip().upper() in RESERVADOS:
            return Resultado(False, f"{ruta.name} es un nombre reservado de Windows: no lo escribo.")

        if ruta.is_symlink():
            return Resultado(False, "No escribo a través de un enlace.")

        nuevo = not os.path.lexists(ruta)
        nueva_huella = comun.sha256(datos)

        if nuevo:
            real = os.path.normcase(os.path.realpath(ruta))
            permiso = engine.authorize(Request("archivo", "crear", str(ruta), existe=False, sha256=nueva_huella), ask)

            if not permiso.permitido:
                return Resultado(False, permiso.mensaje or "No tengo permiso para crearlo.")

            with open(ruta, "xb") as f:                   # en exclusiva: nunca pisa lo que apareciera entretanto
                # La carpeta pudo cambiarse por una unión mientras preguntaba: se mira dónde quedó de verdad.
                movido = os.path.normcase(os.path.realpath(ruta)) != real

                if not movido:
                    f.write(datos)

            if movido:
                os.remove(ruta)
                return Resultado(False, "La carpeta cambió mientras preguntaba: no lo escribo.")

            return Resultado(True, f"Creé {ruta.name}.", ruta, nueva_huella)

        # Los permisos van antes de abrirlo: ni el contenido ni su huella de un archivo protegido salen de aquí.
        vetado = engine.veto(Request("archivo", "escribir", str(ruta)))

        if vetado is not None:
            return Resultado(False, vetado.motivo)

        lectura = engine.authorize(Request("archivo", "leer", str(ruta)), ask)

        if not lectura.permitido:
            return Resultado(False, lectura.mensaje or "No tengo permiso para leerlo, así que no lo toco.")

        if not ruta.is_file():
            return Resultado(False, "Eso no es un archivo.")

        actual = comun.sha256(ruta.read_bytes())

        if (sha256_previo or "").lower() != actual:
            return Resultado(False, f"{ruta.name} ya existe y no lo sobrescribo sin el sha256 de lo que hay ahora "
                                    f"({actual[:12]}…).", sha256=actual)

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
