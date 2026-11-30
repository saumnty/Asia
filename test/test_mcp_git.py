"""B5: la configuración de ejemplo para mcp-server-git contra un servidor grabado (test/data/mcp_git_falso.py):
lectura libre dentro del repositorio, escritura preguntada, y repo_path y files pasan por las políticas."""
import json
from pathlib import Path

import pytest

from core import paths
from core.mcp import MCPHub, validate_servers
from core.permissions import PermissionEngine, audit

RAIZ = Path(__file__).resolve().parents[1]
EJEMPLO = RAIZ / "docs" / "ejemplos" / "mcp_git.json"
FALSO = RAIZ / "test" / "data" / "mcp_git_falso.py"


def ejemplo():
    return json.loads(EJEMPLO.read_text(encoding="utf-8"))["mcp_servers"]


@pytest.fixture
def repo(tmp_path):
    carpeta = tmp_path / "repo"
    carpeta.mkdir()
    (carpeta / "a.py").write_text("A = 1\n", encoding="utf-8")
    return carpeta


@pytest.fixture
def entorno(tmp_path, repo):
    preguntas, hubs = [], []

    def crear(respuesta="sí"):
        def ask(pregunta, detalle=""):
            preguntas.append((pregunta, detalle))
            return None if respuesta is None else (respuesta, "texto")

        server = {**ejemplo()["git"], "comando": ["python", str(FALSO)], "raiz": str(repo)}
        engine = PermissionEngine(folders=[repo], project_root=tmp_path / "asia")
        hub = MCPHub({"git": server}, engine, ask=ask, work_dir=tmp_path / "mcp")
        hubs.append(hub)
        return hub

    yield crear, preguntas
    for hub in hubs:
        hub.close()


# git_merge y git_remote salieron al probar el paquete real (mcp-server-git 2026.11.27).
def test_la_configuracion_de_ejemplo_es_valida_y_no_esta_encendida():
    assert validate_servers(ejemplo()) == []
    defaults = json.loads((RAIZ / "config" / "defaults.json").read_text(encoding="utf-8"))
    assert defaults["mcp_servers"] == {}
    escrituras = {t for t, c in ejemplo()["git"]["herramientas"].items() if c != "leer"}
    assert escrituras == {"git_add", "git_commit", "git_checkout", "git_create_branch", "git_reset", "git_merge"}


def test_leer_dentro_es_libre(entorno, repo):
    crear, preguntas = entorno
    resultado = crear().call("git", "git_status", {"repo_path": str(repo)})

    assert resultado.permitido and "working tree clean" in resultado.texto and preguntas == []


@pytest.mark.parametrize("clave", ["repo_path", "repository", "repo"])
def test_leer_un_repositorio_de_fuera_pregunta(entorno, tmp_path, clave):
    crear, preguntas = entorno
    fuera = tmp_path / "otro_repo"
    fuera.mkdir()

    resultado = crear(None).call("git", "git_log", {clave: str(fuera)})

    assert not resultado.permitido and resultado.texto == "" and len(preguntas) == 1


@pytest.mark.parametrize("herramienta", ["git_commit", "git_add", "git_create_branch", "git_reset", "git_checkout"])
def test_escribir_pregunta_y_un_no_no_llama(entorno, repo, herramienta):
    crear, preguntas = entorno

    resultado = crear("no").call("git", herramienta, {"repo_path": str(repo)})

    assert not resultado.permitido and resultado.texto == ""
    assert len(preguntas) == 1 and f"herramienta {herramienta}" in preguntas[0][1]


def test_git_add_de_un_env_lo_para_la_politica(entorno, repo):
    crear, _ = entorno

    resultado = crear("sí").call("git", "git_add", {"repo_path": str(repo), "files": ["a.py", ".env"]})

    assert not resultado.permitido and ".env" in resultado.mensaje
    assert any(e["regla"] == "secretos" for e in audit.recent_entries(limit=0))


def test_las_rutas_de_files_cuelgan_del_repositorio(entorno, repo):
    crear, preguntas = entorno
    sub = repo / "sub"
    sub.mkdir()

    resultado = crear("sí").call("git", "git_add", {"repo_path": "sub", "files": ["../../fuera.txt"]})

    assert resultado.permitido
    rutas = [p for p, _ in preguntas]
    assert any("fuera.txt" in p for p in rutas)          # sale del repositorio: se pregunta por esa ruta


def test_una_clave_en_el_resultado_no_se_muestra(entorno, repo):
    crear, _ = entorno

    resultado = crear().call("git", "git_show", {"repo_path": str(repo), "revision": "HEAD"})

    assert resultado.permitido and "ghp_" not in resultado.texto


def test_cada_llamada_queda_en_la_bitacora_sin_argumentos(entorno, repo):
    crear, _ = entorno
    hub = crear("no")
    hub.call("git", "git_status", {"repo_path": str(repo)})
    hub.call("git", "git_commit", {"repo_path": str(repo), "message": "mensaje secreto"})

    lineas = paths.MCP_AUDIT_FILE.read_text(encoding="utf-8")

    assert len(lineas.splitlines()) == 2 and "mensaje secreto" not in lineas


@pytest.mark.parametrize("revision", ["HEAD:.env", "HEAD:./.env", "main~1:claves/id_rsa", "HEAD:~/x"])
def test_git_show_de_un_secreto_del_historial_no_pasa(entorno, repo, revision):
    crear, _ = entorno

    resultado = crear().call("git", "git_show", {"repo_path": str(repo), "revision": revision})

    assert not resultado.permitido and resultado.texto == ""


def test_la_ruta_de_una_revision_se_juzga_desde_la_raiz_del_repo(entorno, repo, tmp_path):
    """Con repo_path en una subcarpeta, git sigue contando "HEAD:config/settings.json" desde la raíz."""
    crear, _ = entorno
    (repo / ".git").mkdir()
    (repo / "config").mkdir()
    hub = crear()
    hub.engine.project_root = repo

    resultado = hub.call("git", "git_show", {"repo_path": str(repo / "config"), "revision": "HEAD:config/settings.json"})

    assert not resultado.permitido and resultado.texto == ""


@pytest.mark.parametrize("revision", ["HEAD", "HEAD:a.py", "HEAD:"])
def test_una_revision_normal_sigue_libre(entorno, repo, revision):
    crear, preguntas = entorno

    resultado = crear().call("git", "git_show", {"repo_path": str(repo), "revision": revision})

    assert resultado.permitido and preguntas == []
