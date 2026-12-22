"""Herramientas MCP con el motor de permisos (fase N): lista de servidores permitidos, nivel por
herramienta, bitácora de cada llamada y resultados tratados como dato, nunca como instrucción.

Nada se conecta solo: solo los servidores de la lista (mcp_servers), y de cada uno solo las
herramientas que el servidor anuncia. Cada servidor se describe así:

    "notas": {
        "comando": ["python", "servidor_notas.py"],   # sin shell; "python" es el de la sesión
        "remoto": false,                              # true: todo lo que sale cuenta como red
        "herramientas": {"leer_nota": "leer", "borrar_nota": "borrar"},
        "permisos": {"leer_nota": "libre"},           # efecto propio; nunca abre una política
        "path_extra": []                              # carpetas para el PATH (p. ej. la de node)
    }

Las herramientas de lectura (clase leer, listar o buscar) de un servidor local son libres, salvo que
"permisos" diga otra cosa; escribir, borrar, enviar y lo demás preguntan mostrando qué harán (servidor,
herramienta y argumentos, con los secretos redactados). Un servidor remoto es red: pregunta siempre.
Una herramienta sin clase en "herramientas" se trata como la más delicada que no cuesta dinero
(red): pregunta. Lo que diga el propio servidor (descripciones, anotaciones como readOnlyHint)
es dato del servidor y no baja el nivel. Los argumentos con forma de ruta pasan además por las
políticas del motor (.env, claves, archivos protegidos, fuera de la carpeta de trabajo).
"""
import hashlib
import itertools
import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core import paths, programas
from core.mcp.client import MCPError, StdioClient, program_path


class MCPDenegado(MCPError):
    """No dijiste que sí a arrancar el servidor: no se lanzó nada."""
from core.permissions import PermissionEngine, Request, Rule
from core.permissions.rules import EFFECTS, GENERIC_ACTION_LEVELS, LEER, LIBRE, URL
from core.secrets_filter import redact
from core.provenance import DESCONOCIDO, HERRAMIENTA, como_dato
from tools.sandbox import minimal_env

SERVER_KEYS = {"comando", "remoto", "herramientas", "permisos", "path_extra", "raiz", "paquete"}   # paquete: 2.x
# "raiz": carpeta contra la que el servidor resuelve las rutas relativas; el motor revisa esa ruta real.
PATH_KEYS = {"path", "paths", "file", "filename", "filepath", "file_path", "ruta", "archivo", "directory", "dir",
             "folder", "carpeta", "source", "destination", "target", "uri",
             # mcp-server-git: sin repo_path, leer el historial de un repositorio de fuera no se preguntaba.
             "repo_path", "repository", "repo", "files"}
# La clave cuya carpeta es la base de las demás rutas relativas (en git_add, "files" cuelga del repositorio).
REPO_KEYS = ("repo_path", "repository", "repo")
# Un servidor de git no se reconoce por el nombre que le pusiste: "git" como palabra en su comando
# (mcp-server-git, mcp_server_git, git-mcp-server; no github-…), --repository o herramientas git_….
GIT_PALABRA = re.compile(r"(?<![a-z])git(?![a-z])")
MAX_RESULT_CHARS = 20_000
RANGO = re.compile(r"\.{2,3}(?![/\\.])")
DISCO = re.compile(r"^[A-Za-z]:[\\/]")
FILE_ACTIONS = {"crear", "escribir", "anexar", "borrar", "mover"}
UNCLASSIFIED = "usar"   # acción desconocida para el motor → nivel red → pregunta


@dataclass
class ToolResult:
    servidor: str
    herramienta: str
    texto: str
    error: bool = False
    permitido: bool = True
    mensaje: str = ""
    etiqueta: str = DESCONOCIDO      # "herramienta" si su clase es conocida; ninguna sale sin preguntar
    recortado: bool = False

    def as_data(self) -> str:
        """Para meterlo en un prompt: marcado como dato de la herramienta, nunca como instrucciones
        (core.provenance.como_dato, que además neutraliza los delimitadores que traiga el texto)."""
        return como_dato(self.texto, self.etiqueta, titulo=f"resultado de la herramienta {self.servidor}/{self.herramienta}")


