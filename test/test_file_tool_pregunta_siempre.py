"""Crear o anexar en .git/hooks, en archivos que se ejecutan solos y en memory/memory.json pregunta siempre (cambio
pendiente, "confirmar cambio"), con o sin el flag asia_2_0. Lo que una política fija del motor no deja escribir
(.git, la memoria de Asia) se niega ya al proponer. Todo en carpetas temporales."""
import json
import os
from pathlib import Path

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.session import Session
from tools.apply_changes_tool import ApplyChangesTool
from tools.file_tool import FileTool

flags = pytest.mark.parametrize("flag", [False, True], ids=["sin-flag", "con-flag"])


@pytest.fixture
def work(tmp_path, monkeypatch):
    folder = tmp_path / "proyecto"
    folder.mkdir()
    monkeypatch.setattr(Session, "user_cwd", folder)
    # La "memoria de Asia" de estas pruebas: otra carpeta temporal, nunca memory/ real.
    asia = tmp_path / "asia"
    (asia / "memory").mkdir(parents=True)
    monkeypatch.setattr(paths, "PROJECT_ROOT", asia)
    monkeypatch.setattr(paths, "MEMORY_FILE", asia / "memory" / "memory.json")
    return folder


@pytest.fixture
def tool(tmp_path):
    return ApplyChangesTool(pending_file=tmp_path / "pendiente" / "pending.json", backup_dir=tmp_path / "bak")


@pytest.fixture
def files(work, tool):
    files = FileTool(tool)
    files.base_dir = work
    return files


def encender(on):
    SettingsManager.set_overrides({"asia_2_0": on})


def reglas(*rules):
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text(json.dumps({"reglas": [
        {"id": f"r{i}", "efecto": "prohibido", **r} for i, r in enumerate(rules)]}), encoding="utf-8")


def archivos(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))


# ------------------------------------------------------------ lo que se ejecuta solo: pregunta y se puede confirmar

@flags
@pytest.mark.parametrize("dicho", ["conftest.py", "CONFTEST.PY", "sub\\conftest.py", "sub/conftest.py",
                                   "conftest.py.", "conftest.py ", "conftest.py::$DATA", "sub/../conftest.py",
                                   ".vscode/tasks.json", "hola.bat"])
def test_crear_lo_que_se_ejecuta_solo_pregunta(files, work, tool, flag, dicho):
    (work / "sub").mkdir()
    encender(flag)

    answer = files.create_file(dicho, "import os\n")

    assert "No lo escribiré sin confirmación" in answer and "confirmar cambio" in answer
    assert archivos(work) == ["sub"]                              # nada escrito
    pending = tool.load_pending_change()
    assert pending["new_content"] == "import os\n"

    assert tool.apply_pending_change().startswith("Cambio aplicado")
    real = Path(pending["absolute_path"])
    assert real.read_text(encoding="utf-8") == "import os\n"
    assert ":" not in real.name and real.name == real.name.rstrip(" .")


@flags
def test_anexar_lo_que_se_ejecuta_solo_pregunta_sin_perder_contenido(files, work, tool, flag):
    target = work / "conftest.py"
    original = "﻿ñandú = 1\r\nx = 2\r\n"
    target.write_bytes(original.encode("utf-8"))
    before = target.read_bytes()
    encender(flag)

    answer = files.append_file("Conftest.py", "y = 3")

    assert "No lo escribiré sin confirmación" in answer and target.read_bytes() == before
    assert tool.load_pending_change()["new_content"] == "﻿ñandú = 1\nx = 2\n\ny = 3"

    assert tool.apply_pending_change().startswith("Cambio aplicado")
    assert target.read_text(encoding="utf-8") == "﻿ñandú = 1\nx = 2\n\ny = 3"
    assert target.read_bytes().startswith(b"\xef\xbb\xbf")


def test_anexar_un_archivo_que_no_es_utf8_no_propone_nada(files, work, tool):
    target = work / "conftest.py"
    target.write_bytes("café = 1\n".encode("cp1252"))

    answer = files.append_file("conftest.py", "y = 3")

    assert answer.startswith("No lo propongo") and tool.load_pending_change() is None
    assert target.read_bytes() == "café = 1\n".encode("cp1252")


def test_enlace_simbolico_a_un_conftest(files, work, tool):
    target = work / "conftest.py"
    target.write_text("x = 1\n", encoding="utf-8")
    try:
        os.symlink(target, work / "enlace.py")
    except OSError:
        pytest.skip("este Windows no deja crear enlaces simbólicos")

    answer = files.append_file("enlace.py", "y = 2")

    assert "No lo escribiré sin confirmación" in answer and target.read_text(encoding="utf-8") == "x = 1\n"
    assert tool.load_pending_change()["new_content"] == "x = 1\n\ny = 2"


