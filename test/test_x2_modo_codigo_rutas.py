"""Las rutas del diff cuelgan de la raíz del proyecto: nunca «repo/saludo.py» dentro de «repo»."""
import pytest

from core.x2 import modo_codigo as mc
from test_x2_modo_codigo import banco, repo, casa, modo, abrir, estado, Preguntas  # noqa: F401


@pytest.mark.parametrize("dado,esperado", [("juguete/saludo.py", "saludo.py"), ("JUGUETE\\app\\x.py", "app/x.py"), ("./saludo.py", "saludo.py"),
                                           ("saludo.py", "saludo.py"), ("app/juguete/x.py", "app/juguete/x.py")])
def test_ruta_relativa(tmp_path, dado, esperado):
    raiz = tmp_path / "juguete"
    raiz.mkdir()
    assert mc.ruta_relativa(dado, raiz) == esperado


def test_la_ruta_absoluta_del_proyecto_se_vuelve_relativa(tmp_path):
    raiz = tmp_path / "juguete"
    raiz.mkdir()
    assert mc.ruta_relativa(str(raiz / "app" / "x.py"), raiz) == "app/x.py"


def test_si_la_carpeta_con_el_nombre_del_proyecto_existe_se_respeta(tmp_path):
    raiz = tmp_path / "juguete"
    (raiz / "juguete").mkdir(parents=True)
    assert mc.ruta_relativa("juguete/x.py", raiz) == "juguete/x.py"


def test_el_local_que_escribe_repo_barra_archivo_no_crea_repo_repo(banco):
    banco.local = lambda mensajes: "=== ARCHIVO: juguete/saludo.py ===\ndef saludo(n):\n    return n\n=== FIN ==="
    m = abrir(banco)
    banco.ask = Preguntas()
    m.ask = banco.ask
    r = m.pedido("crea saludo.py con una función saludo")
    assert "Apliqué 1 archivo" in r
    assert (banco.repo / "saludo.py").is_file() and not (banco.repo / "juguete").exists()
    assert "+++ b/saludo.py" in banco.ask.vistas[-1][1] and "juguete/saludo.py" not in banco.ask.vistas[-1][1]


def test_carpeta_suelta_con_el_nombre_del_proyecto_no_vale_si_git_no_la_conoce(banco):
    """Reproduce «Proyecto: repo»: el modelo escribe repo/saludo.py y de una corrida anterior quedó una carpeta repo\\ SIN versionar."""
    nombre = banco.repo.name
    banco.local = lambda mensajes: f"=== ARCHIVO: {nombre}/saludo.py ===\ndef saludo(n):\n    return n\n=== FIN ==="
    m = abrir(banco)                                               # iniciar exige el proyecto limpio: el residuo aparece después
    (banco.repo / nombre).mkdir()                                  # el residuo de la corrida fallida
    (banco.repo / nombre / "saludo.py").write_text("viejo\n", encoding="utf-8")
    assert mc.ruta_relativa(f"{nombre}/saludo.py", banco.repo) == "saludo.py"
    m.ask = banco.ask = Preguntas()
    m.pedido("crea saludo.py con una función saludo")
    assert "+++ b/saludo.py" in banco.ask.vistas[-1][1] and f"{nombre}/saludo.py" not in banco.ask.vistas[-1][1]
    assert (banco.repo / "saludo.py").is_file()


def test_la_carpeta_con_el_nombre_del_proyecto_versionada_si_se_respeta(banco):
    import subprocess

    nombre = banco.repo.name
    (banco.repo / nombre).mkdir()
    (banco.repo / nombre / "x.py").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(banco.repo), "add", "-A"], check=True, capture_output=True)
    assert mc.ruta_relativa(f"{nombre}/x.py", banco.repo) == f"{nombre}/x.py"
