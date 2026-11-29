"""B2 (añadido): con el flag asia_2_0, las reglas PROHIBIDO paran cambiar el proyecto activo, su resumen e indexar.
Sin el flag, todo como hoy. Ajustes, memoria de proyectos, permisos.json y bitácora en tmp_path."""
import json
from types import SimpleNamespace

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.actions.explore import ExploreActions
from core.actions.library import LibraryActions
from core.actions.memory import MemoryActions
from core.permissions import puente
from core.rag.library import Library
from memory.project_memory import ProjectMemory
from test_veto_2_0 import bitacora, encender, flags, negados, reglas, work  # noqa: F401 (work es un fixture)

CAMBIADO = "Proyecto activo cambiado a: {}"


@pytest.fixture
def acciones(tmp_path, work):  # noqa: F811
    (tmp_path / "ajustes").mkdir()
    defaults = tmp_path / "ajustes" / "defaults.json"
    defaults.write_text(json.dumps({"active_project": "asia", "project_aliases": {"pt": "bolitabot"}}),
                        encoding="utf-8")
    actions = MemoryActions()
    actions.settings = SettingsManager(defaults_path=defaults, path=tmp_path / "ajustes" / "settings.json")
    actions.project_memory = ProjectMemory(tmp_path / "memory" / "projects")
    return actions


def cambiar(actions, nombre):
    return actions.handle_set_active_project("", {"project_name": nombre})


def sin_cambios(actions):
    return not actions.settings.path.exists() and actions.settings.get("active_project") == "asia"


@flags
@pytest.mark.parametrize("regla", [
    {"herramienta": "archivo", "accion": "escribir", "objetivo": "config/settings.json"},
    {"herramienta": "archivo", "accion": "escribir", "objetivo": "settings.json"},
    {"herramienta": "archivo", "accion": "escribir", "objetivo": "config/**"},
    {"accion": "escribir", "objetivo": "*settings.json"},
    {"herramienta": "asia", "accion": "set_active_project"},
    {"herramienta": "asia", "accion": "escribir"},
    {"accion": "set_active_project", "objetivo": "bolitabot"},
    {"accion": "set_active_project", "objetivo": "pt"},                     # el alias tecleado
])
def test_una_regla_para_el_cambio_de_proyecto(acciones, flag, regla):
    encender(flag)
    reglas(regla)

    answer = cambiar(acciones, "PT")

    if flag:
        assert answer.startswith("No lo hago:") and sin_cambios(acciones)
        assert negados()[-1]["accion"] == "set_active_project"
        assert negados()[-1]["parametros"] == {"objetivo": "bolitabot"}
    else:
        assert answer == CAMBIADO.format("bolitabot") and bitacora() == []
        assert acciones.settings.get("active_project") == "bolitabot"


@pytest.mark.parametrize("barra", ["/", "\\"])
def test_regla_con_la_ruta_absoluta_de_los_ajustes(acciones, barra):
    encender()
    ruta = str(acciones.settings.path.resolve()).replace("\\", "/").replace("/", barra)
    reglas({"herramienta": "archivo", "accion": "escribir", "objetivo": ruta})

    assert cambiar(acciones, "otro").startswith("No lo hago:") and sin_cambios(acciones)


@pytest.mark.parametrize("extra", [{}, {"confidential_mode": "local"}], ids=["normal", "local"])
@pytest.mark.parametrize("nombre", ["bolitabot", "mi.proyecto", "asia2.0"])
def test_sin_regla_se_puede_cambiar(acciones, extra, nombre):
    """Ni la política que protege config/settings.json ni el modo local lo impiden, aunque el nombre parezca ruta."""
    encender(**extra)
    reglas({"herramienta": "archivo", "accion": "escribir", "objetivo": "otra/cosa.txt"})

    assert cambiar(acciones, nombre) == CAMBIADO.format(nombre)
    assert acciones.settings.get("active_project") == nombre and negados() == []


