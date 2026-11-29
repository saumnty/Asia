"""Lectores de documentos de Asia 2.x: una función, `leer_documento(ruta)`, que nunca lanza.

Formatos: txt/md/rst, csv/tsv, json, html, docx, xlsx, pptx, odt/ods/odp, epub y pdf.
Todo con la biblioteca estándar, salvo el PDF, que se lee con pypdf (o PyMuPDF) si está instalado
(si no, el aviso dice "no disponible"). Nada se llama a la red.

Defensas:
- Límite de tamaño del archivo (1 MB; 10 MB solo para docx, xlsx, pptx y pdf) y del texto extraído.
- Zip bombs: tope de entradas, de tamaño descomprimido total y por entrada.
- XML: se rechaza cualquier DOCTYPE/ENTITY (no se resuelven entidades) y, si defusedxml
  está instalado, se usa además para parsear.
- El tipo se detecta por contenido (firma %PDF, zip con sus partes) además de la extensión.

Lo que no se pueda leer vuelve como Documento con texto vacío y un aviso.
"""
import csv
import importlib.util
import io
import json
import os
import posixpath
import re
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

FLAG = "asia_2_0"
MAX_BYTES = 1024 * 1024               # tamaño máximo del archivo (igual que la biblioteca)
MAX_BYTES_DOCUMENTO = 10 * 1024 * 1024   # solo docx, xlsx, pptx y pdf (suelen pesar más)
TIPOS_DOCUMENTO = {"docx", "xlsx", "pptx", "pdf"}
MAX_CHARS = 1_000_000                 # texto extraído máximo
MAX_ZIP_ENTRADAS = 2000
MAX_ZIP_TOTAL = 64 * 1024 * 1024      # descomprimido, suma
MAX_ZIP_ENTRADA = 16 * 1024 * 1024    # descomprimido, una parte
MAX_PDF_PAGINAS = 500                 # páginas de PDF que se extraen
PDF_SEGUNDOS = 30                     # límite de lectura de un PDF; pasado, se mata el proceso que lo lee
PDF_MEMORIA_MB = 512                  # y su tope de memoria (Windows)
LECTOR_PDF = Path(__file__).with_name("pdf_lector.py")
MAX_SOMBRA_ESPACIOS = 1000            # espacios que puede pedir un text:c de ODF
MAX_CELDA = 32767                     # caracteres por celda (el límite de Excel)
MAX_FILAS = 20000                     # filas de tabla leídas por hoja/archivo

EXTENSIONES = {
    ".txt": "txt", ".md": "md", ".rst": "rst", ".csv": "csv", ".tsv": "tsv", ".json": "json",
    ".html": "html", ".htm": "html", ".docx": "docx", ".xlsx": "xlsx", ".pptx": "pptx",
    ".odt": "odt", ".ods": "ods", ".odp": "odp", ".pdf": "pdf", ".epub": "epub",
}
TIPOS_ZIP = {"docx", "xlsx", "pptx", "odt", "ods", "odp", "epub"}
TIPOS_TEXTO = {"txt", "md", "rst", "csv", "tsv", "json", "html"}


@dataclass
class Documento:
    texto: str = ""
    titulo: str = ""
    tipo: str = ""
    paginas: int = 0                                  # páginas, hojas, diapositivas o capítulos
    avisos: list = field(default_factory=list)
    secciones: list = field(default_factory=list)     # [(ubicación, texto)]; ubicación "" = texto plano

    @property
    def ok(self) -> bool:
        return bool(self.texto.strip())


class _Inseguro(Exception):
    pass


# ---------------------------------------------------------------- tipo por contenido

