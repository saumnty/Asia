"""Rutas absolutas de los datos internos de Asia.

Todo se calcula desde la raíz del proyecto, así que funciona igual sin
importar desde qué carpeta se ejecute Asia. Las rutas que da el usuario
("core/brain.py", ".") se siguen resolviendo contra su carpeta actual.
"""
import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

CONFIG_DIR = PROJECT_ROOT / "config"
DEFAULTS_FILE = CONFIG_DIR / "defaults.json"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
APPS_FILE = CONFIG_DIR / "apps.json"
# Cómo se dicen siglas, palabras y símbolos en voz alta (core/voice/pronunciation.py).
PRONUNCIATION_FILE = CONFIG_DIR / "pronunciacion.json"
# Apps encontradas en el menú Inicio (no versionado; ver tools/app_tool.py).
APPS_LEARNED_NAME = "apps_learned.json"
APPS_LEARNED_FILE = CONFIG_DIR / APPS_LEARNED_NAME

MEMORY_DIR = PROJECT_ROOT / "memory"
MEMORY_FILE = MEMORY_DIR / "memory.json"
PROJECTS_DIR = MEMORY_DIR / "projects"
PENDING_CHANGE_FILE = MEMORY_DIR / "pending_change.json"
PENDING_RUN_FILE = MEMORY_DIR / "pending_run.json"
BACKUPS_DIR = MEMORY_DIR / "backups"

