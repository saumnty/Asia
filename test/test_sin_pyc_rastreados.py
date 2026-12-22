"""Ningún __pycache__ ni .pyc debe estar en el índice de git: llevan copias
de las constantes de las pruebas (p. ej. claves falsas) y GitHub las marca."""
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _rastreados():
    r = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True,
                       text=True, encoding="utf-8")
    if r.returncode != 0:
        return None
    return r.stdout.splitlines()


def test_ningun_pyc_ni_pycache_rastreado():
    archivos = _rastreados()
    if archivos is None:
        import pytest
        pytest.skip("no es un repositorio git")
    malos = [a for a in archivos if a.endswith(".pyc") or "__pycache__/" in a]
    assert not malos, f"archivos de caché rastreados: {malos[:5]}"


def test_gitignore_cubre_cache():
    lineas = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "__pycache__/" in lineas and "*.pyc" in lineas
