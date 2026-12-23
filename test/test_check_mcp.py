"""B5: test/manual/check_mcp.py contra el servidor grabado. Sin instalar ni descargar nada."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
FALSO = RAIZ / "test" / "data" / "mcp_git_falso.py"
spec = importlib.util.spec_from_file_location("check_mcp", RAIZ / "test" / "manual" / "check_mcp.py")
check_mcp = importlib.util.module_from_spec(spec)
sys.modules["check_mcp"] = check_mcp
spec.loader.exec_module(check_mcp)


@pytest.fixture
def config(tmp_path, monkeypatch):
    from core import paths

    repo = tmp_path / "repo"
    repo.mkdir()
    # La puerta de git solo deja pasar un repositorio auditado: uno de juguete, vacío y sin secretos.
    subprocess.run(["git", "-C", str(repo), "init", "-q", "-b", "main"], check=True, capture_output=True)
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "data")
    monkeypatch.chdir(repo)          # el de juguete es tu carpeta de trabajo

    def crear(**cambios):
        server = json.loads((RAIZ / "docs" / "ejemplos" / "mcp_git.json").read_text(encoding="utf-8"))
        server = {**server["mcp_servers"]["git"], "comando": ["python", str(FALSO)], "raiz": str(repo), **cambios}
        ruta = tmp_path / "mcp.json"
        ruta.write_text(json.dumps({"mcp_servers": {"git": server}}), encoding="utf-8")
        return str(ruta)

    return crear


@pytest.mark.parametrize("respuesta", ["sí", "no"])
def test_recorrido_completo_con_el_servidor_grabado(config, capsys, respuesta):
    preguntas = []

    def ask(pregunta, detalle=""):
        if "¿Arranco el servidor MCP" in pregunta:           # arrancar el servidor se pregunta antes de todo; aquí siempre sí
            return "sí", "texto"

        preguntas.append(pregunta)
        return respuesta, "texto"

    assert check_mcp.main(["--config", config()], ask=ask) == 0

    salida = capsys.readouterr().out
    assert salida.count("OK ") == 4 and "MAL" not in salida
    assert len(preguntas) >= 1 and all("git_status" not in p for p in preguntas)


def test_si_la_lectura_pregunta_no_pasa(config, capsys):
    herramientas = {"git_status": "escribir", "git_create_branch": "crear"}

    assert check_mcp.main(["--config", config(herramientas=herramientas)], ask=lambda p, d="": ("sí", "texto")) == 1
    assert "MAL lectura libre" in capsys.readouterr().out


@pytest.mark.parametrize("cambios, texto", [
    ({"comando": ["no-existe-este-programa"]}, "no encuentro"),
    ({"comando": ["uvx", "mcp-server-git==VERSION"]}, "VERSION"),
])
def test_si_falta_el_servidor_no_instala_nada(config, capsys, cambios, texto):
    assert check_mcp.main(["--config", config(**cambios)], ask=lambda p, d="": None) == 2
    salida = capsys.readouterr().out
    assert texto in salida and "No instalo nada" in salida


def test_un_servidor_que_no_esta_en_la_lista(config, capsys):
    assert check_mcp.main(["--config", config(), "--servidor", "github"]) == 2
    assert "no está en mcp_servers" in capsys.readouterr().out


@pytest.mark.parametrize("respuesta, codigo", [("sí", 0), ("no", 1)])
def test_un_repo_fuera_de_tus_carpetas_pregunta_antes_de_leer(config, capsys, tmp_path, monkeypatch, respuesta, codigo):
    ruta = config()
    otra = tmp_path / "mi_carpeta"
    otra.mkdir()
    monkeypatch.chdir(otra)
    preguntas = []

    def ask(pregunta, detalle=""):
        preguntas.append(pregunta)
        return respuesta, "texto"

    assert check_mcp.main(["--config", ruta], ask=ask) == codigo
    assert preguntas
    assert ("OK  lectura preguntada" in capsys.readouterr().out) == (respuesta == "sí")