@flags
@pytest.mark.parametrize("nombre", ["..\\..\\x", "../x", "c:\\x", "a/b", "x:flujo"])
def test_un_nombre_que_sale_de_memory_projects_no_se_guarda(acciones, flag, nombre):
    encender(flag)

    answer = cambiar(acciones, nombre)

    # Con o sin el flag no se guarda; solo con él queda en la bitácora de permisos.
    assert answer == puente.FUERA_DE_PROYECTOS and sin_cambios(acciones)

    if flag:
        assert negados()[-1]["regla"] == "fuera-de-proyectos"
    else:
        assert bitacora() == []


def test_permisos_json_roto_lo_detiene(acciones):
    encender()
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text("{roto", encoding="utf-8")

    assert cambiar(acciones, "otro").startswith("No lo hago:") and sin_cambios(acciones)


def test_sin_nombre_la_frase_de_siempre(acciones):
    encender()
    reglas({"accion": "set_active_project"})

    assert cambiar(acciones, "") == "Necesito saber a qué proyecto quieres cambiar."
    assert bitacora() == []


# ------------------------------------------------------------ guardar y actualizar el resumen del proyecto

NOTA = "nota que no va a la bitácora"
RESUMEN = "resumen del modelo"
ACCIONES_RESUMEN = ["summarize_and_save_project", "update_project_memory"]


@pytest.fixture
def resumen(acciones):
    acciones.usado = []
    acciones.tool_registry = SimpleNamespace(execute=lambda tool, **kw: acciones.usado.append(tool) or "contenido")
    acciones.provider_router = SimpleNamespace(ask=lambda prompt: acciones.usado.append("modelo") or RESUMEN)
    acciones.limit = lambda name: {}
    acciones.active_project = lambda: acciones.settings.get("active_project")
    return acciones


def guardar(actions, accion):
    return getattr(actions, "handle_" + accion)("", {"note": NOTA} if accion == "update_project_memory" else {})


def md(actions, nombre="asia"):
    return actions.project_memory.path_for(nombre)


@flags
@pytest.mark.parametrize("accion", ACCIONES_RESUMEN)
@pytest.mark.parametrize("regla", [
    {"herramienta": "archivo", "accion": "escribir", "objetivo": "memory/projects/**"},
    {"herramienta": "archivo", "accion": "escribir", "objetivo": "*.md"},
    {"accion": "escribir", "objetivo": "asia.md"},
    {"objetivo": "asia"},                                                  # por el nombre del proyecto
    {"herramienta": "asia", "accion": "ACCION"},
])
def test_una_regla_para_el_resumen(resumen, flag, accion, regla):
    encender(flag)
    reglas({**regla, **({"accion": accion} if regla.get("accion") == "ACCION" else {})})

    answer = guardar(resumen, accion)

    if flag:
        assert answer.startswith("No lo hago:") and resumen.usado == [] and not md(resumen).exists()
        assert negados()[-1]["accion"] == accion
        assert NOTA not in json.dumps(bitacora(), ensure_ascii=False)
    else:
        assert md(resumen).exists() and bitacora() == []


@pytest.mark.parametrize("accion", ACCIONES_RESUMEN)
def test_regla_con_la_ruta_absoluta_del_resumen(resumen, accion):
    encender()
    reglas({"objetivo": str(md(resumen).resolve())})

    assert guardar(resumen, accion).startswith("No lo hago:") and not md(resumen).exists()


@pytest.mark.parametrize("extra", [{}, {"confidential_mode": "local"}], ids=["normal", "local"])
@pytest.mark.parametrize("accion", ACCIONES_RESUMEN)
def test_sin_regla_el_resumen_se_guarda(resumen, extra, accion):
    encender(**extra)
    reglas({"herramienta": "archivo", "accion": "escribir", "objetivo": "otra/cosa.txt"})

    guardar(resumen, accion)

    assert md(resumen).exists() and negados() == []


@pytest.mark.parametrize("accion", ACCIONES_RESUMEN)
def test_un_proyecto_activo_que_sale_de_memory_projects_no_escribe(resumen, tmp_path, accion):
    encender()
    resumen.active_project = lambda: "..\\..\\fuera"

    assert guardar(resumen, accion) == puente.FUERA_DE_PROYECTOS
    assert resumen.usado == [] and list(tmp_path.rglob("fuera.md")) == []


