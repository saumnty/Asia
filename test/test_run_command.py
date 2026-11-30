import os
import subprocess
import sys
import time

import pytest

from core.permissions import PermissionEngine
from core.permissions.rules import Request
from tools import run_command
from tools.run_command import ejecutar, limpiar


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "proyecto"
    folder.mkdir()
    return folder


@pytest.fixture
def engine(work, tmp_path):
    return PermissionEngine(folders=[work], project_root=tmp_path / "asia", audit_path=tmp_path / "permisos.jsonl")


@pytest.fixture
def out(tmp_path):
    return tmp_path / "comandos"


def si(question, detail):
    si.preguntas.append((question, detail))
    return "sí", "texto"


si.preguntas = []


def no(question, detail):
    return "no", "texto"


def test_comando_permitido_corre_sin_preguntar(engine, work, out):
    (work / "ok.py").write_text("x = 1\n", encoding="utf-8")
    asked = []
    res = ejecutar("python -m py_compile ok.py", engine, work, ask=lambda q, d: asked.append(q), carpeta=out)
    assert res.permitido and res.codigo == 0 and not asked


def test_pregunta_y_si_corre(engine, work, out):
    (work / "s.py").write_text("print('hola')\n", encoding="utf-8")
    si.preguntas.clear()
    res = ejecutar("python s.py", engine, work, ask=si, carpeta=out)
    assert len(si.preguntas) == 1 and res.permitido and res.codigo == 0 and "hola" in res.salida


def test_pregunta_y_no_no_corre(engine, work, out):
    (work / "s.py").write_text("open('marca.txt', 'w').close()\n", encoding="utf-8")
    res = ejecutar("python s.py", engine, work, ask=no, carpeta=out)
    assert not res.permitido and res.codigo is None and not (work / "marca.txt").exists()


def test_desatendido_se_niega(engine, work, out):
    (work / "s.py").write_text("open('marca.txt', 'w').close()\n", encoding="utf-8")
    res = ejecutar("python s.py", engine, work, ask=None, carpeta=out)
    assert not res.permitido and not (work / "marca.txt").exists()


def test_fuera_de_las_carpetas_se_niega(engine, tmp_path, out):
    otra = tmp_path / "otra"
    otra.mkdir()
    res = ejecutar("python -m py_compile x.py", engine, otra, ask=si, carpeta=out)
    assert not res.permitido


@pytest.mark.parametrize("command", ["python -m pip install paquete-falso", "pip install paquete-falso",
                                     "uv pip install paquete-falso", "python -I -m pip install paquete-falso",
                                     "python -mpip install paquete-falso", "python -Im pip install paquete-falso",
                                     "python -X utf8 -W ignore -m pip install paquete-falso",
                                     "python -Xutf8 -Wignore -E -s -m pip install paquete-falso",
                                     "python -m pip --proxy http://127.0.0.1:9 install paquete-falso"])
def test_pip_install_siempre_pregunta_y_nombra_el_paquete(engine, work, out, monkeypatch, command):
    ran = []
    monkeypatch.setattr(run_command, "_correr", lambda *a, **k: ran.append(a) or run_command.ResultadoComando(True, 0))
    si.preguntas.clear()
    # Aunque haya permiso de sesión para "comando ejecutar", pregunta cada vez.
    for _ in range(2):
        assert ejecutar(command, engine, work, ask=si, carpeta=out).permitido
    assert len(si.preguntas) == 2 and len(ran) == 2
    assert all("paquete-falso" in q + d and "slopsquatting" in d for q, d in si.preguntas)


@pytest.mark.parametrize("command, paquetes", [
    ("python -m py_compile x.py", None), ("python -I -m py_compile x.py", None), ("python -c pass", None),
    ("python s.py -m pip install x", None), ("python -X pip -m pip list", None), ("python -m pip list", None),
    ("python -W ignore -mpip install a b", ["a", "b"]),
])
def test_paquetes_a_instalar_salta_las_opciones_del_interprete(command, paquetes):
    assert run_command.paquetes_a_instalar(command.split()) == paquetes


def test_pip_install_sin_si_no_corre(engine, work, out, monkeypatch):
    ran = []
    monkeypatch.setattr(run_command, "_correr", lambda *a, **k: ran.append(a))
    assert not ejecutar("python -m pip install x", engine, work, ask=no, carpeta=out).permitido
    assert not ejecutar("python -m pip install x", engine, work, ask=None, carpeta=out).permitido
    assert not ran


def test_pip_con_regla_libre_pregunta_igual(work, tmp_path, out, monkeypatch):
    from core.permissions.rules import Rule
    engine = PermissionEngine(folders=[work], project_root=tmp_path / "asia", audit_path=tmp_path / "p.jsonl",
                              rules=[Rule("libre-cmd", "libre", herramienta="comando", accion="ejecutar")])
    ran = []
    monkeypatch.setattr(run_command, "_correr", lambda *a, **k: ran.append(a) or run_command.ResultadoComando(True, 0))
    assert not ejecutar("pip install x", engine, work, ask=None, carpeta=out).permitido
    assert not ran
    si.preguntas.clear()
    assert ejecutar("pip install x", engine, work, ask=si, carpeta=out).permitido and len(si.preguntas) == 1


