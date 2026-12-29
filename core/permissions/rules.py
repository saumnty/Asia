"""Reglas del motor de permisos: efectos, niveles, solicitudes y coincidencias.

Tres efectos (libre / preguntar / prohibido) y cinco niveles de riesgo (leer,
escribir, ejecutar, red, dinero; docs/DISENO_PERMISOS.md, sección 3). Una regla
dice qué efecto tiene una herramienta + acción + objetivo; los patrones son glob
(fnmatch), sin distinguir mayúsculas. Precedencia: prohibido > preguntar > libre,
sin importar cuál es más específica (como Claude Code): un prohibido amplio no lo
abre una excepción.
"""
import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

LIBRE, PREGUNTAR, PROHIBIDO = "libre", "preguntar", "prohibido"
EFFECTS = (LIBRE, PREGUNTAR, PROHIBIDO)
PRECEDENCE = {PROHIBIDO: 0, PREGUNTAR: 1, LIBRE: 2}

LEER, ESCRIBIR, EJECUTAR, RED, DINERO = "leer", "escribir", "ejecutar", "red", "dinero"
LEVELS = (LEER, ESCRIBIR, EJECUTAR, RED, DINERO)

# Objetivo especial de una regla: cualquier ruta dentro de las carpetas de trabajo del motor.
INSIDE = "@dentro"

# Herramientas genéricas (las de M, MCP y los delegados) y la acción → nivel.
GENERIC_ACTION_LEVELS = {
    "leer": LEER, "listar": LEER, "buscar": LEER,
    "crear": ESCRIBIR, "escribir": ESCRIBIR, "anexar": ESCRIBIR, "borrar": ESCRIBIR, "mover": ESCRIBIR,
    "ejecutar": EJECUTAR, "abrir": EJECUTAR, "abrir_exacta": EJECUTAR, "delegar": EJECUTAR,
    "enviar": RED, "descargar": RED, "consultar": RED,
    "pagar": DINERO,
}

# Acciones de Asia (handlers de core/actions) → nivel (tabla 3.1 del diseño).
ASIA_ACTION_LEVELS = {
    **{name: LEER for name in (
        "read_file", "read_file_preview", "list_folder", "read_folder_context", "search_files", "search_text", "summarize_file",
        "explain_file", "review_file", "review_file_deep", "review_project", "review_project_files",
        "map_project", "find_references", "search_project_rag", "buscar", "recall", "list_tasks",
        "debug_project", "analyze_static",
    )},
    **{name: ESCRIBIR for name in (
        "create_file", "append_file", "apply_change", "remember", "forget", "add_task", "close_task",
        "update_project_memory", "summarize_and_save_project", "index_project_rag", "add_source",
        "set_active_project",
    )},
    # hide_windows: minimizar las ventanas de la lista del usuario (Z4). Solo admite "una vez".
    **{name: EJECUTAR for name in ("run_sandbox", "open_app", "hide_windows")},
}

# Lo que se puede deshacer (sección 6): el resto se avisa con "Esto no se puede deshacer."
REVERSIBLE_ACTIONS = {
    "crear", "escribir", "anexar", "mover", "create_file", "append_file", "apply_change",
    "remember", "forget", "add_task", "close_task",
}


URL = re.compile(r"^\s*(?:[a-z][a-z0-9+.-]*://|www\.)", re.I)
NETWORK_TOOLS = {"web", "red", "proveedor"}
LOCAL_DELEGATES = {"opencode-local", "opencode:ollama"}
# web.wikipedia_sin_preguntar: estos nombres y ningún otro (ni www., ni m., ni un subdominio, ni un puerto).
WIKIPEDIA_HOSTS = frozenset({"es.wikipedia.org", "en.wikipedia.org"})


def wikipedia_exacta(url) -> bool:
    """url es https hacia es.wikipedia.org o en.wikipedia.org, escrita sin rodeos: solo ASCII visible, sin barras
    invertidas, sin usuario, puerto ni punto final en el nombre."""
    if not isinstance(url, str) or "\\" in url or any(not " " < c < "\x7f" for c in url):
        return False

    try:
        partes = urlsplit(url)
    except ValueError:
        return False

    return partes.scheme == "https" and partes.netloc.lower() in WIKIPEDIA_HOSTS
