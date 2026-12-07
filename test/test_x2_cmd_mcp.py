"""2.x: /mcp consulta la política antes de usar un servidor nuevo. No se lanza ningún servidor ni se instala nada."""
import pytest

from core.comandos2 import Comandos2
from core.permissions import PermissionEngine
from core.x2 import mcp_autorizar, mcp_politica

SERVIDOR = {"comando": ["mi-servidor.exe", "--repo", "x"], "herramientas": {"ver": "leer"}}
OFICIAL = {"comando": ["node.exe", "@modelcontextprotocol/server-git"],
           "paquete": {"origen": "npm", "nombre": "@modelcontextprotocol/server-git", "version": "1", "hash": "abc",
                       "editor": "@modelcontextprotocol", "ejecuta_al_instalar": False}}


def si(p, d):
    return "sí", "texto"


def no(p, d):
    return "no", "texto"


def comandos(tmp_path, servidor=SERVIDOR, ask=si, **ajustes):
    settings = {"asia_2_0": True, "asia_2_x": True, "mcp_servers": {"mio": dict(servidor)}, **ajustes}
    engine = PermissionEngine(folders=[tmp_path])
    return Comandos2(engine, settings=settings, ask=ask, mcp_autorizados=tmp_path / "autorizados.json")


def prohibir_lanzar(monkeypatch):
    def lanzar(self, name):
        raise AssertionError(f"no debía lanzar {name}")

    monkeypatch.setattr("core.mcp.tools.MCPHub.connect", lanzar)


def test_sin_autorizar_no_se_lanza(tmp_path, monkeypatch):
    c = comandos(tmp_path)
    assert c._hub().servers.keys() == {"archivos"}
    assert c.handle("/mcp usar mio ver") == "mio está sin autorizar: /mcp autorizar mio"
    assert c.handle("/mcp politica mio").startswith("mio: pedir")


def test_con_si_queda_autorizado_y_un_cambio_lo_invalida(tmp_path):
    c = comandos(tmp_path)
    assert c.handle("/mcp autorizar mio").startswith("Autorizado «mio»")
    assert "mio" in c._hub().servers

    cambiado = comandos(tmp_path, {**SERVIDOR, "comando": ["otro.exe"]})
    assert "mio" not in cambiado._hub().servers


@pytest.mark.parametrize("ask", [no, lambda p, d: None])
def test_sin_si_no_se_autoriza(tmp_path, ask):
    c = comandos(tmp_path, ask=ask)
    assert c.handle("/mcp autorizar mio") == "No autoricé «mio»."
    assert "mio" not in c._hub().servers


def test_ni_un_oficial_pasa_sin_si(tmp_path):
    preguntas = []
    c = comandos(tmp_path, OFICIAL, ask=lambda p, d: preguntas.append(p) or no(p, d))
    assert c.handle("/mcp autorizar mio") == "No autoricé «mio»." and "¿Autorizo el servidor MCP «mio»" in preguntas[0]


@pytest.mark.parametrize("servidor", [
    {"comando": ["cmd", "/c", "npx", "-y", "@modelcontextprotocol/server-x"]},
    {"comando": ["powershell", "-Command", "algo"]},
    {"comando": ["node.exe", "C:/n/npx-cli.js", "paquete"]},
    {"comando": ["python", "-m", "pip", "install", "x"]},
    {"comando": ["mi.exe"], "remoto": True},
])
def test_en_modo_local_no_se_autoriza_ni_se_lanza_lo_que_sale(tmp_path, servidor):
    assert comandos(tmp_path, servidor).handle("/mcp autorizar mio").startswith("Autorizado")
    local = comandos(tmp_path, servidor, confidential_mode="local")
    local.engine.mode = "local"
    assert local.handle("/mcp autorizar mio").startswith("No autorizo")
    assert "mio" not in local._hub().servers


def test_en_modo_local_un_instalador_se_niega(tmp_path):
    c = comandos(tmp_path, {"comando": ["uvx", "algo"]}, confidential_mode="local")
    assert c.handle("/mcp autorizar mio").startswith("No autorizo")


def test_ejecuta_al_instalar_se_niega(tmp_path):
    malo = {**OFICIAL, "paquete": {**OFICIAL["paquete"], "ejecuta_al_instalar": True}}
    assert comandos(tmp_path, malo).handle("/mcp autorizar mio").startswith("No autorizo")


def test_sin_asia_2_x_todo_como_antes(tmp_path):
    c = comandos(tmp_path, asia_2_x=False)
    assert "mio" in c._hub().servers and c.handle("/mcp autorizar mio").startswith("Uso: /mcp")
