"""La capa de plataforma (core/plataforma): sin Windows no hace nada, no finge y no afloja los permisos."""
import ast
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

import sin_capa
from core import hide_windows, model_explorer, ocr, paths, plataforma, programas
from core.permissions import PermissionEngine, Request
from core.permissions.rules import LIBRE, PROHIBIDO, Rule
from core.x2 import avisos, dispositivos_real, git_real, voz_manos
from tools import app_tool, sandbox

DE_WINDOWS = {"msvcrt", "winreg", "winsound", "_winapi", "comtypes", "pythoncom", "pywintypes", "win32api", "win32gui",
              "win32con", "win32com", "win32process", "pywinauto", "pycaw"}


@pytest.fixture
def sin_windows(monkeypatch):
    """Como en Linux: ni la capa dice que está, ni se puede lanzar nada."""
    monkeypatch.setattr(plataforma, "SIN_CAPA", True)
    nunca = lambda *a, **k: pytest.fail("sin la capa no se lanza nada")
    monkeypatch.setattr(subprocess, "run", nunca)
    monkeypatch.setattr(subprocess, "Popen", nunca)


def test_sin_la_capa_nada_se_lanza_ni_se_finge(sin_windows, tmp_path):
    assert not plataforma.es_windows() and plataforma.nombre() != "win32"
    assert plataforma.zona_horaria() == "" and plataforma.app_paths("chrome.exe") == []
    assert avisos.notificar_windows("t", "x") is False
    assert dispositivos_real._arp_del_sistema() == ""
    assert programas.powershell() is None and programas.explorador() is None
    assert hide_windows.unsupported_reason() == hide_windows.UNSUPPORTED
    with pytest.raises(ocr.OcrError, match="solo está en Windows"):
        ocr.image_text(tmp_path / "a.png")
    with pytest.raises(plataforma.SinCapa):
        plataforma.abrir("spotify:", str(tmp_path))
    model_explorer._ram_gb()        # no lanza


def test_sin_la_capa_abrir_una_app_dice_que_no_pudo(sin_windows, tmp_path):
    tool = app_tool.AppTool(config_file=tmp_path / "apps.json")

    respuesta = tool.start("Spotify", "spotify:")

    assert respuesta.startswith("No pude abrir Spotify") and "solo está hecho para Windows" in respuesta


def test_sin_la_capa_la_tecla_no_abre_el_microfono(sin_windows):
    assert voz_manos.tecla_pulsada("ctrl+f8", 1) is None
    assert voz_manos.en_foco(1) is False and voz_manos.en_foco(None) is False


def test_sin_la_capa_las_pruebas_de_m_no_corren_sin_aislar(sin_windows, tmp_path):
    from core.maraton import aislamiento

    hecho = aislamiento.run_guarded(tmp_path, probe="print(1)")

    assert hecho.returncode is None and "solo existe en Windows" in hecho.error


def test_la_variable_de_las_pruebas_no_cambia_a_asia_de_verdad(tmp_path):
    codigo = "import sys; from core import plataforma; sys.exit(plataforma.SIN_CAPA)"
    entorno = {**os.environ, sin_capa.VARIABLE: "1", "PYTHONPATH": str(paths.PROJECT_ROOT)}

    assert subprocess.run([sys.executable, "-c", codigo], env=entorno, cwd=tmp_path).returncode == 0


@pytest.mark.parametrize("sin", [False, True])
def test_los_permisos_no_dependen_de_la_capa(tmp_path, monkeypatch, sin):
    monkeypatch.setattr(plataforma, "SIN_CAPA", sin)
    motor = PermissionEngine(folders=[tmp_path], project_root=tmp_path, rules=[Rule("todo", LIBRE, "*", "*", "*", "x")])

    for ruta in ("config/settings.json", "CONFIG/Settings.JSON", ".env", "Memory/memory.json", "LOGS/gastos.jsonl"):
        assert motor.check(Request("archivo", "escribir", ruta)).efecto == PROHIBIDO, ruta


def test_fuera_de_windows_las_mayusculas_tampoco_abren_lo_protegido(tmp_path, monkeypatch):
    from core.permissions import engine

    monkeypatch.setattr(engine, "WINDOWS", False)
    motor = PermissionEngine(folders=[tmp_path], project_root=tmp_path, rules=[Rule("todo", LIBRE, "*", "*", "*", "x")])

    for ruta in ("CONFIG/Settings.JSON", "Config/permisos.json", "LOGS/Gastos.jsonl"):
        assert motor.check(Request("archivo", "escribir", ruta)).regla == "protegido", ruta


