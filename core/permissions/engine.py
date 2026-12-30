"""Motor de permisos (Asia 2.0): decide si una acción es libre, se pregunta o se prohíbe.

Lo decide el código, nunca el modelo (docs/DISENO_PERMISOS.md, principio 3). Orden:

1. Políticas fijas (solo prohíben; ninguna regla ni respuesta las abre), para
   cualquier herramienta cuyo objetivo sea una ruta: .env y claves, archivos
   protegidos (config/settings.json, config/defaults.json, config/apps.json, config/permisos.json y las
   bitácoras), memory/*.json (salvo las acciones de memoria), .git, rutas UNC o
   con ":" en un nombre, enlaces que escapan, objetivos vacíos y archivos de más
   de 1 MB como lectura (10 MB solo para .docx, .xlsx, .pptx y .pdf). Además: git push en cualquier forma, lo emocional hacia
   fuera y pagar sin importe.
2. Modo confidencial: en modo local, todo lo de red se prohíbe (también lo que además cuesta dinero).
3. Reglas (las del código, las de config/permisos.json y las de quien crea el
   motor): prohibido > preguntar > libre. Una regla libre no abre dinero ni la
   salida de contenido local.
4. Permisos ya dados ("sí en esta sesión", "sí a todo en core/", "sí, siempre")
   convierten un preguntar en libre, con el objetivo exacto o la carpeta, nunca
   por nombre ni por patrón. Una regla preguntar explícita solo la abre un permiso
   del objetivo exacto.
5. Si ninguna regla habla, el efecto por defecto de su nivel y su contexto.
6. Sin nadie presente (attended=False), lo que preguntaría se prohíbe.

Cada decisión final va a logs/permisos.jsonl. Uso:

    engine = PermissionEngine(folders=[Path.cwd()])
    decision = engine.check(Request("archivo", "escribir", "core/brain.py"))
    if decision.efecto == PREGUNTAR:
        print(decision.pregunta)                 # "¿Escribo en brain.py?"
        result = engine.answer("sí", via="voz")  # Result(permitido=True, …)

o, de una vez, engine.authorize(request, ask=funcion_que_pregunta).
"""
import fnmatch
import json
import os
import shlex
import sys
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from core import paths
from core.atomic_write import write_json_atomic
from core.formatos import MAX_BYTES_DOCUMENTO, TIPOS_DOCUMENTO
from core.permissions import audit, enlaces
from core.permissions.answers import CARPETA, SESION, SIEMPRE, UNA_VEZ, Answer, parse_answer
from core.permissions.rules import (DINERO, EJECUTAR, ESCRIBIR, LEER, LIBRE, PREGUNTAR, PROHIBIDO, RED, URL,
                                    Request, Rule, glob, strongest,
                                    wikipedia_exacta)
from core.provenance import CIFRADO, DESCONOCIDO, EMOCIONAL, IMAGEN, LOCAL_LABELS, MEMORIA, ONE_SEND_ONLY

BS = chr(92)
# (motor, decisión) mientras authorize espera la respuesta: así core/permissions/sesion.py sabe quién pregunta.
ASKING: ContextVar = ContextVar("asia_motor_preguntando", default=None)
SI_ESCRITO = "Para pagar necesito el sí por escrito."
# En el hilo de una corrida (sesion.py): lanza si se canceló, antes de decidir nada.
GUARD: ContextVar = ContextVar("asia_corrida_cancelada", default=None)
MAX_READ_BYTES = 1_000_000
# Una foto pesa más de 1 MB: /imagen (core/x2/imagen.py) lee PNG, JPEG, WebP y BMP hasta este tope, y pone el suyo.
MAX_READ_BYTES_IMAGEN = 25 * 1024 * 1024
IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp"})
# Excepción acotada: docx, xlsx, pptx y pdf (por extensión) suelen pesar más. El motor no abre el
# contenido; un archivo disfrazado lo mide core/formatos.py por su tipo real.
MAX_READ_BYTES_DOCUMENTO = MAX_BYTES_DOCUMENTO
# S+: el Laboratorio estático lee binarios (Asia empaquetada pesa decenas de MB) con sus lectores acotados; solo la herramienta
# «laboratorio» y solo para leer. Fuera de las carpetas permitidas sigue pidiendo «sí».
MAX_READ_BYTES_LABORATORIO = 128 * 1024 * 1024
DOCUMENT_SUFFIXES = frozenset("." + tipo for tipo in TIPOS_DOCUMENTO)
WINDOWS = os.name == "nt"

SECRET_NAMES = (".env", ".env.*", "*.key", "*.pem", "*.ppk", "*.pfx", "*.p12", "*.kdbx", "id_rsa*", "id_dsa*",
                "id_ed25519*", "id_ecdsa*", "credentials", "credentials.json", ".credentials.json", ".netrc", "_netrc", ".npmrc",
                ".pypirc", ".git-credentials")
# Los programados y el libro de gastos (R8): solo los escriben sus módulos (core/programacion.py y
# core/gastos/libro.py, que no pasan por aquí). Ninguna herramienta, regla ni respuesta los abre.
# defaults.json está versionado, pero decide qué servidores MCP se lanzan (mcp_servers) y los topes de gasto.
PROTECTED_WRITE = ("config/settings.json", "config/defaults.json", "config/apps.json", "config/apps_learned.json",
                   "config/permisos.json", "logs/permisos.jsonl", "logs/external_audit.jsonl", "logs/gastos.jsonl",
                   "data/programacion/programados.json",
                   # 2.x: lo que aprobaste (skills), autorizaste (servidores MCP) y diste de alta (vigía).
                   "data/skills/aprobadas.json", "data/mcp/autorizados.json", "data/mcp/catalogo_si.json", "data/vigia/lista.json",
                   "data/cli/aprobados.json", "data/mcp_pc/bitacora.jsonl", "data/bots/credenciales.json", "data/agentes/equipos.json", "data/agentes/bitacora.jsonl", "data/bolsa/contador.json", "data/avisos/avisos.json", "data/avisos/mapa_correo.json",
                   # Laboratorio ARTEX: la huella del runbook que autorizaste por adelantado, el pid de Ollama y la bitácora de lo
                   # que corrió. Solo los escribe core/x2/lab/banco_pruebas.py; uno escrito por otra herramienta falsificaría el permiso.
                   "data/laboratorio/artex_aprobado.json", "data/laboratorio/artex_estado.json", "logs/artex_lab.jsonl",
                   # Auditor del laboratorio: el contador de rondas y la bitácora (los informes auditoria-*.md van en PROTECTED_WRITE_GLOBS).
                   "data/laboratorio/artex_auditorias.json", "logs/artex_auditor.jsonl",
                   # Los pendientes de "confirmar cambio" y "confirmar ejecución": solo los escriben ApplyChangesTool y
                   # PendingRun (sin pasar por aquí). Uno escrito por una herramienta haría que la confirmación
                   # escribiera o corriera algo distinto de lo que se mostró.
                   "memory/pending_change.json", "memory/pending_run.json")
# El registro de ánimo (core/x2/animo.py) es dato sensible: ninguna herramienta lo lee.
PROTECTED_READ = ("config/settings.json", "data/afecto/animo.jsonl")
# Carpetas enteras que ninguna acción escribe: la última copia buena de la configuración, con la que
# SettingsManager la recupera (él la guarda por su cuenta, sin pasar por aquí).
# Tampoco data/maestro (lo que apruebes podría llegar a un prompt) ni data/afecto.
# Con comodín (carpeta, patrón del nombre): los informes de auditoría los escribe solo core/x2/lab/auditor_informe.py; uno escrito o
# reescrito por otra herramienta falsificaría el veredicto que sirve para decidir si subir a la nube.
PROTECTED_WRITE_GLOBS = (("docs/laboratorio", "auditoria-*.md"),)
PROTECTED_WRITE_DIRS = ("data/config_buena", "data/maestro", "data/afecto")
PROTECTED_READ_DIRS = ("data/afecto",)               # enteras: tampoco se leen ni se recorren
PROTECTED_MESSAGE = "No lo hago: {nombre} es un archivo protegido de Asia; se edita a mano, fuera de Asia."


PREGUNTA_PROPIA = frozenset({"mcp-catalogo", "mcp-ajeno", "x2-equipos", "x2-aislado", "x2-cli"})
RED_MESSAGE = "No lo hago: {nombre} es una ruta de red o de un dispositivo, y solo escribo en archivos locales."


def es_ruta_de_red(ruta) -> bool:
    """La ruta es de red, de dispositivo o con prefijo de NT (Volume{…}, GLOBALROOT, UNC, "\\??\\"): no se puede
    comparar con nada y se niega. Solo mira el texto. Es la misma condición que usa escritura_protegida."""
    texto = str(ruta or "")

    try:
        sin_prefijo = PermissionEngine._raw(texto)
        barras = texto.strip().replace("/", BS)
        largo = barras.startswith((*DEVICE_PREFIXES, NT_PREFIX))

        return bool((largo and sin_prefijo[1:2] != ":") or PermissionEngine._is_network_path(texto))
    except (OSError, ValueError, RuntimeError, IndexError):
        return False


