"""Quinta revisión de Opus (sobre 179a986 y la protección de defaults.json): rutas de red con las barras
mezcladas y las rutas con ~ en un servidor MCP."""
import os
from pathlib import Path

import pytest

from core.mcp.tools import MCPHub
from core.permissions import LIBRE, PROHIBIDO, PermissionEngine, Request, Rule
from test_revision_opus_4 import motor, raiz  # noqa: F401  (raiz es un fixture)

BS = chr(92)
PREFIJOS = [BS + "/", "/" + BS, "//", BS * 2]


@pytest.mark.parametrize("prefijo", PREFIJOS)
@pytest.mark.parametrize("accion, archivo", [("leer", "config/settings.json"), ("escribir", "config/defaults.json"),
                                             ("leer", "docs/nota.md")])
def test_una_ruta_de_red_con_cualquier_barra_no_pasa_ni_con_una_regla_libre(raiz, tmp_path, prefijo, accion,
                                                                           archivo):
    engine = motor(raiz, tmp_path, rules=[Rule("todo", LIBRE, "*", "*", "*", "todo vale")])

    hecho = engine.check(Request("archivo", accion, prefijo + "localhost/c$/x/" + archivo))

    assert hecho.efecto == PROHIBIDO and "red" in hecho.motivo


@pytest.mark.parametrize("prefijo", PREFIJOS)
def test_una_ruta_de_red_no_se_resuelve_ni_para_juzgarla(raiz, tmp_path, monkeypatch, prefijo):
    """Resolverla ya contactaría con el servidor."""
    engine = motor(raiz, tmp_path)
    original = Path.resolve

    def vigilado(self, *args, **kwargs):
        assert "servidor-ajeno" not in str(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", vigilado)
    pedido = Request("archivo", "leer", prefijo + "servidor-ajeno/x/nota.md")

    assert engine.check(pedido).efecto == PROHIBIDO
    assert engine.veto(pedido).efecto == PROHIBIDO
    assert engine.forbidden(pedido).efecto == PROHIBIDO


@pytest.mark.parametrize("clave, valor", [
    ("path", "~/../../../../config/settings.json"), ("path", "  ~/nota.md"), ("repo_path", "~/repo"),
    ("paths", ["docs/a.md", "~otro/b.md"]), ("path", "file://~/nota.md"),
])
def test_un_mcp_con_una_ruta_con_tilde_no_se_llama(tmp_path, clave, valor):
    llamadas = []

    class Cliente:
        def call_tool(self, tool, arguments):
            llamadas.append(tool)
            return {"content": []}

    engine = PermissionEngine(folders=[tmp_path], project_root=tmp_path, audit_path=tmp_path / "b.jsonl",
                              config_path=tmp_path / "permisos.json",
                              rules=[Rule("todo", LIBRE, "*", "*", "*", "todo vale")])
    hub = MCPHub({"notas": {"comando": ["x"], "herramientas": {"leer_nota": "leer"}}}, engine,
                 audit_path=tmp_path / "mcp.jsonl", work_dir=tmp_path / "mcp")
    hub.tools["notas"] = {"leer_nota": {}}
    hub.connect = lambda nombre: Cliente()

    hecho = hub.call("notas", "leer_nota", {clave: valor})

    assert not hecho.permitido and "~" in hecho.mensaje and llamadas == []


@pytest.mark.skipif(os.name != "nt", reason="la guardia compara rutas de Windows")
def test_el_hook_del_delegado_no_resuelve_una_ruta_de_red(tmp_path, monkeypatch):
    from core import delegar_hook

    def prohibido_resolver(self, *args, **kwargs):
        raise AssertionError("no debía resolverla")

    monkeypatch.setattr(Path, "resolve", prohibido_resolver)

    for prefijo in PREFIJOS:
        motivo = delegar_hook._resolver(prefijo + "servidor-ajeno/x", tmp_path, tmp_path)[0]
        assert "dispositivo" in motivo or "red" in motivo
