"""B1.3: con el flag asia_2_0, las reglas PROHIBIDO de config/permisos.json, el modo local en lo que toca la red y
las políticas fijas paran todas las confirmaciones de 1.0 (y los caminos que no preguntan), queda anotado y no
queda nada pendiente. Sin el flag, todo como hoy. Todo en tmp_path: permisos.json y bitácora temporales, sin apps
ni ventanas reales, sin memory/ ni config/ reales."""
import json
from types import SimpleNamespace

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.actions import confidential as confidential_actions
from core.actions import sandbox as sandbox_actions
from core.actions.confidential import ConfidentialActions
from core.actions.memory import MemoryActions
from core.actions.sandbox import SandboxActions
from core.actions.tasks import TaskActions
from core.brain import app_confirmation
from core.permissions import PermissionEngine, puente
from core.session import Session
from memory.memory_manager import MemoryManager
from test_confidencial import cwd, interactive, make_brain  # noqa: F401 (cwd es un fixture)
from tools import app_tool as app_module
from tools.app_tool import AppTool
from tools.apply_changes_tool import ApplyChangesTool
from tools.file_tool import FileTool

flags = pytest.mark.parametrize("flag", [False, True], ids=["sin-flag", "con-flag"])


def bitacora():
    path = paths.PERMISSIONS_AUDIT_FILE
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def negados():
    return [e for e in bitacora() if e["decision"] == "negar"]


def reglas(*rules):
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text(json.dumps({"reglas": [
        {"id": f"r{i}", "efecto": "prohibido", **r} for i, r in enumerate(rules)]}), encoding="utf-8")


def encender(on=True, **extra):
    SettingsManager.set_overrides({"asia_2_0": on, **extra})


@pytest.fixture
def work(tmp_path, monkeypatch):
    folder = tmp_path / "proyecto"
    folder.mkdir()
    monkeypatch.setattr(Session, "user_cwd", folder)
    return folder


# ------------------------------------------------------------ abrir app

@pytest.fixture
def apps(tmp_path, monkeypatch):
    (tmp_path / "apps.json").write_text(json.dumps({"bloc de notas": "notepad", "notepad": "notepad"}),
                                        encoding="utf-8")
    monkeypatch.setattr(app_module, "find_start_app", lambda name: None)
    tool = AppTool(config_file=tmp_path / "apps.json", learned_file=tmp_path / "aprendidas.json")
    tool.opened = []
    tool.start = lambda shown, command: tool.opened.append(command) or f"Abriendo {shown}."
    return tool


@flags
@pytest.mark.parametrize("regla", [
    {"herramienta": "app", "accion": "abrir", "objetivo": "notepad"},          # la herramienta genérica
    {"herramienta": "asia", "accion": "open_app", "objetivo": "bloc de notas"},
    {"accion": "open_app", "objetivo": "NOTEPAD.EXE"},                          # el programa, otra forma
])
def test_abrir_por_nombre_exacto(apps, work, flag, regla):
    encender(flag)
    reglas(regla)

    answer = apps.open_app("notepad")

    if flag:
        assert answer.startswith("No lo hago:") and apps.opened == []
        assert negados()[-1]["accion"] == "open_app"
    else:
        assert answer == "Abriendo bloc de notas." and apps.opened == ["notepad"] and bitacora() == []


@flags
def test_abrir_aproximada_por_alias(apps, work, flag):
    encender(flag)
    reglas({"herramienta": "app", "accion": "abrir", "objetivo": "notepad"})

    answer = apps.open_app("bloc de nota")                     # casi igual: pregunta

    if flag:
        assert answer.startswith("No lo hago:") and apps.take_pending() is None and apps.opened == []
    else:
        assert answer == "¿Abro bloc de notas? s/N" and apps.pending is not None


def test_abrir_regla_escrita_despues_de_la_pregunta(apps, work):
    encender()
    assert apps.ask("Outlook", "outlook.exe", ["outlook"]) == "¿Abro Outlook? s/N"
    reglas({"objetivo": "outlook*"})

    assert app_confirmation("sí", apps.take_pending(), apps).startswith("No lo hago:") and apps.opened == []