def escritura_protegida(ruta) -> str | None:
    """El nombre (config/defaults.json…) si `ruta` es un archivo que ninguna acción de Asia escribe, anexa ni crea;
    None si no. No depende del flag asia_2_0 ni de config/permisos.json: es la barrera de los caminos de 1.0
    (tools/file_tool.py, tools/apply_changes_tool.py), que sin el flag no consultan al motor. Compara rutas
    resueltas (relativa desde la carpeta actual, absoluta, con "\\" o "/", en mayúsculas, con "." o espacios al
    final, con un flujo "::$DATA" o con otro nombre del mismo archivo). Si la ruta no se puede resolver, por si
    acaso la trata como protegida."""
    texto = str(ruta or "")
    if not texto.strip():
        return None
    try:
        # Con "\\?\\" delante, realpath lo conserva y la comparación fallaría.
        sin_prefijo = PermissionEngine._raw(texto)
        # Volume{…}, GLOBALROOT, UNC, "\??\\" o un recurso de red: pueden ser cualquier archivo de este equipo y
        # no se pueden comparar. Por si acaso, protegido. Un prefijo largo seguido de una unidad sí se compara.
        barras = texto.strip().replace("/", BS)
        largo = barras.startswith((*DEVICE_PREFIXES, NT_PREFIX))
        if (largo and sin_prefijo[1:2] != ":") or PermissionEngine._is_network_path(texto):
            return texto
        absoluta = Path(os.path.abspath(sin_prefijo))
        # Un flujo de NTFS ("defaults.json::$DATA" es el contenido del archivo): se compara el archivo.
        partes = [absoluta.parts[0], *(p.split(":")[0] for p in absoluta.parts[1:])]
        candidatos = {Path(os.path.realpath(absoluta)), Path(os.path.realpath(Path(*partes)))}
    except (OSError, ValueError, RuntimeError, IndexError):
        return texto
    raiz = Path(paths.PROJECT_ROOT).resolve()
    protegidos = {r: raiz / r for r in (*PROTECTED_WRITE, *PROTECTED_READ)}
    for extra in (paths.PERMISSIONS_FILE, paths.SPEND_FILE, paths.SCHEDULE_FILE, paths.PENDING_CHANGE_FILE,
                  paths.PENDING_RUN_FILE, paths.DISPOSITIVOS_FILE):
        protegidos.setdefault(Path(extra).name, Path(extra))
    for carpeta_g, patron in PROTECTED_WRITE_GLOBS:
        real_g = Path(os.path.realpath(raiz / carpeta_g))
        for c in candidatos:
            if os.path.normcase(str(c.parent)) == os.path.normcase(str(real_g)) and fnmatch.fnmatch(c.name.lower(), patron):
                return f"{carpeta_g}/{patron}"
    for carpeta in PROTECTED_WRITE_DIRS:
        real = Path(os.path.realpath(raiz / carpeta))
        if any(Path(os.path.normcase(c)).is_relative_to(os.path.normcase(real)) for c in candidatos):
            return carpeta
        if real.is_dir():       # sus archivos, por si el candidato es un enlace duro a uno
            protegidos.update({f"{carpeta}/{f.name}": f for f in real.iterdir()})
    for nombre, protegido in protegidos.items():
        protegido = Path(os.path.realpath(protegido))
        for candidato in candidatos:
            if os.path.normcase(str(candidato)) == os.path.normcase(str(protegido)):
                return nombre
            try:
                if candidato.exists() and protegido.exists() and os.path.samefile(candidato, protegido):
                    return nombre       # enlace duro, nombre corto 8.3…
            except OSError:
                continue
    return None
READ_PROTECTED_MESSAGE = ("No lo hago: {nombre} es un archivo protegido de Asia y no lo leo ni lo muestro; "
                          "ábrelo tú a mano, fuera de Asia.")


def lectura_protegida(ruta) -> str | None:
    """El nombre si leer `ruta` sería leer un archivo de PROTECTED_READ (config/settings.json) o su copia buena
    (data/config_buena/settings.json); None si no. Como escritura_protegida, no depende del flag asia_2_0 ni de
    config/permisos.json: es la barrera de los caminos de 1.0 que leen sin consultar al motor. Compara rutas
    resueltas: relativa desde la carpeta actual, con "\\" o "/", en mayúsculas, con "\\?\\", con ".." o "." al
    final, con un flujo "::$DATA", con nombre corto 8.3, por un enlace o por una ruta de red a este equipo."""
    texto = str(ruta or "").strip().strip("\"'")
    if not texto:
        return None
    protegidos = {r: Path(paths.PROJECT_ROOT) / r for r in PROTECTED_READ}
    buena = Path(paths.PROJECT_ROOT) / "data" / "config_buena"
    for nombre in PROTECTED_READ:
        protegidos[f"data/config_buena/{Path(nombre).name}"] = buena / Path(nombre).name
    nombres = {Path(r).name.lower() for r in PROTECTED_READ}
    ultimo = texto.replace("/", BS).rstrip(BS).rsplit(BS, 1)[-1].split(":")[0].rstrip(". ").lower()
    try:
        sin_prefijo = PermissionEngine._raw(texto)
        absoluta = Path(os.path.abspath(sin_prefijo))
        partes = [absoluta.parts[0], *(p.split(":")[0] for p in absoluta.parts[1:])]
        candidatos = {Path(os.path.realpath(absoluta)), Path(os.path.realpath(Path(*partes)))}
        for nombre, protegido in protegidos.items():
            protegido = Path(os.path.realpath(protegido))
            for candidato in candidatos:
                if os.path.normcase(str(candidato)) == os.path.normcase(str(protegido)):
                    return nombre
                try:
                    if candidato.exists() and protegido.exists() and os.path.samefile(candidato, protegido):
                        return nombre
                except OSError:
                    continue
        # Una ruta de red o de dispositivo que no se pudo comparar: con ese nombre (o uno corto), por si acaso.
        barras = texto.replace("/", BS)
        rara = PermissionEngine._is_network_path(texto) \
            or (barras.startswith((*DEVICE_PREFIXES, NT_PREFIX)) and sin_prefijo[1:2] != ":")
        if rara and (ultimo in nombres or "~" in ultimo):
            return PROTECTED_READ[0]
    except (OSError, ValueError, RuntimeError, IndexError):
        return PROTECTED_READ[0] if ultimo in nombres else None
    return None


# Archivos que se ejecutan solos (pytest, pip, Python al arrancar): crearlos nunca es libre por defecto.
AUTOEXEC_NAMES = ("conftest.py", "pytest.ini", "pyproject.toml", "setup.cfg", "setup.py", "tox.ini", "*.pth", "mypy.ini",
                  ".mypy.ini",
                  "sitecustomize.py", "usercustomize.py", "*.bat", "*.cmd", "*.ps1", "*.exe",
                  # pdb, Windows Script, módulos de PowerShell, pre-commit, MCP, git y Claude Code (en minúsculas).
                  ".pdbrc", "*.vbs", "*.psm1", ".pre-commit-config.yaml", ".mcp.json", ".gitattributes", "claude.md",
                  # También de pytest (mandan sobre pytest.ini), otros archivos de agentes y lo que Windows ejecuta
                  # con doble clic.
                  "pytest.toml", ".pytest.toml", ".pytest.ini", "claude.local.md", "agents.md", "*.js", "*.jse",
                  "*.wsf", "*.hta", "*.vbe", "*.scr", "*.com", "*.lnk", "*.url", "*.msi", "*.reg", "*.cpl", "*.psd1",
                  # Los que pytest recoge e importa solo en la siguiente corrida.
                  "test_*.py", "*_test.py")
AUTOEXEC_DIRS = (".venv", "venv", ".claude", ".vscode", ".github")


def se_ejecuta_solo(path) -> bool:
    """Un archivo que se ejecuta solo, por su nombre (AUTOEXEC_NAMES) o su carpeta (AUTOEXEC_DIRS). La ruta ya
    resuelta: aquí no se resuelve nada."""
    path = Path(path)
    return any(glob(pattern, path.name.lower()) for pattern in AUTOEXEC_NAMES) \
        or any(part.lower() in AUTOEXEC_DIRS for part in path.parts)

MEMORY_ACTIONS = {"remember", "forget", "recall", "update_project_memory", "summarize_and_save_project"}
LIBRE_ASIA_WRITES = {"remember", "add_task", "close_task"}
CONTENT_ACTIONS = {"remember", "forget", "recall", "add_task", "close_task"}   # el objetivo sería contenido
PATH_TOOLS = {"archivo"}
# El objetivo de estas es un nombre, aunque parezca ruta ("mi.proyecto"): sin las políticas de rutas. Cambiar el
# proyecto activo escribe config/settings.json por su propio camino; no es pedir escribir ese archivo.
NON_PATH_ASIA_ACTIONS = {"set_active_project"}
NON_PATH_TOOLS = {"comando", "proveedor", "web", "red", "app", "servicio", "x2-programado", "x2-programado-aprobar"}
# Con "\" o "/". Tras uno de estos solo se admite una unidad ("\\?\C:\…"): con Volume{…}, GLOBALROOT o UNC, el
# motor juzgaría una ruta relativa inventada mientras la herramienta abre la de verdad. "\??\" (la forma de NT)
# no se admite con nada.
DEVICE_PREFIXES = (BS * 2 + "?" + BS, BS * 2 + "." + BS)
NT_PREFIX = BS + "??" + BS

# Comandos que se corren sin preguntar dentro de las carpetas de trabajo (sección 3.4), con opciones contadas.
PYTEST_FLAGS = {"-q", "-x", "-v", "-s", "-qq", "-vv", "--tb=short", "--tb=line", "--tb=no", "--no-header"}
PYTEST_PAIRS = {"-p": {"no:cacheprovider"}, "-k": None}   # None: cualquier valor (expresión de pytest)
RUFF_FLAGS = {"-q", "--quiet", "--no-cache"}
FORBIDDEN_CHARS = set(";&|<>`$%^()\"'\r\n!*?")
# B1.2: lo que pide un agente (M, un delegado, un bot o un origen desconocido) y ejecuta código de la carpeta
# (pytest en cualquier forma, un comando de pruebas propio, las pruebas aisladas de M, python x.py…) pregunta
# SIEMPRE, cada vez: ninguna regla libre (tampoco de config/permisos.json) ni permiso dado lo abre, y sin
# nadie presente se niega. Solo quedan libres `python -I -m py_compile <rutas>` (-I: sin la carpeta en
# sys.path, un py_compile.py del agente no se importa) y `ruff check` (binario, sin plugins de Python).
USER_ORIGINS = {"asia", "laboratorio"}
NO_CODE_TOOLS = {"git-sandbox"}      # git de M: sin hooks ni fsmonitor (core/maraton/runner.py, _git)
CODE_ACTIONS = {"ejecutar", "run_sandbox"}
AGENT_CODE_MARK = "Pregunto cada vez."    # está en la pregunta: un ask grabado nunca la contesta solo
INTERPRETERS = {"python", "python.exe", "python3", "python3.exe"}