def test_fuera_de_windows_un_enlace_duro_con_un_nombre_sin_encontrar_no_se_da_por_inofensivo(tmp_path, monkeypatch):
    from core.permissions import enlaces

    monkeypatch.setattr(enlaces, "WINDOWS", False)
    dentro, fuera = tmp_path / "dentro", tmp_path / "fuera"
    (dentro / "sub").mkdir(parents=True)
    fuera.mkdir()
    (dentro / "a.txt").write_text("x", encoding="utf-8")
    os.link(dentro / "a.txt", dentro / "sub" / "b.txt")

    # Las dos carpetas se solapan: b.txt sale una vez.
    assert enlaces.otros_nombres(dentro / "a.txt", [dentro, dentro / "sub"]) == [dentro / "sub" / "b.txt"]
    os.link(dentro / "a.txt", fuera / "c.txt")
    assert enlaces.otros_nombres(dentro / "a.txt", [dentro, dentro / "sub"]) is None
    motor = PermissionEngine(folders=[dentro], project_root=dentro, rules=[Rule("todo", LIBRE, "*", "*", "*", "x")])
    assert motor.check(Request("archivo", "escribir", str(dentro / "a.txt"))).efecto == PROHIBIDO


def _imports_de_modulo(arbol):
    """Los import que corren al importar el módulo: todo menos lo de dentro de funciones."""
    pila = list(arbol.body)
    while pila:
        nodo = pila.pop()
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(nodo, ast.Import):
            yield from (a.name.split(".")[0] for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and not nodo.level:
            yield nodo.module.split(".")[0]
        pila.extend(ast.iter_child_nodes(nodo))


def test_ningun_modulo_importa_windows_al_cargarse():
    raiz = paths.PROJECT_ROOT
    archivos = [raiz / "launcher.py", *(f for c in ("core", "tools", "providers", "memory", "config")
                                        for f in (raiz / c).rglob("*.py"))]
    malos = [f"{f.relative_to(raiz)}: {m}" for f in archivos
             for m in _imports_de_modulo(ast.parse(f.read_text(encoding="utf-8-sig"))) if m in DE_WINDOWS]

    assert len(archivos) > 100 and malos == []


# ------------------------------------------------------------ las ramas de Linux, con dobles


def test_matar_un_grupo_que_ya_termino_no_falla(monkeypatch):
    def ya_no_esta(pid, senal):
        raise ProcessLookupError

    monkeypatch.setattr(sandbox, "os", SimpleNamespace(name="posix", killpg=ya_no_esta))
    monkeypatch.setattr(sandbox, "signal", SimpleNamespace(SIGKILL=9))
    muertos = []

    sandbox.kill_tree(SimpleNamespace(pid=1, kill=lambda: muertos.append(1)))

    assert muertos == [1]


def test_git_de_los_vigias_va_en_su_propio_grupo_fuera_de_windows(tmp_path, monkeypatch):
    vistos = {}

    def popen(orden, **opciones):
        vistos.update(opciones)
        raise OSError("hasta aquí")

    monkeypatch.setattr(git_real, "os", SimpleNamespace(name="posix", devnull=os.devnull))
    monkeypatch.setattr(git_real, "tamano", lambda carpeta: 0)
    monkeypatch.setattr(git_real, "subprocess", SimpleNamespace(Popen=popen, DEVNULL=subprocess.DEVNULL))
    corredor = next(c for c in vars(git_real).values()
                    if isinstance(c, type) and c.__module__ == git_real.__name__ and hasattr(c, "_vigilar"))()
    corredor.programa = ["git"]

    with pytest.raises(git_real.ErrorVigia):
        corredor(["status"], tmp_path)

    assert vistos["start_new_session"] is True and "creationflags" not in vistos


def test_el_portapapeles_que_pillow_no_sabe_leer_es_que_no_hay_imagen(tmp_path):
    def sin_xclip():
        raise NotImplementedError("wl-paste or xclip is required")

    assert ocr.pasted_image(sin_xclip, tmp_path) is None


# ------------------------------------------------------------ la simulación


@pytest.mark.skipif(not sin_capa.activa, reason="solo con ASIA_SIN_CAPA_WINDOWS=1")
def test_la_simulacion_quita_lo_de_windows():
    import ctypes

    with pytest.raises(ImportError):
        import winreg  # noqa: F401
    with pytest.raises(ImportError):
        import msvcrt  # noqa: F401
    assert not hasattr(ctypes, "windll") and not hasattr(os, "startfile")
    with pytest.raises(FileNotFoundError):
        subprocess.run(["powershell", "-Command", "1"])
