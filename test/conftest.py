import ipaddress
import json
import os
import socket
import sys
import tempfile

import pytest

# Desde ya y para todo el proceso: un hilo que sobreviva a su prueba (la precarga de modelos) o algo que corra fuera de
# una prueba tampoco escribe en logs/diagnostico.jsonl. Cada prueba pone además el suyo (diagnostico_in_tmp).
os.environ["ASIA_DIAGNOSTICO"] = os.path.join(tempfile.gettempdir(), "asia_pruebas_diagnostico.jsonl")

import sin_capa                     # test/sin_capa.py: pytest pone test/ en sys.path

if sin_capa.pedida():
    sin_capa.activar()              # antes de importar nada más de Asia

from config import settings_manager
from config.settings_manager import SettingsManager
from core import paths, plataforma

# Ninguna prueba lee ni escribe el config/settings.json real (sus valores, como asia_2_0, cambiarían el
# resultado), ni la memoria real (memory/*.json). config/apps.json está en el repo: se puede leer, no tocar.
def _normal(path) -> str:
    return os.path.normcase(os.path.abspath(os.fsdecode(path)))


REAL_FILES = {_normal(paths.SETTINGS_FILE), _normal(paths.APPS_FILE)}
READ_ONLY = _normal(paths.APPS_FILE)
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
REAL_MEMORY = _normal(paths.MEMORY_DIR)
_real_files_opened: list = []
# Nombres que usa test_settings_aislados.py.
REAL_SETTINGS = _normal(paths.SETTINGS_FILE)
_real_settings_opened = _real_files_opened


def is_real_private(path) -> bool:
    if not isinstance(path, (str, bytes, os.PathLike)):
        return False

    full = _normal(path)
    return full in REAL_FILES or (os.path.dirname(full) == REAL_MEMORY and full.endswith(".json"))


def _watch_real_files(event, args):
    # La escritura atómica no abre el destino: se mira también al renombrar encima o borrar.
    if event == "open" or event == "os.remove":
        touched = args[:1]
    elif event == "os.rename":
        touched = args[:2]
    else:
        return

    reading = event == "open" and not (args[2] or 0) & WRITE_FLAGS

    for path in touched:
        if is_real_private(path) and not (reading and _normal(path) == READ_ONLY):
            _real_files_opened.append(path)
            raise PermissionError(f"una prueba intentó tocar un archivo real: {os.fsdecode(path)}")


sys.addaudithook(_watch_real_files)


# Ninguna prueba habla con el Ollama real ni sale a internet: se usan dobles. La marca
# @pytest.mark.red_real lo permite a la que de verdad lo necesite.
OLLAMA_PORT = 11434
network_attempts = []
_network_allowed = [False]


def _is_local(host) -> bool:
    if host in ("", "localhost"):
        return True

    try:
        address = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return False

    address = getattr(address, "ipv4_mapped", None) or address
    return address.is_loopback or address.is_unspecified


def _is_number(host) -> bool:
    try:
        ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return False

    return True


def _text(value) -> str:
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value or "")


def _watch_network(event, args):
    if _network_allowed[0]:
        return

    if event in ("socket.connect", "socket.sendto", "socket.sendmsg"):
        address = args[-1]

        if not isinstance(address, tuple):
            return

        host, port = _text(address[0]), address[1]

        if port != OLLAMA_PORT and _is_local(host):
            return

        network_attempts.append(f"{host}:{port}")
        raise ConnectionRefusedError(f"una prueba intentó conectarse a {host}:{port}")

    if event in ("socket.getaddrinfo", "socket.gethostbyname"):
        host = _text(args[0])

        # Un número no consulta ningún servidor de nombres: si luego se conecta, se ve arriba.
        if _is_local(host) or _is_number(host):
            return

        network_attempts.append(f"nombre {host}")
        raise socket.gaierror(f"una prueba intentó resolver {host}")

    if event == "subprocess.Popen":
        command = args[1] if isinstance(args[1], str) else " ".join(map(_text, args[1] or []))
        program = os.path.basename(_text(args[0] or command.split(" ")[0])).strip('"').lower()

        if program.startswith("ollama"):
            network_attempts.append(f"programa {command[:80]}")
            raise FileNotFoundError(f"una prueba intentó lanzar Ollama: {command[:80]}")