MODES = ("normal", "local", "abierto")
USER_VIAS = ("texto", "voz")     # por dónde responde el usuario a una pregunta

ASIA_VERBS = {
    "create_file": "crear", "append_file": "anexar", "apply_change": "escribir", "forget": "borrar",
    "run_sandbox": "sandbox", "open_app": "abrir", "index_project_rag": "indexar", "add_source": "indexar",
    "hide_windows": "minimizar",
}
HIDE_WINDOWS = "hide_windows"
# B1.3: una regla PROHIBIDO escrita para la herramienta genérica también para la acción de 1.0 equivalente
# (solo en veto: "prohibido app abrir notepad" para abrir el bloc de notas desde Asia 1.0).
VETO_EQUIVALENTS = {
    ("asia", "open_app"): (("asia", "abrir"), ("app", "abrir"), ("app", "abrir_exacta")),
    ("asia", "create_file"): (("asia", "crear"), ("archivo", "crear")),
    ("asia", "append_file"): (("asia", "anexar"), ("archivo", "anexar")),
    ("asia", "apply_change"): (("asia", "escribir"), ("archivo", "escribir")),
    ("asia", "run_sandbox"): (("asia", "sandbox"), ("comando", "ejecutar"), ("sandbox", "ejecutar")),
    ("asia", "forget"): (("asia", "borrar"),),
    ("asia", "hide_windows"): (("asia", "minimizar"),),
    ("asia", "set_active_project"): (("asia", "escribir"), ("archivo", "escribir")),
    ("asia", "summarize_and_save_project"): (("asia", "escribir"), ("archivo", "escribir"), ("archivo", "crear")),
    ("asia", "update_project_memory"): (("asia", "anexar"), ("archivo", "anexar"), ("archivo", "escribir")),
    ("asia", "read_folder_context"): (("asia", "leer"), ("archivo", "leer")),
    # Indexar lee todo lo que hay dentro: prohibir leerlo también lo para.
    **dict.fromkeys((("asia", "index_project_rag"), ("asia", "add_source")),
                    (("asia", "indexar"), ("archivo", "indexar"), ("archivo", "leer"))),
}


def hide_windows_target(objetivo: str) -> str:
    """"N ventana(s) de tu lista" a partir del número del principio del objetivo: nunca nombres de apps
    ni títulos, aunque quien llama los mande (la pregunta y la bitácora solo dicen el número)."""
    first = (objetivo or "").split()[:1]
    if not first or not first[0].isdigit():
        return "ventanas de tu lista"
    n = int(first[0])
    return f"{n} {'ventana' if n == 1 else 'ventanas'} de tu lista"

DEFAULT_RULES = ()
# 2.x, cifrado de archivos (core/x2/cifrado_cmd.py): solo lo pide el usuario, siempre pregunta y ningún permiso dado lo abre.
CIFRADO_ACCIONES = ("cifrar", "descifrar")
LLAVERO_TOOL = "x2-llavero"
BORRAR_ORIGINAL_TOOL = "x2-cifrado-borrar"       # el sí de borrar el original tras cifrar: de ese archivo y de esa vez


@dataclass(frozen=True)
class Grant:
    herramienta: str
    accion: str
    objetivo: str          # clave exacta (ruta absoluta normalizada o texto); la carpeta absoluta si carpeta
    alcance: str           # sesion | carpeta | siempre
    carpeta: bool = False
    todo: bool = False     # "sí a todo": cualquier ruta dentro de las carpetas de trabajo

    def matches(self, request: Request, key: str, inside: bool) -> bool:
        if (self.herramienta, self.accion) != (request.herramienta, request.accion):
            return False
        if self.todo:
            return inside
        if self.carpeta:
            return key == self.objetivo or key.startswith(self.objetivo.rstrip("/") + "/")
        return key == self.objetivo

    def to_dict(self) -> dict:
        data = {"herramienta": self.herramienta, "accion": self.accion, "objetivo": self.objetivo}
        if self.carpeta:
            data["carpeta"] = True
        return data


@dataclass
class Decision:
    efecto: str
    nivel: str
    regla: str                 # id de la regla, política o "nivel:<nivel>"
    motivo: str
    request: Request
    objetivo: str              # para las reglas: relativo a la carpeta de trabajo si está dentro
    clave: str = ""            # para los permisos: ruta absoluta normalizada o el objetivo exacto
    dentro: bool = False
    pregunta: str = ""         # solo si efecto == PREGUNTAR
    reversible: bool = False
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    @property
    def permitido(self) -> bool:
        return self.efecto == LIBRE


@dataclass
class Result:
    """Cómo terminó una pregunta: permitido True/False, o None si sigue pendiente."""
    permitido: bool | None
    mensaje: str = ""
    alcance: str | None = None
    decision: Decision | None = None


def looks_like_path(text: str) -> bool:
    """Tiene forma de ruta: separadores, ~, un punto al principio, una unidad o una extensión."""
    text = (text or "").strip()
    if not text or URL.match(text):
        return False
    if "/" in text or BS in text or text.startswith(("~", ".")) or (len(text) > 1 and text[1] == ":"):
        return True
    # Un nombre suelto de clave ("id_rsa", "ID_RSA", ".env") también es una ruta, aunque no tenga extensión:
    # si no, otra herramienta (MCP) lo pediría como objetivo no-ruta y una regla libre lo abriría.
    if " " not in text and any(glob(pattern, text.lower()) for pattern in SECRET_NAMES):
        return True
    suffix = PurePosixPath(text).suffix
    return " " not in text and 1 < len(suffix) <= 9


def clean_component(part: str) -> str:
    """Windows ignora los puntos y espacios del final de un nombre: "x.pem." abre "x.pem"."""
    stripped = part.rstrip(". ")
    return stripped or part