def detectar_tipo(ruta, muestra: bytes | None = None) -> str:
    """El tipo por contenido; si no lo delata, por extensión; "" si es binario desconocido."""
    ruta = Path(ruta)
    ext = EXTENSIONES.get(ruta.suffix.lower(), "")

    if muestra is None:
        try:
            with open(ruta, "rb") as f:
                muestra = f.read(8192)
        except OSError:
            return ext

    if muestra.startswith(b"%PDF"):
        return "pdf"

    if muestra.startswith(b"PK\x03\x04"):
        return _tipo_zip(ruta) or (ext if ext in TIPOS_ZIP else "")

    if b"\0" in muestra:
        return ""

    cabeza = muestra[:512].lstrip(b"\xef\xbb\xbf \t\r\n").lower()

    if cabeza.startswith((b"<!doctype html", b"<html")):
        return "html"

    if ext:
        return "txt" if ext in TIPOS_ZIP or ext == "pdf" else ext      # una extensión de zip sin zip es texto

    return "txt"


def _tipo_zip(ruta: Path) -> str:
    try:
        with zipfile.ZipFile(ruta) as z:
            nombres = set(z.namelist())

            if "mimetype" in nombres and len(nombres) < MAX_ZIP_ENTRADAS:
                with z.open("mimetype") as f:                  # solo los primeros bytes: sin descomprimir la entrada entera
                    mime = f.read(100).decode("ascii", "ignore").strip()
                tipos = {"application/vnd.oasis.opendocument.text": "odt",
                         "application/vnd.oasis.opendocument.spreadsheet": "ods",
                         "application/vnd.oasis.opendocument.presentation": "odp",
                         "application/epub+zip": "epub"}

                if mime in tipos:
                    return tipos[mime]

            if "word/document.xml" in nombres:
                return "docx"
            if "xl/workbook.xml" in nombres:
                return "xlsx"
            if any(n.startswith("ppt/slides/slide") for n in nombres):
                return "pptx"
            if "META-INF/container.xml" in nombres:
                return "epub"
    except (zipfile.BadZipFile, OSError, RuntimeError, ValueError):
        return ""

    return ""


# ---------------------------------------------------------------- utilidades