sys.addaudithook(_watch_network)


def take_network_attempts() -> list:
    """Los intentos anotados, y se vacía la lista."""
    attempts = list(network_attempts)
    network_attempts.clear()
    return attempts


@pytest.fixture(autouse=True)
def sin_red_real(request):
    """Falla la prueba aunque el código se haya tragado el error de conexión."""
    _network_allowed[0] = request.node.get_closest_marker("red_real") is not None
    yield
    _network_allowed[0] = False
    attempts = take_network_attempts()

    if attempts:
        pytest.fail("Esta prueba abrió red real (usa un doble o marca red_real): " + ", ".join(sorted(set(attempts))))


@pytest.fixture(autouse=True)
def memory_in_tmp(tmp_path_factory, monkeypatch):
    """La memoria y los pendientes por defecto van a la carpeta temporal."""
    from memory.memory_manager import MemoryManager
    from tools.apply_changes_tool import ApplyChangesTool
    from tools.sandbox import PendingRun

    # Fuera de tmp_path: hay pruebas que comprueban que ahí no quede nada más.
    folder = tmp_path_factory.mktemp("reales")

    def redirect(function, **values):
        code = function.__code__
        names = code.co_varnames[:code.co_argcount]
        defaults = function.__defaults__
        first = len(names) - len(defaults)
        monkeypatch.setattr(function, "__defaults__",
                            tuple(values.get(name, old) for name, old in zip(names[first:], defaults)))

    redirect(MemoryManager.__init__, memory_file=folder / "memory.json")
    redirect(ApplyChangesTool.__init__, pending_file=folder / "pending_change.json", backup_dir=folder / "backups")
    redirect(PendingRun.__init__, path=folder / "pending_run.json")
    _real_files_opened.clear()
    yield folder
    # También si el código se tragó el error.
    assert not _real_files_opened, f"una prueba intentó tocar archivos reales: {_real_files_opened}"


def pytest_report_header(config):
    if sin_capa.activa:
        return "SIMULADO sin la capa de Windows (ASIA_SIN_CAPA_WINDOWS): no equivale a Linux, ver docs/MULTIPLATAFORMA.md"


def pytest_collection_modifyitems(items):
    """@pytest.mark.capa_windows: la prueba usa Windows de verdad (ventanas, PowerShell, registro…)."""
    if plataforma.es_windows():
        return

    for item in items:
        if item.get_closest_marker("capa_windows"):
            item.add_marker(pytest.mark.skip(reason="necesita la capa de Windows"))


@pytest.fixture
def como_windows(monkeypatch):
    """Para probar con dobles un camino de Windows en cualquier sistema: core/plataforma dice que lo es."""
    monkeypatch.setattr(plataforma, "SIN_CAPA", False)
    monkeypatch.setattr(sys, "platform", "win32")


@pytest.fixture
def unir():
    """unir(enlace, destino): una carpeta enlazada sin permisos de administrador (unión en Windows, enlace en otros)."""
    def crear(enlace, destino):
        if os.name != "nt":
            os.symlink(destino, enlace, target_is_directory=True)
            return

        import _winapi

        try:
            _winapi.CreateJunction(str(destino), str(enlace))
        except OSError:
            pytest.skip("no se pudo crear la unión")

    return crear


def pytest_addoption(parser):
    parser.addoption("--asia-2-x", action="store_true",
                     help="corre las pruebas con asia_2_0 y asia_2_x en true en un defaults.json temporal (2.x simulado)")
    parser.addoption("--asia-2-0", action="store_true",
                     help="corre las pruebas como si config/defaults.json trajera asia_2_0 en true (B8), sin tocarlo")


def defaults_with_flag(folder, **flags):
    """Copia del defaults.json real, con asia_2_0 en true (y lo que pidas), dentro de folder. El real solo se lee."""
    data = json.loads(paths.DEFAULTS_FILE.read_text(encoding="utf-8-sig"))
    data["asia_2_0"] = True
    data.update(flags)
    copy = folder / "defaults.json"
    copy.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
    return copy


