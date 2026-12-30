"""Fallo del 3-dic: "agrega una línea a config/defaults.json" lo escribió sin preguntar (append_file sin el flag
asia_2_0 no consultaba al motor), rompió el JSON y Asia no arrancaba. Ahora ninguna acción escribe, anexa ni crea
los archivos protegidos, con o sin flag; y un JSON roto de config arranca con la última copia buena."""
import json
import os

import pytest

from config import settings_manager
from config.settings_manager import SettingsManager
from core import paths
from core.actions.code import is_protected_file
from core.permissions.engine import escritura_protegida
from core.session import Session
from tools.apply_changes_tool import ApplyChangesTool
from tools.file_tool import FileTool

DEFAULTS = '{\n    "a": 1,\n    "voice": {"x": 1}\n}\n'
flags = pytest.mark.parametrize("flag", [False, True], ids=["sin-flag", "con-flag"])


@pytest.fixture
def asia(tmp_path, monkeypatch):
    """Una raíz de Asia falsa con config/defaults.json, y la carpeta actual en ella."""
    root = tmp_path / "asia"
    (root / "config").mkdir(parents=True)
    (root / "config" / "defaults.json").write_text(DEFAULTS, encoding="utf-8")
    (root / "notas.txt").write_text("hola", encoding="utf-8")
    monkeypatch.setattr(paths, "PROJECT_ROOT", root)
    monkeypatch.setattr(Session, "user_cwd", root)
    monkeypatch.chdir(root)
    return root


def tools(tmp_path):
    changes = ApplyChangesTool(pending_file=tmp_path / "pendiente" / "pending.json", backup_dir=tmp_path / "bak")
    return FileTool(apply_changes_tool=changes), changes


def formas(root):
    absoluta = str(root / "config" / "defaults.json")
    formas = ["config/defaults.json", "./config/../config/defaults.json", absoluta]
    if os.name == "nt":         # en Linux son nombres de otros archivos
        formas += ["config\\defaults.json", "CONFIG/DEFAULTS.JSON", absoluta.replace("\\", "/"), absoluta.upper(),
                   "config/defaults.json.", "config/defaults.json::$DATA"]
    return formas


@flags
def test_append_y_create_no_tocan_defaults_por_ninguna_forma(asia, tmp_path, flag):
    SettingsManager.set_overrides({"asia_2_0": flag})
    tool, changes = tools(tmp_path)
    original = (asia / "config" / "defaults.json").read_bytes()

    for ruta in formas(asia):
        for respuesta in (tool.append_file(ruta, '"b": 2'), tool.create_file(ruta, "{}")):
            assert "protegido" in respuesta, (ruta, respuesta)
        assert (asia / "config" / "defaults.json").read_bytes() == original
        assert not changes.pending_file.exists(), ruta


@flags
def test_desde_otra_carpeta_con_ruta_absoluta(asia, tmp_path, monkeypatch, flag):
    SettingsManager.set_overrides({"asia_2_0": flag})
    otra = tmp_path / "otra"
    otra.mkdir()
    monkeypatch.chdir(otra)
    monkeypatch.setattr(Session, "user_cwd", otra)
    tool, changes = tools(tmp_path)
    original = (asia / "config" / "defaults.json").read_bytes()

    for ruta in (str(asia / "config" / "defaults.json"), str(asia / "config" / "defaults.json").replace("\\", "/")):
        assert "protegido" in tool.append_file(ruta, "x")
        assert "protegido" in tool.create_file(ruta, "x")
        assert "protegido" in tool.create_file(str(asia / "config" / "settings.json"), "{}")

    assert (asia / "config" / "defaults.json").read_bytes() == original
    assert not (asia / "config" / "settings.json").exists()
    assert not changes.pending_file.exists()


@flags
def test_otros_protegidos_de_config_no_se_crean(asia, tmp_path, flag):
    SettingsManager.set_overrides({"asia_2_0": flag})
    tool, _ = tools(tmp_path)

    for nombre in ("settings.json", "apps.json", "apps_learned.json", "permisos.json"):
        assert "protegido" in tool.create_file(f"config/{nombre}", "{}")
        assert not (asia / "config" / nombre).exists()


@flags
def test_apply_change_no_propone_ni_aplica_sobre_defaults(asia, tmp_path, flag):
    SettingsManager.set_overrides({"asia_2_0": flag})
    _, changes = tools(tmp_path)
    original = (asia / "config" / "defaults.json").read_bytes()

    assert "protegido" in changes.propose_change("config/defaults.json", "{}")
    assert not changes.pending_file.exists()

    # Un pendiente que ya estaba (de antes del arreglo) tampoco se aplica con "confirmar cambio".
    changes.pending_file.parent.mkdir(parents=True, exist_ok=True)
    changes.pending_file.write_text(json.dumps({
        "file_path": "config/defaults.json", "absolute_path": str(asia / "config" / "defaults.json"),
        "old_hash": None, "old_content": "", "new_content": "roto", "diff": ""}), encoding="utf-8")
    assert "protegido" in changes.apply_pending_change()
    assert (asia / "config" / "defaults.json").read_bytes() == original
    assert not changes.pending_file.exists()


