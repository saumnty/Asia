"""B2 (añadido): con el flag asia_2_0, las reglas PROHIBIDO paran también cambiar el proyecto activo. Sin el
flag, todo como hoy. Ajustes, memoria de proyectos, permisos.json y bitácora en tmp_path."""
import json

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.actions.memory import MemoryActions
from core.permissions import puente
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

    if flag:
        assert answer == puente.FUERA_DE_PROYECTOS and sin_cambios(acciones)
        assert negados()[-1]["regla"] == "fuera-de-proyectos"
    else:
        assert answer == CAMBIADO.format(nombre.lower()) and bitacora() == []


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