@pytest.fixture(scope="session")
def flag_defaults(request, tmp_path_factory):
    """Con --asia-2-0, el defaults.json temporal; sin la opción, None."""
    if request.config.getoption("--asia-2-x"):        # 2.x simulado: asia_2_0 y asia_2_x encendidos en un defaults temporal
        return defaults_with_flag(tmp_path_factory.mktemp("defaults_2_x"), asia_2_x=True)
    if not request.config.getoption("--asia-2-0"):
        return None
    return defaults_with_flag(tmp_path_factory.mktemp("defaults_2_0"))


@pytest.fixture(autouse=True)
def settings_in_tmp(tmp_path, monkeypatch, flag_defaults):
    """SettingsManager() usa un settings.json temporal (no existe: valen los de defaults.json). La prueba que
    quiera un valor lo escribe con SettingsManager().set(...); la que dependa de asia_2_0, también si lo quiere
    apagado (con --asia-2-0 viene encendido). Devuelve esa ruta."""
    path = tmp_path / "ajustes" / "settings.json"
    defaults = SettingsManager.__init__.__defaults__

    monkeypatch.setattr(paths, "SETTINGS_FILE", path)
    monkeypatch.setattr(settings_manager, "SETTINGS_FILE", path)
    base = defaults[0]

    if flag_defaults is not None:
        # DEFAULTS_FILE también: así SettingsManager() sigue contando como "los archivos de Asia".
        monkeypatch.setattr(settings_manager, "DEFAULTS_FILE", flag_defaults)
        base = flag_defaults

    monkeypatch.setattr(SettingsManager.__init__, "__defaults__", (base, path, defaults[2]))
    return path


@pytest.fixture
def flag_apagado(settings_in_tmp):
    """Para lo que prueba 1.0: asia_2_0 en false, venga como venga defaults.json."""
    SettingsManager().set("asia_2_0", False)
    SettingsManager().set("asia_2_x", False)      # con --asia-2-x vendría encendido: sin 2.0 no hay 2.x


@pytest.fixture(autouse=True)
def no_session_overrides(monkeypatch):
    """Los flags de la CLI (SettingsManager.overrides) no pasan de una prueba a otra."""
    monkeypatch.setattr(SettingsManager, "overrides", {})


@pytest.fixture(autouse=True)
def good_config_copy_in_tmp(tmp_path, monkeypatch):
    """La última copia buena de la config (data/config_buena) va a la carpeta temporal, no a la real."""
    from config import settings_manager

    monkeypatch.setattr(settings_manager, "GOOD_COPY_DIR", tmp_path / "config_buena")
    monkeypatch.setattr(SettingsManager, "_warned", set())
    monkeypatch.setattr(SettingsManager, "_saved", {})


@pytest.fixture(autouse=True)
def bots_in_tmp(tmp_path, monkeypatch):
    """Las definiciones, el permiso de nube y la bitácora de los bots no van a data/bots real."""
    from core.x2 import bots_reunion

    monkeypatch.setattr(bots_reunion, "CARPETA", tmp_path / "bots")
    monkeypatch.setattr(bots_reunion, "DEFINICIONES", tmp_path / "bots" / "definiciones.json")


@pytest.fixture(autouse=True)
def diagnostico_in_tmp(tmp_path_factory, monkeypatch):
    """El log de diagnóstico nunca es logs/diagnostico.jsonl real, tampoco desde un subproceso."""
    from core import paths

    destino = tmp_path_factory.mktemp("diagnostico") / "diagnostico.jsonl"
    monkeypatch.setattr(paths, "DIAGNOSTIC_FILE", destino)
    monkeypatch.setenv("ASIA_DIAGNOSTICO", str(destino))
    return destino


@pytest.fixture(autouse=True)
def audit_in_tmp(tmp_path, monkeypatch):
    """La bitácora de envíos externos de las pruebas no va a logs/ real."""
    from core import paths

    monkeypatch.setattr(paths, "EXTERNAL_AUDIT_FILE", tmp_path / "logs" / "external_audit.jsonl")
    monkeypatch.setattr(paths, "PERMISSIONS_AUDIT_FILE", tmp_path / "logs" / "permisos.jsonl")
    monkeypatch.setattr(paths, "MCP_AUDIT_FILE", tmp_path / "logs" / "mcp.jsonl")
    monkeypatch.setattr(paths, "SPEND_FILE", tmp_path / "logs" / "gastos.jsonl")
    monkeypatch.setattr(paths, "SCHEDULE_LOG_FILE", tmp_path / "logs" / "programacion.jsonl")
    monkeypatch.setattr(paths, "DELEGATE_LOG_FILE", tmp_path / "logs" / "delegaciones.jsonl")
    monkeypatch.setattr(paths, "SCHEDULE_FILE", tmp_path / "programacion" / "programados.json")
    monkeypatch.setattr(paths, "PERMISSIONS_FILE", tmp_path / "config" / "permisos.json")
    monkeypatch.setattr(paths, "CHECKS_DIR", tmp_path / "logs" / "checks")
    # Ninguna prueba toca la sesión propia del delegado.
    monkeypatch.setattr(paths, "DELEGATE_SESSION_DIR", tmp_path / "sesion-delegado")


