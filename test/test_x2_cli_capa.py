"""2.x · capa CLI-Anything simulada: auditoría primero, lista blanca, sin cli-hub, un sí por acción, bitácora."""
import json

import pytest

from core.permissions import PermissionEngine
from core.x2 import cli_capa as c

SECRETO = "sk-secreta-1234567890abcdef"


class Ajustes(dict):
    pass


def ajustes(binarios=("miapp",), **extra):
    return Ajustes({"asia_2_x": True, "cli_2x": {"binarios": list(binarios), **extra}})


@pytest.fixture
def engine(tmp_path):
    return PermissionEngine(folders=[tmp_path])


class Runner:
    sandbox, red = True, False

    def __init__(self):
        self.llamadas = []

    def __call__(self, binario, args):
        self.llamadas.append((binario, args))
        return "salida"


def si_contando():
    cuenta, detalles = [], []

    def f(p, d):
        cuenta.append(p)
        detalles.append(d)
        return "sí", "texto"

    f.cuenta, f.detalles = cuenta, detalles
    return f


def log(tmp_path):
    ruta = tmp_path / "b.jsonl"
    return [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines()] if ruta.exists() else []


def test_sin_flag_no_hace_nada(engine, tmp_path):
    a = c.ejecutar(Ajustes({"cli_2x": {"binarios": ["miapp"]}}), engine, ["miapp"], si_contando(), Runner(), tmp_path / "b.jsonl")
    assert a.aprobada is False and "asia_2_x" in a.resultado and not log(tmp_path)


def test_lista_blanca_vacia_o_ausente_no_permite_nada():
    assert not c.auditar_orden(ajustes(binarios=()), ["miapp"]).ok
    assert not c.auditar_orden(Ajustes({"asia_2_x": True}), ["miapp"]).ok
    assert c.auditar_orden(ajustes(), ["MiApp.EXE", "ver"]).ok


@pytest.mark.parametrize("argv", [
    ["cli-hub", "install", "x"], ["miapp", "cli-hub", "install", "x"], ["miapp", "-m", "cli_hub", "install"],
    ["npx", "-y", "paquete"], ["pip", "install", "x"], ["git", "clone", "u"], ["curl", "http://x.test"],
    ["powershell", "-c", "dir"], ["cmd", "/c", "dir"], [r"C:\Windows\System32\cmd.EXE", "/c", "dir"], ["python", "x.py"],
    ["miapp", "a;b"], ["miapp", "a && b"], ["miapp", "$(x)"], ["miapp", "%TEMP%"], ["miapp", "x | y"],
    ["miapp", "https://x.test"], ["miapp", "\\\\servidor\\c$"], "miapp ver", [], ["miapp", 5],
])
def test_se_veta_aunque_el_binario_este_en_la_lista(argv):
    s = ajustes(binarios=("miapp", "cli-hub", "npx", "pip", "git", "curl", "powershell", "cmd", "python"))
    assert not c.auditar_orden(s, argv).ok


def test_ruta_fuera_de_la_carpeta_de_trabajo(tmp_path):
    s = ajustes(carpeta=str(tmp_path / "trabajo"))
    assert c.auditar_orden(s, ["miapp", str(tmp_path / "trabajo" / "a.txt")]).ok
    assert not c.auditar_orden(s, ["miapp", str(tmp_path / "otra" / "a.txt")]).ok
    assert not c.auditar_orden(s, ["miapp", str(tmp_path / "trabajo" / ".." / "otra")]).ok


def test_avisos_destructivo_y_secreto():
    a = c.auditar_orden(ajustes(), ["miapp", "--force", SECRETO])
    assert a.ok and any("destructivo" in x for x in a.avisos) and any("secreto" in x for x in a.avisos)


def test_vetada_no_pregunta_y_queda_en_la_bitacora(engine, tmp_path):
    ask, r = si_contando(), Runner()
    a = c.ejecutar(ajustes(), engine, ["cli-hub", "install", "x"], ask, r, tmp_path / "b.jsonl")
    assert a.estado == "decided" and a.aprobada is False and not ask.cuenta and not r.llamadas
    assert log(tmp_path)[0]["decision"] == "vetada"