def test_una_regla_preguntar_no_cambia_la_frase_de_1_0(apps, work):
    encender()
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text(json.dumps({"reglas": [{"id": "p", "efecto": "preguntar"}]}), encoding="utf-8")

    assert apps.ask("Outlook", "outlook.exe", ["outlook"]) == "¿Abro Outlook? s/N"
    assert apps.open_app("notepad") == "Abriendo bloc de notas."


# ------------------------------------------------------------ ejecutar en sandbox

class Pendiente:
    def __init__(self, data=None):
        self.data = data

    def load(self):
        return self.data

    def save(self, label, script_name, code):
        self.data = {"label": label, "script_name": script_name, "code": code}

    def clear(self):
        self.data = None


@pytest.fixture
def sandbox(monkeypatch):
    monkeypatch.setattr(sandbox_actions, "format_result", lambda label, result, timeout: f"corrió {label}")
    ran = []
    runner = SimpleNamespace(timeout=1, run=lambda code, name: ran.append(name) or "resultado")
    fake = SimpleNamespace(pending_run=Pendiente(), sandbox=lambda: runner, ran=ran,
                           settings=SimpleNamespace(get=lambda key, default=None: SettingsManager().get(key, default)))
    return fake


@flags
@pytest.mark.parametrize("objetivo", ["prueba.py", "scripts/prueba.py", "*/scripts/*"])
def test_confirmar_ejecucion(sandbox, work, flag, objetivo):
    encender(flag)
    reglas({"herramienta": "asia", "accion": "run_sandbox", "objetivo": objetivo})
    sandbox.pending_run.save(str(work / "scripts" / "prueba.py"), "prueba.py", "print(1)")

    answer = SandboxActions.confirm_run(sandbox)

    if flag:
        assert answer.startswith("No lo hago:") and sandbox.ran == []
        assert sandbox.pending_run.load() is None                  # nada que un "confirmar ejecución" corra luego
        assert negados()[-1]["accion"] == "run_sandbox"
    else:
        assert answer.startswith("corrió") and sandbox.ran == ["prueba.py"]


@flags
def test_preparar_ejecucion(sandbox, work, flag):
    encender(flag)
    reglas({"herramienta": "comando", "accion": "ejecutar"})

    answer = SandboxActions.prepare_run(sandbox, "prueba.py", "prueba.py", "print(1)")

    assert answer.startswith("No lo hago:") == flag
    assert (sandbox.pending_run.load() is None) == flag


# ------------------------------------------------------------ confirmar cambio (y volver a proponer)

@pytest.fixture
def tool(tmp_path):
    return ApplyChangesTool(pending_file=tmp_path / "pendiente" / "pending.json", backup_dir=tmp_path / "bak")


@flags
@pytest.mark.parametrize("forma", ["relativa", "absoluta", "barras", "nombre"])
def test_confirmar_cambio(tool, work, flag, forma):
    target = work / "sub" / "a.py"
    target.parent.mkdir()
    target.write_text("x = 1\n", encoding="utf-8")
    objetivo = {"relativa": "sub/a.py", "absoluta": target.as_posix(), "barras": str(target), "nombre": "a.py"}[forma]
    tool.propose_change(str(target), "x = 2\n")                     # propuesto antes de encender el flag
    reglas({"herramienta": "archivo", "accion": "escribir", "objetivo": objetivo})
    encender(flag)

    answer = tool.apply_pending_change()

    if flag:
        assert answer.startswith("No lo hago:") and target.read_text(encoding="utf-8") == "x = 1\n"
        assert tool.load_pending_change() is None and tool.stale is False
        assert negados()[-1]["accion"] == "apply_change"
    else:
        assert answer.startswith("Cambio aplicado") and target.read_text(encoding="utf-8") == "x = 2\n"


@flags
def test_proponer_cambio_prohibido(tool, work, flag):
    reglas({"objetivo": "sub/**"})
    encender(flag)

    answer = tool.propose_change(str(work / "sub" / "b.py"), "x = 2\n")

    assert answer.startswith("No lo hago:") == flag
    assert (tool.load_pending_change() is None) == flag