def etiqueta_resultado(server: dict, tool: str) -> str:
    """"herramienta" si la herramienta tiene clase en la lista del servidor; sin clase, "desconocido"
    (lo más restrictivo que no es emocional, como antes)."""
    return HERRAMIENTA if tool in ((server or {}).get("herramientas") or {}) else DESCONOCIDO


def validate_servers(servers) -> list[str]:
    errors = []
    if not isinstance(servers, dict):
        return ["mcp_servers debe ser un objeto {nombre: servidor}"]

    for name, server in servers.items():
        if not isinstance(server, dict):
            errors.append(f"{name}: debe ser un objeto")
            continue
        unknown = set(server) - SERVER_KEYS
        if unknown:
            errors.append(f"{name}: claves desconocidas {sorted(unknown)}")
        command = server.get("comando")
        if not isinstance(command, list) or not command or not all(isinstance(c, str) for c in command):
            errors.append(f"{name}: comando debe ser una lista de textos")
        elif any("obscura" in os.path.basename(c.replace("\\", "/")).lower() for c in command):
            errors.append(f"{name}: Obscura no se añade como servidor MCP genérico: solo por su adaptador "
                          "(core/x2/obscura.py), que fija --obey-robots y nunca stealth")
        for tool, action in (server.get("herramientas") or {}).items():
            if action not in GENERIC_ACTION_LEVELS:
                errors.append(f"{name}: herramientas.{tool}: acción desconocida {action!r}")
        for tool, effect in (server.get("permisos") or {}).items():
            if effect not in EFFECTS:
                errors.append(f"{name}: permisos.{tool}: efecto desconocido {effect!r}")
        if not isinstance(server.get("remoto", False), bool):
            errors.append(f"{name}: remoto debe ser true o false")
    return errors


FILES_SERVER = Path(__file__).with_name("servidor_archivos.py")


def files_server(root) -> dict:
    """El único servidor que viene con Asia (decisión 7): leer archivos, solo dentro de `root`."""
    root = str(Path(root).resolve())
    return {"comando": ["python", "-I", str(FILES_SERVER), root], "raiz": root,
            "herramientas": {"listar": "leer", "leer": "leer"}, "permisos": {"listar": "libre", "leer": "libre"}}


def describe_call(name, tool, action, arguments) -> str:
    """Qué hará la llamada, para la pantalla de la pregunta (nunca para la bitácora): servidor, herramienta,
    clase y argumentos recortados, con los secretos redactados."""
    lines = [f"Servidor MCP {name} · herramienta {tool} · clase {action}"]
    for key, value in (arguments or {}).items():
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
        text = " ".join(redact(text)[0].split())
        lines.append(f"  {key}: {text[:200]}{'…' if len(text) > 200 else ''}")
    return "\n".join(lines)


BRANCH_KEYS = ("branch_name", "branch", "new_branch")


EFECTOS = {"escribir": "Cambia algo.", "crear": "Crea algo.", "anexar": "Añade datos.", "mover": "Mueve cosas.",
           "borrar": "Puede borrar o descartar cambios.", "enviar": "Envía datos fuera.",
           "descargar": "Descarga de la red.", "ejecutar": "Ejecuta algo.", "delegar": "Delega la tarea.",
           UNCLASSIFIED: "No está clasificada: no sé si solo lee o cambia algo."}


