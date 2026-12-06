"""El parche de /m marca «se ejecuta solo» lo que lo hace por su nombre o por su carpeta (.vscode, .github…)."""
import pytest

from core.maraton import comandos

AVISO = "se ejecuta solo"


@pytest.mark.parametrize("ruta", ["conftest.py", "sub/pytest.ini", "run.bat", ".vscode/tasks.json", ".github/workflows/x.yml",
                                  ".claude/settings.json", "a/.vscode/settings.json", ".VSCode/x.json"])
def test_lo_que_se_ejecuta_solo_se_marca(ruta):
    [fila] = comandos._lista([("A", ruta)])

    assert AVISO in fila and ruta in fila


@pytest.mark.parametrize("ruta", ["app.py", "docs/vscode.md", "src/github.py", "README.md", ".vscodex/x.json"])
def test_lo_normal_no_se_marca(ruta):
    [fila] = comandos._lista([("M", ruta)])

    assert AVISO not in fila


def test_el_estado_de_git_sigue_saliendo():
    filas = comandos._lista([("A", "a.py"), ("M", "b.py"), ("D", ".vscode/x.json")])

    assert "(nuevo)" in filas[0] and "(cambia)" in filas[1] and "(se borra)" in filas[2] and AVISO in filas[2]