def test_un_archivo_normal_se_sigue_anexando(asia, tmp_path):
    tool, _ = tools(tmp_path)

    assert tool.append_file("notas.txt", "más").startswith("Archivo actualizado")
    assert (asia / "notas.txt").read_text(encoding="utf-8") == "hola\nmás"
    assert escritura_protegida("notas.txt") is None
    # Un config/defaults.json de otro proyecto no es el de Asia.
    assert escritura_protegida(str(tmp_path / "otro" / "config" / "defaults.json")) is None


def test_generate_code_y_refactor_lo_tratan_como_protegido(asia):
    assert is_protected_file("config/defaults.json")
    assert is_protected_file(str(asia / "CONFIG" / "Defaults.json"))
    assert not is_protected_file("notas.txt")


# ------------------------------------------------------------ JSON roto de config

@pytest.fixture
def config(tmp_path):
    defaults = tmp_path / "cfg" / "defaults.json"
    defaults.parent.mkdir()
    defaults.write_text(DEFAULTS, encoding="utf-8")
    local = tmp_path / "cfg" / "settings.json"
    local.write_text('{"b": 2}', encoding="utf-8")
    return defaults, local


def test_defaults_roto_arranca_con_la_ultima_copia_buena(config, capsys):
    defaults, local = config
    manager = SettingsManager(defaults, local)
    assert manager.load() == {"a": 1, "voice": {"x": 1}, "b": 2}     # guarda la copia buena

    roto = DEFAULTS + '"c": 3\n'                                     # Extra data, como el 3-dic
    defaults.write_text(roto, encoding="utf-8")

    assert SettingsManager(defaults, local).load() == {"a": 1, "voice": {"x": 1}, "b": 2}
    aviso = capsys.readouterr().err
    assert "defaults.json" in aviso and "línea 5" in aviso and "copia buena" in aviso
    assert defaults.read_text(encoding="utf-8") == roto               # el roto no se toca
    # Avisa una vez por proceso, no en cada get().
    SettingsManager(defaults, local).get("a")
    assert capsys.readouterr().err == ""


def test_la_copia_buena_va_a_data_config_buena_para_los_archivos_de_asia(tmp_path):
    assert SettingsManager().good_copy_dir == tmp_path / "config_buena"     # el conftest la lleva a tmp
    assert settings_manager.GOOD_COPY_DIR == tmp_path / "config_buena"


def test_defaults_roto_sin_copia_sale_con_mensaje_claro(config):
    defaults, local = config
    defaults.write_text('{"a": 1}}', encoding="utf-8")

    with pytest.raises(SystemExit) as salida:
        SettingsManager(defaults, local).load()

    mensaje = str(salida.value.code)
    assert "defaults.json" in mensaje and "línea 1" in mensaje and "Traceback" not in mensaje


def test_settings_roto_sin_copia_usa_los_valores_por_defecto(config, capsys):
    defaults, local = config
    local.write_text('{"b": 2,,}', encoding="utf-8")

    assert SettingsManager(defaults, local).load() == {"a": 1, "voice": {"x": 1}}
    assert "settings.json" in capsys.readouterr().err


def test_set_sobre_settings_roto_no_lo_destruye(config, capsys):
    defaults, local = config
    roto = '{"b": 2, "clave_mia": "x",}'
    local.write_text(roto, encoding="utf-8")
    manager = SettingsManager(defaults, local)

    manager.set("provider", "gemini")

    assert local.read_text(encoding="utf-8") == roto
    assert manager.get("provider") == "gemini"                       # vale en esta sesión
    assert "No guardo" in capsys.readouterr().err


def test_set_normal_sigue_escribiendo(config):
    defaults, local = config
    SettingsManager(defaults, local).set("provider", "gemini")
    assert json.loads(local.read_text(encoding="utf-8")) == {"b": 2, "provider": "gemini"}


def test_la_copia_se_actualiza_al_cambiar_el_archivo(config):
    defaults, local = config
    manager = SettingsManager(defaults, local)
    manager.load()
    defaults.write_text('{"a": 9}', encoding="utf-8")
    manager.load()
    defaults.write_text("{roto", encoding="utf-8")

    assert manager.get("a") == 9
    assert os.path.exists(manager.good_copy_dir / "defaults.json")