def test_volver_a_proponer_un_cambio_prohibido_lo_descarta(tool, work):
    target = work / "a.py"
    target.write_text("x = 1\n", encoding="utf-8")
    tool.propose_change(str(target), "x = 2\n")
    target.write_text("x = 9\n", encoding="utf-8")
    assert "¿Vuelvo a proponer" in tool.apply_pending_change()          # sin flag: como hoy
    encender()
    reglas({"objetivo": "a.py"})

    assert tool.repropose_pending_change().startswith("No lo hago:")
    assert tool.load_pending_change() is None and target.read_text(encoding="utf-8") == "x = 9\n"


# ------------------------------------------------------------ crear y anexar sin preguntar

@flags
def test_crear_y_anexar_directos(tmp_path, work, tool, flag):
    files = FileTool(tool)
    files.base_dir = work
    (work / "notas.md").write_text("hola", encoding="utf-8")
    encender(flag)
    reglas({"herramienta": "archivo", "accion": "crear", "objetivo": "*.txt"},
           {"herramienta": "asia", "accion": "append_file", "objetivo": "notas.md"})

    created = files.create_file("nuevo.txt", "x")
    appended = files.append_file("notas.md", "más")

    assert created.startswith("No lo hago:") == flag and (work / "nuevo.txt").exists() != flag
    assert appended.startswith("No lo hago:") == flag
    assert (work / "notas.md").read_text(encoding="utf-8") == ("hola" if flag else "hola\nmás")


def test_crear_un_env_con_el_flag_lo_para_la_politica_fija(work, tool):
    files = FileTool(tool)
    files.base_dir = work
    encender()

    assert "puede tener claves" in files.create_file(".env", "K=1") and not (work / ".env").exists()


# ------------------------------------------------------------ confirmar envío

@flags
def test_confirmar_envio(cwd, capsys, flag):  # noqa: F811
    encender(flag, default_provider="gemini")
    reglas({"herramienta": "proveedor", "accion": "enviar", "objetivo": "gemini"})
    brain = make_brain()

    out = interactive(brain, ["explica @datos.py", "envía esto a Gemini", "confirmar envío", "confirmar envío",
                              "salir"], capsys)

    received = brain.provider_router.providers["gemini"].received
    if flag:
        assert received == [] and "No lo hago:" in out and "No hay ningún envío por confirmar." in out
        assert any(e["herramienta"] == "proveedor" for e in negados())
    else:
        assert len(received) == 1


def test_confirmar_envio_en_modo_local_con_el_flag(monkeypatch):
    encender(confidential_mode="local")
    monkeypatch.setattr(confidential_actions, "pending_send", lambda router: ("gemini", {"usuario"}))
    router = SimpleNamespace(pending_authorization="algo", sent=[])
    router.send_authorized = lambda: router.sent.append(1) or "enviado"

    answer = ConfidentialActions.send_confirmed(SimpleNamespace(settings=SettingsManager()), router)

    assert "modo local" in answer and router.sent == [] and router.pending_authorization is None
    assert negados()[-1]["regla"] == "modo-local"


# ------------------------------------------------------------ olvidar y recordar

@pytest.fixture
def brain(tmp_path, work):
    brain = make_brain()
    brain.intent_engine = SimpleNamespace(detect=lambda text, model=None: (
        {"action": "forget", "params": {"key": text.split(" ", 1)[1]}} if text.startswith("olvida ")
        else {"action": "chat", "params": {}}))
    brain.memory = MemoryManager(tmp_path / "memoria.json")
    brain.memory.remember("color", "azul-secreto")
    return brain


@flags
def test_olvidar(brain, flag):
    encender(flag)
    reglas({"herramienta": "asia", "accion": "forget", "objetivo": "col*"})

    answer = brain.process("olvida color")

    if flag:
        assert answer.startswith("No lo hago:") and brain.pending_forget is None
        brain.process("sí")
        assert brain.memory.recall("color") == "azul-secreto"
        entry = negados()[-1]
        assert entry["accion"] == "forget" and entry["parametros"] == {"objetivo": ""}
        raw = paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8")
        assert "color" not in raw and "azul-secreto" not in raw               # el dato nunca va a la bitácora
    else:
        assert answer.startswith("¿Borro «color»? s/N")