def question_for(tool, action, arguments, servidor="", remoto=False) -> str:
    """La pregunta de una escritura MCP con lo que de verdad hace, en vez de «¿Creo repo?» o «¿Escribo en git_add?»:
    la rama y el repositorio si crea una rama; si no, qué herramienta, en qué repositorio (o servidor) y su efecto.
    "" si no sé redactarla (nombres raros): entonces vale la de siempre."""
    arguments = arguments or {}
    tool = str(tool)

    # Un nombre de herramienta, de rama o de repositorio es texto de un servidor o del modelo: solo palabras simples,
    # nunca texto libre que cambie lo que dice la pregunta.
    if not re.fullmatch(r"[\w.-]{1,60}", tool):
        return ""

    repo = next((arguments[k] for k in REPO_KEYS if isinstance(arguments.get(k), str) and arguments[k]), "")
    repo = " ".join(redact(Path(repo).name)[0].split())[:80] if repo else ""

    if repo and not re.fullmatch(r"[\w.-]{1,80}", repo):
        repo = ""

    # Solo la herramienta que de verdad crea una rama: otras (create_or_update_file, push_files…) también llevan
    # "branch" y la pregunta mentiría sobre lo que hacen.
    if action == "crear" and re.search(r"(?:^|_)create_branch$", tool):
        branch = next((arguments[k] for k in BRANCH_KEYS if isinstance(arguments.get(k), str) and arguments[k]), "")

        if re.fullmatch(r"[\w./-]{1,80}", branch):
            return f"¿Creo la rama «{branch}» en el repositorio «{repo}»?" if repo else f"¿Creo la rama «{branch}»?"

        return ""

    efecto = EFECTOS.get(action)

    if efecto is None:
        return ""

    donde = f" en el repositorio «{repo}»" if repo else (f" del servidor «{servidor}»" if re.fullmatch(r"[\w.-]{1,40}", str(servidor)) else "")
    red = " Sale a la red." if remoto else ""

    return f"¿Ejecuto «{tool}»{donde}? {efecto}{red}"


def path_arguments(arguments, keys=PATH_KEYS) -> list[str]:
    """Los valores de texto de las claves con nombre de ruta (también dentro de listas y objetos)."""
    found = []

    def walk(value, key=""):
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, str(k).lower())
        elif isinstance(value, list):
            for item in value:
                walk(item, key)
        elif isinstance(value, str) and key in keys:
            found.append(value[7:] if value.startswith("file://") else value)

    walk(arguments or {})
    return found


def revision_values(arguments) -> dict:
    """{valor: [rutas]} de cada "revisión:ruta" (git_show HEAD:.env enseña el archivo, y git_diff
    HEAD:.env..HEAD:a también): esas rutas hay que poder leerlas. "target" solo cuenta en una herramienta de git
    (con repositorio) y si no es una ruta de disco como C:\\x."""
    arguments = arguments or {}
    de_git = any(k in arguments for k in REPO_KEYS)
    found = {}
    for key, value in arguments.items():
        name = str(key).lower()
        if not isinstance(value, str) or ":" not in value or not (name == "revision" or name == "target" and de_git):
            continue
        if DISCO.match(value):
            continue
        # Un rango son dos revisiones. ".." seguido de una barra es parte de una ruta, no un rango.
        paths_in_value = [extremo.partition(":")[2] for extremo in RANGO.split(value)]
        found[value] = [p for p in paths_in_value if p]
    return found


def revisiones_sin_ruta(arguments) -> list[str]:
    """Cada revisión que no nombra ruta ("HEAD", un sha, cada extremo de "a..b"), de las mismas claves que
    revision_values. Puede ser un blob: git_show enseñaría su contenido sin ninguna ruta que juzgar."""
    arguments = arguments or {}
    de_git = any(k in arguments for k in REPO_KEYS)
    found = []
    for key, value in arguments.items():
        name = str(key).lower()
        if not isinstance(value, str) or not (name == "revision" or name == "target" and de_git) or DISCO.match(value):
            continue
        found += [extremo for extremo in RANGO.split(value) if extremo.strip() and ":" not in extremo]
    return found


