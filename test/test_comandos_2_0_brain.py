"""B2, paso 2: /permisos, /deshacer, /mcp y /laboratorio desde Brain, solo con el flag. Todo en tmp_path."""
import json

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.commands import COMMANDS_2_0, options_text, unknown_message
from core.permissions import puente
from core.session import Session
from core.window_session import WINDOW_REFUSES, window_conversation
from memory.memory_manager import MemoryManager
from test_confidencial import make_brain
from test_sesion_permisos import encender, escribir, sin_hilos


@pytest.fixture
def work(tmp_path, monkeypatch):
    folder = tmp_path / "proyecto"
    folder.mkdir()
    monkeypatch.setattr(Session, "user_cwd", folder)
    monkeypatch.setattr(paths, "MEMORY_FILE", tmp_path / "memory" / "memory.json")
    return folder


@pytest.fixture
def brain(work):
    encender()
    brain = make_brain()
    brain.permisos_interactivos = True
    brain.memory = MemoryManager(paths.MEMORY_FILE)
    yield brain
    brain.olvidar_permiso()
    brain.close_comandos2()


@pytest.mark.usefixtures("flag_apagado")
@pytest.mark.parametrize("comando", sorted(COMMANDS_2_0))
def test_sin_el_flag_son_comandos_desconocidos(work, comando):
    brain = make_brain()

    assert brain.process(comando) == unknown_message(comando)
    assert getattr(brain, "permisos", None) is None


@pytest.mark.usefixtures("flag_apagado")
def test_opciones_solo_los_lista_con_el_flag(work):
    brain = make_brain()
    sin = brain.process("/opciones")
    encender()
    con = brain.process("/opciones")

    assert sin == options_text() and "/permisos" not in sin
    assert con.startswith(sin) and all(name in con for name in COMMANDS_2_0)


def test_permisos_y_log_hoy(brain):
    assert brain.process("/permisos").startswith("Modo: normal. Hay alguien presente.")
    brain.process("recuerda lo que sea")
    brain.handle_remember("", {"key": "perro", "value": "Toby"})
    puente.resuelto("open_app", "Outlook", True)

    assert "open_app" in brain.process("/permisos log hoy")
    assert brain.last_action is None


def test_deshacer_la_memoria(brain):
    brain.handle_remember("", {"key": "perro", "value": "Toby"})

    assert brain.process("/deshacer") == "Deshecho: memory.json."
    assert brain.memory.recall("perro") is None


def test_deshacer_una_escritura_pregunta_y_el_si_por_voz_vale(brain):
    target = escribir()

    assert "s/N" in brain.process("/deshacer")
    puente.entrada("voz")
    assert brain.process("sí") == "Deshecho: nota.txt."
    assert target.read_text(encoding="utf-8") == "antes\n"


def test_el_permiso_de_sesion_sigue_en_el_comando_siguiente(brain, tmp_path):
    fuera = tmp_path / "fuera.txt"
    fuera.write_text("contenido de fuera", encoding="utf-8")
    pregunta = brain.process(f"/mcp leer {fuera}")

    assert "s/N" in pregunta and "contenido de fuera" not in pregunta
    brain.process("sí en esta sesión")

    assert "Permisos de esta sesión: 1" in brain.process("/permisos")
    assert "Quité 1" in brain.process("/permisos revocar sesion")


def test_mcp_lee_dentro_sin_preguntar_y_no_entra_en_el_historial(brain, work):
    (work / "nota.txt").write_text("secreto del proyecto", encoding="utf-8")

    assert "secreto del proyecto" in brain.process("/mcp leer nota.txt")
    assert brain.provider_router.history == [] and brain.last_action is None


def test_permisos_json_roto_no_ejecuta_nada(brain):
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text("{roto", encoding="utf-8")

    assert "no se puede leer" in brain.process("/permisos")


@pytest.mark.parametrize("texto", ["/permisos", "/deshacer", "/mcp", "/laboratorio", "deshaz eso"])
def test_desde_la_ventanita_no_se_hacen(brain, texto):
    target = escribir()

    with window_conversation(brain, {}):
        assert brain.process(texto) == WINDOW_REFUSES

    assert target.read_text(encoding="utf-8") == "nuevo\n" and sin_hilos()


def test_la_bitacora_anota_la_respuesta(brain):
    escribir()
    brain.process("/deshacer")
    brain.process("no")

    lines = paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[-1])["decision"] == "preguntar→no"


def test_las_confirmaciones_de_1_0_no_cambian_de_frase_con_el_flag(brain):
    brain.memory.remember("color", "azul")
    brain.intent_engine.detect = lambda text, model=None: {"action": "forget", "params": {"key": "color"}}

    assert brain.process("olvida color").startswith("¿Borro «color»? s/N")
    assert brain.process("sí") == "Listo. Olvidé el dato: color."
    assert SettingsManager().get("asia_2_0") is True