def _decodificar(datos: bytes) -> str:
    for codificacion in ("utf-8-sig", "utf-16") if datos[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig",):
        try:
            return datos.decode(codificacion)
        except UnicodeDecodeError:
            pass

    return datos.decode("cp1252", errors="replace")


def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _xml(datos: bytes):
    """Parsea XML sin resolver entidades. DOCTYPE o ENTITY → _Inseguro."""
    plano = datos.replace(b"\x00", b"").upper()

    if b"<!DOCTYPE" in plano or b"<!ENTITY" in plano:
        raise _Inseguro("el XML trae DOCTYPE o ENTITY")

    try:
        if importlib.util.find_spec("defusedxml"):
            from defusedxml import ElementTree as seguro
            return seguro.fromstring(datos, forbid_dtd=True, forbid_entities=True, forbid_external=True)

        return ElementTree.fromstring(datos)
    except _Inseguro:
        raise
    except Exception as error:                          # incluye las excepciones de defusedxml
        if type(error).__module__.startswith("defusedxml"):
            raise _Inseguro("XML peligroso") from error

        raise


def _abrir_zip(ruta: Path) -> zipfile.ZipFile:
    z = zipfile.ZipFile(ruta)
    infos = z.infolist()

    if len(infos) > MAX_ZIP_ENTRADAS:
        z.close()
        raise _Inseguro(f"el zip tiene demasiadas entradas ({len(infos)})")

    if sum(i.file_size for i in infos) > MAX_ZIP_TOTAL or any(i.file_size > MAX_ZIP_ENTRADA for i in infos):
        z.close()
        raise _Inseguro("el zip se descomprime a demasiado tamaño")

    return z


def _parte(z: zipfile.ZipFile, nombre: str) -> bytes:
    """Lee una parte con tope real (no confía en el tamaño declarado)."""
    with z.open(nombre) as f:
        datos = f.read(MAX_ZIP_ENTRADA + 1)

    if len(datos) > MAX_ZIP_ENTRADA:
        raise _Inseguro(f"{nombre} se descomprime a demasiado tamaño")

    return datos


def _textos(elemento, nombres: set) -> str:
    """El texto de los elementos con esos nombres locales, pegado en orden."""
    return "".join(e.text or "" for e in elemento.iter() if _local(e.tag) in nombres)


# ---------------------------------------------------------------- lectores de texto

class _Html(HTMLParser):
    BLOQUES = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table", "ul", "ol"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes, self.titulo, self.salta, self.en_titulo = [], "", 0, False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.salta += 1
        if tag == "title":
            self.en_titulo = True
        if tag in self.BLOQUES:
            self.partes.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.salta = max(0, self.salta - 1)
        if tag == "title":
            self.en_titulo = False
        if tag in self.BLOQUES:
            self.partes.append("\n")

    def handle_data(self, data):
        if self.en_titulo:
            self.titulo += data
        elif not self.salta:
            self.partes.append(data)


def _html_a_texto(texto: str):
    parser = _Html()
    parser.feed(texto)
    parser.close()
    limpio = re.sub(r"[ \t\r\f\v]+", " ", "".join(parser.partes))
    limpio = re.sub(r"\n\s*\n+", "\n\n", limpio).strip()
    return limpio, parser.titulo.strip()


def _leer_texto(datos, tipo, doc):
    texto = _decodificar(datos)

    if tipo == "html":
        texto, doc.titulo = _html_a_texto(texto)
    elif tipo in ("csv", "tsv"):
        texto = _tabla_csv(texto, "\t" if tipo == "tsv" else None, doc)
    elif tipo == "json":
        try:
            texto = json.dumps(json.loads(texto), ensure_ascii=False, indent=2)
        except ValueError as error:
            doc.avisos.append(f"JSON inválido ({error}); se leyó como texto")
    elif tipo == "md":
        encabezado = re.search(r"^#\s+(.+)$", texto, re.M)
        doc.titulo = encabezado.group(1).strip() if encabezado else ""

    doc.secciones = [("", texto)]


def _tabla_csv(texto, delimitador, doc):
    if delimitador is None:
        try:
            delimitador = csv.Sniffer().sniff(texto[:4096], delimiters=",;\t|").delimiter
        except csv.Error:
            delimitador = ","

    filas = []

    try:
        for i, fila in enumerate(csv.reader(io.StringIO(texto), delimiter=delimitador)):
            if i >= MAX_FILAS:
                doc.avisos.append(f"tabla recortada a {MAX_FILAS} filas")
                break

            filas.append(" | ".join(c.strip() for c in fila))
    except csv.Error as error:
        doc.avisos.append(f"CSV con errores ({error})")

    return "\n".join(filas)


# ---------------------------------------------------------------- Office Open XML

def _leer_docx(z, doc):
    raiz = _xml(_parte(z, "word/document.xml"))
    secciones, actual, parrafos = [], "documento", []

    for p in raiz.iter():
        if _local(p.tag) != "p":
            continue

        texto = _texto_completo_ooxml(p)

        if not texto.strip():
            continue

        estilo = next((e.get(k) for e in p.iter() if _local(e.tag) == "pStyle" for k in e.attrib), "") or ""

        if re.match(r"(?i)(heading|t[ií]tulo|title)", estilo):
            if parrafos:
                secciones.append((actual, "\n".join(parrafos)))
                parrafos = []

            actual = texto.strip()[:80]

            if not doc.titulo:
                doc.titulo = texto.strip()[:120]

        parrafos.append(texto)

    if parrafos:
        secciones.append((actual, "\n".join(parrafos)))

    doc.secciones = secciones
    doc.paginas = len(secciones)
    doc.titulo = doc.titulo or _titulo_core(z)


def _texto_completo_ooxml(p) -> str:
    partes = []

    for e in p.iter():
        nombre = _local(e.tag)

        if nombre == "t" and e.text:
            partes.append(e.text)
        elif nombre == "tab":
            partes.append("\t")
        elif nombre in ("br", "cr"):
            partes.append("\n")

    return "".join(partes)


def _titulo_core(z) -> str:
    try:
        raiz = _xml(_parte(z, "docProps/core.xml"))
        return next((e.text or "" for e in raiz.iter() if _local(e.tag) == "title"), "").strip()
    except (KeyError, _Inseguro, ElementTree.ParseError):
        return ""


def _hojas_xlsx(z):
    """[(nombre, ruta de la parte)] en el orden del libro."""
    libro = _xml(_parte(z, "xl/workbook.xml"))
    relaciones = {}

    try:
        for r in _xml(_parte(z, "xl/_rels/workbook.xml.rels")):
            relaciones[r.get("Id")] = r.get("Target", "")
    except KeyError:
        pass

    hojas = []

    for s in libro.iter():
        if _local(s.tag) != "sheet":
            continue

        rid = next((v for k, v in s.attrib.items() if _local(k) == "id"), None)
        destino = relaciones.get(rid, "")
        ruta = destino.lstrip("/") if destino.startswith("/") else posixpath.normpath(posixpath.join("xl", destino))
        hojas.append((s.get("name", f"hoja {len(hojas) + 1}"), ruta))

    return hojas


def _leer_xlsx(z, doc):
    compartidas = []

    try:
        for si in _xml(_parte(z, "xl/sharedStrings.xml")):
            compartidas.append(_textos(si, {"t"})[:MAX_CELDA])
    except KeyError:
        pass

    filas_total = 0
    chars_total = 0

    for nombre, parte in _hojas_xlsx(z):
        try:
            raiz = _xml(_parte(z, parte))
        except KeyError:
            doc.avisos.append(f"falta la hoja {nombre}")
            continue

        filas = []

        for fila in raiz.iter():
            if _local(fila.tag) != "row":
                continue

            if filas_total >= MAX_FILAS:
                doc.avisos.append(f"tabla recortada a {MAX_FILAS} filas")
                break

            if chars_total >= MAX_CHARS:
                doc.avisos.append(f"tabla recortada a {MAX_CHARS} caracteres")
                break

            celdas = []

            for c in fila:
                if _local(c.tag) != "c":
                    continue

                valor = next((v.text or "" for v in c if _local(v.tag) == "v"), "")
                tipo = c.get("t")

                if tipo == "s" and valor.isdigit() and int(valor) < len(compartidas):
                    valor = compartidas[int(valor)]
                elif tipo == "inlineStr":
                    valor = _textos(c, {"t"})

                celdas.append(valor[:MAX_CELDA])

            if any(celdas):
                filas.append(" | ".join(celdas))
                chars_total += len(filas[-1]) + 1
                filas_total += 1

        doc.secciones.append((f"hoja {nombre}", "\n".join(filas)))

    doc.paginas = len(doc.secciones)
    doc.titulo = _titulo_core(z)


def _leer_pptx(z, doc):
    diapositivas = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                          key=lambda n: int(re.search(r"(\d+)\.xml", n).group(1)))

    for numero, parte in enumerate(diapositivas, 1):
        raiz = _xml(_parte(z, parte))
        parrafos = []

        for p in raiz.iter():
            if _local(p.tag) == "p":
                texto = "".join(t.text or "" for t in p.iter() if _local(t.tag) == "t")

                if texto.strip():
                    parrafos.append(texto)

        if parrafos:
            doc.secciones.append((f"diapositiva {numero}", "\n".join(parrafos)))

    doc.paginas = len(diapositivas)
    doc.titulo = _titulo_core(z)