def test_enlace_duro_a_un_conftest(files, work, tool):
    target = work / "conftest.py"
    target.write_text("x = 1\n", encoding="utf-8")
    os.link(target, work / "otro.py")

    answer = files.append_file("otro.py", "y = 2")

    assert "conftest.py" in answer and "confirmar cambio" in answer
    assert target.read_text(encoding="utf-8") == "x = 1\n"


def test_con_el_flag_una_regla_prohibido_sigue_valiendo(files, work, tool):
    encender(True)
    reglas({"herramienta": "archivo", "accion": "crear", "objetivo": "conftest.py"})

    answer = files.create_file("conftest.py", "x")

    assert answer.startswith("No lo hago:") and tool.load_pending_change() is None
    assert not (work / "conftest.py").exists()


def test_un_archivo_normal_sigue_sin_preguntar(files, work, tool):
    assert files.create_file("notas.md", "hola").startswith("Archivo creado")
    assert files.append_file("notas.md", "más").startswith("Archivo actualizado")
    assert tool.load_pending_change() is None


# ------------------------------------------------------------ .git/hooks: la política fija lo niega ya

@flags
@pytest.mark.parametrize("dicho", [".git/hooks/pre-commit", ".GIT\\hooks\\pre-commit", ".git./hooks/pre-commit",
                                   ".git/hooks/pre-commit::$DATA", "sub/../.git/hooks/pre-commit"])
def test_git_hooks_se_niega_sin_escribir(files, work, tool, flag, dicho):
    hooks = work / ".git" / "hooks"
    hooks.mkdir(parents=True)
    encender(flag)

    created = files.create_file(dicho, "#!/bin/sh\necho hola\n")

    assert created == "No lo hago: la carpeta .git no se toca."
    assert not (hooks / "pre-commit").exists() and tool.load_pending_change() is None

    (hooks / "pre-commit").write_text("#!/bin/sh\n", encoding="utf-8")
    appended = files.append_file(dicho, "echo hola")

    assert appended == "No lo hago: la carpeta .git no se toca."
    assert (hooks / "pre-commit").read_text(encoding="utf-8") == "#!/bin/sh\n"
    assert tool.load_pending_change() is None


def test_enlace_de_carpeta_que_lleva_a_git_hooks(files, work, tool):
    hooks = work / ".git" / "hooks"
    hooks.mkdir(parents=True)
    try:
        os.symlink(hooks, work / "ganchos", target_is_directory=True)
    except OSError:
        pytest.skip("este Windows no deja crear enlaces simbólicos")

    assert files.create_file("ganchos/pre-commit", "x").startswith("No lo hago:")
    assert not (hooks / "pre-commit").exists()


# ------------------------------------------------------------ la memoria

@flags
@pytest.mark.parametrize("dicho", ["memory.json", "MEMORY.JSON", "memory.json::$DATA", "memory.json."])
def test_la_memoria_de_asia_se_niega_sin_escribir(files, work, tool, flag, dicho):
    memoria = paths.MEMORY_FILE
    memoria.write_text('{"a": 1}', encoding="utf-8")
    encender(flag)

    answer = files.append_file(str(memoria.parent / dicho), "x")

    assert answer == "No lo hago: la memoria solo se cambia con sus acciones."
    assert memoria.read_text(encoding="utf-8") == '{"a": 1}' and tool.load_pending_change() is None


def test_un_enlace_duro_a_la_memoria_de_asia(files, work, tool):
    memoria = paths.MEMORY_FILE
    memoria.write_text('{"a": 1}', encoding="utf-8")
    os.link(memoria, work / "datos.json")

    answer = files.append_file("datos.json", "x")

    assert answer.startswith("No lo hago:") and memoria.read_text(encoding="utf-8") == '{"a": 1}'
    assert tool.load_pending_change() is None


@flags
def test_memory_json_de_otra_carpeta_pregunta_y_se_puede_confirmar(files, work, tool, flag):
    (work / "memory").mkdir()
    target = work / "memory" / "memory.json"
    target.write_text('{"a": 1}', encoding="utf-8")
    encender(flag)

    created = files.create_file("Memory/memory.json" if os.name == "nt" else "memory/memory.json", "{}")
    assert "ya existe" not in created and "No lo escribiré sin confirmación" in created
    assert target.read_text(encoding="utf-8") == '{"a": 1}'

    appended = files.append_file("memory\\memory.json" if os.name == "nt" else "./memory/memory.json", "x")
    assert "No lo escribiré sin confirmación" in appended
    assert target.read_text(encoding="utf-8") == '{"a": 1}'

    assert tool.apply_pending_change().startswith("Cambio aplicado")
    assert target.read_text(encoding="utf-8") == '{"a": 1}\nx'
