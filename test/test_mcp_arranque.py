"""Lote 21-dic (red sin sí) · MCP: el servidor no se arranca sin tu sí (ni una consulta de herramientas)."""
import pytest

from core.mcp import MCPError, MCPHub
from core.mcp import tools as mcp_tools
from core.permissions import PermissionEngine


class ClienteFalso:
    arrancados = 0

    def __init__(self, comando, cwd=None, env=None):
        pass

    def start(self):
        ClienteFalso.arrancados += 1
        return self

    def list_tools(self):
        return [{"name": "leer_nota"}]

    def close(self):
        pass


@pytest.fixture(autouse=True)
def falso(monkeypatch):
    ClienteFalso.arrancados = 0
    monkeypatch.setattr(mcp_tools, "StdioClient", ClienteFalso)
    monkeypatch.setattr(mcp_tools, "program_path", lambda *a, **k: "programa")


def hub(tmp_path, ask, **server):
    config = {"notas": {"comando": ["python", "servidor.py"], "raiz": str(tmp_path), "herramientas": {"leer_nota": "leer"}, **server}}
    return MCPHub(config, PermissionEngine(folders=[tmp_path], project_root=tmp_path / "asia"), ask=ask, work_dir=tmp_path / "mcp")


class Preguntas:
    def __init__(self, respuesta):
        self.respuesta, self.hechas = respuesta, []

    def __call__(self, pregunta, detalle=""):
        self.hechas.append((pregunta, detalle))
        return self.respuesta, "texto"


def test_sin_ask_o_con_no_no_se_arranca_nada(tmp_path):
    for ask in (None, Preguntas("no")):
        h = hub(tmp_path, ask)
        with pytest.raises(MCPError, match="no arranqué"):
            h.list_tools("notas")
        r = h.call("notas", "leer_nota", {})
        assert r.permitido is False and "no arranqué" in r.mensaje
        assert ClienteFalso.arrancados == 0


def test_con_si_arranca_una_vez_y_la_pregunta_dice_que_es_el_servidor(tmp_path):
    ask = Preguntas("sí")
    h = hub(tmp_path, ask)
    h.list_tools("notas")
    h.list_tools("notas")
    assert ClienteFalso.arrancados == 1 and ask.hechas[0][0].endswith("¿Arranco el servidor MCP «notas»?")
    assert "python servidor.py" in ask.hechas[0][1]


def test_un_servidor_remoto_lo_dice_en_la_pregunta(tmp_path):
    ask = Preguntas("sí")
    hub(tmp_path, ask, remoto=True).list_tools("notas")
    assert "remoto" in ask.hechas[0][0] and "sale a la red" in ask.hechas[0][0]


def test_call_sin_si_devuelve_permiso_negado_y_no_lanza_nada(tmp_path):
    h = hub(tmp_path, Preguntas("no"))
    r = h.call("notas", "leer_nota", {})
    assert r.permitido is False and "permiso negado" in r.mensaje
    assert ClienteFalso.arrancados == 0


def test_un_siempre_no_deja_arrancar_sin_preguntar_otra_vez(tmp_path):
    ask = Preguntas("sí, siempre")
    hub(tmp_path, ask).list_tools("notas")
    h2 = hub(tmp_path, Preguntas("no"))
    with pytest.raises(MCPError):
        h2.list_tools("notas")


def test_el_servidor_de_archivos_que_trae_asia_no_pregunta_por_arrancar(tmp_path):
    h = MCPHub({"archivos": mcp_tools.files_server(tmp_path)}, PermissionEngine(folders=[tmp_path], project_root=tmp_path / "asia"),
               ask=Preguntas("no"), work_dir=tmp_path / "mcp")
    h.list_tools("archivos")
    assert ClienteFalso.arrancados == 1


def test_el_mismo_comando_pero_remoto_si_pregunta(tmp_path):
    h = MCPHub({"archivos": {**mcp_tools.files_server(tmp_path), "remoto": True}},
               PermissionEngine(folders=[tmp_path], project_root=tmp_path / "asia"), ask=Preguntas("no"), work_dir=tmp_path / "mcp")
    with pytest.raises(MCPError):
        h.list_tools("archivos")
