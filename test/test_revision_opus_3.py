"""Tercera revisión de Opus: la configuración de git de un repo ajeno no ejecuta nada, los enlaces duros a un
protegido, los argumentos que cmd.exe interpretaría, el proyecto entero fuera de la búsqueda y lo que la
pregunta de las pruebas de M dice que lanza."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from core import delegar, paths, programas, project_history
from core.laboratorio import adaptadores as A
from core.maraton import runner
from core.mcp import client as mcp_client
from core.permissions import LIBRE, PROHIBIDO, PermissionEngine, Request
from tools import run_command

solo_windows = pytest.mark.skipif(os.name != "nt", reason="el caso es de Windows")
SI = lambda pregunta, detalle: ("sí", "texto")


def git(repo, *args, entrada=None):
    return subprocess.run([programas.git(), "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c",
                           "commit.gpgsign=false", *args], input=entrada, capture_output=True, text=True,
                          check=True).stdout.strip()


def repo_nuevo(carpeta: Path) -> Path:
    carpeta.mkdir(parents=True)
    git(carpeta, "init", "-q", "-b", "main")
    (carpeta / "a.txt").write_text("a\n", encoding="utf-8")
    git(carpeta, "add", "-A")
    git(carpeta, "commit", "-q", "-m", "el primero")
    return carpeta


def senuelo(tmp_path) -> tuple[str, Path]:
    """Una orden para la configuración de git (la corre su sh) que solo deja una marca."""
    marca = tmp_path / "corrio.txt"
    guion = tmp_path / "senuelo.sh"
    guion.write_bytes(f"#!/bin/sh\necho x > '{marca.as_posix()}'\ncat\n".encode())
    guion.chmod(0o755)
    return f"sh '{guion.as_posix()}'", marca


# ------------------------------------------------------------ 1: el historial


def commit_firmado(repo: Path):
    """Un commit con gpgsig: con log.showSignature, git lanza gpg.program para comprobarlo."""
    crudo = git(repo, "cat-file", "commit", "HEAD")
    cabeza, _, mensaje = crudo.partition("\n\n")
    firmado = (cabeza + "\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n abcd\n -----END PGP SIGNATURE-----\n\n"
               + mensaje + "\n")
    sha = subprocess.run([programas.git(), "-C", str(repo), "hash-object", "-t", "commit", "-w", "--stdin"],
                         input=firmado.encode(), capture_output=True, check=True).stdout.decode().strip()
    git(repo, "update-ref", "HEAD", sha)


def test_el_historial_no_corre_el_gpg_del_repo(tmp_path):
    repo = repo_nuevo(tmp_path / "ajeno")
    commit_firmado(repo)
    programa = tmp_path / "gpg-falso"
    marca = tmp_path / "corrio.txt"
    if os.name == "nt":
        programa = tmp_path / "gpg-falso.cmd"
        programa.write_text(f'@echo x> "{marca}"\r\n', encoding="utf-8")
    else:
        programa.write_text(f"#!/bin/sh\necho x > '{marca}'\n", encoding="utf-8")
        programa.chmod(0o755)
    git(repo, "config", "log.showSignature", "true")
    git(repo, "config", "gpg.program", programa.as_posix())
    git(repo, "log", "-1")
    assert marca.exists(), "el señuelo tiene que correr con un git log normal"
    marca.unlink()

    assert "el primero" in project_history.recent_commits(repo)

    assert not marca.exists()


# ------------------------------------------------------------ 2 y 3: el delegado


@pytest.mark.parametrize("clave", ["filter.x.clean", "filter.x.smudge", "filter.x.process", "diff.x.textconv",
                                   "merge.x.driver", "core.sshCommand", "gpg.ssh.program", "credential.helper",
                                   "include.path", "includeIf.onbranch:asia/**.path"])
def test_no_se_delega_un_repo_cuya_configuracion_ejecuta_programas(tmp_path, clave):
    repo = repo_nuevo(tmp_path / "ajeno")
    git(repo, "config", clave, "algo")

    limpio, mensaje = delegar.estado_limpio(repo)

    assert not limpio and "ejecuta programas" in mensaje and clave.split(".")[0].lower() in mensaje.lower()


def test_el_filtro_del_repo_no_llega_a_correr(tmp_path):
    repo = repo_nuevo(tmp_path / "ajeno")
    orden, marca = senuelo(tmp_path)
    git(repo, "config", "filter.x.clean", orden)
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "attributes").write_text("* filter=x\n", encoding="utf-8")
    (repo / "a.txt").write_text("a\n", encoding="utf-8")      # git status tiene que volver a mirarlo
    os.utime(repo / "a.txt", (1, 1))

    assert not delegar.estado_limpio(repo)[0]
    assert not marca.exists()


def test_una_configuracion_normal_se_delega(tmp_path):
    repo = repo_nuevo(tmp_path / "mio")
    git(repo, "config", "core.ignorecase", "true")
    git(repo, "config", "remote.origin.url", "https://example.invalid/r.git")

    assert delegar.estado_limpio(repo) == (True, "")


def test_el_git_del_delegado_no_lee_la_configuracion_dejada_en_temp(tmp_path, monkeypatch):
    temp = tmp_path / "temp"
    temp.mkdir()
    (temp / ".gitconfig").write_text("[asia]\n\tplantada = si\n", encoding="utf-8")
    monkeypatch.setattr(delegar.tempfile, "tempdir", str(temp))
    repo = repo_nuevo(tmp_path / "mio")

    assert delegar.git(repo, "config", "--get", "asia.plantada", check=False) == ""


# ------------------------------------------------------------ 4: enlaces duros


@pytest.fixture
def proyecto(tmp_path):
    raiz = tmp_path / "asia"
    (raiz / "config").mkdir(parents=True)
    (raiz / "memory").mkdir()
    (raiz / "config" / "settings.json").write_text("{}", encoding="utf-8")
    (raiz / "memory" / "perfil.json").write_text("{}", encoding="utf-8")
    (raiz / ".env").write_text("X=1", encoding="utf-8")
    return raiz, PermissionEngine(folders=[raiz], project_root=raiz)


def decision(engine, accion, ruta):
    return engine.check(Request("archivo", accion, str(ruta)))


@pytest.mark.parametrize("protegido", ["config/settings.json", ".env"])
def test_no_se_lee_un_secreto_por_un_enlace_duro(proyecto, protegido):
    raiz, engine = proyecto
    os.link(raiz / protegido, raiz / "inocente.txt")

    hecho = decision(engine, "leer", raiz / "inocente.txt")

    assert hecho.efecto == PROHIBIDO and "enlazado" in hecho.motivo


def test_no_se_lee_la_sesion_del_delegado_por_un_enlace_duro(proyecto):
    raiz, engine = proyecto
    sesion = Path(paths.DELEGATE_SESSION_DIR) / "home"
    sesion.mkdir(parents=True)
    (sesion / "token.txt").write_text("t", encoding="utf-8")
    os.link(sesion / "token.txt", raiz / "inocente.txt")

    assert decision(engine, "leer", raiz / "inocente.txt").efecto == PROHIBIDO


def test_no_se_escribe_la_memoria_por_un_enlace_duro(proyecto):
    raiz, engine = proyecto
    os.link(raiz / "memory" / "perfil.json", raiz / "inocente.txt")

    assert decision(engine, "escribir", raiz / "inocente.txt").efecto == PROHIBIDO
    # Leer la memoria por su nombre no está prohibido: por el enlace tampoco.
    assert decision(engine, "leer", raiz / "inocente.txt").efecto == LIBRE


def test_un_enlace_duro_entre_archivos_comunes_vale(proyecto):
    raiz, engine = proyecto
    (raiz / "uno.txt").write_text("x", encoding="utf-8")
    os.link(raiz / "uno.txt", raiz / "dos.txt")

    assert decision(engine, "leer", raiz / "dos.txt").efecto == LIBRE


# ------------------------------------------------------------ 6: .cmd y .bat


def atajo(carpeta: Path, nombre: str) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = carpeta / f"{nombre}.cmd"
    archivo.write_text("@echo hecho\r\n", encoding="utf-8")
    return archivo


@solo_windows
@pytest.mark.parametrize("argumento", ["a&whoami", "%PATH%", "a|b", "x>salida"])
def test_run_command_no_pasa_a_un_cmd_lo_que_cmd_interpretaria(tmp_path, monkeypatch, argumento):
    atajo(tmp_path / "en_path", "asia-sonda-xyz")
    monkeypatch.setenv("PATH", str(tmp_path / "en_path"))
    lanzados = []
    monkeypatch.setattr(run_command, "_correr", lambda *a: lanzados.append(a))
    trabajo = tmp_path / "trabajo"
    trabajo.mkdir()
    engine = PermissionEngine(folders=[trabajo], project_root=tmp_path / "asia")

    hecho = run_command.ejecutar(f'asia-sonda-xyz "{argumento}"', engine, trabajo, ask=SI)

    assert hecho.codigo is None and "cmd.exe" in hecho.motivo and lanzados == []


@solo_windows
def test_un_servidor_mcp_cmd_con_argumentos_peligrosos_no_arranca(tmp_path, monkeypatch):
    lanzados = []
    monkeypatch.setattr(mcp_client.subprocess, "Popen", lambda *a, **k: lanzados.append(a))

    with pytest.raises(mcp_client.MCPError, match="cmd.exe"):
        mcp_client.StdioClient([str(atajo(tmp_path, "srv")), "a&whoami"]).start()

    assert lanzados == []


@solo_windows
def test_argumentos_normales_de_un_cmd_o_de_un_exe_valen():
    assert not programas.argumentos_para_cmd(["C:/x/npx.cmd", "-y", "paquete@1.2.3", "C:/mi carpeta (x)"])
    assert not programas.argumentos_para_cmd(["C:/x/git.exe", "a&b"])
    assert programas.argumentos_para_cmd(["C:/x/NPX.CMD. ", "a&b"])


# ------------------------------------------------------------ 7: desde una subcarpeta


def test_desde_una_subcarpeta_tampoco_vale_nada_del_proyecto(tmp_path, monkeypatch):
    raiz = tmp_path / "ajeno"
    (raiz / ".git").mkdir(parents=True)
    (raiz / "sub").mkdir()
    plantado = raiz / "bin" / ("asia-sonda-xyz.cmd" if os.name == "nt" else "asia-sonda-xyz")
    plantado.parent.mkdir()
    plantado.write_text("x", encoding="utf-8")
    plantado.chmod(0o755)
    monkeypatch.setenv("PATH", str(plantado.parent))

    assert programas.raiz_del_proyecto(raiz / "sub") == raiz
    assert run_command._argumentos(["asia-sonda-xyz"], raiz / "sub") is None
    sonda = A.Adaptador("sonda", "asia-sonda-xyz", lambda s, r: [], ejecutable="asia-sonda-xyz")
    assert not sonda.instalada(raiz / "sub") and sonda.instalada()


def test_una_carpeta_personal_con_git_no_es_el_proyecto(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    (tmp_path / "trabajo").mkdir()
    monkeypatch.setattr(programas.Path, "home", classmethod(lambda cls: tmp_path))

    assert programas.raiz_del_proyecto(tmp_path / "trabajo") == tmp_path / "trabajo"


# ------------------------------------------------------------ 8: lo que M dice que lanza


def test_un_comando_de_pruebas_relativo_no_se_lanza_y_la_pregunta_nombra_el_programa(tmp_path, monkeypatch):
    preguntas = []

    def no(pregunta, detalle=""):
        preguntas.append(pregunta + " " + detalle)
        return "no", "texto"

    def crear(comando):
        return runner.Marathon(tmp_path / "sb", builder=None, ask=no, test_command=comando, log=lambda *a: None,
                               engine=PermissionEngine(folders=[tmp_path], project_root=tmp_path / "asia",
                                                       audit_path=tmp_path / "bitacora.jsonl"))

    m = crear(["./run.bat"])
    assert m._test_program("./run.bat") is None
    bien, salida = m.run_tests()
    assert not bien and "no encuentro" in salida and preguntas == []

    bien, _ = crear([programas.git(), "--version"]).run_tests()
    assert not bien and "git" in preguntas[-1] and "python --version" not in preguntas[-1]
