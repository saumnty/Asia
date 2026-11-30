"""Cuarta revisión de Opus (sobre cba3fbb y a8186b5): rutas de dispositivo, submódulos en el delegado, rutas
relativas de un MCP sin raíz, el mover de deshacer, la protección que faltaba y git-lfs."""
import json
import os
from pathlib import Path

import pytest

from core import delegar, paths
from core.mcp.tools import MCPHub
from core.permissions import LIBRE, PREGUNTAR, PROHIBIDO, PermissionEngine, Request
from core.permissions.undo import MOVER, UndoEntry, UndoJournal, file_sha
from test_revision_opus_3 import git, repo_nuevo, senuelo


@pytest.fixture
def raiz(tmp_path):
    carpeta = tmp_path / "asia"
    for nombre in ("config", "memory", "docs"):
        (carpeta / nombre).mkdir(parents=True)
    for archivo in ("config/settings.json", "config/permisos.json", "config/apps_learned.json"):
        (carpeta / archivo).write_text("{}", encoding="utf-8")
    return carpeta


def motor(raiz, tmp_path, **extra):
    extra.setdefault("config_path", raiz / "config" / "permisos.json")
    return PermissionEngine(folders=[raiz], project_root=raiz, audit_path=tmp_path / "bitacora.jsonl", **extra)


# ------------------------------------------------------------ 1: rutas de dispositivo

BS = chr(92)
LARGO = BS * 2 + "?" + BS
PUNTO = BS * 2 + "." + BS


@pytest.mark.parametrize("prefijo", [
    LARGO + "Volume{01234567-89ab-cdef-0123-456789abcdef}" + BS,
    LARGO + "GLOBALROOT" + BS + "Device" + BS + "HarddiskVolume3" + BS,
    LARGO + "UNC" + BS + "localhost" + BS + "c$" + BS,
    PUNTO + "GLOBALROOT" + BS + "Device" + BS + "HarddiskVolume3" + BS,
    "//?/GLOBALROOT/Device/HarddiskVolume3/",
    BS + "??" + BS,
    LARGO + LARGO,
])
@pytest.mark.parametrize("accion, resto", [("leer", "config/settings.json"), ("borrar", "config"),
                                           ("escribir", "docs/nota.md")])
def test_una_ruta_de_dispositivo_no_pasa(raiz, tmp_path, prefijo, accion, resto):
    pedido = Request("mcp:archivos", accion, prefijo + "Users" + BS + "x" + BS + resto)

    assert motor(raiz, tmp_path).check(pedido).efecto == PROHIBIDO


@pytest.mark.skipif(os.name != "nt", reason="el prefijo largo con unidad es de Windows")
def test_el_prefijo_largo_con_unidad_se_sigue_juzgando_como_la_ruta_real(raiz, tmp_path):
    engine = motor(raiz, tmp_path)
    (raiz / "docs" / "a.md").write_text("a", encoding="utf-8")

    assert engine.check(Request("archivo", "leer", LARGO + str(raiz / "docs" / "a.md"))).efecto == LIBRE
    assert engine.check(Request("archivo", "leer", LARGO + str(raiz / "config" / "settings.json"))).efecto == PROHIBIDO


# ------------------------------------------------------------ 2: submódulos


def repo_con_submodulo(tmp_path, orden=None) -> Path:
    origen = repo_nuevo(tmp_path / "sub")
    (origen / ".gitattributes").write_text("*.txt filter=x\n", encoding="utf-8")
    git(origen, "add", "-A")
    git(origen, "commit", "-q", "-m", "atributos")
    repo = repo_nuevo(tmp_path / "ajeno")
    git(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(origen), "s")
    git(repo, "commit", "-q", "-m", "con submodulo")
    if orden:
        git(repo, "config", "-f", str(repo / ".git" / "modules" / "s" / "config"), "filter.x.clean", orden)
        (repo / "s" / "a.txt").write_text("a\n", encoding="utf-8")
        os.utime(repo / "s" / "a.txt", (1, 1))
    return repo


def test_el_filtro_de_un_submodulo_no_llega_a_correr(tmp_path):
    orden, marca = senuelo(tmp_path)
    repo = repo_con_submodulo(tmp_path, orden)

    limpio, mensaje = delegar.estado_limpio(repo)

    assert not limpio and "submódulos" in mensaje
    assert not marca.exists()


def test_el_git_del_delegado_no_entra_en_los_submodulos(tmp_path):
    repo = repo_con_submodulo(tmp_path)
    git(repo, "config", "submodule.recurse", "true")

    assert delegar.git(repo, "config", "--get", "submodule.recurse").strip() == "false"


