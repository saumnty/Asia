"""F1, puente 1.0 → motor: las confirmaciones de 1.0 quedan en logs/permisos.jsonl sin cambiar lo que se ve,
y solo una política fija del motor las detiene. Todo en tmp_path: sin red, sin Ollama, sin logs/ real."""
import json
from types import SimpleNamespace

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.actions import sandbox as sandbox_actions
from core.actions.memory import MemoryActions
from core.actions.sandbox import SandboxActions
from core.brain import app_confirmation
from core.permissions import PermissionEngine, Request, puente
from core.session import Session
from memory.memory_manager import MemoryManager
from test_confidencial import cwd, interactive, make_brain  # noqa: F401 (cwd es un fixture)
from tools.app_tool import AppTool
from tools.apply_changes_tool import ApplyChangesTool


def bitacora():
    path = paths.PERMISSIONS_AUDIT_FILE
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def ultima():
    return bitacora()[-1]


@pytest.fixture
def work(tmp_path, monkeypatch):
    folder = tmp_path / "proyecto"
    folder.mkdir()
    monkeypatch.setattr(Session, "user_cwd", folder)
    return folder


@pytest.fixture
def brain(tmp_path, work):
    brain = make_brain()
    brain.intent_engine = SimpleNamespace(detect=lambda text, model=None: (
        {"action": "forget", "params": {"key": text.split(" ", 1)[1]}} if text.startswith("olvida ")
        else {"action": "chat", "params": {}}))
    brain.memory = MemoryManager(tmp_path / "memoria.json")
    brain.memory.remember("color", "azul-secreto")
    return brain


# ------------------------------------------------------------ la bitácora de las pruebas va a tmp

def test_la_bitacora_de_las_pruebas_no_es_la_real(tmp_path):
    real = paths.PROJECT_ROOT / "logs" / "permisos.jsonl"
    before = real.stat().st_size if real.exists() else None

    puente.resuelto("open_app", "Outlook", True)

    assert paths.PERMISSIONS_AUDIT_FILE == tmp_path / "logs" / "permisos.jsonl"
    assert len(bitacora()) == 1
    assert (real.stat().st_size if real.exists() else None) == before


# ------------------------------------------------------------ forget

def test_forget_con_un_si_queda_anotado_sin_el_dato(brain):
    assert brain.process("olvida color").startswith("¿Borro «color»? s/N")
    assert bitacora() == []                                   # preguntar no anota nada: lo anota la respuesta
    assert brain.process("sí") == "Listo. Olvidé el dato: color."

    entry = ultima()
    assert (entry["herramienta"], entry["accion"], entry["nivel"]) == ("asia", "forget", "escribir")
    assert (entry["decision"], entry["decidio"], entry["alcance"]) == ("preguntar→si", "usuario:texto", "una vez")
    assert entry["sesion"] == puente.SESION and entry["parametros"] == {"objetivo": ""}
    raw = paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8")
    assert "color" not in raw and "azul-secreto" not in raw


@pytest.mark.parametrize("respuesta, decidio, mensaje", [
    ("no", "usuario:texto", "Vale, no borro «color»."),
    ("qué hora es", "sin-respuesta", None),
])
def test_forget_sin_un_si(brain, respuesta, decidio, mensaje):
    brain.process("olvida color")
    answer = brain.process(respuesta)

    if mensaje:
        assert answer == mensaje
    assert (ultima()["decision"], ultima()["decidio"]) == ("preguntar→no", decidio)
    assert brain.memory.recall("color") == "azul-secreto"


def test_la_respuesta_dicha_queda_como_voz(brain):
    brain.process("olvida color")
    puente.entrada("voz")
    brain.process("sí")
    assert ultima()["decidio"] == "usuario:voz"

    puente.entrada("otra cosa")                               # solo voz o texto
    puente.resuelto("open_app", "Outlook", True)
    assert ultima()["decidio"] == "usuario:texto"


def test_un_brain_de_prueba_sin_ajustes_no_se_rompe():
    falso = SimpleNamespace(memory=SimpleNamespace(forget=lambda key: True, remember=lambda key, value: None))

    assert MemoryActions.forget_confirmation(falso, "sí", "color") == "Listo. Olvidé el dato: color."
    assert MemoryActions.handle_remember(falso, "", {"key": "a", "value": "b"}).startswith("Entendido.")
    assert ultima()["decision"] == "preguntar→si"


# ------------------------------------------------------------ apply_change

@pytest.fixture
def tool(tmp_path):
    return ApplyChangesTool(pending_file=tmp_path / "memoria" / "pending.json", backup_dir=tmp_path / "bak")


