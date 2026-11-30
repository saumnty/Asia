"""Los 3 puntos que B7 dejó abiertos: enlaces duros a un secreto de una subcarpeta, mypy de /arnes sin pregunta
aparte y un servidor MCP sin "raiz" que tomaba su programa del proyecto actual."""
import os
from pathlib import Path

import pytest

from core.permissions import LIBRE, PROHIBIDO, PermissionEngine, Request, Rule, enlaces


def motor(raiz, tmp_path, **extra):
    extra.setdefault("rules", [Rule("todo", LIBRE, "*", "*", "*", "todo vale")])
    return PermissionEngine(folders=[raiz], project_root=raiz, audit_path=tmp_path / "bitacora.jsonl",
                            config_path=tmp_path / "permisos.json", **extra)


def crear(archivo, texto="x"):
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(texto, encoding="utf-8")
    return archivo


@pytest.fixture
def raiz(tmp_path):
    carpeta = tmp_path / "proyecto"
    carpeta.mkdir()
    return carpeta


# ------------------------------------------------------------ 1: enlaces duros

@pytest.mark.parametrize("secreto", ["servicios/api/.env", "a/b/c/d/id_rsa", "claves/sitio.pem",
                                     "x/.ssh/config"])
@pytest.mark.parametrize("accion", ["leer", "escribir"])
def test_un_enlace_a_un_secreto_de_una_subcarpeta_no_pasa(raiz, tmp_path, secreto, accion):
    os.link(crear(raiz / secreto), raiz / "inocente.txt")

    hecho = motor(raiz, tmp_path).check(Request("archivo", accion, str(raiz / "inocente.txt")))

    assert hecho.efecto == PROHIBIDO and "enlazado" in hecho.motivo


def test_tampoco_si_el_secreto_esta_fuera_de_las_carpetas_de_trabajo(raiz, tmp_path):
    os.link(crear(tmp_path / "otro_sitio" / "hondo" / ".env"), raiz / "inocente.txt")

    assert motor(raiz, tmp_path).check(Request("archivo", "leer", str(raiz / "inocente.txt"))).efecto == PROHIBIDO \
        or os.name != "nt"      # fuera de Windows solo se pueden recorrer las carpetas conocidas


@pytest.mark.parametrize("protegido, leer, escribir", [
    ("config/settings.json", PROHIBIDO, PROHIBIDO), ("config/defaults.json", LIBRE, PROHIBIDO),
    ("memory/memory.json", LIBRE, PROHIBIDO), ("logs/permisos.jsonl", LIBRE, PROHIBIDO),
])
def test_un_enlace_a_un_protegido_conserva_lo_que_protege_su_nombre(raiz, tmp_path, protegido, leer, escribir):
    os.link(crear(raiz / protegido), raiz / "copia.txt")
    engine = motor(raiz, tmp_path)

    assert engine.check(Request("archivo", "leer", str(raiz / "copia.txt"))).efecto == leer
    assert engine.check(Request("archivo", "escribir", str(raiz / "copia.txt"))).efecto == escribir


def test_dos_nombres_normales_siguen_pasando(raiz, tmp_path):
    os.link(crear(raiz / "docs" / "nota.md"), raiz / "otra.md")
    engine = motor(raiz, tmp_path)

    assert engine.check(Request("archivo", "leer", str(raiz / "otra.md"))).efecto == LIBRE
    assert engine.check(Request("archivo", "escribir", str(raiz / "otra.md"))).efecto == LIBRE


def test_si_no_se_saben_los_otros_nombres_no_pasa(raiz, tmp_path, monkeypatch):
    os.link(crear(raiz / "nota.md"), raiz / "otra.md")
    monkeypatch.setattr(enlaces, "otros_nombres", lambda ruta, carpetas=(): None)

    assert motor(raiz, tmp_path).check(Request("archivo", "leer", str(raiz / "otra.md"))).efecto == PROHIBIDO


def test_otros_nombres_los_dice_todos(tmp_path):
    original = crear(tmp_path / "a" / "uno ñ.txt")
    os.link(original, tmp_path / "dos.txt")
    (tmp_path / "b").mkdir()
    os.link(original, tmp_path / "b" / "tres.txt")

    otros = enlaces.otros_nombres((tmp_path / "dos.txt").resolve(), [tmp_path])

    assert sorted(n.name for n in otros) == ["tres.txt", "uno ñ.txt"]
    assert enlaces.otros_nombres(crear(tmp_path / "solo.txt").resolve(), [tmp_path]) == []


def test_recorriendo_carpetas_con_demasiados_archivos_no_se_sabe(tmp_path, monkeypatch):
    os.link(crear(tmp_path / "uno.txt"), tmp_path / "dos.txt")
    monkeypatch.setattr(enlaces, "WINDOWS", False)

    assert [n.name for n in enlaces.otros_nombres((tmp_path / "uno.txt").resolve(), [tmp_path])] == ["dos.txt"]
    monkeypatch.setattr(enlaces, "MAX_ENTRADAS", 1)
    assert enlaces.otros_nombres((tmp_path / "uno.txt").resolve(), [tmp_path]) is None


# ------------------------------------------------------------ 2: mypy en /arnes

