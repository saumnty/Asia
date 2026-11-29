"""1.0, sin el flag: un nombre de proyecto como "..\\x" no escribe ni lee fuera de memory/projects.
Todo en tmp_path."""
from types import SimpleNamespace

import pytest

from core.actions.memory import MemoryActions
from memory.project_memory import OUTSIDE_PROJECTS, InvalidProjectName, ProjectMemory

MALOS = ["..\\x", "../x", "..\\..\\x", "c:\\x", "c:x", "\\\\servidor\\x", "/x", "a/b", "x:flujo", "x\0"]
BUENOS = ["asia", "Mi Proyecto", "asia2.0", "mi.proyecto", "..", "robot-ros_2", "año"]


@pytest.fixture
def projects(tmp_path):
    """memory/projects dos niveles abajo, con un .md ajeno fuera: lo que "..\\x" alcanzaría."""
    folder = tmp_path / "memory" / "projects"
    (tmp_path / "memory" / "x.md").parent.mkdir(parents=True)
    (tmp_path / "memory" / "x.md").write_text("ajeno", encoding="utf-8")
    return ProjectMemory(folder)


def archivos(tmp_path):
    return {p.relative_to(tmp_path).as_posix(): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


@pytest.mark.parametrize("nombre", MALOS)
def test_no_escribe_ni_lee_fuera(projects, tmp_path, nombre):
    antes = archivos(tmp_path)

    for escribir in (projects.save_project_summary, projects.append_project_note):
        with pytest.raises(InvalidProjectName):
            escribir(nombre, "texto")

    assert projects.load_project_summary(nombre) is None and projects.summary_date(nombre) is None
    assert archivos(tmp_path) == antes


@pytest.mark.parametrize("nombre", BUENOS)
def test_un_nombre_normal_sigue_igual(projects, nombre):
    path = projects.save_project_summary(nombre, "resumen")
    projects.append_project_note(nombre, "nota")

    assert path.parent == projects.projects_dir
    assert projects.load_project_summary(nombre).startswith("resumen") and projects.summary_date(nombre)


@pytest.fixture
def acciones(projects):
    actions = MemoryActions()
    actions.usado = []
    actions.project_memory = projects
    actions.settings = SimpleNamespace(
        get=lambda key, default=None: {"project_aliases": {"malo": "..\\x"}}.get(key, default),
        set=lambda key, value: actions.usado.append(f"{key}={value}"))
    actions.tool_registry = SimpleNamespace(execute=lambda tool, **kw: actions.usado.append(tool) or "contenido")
    actions.provider_router = SimpleNamespace(ask=lambda prompt: actions.usado.append("modelo") or "resumen")
    actions.limit = lambda name: {}
    actions.active_project = lambda: "..\\x"
    return actions


@pytest.mark.parametrize("nombre", ["..\\x", "malo"])             # también por un alias
def test_no_se_guarda_como_proyecto_activo(acciones, nombre):
    assert acciones.handle_set_active_project("", {"project_name": nombre}) == OUTSIDE_PROJECTS
    assert acciones.usado == []


@pytest.mark.parametrize("accion,params", [
    ("handle_summarize_and_save_project", {}), ("handle_update_project_memory", {"note": "nota"}),
])
def test_con_un_proyecto_activo_malo_no_lee_ni_llama_al_modelo(acciones, tmp_path, accion, params):
    """El nombre puede estar ya en settings.json o venir de --project."""
    antes = archivos(tmp_path)

    assert getattr(acciones, accion)("", params) == OUTSIDE_PROJECTS
    assert acciones.usado == [] and archivos(tmp_path) == antes


def test_preguntar_por_el_resumen_no_manda_lo_de_fuera(acciones):
    answer = acciones.handle_ask_project_memory("", {"question": "qué dice"})

    assert answer.startswith("No tengo resumen guardado") and acciones.usado == []
