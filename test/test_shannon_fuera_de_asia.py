"""Shannon (AGPL-3.0) es solo un mirror de lectura: nada suyo entra en el repo de Asia y la nota lo deja dicho."""
import re
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PROPIOS = {"docs/planes/SHANNON_NOTA.md", "test/test_shannon_fuera_de_asia.py"}
NOTA = RAIZ / "docs" / "planes" / "SHANNON_NOTA.md"


def archivos_versionados():
    salida = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, timeout=60).stdout
    return [Path(p) for p in salida.splitlines() if p]


def test_ningun_archivo_versionado_es_de_shannon():
    for ruta in archivos_versionados():
        assert "shannon" not in ruta.as_posix().lower() or ruta.as_posix() in PROPIOS, ruta


def test_el_codigo_no_lo_importa_ni_lo_invoca():
    for ruta in archivos_versionados():
        if ruta.suffix not in (".py", ".ps1", ".js", ".toml", ".txt", ".json") or ruta.parts[0] in ("docs", "test"):
            continue
        texto = (RAIZ / ruta).read_text(encoding="utf-8", errors="ignore")
        for linea in texto.splitlines():
            # «Shannon» sin más es la entropía de la teoría de la información; lo que no puede aparecer es la herramienta.
            assert not re.search(r"keygraph|shannon[-_ ]?(cli|scan|agent)|npx\s+@?keygraph", linea, re.I), (ruta, linea)


def test_la_nota_cubre_requisitos_licencia_y_convivencia():
    t = NOTA.read_text(encoding="utf-8")
    for clave in ("Requisitos para usarlo", "AGPL-3.0", "nada de Shannon entra en `C:\\Asia`", "No se ejecuta",
                  "Propuesta de fusión con ARTEX", "uno a la vez", "Verificación del 18-dic"):
        assert clave.lower() in t.lower(), clave
