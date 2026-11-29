"""Lectores de documentos (core/formatos.py): cada formato con un documento generado en tmp_path."""
import zipfile

import pytest

from core import formatos, pdf_lector
from core.formatos import detectar_tipo, leer_documento

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
CT = '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'


def zip_de(ruta, partes: dict):
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, contenido in partes.items():
            z.writestr(nombre, contenido)

    return ruta


def hacer_docx(ruta, extra=""):
    cuerpo = (f'<w:document xmlns:w="{W}"><w:body>'
              '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Introducción</w:t></w:r></w:p>'
              '<w:p><w:r><w:t>La turbina gira rápido.</w:t></w:r></w:p>'
              '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Resultados</w:t></w:r></w:p>'
              '<w:p><w:r><w:t>El torque es alto.</w:t></w:r></w:p></w:body></w:document>')
    return zip_de(ruta, {"[Content_Types].xml": CT, "word/document.xml": extra + cuerpo})


def hacer_xlsx(ruta):
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    return zip_de(ruta, {
        "[Content_Types].xml": CT,
        "xl/workbook.xml": f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets><sheet name="Ventas" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                      '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/sharedStrings.xml": f'<sst xmlns="{ns}"><si><t>Producto</t></si><si><t>Tornillo</t></si></sst>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{ns}"><sheetData>'
                                    '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="inlineStr"><is><t>Cantidad</t></is></c></row>'
                                    '<row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2"><v>42</v></c></row>'
                                    '</sheetData></worksheet>',
    })


def hacer_pptx(ruta):
    a = "http://schemas.openxmlformats.org/drawingml/2006/main"
    diap = lambda t: f'<p:sld xmlns:p="urn:p" xmlns:a="{a}"><a:p><a:r><a:t>{t}</a:t></a:r></a:p></p:sld>'
    return zip_de(ruta, {"[Content_Types].xml": CT, "ppt/slides/slide2.xml": diap("Segunda"),
                         "ppt/slides/slide1.xml": diap("Primera")})


ODF = ('<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
       'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
       'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
       'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0"><office:body>{}</office:body></office:document-content>')


def hacer_odf(ruta, mime, cuerpo):
    return zip_de(ruta, {"mimetype": mime, "content.xml": ODF.format(cuerpo)})


def hacer_epub(ruta):
    return zip_de(ruta, {
        "mimetype": "application/epub+zip",
        "META-INF/container.xml": '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                                  '<rootfiles><rootfile full-path="OEBPS/c.opf"/></rootfiles></container>',
        "OEBPS/c.opf": '<package xmlns="http://www.idpf.org/2007/opf" xmlns:dc="http://purl.org/dc/elements/1.1/">'
                       '<metadata><dc:title>Mi libro</dc:title></metadata>'
                       '<manifest><item id="a" href="a.xhtml"/><item id="b" href="b.xhtml"/></manifest>'
                       '<spine><itemref idref="b"/><itemref idref="a"/></spine></package>',
        "OEBPS/a.xhtml": "<html><body><p>Capitulo A &amp; más</p></body></html>",
        "OEBPS/b.xhtml": "<html><head><title>Uno</title></head><body><p>Capitulo B</p></body></html>",
    })


# ---------------------------------------------------------------- formatos

def test_texto_plano_md_rst(tmp_path):
    (tmp_path / "a.md").write_text("# Mi título\n\ncuerpo", encoding="utf-8")
    (tmp_path / "b.rst").write_text("Titulo\n======\n", encoding="utf-8")
    (tmp_path / "c.txt").write_bytes("canción".encode("cp1252"))
    md = leer_documento(tmp_path / "a.md")
    assert (md.tipo, md.titulo) == ("md", "Mi título") and "cuerpo" in md.texto
    assert leer_documento(tmp_path / "b.rst").tipo == "rst"
    assert "canción" in leer_documento(tmp_path / "c.txt").texto


def test_csv_y_tsv_como_tabla(tmp_path):
    (tmp_path / "t.csv").write_text("nombre;edad\nAna;30\n", encoding="utf-8")
    (tmp_path / "t.tsv").write_text("a\tb\n1\t2\n", encoding="utf-8")
    assert leer_documento(tmp_path / "t.csv").texto == "nombre | edad\nAna | 30"
    assert leer_documento(tmp_path / "t.tsv").texto == "a | b\n1 | 2"


def test_json_valido_e_invalido(tmp_path):
    (tmp_path / "a.json").write_text('{"k":"vé"}', encoding="utf-8")
    (tmp_path / "b.json").write_text("{roto", encoding="utf-8")
    assert '"k": "vé"' in leer_documento(tmp_path / "a.json").texto
    malo = leer_documento(tmp_path / "b.json")
    assert malo.texto == "{roto" and any("JSON inválido" in a for a in malo.avisos)