def test_confirmar_cambio_queda_anotado_y_escribe_igual(tool, work):
    target = work / "a.py"
    target.write_text("x = 1\n", encoding="utf-8")
    tool.propose_change(str(target), "x = 2\n")

    assert tool.apply_pending_change() == f"Cambio aplicado correctamente en: {target}"
    assert target.read_text(encoding="utf-8") == "x = 2\n"
    entry = ultima()
    assert (entry["accion"], entry["decision"], entry["decidio"]) == ("apply_change", "preguntar→si", "usuario:texto")
    assert entry["parametros"]["objetivo"] == "a.py" and "x = 2" not in json.dumps(entry)


def test_cancelar_cambio_queda_anotado(tool, work):
    tool.propose_change(str(work / "a.py"), "x = 2\n")

    assert tool.cancel_pending_change() == "Cambio cancelado."
    assert (ultima()["accion"], ultima()["decision"]) == ("apply_change", "preguntar→no")
    assert not (work / "a.py").exists()


@pytest.mark.usefixtures("flag_apagado")
@pytest.mark.parametrize("nombre, regla", [(".env", "secretos"), ("clave.pem", "secretos")])
def test_el_motor_prohibe_aplicar_un_cambio_sobre_secretos(tool, work, nombre, regla):
    target = work / nombre
    target.write_text("A=1\n", encoding="utf-8")
    tool.propose_change(str(target), "A=2\n")

    answer = tool.apply_pending_change()

    assert answer.startswith("No lo hago:") and nombre in answer
    assert target.read_text(encoding="utf-8") == "A=1\n"
    assert (ultima()["decision"], ultima()["regla"]) == ("negar", regla)
    assert tool.load_pending_change() is not None             # sigue pendiente: «cancelar cambio» lo descarta


@pytest.mark.parametrize("nombre, regla", [(".env", "secretos"), ("clave.pem", "secretos")])
def test_con_el_flag_un_cambio_sobre_secretos_ni_se_propone(tool, work, nombre, regla):
    SettingsManager().set("asia_2_0", True)
    target = work / nombre
    target.write_text("A=1\n", encoding="utf-8")

    answer = tool.propose_change(str(target), "A=2\n")

    assert answer.startswith("No lo hago:") and nombre in answer
    assert tool.load_pending_change() is None
    assert target.read_text(encoding="utf-8") == "A=1\n"
    assert (ultima()["decision"], ultima()["regla"]) == ("negar", regla)