DATA_DIR = PROJECT_ROOT / "data"
CHROMA_DIR = DATA_DIR / "chroma"
# Fase R: pendientes y resumen de la última sesión (no versionados).
REFLECTION_DIR = DATA_DIR / "reflexion"
# Salidas completas de herramientas que entraron recortadas al prompt (core/tool_output.py).
TOOL_OUTPUT_DIR = DATA_DIR / "salidas"
# Resúmenes de ~20 líneas de cada tarea de M (modo maratón).
LESSONS_DIR = DATA_DIR / "lecciones"
UNDO_DIR = DATA_DIR / "deshacer"           # copias previas y diario de /deshacer (2.0)
# M (2.0): planes, datos de cada corrida y su parche.
M_DIR = DATA_DIR / "m"
# Los sandboxes de /m hacer van fuera del árbol de Asia: la guardia de las pruebas de M niega leer data/, y con
# el sandbox dentro tendría que quitar esa prohibición entera (core/maraton/aislamiento.py).
M_WORK_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "Asia" / "m"
# Z4 (core/hide_windows.py): tu lista de apps y lo que Asia minimizó y aún no restauró (no versionados).
HIDE_LIST_FILE = DATA_DIR / "ventanas" / "lista.json"
HIDE_STATE_FILE = DATA_DIR / "ventanas" / "minimizadas.json"
# Base de conocimiento local del Knowledge Manager (2.x): SQLite FTS5, aparte de la biblioteca RAG.
KNOWLEDGE_FILE = DATA_DIR / "conocimiento" / "base.sqlite3"
# 2.x (asia_2_x): tus skills externas y lo que aprobaste o autorizaste (protegidos: core/permissions/engine.py).
SKILLS_DIR = PROJECT_ROOT / "skills"
SKILLS_APPROVED_FILE = DATA_DIR / "skills" / "aprobadas.json"
MCP_AUTH_FILE = DATA_DIR / "mcp" / "autorizados.json"
CLI_APPROVED_FILE = DATA_DIR / "cli" / "aprobados.json"
BOLSA_COUNTER_FILE = DATA_DIR / "bolsa" / "contador.json"         # Q: consultas de hoy (solo un número)
CATALOG_YES_FILE = DATA_DIR / "mcp" / "catalogo_si.json"       # los «sí» a servidores del catálogo
CLI_GENERATED_DIR = DATA_DIR / "cli" / "generados"              # CLIs de la plantilla de Asia
SKILLS_OUTPUT_DIR = DATA_DIR / "skills" / "salida"              # lo que escribe una skill al usarse
ISOLATED_DIR = DATA_DIR / "aislado"                               # X1: entrada y salida del contenedor
AGENTS_FILE = DATA_DIR / "agentes" / "equipos.json"                # O3: alias y hash del token de cada equipo
BOT_CREDENTIALS_FILE = DATA_DIR / "bots" / "credenciales.json"     # bots revocados y usos por hora (sin valores)
MCP_PC_LOG_FILE = DATA_DIR / "mcp_pc" / "bitacora.jsonl"       # P: qué pidió un cliente MCP y qué se decidió
SERVER_TOKEN_FILE = DATA_DIR / "servidor" / "token.key"   # O1 (core/x2/servidor.py)
SERVER_DEVICES_FILE = DATA_DIR / "servidor" / "dispositivos.json"   # O1: solo hashes de tokens (core/x2/emparejar.py)
SERVER_LOG_FILE = PROJECT_ROOT / "logs" / "servidor.jsonl"                     # O1: quién se emparejó o falló, sin tokens ni textos
CLAUDE_COUNTER_FILE = DATA_DIR / "claude" / "contador.json"          # llamadas a Claude por día y tipo (solo números)
DESKTOP_FORM_FILE = DATA_DIR / "escritorio" / "forma.json"          # la casa de Asia: orbe o bóxer
VIGIA_DIR = DATA_DIR / "vigia"
VIGIA_LIST_FILE = DATA_DIR / "vigia" / "lista.json"
SCHEDULE_FILE = DATA_DIR / "programacion" / "programados.json"   # tareas y recordatorios a una hora (2.0)
AVISOS_FILE = DATA_DIR / "avisos" / "avisos.json"                   # Duet: vigías de búsqueda (core/x2/avisos.py)
AVISOS_MAPA_FILE = DATA_DIR / "avisos" / "mapa_correo.json"        # Duet: remitentes y temas que aprobaste
# /imagen (core/x2/imagen.py): las copias van aquí (ignorado por git) y su bitácora, sin nombres ni contenido.
IMAGENES_DIR = DATA_DIR / "imagenes"
# Dispositivos (core/x2/dispositivos.py): la lista de autorizados vive FUERA del repo, como M_WORK_DIR.
DISPOSITIVOS_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "Asia" / "dispositivos"
DISPOSITIVOS_FILE = DISPOSITIVOS_DIR / "autorizados.json"
# Cifrado de archivos (2.x, core/x2/cifrado_cmd.py): fuera del repo, como los dispositivos.
CIFRADO_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "Asia" / "cifrado"
LLAVERO_FILE = CIFRADO_DIR / "llavero.asiacif"
CONFIDENCIALES_FILE = CIFRADO_DIR / "confidenciales.json"           # huellas de rutas (no de contenido) que nunca salen
TASKS_FILE = REFLECTION_DIR / "pendientes.json"
SESSION_SUMMARY_FILE = REFLECTION_DIR / "ultima_sesion.json"
# Fase H: las fuentes de la biblioteca de conocimiento (no versionadas).
SOURCES_FILE = DATA_DIR / "biblioteca" / "fuentes.json"
GLOSSARY_DIR = DATA_DIR / "biblioteca"
# Fase H, capa 3: los embeddings de los artículos ya leídos (no versionados).
WIKIPEDIA_CACHE_FILE = DATA_DIR / "wikipedia" / "embeddings.sqlite3"

# La extensión de Claude Code para VS Code trae su claude.exe (core/delegar.py lo busca aquí).
VSCODE_EXTENSIONS_DIR = Path.home() / ".vscode" / "extensions"
# La sesión PROPIA del Claude Code delegado (decisiones R1 y R2): su HOME, con la configuración en .claude/.
# Fuera del repo y de la copia del proyecto, protegida como secreto. Tu sesión no se lee ni se copia.
DELEGATE_SESSION_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") \
    / "Asia" / "delegado" / "claude-code"

# La casa del MODO CÓDIGO: otra distinta de la de /delegar (esa se limpia entera tras cada delegación; esta conserva la
# transcripción de la sesión activa para poder retomarla). Mismas reglas: fuera de Asia y del proyecto, nunca tu ~/.claude.
CODE_SESSION_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") \
    / "Asia" / "codigo" / "claude-code"
# Estado de la sesión de código (id, proyecto, números de contexto, encargos hechos): data/ no va a git.
CODE_STATE_DIR = DATA_DIR / "codigo"