@dataclass
class PermissionEngine:
    folders: list = field(default_factory=list)       # carpetas de trabajo: cwd, proyecto activo, fuentes
    mode: str = "normal"                             # normal | local | abierto (modo confidencial)
    attended: bool = True                            # False: nadie presente, lo que preguntaría se niega
    origin: str = "asia"
    rules: list = field(default_factory=list)        # reglas extra (además de DEFAULT_RULES y el archivo)
    config_path: Path | None = None                  # por defecto paths.PERMISSIONS_FILE
    audit_path: Path | None = None                   # por defecto paths.PERMISSIONS_AUDIT_FILE
    project_root: Path | None = None                 # por defecto paths.PROJECT_ROOT (archivos protegidos)
    known_apps: set = field(default_factory=set)     # nombres exactos de config/apps.json (abrir_exacta)
    allow_memory: bool = False                       # external_allow_memory
    session: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    wikipedia_sin_preguntar: bool = False            # web.wikipedia_sin_preguntar (lo pone quien crea el motor)

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f"modo desconocido: {self.mode}")

        self.folders = [Path(f).resolve() for f in self.folders]
        self.project_root = Path(self.project_root or paths.PROJECT_ROOT).resolve()
        self.config_path = Path(self.config_path or paths.PERMISSIONS_FILE)
        self.known_apps = {a.lower() for a in self.known_apps}
        self.grants: list[Grant] = []
        self.pending: Decision | None = None
        self.voice_rejected = False
        self.file_rules, self.always = self._load_config()

    # ------------------------------------------------------------ configuración

    def _load_config(self):
        """Reglas y permisos "siempre" de config/permisos.json. Un archivo roto es un error: ignorarlo
        podría abrir lo que una regla prohíbe."""
        if not self.config_path.exists():
            return [], []

        data = json.loads(self.config_path.read_text(encoding="utf-8-sig"))
        unknown = set(data) - {"reglas", "siempre"}

        if unknown:
            raise ValueError(f"{self.config_path.name}: claves desconocidas {sorted(unknown)}")

        rules = [Rule.from_dict(r) for r in data.get("reglas", [])]
        always = [Grant(g["herramienta"], g["accion"], g["objetivo"], SIEMPRE, carpeta=bool(g.get("carpeta")))
                  for g in data.get("siempre", [])]
        return rules, always

    def reload_config(self):
        """Relee las reglas y los permisos "siempre"; los de la sesión siguen. Un archivo roto lanza."""
        self.file_rules, self.always = self._load_config()

    def _save_always(self):
        data = json.loads(self.config_path.read_text(encoding="utf-8-sig")) if self.config_path.exists() else {}
        data["siempre"] = [g.to_dict() for g in self.always]
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(self.config_path, data)

    def revoke_always(self, number: int) -> Grant | None:
        """Quita el permiso "siempre" número number (1 = el primero de permanent_grants())."""
        if not 1 <= number <= len(self.always):
            return None

        grant = self.always.pop(number - 1)
        self._save_always()
        return grant

    def permanent_grants(self) -> list[Grant]:
        return list(self.always)

    # ------------------------------------------------------------ rutas

    def _is_path(self, request: Request) -> bool:
        """El objetivo es una ruta: cualquier herramienta que lee o escribe algo con forma de ruta."""
        if request.base_level not in (LEER, ESCRIBIR) or request.herramienta in NON_PATH_TOOLS:
            return False
        if request.herramienta == "asia" and request.accion in NON_PATH_ASIA_ACTIONS:
            return False
        if request.herramienta == "asia" and request.accion in CONTENT_ACTIONS:
            return looks_like_path(request.objetivo)
        return request.herramienta in PATH_TOOLS or looks_like_path(request.objetivo)

    @staticmethod
    def _is_device_path(target: str) -> bool:
        text = (target or "").strip().replace("/", BS)
        if text.startswith(NT_PREFIX):
            return True
        if not text.startswith(DEVICE_PREFIXES):
            return False
        rest = text[4:]
        return not (len(rest) >= 3 and rest[0].isalpha() and rest[1:3] == ":" + BS)

    @classmethod
    def _is_network_path(cls, target: str) -> bool:
        """Windows toma cualquier mezcla de las dos barras como una ruta de red: se igualan antes de mirar."""
        return cls._raw(target).replace("/", BS).startswith(BS * 2)

    @staticmethod
    def _raw(target: str) -> str:
        """Sin los prefijos largos ("\\?\\", "\\.\\"), con cualquier mezcla de barras y aunque vengan repetidos."""
        text = (target or "").strip()
        while text[:4].replace("/", BS) in DEVICE_PREFIXES:
            text = text[4:]
        return text

    def _absolute(self, target: str) -> Path:
        path = Path(self._raw(target)).expanduser()
        base = self.folders[0] if self.folders else Path.cwd()
        path = path if path.is_absolute() else base / path
        return Path(*[clean_component(p) for p in path.parts]) if path.parts else path

    def _inside(self, path: Path) -> Path | None:
        """La carpeta de trabajo que contiene path (ya resuelto), o None."""
        for folder in self.folders:
            if self._same(path, folder) or any(self._same(parent, folder) for parent in path.parents):
                return folder
        return None

    @staticmethod
    def _same(a: Path, b: Path) -> bool:
        return os.path.normcase(str(a)) == os.path.normcase(str(b))

    @classmethod
    def _contiene(cls, carpeta: Path, otra: Path) -> bool:
        """carpeta contiene a otra (sin ser ella misma), sin distinguir mayúsculas en Windows."""
        return any(cls._same(carpeta, padre) for padre in otra.parents)

    def _nombre_protegido(self, path: Path, level: str) -> bool:
        """Si un archivo con ese nombre (ruta ya real) tiene algo protegido para ese nivel."""
        if any(glob(pattern, path.name.lower()) for pattern in SECRET_NAMES) \
                or ".ssh" in (p.lower() for p in path.parts):
            return True
        if path.is_relative_to(Path(paths.DELEGATE_SESSION_DIR).resolve()):
            return True

        sueltos = [self.project_root / r for r in PROTECTED_READ]
        if level == ESCRIBIR:
            sueltos += [self.project_root / r for r in PROTECTED_WRITE]
            sueltos += [self.config_path, Path(paths.SPEND_FILE), Path(paths.SCHEDULE_FILE), Path(paths.DISPOSITIVOS_FILE)]
        if any(self._same(path, p.resolve()) for p in sueltos):
            return True
        if level == ESCRIBIR and self._en_carpeta_protegida(path):
            return True
        if self._en_carpeta_protegida(path, PROTECTED_READ_DIRS):
            return True

        memoria = (self.project_root / "memory").resolve()
        return level == ESCRIBIR and self._same(path.parent, memoria) and path.suffix.lower() == ".json"

    def _en_carpeta_protegida(self, path: Path, nombres=PROTECTED_WRITE_DIRS) -> bool:
        """path (ya resuelto) es una de esas carpetas protegidas o está dentro."""
        carpetas = ((self.project_root / c).resolve() for c in nombres)
        return any(self._same(path, c) or self._contiene(c, path) for c in carpetas)

    def _enlazado_a_protegido(self, path: Path, level: str) -> bool:
        """Un enlace duro es el mismo archivo con otro nombre: por él se lee o se cambia el protegido, esté ese
        otro nombre en la carpeta que esté. El propio protegido, con su nombre, lo juzgan las reglas de su nombre."""
        try:
            if not path.is_file():
                return False
        except OSError:
            return True

        otros = self._otros_nombres(path)
        # None: tiene varios nombres y no se pudo saber cuáles.
        return otros is None or any(self._nombre_protegido(otro, level) for otro in otros)

    def _enlazado_fuera(self, path: Path) -> bool:
        """Un archivo de dentro con otro nombre (enlace duro) fuera de todas las carpetas de trabajo es también
        de fuera: leerlo pregunta y escribirlo no se puede. Un nombre en otra carpeta de trabajo cuenta como dentro.
        Si no se pueden saber sus nombres ya es protegido (_policy); aquí, por si acaso, cuenta como de fuera."""
        try:
            if self._inside(path) is None or not path.is_file():
                return False
        except OSError:
            return True

        otros = self._otros_nombres(path)
        return otros is None or any(self._inside(otro) is None for otro in otros)

    def _pide_enlazado_fuera(self, request: Request) -> bool:
        return self._is_path(request) and self._enlazado_fuera(self._absolute(request.objetivo).resolve())

    def _otros_nombres(self, path: Path) -> list | None:
        return enlaces.otros_nombres(path, [self.project_root, *self.folders, Path(paths.DELEGATE_SESSION_DIR)])

    @staticmethod
    def _key(path: Path) -> str:
        text = path.as_posix()
        return text.lower() if WINDOWS else text

    def _targets(self, request: Request):
        """(objetivo para las reglas, clave para los permisos, dentro de una carpeta de trabajo)."""
        if not self._is_path(request) or not self._raw(request.objetivo) or self._is_network_path(request.objetivo):
            text = " ".join((request.objetivo or "").split())
            return text, text, False

        path = self._absolute(request.objetivo).resolve()
        folder = self._inside(path)
        if folder is None:
            return path.as_posix(), self._key(path), False

        relative = path.relative_to(folder).as_posix()
        return (relative.lower() if WINDOWS else relative), self._key(path), True

    # ------------------------------------------------------------ decisión

    def check(self, request: Request) -> Decision:
        """La decisión, sin preguntar. Si es PREGUNTAR, queda pendiente para answer(); una pregunta
        anterior sin responder se cuenta como no (el sí solo vale justo después de su pregunta)."""
        guard = GUARD.get()
        if guard is not None:
            guard()
        self.expire_pending()
        decision = self._decide(request)

        if decision.efecto == PREGUNTAR and not self.attended:
            decision.efecto, decision.regla = PROHIBIDO, "desatendido"
            decision.motivo = "sin nadie presente, lo que preguntaría se niega"
            self._log(decision, "negar", "sin-respuesta")
        elif decision.efecto == PREGUNTAR:
            decision.pregunta = self.question(decision)
            self.pending, self.voice_rejected = decision, False
        else:
            self._log(decision, "permitir" if decision.efecto == LIBRE else "negar", f"regla:{decision.regla}")

        return decision

    def forbidden(self, request: Request) -> Decision | None:
        """Solo las políticas fijas (lo que ninguna regla ni respuesta abre), sin dejar pregunta pendiente:
        la decisión PROHIBIDO, ya anotada, o None. Para las confirmaciones de 1.0, que preguntan con sus
        propias frases (core/permissions/puente.py)."""
        level = request.level
        policy = self._policy(request, level)

        if not policy:
            return None

        target, key, inside = self._targets(request)
        decision = Decision(PROHIBIDO, level, *policy, request, target, key, inside, reversible=request.reversible)
        self._log(decision, "negar", f"regla:{decision.regla}")
        return decision

    def deny_unattended(self, request: Request) -> Decision:
        """Lo que sin nadie presente es un "no" aunque una regla libre lo abriría (una redirección a otro
        sitio, R7): la decisión PROHIBIDO, ya anotada."""
        target, key, inside = self._targets(request)
        decision = Decision(PROHIBIDO, request.level, "desatendido", "sin nadie presente: es un no", request,
                            target, key, inside, reversible=request.reversible)
        self._log(decision, "negar", "sin-respuesta")
        return decision

    def veto(self, request: Request, also=()) -> Decision | None:
        """B1.3, para las confirmaciones de 1.0 con el flag asia_2_0: lo que ninguna confirmación abre. Política
        fija, modo local en lo que toca la red y reglas PROHIBIDO (del código, de config/permisos.json y del
        motor); las de preguntar no cuentan (1.0 pregunta con sus frases). La regla se compara con el objetivo
        en todas sus formas (relativa, absoluta, con / o con \\), con los objetivos equivalentes `also` (alias de
        la app, su comando, la clave de memoria…: solo para comparar, nunca a la bitácora) y con la acción
        genérica equivalente (open_app = app abrir, apply_change = archivo escribir…). Sin pregunta pendiente:
        la decisión PROHIBIDO, ya anotada, o None."""
        level = request.level
        target, key, inside = self._targets(request)

        def make(rule, reason):
            return Decision(PROHIBIDO, level, rule, reason, request, target, key, inside, reversible=request.reversible)

        policy = self._policy(request, level)

        if policy:
            decision = make(*policy)
        elif self.mode == "local" and (level == RED or request.network):
            decision = make("modo-local", "en modo local no sale nada")
        else:
            rule = self._forbidding_rule(request, target, inside, also)
            if rule is None:
                return None
            decision = make(rule.id, rule.motivo or f"lo prohíbe tu regla «{rule.id}»")

        self._log(decision, "negar", f"regla:{decision.regla}")
        return decision

    def _forbidding_rule(self, request: Request, target: str, inside: bool, also=()) -> Rule | None:
        targets = {target, *self._forms(request.objetivo if self._is_path(request) else "")}
        for text in also or ():
            text = " ".join(str(text or "").split())
            if text:
                targets.add(text)
                targets.update(self._forms(text) if looks_like_path(text) else ())

        requests = [request, *(replace(request, herramienta=tool, accion=action)
                               for tool, action in VETO_EQUIVALENTS.get((request.herramienta, request.accion), ()))]
        rules = [r for r in (*DEFAULT_RULES, *self.file_rules, *self.rules) if r.efecto == PROHIBIDO]
        return next((r for r in rules for req in requests for t in targets if r.matches(req, t, inside)), None)

    def _forms(self, text: str) -> set:
        """Una ruta como la puede escribir una regla: tal cual, absoluta con / y con \\, y relativa a su carpeta."""
        if not self._raw(text):
            return set()
        if self._is_network_path(text):
            return {text, text.replace(BS, "/")}
        try:
            path = self._absolute(text).resolve()
        except (OSError, ValueError, RuntimeError):
            return {text}
        forms = {text, text.replace(BS, "/"), path.as_posix(), str(path)}
        folder = self._inside(path)
        if folder is not None and not self._same(path, folder):
            forms.add(path.relative_to(folder).as_posix())
        return forms

    def record_answer(self, request: Request, allowed: bool, via: str | None = None) -> Decision:
        """Anota la respuesta del usuario a una pregunta que no hizo el motor (las confirmaciones de 1.0):
        preguntar→si o preguntar→no, decidió usuario:texto o usuario:voz. Sin una vía del usuario cuenta
        como no, sin respuesta."""
        target, key, inside = self._targets(request)
        decision = Decision(PREGUNTAR, request.level, "confirmacion-1.0", "confirmación de Asia 1.0", request, target,
                            key, inside, reversible=request.reversible)
        answered = via in USER_VIAS
        allowed = bool(allowed) and answered
        self._log(decision, "preguntar→si" if allowed else "preguntar→no",
                  f"usuario:{via}" if answered else "sin-respuesta", UNA_VEZ if allowed else None)
        return decision

    def expire_pending(self):
        """La pregunta pendiente se olvida como un no (llamarlo en cada turno nuevo)."""
        if self.pending is not None:
            decision, self.pending, self.voice_rejected = self.pending, None, False
            self._log(decision, "preguntar→no", "sin-respuesta")

    def _decide(self, request: Request) -> Decision:
        level = request.level
        target, key, inside = self._targets(request)
        # Con otro nombre fuera de las carpetas de trabajo es de fuera: ni reglas libres ni permisos lo abren
        # (_once_only); las que prohíben o preguntan siguen valiendo con su objetivo de dentro.
        fuera = inside and self._pide_enlazado_fuera(request)

        def make(effect, rule, reason):
            return Decision(effect, level, rule, reason, request, target, key, inside and not fuera,
                            reversible=request.reversible)

        policy = self._policy(request, level)
        if policy:
            return make(PROHIBIDO, *policy)

        if self.mode == "local" and (level == RED or request.network):
            return make(PROHIBIDO, "modo-local", "en modo local no sale nada")

        rules = [r for r in (*DEFAULT_RULES, *self.file_rules, *self.rules)
                 if r.matches(request, target, inside) and not (fuera and r.efecto == LIBRE)]
        effect = strongest(r.efecto for r in rules)

        if effect != PROHIBIDO and self.agent_runs_code(request):
            # Ni reglas libres ni permisos dados: cada ejecución pregunta (sin nadie presente, check la niega).
            return make(PREGUNTAR, "codigo-de-agente",
                        f"ejecuta código que escribió {self._agent(request)}: se pregunta cada vez")

        if effect == LIBRE and request.herramienta == "x2-app":
            # Lo que se pide desde la app de escritorio pregunta cada vez: ni una regla libre lo abre.
            effect = PREGUNTAR
            rules = [Rule("app-pregunta", PREGUNTAR, motivo="lo pedido desde la app se pregunta cada vez")]

        if effect == LIBRE and self._es_cifrado(request):
            effect = PREGUNTAR
            rules = [Rule("cifrado-pregunta", PREGUNTAR, motivo="cifrar o descifrar pregunta siempre")]

        if effect == LIBRE and request.herramienta == "delegado" and level == RED:
            # Cada delegación a un externo se pregunta (DISENO 9.7): ninguna regla libre la abre.
            effect = PREGUNTAR
            rules = [Rule("delegacion-externa", PREGUNTAR, motivo="cada delegación a un externo se pregunta")]

        if effect == LIBRE and request.herramienta == "codigo" and level == RED:
            # Modo código: lo que sale a Anthropic se pregunta siempre, también en modo abierto (nada sale a la red sin tu «sí»).
            effect = PREGUNTAR
            rules = [Rule("codigo-externo", PREGUNTAR, motivo="cada envío del modo código a Claude se pregunta")]

        if effect == LIBRE and (level == DINERO or self._carries_local(request, level)):
            effect = PREGUNTAR
            rules = [Rule("contenido-local", PREGUNTAR, motivo="una regla libre no saca contenido local ni paga")]

        if effect in (PROHIBIDO, LIBRE):
            rule = next(r for r in rules if r.efecto == effect)
            return make(effect, rule.id, rule.motivo)

        if effect == PREGUNTAR:
            rule = next(r for r in rules if r.efecto == PREGUNTAR)
            return self._granted(request, key, inside, level, exact_only=True) or make(PREGUNTAR, rule.id, rule.motivo)

        # Solo si ninguna regla habló: una tuya que pregunte o prohíba gana (arriba).
        if self._wikipedia_libre(request, level):
            propia = self._regla_sobre_urls(request)

            if propia is None:
                return make(LIBRE, "wikipedia-sin-preguntar", "consulta o descarga de Wikipedia (es, en) por https")
            if propia.efecto == PROHIBIDO:
                return make(PROHIBIDO, propia.id, propia.motivo)
            return self._granted(request, key, inside, level, exact_only=True)                 or make(PREGUNTAR, propia.id, propia.motivo)

        default = make(*self._default(request, inside and not fuera, level))

        if default.efecto == PREGUNTAR:
            return self._granted(request, key, inside, level) or default

        return default

    def wikipedia_activa(self) -> bool:
        """La opción puesta, en modo normal y con alguien presente. En local, abierto o desatendido, como siempre."""
        return self.wikipedia_sin_preguntar is True and self.mode == "normal" and self.attended

    def _wikipedia_libre(self, request: Request, level: str) -> bool:
        """Una consulta o descarga de Asia (no de un agente) cuyas URL son todas de Wikipedia, sin contenido
        local ni dinero."""
        return bool(self.wikipedia_activa() and level == RED and request.herramienta == "web"
                    and request.accion in ("consultar", "descargar") and not self._agent(request)
                    and not self._carries_local(request, level)
                    and request.urls and all(wikipedia_exacta(url) for url in request.urls)
                    # El objetivo es el que miran tus reglas: tiene que ser el de las URL.
                    and (request.objetivo == "wikipedia.org"
                         or all(urlsplit(url).netloc.lower() == request.objetivo for url in request.urls)))

    def _regla_sobre_urls(self, request: Request) -> Rule | None:
        """Antes de dejar libre Wikipedia: tu regla que prohíba o pregunte nombrando el servidor o la URL (el
        objetivo de la consulta es solo "wikipedia.org"). Gana prohibido."""
        targets = {"wikipedia.org"}

        for url in request.urls:
            partes = urlsplit(url)
            targets |= {url, partes.netloc.lower(), partes.netloc.lower() + partes.path}

        matched = [r for r in (*DEFAULT_RULES, *self.file_rules, *self.rules)
                   if r.efecto != LIBRE and any(r.matches(request, target) for target in targets)]
        return min(matched, key=lambda r: r.efecto != PROHIBIDO) if matched else None

    def _granted(self, request, key, inside, level, exact_only=False) -> Decision | None:
        if self._once_only(request, level):
            return None

        for grant in (*self.grants, *self.always):
            if (exact_only and (grant.todo or grant.carpeta)) or not grant.matches(request, key, inside):
                continue
            return Decision(LIBRE, level, f"permiso:{grant.alcance}", "ya respondiste que sí", request, key, key,
                            inside, reversible=request.reversible)
        return None

    def _policy(self, request: Request, level: str):
        """(id, motivo) de la política que lo prohíbe, o None."""
        if (level == EJECUTAR or request.herramienta == "comando" or request.base_level == EJECUTAR) \
                and self._is_git_push(request.objetivo):
            return "git-push", "el push lo hace el usuario"

        if EMOCIONAL in request.etiquetas and (level in (RED, DINERO) or request.herramienta.startswith("mcp:")
                                               or request.accion == "delegar"):
            return "emocional", "lo emocional nunca sale"

        if CIFRADO in request.etiquetas and (level in (RED, DINERO) or request.herramienta.startswith("mcp:")
                                             or request.accion == "delegar"):
            return "cifrado", "lo que cifraste nunca sale"

        if IMAGEN in request.etiquetas and (level in (RED, DINERO) or request.herramienta.startswith("mcp:")
                                            or request.accion == "delegar"):
            return "imagen", "las imágenes no salen de este equipo"

        if level == DINERO and request.importe is None:
            return "sin-importe", "un pago sin importe no se aprueba"

        if self._es_cifrado(request) and (str(request.origen or "").strip().lower() != "asia"
                                          or str(self.origin or "").strip().lower() != "asia"):
            return "cifrado-solo-usuario", ("cifrar y descifrar solo lo pide el usuario desde Asia: "
                                            f"{self._agent(request) or request.origen or '?'} no puede")

        if not self._is_path(request):
            return None

        if self._is_device_path(request.objetivo):
            return "dispositivo", "rutas de dispositivo (volumen, GLOBALROOT o UNC con prefijo largo) no"
        raw = self._raw(request.objetivo)
        if not raw:
            return "sin-objetivo", "falta la ruta"
        if self._is_network_path(request.objetivo):
            return "unc", "rutas de red (UNC) no"
        parts = Path(raw).parts
        if any(":" in part for part in parts[1 if Path(raw).drive else 0:]):
            return "flujo", "nombres con «:» (flujos de NTFS) no"

        absolute = self._absolute(request.objetivo)
        path = absolute.resolve()
        # Un enlace simbólico o una unidad de red que lleven fuera de esta máquina.
        if path.drive.startswith(BS * 2):
            return "unc", "rutas de red (UNC) no"
        name = path.name.lower()
        lowered = [p.lower() for p in path.parts]

        # Cifrar una clave es justo para lo que sirve: ese caso no se niega por el nombre (descifrar sí: escribiría la clave).
        cifrando = self._es_cifrado(request) and request.accion in ("cifrar", "borrar")

        if not cifrando and (any(glob(pattern, name) for pattern in SECRET_NAMES) or ".ssh" in lowered):
            return "secretos", f"{path.name} puede tener claves"

        try:
            relative = path.relative_to(self.project_root).as_posix()
        except ValueError:
            relative = None
        if relative is not None:
            # También fuera de Windows: en un disco que ignora mayúsculas (un NTFS montado en Linux, macOS), «CONFIG/x»
            # es «config/x». Donde sí se distinguen, solo protege de más.
            relative = relative.lower()

        if path.is_relative_to(Path(paths.DELEGATE_SESSION_DIR).resolve()):
            return "secretos", "es la sesión propia del delegado: lleva su token"

        if relative in PROTECTED_WRITE and level == ESCRIBIR:
            return "protegido", f"{relative} es un archivo protegido"
        # Informes de auditoría: solo los escribe el auditor del laboratorio (herramienta "artex-lab"), y siempre uno nuevo.
        if level == ESCRIBIR and relative and request.herramienta != "artex-lab" \
                and any(PurePosixPath(relative).parent.as_posix() == c and fnmatch.fnmatch(PurePosixPath(relative).name, pat)
                        for c, pat in PROTECTED_WRITE_GLOBS):
            return "protegido", f"{PurePosixPath(relative).name} es un informe de auditoría: solo lo escribe el auditor del laboratorio"
        if level == ESCRIBIR and self._en_carpeta_protegida(path):
            return "protegido", f"{path.name} es de la copia buena de la configuración, un archivo protegido"
        # También donde de verdad estén (core/paths.py), aunque no cuelguen de la raíz del proyecto del motor.
        if level == ESCRIBIR and any(self._same(path, Path(p).resolve())
                                     for p in (paths.SPEND_FILE, paths.SCHEDULE_FILE, paths.DISPOSITIVOS_FILE, paths.LLAVERO_FILE,
                                       paths.CONFIDENCIALES_FILE)):
            return "protegido", f"{path.name} solo lo escribe su módulo"
        if level == ESCRIBIR and self._same(path, self.config_path.resolve()):
            return "protegido", f"{path.name} son tus reglas de permisos"
        # Ni cambiando una carpeta que los contenga (el tope de gasto volvería a cero, y la sesión del delegado
        # saldría de su sitio). También con "escribir": es lo que pide una herramienta MCP sin clase, que puede
        # ser mover. De las acciones de 1.0 (herramienta "asia"), solo borrar y mover: resumir o indexar un
        # proyecto apunta a su carpeta sin moverla.
        if level == ESCRIBIR and (request.accion in ("borrar", "mover")
                                  or (request.herramienta != "asia" and request.accion != "crear")):
            # Y lo mismo config/ (settings.json, apps.json, permisos.json): moverla o borrarla se los lleva, y
            # con ellos tus ajustes y tus reglas "prohibido".
            # Igual memory/: moverla o borrarla se lleva memory/*.json, que solo cambian sus acciones.
            suyos = (paths.SPEND_FILE, paths.SCHEDULE_FILE, paths.DISPOSITIVOS_FILE, paths.DELEGATE_SESSION_DIR, self.config_path,
                     self.project_root / "memory" / "memory.json",
                     *(self.project_root / r for r in (*PROTECTED_WRITE, *PROTECTED_READ, *PROTECTED_WRITE_DIRS)))
            if any(self._contiene(path, Path(p).resolve()) for p in suyos):
                return "protegido", f"{path.name} contiene un archivo protegido"
        if level in (LEER, ESCRIBIR) and self._enlazado_a_protegido(path, level):
            if self._otros_nombres(path) is None:
                return "protegido", f"{path.name} tiene enlaces duros y no pude saber con qué: lo trato como protegido"
            return "protegido", f"{path.name} está enlazado con un archivo protegido"
        if relative in PROTECTED_READ:
            return "protegido", f"{relative} es un archivo protegido"
        if level in (LEER, ESCRIBIR) and self._en_carpeta_protegida(path, PROTECTED_READ_DIRS):
            return "protegido", f"{path.name} es de tu registro de ánimo"

        if relative and PurePosixPath(relative.lower()).match("memory/*.json") and level == ESCRIBIR \
                and request.accion not in MEMORY_ACTIONS:
            return "protegido", "la memoria solo se cambia con sus acciones"

        if ".git" in lowered and level == ESCRIBIR:
            return "git", "la carpeta .git no se toca"

        if level == ESCRIBIR and self._inside(Path(os.path.abspath(absolute))) and not self._inside(path):
            return "enlace", "la ruta sale de la carpeta de trabajo por un enlace"
        if level == ESCRIBIR and self._enlazado_fuera(path):
            return "enlace", f"{path.name} es también un archivo de fuera de tus carpetas de trabajo (enlace duro)"

        if level == LEER and path.is_file():
            documento = path.suffix.lower() in DOCUMENT_SUFFIXES
            imagen = path.suffix.lower() in IMAGE_SUFFIXES
            tope = MAX_READ_BYTES_DOCUMENTO if documento else MAX_READ_BYTES_IMAGEN if imagen else MAX_READ_BYTES

            if request.herramienta == "laboratorio" and request.accion == "leer":
                tope = max(tope, MAX_READ_BYTES_LABORATORIO)
            if path.stat().st_size > tope:
                return "tamano", f"{path.name} pasa de {tope // 1_000_000 if not imagen else 25} MB"

        return None

    @staticmethod
    def _tokens(command: str) -> list[str]:
        cleaned = (command or "").replace("^", "")
        for sep in ";&|()\r\n\"'`":
            cleaned = cleaned.replace(sep, " ")
        return cleaned.split()

    def _is_git_push(self, command: str) -> bool:
        tokens = self._tokens(command)
        for i, token in enumerate(tokens):
            name = PurePosixPath(token.replace(BS, "/")).name.lower()
            if name in ("git", "git.exe") and "push" in (t.lower() for t in tokens[i + 1:]):
                return True
        return False

    def _default(self, request: Request, inside: bool, level: str):
        """(efecto, id, motivo) por nivel cuando ninguna regla habla."""
        is_path = self._is_path(request)

        if level == LEER:
            if is_path and not inside:
                return PREGUNTAR, "leer-fuera", "fuera de las carpetas de trabajo"
            if is_path or request.herramienta == "asia":
                return LIBRE, "nivel:leer", "leer es libre dentro de las carpetas de trabajo"
            return PREGUNTAR, "leer-herramienta", "una herramienta sin regla pregunta antes de leer"

        if level == ESCRIBIR:
            if request.herramienta == "asia" and request.accion in LIBRE_ASIA_WRITES and not is_path:
                return LIBRE, "nivel:escribir", "se puede deshacer"
            if is_path and inside and request.accion in ("crear", "create_file") and self._new_harmless(request):
                return LIBRE, "crear-nuevo", "archivo nuevo dentro de la carpeta"
            return PREGUNTAR, "nivel:escribir", "escribir o borrar pregunta"

        if level == EJECUTAR:
            if request.herramienta == "comando" and self._allowed_command(request.objetivo):
                return LIBRE, "comando-permitido", "pytest, ruff check o py_compile"
            if request.herramienta == "app" and request.accion == "abrir_exacta" \
                    and request.objetivo.lower() in self.known_apps:
                return LIBRE, "app-exacta", "nombre exacto de config/apps.json, como en 1.0"
            return PREGUNTAR, "nivel:ejecutar", "ejecutar pregunta"

        if level == RED:
            # Desde el 21-dic nada sale sin tu «sí», aunque solo lleve lo que escribiste o algo público (auditoría RED_SIN_SI). La única
            # excepción es el modo abierto: lo eliges tú, expresamente, para que no pregunte.
            if request.accion == "enviar" and self.mode == "abierto" and request.herramienta != "codigo" \
                    and not self._carries_local(request, level):
                return LIBRE, f"red-{self.mode}", "modo abierto: solo sale lo que escribiste o es público"
            return PREGUNTAR, "nivel:red", "sale contenido de esta máquina, se consulta o se descarga algo"

        return PREGUNTAR, "nivel:dinero", "lo que cuesta dinero pregunta siempre"

    def _new_harmless(self, request: Request) -> bool:
        """Un archivo que de verdad no existe (lo mira el motor, no quien llama) y no se ejecuta solo."""
        if not self.attended:
            return False
        path = self._absolute(request.objetivo).resolve()
        if path.exists():
            return False
        return not se_ejecuta_solo(path)

    def _carries_local(self, request: Request, level: str) -> bool:
        """Saca contenido que no es del usuario ni público (en modo abierto, solo memoria sin permiso y lo
        oído en una reunión). Lo que llega sin etiqueta cuenta como desconocido, que no sale."""
        if level != RED:
            return False
        labels = set(request.etiquetas) or {DESCONOCIDO}
        if self.mode == "abierto":
            return bool(labels & ONE_SEND_ONLY) or MEMORIA in labels and not self.allow_memory
        return bool(labels & (LOCAL_LABELS | {MEMORIA, EMOCIONAL}))

    def _agent(self, request: Request) -> str:
        """El origen que no es del usuario (el de la petición o el del motor), o ""."""
        for origin in (request.origen, self.origin):
            if str(origin or "").strip().lower() not in USER_ORIGINS:
                return str(origin or "?").strip() or "?"
        return ""

    def agent_runs_code(self, request: Request) -> bool:
        """B1.2: un agente pide ejecutar algo que no es py_compile con -I ni ruff check."""
        if not self._agent(request) or request.herramienta in NO_CODE_TOOLS:
            return False
        if request.accion not in CODE_ACTIONS or request.herramienta in ("app", "delegado"):
            return False
        return not (request.herramienta == "comando" and self._safe_agent_command(request.objetivo))

    def _safe_agent_command(self, command: str) -> bool:
        tokens = self._command_tokens(command)
        if not tokens or not self._allowed_command(command):
            return False
        if PurePosixPath(tokens[0]).name.lower() in INTERPRETERS:
            return tokens[1:4] == ["-I", "-m", "py_compile"]
        return tokens[0] == "ruff"

    @staticmethod
    def _command_tokens(command: str):
        if not command or set(command) & FORBIDDEN_CHARS:
            return None
        try:
            return shlex.split(command.replace(BS, "/"), posix=True) or None
        except ValueError:
            return None

    def _allowed_command(self, command: str) -> bool:
        tokens = self._command_tokens(command)
        if not tokens:
            return False

        head = tokens[0]
        if PurePosixPath(head).name.lower() in INTERPRETERS:
            if len(tokens) > 1 and tokens[1] == "-I":
                tokens = [head, *tokens[2:]]
            if not self._trusted_interpreter(head) or len(tokens) < 3 or tokens[1] != "-m":
                return False
            module, args = tokens[2], tokens[3:]
            if module == "pytest":
                return self._pytest_args(args)
            if module == "py_compile":
                return bool(args) and all(self._inside_arg(a) for a in args)
            if module == "mypy":   # solo rutas dentro, sin opciones (--install-types descargaría paquetes)
                return bool(args) and all(not a.startswith("-") and self._inside_arg(a) for a in args)
            return False

        if head == "pytest":
            return self._pytest_args(tokens[1:])
        if head == "ruff" and len(tokens) >= 2 and tokens[1] == "check":
            return all(a in RUFF_FLAGS or (not a.startswith("-") and self._inside_arg(a)) for a in tokens[2:])
        return False

    def _trusted_interpreter(self, head: str) -> bool:
        if "/" not in head:
            return True     # "python" a secas: el de la sesión
        candidates = [Path(sys.executable), self.project_root / ".venv" / "Scripts" / "python.exe",
                      self.project_root / ".venv" / "bin" / "python"]
        path = Path(head) if Path(head).is_absolute() else self.project_root / head
        return any(self._same(path.resolve(), c.resolve()) for c in candidates if c.exists())

    def _pytest_args(self, args) -> bool:
        i = 0
        while i < len(args):
            arg = args[i]
            if arg in PYTEST_FLAGS:
                i += 1
            elif arg in PYTEST_PAIRS and i + 1 < len(args):
                allowed = PYTEST_PAIRS[arg]
                if allowed is not None and args[i + 1] not in allowed:
                    return False
                i += 2
            elif not arg.startswith("-") and self._inside_arg(arg.split("::")[0]):
                i += 1
            else:
                return False
        return True

    def _inside_arg(self, arg: str) -> bool:
        """Una ruta dentro; un archivo con otro nombre fuera no (ruff y py_compile leerían lo de fuera)."""
        if not arg:
            return False
        path = self._absolute(arg).resolve()
        return self._inside(path) is not None and not self._enlazado_fuera(path)

    @staticmethod
    def _es_cifrado(request: Request) -> bool:
        """Cifrar o descifrar un archivo, borrar su original tras cifrarlo, o abrir o cambiar el llavero (core/x2/llavero.py)."""
        return request.herramienta in (LLAVERO_TOOL, BORRAR_ORIGINAL_TOOL) \
            or (request.herramienta == "archivo" and request.accion in CIFRADO_ACCIONES)

    def _once_only(self, request: Request, level: str) -> bool:
        """Lo que solo admite "una vez": dinero, ejecutar, descargar y sacar contenido local."""
        if level in (DINERO, EJECUTAR):
            return True
        # Autorizar u olvidar un aparato de tu red pide tu sí cada vez (14.4): ni «en esta sesión» ni «siempre».
        if request.herramienta in ("dispositivos", "x2-app"):
            return True
        # /wikipedia sesion: el «sí» vale por la sesión y lo da el propio comando; un «siempre» no deja el permiso puesto.
        if request.herramienta == "web" and request.accion == "wikipedia-sesion":
            return True
        # El «sí» previo de un programado de tipo acción (2.x) es de ese programado y de ninguno más.
        if request.herramienta == "x2-programado-aprobar":
            return True
        # Reemplazar un archivo con los escritores de 2.x: el sí es de ese contenido y de ninguno más.
        if request.herramienta == "x2-sobrescribir":
            return True
        # Un cliente MCP que escribe (core/x2/mcp_pc.py): el permiso se guardaría por ruta, no por contenido.
        if request.herramienta == "mcp:pc" and level == ESCRIBIR:
            return True
        # Cifrar o descifrar un archivo: cada vez, ni «en esta sesión» ni «siempre».
        if self._es_cifrado(request):
            return True
        if request.herramienta == "delegado" and level == RED:
            return True     # y un "sí en esta sesión" no deja permiso
        # La oferta de investigar (la consulta cambia cada vez) y "¿Borro lo aprendido…?": nunca dejan permiso.
        if request.herramienta == "aprendizaje" and request.accion in ("consultar", "borrar", "guardar-hecho"):
            return True
        # Un archivo de dentro con otro nombre fuera: un permiso con su clave de dentro no basta.
        if level in (LEER, ESCRIBIR) and self._pide_enlazado_fuera(request):
            return True
        return level == RED and (request.accion == "descargar" or self._carries_local(request, level))

    # ------------------------------------------------------------ preguntas

    def question(self, decision: Decision) -> str:
        """Una frase corta que nombra el objeto y se responde sí o no (principio 4)."""
        request = decision.request
        shown = self._log_target(decision)
        name = (PurePosixPath(shown).name if self._is_path(request) else shown) or request.herramienta
        verb = ASIA_VERBS.get(request.accion, request.accion) if request.herramienta == "asia" else request.accion

        if (request.herramienta, request.accion) == ("aprendizaje", "consultar"):
            # La oferta tras "no lo encontré" de /buscar (core/actions/comandos_2_0.py): la consulta exacta va en el
            # detalle y cada petición de red se pregunta aparte.
            return "¿Lo investigo en la web?"

        if (request.herramienta, request.accion) == ("aprendizaje", "guardar-hecho") and request.pregunta:
            return request.pregunta        # 2.x (core/x2/aprender_2x.py): un sí/no por hecho; nunca deja permiso

        if request.herramienta == "asia" and request.accion == HIDE_WINDOWS:
            # Minimizar se deshace con /mostrar (core/hide_windows.py), no con /deshacer: sin el aviso de
            # "no se puede deshacer" y sin tocar decision.reversible (la bitácora no ofrece nada que deshacer).
            # Sin ninguna a la vista, el "sí" es para vigilar las que se abran.
            text = "¿Minimizo las ventanas nuevas de tu lista?" if shown.startswith("0 ") else f"¿Minimizo {shown}?"
            return f"{request.origen} pide: {text}" if request.origen != "asia" else text
        elif request.herramienta == "archivo" and request.accion == "borrar" and request.deshacer and request.origen == "asia":
            # /deshacer de un archivo creado: es deshacer. Con «Esto no se puede deshacer» delante parecía que no se podía.
            return f"¿Deshago la creación de {name}? Se borra (sigue igual que cuando se creó)."
        elif verb == "sandbox":
            text = "¿Ejecuto el código en el sandbox?"
        elif decision.nivel == DINERO:
            text = f"¿Pago {request.importe:g} USD en {name}?"
        elif decision.regla == "codigo-de-agente":
            text = (f"¿Ejecuto «{' '.join(shown.split())[:200]}»? Corre el código que escribió {self._agent(request)}, "
                    f"con tus permisos. {AGENT_CODE_MARK}")
        elif request.herramienta == "comando":
            text = f"¿Ejecuto {' '.join(shown.split()[:3])}?"
        elif verb in ("abrir", "abrir_exacta"):
            text = f"¿Abro {name}?"
        elif verb == "delegar":
            text = f"¿Delego la tarea a {name}?"
        elif verb == "descargar":
            text = f"¿Descargo {name}?"
        elif decision.nivel == RED and verb == "enviar":
            text = f"¿Lo envío a {name}?"
        elif decision.nivel == RED:
            text = f"¿Consulto {name}?"
        elif decision.nivel == EJECUTAR:
            text = f"¿Ejecuto {name}?"
        elif decision.nivel == LEER:
            text = f"¿Leo {name}, fuera de la carpeta de trabajo?" if decision.regla == "leer-fuera" \
                else f"¿Dejo que {request.herramienta} lea {name}?"
        else:
            text = {
                "crear": f"¿Creo {name}?", "anexar": f"¿Agrego al final de {name}?", "borrar": f"¿Borro {name}?",
                "mover": f"¿Muevo {name}?", "indexar": f"¿Indexo {name}?",
            }.get(verb, f"¿Escribo en {name}?")
            # Quien llama puede decirlo mejor (MCP: la rama y el repositorio); solo en una escritura corriente.
            if request.pregunta:
                text = request.pregunta

        # MCP: la pregunta redactada por quien llama (herramienta, repositorio y efecto) sustituye a la genérica
        # también cuando el servidor es remoto (nivel red) o la herramienta no está clasificada. Solo el texto.
        if request.pregunta and (request.herramienta.startswith("mcp:") or request.herramienta == "dispositivos"
                                 or request.accion == "aprobar") and decision.nivel != LEER                 and decision.regla != "codigo-de-agente":
            text = request.pregunta

        # Encender el micrófono (/pulsar, /conversacion) no corre código de nadie ni deja nada que deshacer: la frase
        # es la de quien llama, sin «voz_manos pide» ni el aviso de irreversible. Solo cambia el texto: la decisión
        # (la regla, el nivel y la bitácora) sigue siendo la de siempre.
        if request.herramienta == "voz" and request.accion == "ejecutar" \
                and request.origen == "voz_manos" and request.pregunta:
            return request.pregunta

        # Claude Code por tu plan (core/x2/niveles.py): no se paga aparte (el importe solo hace que el motor pregunte) y no hay
        # nada que deshacer. Solo cambia el texto: la decisión, la regla y la bitácora siguen siendo las de siempre.
        if (request.herramienta, request.accion, request.objetivo) == ("proveedor", "enviar", "claude-code") \
                and request.pregunta and request.origen == "asia" and "sensible" not in request.etiquetas:
            return request.pregunta

        # Reunión de bots (core/x2/bots_reunion.py): solo conversan con tu modelo local, sin herramientas, claves ni archivos. La frase
        # es la de quien llama («¿Inicio la reunión de N bots sobre…?», no el número del tema). Solo cambia el texto: la decisión,
        # la regla, el nivel y la bitácora siguen siendo los de siempre.
        if (request.herramienta, request.accion, request.origen) == ("bots", "ejecutar", "asia") and request.pregunta \
                and decision.nivel == EJECUTAR:
            return request.pregunta

        # /wikipedia sesion (core/actions/comandos_2_0.py): la frase es la de quien llama («¿Dejo que Asia consulte Wikipedia…?»), no
        # «¿Consulto wikipedia.org?». Solo cambia el texto: la decisión, la regla, el nivel y la bitácora siguen siendo los de siempre.
        if (request.herramienta, request.accion, request.origen) == ("web", "wikipedia-sesion", "asia") and request.pregunta \
                and decision.nivel == RED:
            return request.pregunta

        # «Crea un Excel/Word/Markdown/YAML…» (core/x2/documentos.py) y «/animo borrar» (core/x2/animo.py): la frase es la de quien llama («¿Creo un archivo Excel nuevo con…?»), no
        # «¿Ejecuto crear?». Solo cambia el texto: la decisión, el nivel y la bitácora siguen siendo los de siempre.
        if (request.herramienta, request.accion, request.origen) in (("documento", "crear", "asia"), ("registro", "borrar", "asia")) \
                and request.pregunta and decision.nivel == EJECUTAR:
            return request.pregunta

        # Servicio local de Asia (core/x2/servidor.py, /escritorio y /servidor encender): la frase es la de quien llama («¿Abro la app de
        # Asia en tu navegador (solo este equipo)?»), no «Corre el código que escribió servidor». Solo cambia el texto: la decisión, la regla,
        # el nivel y la bitácora siguen siendo los de siempre. La pregunta de la red local (nivel RED) conserva su aviso.
        if (request.herramienta, request.accion, request.origen) == ("servicio", "ejecutar", "servidor") and request.pregunta \
                and decision.nivel == EJECUTAR:
            return request.pregunta

        # Modo código (core/x2/modo_codigo.py): abrir la sesión, pasarle una tarea a Claude, aplicar un diff, correr las pruebas o compactar.
        # La frase es la de quien llama. Solo cambia el texto: la decisión, el nivel y la bitácora siguen siendo los de siempre.
        if (request.herramienta, request.origen) == ("codigo", "asia") and request.pregunta and decision.nivel in (EJECUTAR, RED):
            return request.pregunta

        # Lo sensible y difícil que sube a Claude (core/x2/niveles.py, `_claude_directo`): la frase dice qué es, no «¿Pago 0.01 USD en
        # claude-sensible?» (va por tu plan, no se paga). Solo cambia el texto: la decisión, el nivel y la bitácora siguen igual.
        if (request.herramienta, request.accion, request.objetivo) == ("proveedor", "enviar", "claude-sensible") \
                and request.pregunta and request.origen == "asia":
            return request.pregunta

        # OpenRouter y Gemini CLI (core/x2/openrouter_real.py, gemini_cli.py): la frase dice QUÉ modelo y por qué (p. ej. el relevo tras un 429),
        # no solo «¿Lo envío a openrouter?». Solo el texto: el aviso de «no se puede deshacer», la regla y la bitácora siguen igual.
        if request.herramienta.startswith("proveedor") and request.accion == "enviar" and request.objetivo in ("openrouter", "gemini-cli") \
                and request.pregunta and request.origen == "asia" and (decision.nivel == RED or request.importe == 0):
            text = request.pregunta

        # Los comandos nuevos de 2.x (catálogo de MCP, equipos, escritorio aislado): la frase es la de quien llama. Solo cambia el
        # texto: la decisión, el aviso de «no se puede deshacer», el nivel y la bitácora siguen siendo los de siempre.
        if request.pregunta and request.origen == "asia" and request.herramienta in PREGUNTA_PROPIA:
            text = request.pregunta

        if request.herramienta == "x2-app" and request.origen == "app" and request.pregunta:
            text = request.pregunta              # la pregunta que ves en la app, tal cual (sin «app pide:»)
        elif request.origen != "asia" and decision.nivel != LEER:
            text = f"{request.origen} pide: {text}"

        if not decision.reversible and decision.nivel != LEER:
            text = f"Esto no se puede deshacer. {text}"

        return text

    def answer(self, text: str, via: str = "texto", question_id: str | None = None) -> Result | None:
        """Resuelve la pregunta pendiente con lo que respondió el usuario. None si no había pregunta (o
        question_id es de otra). Un mensaje que no es sí ni no cuenta como no (la pregunta se olvida)."""
        decision = self.pending

        if decision is None or (question_id is not None and question_id != decision.id):
            return None

        # Solo responde el usuario, por texto o por voz: cualquier otra vía (el modelo, una herramienta,
        # un delegado) cuenta como no.
        if via not in USER_VIAS:
            return self._resolve(decision, False, "sin-respuesta", "No lo hago: solo vale tu respuesta, escrita o dicha.")

        parsed = parse_answer(text)

        if parsed and parsed.si and decision.nivel == DINERO and via != "texto":
            if self.voice_rejected:
                return self._resolve(decision, False, "sin-respuesta", "No lo pago: hacía falta el sí escrito.")
            self.voice_rejected = True
            return Result(None, SI_ESCRITO, decision=decision)

        if parsed is None:
            return self._resolve(decision, False, "sin-respuesta", "")
        if not parsed.si:
            return self._resolve(decision, False, f"usuario:{via}", "No lo hago.")

        scope, note, grant = self._scope(decision, parsed, via)

        if grant is not None:
            if scope == SIEMPRE:
                self.always.append(grant)
                self._save_always()
            else:
                self.grants.append(grant)

        return self._resolve(decision, True, f"usuario:{via}", note, scope)

    def _scope(self, decision: Decision, parsed: Answer, via: str):
        """(alcance, aviso, permiso a guardar o None)."""
        request, scope = decision.request, parsed.alcance

        if scope == UNA_VEZ:
            return UNA_VEZ, "", None

        if self._once_only(request, decision.nivel):
            return UNA_VEZ, "Esto solo lo permito una vez: la próxima vuelvo a preguntar.", None

        broad = parsed.todo or parsed.carpeta
        if broad and (decision.nivel not in (LEER, ESCRIBIR) or not self._is_path(request)):
            return UNA_VEZ, "«A todo» solo vale para leer o escribir archivos: lo permito esta vez.", None

        note = ""
        if scope == SIEMPRE and (via != "texto" or decision.nivel not in (LEER, ESCRIBIR)):
            scope, note = SESION, "«Siempre» solo vale por escrito y para leer o escribir: lo permito en esta sesión."

        tool, action = request.herramienta, request.accion

        if parsed.carpeta:
            folder = self._grant_folder(parsed.carpeta)
            if folder is None:
                return UNA_VEZ, "Esa carpeta no está dentro de la carpeta de trabajo: lo permito esta vez.", None
            return CARPETA, note, Grant(tool, action, folder, CARPETA, carpeta=True)

        if parsed.todo:
            if not decision.dentro:
                return UNA_VEZ, "Fuera de la carpeta de trabajo no doy permiso a todo: lo permito esta vez.", None
            return SESION, note, Grant(tool, action, "*", SESION, todo=True)

        return scope, note, Grant(tool, action, decision.clave, scope)

    def _grant_folder(self, text: str) -> str | None:
        """La carpeta dicha, como clave absoluta, si está dentro de una carpeta de trabajo y no es un patrón."""
        if not text or set(text) & set("*?[]") or text.startswith((BS, "/")) or (len(text) > 1 and text[1] == ":"):
            return None
        path = self._absolute(text).resolve()
        if self._inside(path) is None:
            return None
        return self._key(path)

    def _resolve(self, decision, allowed, decided, message, scope=UNA_VEZ) -> Result:
        self.pending, self.voice_rejected = None, False
        self._log(decision, "preguntar→si" if allowed else "preguntar→no", decided, scope if allowed else None)
        return Result(allowed, message, scope if allowed else None, decision)

    def authorize(self, request: Request, ask=None) -> Result:
        """check + pregunta en una llamada. ask(pregunta, detalle) devuelve (texto, via) o None;
        sin ask, lo que preguntaría se niega (como si no hubiera nadie)."""
        decision = self.check(request)

        if decision.efecto != PREGUNTAR:
            return Result(decision.efecto == LIBRE, decision.motivo, decision=decision)

        while True:
            reply = None

            if ask:
                token = ASKING.set((self, decision))
                try:
                    reply = ask(decision.pregunta, request.detalle)
                finally:
                    ASKING.reset(token)

            if reply is None:
                self.pending = None
                self._log(decision, "preguntar→no", "sin-respuesta")
                return Result(False, "Sin respuesta: no lo hago.", decision=decision)

            result = self.answer(*reply)

            if result is None:      # la pregunta ya no está (otra la caducó): ya quedó anotada como no
                return Result(False, "Sin respuesta: no lo hago.", decision=decision)

            if result.permitido is not None:
                return result

    # ------------------------------------------------------------ bitácora

    def _log(self, decision: Decision, outcome: str, decided: str, scope=None):
        request = decision.request
        params = {"objetivo": audit.clean_target(self._log_target(decision))}

        if request.importe is not None:
            params["importe"] = request.importe

        audit.log_decision({
            "sesion": self.session,
            "origen": request.origen,
            "herramienta": request.herramienta,
            "accion": request.accion,
            "parametros": params,
            "nivel": decision.nivel,
            "etiquetas": sorted(request.etiquetas),
            "decision": outcome,
            "decidio": decided,
            "regla": decision.regla,
            "alcance": scope,
            "deshacer": request.deshacer,
            "sha256": request.sha256,
        }, self.audit_path)

    def _log_target(self, decision: Decision) -> str:
        """Sin contenido: ruta relativa dentro de la carpeta de trabajo o solo el nombre; de una URL, el
        dominio; de las acciones de memoria, nada (su objetivo sería el dato)."""
        request = decision.request
        target = (request.objetivo or "").strip()

        if request.herramienta == "asia" and request.accion in CONTENT_ACTIONS and not self._is_path(request):
            return ""
        if request.herramienta == "asia" and request.accion == HIDE_WINDOWS:
            return hide_windows_target(target)
        if URL.match(target):
            parts = urlsplit(target if "://" in target else "http://" + target)
            return parts.hostname or ""
        if self._is_path(request):
            return decision.objetivo if decision.dentro else PurePosixPath(decision.objetivo).name
        return target