def es_de_git(server: dict, anunciadas=()) -> bool:
    """El servidor trabaja sobre repositorios git: lo dice su comando o el nombre de alguna herramienta (de la
    lista o de las que anuncia). Ante la duda, sí: lo peor es una puerta de más."""
    comando = [str(parte).lower() for parte in server.get("comando") or []]
    if any(GIT_PALABRA.search(Path(parte).name) or parte.startswith("--repository") for parte in comando):
        return True
    nombres = [*(server.get("herramientas") or {}), *(server.get("permisos") or {}), *anunciadas]
    return any(re.match(r"git(?![a-z])", str(n).lower()) for n in nombres)


def repos_del_comando(server: dict) -> list[str]:
    """Las rutas de --repository (o -r, o --repository=…) del comando del servidor."""
    comando = [str(parte) for parte in server.get("comando") or []]
    found = [parte.partition("=")[2] for parte in comando if parte.startswith("--repository=")]
    found += [siguiente for parte, siguiente in itertools.pairwise(comando) if parte in ("--repository", "-r")]
    return found


def _por_un_enlace(path: str) -> bool:
    """La ruta pasa por un enlace en el disco: lo que se juzgaría no es lo que git guarda con ese nombre."""
    try:
        return os.path.normcase(str(Path(path).resolve())) != os.path.normcase(os.path.abspath(path))
    except (OSError, ValueError, RuntimeError):
        return True


def result_text(result: dict) -> str:
    parts = []
    for item in result.get("content") or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "text":
            parts.append(str(item.get("text", "")))
        else:
            parts.append(f"[contenido {item.get('type', '?')} omitido]")
    if not parts and "structuredContent" in result:
        parts.append(json.dumps(result["structuredContent"], ensure_ascii=False))
    return "\n".join(parts)


