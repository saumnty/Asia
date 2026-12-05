"""Un pending_change.json forjado con una ruta de red o de dispositivo se niega sin tocar la ruta (ni exists, ni
stat, ni resolve, ni open): no provoca acceso a red. Sin red real: se vigilan las funciones del sistema de
archivos y ninguna puede recibir la ruta."""
import builtins
import io
import json
import os

import pytest

from core.permissions import enlaces
from tools.apply_changes_tool import ApplyChangesTool, remote_or_device

MARCA = "srvasia"
REMOTAS = [rf"\\{MARCA}\recurso\a.py", f"//{MARCA}/recurso/a.py", rf"\\?\UNC\{MARCA}\recurso\a.py",
           rf"\\.\pipe\{MARCA}", rf"\??\UNC\{MARCA}\a.py", rf"\\?\GLOBALROOT\Device\{MARCA}",
           rf"\\.\PhysicalDrive0{MARCA}", rf"C:\{MARCA}\NUL", rf"C:\{MARCA}\com1.txt", rf"C:\{MARCA}\CON .py",
           rf"/\{MARCA}\recurso\a.py", rf"\\?\\\{MARCA}\recurso\a.py"]


@pytest.fixture
def tool(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    apply = ApplyChangesTool(pending_file=tmp_path / "estado" / "pendiente.json", backup_dir=tmp_path / "copias")
    apply.settings = {}
    return apply


@pytest.fixture
def vigilado(monkeypatch):
    """Cada función del sistema de archivos falla la prueba si recibe una ruta con MARCA."""
    tocadas = []

    def vigilar(modulo, nombre):
        original = getattr(modulo, nombre)

        def envuelta(*args, **kwargs):
            if MARCA.lower() in repr((args, kwargs)).lower():
                tocadas.append((nombre, args))
                raise AssertionError(f"{nombre} tocó la ruta: {args}")
            return original(*args, **kwargs)

        monkeypatch.setattr(modulo, nombre, envuelta)

    for nombre in ("stat", "lstat", "open", "scandir", "listdir", "mkdir", "makedirs", "replace", "remove",
                   "unlink", "chmod", "link"):
        vigilar(os, nombre)
    for nombre in ("exists", "isfile", "isdir", "realpath", "samefile", "getsize"):
        vigilar(os.path, nombre)
    vigilar(builtins, "open")
    vigilar(io, "open")
    vigilar(enlaces, "nombres_en_windows")
    return tocadas


def forjar(tool, tmp_path, **campos):
    datos = {"file_path": "a.py", "absolute_path": str(tmp_path / "a.py"), "base_dir": str(tmp_path),
             "old_hash": None, "old_links": 0, "old_id": None, "new_content": "malo\n"}
    datos.update(campos)
    tool.pending_file.write_text(json.dumps(datos), encoding="utf-8")


@pytest.mark.parametrize("ruta", REMOTAS)
@pytest.mark.parametrize("campo", ["absolute_path", "file_path", "base_dir"])
def test_pendiente_con_ruta_remota_se_niega_sin_tocarla(tool, tmp_path, vigilado, ruta, campo):
    forjar(tool, tmp_path, **{campo: ruta})

    assert "red o de un dispositivo" in tool.show_pending_change()
    assert "red o de un dispositivo" in tool.repropose_pending_change()
    forjar(tool, tmp_path, **{campo: ruta})
    respuesta = tool.apply_pending_change()

    assert respuesta.startswith("No lo aplico") and "red o de un dispositivo" in respuesta
    assert not tool.pending_file.exists() and not (tmp_path / "a.py").exists()
    assert vigilado == []


@pytest.mark.parametrize("ruta", REMOTAS[:3])
def test_proponer_a_una_ruta_remota_no_la_toca(tool, vigilado, ruta):
    assert tool.propose_change(ruta, "x").startswith("No lo hago")
    assert not tool.pending_file.exists() and vigilado == []


@pytest.mark.parametrize("ruta", [r"C:\Asia\a.py", "C:/Asia/a.py", r"\\?\C:\Asia\a.py", r"\\.\C:\Asia\a.py",
                                  "a.py", r"sub\consola.py", r"C:\Asia\nulo.txt", r"C:\Asia\COM10.txt"])
def test_rutas_locales_no_cuentan(ruta):
    assert not remote_or_device(ruta)


def test_un_pendiente_local_se_sigue_aplicando(tool, tmp_path, vigilado):
    tool.propose_change("a.py", "x = 1\n")

    assert tool.apply_pending_change().startswith("Cambio aplicado")
    assert (tmp_path / "a.py").read_text(encoding="utf-8") == "x = 1\n"