NETWORK_COMMAND = re.compile(
    r"(?i)(?:^|[\s/\\\"'])(?:curl|wget|invoke-webrequest|iwr|invoke-restmethod|irm|ssh|scp|ftp|nc|ncat|"
    r"bitsadmin|certutil)(?:\.exe)?\b|\bpip3?(?:\.exe)?\s+(?:install|download)\b|\bnpm\s+(?:install|i)\b|"
    r"\bgit(?:\.exe)?\b.*\b(?:clone|fetch|pull|push)\b")


def max_level(*levels) -> str:
    return max(levels, key=LEVELS.index)


def level_of(tool: str, action: str, level=None) -> str:
    if level:
        if level not in LEVELS:
            raise ValueError(f"nivel desconocido: {level}")
        return level

    if tool == "asia" and action in ASIA_ACTION_LEVELS:
        return ASIA_ACTION_LEVELS[action]

    if action in GENERIC_ACTION_LEVELS:
        return GENERIC_ACTION_LEVELS[action]

    # 2.x: aprobar una skill o autorizar un servidor MCP deja que luego se ejecute; no sale a la red por sí solo.
    if (tool.split(":", 1)[0], action) in (("skill", "aprobar"), ("mcp", "autorizar")):
        return EJECUTAR

    # 2.x: cifrar y descifrar escriben un archivo nuevo al lado (no salen a la red).
    if tool in ("x2-llavero", "x2-cifrado-borrar") or tool == "archivo" and action in ("cifrar", "descifrar"):
        return ESCRIBIR

    # 2.x: quitar acceso desde la app de escritorio (revocar, olvidar).
    if tool == "x2-app":
        return ESCRIBIR

    # Lo desconocido se trata como lo más delicado que no cuesta dinero.
    return RED


@dataclass(frozen=True)
class Request:
    """Una acción que alguien quiere hacer. detalle e importe son para la pantalla y la pregunta,
    nunca para la bitácora (la bitácora solo guarda el objetivo resumido)."""
    herramienta: str                  # "archivo", "comando", "app", "proveedor", "mcp:<servidor>", "asia"…
    accion: str                       # "leer", "escribir", "ejecutar", "enviar"… o el handler de Asia
    objetivo: str = ""                # ruta, comando, proveedor o dominio
    nivel: str | None = None          # si no, se deduce de la acción
    origen: str = "asia"              # asia, M, opencode, claude-code, bot:<nombre>
    etiquetas: frozenset = field(default_factory=frozenset)
    existe: bool | None = None        # para crear/escribir: si el archivo ya existe
    detalle: str = ""                 # diff, código o lista: va a la pantalla
    importe: float | None = None      # nivel dinero
    sha256: str | None = None         # hash de lo que se escribe o envía
    deshacer: str | None = None       # id de la copia previa (core/permissions/undo.py) para /deshacer
    urls: tuple = ()                  # web: las URL que se van a pedir con GET (las mira wikipedia_exacta)
    pregunta: str = ""                # la frase de la pregunta, si quien llama sabe decirla mejor (MCP: la rama y el repo)

    def __post_init__(self):
        # Mayúsculas no cambian nada: "Archivo" es "archivo" y "Emocional" es "emocional".
        object.__setattr__(self, "herramienta", (self.herramienta or "").strip().lower())
        object.__setattr__(self, "accion", (self.accion or "").strip().lower())
        object.__setattr__(self, "etiquetas", frozenset(e.strip().lower() for e in self.etiquetas))

    @property
    def deduced_level(self) -> str:
        """El nivel por la acción, la herramienta y lo que diga quien llama, sin mirar el destino ni el importe."""
        deduced = level_of(self.herramienta, self.accion)
        if self.nivel:
            deduced = max_level(deduced, level_of(self.herramienta, self.accion, self.nivel))
        return deduced

    @property
    def base_level(self) -> str:
        """El nivel por la acción y la herramienta, sin mirar el destino."""
        return DINERO if self.importe is not None or self.accion in ("pagar", "comprar") else self.deduced_level

    @property
    def network(self) -> bool:
        """Toca la red, aunque su nivel final sea dinero (un envío de pago a un proveedor también sale)."""
        level = self.deduced_level
        return bool(level == RED or URL.match(self.objetivo or "") or self.herramienta in NETWORK_TOOLS
                    or (self.accion == "delegar" and self.objetivo.lower() not in LOCAL_DELEGATES)
                    or (level == EJECUTAR and NETWORK_COMMAND.search(self.objetivo or "")))

    @property
    def level(self) -> str:
        """El nivel más alto de lo que hace: quien llama puede subirlo, nunca bajarlo; un importe es dinero;
        una URL, una herramienta web, un comando de red o delegar a un externo es red."""
        level = self.base_level
        if level == DINERO:
            return DINERO
        return max_level(level, RED) if self.network else level

    @property
    def reversible(self) -> bool:
        # Cifrar y descifrar solo agregan un archivo al lado: /deshacer lo quita. El llavero (abrir, crear, agregar) no
        # destruye nada; solo «olvidar» sí, y sigue avisando.
        if self.herramienta == "archivo" and self.accion in ("cifrar", "descifrar"):
            return self.level == ESCRIBIR

        if self.herramienta == "x2-llavero":
            return self.accion != "olvidar"

        return self.accion in REVERSIBLE_ACTIONS and self.level == ESCRIBIR