def test_html_sin_etiquetas(tmp_path):
    (tmp_path / "a.html").write_text("<html><head><title>Hola</title><style>x{}</style></head>"
                                     "<body><h1>Uno</h1><script>alert(1)</script><p>dos &amp; tres</p></body></html>",
                                     encoding="utf-8")
    d = leer_documento(tmp_path / "a.html")
    assert d.titulo == "Hola" and "alert" not in d.texto and "x{}" not in d.texto
    assert "Uno" in d.texto and "dos & tres" in d.texto


def test_docx(tmp_path):
    d = leer_documento(hacer_docx(tmp_path / "a.docx"))
    assert d.tipo == "docx" and d.titulo == "Introducción" and d.paginas == 2
    assert [u for u, _ in d.secciones] == ["Introducción", "Resultados"]
    assert "El torque es alto." in d.texto


def test_xlsx(tmp_path):
    d = leer_documento(hacer_xlsx(tmp_path / "a.xlsx"))
    assert d.tipo == "xlsx" and d.paginas == 1
    assert d.secciones[0][0] == "hoja Ventas"
    assert d.texto == "Producto | Cantidad\nTornillo | 42"


def test_pptx_en_orden(tmp_path):
    d = leer_documento(hacer_pptx(tmp_path / "a.pptx"))
    assert d.tipo == "pptx" and d.paginas == 2
    assert d.secciones == [("diapositiva 1", "Primera"), ("diapositiva 2", "Segunda")]


def test_odt_ods_odp(tmp_path):
    odt = hacer_odf(tmp_path / "a.odt", "application/vnd.oasis.opendocument.text",
                    '<office:text><text:h>Capítulo</text:h><text:p>Hola <text:span>mundo</text:span></text:p></office:text>')
    ods = hacer_odf(tmp_path / "a.ods", "application/vnd.oasis.opendocument.spreadsheet",
                    '<office:spreadsheet><table:table table:name="H1"><table:table-row>'
                    '<table:table-cell><text:p>x</text:p></table:table-cell><table:table-cell><text:p>7</text:p></table:table-cell>'
                    '</table:table-row></table:table></office:spreadsheet>')
    odp = hacer_odf(tmp_path / "a.odp", "application/vnd.oasis.opendocument.presentation",
                    '<office:presentation><draw:page draw:name="p1"><text:p>Dia uno</text:p></draw:page></office:presentation>')
    assert leer_documento(odt).secciones == [("Capítulo", "Capítulo\nHola mundo")]
    assert leer_documento(ods).secciones == [("hoja H1", "x | 7")]
    assert leer_documento(odp).secciones == [("diapositiva 1", "Dia uno")]


def test_epub_sigue_el_orden_del_spine(tmp_path):
    d = leer_documento(hacer_epub(tmp_path / "a.epub"))
    assert d.tipo == "epub" and d.titulo == "Mi libro" and d.paginas == 2
    assert d.secciones[0][1] == "Capitulo B" and "Capitulo A & más" in d.secciones[1][1]


def test_pdf_sin_lector_avisa_no_disponible(tmp_path, monkeypatch):
    monkeypatch.setattr(formatos, "pdf_disponible", lambda: "")
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%fake\n")
    d = leer_documento(pdf)
    assert d.tipo == "pdf" and d.texto == "" and any("no disponible" in a for a in d.avisos)


# ---------------------------------------------------------------- tipo por contenido y robustez

def test_tipo_por_contenido_no_por_extension(tmp_path):
    hacer_docx(tmp_path / "raro.dat")
    hacer_xlsx(tmp_path / "otro.txt")
    (tmp_path / "pagina.txt").write_text("<!DOCTYPE html><html><body><p>hola</p></body></html>", encoding="utf-8")
    (tmp_path / "fake.pdf").write_text("esto es texto, no un pdf", encoding="utf-8")
    assert detectar_tipo(tmp_path / "raro.dat") == "docx"
    assert leer_documento(tmp_path / "otro.txt").tipo == "xlsx"
    assert leer_documento(tmp_path / "pagina.txt").tipo == "html"
    assert leer_documento(tmp_path / "fake.pdf").tipo == "txt"


def test_binario_desconocido_y_inexistente_devuelven_aviso(tmp_path):
    (tmp_path / "x.bin").write_bytes(b"\x00\x01\x02\xff")
    assert leer_documento(tmp_path / "x.bin").avisos
    assert leer_documento(tmp_path / "no_existe.txt").avisos
    (tmp_path / "roto.docx").write_bytes(b"PK\x03\x04basura")
    assert leer_documento(tmp_path / "roto.docx").avisos