LOGS_DIR = PROJECT_ROOT / "logs"
# Resultados de las mediciones con modelo (test/manual/check_m*.py): éxito, tokens y tiempo, sin contenido.
CHECKS_DIR = LOGS_DIR / "checks"
# Una línea por envío a un proveedor externo, sin el texto (fase G).
EXTERNAL_AUDIT_FILE = LOGS_DIR / "external_audit.jsonl"
# Una línea por decisión del motor de permisos (2.0), sin contenido.
PERMISSIONS_AUDIT_FILE = LOGS_DIR / "permisos.jsonl"
# Una línea por llamada a una herramienta MCP (fase N), sin argumentos ni resultado.
MCP_AUDIT_FILE = LOGS_DIR / "mcp.jsonl"
# Una línea por respuesta de proveedor (2.0): fecha, proveedor, tokens, USD y hash; sin texto.
SPEND_FILE = LOGS_DIR / "gastos.jsonl"
SCHEDULE_LOG_FILE = LOGS_DIR / "programacion.jsonl"
PROGRAMADOS_NOTAS_FILE = DATA_DIR / "programacion" / "notas.txt"   # lo que anota un programado !nota (2.x)
AVISOS_LOG_FILE = LOGS_DIR / "avisos.jsonl"                          # Duet: qué leyó y qué avisó, sin contenido
IMAGEN_LOG_FILE = LOGS_DIR / "imagen.jsonl"                            # /imagen: operación y tamaños, sin nombres
CIFRADO_LOG_FILE = LOGS_DIR / "cifrado.jsonl"                           # evento, nombre base, tamaño y ok; nunca contraseñas
DISPOSITIVOS_LOG_FILE = LOGS_DIR / "dispositivos.jsonl"            # evento y alias; nunca MAC, IP ni nombres
# Una línea por delegación a OpenCode / Claude Code (2.0): proyecto, delegado, rama, resultado y shas; sin contenido.
DELEGATE_LOG_FILE = LOGS_DIR / "delegaciones.jsonl"
DIAGNOSTIC_FILE = LOGS_DIR / "diagnostico.jsonl"      # fallos sin reproducir (core/diagnostico.py, docs/DIAGNOSTICO.md)
CODE_LOG_FILE = LOGS_DIR / "codigo.jsonl"          # una línea por llamada, sin texto, diff ni rutas absolutas
# Reglas propias y permisos "siempre" (opcional; si no existe, solo las reglas del código).
PERMISSIONS_FILE = CONFIG_DIR / "permisos.json"


def has_ignored_part(path: Path, root: Path, ignored: set[str]) -> bool:
    """True si alguna parte de path, relativa a root, está en ignored.

    Se compara contra la ruta relativa para que analizar, por ejemplo, la
    carpeta "pruebas" no la descarte entera por llamarse como una ignorada.
    """
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        parts = path.parts

    return any(part.lower() in ignored for part in parts)


def es_de_afecto(path) -> bool:
    """True si path es data/afecto o está dentro (tu registro de ánimo): no se lee ni se recorre."""
    carpeta = os.path.normcase(os.path.realpath(PROJECT_ROOT / "data" / "afecto"))
    real = os.path.normcase(os.path.realpath(path))
    return real == carpeta or real.startswith(carpeta + os.sep)


def iter_files(root: Path, ignored: set[str]):
    """Recorre los archivos de root sin ENTRAR en las carpetas ignoradas.

    A diferencia de filtrar el resultado de rglob, no se listan node_modules,
    target, .git, etc., que en proyectos grandes tienen miles de archivos.
    Tampoco entra en data/afecto.
    """
    if es_de_afecto(root):
        return

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name.lower() not in ignored
                       and not (name.lower() == "afecto" and es_de_afecto(os.path.join(dirpath, name)))]

        for name in filenames:
            yield Path(dirpath) / name


def is_private_data(path: Path) -> bool:
    """True si path está dentro de la memoria o los datos internos de Asia."""
    resolved = path.resolve()
    return resolved.is_relative_to(MEMORY_DIR) or resolved.is_relative_to(DATA_DIR)
