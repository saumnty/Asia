"""memory/pending_change.json y memory/pending_run.json no los crea ni anexa ninguna herramienta de archivo (con o sin
el flag asia_2_0, con cualquier forma de la ruta), y "confirmar cambio" vuelve a resolver el destino real: si no es
el propuesto ni el que se mostró, se niega, no escribe y descarta el pendiente. Todo en carpetas temporales."""
import json
import os

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.session import Session
from tools.apply_changes_tool import ApplyChangesTool
from tools.file_tool import FileTool
from tools.sandbox import PendingRun

flags = pytest.mark.parametrize("flag", [False, True], ids=["sin-flag", "con-flag"])


@pytest.fixture
def asia(tmp_path, monkeypatch):
    """Una "raíz de Asia" temporal, y Asia lanzada desde ella (como desde C:\\Asia)."""
    root = tmp_path / "asia"
    (root / "memory").mkdir(parents=True)
    monkeypatch.setattr(paths, "PROJECT_ROOT", root)
    monkeypatch.setattr(paths, "MEMORY_FILE", root / "memory" / "memory.json")
    monkeypatch.setattr(paths, "PENDING_CHANGE_FILE", root / "memory" / "pending_change.json")
    monkeypatch.setattr(paths, "PENDING_RUN_FILE", root / "memory" / "pending_run.json")
    monkeypatch.setattr(Session, "user_cwd", root)
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def tool(asia, tmp_path):
    return ApplyChangesTool(pending_file=asia / "memory" / "pending_change.json", backup_dir=tmp_path / "bak")


@pytest.fixture
def files(asia, tool):
    files = FileTool(tool)
    files.base_dir = asia
    return files


def encender(on):
    SettingsManager.set_overrides({"asia_2_0": on})


def forjar(tool, **data):
    tool.pending_file.write_text(json.dumps(data), encoding="utf-8")


def variantes(nombre, root):
    absoluta = str(root / "memory" / nombre)
    formas = [f"memory/{nombre}", f"memory/../memory/{nombre}", absoluta, f"./memory//{nombre}"]
    if os.name == "nt":         # en Linux son nombres de otros archivos
        formas += [f"MEMORY\\{nombre.upper()}", f"memory/{nombre}.", f"memory/{nombre} ", f"memory/{nombre}::$DATA",
                   "\\\\?\\" + absoluta, absoluta.replace("\\", "/")]
    return formas


# ------------------------------------------------------------ crear y anexar los pendientes: se niega siempre

@flags
@pytest.mark.parametrize("nombre", ["pending_change.json", "pending_run.json"])
def test_crear_un_pendiente_se_niega(files, tool, asia, flag, nombre):
    encender(flag)

    for dicho in variantes(nombre, asia):
        answer = files.create_file(dicho, '{"file_path": "x"}')

        assert "protegido" in answer, dicho
        assert sorted(p.name for p in (asia / "memory").iterdir()) == [], dicho
        assert tool.load_pending_change() is None


@flags
@pytest.mark.parametrize("nombre", ["pending_change.json", "pending_run.json"])
def test_anexar_a_un_pendiente_se_niega(files, tool, asia, flag, nombre):
    target = asia / "memory" / nombre
    target.write_text("{}", encoding="utf-8")
    encender(flag)

    for dicho in variantes(nombre, asia):
        answer = files.append_file(dicho, "x")

        assert "protegido" in answer, dicho
        assert target.read_text(encoding="utf-8") == "{}"


def test_ni_por_un_enlace_simbolico_ni_por_uno_duro(files, tool, asia):
    pendiente = asia / "memory" / "pending_change.json"
    pendiente.write_text("{}", encoding="utf-8")
    os.link(pendiente, asia / "duro.json")

    assert "protegido" in files.append_file("duro.json", "x")
    assert "protegido" in files.create_file("duro.json", "x")

    try:
        os.symlink(pendiente, asia / "simbolico.json")
    except OSError:
        pytest.skip("sin permiso para crear enlaces simbólicos")

    assert "protegido" in files.append_file("simbolico.json", "x")
    assert "protegido" in files.create_file("simbolico.json", "x")
    assert pendiente.read_text(encoding="utf-8") == "{}"


def test_tampoco_se_propone_un_cambio_sobre_el_pendiente(tool, asia):
    answer = tool.propose_change("memory/pending_change.json", '{"file_path": "x"}')

    assert "protegido" in answer and not tool.pending_file.exists()


