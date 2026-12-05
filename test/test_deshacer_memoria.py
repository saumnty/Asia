"""F1, deshacer: "deshaz eso", copia previa de la memoria y limpieza de copias viejas (todo en tmp_path)."""
import json
import os
import time

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.comandos2 import Comandos2
from core.permissions import PermissionEngine, puente
from core.permissions.undo import KEEP_DAYS, UndoJournal
from core.session import Session
from core.tasks import TaskList
from memory.memory_manager import MemoryManager
from test_confidencial import make_brain


@pytest.fixture
def brain(tmp_path, monkeypatch):
    """Brain con el flag encendido y la memoria y los pendientes en tmp_path."""
    work = tmp_path / "proyecto"
    work.mkdir()
    monkeypatch.setattr(Session, "user_cwd", work)
    monkeypatch.setattr(paths, "MEMORY_FILE", tmp_path / "memory" / "memory.json")
    SettingsManager.set_overrides({"asia_2_0": True})
    brain = make_brain()
    brain.memory = MemoryManager(paths.MEMORY_FILE)
    brain.memory.remember("color", "azul")
    return brain


def memoria(brain):
    return json.loads(brain.memory.memory_file.read_text(encoding="utf-8"))


def copias():
    folder = paths.UNDO_DIR / "copias"
    return sorted(folder.iterdir()) if folder.exists() else []


@pytest.mark.parametrize("frase", ["deshaz eso", "Deshaz eso.", "deshacer eso", "deshaz lo último", "deshaz lo ultimo"])
def test_deshaz_eso_restaura_la_memoria_tras_remember(brain, frase):
    brain.handle_remember("", {"key": "perro", "value": "Toby"})
    assert memoria(brain) == {"color": "azul", "perro": "Toby"}

    assert brain.process(frase) == "Deshecho: memory.json."
    assert memoria(brain) == {"color": "azul"}
    assert brain.process(frase) == "No hay nada que deshacer en esta sesión."


def test_deshacer_un_forget_confirmado_devuelve_el_dato(brain):
    assert brain.forget_confirmation("sí", "color") == "Listo. Olvidé el dato: color."
    assert memoria(brain) == {}

    assert brain.process("deshaz eso") == "Deshecho: memory.json."
    assert memoria(brain) == {"color": "azul"}


def test_varias_acciones_se_deshacen_de_la_ultima_a_la_primera(brain):
    brain.handle_remember("", {"key": "perro", "value": "Toby"})
    brain.handle_remember("", {"key": "color", "value": "rojo"})

    brain.process("deshaz eso")
    assert memoria(brain) == {"color": "azul", "perro": "Toby"}
    brain.process("deshaz eso")
    assert memoria(brain) == {"color": "azul"}


def test_pendientes_add_y_close_se_deshacen(brain):
    assert brain.handle_add_task("", {"text": "comprar pan"}) == "Anotado: comprar pan"
    assert brain.handle_add_task("", {"text": "llamar a Ana"}) == "Anotado: llamar a Ana"
    assert brain.handle_close_task("", {"number": "1"}) == "Hecho: comprar pan"
    assert [t["texto"] for t in TaskList().open_tasks()] == ["llamar a Ana"]

    assert brain.process("deshaz eso") == "Deshecho: pendientes.json."
    assert [t["texto"] for t in TaskList().open_tasks()] == ["comprar pan", "llamar a Ana"]
    brain.process("deshaz eso")
    assert [t["texto"] for t in TaskList().open_tasks()] == ["comprar pan"]
    brain.process("deshaz eso")                                   # el archivo no existía antes del primero
    assert not paths.TASKS_FILE.exists()


def test_lo_que_no_cambia_nada_no_deja_copia(brain):
    assert brain.forget_confirmation("sí", "no-existe") == "No tenía guardado ningún dato para: no-existe."
    assert copias() == []
    assert brain.process("deshaz eso") == "No hay nada que deshacer en esta sesión."


def test_si_la_memoria_cambio_despues_no_se_revierte_a_ciegas(brain):
    brain.handle_remember("", {"key": "perro", "value": "Toby"})
    brain.memory.remember("gato", "Misu")                          # sin pasar por el puente

    answer = brain.process("deshaz eso")
    assert "cambió después de esa acción" in answer
    assert memoria(brain) == {"color": "azul", "perro": "Toby", "gato": "Misu"}


def test_sin_el_flag_no_hay_copias_ni_frase(brain):
    SettingsManager.set_overrides({"asia_2_0": False})
    brain.handle_remember("", {"key": "perro", "value": "Toby"})
    brain.handle_add_task("", {"text": "comprar pan"})

    assert copias() == [] and not (paths.UNDO_DIR / "diario.jsonl").exists()
    assert puente.frase("deshaz eso", brain.settings) is None
    assert memoria(brain) == {"color": "azul", "perro": "Toby"}


def test_el_diario_no_puede_restaurar_sobre_otro_archivo(brain, tmp_path):
    victima = tmp_path / "proyecto" / "otro.json"
    victima.write_text("{}", encoding="utf-8")
    journal = puente.diario()
    entry_id = journal.new_id()
    journal.snapshot(entry_id, brain.memory.memory_file)
    journal.record_memory(entry_id, victima, True, "remember")

    assert "no es un archivo de memoria" in brain.process("deshaz eso")
    assert victima.read_text(encoding="utf-8") == "{}"


def test_deshacer_de_comandos2_ve_las_copias_de_la_memoria(brain):
    brain.handle_remember("", {"key": "perro", "value": "Toby"})
    comandos = Comandos2(puente.motor(brain.settings), journal=puente.diario(), settings=brain.settings)

    assert comandos.handle("/deshacer") == "Deshecho: memory.json."
    assert memoria(brain) == {"color": "azul"}


def test_una_regla_que_prohibe_recordar_tambien_prohibe_restaurar(brain):
    brain.handle_remember("", {"key": "perro", "value": "Toby"})
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text(json.dumps({"reglas": [
        {"id": "sin-memoria", "efecto": "prohibido", "herramienta": "asia", "accion": "remember"}]}), encoding="utf-8")

    assert brain.process("deshaz eso") != "Deshecho: memory.json."
    assert memoria(brain) == {"color": "azul", "perro": "Toby"}


# ------------------------------------------------------------ limpieza de copias viejas

def test_comandos2_borra_las_copias_de_mas_de_30_dias_al_crearse(tmp_path):
    journal = UndoJournal(tmp_path / "deshacer")
    journal.copies.mkdir(parents=True)
    vieja, nueva = journal.copies / ("a" * 12), journal.copies / ("b" * 12)
    vieja.write_text("vieja", encoding="utf-8")
    nueva.write_text("nueva", encoding="utf-8")
    hace = time.time() - (KEEP_DAYS + 1) * 86400
    os.utime(vieja, (hace, hace))

    Comandos2(PermissionEngine(folders=[tmp_path]), journal=journal)

    assert not vieja.exists() and nueva.exists()


def test_comandos2_sin_copias_no_falla(tmp_path):
    comandos = Comandos2(PermissionEngine(folders=[tmp_path]))
    assert comandos.journal.purge() == 0 and not paths.UNDO_DIR.exists()