def test_olvidar_regla_escrita_despues_de_la_pregunta(brain):
    encender()
    assert brain.process("olvida color").startswith("¿Borro «color»?")
    reglas({"accion": "borrar"})

    assert brain.process("sí").startswith("No lo hago:") and brain.memory.recall("color") == "azul-secreto"


@flags
def test_recordar(tmp_path, flag):
    encender(flag)
    reglas({"herramienta": "asia", "accion": "remember", "objetivo": "salud*"})
    falso = SimpleNamespace(memory=MemoryManager(tmp_path / "memoria.json"), settings=SettingsManager())

    answer = MemoryActions.handle_remember(falso, "", {"key": "salud_mental", "value": "dato-privado"})

    if flag:
        assert answer.startswith("No lo hago:") and falso.memory.recall("salud_mental") is None
        assert "dato-privado" not in paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8")
        assert "salud" not in paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8")
    else:
        assert answer.startswith("Entendido.") and falso.memory.recall("salud_mental") == "dato-privado"
    assert MemoryActions.handle_remember(falso, "", {"key": "color", "value": "rojo"}).startswith("Entendido.")


@flags
def test_anotar_pendiente(flag):
    encender(flag)
    reglas({"accion": "add_task"})

    answer = TaskActions.handle_add_task(SimpleNamespace(settings=SettingsManager()), "", {"text": "llamar"})

    assert answer.startswith("No lo hago:") == flag and paths.TASKS_FILE.exists() != flag


# ------------------------------------------------------------ búsqueda ofrecida de Wikipedia

@flags
def test_la_busqueda_ofrecida_de_wikipedia(flag):
    encender(flag)
    reglas({"accion": "search_project_rag", "objetivo": "wikipedia"})
    brain = make_brain()
    brain.offered_search = "quién ganó el mundial de 2026"
    brain.handle_search_project_rag = lambda text, params: f"busqué: {params['question']}"

    answer = brain.process("sí")

    assert answer.startswith("No lo hago:") if flag else answer.startswith("busqué:")
    assert getattr(brain, "offered_search", None) is None


# ------------------------------------------------------------ errores

def test_error_inesperado_falla_cerrado_con_el_flag(work, monkeypatch):
    def roto(self, request, also=()):
        raise RuntimeError("inesperado")

    monkeypatch.setattr(PermissionEngine, "veto", roto)
    encender()

    answer = puente.antes("open_app", "Outlook")
    assert answer == "No lo hago: no pude comprobar los permisos (RuntimeError)."
    assert (negados()[-1]["regla"], negados()[-1]["parametros"]["objetivo"]) == ("error", "Outlook")
    assert puente.vetado("remember", "dato-privado").startswith("No lo hago:")
    assert "dato-privado" not in paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8")


@pytest.mark.usefixtures("flag_apagado")
def test_error_inesperado_sin_el_flag_como_hoy(work, monkeypatch):
    monkeypatch.setattr(PermissionEngine, "forbidden", lambda self, request: 1 / 0)
    monkeypatch.setattr(PermissionEngine, "veto", lambda self, request, also=(): 1 / 0)

    assert puente.antes("open_app", "Outlook") is None and puente.vetado("remember", "x") is None


@flags
def test_permisos_json_roto(work, tmp_path, flag):
    encender(flag)
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text("{roto", encoding="utf-8")

    assert "config/permisos.json no se puede leer" in puente.antes("apply_change", str(work / "a.py"))
    falso = SimpleNamespace(memory=MemoryManager(tmp_path / "memoria.json"), settings=SettingsManager())
    answer = MemoryActions.handle_remember(falso, "", {"key": "a", "value": "b"})
    assert ("no se puede leer" in answer) == flag                 # sin el flag, remember no consulta nada (como hoy)


def test_veto_no_deja_pregunta_pendiente_y_las_de_preguntar_no_cuentan(work):
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text(json.dumps({"reglas": [
        {"id": "p", "efecto": "preguntar"}, {"id": "l", "efecto": "libre"}]}), encoding="utf-8")
    engine = PermissionEngine(folders=[work])

    assert engine.veto(puente.pedido("open_app", "Outlook")) is None
    assert engine.veto(puente.pedido("apply_change", str(work / ".env"))).regla == "secretos"
    assert engine.pending is None and len(negados()) == 1
