"""Mensajes de rutas: una carpeta no es un archivo (antes, un PermissionError sin capturar) y una ruta de red no es
«un archivo protegido de Asia». Carpetas temporales, sin red."""
import pytest

from core.permissions.engine import es_ruta_de_red
from tools.apply_changes_tool import ApplyChangesTool
from tools.file_tool import FileTool

BS = chr(92)


@pytest.fixture
def tool(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    herramienta = FileTool(ApplyChangesTool(pending_file=tmp_path / "datos" / "pending.json", backup_dir=tmp_path / "copias"))
    herramienta.base_dir = tmp_path
    return herramienta


@pytest.mark.parametrize("nombre", [".vscode", "otra", "a/b"])
def test_crear_o_anexar_sobre_una_carpeta_dice_que_es_una_carpeta(tool, tmp_path, nombre):
    (tmp_path / nombre).mkdir(parents=True, exist_ok=True)

    for respuesta in (tool.create_file(nombre, "x"), tool.append_file(nombre, "x"),
                      tool.apply_changes_tool.propose_change(nombre, "x")):
        assert "es una carpeta, no un archivo" in respuesta

    assert list((tmp_path / nombre).iterdir()) == [] and not (tmp_path / "datos" / "pending.json").exists()


@pytest.mark.parametrize("ruta", ["//srv/share/x.txt", BS * 2 + "srv" + BS + "share" + BS + "x.txt", BS * 2 + "?" + BS + "UNC" + BS + "s" + BS + "x"])
def test_una_ruta_de_red_dice_que_es_de_red_y_no_que_esta_protegida(tool, ruta):
    assert es_ruta_de_red(ruta)

    for respuesta in (tool.create_file(ruta, "x"), tool.append_file(ruta, "x")):
        assert "ruta de red o de un dispositivo" in respuesta and "archivo protegido" not in respuesta


@pytest.mark.parametrize("relativa", ["config/defaults.json", "config/settings.json"])
def test_lo_protegido_de_verdad_sigue_diciendo_protegido(relativa):
    # Solo se pregunta por el motivo (puente.protegido no escribe nada): la ruta es la real del proyecto.
    from core import paths
    from core.permissions import puente

    ruta = paths.PROJECT_ROOT / relativa

    assert not es_ruta_de_red(ruta)
    for accion in ("create_file", "append_file"):
        assert "es un archivo protegido" in puente.protegido(accion, ruta)


def test_una_ruta_local_normal_no_es_de_red(tool, tmp_path):
    assert not es_ruta_de_red("a.txt") and not es_ruta_de_red(str(tmp_path / "a.txt")) and not es_ruta_de_red("")
    assert tool.create_file("nuevo.txt", "hola").startswith("Archivo creado")
