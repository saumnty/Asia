"""Cada test/manual/check_*.py fuerza UTF-8 en stdout y stderr: un emoji no lo tumba en la consola de Windows."""
import ast
import io
from pathlib import Path
from types import SimpleNamespace

import pytest

CHECKS = sorted((Path(__file__).resolve().parent / "manual").glob("check_*.py"))


@pytest.mark.parametrize("ruta", CHECKS, ids=lambda r: r.name)
def test_el_check_deja_la_consola_en_utf8(ruta):
    fuente = ruta.read_text(encoding="utf-8")
    bucles = [n for n in ast.parse(fuente).body
              if isinstance(n, ast.For) and "reconfigure" in (ast.get_source_segment(fuente, n) or "")]
    assert len(bucles) == 1, "falta el bloque de UTF-8 en el nivel del módulo"
    falsa = SimpleNamespace(stdout=io.TextIOWrapper(io.BytesIO(), encoding="cp1252"),
                            stderr=io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))

    exec(compile(ast.Module(body=bucles, type_ignores=[]), ruta.name, "exec"), {"sys": falsa, "hasattr": hasattr})

    for flujo in (falsa.stdout, falsa.stderr):
        assert flujo.encoding == "utf-8"
        print("✅ ≤ → 🎧", file=flujo, flush=True)