def test_el_motor_prohibe_aplicar_un_cambio_sobre_un_archivo_protegido(tool, tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(Session, "user_cwd", tmp_path)
    target = tmp_path / "config" / "settings.json"
    target.parent.mkdir()
    target.write_text("{}", encoding="utf-8")
    # Ni se propone (con o sin flag): no queda un "confirmar cambio" pendiente sobre él.
    assert "archivo protegido" in tool.propose_change(str(target), '{"asia_2_0": true}')
    assert tool.load_pending_change() is None
    assert target.read_text(encoding="utf-8") == "{}"
    assert ultima()["regla"] == "protegido"


# ------------------------------------------------------------ run_sandbox

class Pendiente:
    def __init__(self):
        self.data = {"label": "prueba.py", "script_name": "prueba.py", "code": "print(1)"}

    def load(self):
        return self.data

    def clear(self):
        self.data = None


@pytest.fixture
def sandbox(monkeypatch):
    monkeypatch.setattr(sandbox_actions, "format_result", lambda label, result, timeout: f"corrió {label}")
    runner = SimpleNamespace(timeout=1, run=lambda code, name: "resultado")
    return SimpleNamespace(pending_run=Pendiente(), sandbox=lambda: runner)


def test_confirmar_ejecucion_queda_anotado(sandbox):
    assert SandboxActions.confirm_run(sandbox) == "corrió prueba.py"
    entry = ultima()
    assert (entry["accion"], entry["nivel"], entry["decision"]) == ("run_sandbox", "ejecutar", "preguntar→si")
    assert entry["parametros"]["objetivo"] == "prueba.py" and "print(1)" not in json.dumps(entry)


def test_cancelar_ejecucion_queda_anotado(sandbox):
    assert SandboxActions.cancel_run(sandbox) == "Ejecución cancelada."
    assert (ultima()["accion"], ultima()["decision"]) == ("run_sandbox", "preguntar→no")
    assert SandboxActions.cancel_run(sandbox) == "No hay ninguna ejecución pendiente."
    assert len(bitacora()) == 1


# ------------------------------------------------------------ open_app aproximado

@pytest.mark.parametrize("respuesta, decision, decidio", [
    ("sí", "preguntar→si", "usuario:texto"),
    ("no", "preguntar→no", "usuario:texto"),
    ("qué hora es", "preguntar→no", "sin-respuesta"),
])
def test_abrir_una_app_aproximada_queda_anotado(tmp_path, respuesta, decision, decidio):
    tool = AppTool(config_file=tmp_path / "apps.json")
    tool.start = lambda shown, command: f"Abriendo {shown}."
    tool.learn = lambda key, command: None

    assert tool.ask("Outlook", "outlook.exe", ["outlook"]) == "¿Abro Outlook? s/N"
    assert bitacora() == []
    answer = app_confirmation(respuesta, tool.take_pending(), tool)

    assert answer == {"sí": "Abriendo Outlook.", "no": "Vale, no abro Outlook."}.get(respuesta)
    entry = ultima()
    assert (entry["accion"], entry["nivel"], entry["parametros"]["objetivo"]) == ("open_app", "ejecutar", "Outlook")
    assert (entry["decision"], entry["decidio"]) == (decision, decidio)


# ------------------------------------------------------------ oferta de Wikipedia

@pytest.mark.parametrize("respuesta, decision", [("sí", "preguntar→si"), ("modo normal", "preguntar→no")])
def test_la_oferta_de_wikipedia_queda_anotada(respuesta, decision):
    brain = make_brain()
    brain.offered_search = "quién ganó el mundial de 2026"
    brain.handle_search_project_rag = lambda text, params: f"busqué: {params['question']}"

    answer = brain.process(respuesta)

    if decision == "preguntar→si":
        assert answer == "busqué: quién ganó el mundial de 2026 en wikipedia"
    entry = ultima()
    assert (entry["accion"], entry["nivel"], entry["decision"]) == ("search_project_rag", "leer", decision)
    assert entry["parametros"]["objetivo"] == "wikipedia"


# ------------------------------------------------------------ envío externo

def test_confirmar_envio_enlaza_con_la_bitacora_de_envios(cwd, capsys):  # noqa: F811
    SettingsManager.set_overrides({"default_provider": "gemini"})
    brain = make_brain()

    out = interactive(brain, ["explica @datos.py", "envía esto a Gemini", "confirmar envío", "salir"], capsys)

    assert len(brain.provider_router.providers["gemini"].received) == 1 and "Saldría a gemini" in out
    envio = json.loads(paths.EXTERNAL_AUDIT_FILE.read_text(encoding="utf-8").splitlines()[-1])
    entry = next(e for e in bitacora() if e["herramienta"] == "proveedor")
    assert (entry["accion"], entry["nivel"], entry["decision"]) == ("enviar", "red", "preguntar→si")
    assert entry["parametros"]["objetivo"] == "gemini" and entry["decidio"] == "usuario:texto"
    assert entry["sha256"] == envio["sha256"] and len(entry["sha256"]) == 64
    assert entry["etiquetas"] == envio["tipos"]


def test_cancelar_envio_queda_anotado(cwd, capsys):  # noqa: F811
    SettingsManager.set_overrides({"default_provider": "gemini"})
    brain = make_brain()

    out = interactive(brain, ["explica @datos.py", "envía esto a Gemini", "cancelar envío", "cancelar envío", "salir"],
                      capsys)

    assert "Envío cancelado. No salió nada." in out and "No hay ningún envío por confirmar." in out
    entries = [e for e in bitacora() if e["herramienta"] == "proveedor"]
    assert [(e["decision"], e["sha256"]) for e in entries] == [("preguntar→no", None)]
    assert brain.provider_router.providers["gemini"].received == []


def test_confirmar_envio_sin_nada_pendiente_no_anota():
    brain = make_brain()
    assert brain.process("confirmar envío").startswith("No hay ningún envío por confirmar.")
    assert bitacora() == []


# ------------------------------------------------------------ el motor y el puente

def test_antes_solo_devuelve_motivo_por_politica_fija(work):
    assert puente.antes("apply_change", str(work / "a.py")) is None
    assert puente.antes("run_sandbox", "prueba.py") is None
    assert puente.antes("open_app", "Outlook") is None
    assert puente.antes("enviar", "gemini", {"usuario", "archivo"}) is None      # preguntaría: lo pregunta 1.0
    assert bitacora() == []

    assert "nunca sale" in puente.antes("enviar", "gemini", {"usuario", "emocional"})
    assert "puede tener claves" in puente.antes("apply_change", str(work / ".env"))
    assert [e["decision"] for e in bitacora()] == ["negar", "negar"]


def test_el_modo_local_no_cambia_las_confirmaciones_de_1_0(work):
    SettingsManager.set_overrides({"confidential_mode": "local", "asia_2_0": False})
    settings = SettingsManager()
    assert puente.motor(settings).mode == "local"
    assert puente.antes("enviar", "gemini", {"usuario"}, settings) is None       # el modo local ya lo atiende 1.0


def test_un_permisos_json_roto_detiene_la_accion_y_no_rompe_la_bitacora(work):
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text("{roto", encoding="utf-8")

    assert "config/permisos.json no se puede leer" in puente.antes("apply_change", str(work / "a.py"))
    assert puente.resuelto("apply_change", str(work / "a.py"), True) is None


def test_una_regla_libre_del_archivo_no_abre_lo_protegido(work):
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text(json.dumps({"reglas": [{"id": "todo", "efecto": "libre"}]}), encoding="utf-8")
    assert "puede tener claves" in puente.antes("apply_change", str(work / ".env"))


def test_forbidden_no_deja_pregunta_pendiente_y_record_answer_exige_al_usuario(work):
    engine = PermissionEngine(folders=[work])
    assert engine.forbidden(Request("archivo", "escribir", str(work / "a.py"))) is None
    assert engine.pending is None and bitacora() == []

    for via, decision, decidio in (("texto", "preguntar→si", "usuario:texto"), ("voz", "preguntar→si", "usuario:voz"),
                                   ("modelo", "preguntar→no", "sin-respuesta"), (None, "preguntar→no", "sin-respuesta")):
        engine.record_answer(Request("asia", "open_app", "Outlook"), True, via)
        assert (ultima()["decision"], ultima()["decidio"]) == (decision, decidio)
    assert ultima()["regla"] == "confirmacion-1.0" and engine.pending is None


# ------------------------------------------------------------ pedido: la acción de 1.0 como la ve el motor

def test_pedido_traduce_cada_accion_de_1_0():
    envio = puente.pedido("enviar", "gemini", {"usuario", "archivo"}, "abc")
    assert (envio.herramienta, envio.accion, envio.objetivo, envio.sha256) == ("proveedor", "enviar", "gemini", "abc")
    assert envio.level == "red"
    assert puente.pedido("wikipedia", "lo que sea").accion == "search_project_rag"
    for accion in ("remember", "forget", "add_task", "close_task"):
        assert puente.pedido(accion, "dato-privado").objetivo == ""          # el dato nunca llega al motor
    assert puente.pedido("open_app", "Outlook").objetivo == "Outlook"


def test_la_memoria_no_pasa_su_dato_ni_a_antes_ni_a_la_bitacora(work):
    for accion in ("remember", "forget", "add_task", "close_task"):
        assert puente.antes(accion, "dato-privado-123") is None
        puente.resuelto(accion, "dato-privado-123", True)
    assert bitacora() and "dato-privado-123" not in json.dumps(bitacora())


@pytest.mark.parametrize("nombre", ["id_rsa", "claves/servidor.pem", "sub/.env.local", ".ssh/config"])
def test_antes_prohibe_secretos_en_apply_change_y_app(work, nombre):
    assert "puede tener claves" in puente.antes("apply_change", str(work / nombre))


def test_antes_enviar_emocional_prohibido_en_cualquier_modo(work):
    for modo in ("normal", "local", "abierto"):
        SettingsManager.set_overrides({"confidential_mode": modo})
        assert "nunca sale" in puente.antes("enviar", "gemini", {"emocional"}, SettingsManager())


def test_resuelto_sin_via_cuenta_como_no_y_nunca_falla(work):
    puente.resuelto("open_app", "Outlook", True, via=None)
    assert (ultima()["decision"], ultima()["decidio"]) == ("preguntar→no", "sin-respuesta")
    puente.entrada("texto")
    puente.resuelto("open_app", "Outlook", True)
    assert ultima()["decidio"] == "usuario:texto"
    assert puente.resuelto(None, None, None, via="rara", etiquetas=None, settings=object()) is None


def test_reversible_si_la_accion_falla_a_medias_el_cambio_queda_deshacible(tmp_path, work, monkeypatch):
    monkeypatch.setattr(paths, "MEMORY_FILE", tmp_path / "memory" / "memory.json")
    SettingsManager.set_overrides({"asia_2_0": True})
    memoria = MemoryManager(paths.MEMORY_FILE)
    memoria.remember("a", "1")
    with pytest.raises(RuntimeError):
        with puente.reversible("remember", memoria, SettingsManager()):
            memoria.remember("b", "2")
            raise RuntimeError("falló después de escribir")
    respuesta = puente.frase("deshaz eso", SettingsManager())
    assert "no hay nada que deshacer" not in respuesta.lower()
    assert json.loads(paths.MEMORY_FILE.read_text(encoding="utf-8")) == {"a": "1"}


def test_frase_deshacer_con_permisos_roto_avisa(work):
    SettingsManager.set_overrides({"asia_2_0": True})
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text("{roto", encoding="utf-8")
    assert "no se puede leer" in puente.frase("deshaz eso", SettingsManager())
