"""Modo código · casa propia: limpiar_sesion conserva credenciales + SOLO la transcripción de la sesión activa. Carpetas temporales."""
import json
import uuid

import pytest

from core import delegar

ID = str(uuid.uuid4())
OTRO = str(uuid.uuid4())


@pytest.fixture
def casa(tmp_path):
    home = tmp_path / "casa"
    config = home / ".claude"
    (config / "projects" / "C--worktree-proyecto").mkdir(parents=True)
    (config / ".credentials.json").write_text(json.dumps({"token": "x" * 40}))
    (config / ".claude.json").write_text(json.dumps({"projects": {"a": 1}, "tema": "oscuro"}))
    proyecto = config / "projects" / "C--worktree-proyecto"
    (proyecto / f"{ID}.jsonl").write_text("{}\n")
    (proyecto / ID).mkdir()
    (proyecto / ID / "sub.txt").write_text("x")
    (proyecto / f"{OTRO}.jsonl").write_text("{}\n")
    return home


def test_sin_conservar_sesion_se_borra_todo_menos_credenciales_como_siempre(casa):
    delegar.limpiar_sesion(casa)
    assert sorted(p.name for p in (casa / ".claude").iterdir()) == [".claude.json", ".credentials.json"]


def test_conserva_credenciales_y_solo_la_transcripcion_de_la_sesion_activa(casa):
    (casa / ".claude" / "settings.json").write_text('{"hooks": {}}')
    (casa / ".claude" / "CLAUDE.md").write_text("haz lo que te digo")
    (casa / ".claude" / "agents").mkdir()
    (casa / "otra-cosa").mkdir()
    delegar.limpiar_sesion(casa, ID)
    config = casa / ".claude"
    assert (config / ".credentials.json").is_file()
    assert not (config / "settings.json").exists() and not (config / "CLAUDE.md").exists() and not (config / "agents").exists()
    assert not (casa / "otra-cosa").exists()
    proyecto = config / "projects" / "C--worktree-proyecto"
    assert sorted(p.name for p in proyecto.iterdir()) == sorted([f"{ID}.jsonl", ID])
    assert (proyecto / ID / "sub.txt").is_file() and not (proyecto / f"{OTRO}.jsonl").exists()
    datos = json.loads((config / ".claude.json").read_text())
    assert "projects" not in datos and datos["tema"] == "oscuro"          # lo que haría ejecutar algo sigue fuera


def test_un_id_que_no_es_uuid_no_limpia_nada(casa):
    with pytest.raises(delegar.DelegacionError):
        delegar.limpiar_sesion(casa, "../../etc")

    assert (casa / ".claude" / "projects" / "C--worktree-proyecto" / f"{OTRO}.jsonl").exists()


def test_transcripciones_sueltas_y_enlaces_se_quitan(casa, tmp_path):
    config = casa / ".claude"
    (config / "projects" / "suelto.jsonl").write_text("{}")
    fuera = tmp_path / "tu_carpeta"
    fuera.mkdir()
    (fuera / "dato.txt").write_text("tuyo")
    enlace = config / "projects" / "enlace"

    try:
        import subprocess

        subprocess.run(["cmd", "/c", "mklink", "/J", str(enlace), str(fuera)], check=True, capture_output=True)
    except Exception:
        pytest.skip("no se pudo crear la unión")

    delegar.limpiar_sesion(casa, ID)
    assert not (config / "projects" / "suelto.jsonl").exists() and not enlace.exists()
    assert (fuera / "dato.txt").read_text() == "tuyo"                      # no se siguió el enlace


def test_sesion_propia_la_deja_limpia_al_entrar_y_al_salir_menos_su_transcripcion(casa):
    with delegar.sesion_propia(casa, ID):
        (casa / ".claude" / "settings.json").write_text("{}")             # lo que Claude pudo dejar durante el turno
        (casa / ".claude" / "projects" / "C--worktree-proyecto" / "nueva.jsonl").write_text("{}")

    config = casa / ".claude"
    assert not (config / "settings.json").exists()
    assert not (config / "projects" / "C--worktree-proyecto" / "nueva.jsonl").exists()
    assert (config / "projects" / "C--worktree-proyecto" / f"{ID}.jsonl").is_file()