def test_git_lfs_no_descarga_nada_en_el_git_del_delegado(tmp_path):
    assert delegar._git_env(tmp_path)["GIT_LFS_SKIP_SMUDGE"] == "1"


# ------------------------------------------------------------ 3: MCP sin raíz


class ClienteFalso:
    def call_tool(self, nombre, argumentos):
        return {"content": [{"type": "text", "text": "hecho"}]}


@pytest.mark.parametrize("clave", ["path", "repo_path"])
def test_un_mcp_sin_raiz_se_juzga_donde_de_verdad_resuelve(raiz, tmp_path, clave):
    # El servidor corre en data/mcp/notas: desde ahí, tres niveles arriba está config/ de Asia.
    engine = motor(raiz, tmp_path)
    engine.folders = [(raiz / "docs").resolve()]
    hub = MCPHub({"notas": {"comando": ["python", "x.py"], "herramientas": {"quitar": "borrar"}}}, engine,
                 ask=lambda pregunta, detalle: ("sí", "texto"), work_dir=raiz / "data" / "mcp",
                 audit_path=tmp_path / "mcp.jsonl")
    hub.clients["notas"] = ClienteFalso()
    hub.tools["notas"] = {"quitar": {}}

    hecho = hub.call("notas", "quitar", {clave: "../../../config"})

    assert not hecho.permitido


# ------------------------------------------------------------ 4: el mover de deshacer


def test_deshacer_no_se_lleva_un_protegido_con_una_entrada_falsa(raiz, tmp_path):
    reglas = raiz / "config" / "permisos.json"
    engine = motor(raiz, tmp_path)
    journal = UndoJournal(session="s", folder=tmp_path / "deshacer")
    falsa = UndoEntry(**{**{campo: None for campo in UndoEntry.__dataclass_fields__},
                         "id": "abc123abc123", "sesion": "s", "tipo": MOVER, "accion": "mover",
                         "ruta": str(raiz / "docs" / "robado.json"), "destino": str(reglas),
                         "sha_despues": file_sha(reglas)})

    hecho = journal._undo_one(engine, falsa, None, covered=True)

    assert not hecho.hecho
    assert reglas.exists() and not (raiz / "docs" / "robado.json").exists()


# ------------------------------------------------------------ 5: la protección que faltaba


@pytest.mark.parametrize("herramienta, accion", [("archivo", "borrar"), ("archivo", "mover"),
                                                 ("mcp:archivos", "escribir")])
def test_la_carpeta_memory_no_se_cambia(raiz, tmp_path, herramienta, accion):
    pedido = Request(herramienta, accion, str(raiz / "memory"))

    assert motor(raiz, tmp_path).check(pedido).efecto == PROHIBIDO


def test_las_apps_aprendidas_no_se_escriben(raiz, tmp_path):
    pedido = Request("archivo", "escribir", str(raiz / "config" / "apps_learned.json"))

    assert motor(raiz, tmp_path).check(pedido).efecto == PROHIBIDO


@pytest.mark.parametrize("accion", ["escribir", "borrar"])
def test_las_reglas_que_use_el_motor_no_se_escriben_esten_donde_esten(raiz, tmp_path, accion):
    reglas = raiz / "docs" / "mis_reglas.json"
    reglas.write_text(json.dumps({}), encoding="utf-8")
    engine = motor(raiz, tmp_path, config_path=reglas)

    assert engine.check(Request("archivo", accion, str(reglas))).efecto == PROHIBIDO


@pytest.mark.skipif(not hasattr(os, "link"), reason="sin enlaces duros")
def test_ni_por_un_enlace_duro(raiz, tmp_path):
    reglas = raiz / "docs" / "mis_reglas.json"
    reglas.write_text("{}", encoding="utf-8")
    atajo = raiz / "docs" / "atajo.json"
    os.link(reglas, atajo)

    hecho = motor(raiz, tmp_path, config_path=reglas).check(Request("archivo", "escribir", str(atajo)))

    assert hecho.efecto == PROHIBIDO


def test_la_memoria_de_otro_proyecto_y_los_resumenes_siguen_preguntando(raiz, tmp_path):
    engine = motor(raiz, tmp_path)

    assert engine.check(Request("archivo", "escribir", str(raiz / "memory" / "projects" / "a.md"))).efecto == PREGUNTAR
    assert engine.check(Request("archivo", "borrar", str(raiz / "docs"))).efecto == PREGUNTAR
