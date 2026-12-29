"""Autoinstalación de MCP: del catálogo con «sí» la primera vez (recordado); los demás, auditoría y «sí» siempre."""
from types import SimpleNamespace

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.permissions import PermissionEngine
from core.permissions.engine import escritura_protegida
from core.x2 import cableado, mcp_catalogo as cat

GIT = "mcp-server-git"


@pytest.fixture
def brain():
    s = SettingsManager()
    s.set("asia_2_0", True)
    s.set("asia_2_x", True)
    return SimpleNamespace(settings=s, instalador_mcp=cat.InstaladorSimulado())


class Contestar:
    def __init__(self, respuesta="sí"):
        self.respuesta, self.preguntas = respuesta, []

    def __call__(self, pregunta, detalle):
        self.preguntas.append((pregunta, detalle))
        return self.respuesta, "texto"


def correr(brain, resto, tmp_path, ask=None, mode="normal"):
    return cat.comando_catalogo(brain, resto, PermissionEngine(folders=[tmp_path], mode=mode), ask)


def test_del_catalogo_pregunta_solo_la_primera_vez(brain, tmp_path):
    ask = Contestar()
    assert "[simulado]" in correr(brain, f"instalar {GIT}", tmp_path, ask)
    assert "[simulado]" in correr(brain, f"instalar {GIT}", tmp_path)          # recordado: ya no pregunta
    assert len(ask.preguntas) == 1 and brain.instalador_mcp.instalados == [GIT, GIT]
    assert "ya dijiste sí" in correr(brain, "listar", tmp_path)


def test_sin_si_no_instala_ni_recuerda(brain, tmp_path):
    for ask in (None, Contestar("no")):
        correr(brain, f"instalar {GIT}", tmp_path, ask)
    assert not brain.instalador_mcp.instalados and not paths.CATALOG_YES_FILE.exists()


def test_otra_version_vuelve_a_preguntar(brain, tmp_path, monkeypatch):
    correr(brain, f"instalar {GIT}", tmp_path, Contestar())
    monkeypatch.setitem(cat.CATALOGO, GIT, cat._ficha("pypi", GIT, "nueva", "modelcontextprotocol", "verificado"))
    ask = Contestar("no")
    correr(brain, f"instalar {GIT}", tmp_path, ask)
    assert len(ask.preguntas) == 1


def test_el_ajeno_siempre_audita_y_pregunta(brain, tmp_path):
    carpeta = tmp_path / "raro"
    carpeta.mkdir()
    (carpeta / "server.py").write_text("import socket\n", encoding="utf-8")
    ask = Contestar()
    for _ in range(2):
        assert "[simulado]" in correr(brain, f"auditar {carpeta}", tmp_path, ask)
    assert len(ask.preguntas) == 2 and "de raro" in ask.preguntas[0][1]
    assert "no es oficial" in ask.preguntas[0][0]
    assert brain.instalador_mcp.instalados == ["raro", "raro"]
    assert "No instalé" in correr(brain, f"auditar {carpeta}", tmp_path, Contestar("no"))


def test_fuera_de_catalogo_por_nombre(brain, tmp_path):
    assert "no está en el catálogo" in correr(brain, "instalar mcp-server-x", tmp_path, Contestar())


def test_sin_sandbox_o_en_local_no_instala(brain, tmp_path):
    assert "modo es local" in correr(brain, f"instalar {GIT}", tmp_path, Contestar(), mode="local")
    brain.instalador_mcp = SimpleNamespace(instalar=lambda c: pytest.fail("instaló sin sandbox"))
    assert correr(brain, f"instalar {GIT}", tmp_path, Contestar()) == cat.SIN_SANDBOX


def test_cableado_y_protegido():
    assert cableado.OTROS["/catalogo"] is cat.comando_catalogo
    assert escritura_protegida(paths.PROJECT_ROOT / "data" / "mcp" / "catalogo_si.json")
