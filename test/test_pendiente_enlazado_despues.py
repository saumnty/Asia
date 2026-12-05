"""Lo que cambia entre proponer y confirmar (unión a .vscode, enlace duro) se revalida y no se escribe."""
import os

import pytest

from tools.apply_changes_tool import ApplyChangesTool


@pytest.fixture
def caso(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".vscode").mkdir()
    victima = tmp_path / ".vscode" / "tasks.json"
    victima.write_text("original", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    tool = ApplyChangesTool(pending_file=tmp_path / "estado" / "pendiente.json", backup_dir=tmp_path / "copias")
    tool.settings = {}
    return tmp_path, tool, victima


def rechazado(tool, victima):
    respuesta = tool.apply_pending_change()

    assert respuesta.startswith("No lo aplico")
    assert victima.read_text(encoding="utf-8") == "original"
    assert not tool.pending_file.exists()


@pytest.mark.skipif(os.name != "nt", reason="uniones de Windows")
def test_carpeta_cambiada_por_union_a_vscode(caso):
    import _winapi

    raiz, tool, victima = caso
    tool.propose_change("sub/tasks.json", "malo")
    (raiz / "sub").rmdir()
    _winapi.CreateJunction(str(raiz / ".vscode"), str(raiz / "sub"))

    rechazado(tool, victima)


@pytest.mark.parametrize("contenido_previo", [None, "original"])
def test_destino_cambiado_por_enlace_duro(caso, contenido_previo):
    raiz, tool, victima = caso
    destino = raiz / "sub" / "notas.txt"
    if contenido_previo is not None:
        destino.write_text(contenido_previo, encoding="utf-8")

    tool.propose_change("sub/notas.txt", "malo")
    destino.unlink(missing_ok=True)
    os.link(victima, destino)

    rechazado(tool, victima)


def test_sin_cambios_se_aplica(caso):
    raiz, tool, _ = caso
    tool.propose_change("sub/notas.txt", "nuevo")

    assert tool.apply_pending_change().startswith("Cambio aplicado")
    assert (raiz / "sub" / "notas.txt").read_text(encoding="utf-8") == "nuevo"