@pytest.fixture(autouse=True)
def permissions_bridge_in_tmp(tmp_path, monkeypatch):
    """El puente 1.0 → motor (core/permissions/puente.py) nunca anota en logs/ real: escribe donde diga
    paths.PERMISSIONS_AUDIT_FILE (se fija aquí otra vez por si audit_in_tmp cambia) y cada prueba
    empieza con la entrada por texto."""
    from core import paths
    from core.permissions import puente

    monkeypatch.setattr(paths, "PERMISSIONS_AUDIT_FILE", tmp_path / "logs" / "permisos.jsonl")
    monkeypatch.setattr(puente, "_via", "texto")


@pytest.fixture(autouse=True)
def reflection_in_tmp(tmp_path, monkeypatch):
    """Los pendientes y el resumen de sesión de las pruebas no van a data/ real."""
    from core import paths

    monkeypatch.setattr(paths, "TASKS_FILE", tmp_path / "reflexion" / "pendientes.json")
    monkeypatch.setattr(paths, "SESSION_SUMMARY_FILE", tmp_path / "reflexion" / "ultima_sesion.json")
    monkeypatch.setattr(paths, "SOURCES_FILE", tmp_path / "biblioteca" / "fuentes.json")
    monkeypatch.setattr(paths, "GLOSSARY_DIR", tmp_path / "biblioteca")
    monkeypatch.setattr(paths, "WIKIPEDIA_CACHE_FILE", tmp_path / "wikipedia" / "embeddings.sqlite3")
    monkeypatch.setattr(paths, "TOOL_OUTPUT_DIR", tmp_path / "salidas")
    monkeypatch.setattr(paths, "LESSONS_DIR", tmp_path / "lecciones")
    monkeypatch.setattr(paths, "UNDO_DIR", tmp_path / "deshacer")
    monkeypatch.setattr(paths, "M_DIR", tmp_path / "m_datos")
    monkeypatch.setattr(paths, "M_WORK_DIR", tmp_path / "m_trabajo")
    monkeypatch.setattr(paths, "KNOWLEDGE_FILE", tmp_path / "conocimiento" / "base.sqlite3")


@pytest.fixture(autouse=True)
def learning_in_tmp(tmp_path, monkeypatch):
    """Lo aprendido de la web y su cola, en las pruebas, no van a data/ real."""
    from core.aprendizaje import almacen, aprender

    monkeypatch.setattr(almacen, "ruta_por_defecto", lambda: tmp_path / "aprendizaje" / "conocimiento.db")
    monkeypatch.setattr(aprender, "ruta_cola", lambda: tmp_path / "aprendizaje" / "cola.jsonl")


@pytest.fixture(autouse=True)
def no_real_windows(tmp_path, monkeypatch):
    """Z4: ninguna prueba toca ventanas reales ni data/ventanas/; la que lo necesite pone su API falsa."""
    from core import hide_windows, paths

    def forbidden():
        raise AssertionError("una prueba intentó usar las ventanas reales")

    monkeypatch.setattr(hide_windows, "default_api", forbidden)
    monkeypatch.setattr(paths, "HIDE_LIST_FILE", tmp_path / "ventanas" / "lista.json")
    monkeypatch.setattr(paths, "HIDE_STATE_FILE", tmp_path / "ventanas" / "minimizadas.json")


@pytest.fixture(autouse=True)
def no_preload(monkeypatch):
    """El modo interactivo precarga el modelo en Ollama: en las pruebas, no."""
    from core.brain import Brain

    monkeypatch.setattr(Brain, "preload_in_background", lambda self: None)


