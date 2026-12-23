"""Los 3 puntos que B7 dejó abiertos: enlaces duros a un secreto de una subcarpeta, mypy de /arnes sin pregunta
aparte y un servidor MCP sin "raiz" que tomaba su programa del proyecto actual."""
import os
from pathlib import Path

import pytest

from core.permissions import (
    LIBRE,
    PREGUNTAR,
    PROHIBIDO,
    Grant,
    PermissionEngine,
    Request,
    Rule,
    enlaces,
)
from core.permissions.answers import CARPETA, SESION, SIEMPRE, UNA_VEZ


def motor(raiz, tmp_path, **extra):
    extra.setdefault("rules", [Rule("todo", LIBRE, "*", "*", "*", "todo vale")])
    extra.setdefault("folders", [raiz])
    return PermissionEngine(project_root=raiz, audit_path=tmp_path / "bitacora.jsonl",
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


# ------------------------------------------------------------ 1b: enlace duro a un archivo de fuera

solo_windows = pytest.mark.skipif(os.name != "nt", reason="fuera de Windows no se ven los nombres de fuera")


@pytest.fixture
def enlazado(raiz, tmp_path):
    """raiz/otra.md es el mismo archivo que fuera/nota.md, fuera de las carpetas de trabajo."""
    os.link(crear(tmp_path / "fuera" / "nota.md"), raiz / "otra.md")
    return raiz / "otra.md"


@solo_windows
@pytest.mark.parametrize("reglas", [[], [Rule("todo", LIBRE, "*", "*", "*", "todo vale")],
                                    [Rule("dentro", LIBRE, "archivo", "leer", "@dentro")],
                                    [Rule("md", LIBRE, "archivo", "leer", "otra.md")]])
def test_leer_un_enlace_a_un_archivo_de_fuera_pregunta(raiz, tmp_path, enlazado, reglas):
    engine = motor(raiz, tmp_path, rules=reglas)

    hecho = engine.check(Request("archivo", "leer", str(enlazado)))

    assert hecho.efecto == PREGUNTAR and hecho.regla == "leer-fuera" and not hecho.dentro
    # Con otras mayúsculas o relativa, igual.
    assert engine.check(Request("archivo", "leer", str(enlazado).upper())).efecto == PREGUNTAR
    assert engine.check(Request("archivo", "leer", "otra.md")).efecto == PREGUNTAR
    # Sin nadie presente, no.
    assert motor(raiz, tmp_path, rules=reglas, attended=False).check(
        Request("archivo", "leer", str(enlazado))).efecto == PROHIBIDO


@solo_windows
def test_ni_permisos_de_dentro_ni_si_a_todo_lo_abren(raiz, tmp_path, enlazado):
    engine = motor(raiz, tmp_path, rules=[])
    clave = engine._key(enlazado.resolve())
    engine.grants += [Grant("archivo", "leer", "*", SESION, todo=True),
                      Grant("archivo", "leer", engine._key(raiz.resolve()), CARPETA, carpeta=True),
                      Grant("archivo", "leer", clave, SESION)]
    engine.always += [Grant("archivo", "leer", clave, SIEMPRE)]

    assert engine.check(Request("archivo", "leer", str(enlazado))).efecto == PREGUNTAR
    # Un archivo normal de dentro sí lo cubren.
    assert engine.check(Request("archivo", "leer", str(crear(raiz / "x.md")))).efecto == LIBRE

    for respuesta in ("sí en esta sesión", "sí a todo", "sí, siempre", "sí a todo en ."):
        engine.check(Request("archivo", "leer", str(enlazado)))
        resultado = engine.answer(respuesta)
        assert resultado.permitido and resultado.alcance == UNA_VEZ, respuesta


@solo_windows
@pytest.mark.parametrize("accion", ["escribir", "anexar", "borrar", "mover", "crear"])
def test_escribir_un_enlace_a_un_archivo_de_fuera_no_se_puede(raiz, tmp_path, enlazado, accion):
    engine = motor(raiz, tmp_path)
    pedido = Request("archivo", accion, str(enlazado))

    assert engine.check(pedido).regla == "enlace"
    assert engine.forbidden(pedido).regla == "enlace"          # el camino de 1.0
    assert engine.veto(Request("asia", "apply_change", str(enlazado))).regla == "enlace"


@solo_windows
def test_una_regla_que_prohibe_por_el_nombre_de_dentro_sigue_valiendo(raiz, tmp_path, enlazado):
    engine = motor(raiz, tmp_path, rules=[Rule("no", PROHIBIDO, "archivo", "leer", "otra.md")])

    assert engine.check(Request("archivo", "leer", str(enlazado))).regla == "no"


@solo_windows
def test_un_nombre_en_otra_carpeta_de_trabajo_cuenta_como_dentro(raiz, tmp_path):
    otra = tmp_path / "otra_carpeta"
    os.link(crear(otra / "hondo" / "nota.md"), raiz / "otra.md")
    engine = motor(raiz, tmp_path, folders=[raiz, otra / "hondo"])

    assert engine.check(Request("archivo", "leer", str(raiz / "otra.md"))).efecto == LIBRE
    assert engine.check(Request("archivo", "escribir", str(raiz / "otra.md"))).efecto == LIBRE


@solo_windows
@pytest.mark.parametrize("comando", ["ruff check otra.md", "python -I -m py_compile otra.md",
                                     "python -m pytest otra.md"])
def test_los_comandos_libres_no_lo_toman_como_de_dentro(raiz, tmp_path, enlazado, comando):
    engine = motor(raiz, tmp_path, rules=[])
    crear(raiz / "normal.md")

    assert engine.check(Request("comando", "ejecutar", comando)).regla != "comando-permitido"
    assert engine.check(Request("comando", "ejecutar", comando.replace("otra.md", "normal.md"))).efecto == LIBRE


@solo_windows
def test_mcp_por_ruta_tampoco(raiz, tmp_path, enlazado):
    engine = motor(raiz, tmp_path)

    assert engine.authorize(Request("mcp:fs", "leer", str(enlazado))).permitido is False
    assert engine.authorize(Request("mcp:fs", "leer", str(crear(raiz / "x.md")))).permitido is True


# ------------------------------------------------------------ 2: mypy en /arnes

def preguntando(respuesta, preguntas):
    def ask(pregunta, detalle=""):
        preguntas.append(pregunta)
        return ("sí" if respuesta is True else respuesta or "no"), "texto"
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


def test_verificar_sin_codigo_nuevo_una_sola_pregunta_y_con_si_corren_los_dos(arnes_proy):
    arnes, raiz, engine, corridos = arnes_proy
    preguntas = []

    resultado = arnes.verificar(["mod.py"], raiz, engine, preguntando(True, preguntas))

    assert preguntas == ["Esto no se puede deshacer. ¿Ejecuto código del proyecto?"]
    assert "mypy" in corridos and "pytest" in corridos and resultado.ok
    assert "correcta" in resultado.mensaje


@pytest.mark.parametrize("respuesta", ["no", None])
def test_verificar_con_no_o_sin_respuesta_no_corre_ninguno_ni_es_correcta(arnes_proy, respuesta):
    arnes, raiz, engine, corridos = arnes_proy
    preguntas = []
    ask = preguntando(respuesta, preguntas) if respuesta else None

    resultado = arnes.verificar(["mod.py"], raiz, engine, ask)

    assert corridos == ["py_compile"]            # ruff no está (fixture): ni mypy ni pytest
    assert not resultado.ok and "correcta" not in resultado.mensaje and "no verificado" in resultado.mensaje
    assert len(preguntas) == (1 if respuesta else 0)


def test_verificar_sin_motor_no_corre_nada(arnes_proy):
    arnes, raiz, _, corridos = arnes_proy

    pasos = arnes.verificar_archivos([raiz / "mod.py"], raiz, None, preguntando(True, []))

    # El _correr de verdad falla sin motor en py_compile; aquí es falso, así que lo frena la pregunta.
    assert "mypy" not in corridos and "pytest" not in corridos and not arnes._veredicto(pasos)


def test_el_si_no_queda_recordado(arnes_proy):
    arnes, raiz, engine, _ = arnes_proy
    preguntas = []

    for respuesta in ("sí siempre", "sí en esta sesión", "sí a todo"):
        arnes.verificar(["mod.py"], raiz, engine, preguntando(respuesta, preguntas))

    assert len(preguntas) == 3 and not engine.grants and not engine.always
    assert not arnes.verificar(["mod.py"], raiz, engine, None).ok      # la siguiente vuelve a preguntar


def test_regla_del_usuario_sobre_pytest_sigue_ganando(raiz, tmp_path):
    from core import arnes

    crear(raiz / "mod.py", "VALOR = 1\n")
    crear(raiz / "test_mod.py", "def test_nada():\n    assert True\n")
    for efecto, preguntas_esperadas in ((PROHIBIDO, 1), (PREGUNTAR, 2)):
        engine = motor(raiz, tmp_path, rules=[Rule("sin-pytest", efecto, "comando", "ejecutar", "* -m pytest *", "")])
        preguntas = []
        pasos = arnes.verificar_archivos([raiz / "mod.py"], raiz, engine, preguntando("sí", preguntas), timeout=60)
        pytest_ = next(p for p in pasos if p.nombre.startswith("pytest"))
        assert len(preguntas) == preguntas_esperadas
        assert pytest_.ok is (efecto == PREGUNTAR)


def test_un_agente_no_se_salta_nada(arnes_proy, raiz, tmp_path):
    arnes, _, _, corridos = arnes_proy
    engine = motor(raiz, tmp_path, origin="claude-code")       # con la regla libre "todo"
    preguntas = []

    arnes.verificar(["mod.py"], raiz, engine, None)            # sin nadie presente: se niega
    assert "mypy" not in corridos and "pytest" not in corridos

    arnes.verificar(["mod.py"], raiz, engine, preguntando(True, preguntas))
    assert len(preguntas) == 1 and "Pregunto cada vez" in preguntas[0]
    assert not engine.grants and not engine.always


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
        hub = tools.MCPHub({"s": {"comando": ["servidor-falso"], **servidor}}, engine, ask=lambda p, d="": ("sí", "texto"), work_dir=tmp_path / "mcp")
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