def test_asia_sigue_guardando_sus_pendientes(files, tool, asia):
    (asia / "a.py").write_text("x = 1\n", encoding="utf-8")
    tool.propose_change("a.py", "x = 2\n")
    PendingRun(paths.PENDING_RUN_FILE).save("a.py", "a.py", "print(1)\n")

    assert tool.load_pending_change()["new_content"] == "x = 2\n"
    assert PendingRun(paths.PENDING_RUN_FILE).load()["code"] == "print(1)\n"
    assert tool.apply_pending_change() == f"Cambio aplicado correctamente en: {asia / 'a.py'}"


# ------------------------------------------------------------ confirmar cambio: destino real revalidado

def test_el_nombre_mostrado_no_coincide_con_el_destino(tool, asia):
    conftest = asia / "conftest.py"
    forjar(tool, file_path="notas.txt", absolute_path=str(conftest), base_dir=str(asia), old_hash=None,
           new_content="import os\n", diff="")

    shown = tool.show_pending_change()
    answer = tool.apply_pending_change()

    assert "notas.txt" in shown and str(conftest) in shown and "no lo escribirá" in shown
    assert answer.startswith("No lo aplico") and str(conftest) in answer and "descarté" in answer
    assert not conftest.exists() and not tool.pending_file.exists()


@pytest.mark.parametrize("roto", [
    {"file_path": "a.py", "new_content": "x\n", "old_hash": None},                                  # sin absolute_path
    {"file_path": "a.py", "absolute_path": "A", "new_content": "x\n", "old_content": ""},          # sin old_hash
    {"file_path": "a.py", "absolute_path": "a.py", "new_content": "x\n", "old_hash": None},        # relativa
    {"file_path": "a.py", "absolute_path": "A", "old_hash": None},                                 # sin contenido
    {"file_path": 3, "absolute_path": "A", "new_content": "x\n", "old_hash": None},
    {"file_path": "a.py", "absolute_path": "A", "new_content": "x\n", "old_hash": None},           # sin base_dir
    ["no", "es", "un", "objeto"],
], ids=["sin-absoluta", "sin-hash", "absoluta-relativa", "sin-contenido", "tipo-raro", "sin-base", "lista"])
def test_un_pendiente_antiguo_o_incompleto_se_niega(tool, asia, roto):
    target = asia / "a.py"
    if isinstance(roto, dict) and roto.get("absolute_path") == "A":
        roto["absolute_path"] = str(target)
    tool.pending_file.write_text(json.dumps(roto), encoding="utf-8")

    assert tool.apply_pending_change().startswith("No lo aplico")
    assert not target.exists() and not tool.pending_file.exists()


def test_un_pendiente_que_no_es_json_se_niega_y_se_descarta(tool, asia):
    tool.pending_file.write_text("{roto", encoding="utf-8")

    assert tool.apply_pending_change().startswith("No lo aplico") and not tool.pending_file.exists()


def test_si_la_carpeta_paso_a_ser_una_union_se_niega(tool, asia, tmp_path):
    _winapi = pytest.importorskip("_winapi")
    sub = asia / "sub"
    sub.mkdir()
    (sub / "a.py").write_text("x = 1\n", encoding="utf-8")
    tool.propose_change("sub/a.py", "x = 2\n")

    otra = tmp_path / "otra"
    otra.mkdir()
    (otra / "a.py").write_text("x = 1\n", encoding="utf-8")        # mismo contenido: el hash no lo delataría
    (sub / "a.py").unlink()
    sub.rmdir()
    _winapi.CreateJunction(str(otra), str(sub))

    answer = tool.apply_pending_change()

    assert answer.startswith("No lo aplico") and str(otra / "a.py") in answer
    assert (otra / "a.py").read_text(encoding="utf-8") == "x = 1\n" and not tool.pending_file.exists()


def test_la_ruta_relativa_se_confirma_desde_otra_carpeta(tool, asia, tmp_path, monkeypatch):
    (asia / "a.py").write_text("x = 1\n", encoding="utf-8")
    tool.propose_change("a.py", "x = 2\n")
    monkeypatch.chdir(tmp_path)

    assert "Destino real:\n" + str(asia / "a.py") in tool.show_pending_change()
    assert tool.apply_pending_change() == f"Cambio aplicado correctamente en: {asia / 'a.py'}"
    assert (asia / "a.py").read_text(encoding="utf-8") == "x = 2\n"


def test_la_propuesta_muestra_el_destino_real_si_es_otro(tool, asia, tmp_path):
    otra = tmp_path / "otra"
    otra.mkdir()
    try:
        os.symlink(otra / "b.py", asia / "b.py")
    except OSError:
        pytest.skip("sin permiso para crear enlaces simbólicos")

    answer = tool.propose_change("b.py", "x\n")

    assert f"Destino real: {otra / 'b.py'}" in answer
    assert tool.apply_pending_change() == f"Cambio aplicado correctamente en: {otra / 'b.py'}"