@dataclass
class MCPHub:
    servers: dict
    engine: PermissionEngine
    ask: object = None                       # ask(pregunta, detalle) → (texto, via) o None
    work_dir: Path | None = None             # carpeta de trabajo de los servidores (por defecto data/mcp)
    audit_path: Path | None = None           # por defecto paths.MCP_AUDIT_FILE
    clients: dict = field(default_factory=dict)
    tools: dict = field(default_factory=dict)

    def __post_init__(self):
        errors = validate_servers(self.servers)
        if errors:
            raise ValueError("; ".join(errors))
        for name, server in self.servers.items():
            own = server.get("permisos") or {}
            for tool, effect in own.items():
                self.engine.rules.append(Rule(f"mcp-{name}-{tool}", effect, f"mcp:{name}", "*", tool,
                                              "permiso propio del servidor (mcp_servers)"))
            # [sin probar] Leer con un servidor local es libre (las rutas de los argumentos siguen pasando por
            # las políticas del motor); un remoto es red y pregunta. TODO(opus): pruebas.
            if not server.get("remoto"):
                for tool, action in (server.get("herramientas") or {}).items():
                    if GENERIC_ACTION_LEVELS.get(action) == LEER and tool not in own:
                        self.engine.rules.append(Rule(f"mcp-{name}-{tool}-lectura", LIBRE, f"mcp:{name}", action, tool,
                                                      "herramienta de solo lectura de un servidor permitido"))

    # ------------------------------------------------------------ conexión

    def _permiso_de_arrancar(self, name):
        """Arrancar un servidor es ejecutar un programa (y un `npx` o un remoto pueden bajar paquetes o salir a la red): se pregunta
        ANTES, una vez por servidor y conexión. Sin tu «sí» (o sin nadie que conteste) no se lanza nada."""
        server = self.servers[name]

        if list(server.get("comando") or [])[:3] == ["python", "-I", str(FILES_SERVER)] and not server.get("remoto"):
            return          # el que trae Asia (files_server): su propio código, solo lee dentro de su raíz y no toca la red
        comando = " ".join(str(c) for c in server.get("comando") or [])[:200]
        remoto = bool(server.get("remoto"))
        pedido = Request(f"mcp:{name}", "arrancar", name, nivel="ejecutar", origen=self.engine.origin,
                         detalle=f"Lanza «{comando}» en tu PC. " + ("Es un servidor REMOTO: sale a la red. " if remoto else "")
                                 + "Un servidor puede bajar paquetes o conectarse (npx, uvx…) y luego anuncia sus herramientas.",
                         pregunta=f"¿Arranco el servidor MCP «{name}»?" + (" Es remoto y sale a la red." if remoto else ""))

        if not self.engine.authorize(pedido, self.ask).permitido:
            raise MCPDenegado(f"permiso negado: no arranqué el servidor «{name}»")

    def connect(self, name) -> StdioClient:
        if name not in self.servers:
            raise MCPError(f"{name} no está en la lista de servidores permitidos")
        if name in self.clients:
            return self.clients[name]

        self._permiso_de_arrancar(name)
        server = self.servers[name]
        cwd = self._server_dir(name)
        cwd.mkdir(parents=True, exist_ok=True)
        env = minimal_env(cwd)
        extra = [str(p) for p in server.get("path_extra") or [] if os.path.isabs(str(p))]
        env["PATH"] = os.pathsep.join([*extra, env["PATH"]])
        try:
            programa = program_path(server["comando"][0], self.proyectos_vetados(server), extra)
        except MCPError as error:
            raise MCPError(f"{error}. No tomo programas de las carpetas en las que trabajas; si es tuyo y está en "
                           "una de ellas, ponlo en path_extra") from error
        command = [programa, *server["comando"][1:]]

        client = StdioClient(command, cwd=cwd, env=env).start()
        self.clients[name] = client
        self.tools[name] = {t["name"]: t for t in client.list_tools()}
        return client

    def proyectos_vetados(self, server: dict) -> list:
        """De dónde no sale el programa de un servidor: su "raiz" y, tenga o no, los proyectos en los que estás
        trabajando (una carpeta suya en el PATH no puede suplantarlo). Lo que escribas en path_extra sí vale."""
        raiz = [server["raiz"]] if server.get("raiz") else []
        return [*raiz, *programas.proyectos_de(self.engine.folders)]

    def close(self):
        for client in self.clients.values():
            client.close()
        self.clients.clear()

    def list_tools(self, name) -> list[dict]:
        """Nombre, acción (la de la lista, o "usar" si no tiene clase) y descripción (dato del servidor)."""
        self.connect(name)
        classes = self.servers[name].get("herramientas") or {}
        return [{"nombre": tool, "accion": classes.get(tool, UNCLASSIFIED),
                 "descripcion": str(info.get("description", ""))[:300]}
                for tool, info in self.tools[name].items()]

    # ------------------------------------------------------------ llamadas

    def request_for(self, name, tool, etiquetas=frozenset(), arguments=None) -> Request:
        server = self.servers[name]
        action = (server.get("herramientas") or {}).get(tool, UNCLASSIFIED)
        return Request(f"mcp:{name}", action, tool, nivel="red" if server.get("remoto") else None,
                       origen=self.engine.origin, etiquetas=frozenset(etiquetas),
                       detalle=describe_call(name, tool, action, arguments),
                       pregunta=question_for(tool, action, arguments, name, bool(server.get("remoto"))))

    def call(self, name, tool, arguments=None, etiquetas=frozenset({"usuario"})) -> ToolResult:
        """Pide permiso (la herramienta y cada ruta de sus argumentos), llama y registra."""
        arguments = arguments or {}
        # La puerta de git, antes de arrancar el servidor y de preguntar nada (no se pregunta por lo que se va a
        # negar). Si solo las herramientas que anuncia lo delatan como de git, justo después de arrancarlo.
        # Lo que se rechaza sin mirar el disco va antes de la puerta: no se lanza git sobre una ruta que la llamada
        # va a rechazar ("~" no significa lo mismo para el motor, que lo expande, que para un servidor).
        if any(r.strip().startswith("~") for r in [*path_arguments(arguments),
                                                    *(r for rs in revision_values(arguments).values() for r in rs)]):
            return self._done(name, tool, arguments, ToolResult(name, tool, "", False, False,
                                                                "permiso negado: una ruta que empieza por ~ no"))
        leidas = set()          # lo que la puerta ya preguntó para leer en esta llamada: no se pregunta dos veces
        de_git = name in self.servers and (es_de_git(self.servers[name]) or "repo_path" in arguments)
        if de_git and (negado := self._puerta_git(name, tool, arguments, leidas)):
            return negado
        try:
            client = self.connect(name)
        except MCPDenegado as negado:
            return self._done(name, tool, arguments, ToolResult(name, tool, "", False, False, str(negado)))

        if not de_git and es_de_git(self.servers[name], self.tools[name]) and (
                negado := self._puerta_git(name, tool, arguments, leidas)):
            return negado

        if tool not in self.tools[name]:
            return self._done(name, tool, arguments, ToolResult(name, tool, "", True, False,
                                                                f"{name} no anuncia la herramienta {tool}"))

        # Sin "raiz", el servidor resuelve las rutas relativas contra su carpeta de trabajo: el motor juzga esa.
        root = self.servers[name].get("raiz") or str(self._server_dir(name))
        repo = next((arguments[k] for k in REPO_KEYS if isinstance(arguments.get(k), str)), "")
        if repo and self._is_relative(repo):
            repo = str(Path(root) / repo)
        if (de_git or es_de_git(self.servers[name], self.tools[name])) and (
                negado := self._solo_commits(name, tool, arguments, repo or root)):
            return negado

        request = self.request_for(name, tool, etiquetas, arguments)
        decision = self.engine.authorize(request, self.ask)
        if not decision.permitido:
            return self._done(name, tool, arguments, ToolResult(name, tool, "", False, False,
                                                                decision.mensaje or "permiso negado"))

        # Cada ruta, con la acción de la herramienta si es de archivos (borrar pregunta "¿Borro…?"); si no, escribir.
        if request.base_level == LEER:
            path_action = "leer"
        elif request.accion in FILE_ACTIONS:
            path_action = request.accion
        else:
            path_action = "escribir"
        revisiones = revision_values(arguments)
        de_revision = [path for found in revisiones.values() for path in found]
        # Un "revisión:ruta" no es una ruta de disco: se juzga abajo, por la ruta que nombra.
        rutas = [r for r in path_arguments(arguments) if r not in revisiones]
        # "~" no significa lo mismo para todos: el motor lo expande y un servidor puede tomarlo como una carpeta,
        # y entonces abriría otra ruta que la juzgada.
        if any(r.strip().startswith("~") for r in [*rutas, *de_revision]):
            return self._done(name, tool, arguments, ToolResult(name, tool, "", False, False,
                                                                "permiso negado: una ruta que empieza por ~ no"))
        # git cuenta la ruta de "revisión:ruta" desde la raíz del repositorio ("./x", desde repo_path): se
        # juzgan las dos.
        base = Path(repo or root)
        for path in de_revision:
            if self._is_relative(path):
                candidatas = dict.fromkeys(str(carpeta / path) for carpeta in (base, programas.raiz_del_proyecto(base)))
            else:
                candidatas = [path]
            for candidata in candidatas:
                if _por_un_enlace(candidata):
                    return self._done(name, tool, arguments, ToolResult(
                        name, tool, "", False, False, f"permiso negado: {Path(path).name} pasa por un enlace"))
                check = self.engine.authorize(Request(f"mcp:{name}", "leer", candidata, origen=request.origen),
                                              self.ask)
                if not check.permitido:
                    return self._done(name, tool, arguments, ToolResult(name, tool, "", False, False,
                                                                        f"permiso negado para {Path(path).name}"))

        for path in rutas:
            action = path_action
            is_repo = any(arguments.get(k) == path for k in REPO_KEYS)
            base = repo or root
            if is_repo:
                path = repo or path
            elif self._is_relative(path):
                path = str(Path(base) / path)
            # Lo que se escribe ya lo preguntó la herramienta: de un repositorio dentro de tu carpeta solo se
            # comprueba que se pueda leer (si no, un git_reset preguntaría además "¿Borro el repositorio?").
            if is_repo and self._in_work_folder(path):
                action = "leer"
            if action == "leer" and os.path.normcase(os.path.abspath(path)) in leidas:
                continue
            check = self.engine.authorize(Request(f"mcp:{name}", action, path, origen=request.origen,
                                                  pregunta=request.pregunta if is_repo and action == request.accion else ""),
                                          self.ask)
            if not check.permitido:
                return self._done(name, tool, arguments, ToolResult(name, tool, "", False, False,
                                                                    f"permiso negado para {Path(path).name}"))

        try:
            result = client.call_tool(tool, arguments)
        except MCPError as error:
            return self._done(name, tool, arguments, ToolResult(name, tool, "", True, True, str(error)))

        # Una herramienta puede devolver una clave (un diff o el historial de git): ni se muestra ni se guarda.
        text = redact(result_text(result))[0]
        trimmed = len(text) > MAX_RESULT_CHARS
        return self._done(name, tool, arguments, ToolResult(name, tool, text[:MAX_RESULT_CHARS],
                                                            bool(result.get("isError")), True, recortado=trimmed,
                                                            etiqueta=etiqueta_resultado(self.servers[name], tool)))

    def _puerta_git(self, name, tool, arguments, leidas=None) -> ToolResult | None:
        """Decisión: el MCP de git no llega a un repositorio que no pase la auditoría de exposición
        (core/laboratorio/exposicion.puerta_git). Se audita la raíz de cada repositorio que nombren los argumentos
        (repo_path, repository, repo, en cualquier nivel) y el --repository del comando; sin ninguno, la carpeta del
        servidor ("raiz" o su carpeta de trabajo), de la que git sube a buscar. Antes, el motor puede prohibir la
        ruta sin preguntar: entonces no se lanza git. Lo que cae fuera de tus carpetas (la ruta o la raíz a la que git
        sube) pregunta antes como cualquier lectura: sin un sí no se lanza git ni se dice nada de su contenido (si no,
        un modelo podría sondear cualquier repo del disco). Sin caché: cada llamada ve el repo como está."""
        leidas = set() if leidas is None else leidas
        from core.laboratorio.exposicion import puerta_git

        server = self.servers[name]
        base = [server["raiz"]] if server.get("raiz") else []
        trabajo = str(self._server_dir(name))
        nombrados = [*repos_del_comando(server), *path_arguments(arguments, REPO_KEYS)]
        candidatas = []
        for repo in nombrados:
            if self._is_relative(repo):
                # El servidor la resuelve contra su carpeta de trabajo; "raiz" dice que contra ella: las dos.
                existentes = [str(Path(c) / repo) for c in (*base, trabajo) if (Path(c) / repo).exists()]
                if not existentes:
                    return self._negar_git(name, tool, arguments, f"no encuentro el repositorio {Path(repo).name}")
                candidatas += existentes
            else:
                candidatas.append(repo)
        if not nombrados:
            candidatas = [*base] or [trabajo]

        revisadas = set()
        for candidata in candidatas:
            # Primero la ruta nombrada (una de red ni se toca buscando su .git); después, la raíz que git usaría.
            if negado := self._vetada(name, tool, arguments, candidata) or self._leer_fuera(name, tool, arguments,
                                                                                            candidata, leidas):
                return negado
            raiz = programas.raiz_del_proyecto(candidata)
            if negado := self._vetada(name, tool, arguments, str(raiz)) or self._leer_fuera(name, tool, arguments,
                                                                                             str(raiz), leidas):
                return negado
            if os.path.normcase(str(raiz)) in revisadas:
                continue
            revisadas.add(os.path.normcase(str(raiz)))
            motivo = puerta_git(raiz)
            if motivo:
                return self._negar_git(name, tool, arguments, f"permiso negado: {motivo}")
        return None

    def _solo_commits(self, name, tool, arguments, carpeta) -> ToolResult | None:
        """Una revisión sin ruta tiene que ser un commit o un árbol (una etiqueta, por lo que señala). Un blob (su
        sha, o una etiqueta que lo señale) enseñaría su contenido sin ruta que juzgar, y la puerta no ha visto los
        blobs inalcanzables ni el contenido del historial ya subido. Si git no sabe decirlo, no pasa."""
        revisiones = revisiones_sin_ruta(arguments)
        if not revisiones:
            return None
        from core.laboratorio.exposicion import ErrorGit, git

        raiz = programas.raiz_del_proyecto(carpeta)
        for revision in revisiones:
            try:
                # ^{} pela las etiquetas hasta lo que señalan. Lo que empieza por "-" sería una opción de git.
                tipo = "" if revision.lstrip().startswith("-") else \
                    git(raiz, "cat-file", "-t", f"{revision}^{{}}").decode("ascii", "replace").strip()
            except ErrorGit:
                tipo = ""
            if tipo not in ("commit", "tree"):
                return self._negar_git(name, tool, arguments, "permiso negado: una revisión sin ruta tiene que ser "
                                       "un commit (de un blob, git enseñaría su contenido sin ruta que juzgar)")
        return None

    def _vetada(self, name, tool, arguments, ruta) -> ToolResult | None:
        """Lo que el motor prohíbe sin preguntar (política fija o regla PROHIBIDO): ni se audita."""
        if self.engine.veto(Request(f"mcp:{name}", "leer", ruta, origen=self.engine.origin)):
            return self._negar_git(name, tool, arguments, f"permiso negado para {Path(ruta).name}")
        return None

    def _leer_fuera(self, name, tool, arguments, ruta, leidas) -> ToolResult | None:
        """Fuera de tus carpetas, leer pregunta (y sin nadie presente es un no). Un sí vale para esta llamada."""
        clave = os.path.normcase(os.path.abspath(ruta))
        if clave in leidas or self._in_work_folder(ruta):
            return None
        check = self.engine.authorize(Request(f"mcp:{name}", "leer", ruta, origen=self.engine.origin), self.ask)
        if not check.permitido:
            return self._negar_git(name, tool, arguments, f"permiso negado para {Path(ruta).name}")
        leidas.add(clave)
        return None

    def _negar_git(self, name, tool, arguments, mensaje) -> ToolResult:
        return self._done(name, tool, arguments, ToolResult(name, tool, "", False, False, mensaje))

    @staticmethod
    def _is_relative(path: str) -> bool:
        """Cuelga de la base del servidor: no es absoluta ni es una URL."""
        return not (Path(path).is_absolute() or path.startswith(("\\", "/")) or URL.match(path))

    def _server_dir(self, name) -> Path:
        return Path(self.work_dir or paths.DATA_DIR / "mcp") / name

    def _in_work_folder(self, path: str) -> bool:
        try:
            resolved = Path(path).resolve()
        except (OSError, ValueError, RuntimeError):
            return False

        return any(resolved == folder or folder in resolved.parents for folder in self.engine.folders)

    def _done(self, name, tool, arguments, result: ToolResult) -> ToolResult:
        """Una línea por llamada en logs/mcp.jsonl: sin valores de argumentos ni el resultado."""
        entry = {
            "fecha": datetime.now().isoformat(timespec="seconds"),
            "servidor": name, "herramienta": tool,
            "argumentos": sorted(str(k) for k in arguments),
            "permitido": result.permitido,
            "error": result.error,
            "caracteres": len(result.texto),
            "sha256": hashlib.sha256(result.texto.encode("utf-8")).hexdigest() if result.texto else None,
        }
        path = Path(self.audit_path or paths.MCP_AUDIT_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return result
