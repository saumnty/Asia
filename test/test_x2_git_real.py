"""2.x: el git real del vigía respeta el tope de tiempo total, de bytes del repo y de salida. Sin red."""
import sys
import time

import pytest

from core.x2 import git_real, vigia as v

FALSO = """
import sys, time
modo = sys.argv[1]
if modo == "lento":
    time.sleep(30)
elif modo == "gordo":
    with open("pack", "wb") as f:
        for _ in range(300):
            f.write(b"x" * 100_000)
            f.flush()
            time.sleep(0.05)
elif modo == "charlatan":
    sys.stdout.write("y" * 2_000_000)
elif modo == "falla":
    sys.exit(3)
else:
    print("hola")
"""


@pytest.fixture
def falso(tmp_path):
    guion = tmp_path / "git_falso.py"
    guion.write_text(FALSO, encoding="utf-8")
    repo = tmp_path / "repo"
    repo.mkdir()

    def hacer(**topes):
        return git_real.GitReal(programa=[sys.executable, "-I", str(guion)], **topes), repo

    return hacer


def test_una_orden_normal_devuelve_su_salida(falso):
    git, repo = falso()
    assert git(["bien"], repo).strip() == "hola"


@pytest.mark.parametrize("modo, topes, dice", [
    ("lento", {"tope_segundos": 1}, "tiempo total"),
    ("gordo", {"tope_bytes": 1_000_000}, "tope de"),
    ("charlatan", {"tope_salida": 100_000}, "salida"),
])
def test_al_pasar_un_tope_se_corta(falso, modo, topes, dice):
    git, repo = falso(**topes)
    inicio = time.monotonic()
    with pytest.raises(v.ErrorTope, match=dice):
        git([modo], repo)
    assert time.monotonic() - inicio < 15
    if modo == "gordo":
        assert git_real.tamano(repo) < 30_000_000       # se mató a medias


def test_el_tiempo_es_total_entre_ordenes(falso):
    git, repo = falso(tope_segundos=5)
    git.iniciar()
    git.limite = time.monotonic() - 1                   # ya se gastó en órdenes anteriores
    with pytest.raises(v.ErrorTope):
        git(["bien"], repo)


def test_un_fallo_no_arrastra_la_salida_de_git(falso):
    git, repo = falso()
    with pytest.raises(v.ErrorVigia, match="código 3"):
        git(["falla"], repo)


def test_git_de_verdad_crea_un_repo_bare(tmp_path):
    git = git_real.GitReal()
    git(["init", "--bare", "x.git"], tmp_path)
    assert (tmp_path / "x.git" / "HEAD").is_file()


def test_lo_que_ya_habia_no_cuenta_para_el_tope(falso):
    git, repo = falso(tope_bytes=1_000_000)
    (repo / "viejo").write_bytes(b"x" * 3_000_000)
    assert git(["bien"], repo).strip() == "hola"