def test_limite_de_tamano_y_de_texto(tmp_path):
    (tmp_path / "g.txt").write_text("a" * 5000, encoding="utf-8")
    assert "no se lee" in leer_documento(tmp_path / "g.txt", max_bytes=1000).avisos[0]
    d = leer_documento(tmp_path / "g.txt", max_chars=100)
    assert len(d.texto) == 100 and any("recortado" in a for a in d.avisos)


def test_zip_bomb_por_tamano_descomprimido(tmp_path, monkeypatch):
    monkeypatch.setattr(formatos, "MAX_ZIP_ENTRADA", 10_000)
    ruta = zip_de(tmp_path / "bomba.docx", {"word/document.xml": "<a>" + "x" * 50_000 + "</a>"})
    d = leer_documento(ruta)
    assert d.texto == "" and any("seguridad" in a for a in d.avisos)


def test_zip_bomb_por_numero_de_entradas(tmp_path, monkeypatch):
    monkeypatch.setattr(formatos, "MAX_ZIP_ENTRADAS", 5)
    ruta = zip_de(tmp_path / "muchas.docx", {f"f{i}.txt": "x" for i in range(10)} | {"word/document.xml": "<a/>"})
    d = leer_documento(ruta)
    assert d.texto == "" and any("entradas" in a for a in d.avisos)


@pytest.mark.parametrize("peligro", [
    '<!DOCTYPE d [<!ENTITY x SYSTEM "file:///etc/passwd">]>',
    '<!DOCTYPE d [<!ENTITY a "jaja">]>',
])
def test_xml_con_entidades_se_rechaza(tmp_path, peligro):
    ruta = hacer_docx(tmp_path / "xxe.docx", extra=peligro)
    # el DOCTYPE va antes de la raíz: se arma a mano
    zip_de(ruta, {"word/document.xml": peligro + f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>&x;</w:t></w:r></w:p></w:body></w:document>'})
    d = leer_documento(ruta)
    assert d.texto == "" and any("seguridad" in a for a in d.avisos)


def test_xml_peligroso_sin_defusedxml_tambien_se_rechaza(tmp_path, monkeypatch):
    monkeypatch.setattr(formatos.importlib.util, "find_spec", lambda nombre: None)
    ruta = zip_de(tmp_path / "x.docx", {"word/document.xml": '<!DOCTYPE d [<!ENTITY a "b">]><d/>'})
    assert any("seguridad" in a for a in leer_documento(ruta).avisos)


def test_flag_apagado_por_defecto():
    assert formatos.habilitada(None) is False
    assert formatos.habilitada({}) is False
    assert formatos.habilitada({"asia_2_0": True}) is True


# ---------------------------------------------------------------- PDF real (pypdf) y límites de tamaño

def hacer_pdf(ruta, texto="La turbina Pelton gira rapido"):
    """Un PDF mínimo de una página con texto, hecho a mano (sin bibliotecas)."""
    flujo = f"BT /F1 12 Tf 72 720 Td ({texto}) Tj ET".encode("latin-1")
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(flujo) + flujo + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    salida, offsets = bytearray(b"%PDF-1.4\n"), []

    for i, cuerpo in enumerate(objetos, 1):
        offsets.append(len(salida))
        salida += b"%d 0 obj\n" % i + cuerpo + b"\nendobj\n"

    xref = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    salida += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    salida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objetos) + 1, xref)
    ruta.write_bytes(bytes(salida))
    return ruta


def test_pdf_real_se_lee_con_pypdf(tmp_path):
    pytest.importorskip("pypdf")
    d = leer_documento(hacer_pdf(tmp_path / "a.pdf"))
    assert d.tipo == "pdf" and d.paginas == 1
    assert "Pelton" in d.texto and d.secciones[0][0] == "página 1"


def test_limite_por_tipo():
    assert formatos.limite_bytes("a.docx") == formatos.limite_bytes("a.PDF") == 10 * 1024 * 1024
    assert formatos.limite_bytes("a.xlsx") == formatos.limite_bytes("a.pptx") == 10 * 1024 * 1024
    for nombre in ("a.txt", "a.md", "a.csv", "a.json", "a.html", "a.odt", "a.epub"):
        assert formatos.limite_bytes(nombre) == 1024 * 1024


def test_docx_de_2_mb_se_lee_pero_un_txt_de_2_mb_no(tmp_path):
    hacer_docx(tmp_path / "g.docx", extra="<!-- " + "x" * 10 + " -->")
    # relleno incompresible: sube el tamaño del zip sin tocar el texto
    with zipfile.ZipFile(tmp_path / "g.docx", "a") as z:
        z.writestr("word/relleno.bin", __import__("os").urandom(2 * 1024 * 1024), zipfile.ZIP_STORED)

    assert (tmp_path / "g.docx").stat().st_size > 2 * 1024 * 1024
    d = leer_documento(tmp_path / "g.docx")
    assert d.tipo == "docx" and "turbina" in d.texto

    (tmp_path / "g.txt").write_text("a" * (2 * 1024 * 1024), encoding="utf-8")
    t = leer_documento(tmp_path / "g.txt")
    assert t.texto == "" and any("no se lee" in a for a in t.avisos)


