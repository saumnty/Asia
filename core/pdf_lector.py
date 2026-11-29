"""Lee el texto de un PDF en un proceso aparte (decisión R8): así core/formatos.py puede pararlo de verdad.

    python -I core/pdf_lector.py <pypdf|fitz> <ruta> <max_paginas> <max_chars>

Un PDF hecho a propósito (o enorme) puede tener a la biblioteca leyendo sin fin, y a un hilo no se le puede
obligar a parar. A un proceso sí: pasado el límite se mata y no queda nada leyendo. Escribe por stdout un JSON:
{"cifrado": bool, "paginas": [texto], "total": páginas del documento, "titulo": str} o {"error": clase y
mensaje corto}. Solo necesita la biblioteca de PDF: no importa nada de Asia.
"""
import json
import sys


def extraer(lector: str, ruta: str, max_paginas: int, max_chars: int) -> dict:
    if lector == "pypdf":
        from pypdf import PdfReader

        pdf = PdfReader(ruta)

        if pdf.is_encrypted:
            return {"cifrado": True}

        total = len(pdf.pages)
        paginas = _paginas(lambda i: pdf.pages[i].extract_text(), total, max_paginas, max_chars)
        titulo = (pdf.metadata.title if pdf.metadata else "") or ""
    else:
        import fitz

        with fitz.open(ruta) as pdf:
            if pdf.needs_pass:
                return {"cifrado": True}

            total = len(pdf)
            paginas = _paginas(lambda i: pdf[i].get_text(), total, max_paginas, max_chars)
            titulo = (pdf.metadata or {}).get("title", "") or ""

    return {"cifrado": False, "paginas": paginas, "total": total, "titulo": str(titulo)}


def _paginas(texto_de, total: int, max_paginas: int, max_chars: int) -> list:
    paginas, leidos = [], 0

    for i in range(min(total, max_paginas)):
        texto = (texto_de(i) or "")[:max_chars]
        paginas.append(texto)
        leidos += len(texto)

        if leidos >= max_chars:
            break

    return paginas


def main(argv) -> int:
    lector, ruta, max_paginas, max_chars = argv

    try:
        salida = extraer(lector, ruta, int(max_paginas), int(max_chars))
    except Exception as error:
        salida = {"error": f"{type(error).__name__}: {str(error)[:120]}"}

    # ensure_ascii: el JSON sale en ASCII puro, sin depender de la codificación de la consola.
    sys.stdout.write(json.dumps(salida, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