# ---------------------------------------------------------------- OpenDocument y EPUB

def _texto_odf(elemento) -> str:
    """Texto de un elemento ODF (p, h, span...) con espacios, tabs y saltos."""
    partes = [elemento.text or ""]

    for hijo in elemento:
        nombre = _local(hijo.tag)

        if nombre == "s":
            try:
                n = int(hijo.get("{urn:oasis:names:tc:opendocument:xmlns:text:1.0}c", "1") or 1)
            except ValueError:
                n = 1

            partes.append(" " * max(0, min(n, MAX_SOMBRA_ESPACIOS)))
        elif nombre == "tab":
            partes.append("\t")
        elif nombre == "line-break":
            partes.append("\n")
        else:
            partes.append(_texto_odf(hijo))

        partes.append(hijo.tail or "")

    return "".join(partes)


def _parrafos_odf(elemento) -> list:
    """Los p/h de más arriba (sin duplicar los anidados)."""
    salida = []

    for hijo in elemento:
        nombre = _local(hijo.tag)

        if nombre in ("p", "h"):
            texto = _texto_odf(hijo)

            if texto.strip():
                salida.append(texto)
        else:
            salida.extend(_parrafos_odf(hijo))

    return salida


def _leer_odf(z, tipo, doc):
    raiz = _xml(_parte(z, "content.xml"))
    cuerpo = next((e for e in raiz.iter() if _local(e.tag) in ("text", "spreadsheet", "presentation")
                   and _local(e.tag) != "p"), raiz)

    if tipo == "ods":
        for tabla in cuerpo.iter():
            if _local(tabla.tag) != "table":
                continue

            nombre = next((v for k, v in tabla.attrib.items() if _local(k) == "name"), "")
            filas = []

            for fila in tabla.iter():
                if _local(fila.tag) == "table-row" and len(filas) < MAX_FILAS:
                    celdas = [" ".join(_parrafos_odf(c)) for c in fila if _local(c.tag) == "table-cell"]

                    if any(celdas):
                        filas.append(" | ".join(celdas))

            doc.secciones.append((f"hoja {nombre}", "\n".join(filas)))
    elif tipo == "odp":
        for numero, pagina in enumerate((e for e in cuerpo.iter() if _local(e.tag) == "page"), 1):
            texto = "\n".join(_parrafos_odf(pagina))

            if texto.strip():
                doc.secciones.append((f"diapositiva {numero}", texto))
    else:
        actual, parrafos = "documento", []

        for e in cuerpo.iter():
            nombre = _local(e.tag)

            if nombre not in ("p", "h"):
                continue

            texto = _texto_odf(e)

            if not texto.strip():
                continue

            if nombre == "h":
                if parrafos:
                    doc.secciones.append((actual, "\n".join(parrafos)))
                    parrafos = []

                actual = texto.strip()[:80]
                doc.titulo = doc.titulo or texto.strip()[:120]

            parrafos.append(texto)

        if parrafos:
            doc.secciones.append((actual, "\n".join(parrafos)))

    doc.paginas = len(doc.secciones)

    try:
        meta = _xml(_parte(z, "meta.xml"))
        doc.titulo = doc.titulo or next((e.text or "" for e in meta.iter() if _local(e.tag) == "title"), "").strip()
    except (KeyError, _Inseguro, ElementTree.ParseError):
        pass