@pytest.fixture(autouse=True)
def no_unload_wait(monkeypatch):
    """Los clientes de prueba listan siempre lo mismo en ps: sin espera a la descarga."""
    from providers import ollama_models

    monkeypatch.setattr(ollama_models, "UNLOAD_WAIT", 0)


@pytest.fixture(autouse=True)
def wikipedia_sin_red_ni_copia_real(monkeypatch):
    """Ninguna prueba sale a Wikipedia ni lee el .zim real (core/wikipedia_dual.py): solo lo que ella ponga."""
    from core import wikipedia_dual

    class SinCopia:
        def buscar(self, query, n):
            return []

    from core import quien_es

    monkeypatch.setattr(quien_es, "local_lookup",
                        lambda brain: getattr(brain, "name_lookup", None) or (lambda name: quien_es.UNAVAILABLE))
    from core.voice import posturas

    monkeypatch.setattr(posturas, "local_names", lambda: None)
    monkeypatch.setattr(wikipedia_dual, "transport", lambda brain: getattr(brain, "web_transport", None))
    monkeypatch.setattr(wikipedia_dual, "local_factory",
                        lambda brain: getattr(brain, "local_wiki_factory", None) or SinCopia)


@pytest.fixture(autouse=True)
def sin_ghidra_real(monkeypatch):
    """Ninguna prueba lanza el Ghidra portable de C:\\herramientas: las carpetas por defecto no existen."""
    from core.x2.lab import ghidra_real
    monkeypatch.setattr(ghidra_real, "DEFECTO_GHIDRA", r"Z:\no_existe\ghidra")
    monkeypatch.setattr(ghidra_real, "DEFECTO_JDK", r"Z:\no_existe\jdk")


@pytest.fixture(autouse=True)
def ejemplos_en_tmp(tmp_path, monkeypatch):
    """El banco de ejemplos de Claude (data/maestro/) va a una carpeta temporal: ninguna prueba escribe en data/ real."""
    from core.x2 import ejemplos
    monkeypatch.setattr(ejemplos, "carpeta", lambda: tmp_path / "data_maestro")


@pytest.fixture(autouse=True)
def x2_datos_en_tmp(tmp_path_factory, monkeypatch):
    """El contador de Claude, la forma del escritorio y los dispositivos del servicio van a una carpeta temporal:
    ninguna prueba toca el data/ ni el logs/ reales."""
    from core import paths

    carpeta = tmp_path_factory.mktemp("x2_datos")
    monkeypatch.setattr(paths, "CLAUDE_COUNTER_FILE", carpeta / "contador.json")
    monkeypatch.setattr(paths, "DESKTOP_FORM_FILE", carpeta / "forma.json")
    monkeypatch.setattr(paths, "SERVER_DEVICES_FILE", carpeta / "dispositivos.json")
    monkeypatch.setattr(paths, "SERVER_LOG_FILE", carpeta / "servidor.jsonl")
    monkeypatch.setattr(paths, "MCP_PC_LOG_FILE", carpeta / "mcp_pc" / "bitacora.jsonl")
    monkeypatch.setattr(paths, "BOT_CREDENTIALS_FILE", carpeta / "bots" / "credenciales.json")
    monkeypatch.setattr(paths, "AGENTS_FILE", carpeta / "agentes" / "equipos.json")
    monkeypatch.setattr(paths, "ISOLATED_DIR", carpeta / "aislado")
    monkeypatch.setattr(paths, "SKILLS_OUTPUT_DIR", carpeta / "skills" / "salida")
    monkeypatch.setattr(paths, "CLI_GENERATED_DIR", carpeta / "cli" / "generados")
    monkeypatch.setattr(paths, "CATALOG_YES_FILE", carpeta / "mcp" / "catalogo_si.json")
    monkeypatch.setattr(paths, "BOLSA_COUNTER_FILE", carpeta / "bolsa" / "contador.json")


@pytest.fixture
def con_si_por_sesion():
    """Desde el 21-dic lo exportable sale solo con tu «sí» (por envío o por sesión): las pruebas que mandan a un proveedor externo
    lo hacen CON el sí por sesión dado (las del bloqueo viven en test_confidential_policy.py)."""
    from core.confidential import exportable_en_sesion
    exportable_en_sesion(True)
    yield
    exportable_en_sesion(False)