def test_actualizar_sin_nota_la_frase_de_siempre(resumen):
    encender()
    reglas({"accion": "update_project_memory"})

    answer = resumen.handle_update_project_memory("", {})

    assert answer == "Necesito una nota para actualizar la memoria del proyecto." and bitacora() == []


# ------------------------------------------------------------ indexar y añadir fuentes

INDEXAN = ["index_project_rag", "add_source"]


class Indexa(ExploreActions, LibraryActions):
    pass


@pytest.fixture
def indexa(acciones, work, monkeypatch):  # noqa: F811
    actions = Indexa()
    actions.settings = acciones.settings
    actions.active_project = lambda: "asia"
    actions.llamadas = []
    actions.tool_registry = SimpleNamespace(execute=lambda tool, **kw: actions.llamadas.append(kw) or "indexado")
    (work / "core").mkdir()
    monkeypatch.chdir(work)               # el indexador resuelve las rutas desde la carpeta del proceso
    return actions


def indexar(actions, accion, ruta="core"):
    if accion == "add_source":
        spec = f"fuente {ruta} proyecto https://ejemplo.invalid/{{}}.html MIT"
        return actions.handle_add_source("", {"spec": spec})

    return actions.handle_index_project_rag("", {"project_path": ruta})


@flags
@pytest.mark.parametrize("accion", INDEXAN)
@pytest.mark.parametrize("regla", [
    {"herramienta": "archivo", "accion": "indexar", "objetivo": "core/**"},
    {"herramienta": "archivo", "accion": "leer", "objetivo": "core/**"},
    {"herramienta": "asia", "accion": "indexar"},
    {"accion": "ACCION"},
    {"accion": "ACCION", "objetivo": "NOMBRE"},
    {"objetivo": "ABSOLUTA"},
])
def test_una_regla_para_indexar(indexa, work, flag, accion, regla):  # noqa: F811
    encender(flag)
    cambios = {"ACCION": accion, "NOMBRE": "fuente" if accion == "add_source" else "asia",
               "ABSOLUTA": str((work / "core").resolve())}
    reglas({k: cambios.get(v, v) for k, v in regla.items()})

    answer = indexar(indexa, accion)

    if flag:
        assert answer.startswith("No lo hago:") and indexa.llamadas == [] and Library().all() == []
        assert negados()[-1]["accion"] == accion and negados()[-1]["parametros"] == {"objetivo": "core"}
        texto = json.dumps(bitacora())
        assert "ejemplo.invalid" not in texto and "MIT" not in texto
    else:
        assert answer == "indexado" and len(indexa.llamadas) == 1 and bitacora() == []


@pytest.mark.parametrize("extra", [{}, {"confidential_mode": "local"}], ids=["normal", "local"])
@pytest.mark.parametrize("accion", INDEXAN)
def test_sin_regla_se_indexa(indexa, extra, accion):
    encender(**extra)
    reglas({"herramienta": "archivo", "accion": "leer", "objetivo": "otra/**"})

    assert indexar(indexa, accion) == "indexado" and negados() == []


def test_una_fuente_conocida_sin_ruta_se_compara_con_la_suya(indexa, tmp_path):
    encender()
    guardada = tmp_path / "docs_privados"
    guardada.mkdir()
    Library().save("manuales", "documentacion", guardada.resolve().as_posix(), 1)
    reglas({"objetivo": "docs_privados"})

    assert indexa.handle_add_source("", {"spec": "manuales"}).startswith("No lo hago:") and indexa.llamadas == []


def test_un_zim_tambien_se_veta(indexa):
    encender()
    reglas({"objetivo": "*.zim"})

    answer = indexa.handle_add_source("", {"spec": "wikipedia wiki.zim enciclopedia"})

    assert answer.startswith("No lo hago:") and indexa.llamadas == []


def test_la_carpeta_git_no_se_indexa_con_el_flag(indexa):
    encender()

    assert indexar(indexa, "index_project_rag", ".git").startswith("No lo hago:") and indexa.llamadas == []


def test_el_uso_de_indexar_sigue_igual(indexa):
    encender()
    reglas({"accion": "add_source"})

    assert indexa.handle_add_source("", {"spec": ""}).startswith("Uso: /indexar") and bitacora() == []
