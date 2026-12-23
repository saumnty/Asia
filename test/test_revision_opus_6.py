"""Sexta revisión de Opus (sobre los 3 puntos de B7 y lo que salió al probar las herramientas reales)."""
import os
import subprocess
from datetime import datetime

import pytest

from core.laboratorio import adaptadores as lab
from core.laboratorio import reporte
from core.mcp.client import MCPError
from core.mcp.tools import MCPHub, revision_values
from core.permissions import LIBRE, PROHIBIDO, PermissionEngine, Request, Rule, enlaces
from test_b7_pendientes import crear, motor, raiz  # noqa: F401  (raiz es un fixture)


@pytest.fixture
def mcp(raiz, tmp_path):
    llamadas, preguntas = [], []
    # La puerta de git solo deja pasar un repositorio auditado: uno vacío, para que lo probado sea la defensa de cada
    # prueba y no la puerta.
    subprocess.run(["git", "-C", str(raiz), "init", "-q", "-b", "main"], check=True, capture_output=True)

    class Cliente:
        def call_tool(self, tool, arguments):
            llamadas.append(arguments)
            return {"content": [{"type": "text", "text": "ok"}]}

    def ask(pregunta, detalle=""):
        preguntas.append(pregunta)
        return "sí", "texto"

    engine = PermissionEngine(folders=[raiz], project_root=tmp_path / "asia", audit_path=tmp_path / "b.jsonl",
                              config_path=tmp_path / "permisos.json")
    hub = MCPHub({"git": {"comando": ["x"], "raiz": str(raiz),
                          "herramientas": {"git_diff": "leer", "git_show": "leer"}}},
                 engine, ask=ask, audit_path=tmp_path / "mcp.jsonl", work_dir=tmp_path / "mcp")
    hub.tools["git"] = {"git_diff": {}, "git_show": {}}
    hub.connect = lambda nombre: Cliente()
    return hub, llamadas, preguntas


@pytest.mark.parametrize("target", ["HEAD:.env..HEAD:LICENSE", "HEAD:LICENSE...main:claves/id_rsa", "HEAD:.env",
                                    "HEAD:a.py..HEAD:.ssh/config"])
def test_un_diff_de_blobs_con_un_secreto_no_pasa_ni_pregunta(mcp, raiz, target):
    hub, llamadas, preguntas = mcp

    hecho = hub.call("git", "git_diff", {"repo_path": str(raiz), "target": target})

    assert not hecho.permitido and llamadas == [] and preguntas == []


@pytest.mark.parametrize("target", ["main", "main..rama", "HEAD~2", "HEAD:a.py..HEAD:b.py"])
def test_un_diff_normal_sigue_libre(mcp, raiz, target):
    hub, llamadas, preguntas = mcp
    # Las revisiones sin ruta tienen que existir y ser commits (un blob se niega): tres commits vacíos y una rama.
    for _ in range(3):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-C",
                        str(raiz), "commit", "-q", "--allow-empty", "-m", "x"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(raiz), "branch", "rama"], check=True, capture_output=True)

    assert hub.call("git", "git_diff", {"repo_path": str(raiz), "target": target}).permitido
    assert preguntas == [] and len(llamadas) == 1


def test_el_target_de_otra_herramienta_sigue_siendo_una_ruta(raiz):
    assert revision_values({"target": "HEAD:.env"}) == {}
    assert revision_values({"repo_path": str(raiz), "target": "C:\\carpeta\\nota.md"}) == {}
    assert revision_values({"revision": "HEAD:../x"}) == {"HEAD:../x": ["../x"]}


def test_una_revision_cuya_ruta_pasa_por_un_enlace_no_pasa(mcp, raiz):
    """Con una unión "k/.ssh" que lleve a otra carpeta, el motor juzgaría el destino y git enseñaría el archivo
    guardado como k/.ssh/id."""
    hub, llamadas, _ = mcp
    crear(raiz / "plano" / "id")
    (raiz / "k").mkdir()
    try:
        (raiz / "k" / ".ssh").symlink_to(raiz / "plano", target_is_directory=True)
    except OSError:
        pytest.importorskip("_winapi").CreateJunction(str(raiz / "plano"), str(raiz / "k" / ".ssh"))

    hecho = hub.call("git", "git_show", {"repo_path": str(raiz), "revision": "HEAD:k/.ssh/id"})

    assert not hecho.permitido and "enlace" in hecho.mensaje and llamadas == []


def test_el_error_del_servidor_mcp_dice_como_permitir_el_suyo(raiz, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "")
    hub = MCPHub({"s": {"comando": ["no-existe-xyz"]}}, PermissionEngine(folders=[raiz]),
                 ask=lambda p, d="": ("sí", "texto"), work_dir=tmp_path / "mcp")

    with pytest.raises(MCPError, match="path_extra"):
        hub.connect("s")


def test_si_no_se_saben_los_nombres_no_se_dice_que_sea_un_protegido(raiz, tmp_path, monkeypatch):
    os.link(crear(raiz / "nota.md"), raiz / "otra.md")
    monkeypatch.setattr(enlaces, "otros_nombres", lambda ruta, carpetas=(): None)

    hecho = motor(raiz, tmp_path).check(Request("archivo", "leer", str(raiz / "otra.md")))

    assert hecho.efecto == PROHIBIDO and "no pude saber" in hecho.motivo
    assert motor(raiz, tmp_path, rules=[Rule("t", LIBRE, "*", "*", "*", "")]).forbidden(
        Request("archivo", "escribir", str(raiz / "otra.md"))) is not None      # el camino de 1.0


def test_fuera_de_windows_una_carpeta_que_no_se_abre_es_no_saber(raiz, monkeypatch):
    os.link(crear(raiz / "uno.txt"), raiz / "dos.txt")
    monkeypatch.setattr(enlaces, "WINDOWS", False)

    def walk(carpeta, onerror=None):
        onerror(PermissionError(13, "sin acceso"))
        yield from ()

    monkeypatch.setattr(enlaces.os, "walk", walk)

    assert enlaces.otros_nombres((raiz / "uno.txt").resolve(), [raiz]) is None


def test_el_informe_dice_que_carpetas_no_miro_y_que_el_repo_tiene_sus_exclusiones(raiz, tmp_path):
    for relativa in (".venv/x.py", "src/node_modules/conf.py", "src/venv/oculto.py", "core/__pycache__/a.pyc",
                     ".claude/worktrees/c/a.py", "src/app.py", ".venv/pyvenv.cfg"):
        crear(raiz / relativa)

    excluidas = lab.carpetas_excluidas(raiz)
    texto = reporte.texto_reporte(reporte.Informe(raiz, excluidas=excluidas), datetime(2026, 11, 30))

    assert sorted(excluidas) == [".claude/worktrees", ".venv", "src/node_modules"]      # src/venv no es un entorno
    assert "src/node_modules" in texto and "src/venv" not in texto and "lo que el repo se perdona no aparece" in texto
    assert lab.carpetas_excluidas(raiz, tope=2)[-1] == "y más"
