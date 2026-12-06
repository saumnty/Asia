"""file_tool escribe con reemplazo atómico: un corte a mitad no deja el archivo cortado ni con basura al lado, y anexar
no cambia los bytes que ya tenía (ni sus finales de línea). Carpetas temporales."""
import os

import pytest

from core import atomic_write
from tools.apply_changes_tool import ApplyChangesTool
from tools.file_tool import FileTool


@pytest.fixture
def tool(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    herramienta = FileTool(ApplyChangesTool(pending_file=tmp_path / "datos" / "pending.json", backup_dir=tmp_path / "copias"))
    herramienta.base_dir = tmp_path
    return herramienta


def sobras(carpeta):
    return [p.name for p in carpeta.iterdir() if p.name.endswith(".tmp")]


def test_crear_escribe_lo_mismo_que_antes_y_no_deja_temporales(tool, tmp_path):
    assert tool.create_file("a/b.txt", "hola\nmundo").startswith("Archivo creado")

    referencia = tmp_path / "ref.txt"
    referencia.write_text("hola\nmundo", encoding="utf-8")
    assert (tmp_path / "a" / "b.txt").read_bytes() == referencia.read_bytes()
    assert sobras(tmp_path / "a") == []


@pytest.mark.parametrize("original", [b"uno\ntres\n", b"uno\r\ntres\r\n", b"sin salto", b"\xef\xbb\xbfcon bom\n"])
def test_anexar_deja_los_bytes_de_antes_y_agrega_como_open_a(tool, tmp_path, original):
    archivo, referencia = tmp_path / "x.txt", tmp_path / "ref.txt"
    archivo.write_bytes(original)
    referencia.write_bytes(original)
    with open(referencia, "a", encoding="utf-8") as f:
        f.write("\n" + "añadida")

    assert tool.append_file("x.txt", "añadida").startswith("Archivo actualizado")

    assert archivo.read_bytes() == referencia.read_bytes() and archivo.read_bytes().startswith(original)
    assert sobras(tmp_path) == []


def test_un_corte_al_reemplazar_deja_el_archivo_intacto_y_sin_temporal(tool, tmp_path, monkeypatch):
    archivo = tmp_path / "x.txt"
    archivo.write_bytes(b"original\n")

    def falla(origen, destino):
        raise OSError("se cortó")

    monkeypatch.setattr(atomic_write.os, "replace", falla)

    with pytest.raises(OSError):
        tool.append_file("x.txt", "nueva")
    with pytest.raises(OSError):
        tool.create_file("nuevo.txt", "contenido")

    assert archivo.read_bytes() == b"original\n" and not (tmp_path / "nuevo.txt").exists() and sobras(tmp_path) == []


def test_write_bytes_atomic_conserva_los_permisos_y_no_traduce(tmp_path):
    destino = tmp_path / "d.bin"
    destino.write_bytes(b"a")
    os.chmod(destino, 0o444 | 0o200)

    atomic_write.write_bytes_atomic(destino, b"x\ny\r\nz")

    assert destino.read_bytes() == b"x\ny\r\nz" and sobras(tmp_path) == []


def test_anexar_a_un_archivo_de_solo_lectura_falla_limpio_sin_temporal(tool, tmp_path):
    import stat

    destino = tmp_path / "ro.txt"
    destino.write_text("a", encoding="utf-8")
    os.chmod(destino, stat.S_IREAD)

    try:
        with pytest.raises(PermissionError):
            atomic_write.write_bytes_atomic(destino, b"b")
        with pytest.raises(PermissionError):
            atomic_write.write_text_atomic(destino, "b")
    finally:
        os.chmod(destino, stat.S_IWRITE | stat.S_IREAD)

    assert sobras(tmp_path) == [] and destino.read_text(encoding="utf-8") == "a"


def test_anexar_por_un_enlace_simbolico_escribe_en_el_destino(tool, tmp_path):
    real = tmp_path / "real.txt"
    real.write_text("uno", encoding="utf-8")
    try:
        os.symlink(real, tmp_path / "enlace.txt")
    except (OSError, NotImplementedError):
        pytest.skip("sin permiso para crear enlaces simbólicos")

    tool.append_file("enlace.txt", "dos")

    assert (tmp_path / "enlace.txt").is_symlink() and "dos" in real.read_text(encoding="utf-8")