@dataclass(frozen=True)
class Rule:
    id: str
    efecto: str
    herramienta: str = "*"
    accion: str = "*"
    objetivo: str = "*"
    motivo: str = ""
    exacto: bool = False     # solo en reglas del código: el objetivo entero, sin comodines ni "por su nombre"

    def __post_init__(self):
        if self.efecto not in EFFECTS:
            raise ValueError(f"regla {self.id}: efecto desconocido {self.efecto!r}")

    def matches(self, request: Request, target: str, inside: bool = False) -> bool:
        """inside: el objetivo es una ruta dentro de las carpetas de trabajo (para el patrón "@dentro")."""
        if self.exacto:
            target_ok = (target or "") == self.objetivo
        elif self.objetivo == INSIDE:
            target_ok = inside
        else:
            target_ok = target_matches(self.objetivo, target)
        return glob(self.herramienta, request.herramienta) and glob(self.accion, request.accion) and target_ok

    @classmethod
    def from_dict(cls, data: dict) -> "Rule":
        unknown = set(data) - {"id", "efecto", "herramienta", "accion", "objetivo", "motivo"}
        if unknown:
            raise ValueError(f"regla con claves desconocidas: {sorted(unknown)}")
        return cls(**data)

    def to_dict(self) -> dict:
        return {"id": self.id, "efecto": self.efecto, "herramienta": self.herramienta,
                "accion": self.accion, "objetivo": self.objetivo, "motivo": self.motivo}


def glob(pattern: str, value: str) -> bool:
    return fnmatch.fnmatchcase((value or "").lower(), (pattern or "*").lower())


def target_matches(pattern: str, target: str) -> bool:
    """El objetivo coincide entero o por su nombre (".env" atrapa "a/b/.env");
    "carpeta/**" atrapa todo lo que hay dentro de carpeta."""
    if pattern in ("*", "**"):
        return True

    if not pattern:
        return False

    target = (target or "").lower()
    pattern = pattern.lower()

    if pattern.endswith("/**"):
        base = pattern[:-3]
        return target == base or target.startswith(base + "/") or fnmatch.fnmatchcase(target, pattern)

    return fnmatch.fnmatchcase(target, pattern) or fnmatch.fnmatchcase(PurePosixPath(target).name, pattern)


def strongest(effects) -> str | None:
    effects = list(effects)
    return min(effects, key=PRECEDENCE.__getitem__) if effects else None


def posix(path) -> str:
    return Path(path).as_posix()