def _leer_epub(z, doc):
    capitulos = []

    try:
        contenedor = _xml(_parte(z, "META-INF/container.xml"))
        opf_ruta = next(e.get("full-path") for e in contenedor.iter() if _local(e.tag) == "rootfile")
        opf = _xml(_parte(z, opf_ruta))
        base = posixpath.dirname(opf_ruta)
        manifiesto = {e.get("id"): e.get("href") for e in opf.iter() if _local(e.tag) == "item"}
        capitulos = [posixpath.normpath(posixpath.join(base, manifiesto[r.get("idref")]))
                     for r in opf.iter() if _local(r.tag) == "itemref" and r.get("idref") in manifiesto]
        doc.titulo = next((e.text or "" for e in opf.iter() if _local(e.tag) == "title"), "").strip()
    except (KeyError, StopIteration, ElementTree.ParseError):
        doc.avisos.append("EPUB sin índice legible; se leyeron los capítulos por nombre")

    if not capitulos:
        capitulos = sorted(n for n in z.namelist() if n.lower().endswith((".xhtml", ".html", ".htm")))

    nombres = set(z.namelist())

    for numero, parte in enumerate((c for c in capitulos if c in nombres), 1):
        texto, titulo = _html_a_texto(_decodificar(_parte(z, parte)))      # HTML, no XML: sin entidades externas

        if texto.strip():
            doc.secciones.append((f"capítulo {numero}" + (f" ({titulo[:60]})" if titulo else ""), texto))

    doc.paginas = len(doc.secciones)


