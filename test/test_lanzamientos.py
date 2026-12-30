"""Los demás lanzamientos (git, powershell, nvidia-smi, abrir apps y MCP) tampoco toman programas de la
carpeta actual. Los señuelos son una copia de whoami.exe con el nombre del programa: si llegaran a correr, la
salida o el código no serían los del verdadero."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from core import delegar, model_explorer, ocr, programas, project_history
from core.maraton import runner
from core.mcp import MCPHub
from core.mcp import client as mcp_client
from core.permissions import PermissionEngine
from tools import app_resolver, app_tool

solo_windows = pytest.mark.skipif(os.name != "nt", reason="el caso es de Windows")


def senuelo(carpeta: Path, nombre: str) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = carpeta / nombre
    shutil.copy(Path(os.environ["SYSTEMROOT"]) / "System32" / "whoami.exe", archivo)
    return archivo


@pytest.fixture
def aqui(tmp_path, monkeypatch):
    """La carpeta actual, y sin la variable que ya impediría buscar en ella."""
    carpeta = tmp_path / "actual"
    carpeta.mkdir()
    monkeypatch.chdir(carpeta)
    monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath", raising=False)
    return carpeta


@pytest.fixture
def lanzado(monkeypatch):
    """Las órdenes que llegan a subprocess.run, sin dejar de correrlas."""
    ordenes, original = [], subprocess.run

    def anotar(orden, *args, **kwargs):
        ordenes.append((orden, kwargs))
        return original(orden, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", anotar)
    return ordenes


# ------------------------------------------------------------ git


def repo_con_commit(carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    git = programas.git()
    for args in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                                  "commit", "-q", "--allow-empty", "-m", "el verdadero"]):
        subprocess.run([git, "-C", str(carpeta), *args], check=True, capture_output=True)
    return carpeta


def test_el_delegado_no_toma_un_git_de_la_carpeta_actual_ni_del_repo(aqui, tmp_path, monkeypatch, lanzado):
    repo = repo_con_commit(tmp_path / "repo")
    if os.name == "nt":
        senuelo(aqui, "git.exe")
        senuelo(repo / "bin", "git.exe")
    monkeypatch.setenv("PATH", os.pathsep.join([str(repo / "bin"), os.environ["PATH"]]))
    lanzado.clear()

    assert "el verdadero" in delegar.git(repo, "log", "--format=%s")

    programa = Path(lanzado[-1][0][0])
    assert programa.is_absolute() and not programa.is_relative_to(tmp_path)
    assert str(repo / "bin") not in lanzado[-1][1]["env"]["PATH"]


def test_sin_git_en_el_path_el_delegado_no_lanza_nada(aqui, tmp_path, monkeypatch, lanzado):
    if os.name == "nt":
        senuelo(aqui, "git.exe")
    monkeypatch.setenv("PATH", str(tmp_path / "vacia"))

    with pytest.raises(delegar.DelegacionError, match="no encuentro git"):
        delegar.git(tmp_path, "status")

    assert lanzado == []


def test_m_no_corre_un_git_escrito_en_su_sandbox(aqui, tmp_path, monkeypatch, lanzado):
    sandbox = tmp_path / "sb"
    m = runner.Marathon(sandbox, builder=None, log=lambda *a: None)
    m.sandbox.mkdir(parents=True, exist_ok=True)
    m._git("init", "-q", repo_check=False)
    if os.name == "nt":
        senuelo(m.sandbox, "git.exe")
        senuelo(aqui, "git.exe")
    monkeypatch.setenv("PATH", os.pathsep.join([str(m.sandbox), os.environ["PATH"]]))
    lanzado.clear()

    assert "--is-inside-work-tree" not in m._git("rev-parse", "--is-inside-work-tree").stdout

    programa = Path(lanzado[-1][0][0])
    assert programa.is_absolute() and not programa.is_relative_to(tmp_path)
    assert lanzado[-1][1]["env"]["NoDefaultCurrentDirectoryInExePath"] == "1"


def test_sin_git_en_el_path_m_se_detiene_sin_lanzar_nada(aqui, tmp_path, monkeypatch, lanzado):
    m = runner.Marathon(tmp_path / "sb", builder=None, log=lambda *a: None)
    m.sandbox.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        senuelo(m.sandbox, "git.exe")
    monkeypatch.setenv("PATH", str(tmp_path / "vacia"))

    with pytest.raises(runner.StepFailed, match="no encuentro git"):
        m._git("init", "-q", repo_check=False)

    assert lanzado == []


def test_un_comando_de_pruebas_propio_no_sale_del_sandbox(aqui, tmp_path):
    m = runner.Marathon(tmp_path / "sb", builder=None, log=lambda *a: None)
    if os.name == "nt":
        senuelo(m.sandbox, "asia-sonda-xyz.exe")
        senuelo(aqui, "asia-sonda-xyz.exe")

    assert m._test_program("asia-sonda-xyz") is None
    assert m._test_program("python") == sys.executable


def test_el_historial_no_toma_el_git_del_proyecto(aqui, tmp_path, monkeypatch, lanzado):
    repo = repo_con_commit(tmp_path / "repo")
    if os.name == "nt":
        senuelo(aqui, "git.exe")
        senuelo(repo / "bin", "git.exe")
    monkeypatch.setenv("PATH", os.pathsep.join([str(repo / "bin"), os.environ["PATH"]]))
    lanzado.clear()

    assert "el verdadero" in project_history.recent_commits(repo)
    assert not Path(lanzado[-1][0][0]).is_relative_to(tmp_path)

    monkeypatch.setenv("PATH", str(repo / "bin"))
    lanzado.clear()

    assert project_history.recent_commits(repo) == "" and lanzado == []


# ------------------------------------------------------------ powershell y nvidia-smi


@solo_windows
@pytest.mark.capa_windows
def test_powershell_es_el_de_windows_aunque_haya_otros(aqui, tmp_path, monkeypatch):
    senuelo(aqui, "powershell.exe")
    otro = senuelo(tmp_path / "en_path", "powershell.exe")
    monkeypatch.setenv("PATH", str(otro.parent))

    hallado = Path(programas.powershell())

    assert hallado.is_absolute() and hallado.is_relative_to(Path(os.environ["SYSTEMROOT"]) / "System32")


@solo_windows
@pytest.mark.capa_windows
def test_el_menu_inicio_y_el_ocr_lanzan_el_powershell_de_windows(aqui, tmp_path, monkeypatch):
    ordenes = []

    def anotar(orden, **kwargs):
        ordenes.append((orden, kwargs))
        return subprocess.CompletedProcess(orden, 0, stdout=b"texto" if "-File" in orden else "[]", stderr=b"")

    monkeypatch.setattr(subprocess, "run", anotar)

    app_resolver.get_start_apps()
    assert ocr.image_text(tmp_path / "captura.png") == "texto"

    for orden, kwargs in ordenes:
        assert orden[0] == programas.powershell()
        assert kwargs["env"]["NoDefaultCurrentDirectoryInExePath"] == "1"


def test_sin_powershell_no_se_lanza_el_nombre_suelto(tmp_path, monkeypatch, lanzado, como_windows):
    monkeypatch.setattr(programas, "powershell", lambda: None)

    assert app_resolver.get_start_apps() == "" and app_resolver.find_start_app("word") is None
    with pytest.raises(ocr.OcrError, match="no encuentro"):
        ocr.image_text(tmp_path / "captura.png")
    assert lanzado == []


def test_nvidia_smi_nunca_el_de_la_carpeta_actual(aqui, tmp_path, monkeypatch, lanzado):
    if os.name == "nt":
        senuelo(aqui, "nvidia-smi.exe")
    monkeypatch.setenv("PATH", str(tmp_path / "vacia"))

    assert model_explorer._nvidia_smi() is None and lanzado == []


# ------------------------------------------------------------ abrir apps


@pytest.fixture
def abierto(monkeypatch, como_windows):
    """Lo que llegaría a Windows al abrir una app, sin abrir nada."""
    hechos = []
    monkeypatch.setattr(os, "startfile", lambda ruta, **kw: hechos.append((ruta, kw.get("cwd"))), raising=False)
    monkeypatch.setattr(app_tool.subprocess, "Popen", lambda orden, **kw: hechos.append((orden, None)))
    monkeypatch.setattr(app_tool, "registry_values", lambda nombre: [])
    return hechos


def programa_de_prueba(carpeta: Path, nombre: str) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = carpeta / (f"{nombre}.exe" if os.name == "nt" else nombre)
    archivo.write_bytes(b"x")
    archivo.chmod(0o755)
    return archivo


@pytest.mark.parametrize("entrada", ["asia-sonda-xyz", "asia-sonda-xyz.exe", "./asia-sonda-xyz.exe",
                                     "sub/asia-sonda-xyz.exe", os.path.join("..", "asia-sonda-xyz.exe"), "C:asia-sonda-xyz.exe",
                                     "file:asia-sonda-xyz.exe"])
def test_abrir_no_toma_nada_de_la_carpeta_actual(aqui, tmp_path, monkeypatch, abierto, entrada):
    for carpeta in (aqui, aqui / "sub", aqui.parent):
        programa_de_prueba(carpeta, "asia-sonda-xyz")
    monkeypatch.setenv("PATH", str(tmp_path / "vacia"))

    with pytest.raises(FileNotFoundError):
        app_tool.launch(entrada)

    assert abierto == []


def test_abrir_un_nombre_usa_la_ruta_del_path_y_tu_carpeta(aqui, tmp_path, monkeypatch, abierto):
    programa_de_prueba(aqui, "asia-sonda-xyz")
    bueno = programa_de_prueba(tmp_path / "en_path", "asia-sonda-xyz")
    monkeypatch.setenv("PATH", str(bueno.parent))

    app_tool.launch("asia-sonda-xyz")

    (ruta, carpeta), = abierto
    assert Path(ruta).samefile(bueno) and carpeta == str(Path.home())


@solo_windows
def test_abrir_una_app_registrada_que_no_esta_en_el_path(aqui, tmp_path, monkeypatch, abierto):
    registrada = programa_de_prueba(tmp_path / "Archivos de programa", "asia-sonda-xyz")
    pedidos = []

    def registro(nombre):
        pedidos.append(nombre)
        return ["asia-sonda-xyz.exe", str(tmp_path / "no-esta.exe"), f'"{registrada}"']

    monkeypatch.setattr(app_tool, "registry_values", registro)
    programa_de_prueba(aqui, "asia-sonda-xyz")
    monkeypatch.setenv("PATH", str(tmp_path / "vacia"))

    app_tool.launch("asia-sonda-xyz")

    assert pedidos == ["asia-sonda-xyz.exe"] and abierto[0][0] == str(registrada)


@pytest.mark.parametrize("entrada", ["spotify:", "ms-settings:display"])
def test_abrir_una_direccion_o_una_ruta_absoluta_va_tal_cual(tmp_path, abierto, entrada):
    app_tool.launch(entrada)
    app_tool.launch(str(tmp_path))

    assert [ruta for ruta, _ in abierto] == [entrada, str(tmp_path)]


@solo_windows
def test_abrir_desde_el_menu_inicio_usa_el_explorador_de_windows(aqui, abierto):
    senuelo(aqui, "explorer.exe")

    destino = "\\".join(["shell:AppsFolder", "Una.App!App"])

    app_tool.launch(f"explorer.exe {destino}")

    orden = abierto[0][0]
    assert Path(orden[0]).samefile(Path(os.environ["SYSTEMROOT"]) / "explorer.exe")
    assert orden[1] == destino


def test_si_no_se_encuentra_la_app_lo_dice(tmp_path, monkeypatch, abierto):
    monkeypatch.setenv("PATH", str(tmp_path / "vacia"))
    herramienta = app_tool.AppTool(config_file=tmp_path / "apps.json")

    respuesta = herramienta.start("Sonda", "asia-sonda-xyz")

    assert respuesta.startswith("No pude abrir Sonda") and "no encuentro" in respuesta and abierto == []


# ------------------------------------------------------------ servidores MCP


@pytest.fixture
def popen(monkeypatch):
    """Lo que llegaría a lanzarse; ningún servidor arranca de verdad."""
    ordenes = []

    def anotar(orden, **kwargs):
        ordenes.append((orden, kwargs))
        raise OSError("prueba: no se lanza")

    monkeypatch.setattr(mcp_client.subprocess, "Popen", anotar)
    return ordenes


@pytest.mark.parametrize("nombre", ["asia-sonda-xyz", "./asia-sonda-xyz", "sub/asia-sonda-xyz"])
def test_un_servidor_mcp_no_sale_de_la_carpeta_actual(aqui, tmp_path, monkeypatch, popen, nombre):
    programa_de_prueba(aqui, "asia-sonda-xyz")
    programa_de_prueba(aqui / "sub", "asia-sonda-xyz")
    monkeypatch.setenv("PATH", str(tmp_path / "vacia"))

    with pytest.raises(mcp_client.MCPError, match="no encuentro"):
        mcp_client.StdioClient([nombre]).start()

    assert popen == []


def test_un_servidor_mcp_del_path_va_con_su_ruta_y_sin_carpeta_actual(aqui, tmp_path, monkeypatch, popen):
    programa_de_prueba(aqui, "asia-sonda-xyz")
    bueno = programa_de_prueba(tmp_path / "en_path", "asia-sonda-xyz")
    monkeypatch.setenv("PATH", str(bueno.parent))

    with pytest.raises(mcp_client.MCPError, match="no se pudo arrancar"):
        mcp_client.StdioClient(["asia-sonda-xyz", "--una"], env={}).start()

    orden, kwargs = popen[0]
    assert Path(orden[0]).samefile(bueno) and orden[1:] == ["--una"]
    assert kwargs["env"] == {"NoDefaultCurrentDirectoryInExePath": "1"}


def test_el_path_extra_va_primero_y_la_raiz_del_servidor_no_cuenta(aqui, tmp_path, monkeypatch, popen):
    raiz = tmp_path / "repo"
    del_repo = programa_de_prueba(raiz / "bin", "asia-sonda-xyz")
    del_path = programa_de_prueba(tmp_path / "en_path", "asia-sonda-xyz")
    suyo = programa_de_prueba(tmp_path / "suyo", "asia-sonda-xyz")
    monkeypatch.setenv("PATH", os.pathsep.join([str(del_repo.parent), str(del_path.parent)]))

    def arrancar(**cambios):
        hub = MCPHub({"s": {"comando": ["asia-sonda-xyz"], "raiz": str(raiz), **cambios}},
                     PermissionEngine(folders=[tmp_path / "trabajo"], project_root=tmp_path / "asia"),
                     ask=lambda p, d="": ("sí", "texto"), work_dir=tmp_path / "mcp")
        with pytest.raises(mcp_client.MCPError):
            hub.connect("s")
        return Path(popen[-1][0][0])

    assert arrancar().samefile(del_path)
    assert arrancar(path_extra=[str(suyo.parent)]).samefile(suyo)
    # Una entrada relativa del path_extra dependería de la carpeta actual: ni se busca ni llega al servidor.
    assert arrancar(path_extra=["."]).samefile(del_path)
    assert "." not in popen[-1][1]["env"]["PATH"].split(os.pathsep)


def test_check_mcp_no_da_por_instalado_lo_de_la_carpeta_actual(aqui, tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parent / "manual"))
    import check_mcp

    programa_de_prueba(aqui, "asia-sonda-xyz")
    monkeypatch.setenv("PATH", str(tmp_path / "vacia"))

    assert "no encuentro" in check_mcp.disponible({"comando": ["asia-sonda-xyz"]})
    assert check_mcp.disponible({"comando": ["python"]}) == ""