def test_documento_de_mas_de_10_mb_no_se_lee(tmp_path):
    grande = hacer_pdf(tmp_path / "g.pdf")
    with open(grande, "ab") as f:
        f.write(b"\0" * (10 * 1024 * 1024 + 1))

    d = leer_documento(grande)
    assert d.texto == "" and any("10240 KB" in a for a in d.avisos)


def test_txt_disfrazado_de_docx_usa_el_limite_de_txt(tmp_path):
    (tmp_path / "falso.docx").write_text("a" * (2 * 1024 * 1024), encoding="utf-8")
    d = leer_documento(tmp_path / "falso.docx")
    assert d.texto == "" and d.avisos


# ---------------------------------------------------------------- revisión de seguridad: bombas de memoria y PDF

def test_mimetype_se_lee_con_tope_sin_descomprimir_entero(tmp_path, monkeypatch):
    ruta = hacer_odf(tmp_path / "a.odt", "application/vnd.oasis.opendocument.text", "<text:p>hola</text:p>")

    def no_leer_entero(self, *a, **k):
        raise AssertionError("ZipFile.read descomprime la entrada entera")

    monkeypatch.setattr(zipfile.ZipFile, "read", no_leer_entero)
    assert detectar_tipo(ruta) == "odt"

    grande = zip_de(tmp_path / "b.docx", {"mimetype": b"\0" * (3 * 1024 * 1024), "word/document.xml": "<x/>"})
    assert detectar_tipo(grande) == "docx"


def test_odf_text_c_enorme_se_acota(tmp_path):
    ruta = hacer_odf(tmp_path / "a.odt", "application/vnd.oasis.opendocument.text",
                     '<text:p>a<text:s text:c="150000000"/>b</text:p><text:p>x<text:s text:c="no"/>y</text:p>')
    d = leer_documento(ruta)
    assert d.tipo == "odt" and len(d.texto) < 5000 and "a" in d.texto and "b" in d.texto


def test_xlsx_cadenas_compartidas_repetidas_se_cortan(tmp_path, monkeypatch):
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    celdas = "".join(f'<c r="A{i}" t="s"><v>0</v></c>' for i in range(1, 201))
    filas = "".join(f'<row r="{i}"><c r="A{i}" t="s"><v>0</v></c></row>' for i in range(1, 201))
    ruta = zip_de(tmp_path / "b.xlsx", {
        "[Content_Types].xml": CT,
        "xl/workbook.xml": f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets><sheet name="H" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                      '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/sharedStrings.xml": f'<sst xmlns="{ns}"><si><t>{"z" * 500_000}</t></si></sst>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{ns}"><sheetData>{filas}</sheetData></worksheet>',
    })
    monkeypatch.setattr(formatos, "MAX_CHARS", 100_000)
    d = leer_documento(ruta, max_chars=100_000)
    total = sum(len(t) for _, t in d.secciones)
    assert total <= 100_000 + formatos.MAX_CELDA + 10 and any("recortada" in a for a in d.avisos)


def test_pdf_con_tope_de_paginas(tmp_path, monkeypatch):
    pypdf = pytest.importorskip("pypdf")
    llamadas = []

    class Pagina:
        def __init__(self, i):
            self.i = i

        def extract_text(self):
            llamadas.append(self.i)
            return f"texto {self.i}"

    class Lector:
        is_encrypted = False
        metadata = None
        pages = [Pagina(i) for i in range(10)]

        def __init__(self, ruta):
            pass

    monkeypatch.setattr(pypdf, "PdfReader", Lector)
    # El PDF se lee en un proceso aparte (core/pdf_lector.py): aquí se prueba su función en este proceso.
    datos = pdf_lector.extraer("pypdf", str(hacer_pdf(tmp_path / "a.pdf")), 3, 1000)
    assert llamadas == [0, 1, 2] and len(datos["paginas"]) == 3 and datos["total"] == 10


def test_pdf_recortado_lo_dice(tmp_path, monkeypatch):
    monkeypatch.setattr(formatos, "pdf_disponible", lambda: "pypdf")
    monkeypatch.setattr(formatos, "_correr_lector",
                        lambda lector, ruta: {"cifrado": False, "paginas": ["uno"], "total": 10, "titulo": ""})
    d = leer_documento(hacer_pdf(tmp_path / "a.pdf"))
    assert d.paginas == 1 and any("recortado a 1 de 10" in a for a in d.avisos)