# ---------------------------------------------------------------- PDF

def pdf_disponible() -> str:
    """El nombre del lector de PDF ya instalado, o ""."""
    for modulo in ("pypdf", "fitz"):
        if importlib.util.find_spec(modulo):
            return modulo

    return ""


class _PdfLento(Exception):
    pass


def _correr_lector(lector: str, ruta) -> dict:
    """core/pdf_lector.py en su propio proceso, con entorno mínimo y límite de tiempo (R8). La salida va a un
    archivo y no a una tubería: así nada que quede vivo puede dejar la espera colgada."""
    from core.maraton.aislamiento import CREATE_SUSPENDED, _Job
    from tools.sandbox import kill_tree, minimal_env

    orden = [sys.executable, "-I", str(LECTOR_PDF), lector, str(Path(ruta).resolve()), str(MAX_PDF_PAGINAS),
             str(MAX_CHARS)]
    # En Windows, en un job object que se cierra con Asia: ni muriendo de golpe queda un lector suelto.
    # Con tope de memoria: un PDF hecho para inflarse no se lleva la RAM de la PC antes de cumplirse el tiempo.
    job = _Job(PDF_MEMORIA_MB, solo_uno=False) if os.name == "nt" else None
    opciones = {"creationflags": CREATE_SUSPENDED | subprocess.CREATE_NEW_PROCESS_GROUP} if job \
        else {"start_new_session": True}

    with tempfile.TemporaryDirectory(prefix="asia_pdf_") as carpeta, tempfile.TemporaryFile() as salida:
        proceso = subprocess.Popen(orden, cwd=carpeta, env=minimal_env(Path(carpeta)), stdin=subprocess.DEVNULL,
                                   stdout=salida, stderr=subprocess.DEVNULL, **opciones)
        try:
            if job:
                job.adopt(proceso)          # nace suspendido: nada se le escapa antes de entrar
            proceso.wait(timeout=PDF_SEGUNDOS)
        except subprocess.TimeoutExpired:
            raise _PdfLento() from None
        finally:
            # También con Ctrl+C: al volver no queda nada leyendo.
            if job:
                job.kill()
                job.close()
            if proceso.poll() is None:
                kill_tree(proceso)
                proceso.wait(timeout=10)

        salida.seek(0)
        datos = salida.read()

    if proceso.returncode != 0:
        raise ValueError(f"el lector de PDF terminó con código {proceso.returncode}")

    return json.loads(datos.decode("ascii"))


def _leer_pdf(ruta, doc):
    lector = pdf_disponible()

    if not lector:
        doc.avisos.append("PDF no disponible: no hay pypdf ni PyMuPDF instalados")
        return

    try:
        datos = _correr_lector(lector, ruta)
    except _PdfLento:
        doc.avisos.append(f"el PDF tardó más de {PDF_SEGUNDOS:g} s: detuve la lectura y no se usa")
        return

    if "error" in datos:
        doc.avisos.append(f"no se pudo leer ({datos['error']})")
        return
    if datos["cifrado"]:
        doc.avisos.append("PDF cifrado: no se lee")
        return

    paginas = datos["paginas"]

    if len(paginas) < datos["total"]:
        doc.avisos.append(f"PDF recortado a {len(paginas)} de {datos['total']} páginas")

    doc.titulo = datos["titulo"].strip()
    doc.paginas = len(paginas)
    doc.secciones = [(f"página {i}", t) for i, t in enumerate(paginas, 1) if t.strip()]

    if not doc.secciones:
        doc.avisos.append("el PDF no tiene texto (¿escaneado?)")