def test_negada_no_corre(engine, tmp_path):
    r = Runner()
    a = c.ejecutar(ajustes(), engine, ["miapp", "ver"], lambda p, d: ("no", "texto"), r, tmp_path / "b.jsonl")
    assert a.aprobada is False and not r.llamadas and log(tmp_path)[0]["decision"] == "negada"
    assert c.ejecutar(ajustes(), engine, ["miapp", "ver"], None, r, tmp_path / "b.jsonl").aprobada is False and not r.llamadas


def test_simulado_por_defecto_no_ejecuta_aunque_digas_si(engine, tmp_path):
    ask = si_contando()
    a = c.ejecutar(ajustes(), engine, ["miapp", "ver"], ask, None, tmp_path / "b.jsonl")
    assert a.aprobada and "[simulado]" in a.resultado and a.id in ask.cuenta[0]
    assert log(tmp_path)[0]["decision"] == "aprobada-simulado"


@pytest.mark.parametrize("sandbox,red", [(False, False), (True, True), (None, None)])
def test_un_runner_sin_sandbox_o_con_red_no_corre(engine, tmp_path, sandbox, red):
    r = Runner()
    r.sandbox, r.red = sandbox, red
    a = c.ejecutar(ajustes(), engine, ["miapp", "ver"], si_contando(), r, tmp_path / "b.jsonl")
    assert "[simulado]" in a.resultado and not r.llamadas


def test_con_runner_en_sandbox_corre_una_vez_con_su_si_cada_vez(engine, tmp_path):
    r, ask = Runner(), si_contando()
    c.ejecutar(ajustes(), engine, ["miapp", "ver"], ask, r, tmp_path / "b.jsonl")
    c.ejecutar(ajustes(), engine, ["miapp", "ver"], ask, r, tmp_path / "b.jsonl")
    assert r.llamadas == [("miapp", ["ver"])] * 2 and len(ask.cuenta) == 2
    assert [x["decision"] for x in log(tmp_path)] == ["ejecutada", "ejecutada"]


def test_la_bitacora_y_la_pregunta_no_llevan_secretos(engine, tmp_path):
    ask = si_contando()
    c.ejecutar(ajustes(), engine, ["miapp", SECRETO], ask, Runner(), tmp_path / "b.jsonl")
    assert SECRETO not in (tmp_path / "b.jsonl").read_text(encoding="utf-8") and all(SECRETO not in p for p in ask.cuenta)


def test_un_runner_que_falla_no_filtra_el_mensaje(engine, tmp_path):
    def malo(binario, args):
        raise RuntimeError("clave " + SECRETO)

    malo.sandbox, malo.red = True, False
    a = c.ejecutar(ajustes(), engine, ["miapp"], si_contando(), malo, tmp_path / "b.jsonl")
    assert SECRETO not in a.resultado and log(tmp_path)[0]["decision"] == "fallo"


@pytest.mark.parametrize("arg", ["//atacante/share/x", "--out=//atacante/x", "--out=C:\\Windows\\x", "..\\..\\secretos", "--o=../x", "sub/a.txt"])
def test_rutas_y_unc_con_barras_normales(arg, tmp_path):
    assert not c.auditar_orden(ajustes(), ["miapp", arg]).ok                                   # sin carpeta de trabajo
    assert not c.auditar_orden(ajustes(carpeta=str(tmp_path / "t")), ["miapp", arg]).ok or arg == "sub/a.txt"


def test_ruta_relativa_dentro_de_la_carpeta_de_trabajo(tmp_path):
    assert c.auditar_orden(ajustes(carpeta=str(tmp_path)), ["miapp", "--out=sub/a.txt"]).ok


def test_lo_que_se_aprueba_se_ve_entero_o_se_veta(engine, tmp_path):
    largo = ["miapp", "x" * 400, "--peligro"]
    assert not c.auditar_orden(ajustes(), largo + ["y" * 400, "z" * 400, "w" * 400]).ok
    ask = si_contando()
    c.ejecutar(ajustes(), engine, largo, ask, None, tmp_path / "b.jsonl")
    assert "--peligro" in ask.detalles[0]


@pytest.mark.parametrize("nombre", ["python3.12", "pip3.12", "pythonw", "git.", "git .exe", "msiexec", "certutil", "rundll32", "x.vbs"])
def test_vetos_normalizados(nombre):
    assert not c.auditar_orden(ajustes(binarios=("python3.12", "pip3.12", "pythonw", "git", "msiexec", "certutil", "rundll32")), [nombre]).ok