def preguntando(si_a_mypy, preguntas):
    def ask(pregunta, detalle=""):
        preguntas.append(pregunta)
        return ("no" if "mypy" in pregunta and not si_a_mypy else "sí"), "texto"
    return ask


@pytest.fixture
def arnes_proy(raiz, tmp_path, monkeypatch):
    from core import arnes

    crear(raiz / "mod.py", "VALOR = 1\n")
    crear(raiz / "test_mod.py", "def test_nada():\n    assert True\n")
    corridos = []

    def falso(nombre, argumentos, proyecto, engine, ask, timeout, real=None, aviso=False):
        corridos.append(nombre)
        return arnes.Paso(nombre, True, aviso=aviso)

    monkeypatch.setattr(arnes, "_correr", falso)
    monkeypatch.setattr(arnes, "_hay_modulo", lambda nombre: True)
    monkeypatch.setattr(arnes, "_ejecutable", lambda nombre, proyecto: None)
    return arnes, raiz, motor(raiz, tmp_path, rules=[]), corridos


@pytest.mark.parametrize("si_a_mypy", [True, False])
def test_verificar_sin_codigo_nuevo_pregunta_aparte_por_mypy(arnes_proy, si_a_mypy):
    arnes, raiz, engine, corridos = arnes_proy
    preguntas = []

    resultado = arnes.verificar(["mod.py"], raiz, engine, preguntando(si_a_mypy, preguntas))

    assert len([p for p in preguntas if "mypy" in p]) == 1
    assert ("mypy" in corridos) is si_a_mypy and resultado.ok
    assert any(n.startswith("pytest") for n in corridos)        # un "no" a mypy no quita lo demás
    if not si_a_mypy:
        assert "no corrí mypy" in resultado.mensaje


def test_sin_nadie_que_responda_mypy_no_corre(arnes_proy):
    arnes, raiz, engine, corridos = arnes_proy

    arnes.verificar(["mod.py"], raiz, engine, None)

    assert "mypy" not in corridos


def test_con_codigo_nuevo_no_se_pregunta_dos_veces(arnes_proy):
    arnes, raiz, engine, corridos = arnes_proy
    preguntas = []

    arnes.verificar_archivos([raiz / "mod.py"], raiz, engine, preguntando(True, preguntas), codigo_nuevo="diff")

    assert len(preguntas) == 1 and "mypy" in corridos


# ------------------------------------------------------------ 3: el programa de un servidor MCP

def programa(carpeta, nombre="servidor-falso"):
    archivo = crear(carpeta / (nombre + (".exe" if os.name == "nt" else "")))
    archivo.chmod(0o755)
    return archivo


@pytest.fixture
def conectar(tmp_path, monkeypatch):
    """Lo que de verdad lanzaría connect(), sin lanzar nada."""
    from core.mcp import tools

    lanzados = []

    class Cliente:
        def __init__(self, command, **kw):
            lanzados.append(command[0])

        def start(self):
            return self

        def list_tools(self):
            return []

    monkeypatch.setattr(tools, "StdioClient", Cliente)

    def con(carpetas_de_trabajo, **servidor):
        engine = PermissionEngine(folders=carpetas_de_trabajo, audit_path=tmp_path / "b.jsonl",
                                  config_path=tmp_path / "permisos.json")
        hub = tools.MCPHub({"s": {"comando": ["servidor-falso"], **servidor}}, engine, work_dir=tmp_path / "mcp")
        hub.connect("s")
        return lanzados[-1]

    return con


@pytest.mark.parametrize("desde", ["", "src/hondo"])
def test_sin_raiz_no_sale_del_proyecto_actual_aunque_este_en_el_path(raiz, tmp_path, monkeypatch, conectar, desde):
    (raiz / ".git").mkdir()
    (raiz / desde).mkdir(parents=True, exist_ok=True)
    programa(raiz / "bin")
    bueno = programa(tmp_path / "instalados")
    monkeypatch.setenv("PATH", os.pathsep.join([str(raiz / "bin"), str(bueno.parent)]))

    assert os.path.normcase(conectar([raiz / desde])) == os.path.normcase(str(bueno))


def test_si_solo_esta_dentro_del_proyecto_no_se_lanza(raiz, tmp_path, monkeypatch, conectar):
    from core.mcp.client import MCPError

    programa(raiz / "bin")
    monkeypatch.setenv("PATH", str(raiz / "bin"))

    with pytest.raises(MCPError, match="no encuentro"):
        conectar([raiz])


def test_lo_que_escribes_en_path_extra_sigue_valiendo(raiz, monkeypatch, conectar):
    suyo = programa(raiz / "bin")
    monkeypatch.setenv("PATH", "")

    assert os.path.normcase(conectar([raiz], path_extra=[str(suyo.parent)])) == os.path.normcase(str(suyo))


def test_desde_la_carpeta_personal_valen_tus_programas(tmp_path, monkeypatch, conectar):
    from core import programas

    casa = tmp_path / "casa"
    suyo = programa(casa / ".local" / "bin")
    monkeypatch.setattr(programas.Path, "home", classmethod(lambda cls: casa))
    monkeypatch.setenv("PATH", str(suyo.parent))

    assert os.path.normcase(conectar([casa])) == os.path.normcase(str(suyo))
    assert programas.proyectos_de([casa, tmp_path, Path(casa.anchor)]) == []