# ---------------------------------------------------------------- entrada

def limite_bytes(ruta) -> int:
    """El tamaño máximo según la extensión: 10 MB para docx/xlsx/pptx/pdf, 1 MB para el resto."""
    tipo = EXTENSIONES.get(Path(ruta).suffix.lower(), "")
    return MAX_BYTES_DOCUMENTO if tipo in TIPOS_DOCUMENTO else MAX_BYTES


def leer_documento(ruta, max_bytes: int | None = None, max_chars: int = MAX_CHARS) -> Documento:
    """Lee un documento. Nunca lanza: lo que falle queda en `avisos`.

    `max_bytes` None = el límite por tipo (ver `limite_bytes`)."""
    ruta = Path(ruta)
    doc = Documento()

    titulo_archivo = ruta.stem

    try:
        if not ruta.is_file():
            doc.avisos.append("no es un archivo")
            return doc

        if max_bytes is None:
            max_bytes = limite_bytes(ruta)

        if ruta.stat().st_size > max_bytes:
            doc.avisos.append(f"archivo de más de {max_bytes // 1024} KB: no se lee")
            return doc

        with open(ruta, "rb") as f:
            cabeza = f.read(8192)

        doc.tipo = detectar_tipo(ruta, cabeza)

        # un .docx/.pdf que en realidad es otro tipo se mide con el límite de ese tipo
        if doc.tipo and ruta.stat().st_size > (MAX_BYTES_DOCUMENTO if doc.tipo in TIPOS_DOCUMENTO else MAX_BYTES) \
                and max_bytes == limite_bytes(ruta):
            doc.avisos.append("archivo demasiado grande para su tipo: no se lee")
            doc.tipo = ""
            return doc

        if not doc.tipo:
            doc.avisos.append("formato desconocido o binario")
            return doc

        if doc.tipo in TIPOS_TEXTO:
            _leer_texto(ruta.read_bytes(), doc.tipo, doc)
        elif doc.tipo == "pdf":
            _leer_pdf(ruta, doc)
        else:
            try:
                with _abrir_zip(ruta) as z:
                    if doc.tipo == "docx":
                        _leer_docx(z, doc)
                    elif doc.tipo == "xlsx":
                        _leer_xlsx(z, doc)
                    elif doc.tipo == "pptx":
                        _leer_pptx(z, doc)
                    elif doc.tipo in ("odt", "ods", "odp"):
                        _leer_odf(z, doc.tipo, doc)
                    else:
                        _leer_epub(z, doc)
            except zipfile.BadZipFile:
                doc.avisos.append("zip dañado")

        doc.titulo = (doc.titulo or titulo_archivo).strip() or titulo_archivo
        _limitar(doc, max_chars)
    except _Inseguro as error:
        doc.secciones, doc.texto = [], ""
        doc.avisos.append(f"rechazado por seguridad: {error}")
    except Exception as error:                                   # un lector roto no debe tumbar a Asia
        doc.secciones, doc.texto = [], ""
        doc.avisos.append(f"no se pudo leer ({type(error).__name__}: {str(error)[:120]})")

    return doc


def _limitar(doc, max_chars):
    restante, recortadas = max_chars, []

    for ubicacion, texto in doc.secciones:
        if restante <= 0:
            doc.avisos.append(f"texto recortado a {max_chars} caracteres")
            break

        if len(texto) > restante:
            texto = texto[:restante]
            doc.avisos.append(f"texto recortado a {max_chars} caracteres")

        recortadas.append((ubicacion, texto))
        restante -= len(texto)

    doc.secciones = recortadas
    doc.texto = "\n\n".join(t for _, t in recortadas)


def habilitada(settings) -> bool:
    getter = getattr(settings, "get", None)
    return bool(getter(FLAG, False)) if getter else False
