"""core/rag/exclusions.py: clases de caracteres y escapes de .gitignore (lo ignorado no entra a la biblioteca)."""
import re

import pytest

from core.rag.exclusions import glob_to_regex


@pytest.mark.parametrize("patron, entra, no_entra", [
    ("clave[0-9].txt", ["clave1.txt", "sub/clave9.txt"], ["clavex.txt", "clave12.txt"]),
    ("dato[!0-9].py", ["datoa.py"], ["dato1.py"]),
    ("a[bc", ["a[bc"], ["ab"]),                          # sin cerrar: el corchete es un carácter más
    ("x[]y]z", ["x]z", "xyz"], ["xaz"]),                 # "]" justo tras "[" es parte de la clase
    ("x[z-a]", ["x[z-a]"], ["xz"]),                      # rango inválido: literal, sin reventar
    ("raro\*.md", ["raro*.md"], ["raro1.md"]),
    ("a[!x]b", ["acb"], ["a/b"]),                        # una clase nunca casa con "/"
])
def test_clases_y_escapes(patron, entra, no_entra):
    expresion = re.compile(glob_to_regex(patron))

    assert [ruta for ruta in entra if not expresion.fullmatch(ruta)] == []
    assert [ruta for ruta in no_entra if expresion.fullmatch(ruta)] == []