def test_timeout_mata_el_arbol(engine, work, out):
    pidfile = work / "nieto.pid"
    (work / "nieto.py").write_text(
        f"import os, time\nopen(r'{pidfile}', 'w').write(str(os.getpid()))\ntime.sleep(120)\n", encoding="utf-8")
    (work / "hijo.py").write_text(
        "import subprocess, sys, time\nsubprocess.Popen([sys.executable, 'nieto.py'])\ntime.sleep(120)\n",
        encoding="utf-8")
    start = time.monotonic()
    res = ejecutar("python hijo.py", engine, work, ask=si, timeout=5, carpeta=out)
    assert time.monotonic() - start < 60 and res.permitido and res.codigo is None and "límite" in res.motivo
    pid = int(pidfile.read_text())
    time.sleep(1)
    assert not _vivo(pid)


def _vivo(pid):
    if os.name == "nt":
        listing = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in listing
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def test_la_clave_del_entorno_no_llega_al_hijo(engine, work, out, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-FALSA-123456")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-FALSA-123456")
    (work / "env.py").write_text(
        "import os\nprint([k for k in os.environ if 'KEY' in k.upper()])\nprint(os.environ.get('GEMINI_API_KEY'))\n",
        encoding="utf-8")
    res = ejecutar("python env.py", engine, work, ask=si, carpeta=out)
    assert res.codigo == 0 and "FALSA" not in res.salida and "[]" in res.salida and "None" in res.salida


def test_stdin_cerrado(engine, work, out):
    (work / "leer.py").write_text("import sys\nprint(repr(sys.stdin.read()))\n", encoding="utf-8")
    res = ejecutar("python leer.py", engine, work, ask=si, timeout=20, carpeta=out)
    assert res.codigo == 0 and "''" in res.salida


def test_salida_recortada_y_archivo(engine, work, out):
    (work / "mucho.py").write_text("print('a' * 5000)\nprint('fin')\n", encoding="utf-8")
    res = ejecutar("python mucho.py", engine, work, ask=si, max_chars=100, carpeta=out)
    assert res.recortada and len(res.salida) == 100
    contenido = open(res.ruta_completa, encoding="utf-8").read()
    assert contenido.endswith("fin\n") and out in __import__("pathlib").Path(res.ruta_completa).parents


def test_salida_corta_no_crea_archivo(engine, work, out):
    (work / "p.py").write_text("print('hola')\n", encoding="utf-8")
    res = ejecutar("python p.py", engine, work, ask=si, carpeta=out)
    assert not res.recortada and res.ruta_completa is None and not out.exists()


def test_limpiar_borra_lo_de_mas_de_7_dias(out):
    out.mkdir()
    viejo, nuevo = out / "viejo.txt", out / "nuevo.txt"
    viejo.write_text("x")
    nuevo.write_text("x")
    antes = time.time() - 8 * 86400
    os.utime(viejo, (antes, antes))
    assert limpiar(7, out) == 1 and not viejo.exists() and nuevo.exists()


def test_ejecutar_limpia_al_empezar(engine, work, out):
    out.mkdir()
    viejo = out / "viejo.txt"
    viejo.write_text("x")
    antes = time.time() - 9 * 86400
    os.utime(viejo, (antes, antes))
    ejecutar("python -m py_compile nada.py", engine, work, ask=no, carpeta=out)
    assert not viejo.exists()


def test_mypy_permitido_solo_con_rutas_dentro(engine):
    assert engine.check(Request("comando", "ejecutar", f"{sys.executable} -m mypy core")).efecto == "libre"
    assert engine.check(Request("comando", "ejecutar", "python -m mypy core tools")).efecto == "libre"
    for bad in ("python -m mypy ../fuera", "python -m mypy", "python -m mypy --install-types core",
                "python -m mypy core; del x"):
        assert engine.check(Request("comando", "ejecutar", bad)).efecto == "preguntar"


def test_la_salida_pasa_por_el_filtro_de_secretos(engine, work, out):
    # Un comando que imprime una clave (falsa): ni lo mostrado ni el archivo de la salida completa la traen.
    falsa = "AIza" + "B" * 35
    (work / "fuga.py").write_text(f"print('x' * 300)\nprint('{falsa}')\n", encoding="utf-8")
    res = ejecutar("python fuga.py", engine, work, ask=si, max_chars=100, carpeta=out)
    completa = open(res.ruta_completa, encoding="utf-8").read()
    assert res.recortada and falsa not in res.salida and falsa not in completa and "REDACTADO" in completa
