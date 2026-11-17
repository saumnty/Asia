"""HTML → texto para lo que llega de la web: nada se ejecuta ni se rellena.

Reutiliza el lector de HTML de core/formatos.py (sin scripts, estilos ni noscript)
y además deja fuera formularios, marcos, plantillas y dibujos. Saca el título y,
si la página la declara, su fecha.
"""
import re

from core.formatos import _Html

FUERA = {"form", "textarea", "select", "button", "iframe", "template", "svg", "object", "canvas"}
FECHAS_META = {"article:published_time", "article:modified_time", "og:updated_time", "date", "dc.date",
               "dcterms.date", "dcterms.modified", "last-modified", "datepublished", "datemodified"}
FECHA = re.compile(r"\d{4}-\d{2}-\d{2}")


class _HtmlWeb(_Html):
    def __init__(self):
        super().__init__()
        self.fecha = ""

    def handle_starttag(self, tag, attrs):
        if tag in FUERA:
            self.salta += 1

        if not self.fecha and tag in ("meta", "time"):
            datos = {k.lower(): (v or "") for k, v in attrs}
            nombre = (datos.get("property") or datos.get("name") or datos.get("itemprop") or "").lower()
            valor = datos.get("datetime", "") if tag == "time" else datos.get("content", "")

            if tag == "time" or nombre in FECHAS_META:
                hallada = FECHA.search(valor)
                self.fecha = hallada.group(0) if hallada else ""

        super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in FUERA:
            self.salta = max(0, self.salta - 1)

        super().handle_endtag(tag)


def html_a_texto(html: str) -> tuple:
    """(texto, título, fecha "AAAA-MM-DD" o "") de una página HTML."""
    parser = _HtmlWeb()

    try:
        parser.feed(html or "")
        parser.close()
    except Exception:
        pass    # HTML roto: lo que se haya leído hasta ahí

    texto = re.sub(r"[ \t\r\f\v]+", " ", "".join(parser.partes))
    texto = re.sub(r"\n\s*\n+", "\n\n", texto).strip()
    return texto, " ".join(parser.titulo.split()), parser.fecha
