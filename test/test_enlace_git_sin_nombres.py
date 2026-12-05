"""Enlaces duros a .git: si Windows no dice los otros nombres se niega, y al aplicar no se escribe a través
del enlace (un enlace puesto entre comprobar y escribir no recibe nada)."""
import json
import os

import pytest

from core.permissions import enlaces, puente
from tools.apply_changes_tool import ApplyChangesTool, file_hash, file_id, link_count


@pytest.fixture
def tool(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    apply = ApplyChangesTool(pending_file=tmp_path / "estado" / "pendiente.json", backup_dir=tmp_path / "copias")
    apply.settings = {}
    return apply


def test_sin_los_otros_nombres_no_se_propone(tool, tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_text("original", encoding="utf-8")
    os.link(tmp_path / "a.txt", tmp_path / "b.txt")
    monkeypatch.setattr(enlaces, "otros_nombres", lambda ruta, carpetas=(): None)

    respuesta = tool.propose_change("b.txt", "malo")

    assert respuesta.startswith("No lo hago") and "no pude saber" in respuesta
    assert not tool.pending_file.exists()


def test_sin_los_otros_nombres_no_se_aplica(tool, tmp_path, monkeypatch):
    destino = tmp_path / "b.txt"
    destino.write_text("original", encoding="utf-8")
    os.link(destino, tmp_path / "a.txt")
    real = destino.resolve()
    tool.pending_file.write_text(json.dumps({
        "file_path": "b.txt", "absolute_path": str(real), "base_dir": str(tmp_path),
        "old_hash": file_hash(real), "old_links": link_count(real), "old_id": file_id(real),
        "new_content": "malo"}), encoding="utf-8")
    monkeypatch.setattr(enlaces, "otros_nombres", lambda ruta, carpetas=(): None)

    assert tool.apply_pending_change().startswith("No lo hago")
    assert destino.read_text(encoding="utf-8") == "original"
    assert not tool.pending_file.exists()


def test_enlace_puesto_entre_comprobar_y_escribir_no_recibe_nada(tool, tmp_path, monkeypatch):
    destino = tmp_path / "notes.txt"
    destino.write_text("original", encoding="utf-8")
    hook = tmp_path / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(parents=True)
    tool.propose_change("notes.txt", "nuevo")
    resuelto = puente.resuelto

    def enlazar_justo_antes(*args, **kwargs):     # lo último antes de escribir: ya pasaron todas las comprobaciones
        os.link(destino, hook)
        return resuelto(*args, **kwargs)

    monkeypatch.setattr(puente, "resuelto", enlazar_justo_antes)

    assert tool.apply_pending_change().startswith("Cambio aplicado")
    assert destino.read_text(encoding="utf-8") == "nuevo"
    assert hook.read_text(encoding="utf-8") == "original"
