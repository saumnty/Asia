"""Decisión 7: los informes del laboratorio listan rutas locales y hallazgos, y el repo es público: git los ignora."""
import subprocess

import pytest

from core import paths, programas


def test_git_ignora_los_informes_del_laboratorio():
    git = programas.git(evitar=paths.PROJECT_ROOT)
    if not git or not (paths.PROJECT_ROOT / ".git").exists():
        pytest.skip("hace falta git y el repositorio")

    def ignorado(ruta):
        orden = [git, "-C", str(paths.PROJECT_ROOT), "check-ignore", "-q", "--no-index", ruta]
        return subprocess.run(orden, capture_output=True, timeout=60).returncode == 0

    assert ignorado("docs/laboratorio/asia-2026-11-30.md")
    assert not ignorado("docs/CONTEXTO.md")
