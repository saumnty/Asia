"""Delegar a OpenCode o Claude Code (2.0, docs/DISENO_PERMISOS.md sección 7).

Diseño e interfaz, sin conectar a Brain y detrás del flag `asia_2_0`. Asia fija las reglas antes
(permiso del motor, repo limpio, rama propia en un worktree, configuración del delegado con la red
y lo protegido negados, entorno mínimo) y audita después (diff contra la base). La fusión nunca es
automática: solo se propone. El ejecutor es inyectable; en las pruebas es uno falso.
"""
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core import delegar_hook, paths, programas
from core.atomic_write import write_json_atomic
from core.permissions import Request
from core.permissions.engine import GUARD, PROTECTED_READ, PROTECTED_WRITE, SECRET_NAMES
from core.provenance import PROYECTO
from core.secrets_filter import redact
from tools.sandbox import minimal_env

FLAG = "asia_2_0"
DELEGADOS = ("opencode", "claude-code")
CONFIDENCIAL = "confidencial"
RAMAS_PROHIBIDAS = ("main", "master")
TOPE_SALIDA = 20000
# -I: sin él, `python -m py_compile` importa un py_compile.py (o enum.py, traceback.py…) que el delegado
# escriba en la carpeta, y eso es ejecutar código suyo. El hook niega python -m sin -I.
COMANDOS_PERMITIDOS = (
    ".venv/Scripts/python.exe -I -m ruff check",
    ".venv/Scripts/python.exe -I -m py_compile",
)
# B1.2: pytest ejecuta el código que el delegado acaba de escribir y el delegado no puede preguntarle al
# usuario por Asia (su "ask" no llega aquí; con dontAsk se niega igual): queda NEGADO en su configuración y
# en el hook. Las pruebas de lo delegado las corre el usuario, o Asia preguntando antes cada vez.
COMANDOS_PRUEBAS = (
    ".venv/Scripts/python.exe -m pytest", ".venv/Scripts/python.exe -I -m pytest", "python -m pytest",
    "python -I -m pytest", "python3 -m pytest", "py -m pytest", "pytest", "py.test",
)
# Lo que el delegado no debe tocar ni leer (además de SECRET_NAMES y PROTECTED_WRITE del motor).
PROTEGIDOS_EXTRA = ("memory/*.json", ".git/*", ".git")
# Lista cerrada de lo que cuenta como modelo local: proveedor Ollama (en localhost) y nunca sus modelos de nube.
PROVEEDORES_LOCALES = ("ollama",)
SUFIJOS_NUBE = (":cloud", "-cloud")
AVISO_SESION = ("Usa la sesión propia del delegado, en una carpeta solo suya; tu sesión de Claude Code no se lee ni "
                "se copia. Mientras corre, sus herramientas están en la misma máquina que esa sesión.")
CONFIG_SESION = ".claude"                       # CLAUDE_CONFIG_DIR, dentro de su HOME
CREDENCIALES = ".credentials.json"
ESTADO_CLAUDE = ".claude.json"
# Lo único que se conserva de una delegación a otra: así no deja instrucciones, hooks ni servidores para la siguiente.
CONSERVAR = (CREDENCIALES, ESTADO_CLAUDE)
# De su .claude.json se quita lo que haría ejecutar o permitir algo en la delegación siguiente.
CLAVES_FUERA = ("mcpServers", "projects")
PROYECTOS = "projects"                          # CLAUDE_CONFIG_DIR/projects/<carpeta>/<id>.jsonl: las transcripciones (modo código)
ID_SESION = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
MIN_SECRETO = 20              # los tokens de la sesión son largos; con menos habría falsos positivos
TROZO_SECRETO = 32            # con este principio ya se da por filtrado (el hook recorta los comandos)
MODELO_VALIDO = re.compile(r"^[A-Za-z0-9][\w.:/-]*$")
OLLAMA_URL = "http://localhost:11434/v1"


def modelo_es_local(modelo: str) -> bool:
    """True solo con «proveedor/modelo» de la lista cerrada. Vacío o desconocido = no es local."""
    proveedor, _, nombre = (modelo or "").strip().lower().partition("/")
    return proveedor in PROVEEDORES_LOCALES and bool(nombre) and not nombre.endswith(SUFIJOS_NUBE)


def habilitada(settings) -> bool:
    getter = getattr(settings, "get", None)
    return bool(getter(FLAG, False)) if getter else False


class TiempoAgotado(Exception):
    """El delegado pasó del tope de tiempo (la lanza el ejecutor)."""


class DelegacionError(Exception):
    """No se puede preparar o lanzar la delegación (el mensaje es para el usuario)."""


@dataclass(frozen=True)
class Encargo:
    proyecto: Path
    tarea: str
    delegado: str = "opencode"            # "opencode" | "claude-code"
    modelo: str = ""                      # p. ej. "qwen2.5-coder:7b" (local) o "claude-sonnet-5-5"
    modelo_local: bool = True             # solo puede volver el encargo MAS externo; la localidad se deriva de `modelo`
    tope_s: int = 1800
    etiquetas: frozenset = field(default_factory=frozenset)   # "confidencial" si el proyecto lo es
    # Solo para ESTA delegación (7.4): comandos que el usuario aceptó tras ver lo negado, p. ej. ("pip install numpy",).
    permitir_extra: tuple = ()

    def __post_init__(self):
        if self.delegado not in DELEGADOS:
            raise ValueError(f"delegado desconocido: {self.delegado}")
        if self.modelo and not MODELO_VALIDO.match(self.modelo):
            raise ValueError(f"modelo no válido: {self.modelo!r}")
        object.__setattr__(self, "proyecto", Path(self.proyecto))
        object.__setattr__(self, "etiquetas", frozenset(e.strip().lower() for e in self.etiquetas))

    @property
    def externo(self) -> bool:
        return self.delegado == "claude-code" or not self.modelo_local or not modelo_es_local(self.modelo)

    @property
    def nombre(self) -> str:
        return self.proyecto.name

    def objetivo(self) -> str:
        """Lo que ve el motor: los dos locales conocidos, o el nombre del externo (eso es red)."""
        if not self.externo:
            return "opencode:ollama"
        return "claude-code" if self.delegado == "claude-code" else f"opencode:{self.modelo or 'nube'}"


# ---------------------------------------------------------------- el programa del delegado

AJUSTE_RUTAS = {"claude-code": "claude_code_ruta", "opencode": "opencode_ruta"}
EXTENSION = re.compile(r"^anthropic\.claude-code-(\d+(?:\.\d+)*)")


def _de_la_extension(carpeta=None):
    """El claude.exe de la extensión de VS Code más nueva (por número de versión, no por texto), o None."""
    carpeta = Path(carpeta or paths.VSCODE_EXTENSIONS_DIR)
    nombre = "claude.exe" if os.name == "nt" else "claude"
    halladas = []

    for extension in carpeta.glob("anthropic.claude-code-*"):
        version = EXTENSION.match(extension.name)
        binario = extension / "resources" / "native-binary" / nombre

        if version and binario.is_file():
            halladas.append((tuple(int(n) for n in version[1].split(".")), binario))

    return max(halladas)[1] if halladas else None


def ejecutable_de(delegado: str, settings=None, proyecto=None, extensiones=None) -> str:
    """La ruta absoluta del delegado: la de tus ajustes (delegar.claude_code_ruta u opencode_ruta) o, para
    Claude Code, el de la extensión. Nunca por el PATH (el del delegado es mínimo y un nombre suelto podría
    resolverse a otro programa) y nunca uno que esté dentro del proyecto que se delega."""
    getter = getattr(settings, "get", None)
    ajustes = (getter("delegar", None) if getter else None) or {}
    clave = AJUSTE_RUTAS[delegado]
    configurada = str(ajustes.get(clave) or "").strip() if isinstance(ajustes, dict) else ""

    if configurada:
        ruta = Path(configurada)

        if not ruta.is_absolute() or not ruta.is_file():
            raise DelegacionError(f"delegar.{clave} tiene que ser la ruta absoluta de un archivo que exista")
    else:
        ruta = _de_la_extension(extensiones) if delegado == "claude-code" else None

        if ruta is None:
            raise DelegacionError(f"no encuentro {delegado}: pon su ruta absoluta en delegar.{clave} de tus ajustes")

    ruta = ruta.resolve()

    # Un .cmd o .bat (el atajo de npm) lo ejecuta cmd.exe, que interpreta & y %VAR% de la tarea: correría
    # órdenes en tu máquina, fuera del delegado y sin su hook.
    if os.name == "nt" and ruta.suffix.lower() != ".exe":
        raise DelegacionError(f"el delegado tiene que ser un .exe, no «{ruta.name}»: pon la ruta del programa en sí")

    if proyecto is not None and ruta.is_relative_to(Path(proyecto).resolve()):
        raise DelegacionError("el programa del delegado no puede estar dentro del proyecto que delegas")

    return str(ruta)


# ---------------------------------------------------------------- permiso previo

def autorizar(encargo: Encargo, engine, ask=None):
    """(permitido, motivo). Un externo es nivel red: el motor pregunta, niega en modo local y,
    con la etiqueta confidencial, ni se le pregunta. Un local es ejecutar dentro del proyecto."""
    if encargo.externo and CONFIDENCIAL in encargo.etiquetas:
        return False, "el proyecto es confidencial: no se delega a un externo"

    etiquetas = {PROYECTO} | set(encargo.etiquetas)
    detalle = f"Delegar a {encargo.delegado} en «{encargo.nombre}»: {encargo.tarea[:200]}"
    if encargo.delegado == "claude-code":
        detalle += f". {AVISO_SESION}"
    resultado = engine.authorize(
        Request("delegado", "delegar", encargo.objetivo(), origen="asia", etiquetas=frozenset(etiquetas),
                detalle=detalle), ask)
    return bool(resultado.permitido), resultado.mensaje or ""


# ---------------------------------------------------------------- git

def _git_env(carpeta: Path, repo: Path | None = None) -> dict:
    """Entorno mínimo (sin claves) con git en el PATH; sin variables GIT_* heredadas. La carpeta de git que
    se añade nunca está dentro de repo."""
    env = minimal_env(carpeta)
    programa = programas.git(evitar=repo)
    if programa:
        env["PATH"] = os.pathsep.join([env.get("PATH", ""), str(Path(programa).parent)])
    env["GIT_TERMINAL_PROMPT"] = "0"
    # Si tu git del sistema tiene git-lfs, al sacar archivos leería el .lfsconfig del repo y contactaría su servidor.
    env["GIT_LFS_SKIP_SMUDGE"] = "1"
    return env


def git(repo: Path, *args, check=True) -> str:
    """git sin shell, sin hooks, fsmonitor, comprobación de firmas ni terminal interactiva. Lo demás que su
    configuración podría ejecutar (filtros…) lo mira estado_limpio antes de delegar."""
    programa = programas.git(evitar=repo)
    if not programa:
        raise DelegacionError("no encuentro git en el PATH")
    comando = [programa, "-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false",
               "-c", "diff.external=", "-c", "log.showSignature=false", "-c", "submodule.recurse=false",
               "-C", str(repo), *args]
    # Un HOME nuevo cada vez: con %TEMP% como HOME, git leía el .gitconfig que cualquiera dejara ahí.
    with tempfile.TemporaryDirectory(prefix="asia_git_") as temporal:
        proceso = subprocess.run(comando, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                 env=_git_env(Path(temporal), repo), timeout=120)
    if check and proceso.returncode != 0:
        raise DelegacionError(f"git {args[0]} falló: {(proceso.stderr or proceso.stdout).strip()[:300]}")
    return proceso.stdout


def _refs(repo: Path, patron: str) -> dict:
    salida = git(repo, "for-each-ref", "--format=%(refname) %(objectname)", *([patron] if patron else []))
    return dict(linea.split(" ", 1) for linea in salida.splitlines() if linea)


def _remotos(repo: Path) -> dict:
    salida = git(repo, "config", "--get-regexp", r"^remote\..*\.url$", check=False)
    return dict(linea.split(" ", 1) for linea in salida.splitlines() if linea)


# Claves con las que la configuración de un repo hace que git ejecute un programa y que no se pueden anular
# una por una con -c (su nombre es libre). include trae otras que no se ven aquí (includeIf puede activarse
# solo en la rama del delegado).
CONFIG_QUE_EJECUTA = re.compile(
    r"(?i)^(filter\..+\.(clean|smudge|process)|diff\..+\.(command|textconv)|merge\..+\.driver|"
    r"core\.(sshcommand|alternaterefscommand|gitproxy|askpass)|gpg\.(.+\.)?(program|defaultkeycommand)|"
    r"credential\.(.+\.)?helper|include(if)?\..+)$")


def config_que_ejecuta(repo: Path) -> list:
    """Las claves de la configuración del repo (la suya, no la de tu sistema) que ejecutan programas. Leerla
    no ejecuta nada."""
    campos = git(repo, "config", "--list", "--show-scope", "--no-includes", "--name-only", "-z").split("\0")
    return sorted({clave for ambito, clave in zip(campos[::2], campos[1::2])
                   if ambito in ("local", "worktree") and CONFIG_QUE_EJECUTA.match(clave)})


def estado_limpio(repo: Path):
    """(limpio, mensaje). Cambios sin commit (incluidos archivos nuevos) no se delegan."""
    if not (Path(repo) / ".git").exists():
        return False, f"«{Path(repo).name}» no es un repositorio git"
    peligrosas = config_que_ejecuta(repo)     # antes del status: es él quien correría un filtro
    if peligrosas:
        return False, (f"no delego «{Path(repo).name}»: su configuración de git ejecuta programas o incluye "
                       f"otros archivos ({', '.join(peligrosas[:5])})")
    # Un submódulo tiene su propia configuración (.git/modules), con sus filtros, y status entraría en él. Leer el
    # índice no los ejecuta.
    if any(fila.startswith("160000 ") for fila in git(repo, "ls-files", "-s", "-z").split("\0")):
        return False, f"no delego «{Path(repo).name}»: tiene submódulos, y su configuración de git podría ejecutar programas"
    cambios = git(repo, "status", "--porcelain", "--untracked-files=all", "--ignore-submodules=all").splitlines()
    if cambios:
        return False, f"hay {len(cambios)} cambios sin commit en «{Path(repo).name}»: haz commit o guárdalos antes de delegar"
    return True, ""


def sucios(repo: Path) -> set:
    """Las rutas con cambios sin commit (también archivos nuevos) del proyecto, con barras «/»."""
    crudo = git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignore-submodules=all", "--no-renames")
    return {campo[3:] for campo in crudo.split("\0") if len(campo) > 3}


def _sha_archivo(ruta: Path):
    try:
        return hashlib.sha256(ruta.read_bytes()).hexdigest()
    except OSError:
        return None


def _sha_carpeta(carpeta: Path) -> dict:
    if not carpeta.is_dir():
        return {}
    return {p.relative_to(carpeta).as_posix(): _sha_archivo(p) for p in sorted(carpeta.rglob("*")) if p.is_file()}


def _stat(ruta: Path):
    try:
        info = ruta.stat()
        return (info.st_size, info.st_mtime_ns)
    except OSError:
        return None


def _instantanea(repo: Path) -> dict:
    """Lo que el delegado podría tocar sin que salga en el diff: configuración y hooks de git, HEAD,
    todas las refs (etiquetas, notas, stash...), y los archivos ignorados o protegidos del original."""
    repo = Path(repo)
    gitdir = repo / ".git"
    ignorados = git(repo, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory",
                    check=False).splitlines()
    protegidos = {}
    for carpeta in ("config", "memory"):
        protegidos.update({f"{carpeta}/{k}": v for k, v in _sha_carpeta(repo / carpeta).items()})
    for archivo in repo.iterdir():
        if archivo.is_file() and (archivo.name.lower().startswith(".env")
                                  or any(fnmatch.fnmatch(archivo.name.lower(), p) for p in SECRET_NAMES)):
            protegidos[archivo.name] = _sha_archivo(archivo)
    return {
        "config": _sha_archivo(gitdir / "config"),
        "hooks": _sha_carpeta(gitdir / "hooks"),
        "info": _sha_carpeta(gitdir / "info"),
        "head": (gitdir / "HEAD").read_text(encoding="utf-8", errors="replace").strip()
        if (gitdir / "HEAD").is_file() else None,
        "refs": _refs(repo, ""),
        "ignorados": {r: _stat(repo / r.rstrip("/")) for r in ignorados},
        "protegidos": protegidos,
    }


def _comparar_instantanea(antes: dict, despues: dict, rama: str) -> list:
    """Motivos de rechazo por lo que cambió fuera del diff (la rama del delegado puede moverse)."""
    if not antes:
        return []
    motivos = []
    if antes["config"] != despues["config"]:
        motivos.append("modificó .git/config del proyecto original")
    if antes["info"] != despues["info"]:
        motivos.append("modificó .git/info del proyecto original")
    if antes["hooks"] != despues["hooks"]:
        motivos.append("modificó los hooks de git del proyecto original")
    if antes["head"] != despues["head"]:
        motivos.append("cambió HEAD del proyecto original")
    propia = f"refs/heads/{rama}"
    a = {k: v for k, v in antes["refs"].items() if k != propia}
    d = {k: v for k, v in despues["refs"].items() if k != propia}
    if a != d:
        cambiadas = sorted(k for k in set(a) | set(d) if a.get(k) != d.get(k))
        motivos.append("cambió referencias de git (etiquetas, notas, stash...): " + ", ".join(cambiadas[:5]))
    for clave, texto in (("ignorados", "archivos ignorados"), ("protegidos", "archivos protegidos")):
        if antes[clave] != despues[clave]:
            nombres = sorted(k for k in set(antes[clave]) | set(despues[clave])
                             if antes[clave].get(k) != despues[clave].get(k))
            motivos.append(f"modificó {texto} del proyecto original: " + ", ".join(nombres[:5]))
    return motivos


@dataclass
class Preparacion:
    repo: Path
    worktree: Path
    contenedor: Path
    rama: str
    base_sha: str
    base_rama: str | None
    ramas: dict
    remotos: dict
    remotas: dict
    hermanos: frozenset
    instantanea: dict = field(default_factory=dict)
    excluidos: list = field(default_factory=list)    # protegidos versionados que quedaron fuera del worktree


def protegidos_versionados(repo: Path, sha: str) -> list:
    """Archivos de `sha` que el delegado no debe ver: los del hook y los de la auditoría."""
    salida = git(repo, "ls-tree", "-r", "-z", "--name-only", sha)
    return [r for r in salida.split("\0") if r and (delegar_hook.protegido(r) or _protegido(r))]


def _escapar(ruta: str) -> str:
    """Una ruta literal como patrón de gitignore (lo que usa el sparse-checkout sin cono)."""
    escapada = re.sub(r"([\\*?\[\]!#])", r"\\\1", ruta)
    return re.sub(r" $", r"\\ ", escapada)


def _patrones_sparse(excluidos: list) -> str:
    lineas, carpetas = ["/*"], set()
    for ruta in excluidos:
        primera = ruta.split("/", 1)[0]
        if "/" in ruta and primera.lower() in delegar_hook.CARPETAS:
            carpetas.add(primera)
        else:
            lineas.append("!/" + _escapar(ruta))
    lineas += [f"!/{_escapar(c)}/" for c in sorted(carpetas)]
    return "\n".join(lineas) + "\n"


def _dejar_fuera(worktree: Path, rama: str, excluidos: list):
    """Sparse-checkout sin cono SOLO para este worktree: el archivo va a su gitdir propio
    (.git/worktrees/<n>/info/sparse-checkout) y la opción va con -c, así que la configuración
    del repo del usuario no cambia. Los índices quedan con skip-worktree: ni `git add -A` ni
    `reset --hard` ni `checkout -- .` los vuelven a traer sin la opción."""
    archivo = Path(git(worktree, "rev-parse", "--git-path", "info/sparse-checkout").strip())
    if not archivo.is_absolute():
        archivo = worktree / archivo
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(_patrones_sparse(excluidos), encoding="utf-8")
    git(worktree, "-c", "core.sparseCheckout=true", "-c", "core.sparseCheckoutCone=false", "checkout", "-q", rama)


def preparar(encargo: Encargo, contenedor=None, ahora=None, prefijo="delegado") -> Preparacion:
    """Repo limpio → rama asia/<prefijo>-<fecha> (delegado; el modo código usa «codigo») en un worktree aparte; el usuario sigue en su rama."""
    repo = encargo.proyecto.resolve()
    limpio, mensaje = estado_limpio(repo)
    if not limpio:
        raise DelegacionError(mensaje)

    base_sha = git(repo, "rev-parse", "HEAD").strip()
    actual = git(repo, "symbolic-ref", "--short", "-q", "HEAD", check=False).strip() or None
    ramas = _refs(repo, "refs/heads")
    fecha = (ahora or datetime.now()).strftime("%Y%m%d-%H%M%S")
    rama, n = f"asia/{prefijo}-{fecha}", 1
    while f"refs/heads/{rama}" in ramas:
        n += 1
        rama = f"asia/{prefijo}-{fecha}-{n}"
    if rama in RAMAS_PROHIBIDAS:   # nunca ocurre por el prefijo, pero queda explícito
        raise DelegacionError("la rama del delegado no puede ser main/master")

    contenedor = Path(contenedor) if contenedor else Path(tempfile.mkdtemp(prefix="asia-delegado-"))
    contenedor.mkdir(parents=True, exist_ok=True)
    worktree = contenedor / "proyecto"
    # Decisión 16: lo protegido que está en git (un .env versionado, memory/, config/apps.json…) se deja
    # fuera del worktree; si no se puede, no se delega.
    excluidos = protegidos_versionados(repo, base_sha)
    if not excluidos:
        git(repo, "worktree", "add", "-b", rama, str(worktree), base_sha)
    else:
        git(repo, "worktree", "add", "--no-checkout", "-b", rama, str(worktree), base_sha)
        try:
            _dejar_fuera(worktree, rama, excluidos)
            quedan = [r for r in excluidos if os.path.lexists(worktree / r)]
            if quedan:
                raise DelegacionError(f"quedaron {len(quedan)} en el worktree")
        except (DelegacionError, OSError) as exc:
            git(repo, "worktree", "remove", "--force", str(worktree), check=False)
            git(repo, "branch", "-D", rama, check=False)
            shutil.rmtree(worktree, ignore_errors=True)
            raise DelegacionError(
                f"No delego: «{repo.name}» tiene {len(excluidos)} archivo(s) protegido(s) en git "
                f"({', '.join(excluidos[:5])}{'…' if len(excluidos) > 5 else ''}) y no pude dejarlos fuera "
                f"de la copia del delegado ({str(exc)[:200]}).") from exc
    (contenedor / "config").mkdir(exist_ok=True)

    return Preparacion(
        repo=repo, worktree=worktree, contenedor=contenedor, rama=rama, base_sha=base_sha, base_rama=actual,
        ramas={**ramas, f"refs/heads/{rama}": base_sha}, remotos=_remotos(repo),
        remotas=_refs(repo, "refs/remotes"), hermanos=frozenset(p.name for p in contenedor.iterdir()),
        instantanea=_instantanea(repo), excluidos=excluidos)


def aviso_excluidos(prep: Preparacion) -> str:
    if not prep.excluidos:
        return ""
    lista = ", ".join(prep.excluidos[:5]) + ("…" if len(prep.excluidos) > 5 else "")
    return (f"Aviso: dejé fuera de la copia del delegado {len(prep.excluidos)} archivo(s) protegido(s) que "
            f"están en git ({lista}); no los ve ni los puede cambiar.")


def limpiar(prep: Preparacion, borrar_rama=False):
    """Quita el worktree (la rama se queda para revisarla, salvo que se pida borrarla)."""
    git(prep.repo, "worktree", "remove", "--force", str(prep.worktree), check=False)
    if borrar_rama:
        git(prep.repo, "branch", "-D", prep.rama, check=False)
    shutil.rmtree(prep.contenedor, ignore_errors=True)


# ---------------------------------------------------------------- configuración del delegado

def _protegidos_glob() -> list:
    return [*PROTECTED_WRITE, *PROTECTED_READ, "memory/*.json", "memory/**",
            "logs/**", "data/**", *SECRET_NAMES, *(f"**/{n}" for n in SECRET_NAMES)]


def config_opencode(modelo="") -> dict:
    """opencode.json de permisos: nada fuera, sin red, bash solo la lista, editar dentro."""
    bash = {"*": "deny", **{f"{c}*": "allow" for c in COMANDOS_PERMITIDOS},
            **{f"{c}*": "deny" for c in COMANDOS_PRUEBAS}}
    edit = {"*": "allow", **{p: "deny" for p in _protegidos_glob()}}
    config = {
        "$schema": "https://opencode.ai/config.json",
        "permission": {
            "edit": edit,
            "bash": bash,
            "webfetch": "deny",
            "websearch": "deny",
            "external_directory": "deny",
            "doom_loop": "deny",
        },
    }
    if modelo:
        config["model"] = modelo
        if modelo_es_local(modelo):   # el proveedor local queda fijo a Ollama en localhost
            config["provider"] = {"ollama": {"npm": "@ai-sdk/openai-compatible", "name": "Ollama",
                                             "options": {"baseURL": OLLAMA_URL}}}
    return config


HOOK = Path(__file__).with_name("delegar_hook.py")
# Ni push, ni encadenados, ni nada que ejecute el código del delegado (pytest, intérpretes): B1.2.
NUNCA_EXTRA = re.compile(r"(?i)\bgit\b.*\bpush\b|[;&|<>`$]|py\.?test|(?:^|[\s/\\])(?:python[\d.]*w?|py|pyw|node|"
                         r"bash|sh|cmd|powershell|pwsh|make|npx)(?:\.exe)?(?:\s|$)")


def reglas_extra(comandos) -> list:
    """[sin probar] Lo que el usuario aceptó para una delegación, como reglas Bash de Claude Code. Nunca
    git push ni comandos encadenados; lo protegido sigue negado (deny gana y el hook lo vuelve a negar)."""
    return [f"Bash({' '.join(c.split())}:*)" for c in comandos if c and c.strip() and not NUNCA_EXTRA.search(c)]


def _raices_negadas(carpeta) -> list:
    """La carpeta como la puede comparar Claude Code. En Windows van las dos formas, "//C:/x" y "//c/x" (con
    la que normaliza las rutas según su documentación; sin comprobar con Claude Code real). Negar de más no
    abre nada."""
    ruta = Path(carpeta).resolve().as_posix()
    formas = ["//" + ruta.lstrip("/")]

    if ruta[1:2] == ":":
        formas.append(f"//{ruta[0].lower()}{ruta[2:]}")

    return formas


def config_claude_code(proyecto_original=None, registro_hook=None, permitir_extra=(), raiz_hook=None) -> dict:
    """Ajustes de Claude Code: modo dontAsk (lo que preguntaría se niega), herramientas permitidas
    y denegadas, sin red. Los argumentos van aparte y nunca llevan --add-dir."""
    # Con ámbito: solo dentro de la carpeta del worktree (cwd), nunca "Read" a secas.
    permitidas = ["Read(./**)", "Edit(./**)", "Write(./**)", *(f"Bash({c}:*)" for c in COMANDOS_PERMITIDOS)]
    negadas = ["WebFetch", "WebSearch", "Bash(curl:*)", "Bash(wget:*)", "Bash(pip:*)", "Bash(pip3:*)",
               "Bash(npm:*)", "Bash(git push:*)", "Bash(git remote:*)", "Bash(git fetch:*)",
               "Bash(git pull:*)", "Bash(git clone:*)", "Bash(ssh:*)", "Bash(scp:*)"]
    for patron in _protegidos_glob():
        negadas += [f"Read(./{patron})", f"Edit(./{patron})"]
    for carpeta in delegar_hook.DE_AGENTE_CARPETAS:
        negadas += [f"{h}(./{carpeta}/**)" for h in ("Edit", "Write")]
    negadas += [f"{h}(./**/{n})" for n in ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".mcp.json")
                for h in ("Edit", "Write")]
    # El proyecto original y la sesión propia del delegado (rutas absolutas, prefijo "//") quedan fuera de alcance.
    for fuera in filter(None, (proyecto_original, paths.DELEGATE_SESSION_DIR, paths.CODE_SESSION_DIR)):
        for raiz in _raices_negadas(fuera):
            negadas += [f"{herramienta}({raiz}/**)" for herramienta in ("Read", "Edit", "Write")]
    negadas += ["Edit(./.git)", "Write(./.git)", "Edit(./.git/**)", "Write(./.git/**)"]
    negadas += [f"Bash({c}:*)" for c in COMANDOS_PRUEBAS]
    permitidas += reglas_extra(permitir_extra)
    config = {"permissions": {"defaultMode": "dontAsk", "allow": permitidas, "ask": [], "deny": negadas},
              "disableAllHooks": False}
    if registro_hook:
        # Hook PreToolUse de Asia (core/delegar_hook.py): niega lo protegido y anota cada llamada.
        # SIN VERIFICAR: la forma exacta de "hooks" en los ajustes de Claude Code.
        orden = f'"{sys.executable}" -I "{HOOK}" "{registro_hook}"'
        if raiz_hook:   # raíz fija: un `cd` del delegado no mueve lo que el hook considera "dentro"
            orden += f' "{raiz_hook}"'
        config["hooks"] = {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": orden}]}]}
    return config


def _instrucciones(encargo: Encargo, rama: str) -> str:
    return (f"{encargo.tarea}\n\nReglas: trabajas solo en esta carpeta y en la rama {rama}; haz commits locales; "
            "no uses red, no hagas push, no toques .env, claves, config/ ni memory/.")


def preparar_comando(encargo: Encargo, prep: Preparacion, ejecutable: str = "") -> tuple:
    """(comando, archivos): la lista de argumentos (sin shell) y los archivos de configuración que
    Asia escribe FUERA del worktree, en el contenedor, para no ensuciar el diff. ejecutable: la ruta
    absoluta del delegado (ejecutable_de); sin ella queda el nombre, que solo vale para un ejecutor falso."""
    config_dir = prep.contenedor / "config"
    texto = _instrucciones(encargo, prep.rama)

    if encargo.delegado == "opencode":
        archivo = config_dir / "opencode.json"
        archivos = {archivo: json.dumps(config_opencode(encargo.modelo), indent=2, ensure_ascii=False)}
        comando = [ejecutable or "opencode", "run"]
        if encargo.modelo:
            comando += ["--model", encargo.modelo]
        comando += ["--", texto]
        # OPENCODE_CONFIG_CONTENT tiene la máxima precedencia: un opencode.json del proyecto no lo pisa.
        env_extra = {"OPENCODE_CONFIG": str(archivo), "OPENCODE_CONFIG_CONTENT": archivos[archivo]}
    else:
        archivo = config_dir / "claude-settings.json"
        ajustes = config_claude_code(prep.repo, config_dir / "hook.jsonl", encargo.permitir_extra, prep.worktree)
        archivos = {archivo: json.dumps(ajustes, indent=2, ensure_ascii=False)}
        comando = [ejecutable or "claude", "-p", "--permission-mode", "dontAsk", "--settings", str(archivo),
                   "--setting-sources", "user"]   # su HOME (de Asia); "local" saldría del worktree
        if encargo.modelo:
            comando += ["--model", encargo.modelo]
        comando += ["--", texto]
        env_extra = {}

    return comando, archivos, env_extra


# ---------------------------------------------------------------- la sesión de Claude Code

def secretos_de(texto: str) -> list:
    """Las cadenas largas y sin espacios de la sesión (los tokens). Solo para comprobar que no se filtran:
    nunca se imprimen ni se guardan."""
    try:
        datos = json.loads(texto)
    except ValueError:
        return [palabra for palabra in texto.split() if len(palabra) >= MIN_SECRETO]

    hallados, pila = [], [datos]
    while pila:
        valor = pila.pop()
        if isinstance(valor, dict):
            pila.extend(valor.values())
        elif isinstance(valor, list):
            pila.extend(valor)
        elif isinstance(valor, str) and len(valor) >= MIN_SECRETO and " " not in valor:
            hallados.append(valor)
    return hallados


def _es_enlace(ruta: Path) -> bool:
    """Un enlace simbólico o una unión de Windows."""
    from core.rag.exclusions import is_link

    return os.path.islink(ruta) or is_link(ruta)


def _dentro(ruta: Path, carpeta: Path) -> bool:
    ruta, carpeta = Path(os.path.normcase(ruta)), Path(os.path.normcase(carpeta))
    return ruta == carpeta or ruta.is_relative_to(carpeta)


def _es_bare(carpeta: Path) -> bool:
    """Un repositorio sin árbol de trabajo: HEAD, objects/ y refs/ sueltos."""
    return (carpeta / "HEAD").is_file() and (carpeta / "objects").is_dir() and (carpeta / "refs").is_dir()


def carpeta_de_sesion(carpeta, proyecto=None) -> Path:
    """La carpeta de la sesión propia, comprobada. Nunca la tuya (R2): ni tu carpeta personal o una que la
    contenga, ni tu ~/.claude o el CLAUDE_CONFIG_DIR que tengas, ni nada dentro de Asia o del proyecto; y
    sin enlaces que lleven a otro sitio."""
    pedida = Path(os.path.abspath(carpeta))
    real = pedida.resolve()
    config = pedida / CONFIG_SESION

    if os.path.normcase(real) != os.path.normcase(pedida) or _es_enlace(pedida) or _es_enlace(config) \
            or _es_enlace(config / CREDENCIALES) or _es_enlace(config / ESTADO_CLAUDE):
        raise DelegacionError("la carpeta de la sesión del delegado no puede ser ni contener un enlace")

    casa = Path.home().resolve()
    tuyas = [casa / ".claude", *([Path(os.environ["CLAUDE_CONFIG_DIR"]).resolve()]
                                 if os.environ.get("CLAUDE_CONFIG_DIR") else [])]

    if _dentro(casa, real) or any(_dentro(real, t) or _dentro(t, real) for t in tuyas):
        raise DelegacionError("el delegado nunca usa tu carpeta personal ni tu configuración de Claude Code")

    for otra in filter(None, (paths.PROJECT_ROOT, proyecto)):
        otra = Path(otra).resolve()
        if _dentro(real, otra) or _dentro(otra, real):
            raise DelegacionError("la sesión del delegado tiene que estar fuera de Asia y del proyecto delegado")

    for tramo in real.parents:      # no la propia: un .git que deje el delegado dentro lo borra limpiar_sesion
        if (tramo / ".git").exists() or _es_bare(tramo):
            raise DelegacionError(f"la carpeta de la sesión del delegado queda dentro de un repositorio git ({tramo}): "
                                  "Claude Code te pediría confiar en todo ese repositorio. Elimina ese .git o usa "
                                  "otra carpeta")

    for nombre in CONSERVAR:
        try:
            enlaces = (real / CONFIG_SESION / nombre).stat().st_nlink
        except OSError:
            continue
        if enlaces > 1:
            raise DelegacionError(f"{nombre} del delegado está enlazado con otro archivo: bórralo y vuelve a "
                                  "iniciar sesión")

    return real


ESPERA_OCUPADO = 5.0      # s que se reintenta un archivo que otro proceso tiene abierto (WinError 32)


def _ocupado(error: OSError) -> bool:
    return getattr(error, "winerror", None) in (32, 33)      # en uso por otro proceso; el 5 (acceso denegado) no se reintenta


def _quitar_una_vez(ruta: Path):
    if _es_enlace(ruta):
        try:
            os.rmdir(ruta)
        except OSError:
            os.unlink(ruta)
    elif ruta.is_dir():
        shutil.rmtree(ruta)             # tampoco entra en las uniones que haya debajo
    else:
        ruta.unlink()


def _quitar(ruta: Path, espera: float | None = None, dormir=time.sleep):
    """Borra sin seguir enlaces ni uniones: de ellos solo se quita el enlace. Si otro proceso tiene un archivo
    abierto (Windows), reintenta unos segundos; si no puede, DelegacionError sin traceback."""
    limite = time.monotonic() + (ESPERA_OCUPADO if espera is None else espera)

    while True:
        try:
            return _quitar_una_vez(ruta)
        except FileNotFoundError:
            return
        except OSError as error:
            if not _ocupado(error):
                raise
            if time.monotonic() >= limite:
                raise DelegacionError(f"no pude limpiar la carpeta del delegado: {ruta.name} sigue ocupado por "
                                      "otro programa (¿una sesión de Claude Code abierta?). Ciérralo y vuelve a "
                                      "intentarlo") from None
            dormir(0.25)


def _podar_transcripciones(proyectos: Path, sesion: str):
    """De projects/<carpeta>/ deja solo la transcripción de `sesion` (<id>.jsonl y la carpeta <id>); lo demás se borra."""
    for carpeta in proyectos.iterdir():
        if _es_enlace(carpeta) or not carpeta.is_dir():
            _quitar(carpeta)
            continue

        for ruta in carpeta.iterdir():
            if _es_enlace(ruta) or ruta.name not in (f"{sesion}.jsonl", sesion):
                _quitar(ruta)

        if not any(carpeta.iterdir()):
            _quitar(carpeta)


def limpiar_sesion(home: Path, conservar_sesion: str | None = None):
    """Deja en la sesión propia solo su inicio de sesión: fuera todo lo demás que una delegación pudo dejar
    (ajustes, CLAUDE.md, hooks, agentes, historial) y, de .claude.json, los servidores y los proyectos.
    home tiene que venir de carpeta_de_sesion. Con `conservar_sesion` (un uuid; solo el modo código) se queda además la
    transcripción de ESA sesión —y solo esa— para poder retomarla con --resume."""
    config = home / CONFIG_SESION

    if conservar_sesion is not None and not ID_SESION.match(str(conservar_sesion)):
        raise DelegacionError("el id de la sesión de código no es un uuid: no limpio nada")

    # Justo antes de borrar: entre aquella comprobación y esta pudo esperarse tu respuesta, y recorrer un enlace
    # borraría lo que haya al otro lado (p. ej. tu carpeta de Claude Code).
    if _es_enlace(home) or _es_enlace(config) \
            or os.path.normcase(home.resolve()) != os.path.normcase(os.path.abspath(home)):
        raise DelegacionError("la carpeta de la sesión del delegado es o pasa por un enlace: no borro nada")

    for carpeta, conserva in ((home, (CONFIG_SESION,)), (config, CONSERVAR)):
        if not carpeta.is_dir():
            continue
        for ruta in carpeta.iterdir():
            if conservar_sesion and carpeta == config and ruta.name == PROYECTOS and ruta.is_dir() and not _es_enlace(ruta):
                _podar_transcripciones(ruta, conservar_sesion)
            elif ruta.name not in conserva or (carpeta == config and (ruta.is_dir() or _es_enlace(ruta))):
                try:
                    _quitar(ruta)
                except DelegacionError:
                    if carpeta != home:             # lo de .claude (historial, ajustes) sí tiene que quedar limpio
                        raise
                    # Lo suelto en la casa (p. ej. su tmp, que usó el inicio de sesión) no lo usa ninguna llamada: los temporales
                    # de la llamada van en el contenedor. Si otro programa lo tiene abierto, se deja y no bloquea nada.

    estado = config / ESTADO_CLAUDE

    if estado.is_file():
        try:
            datos = json.loads(estado.read_text(encoding="utf-8"))
        except ValueError:
            datos = None
        if not isinstance(datos, dict):
            estado.unlink()
        elif any(clave in datos for clave in CLAVES_FUERA):
            # Atómico (archivo nuevo y os.replace): nunca se escribe dentro del que había.
            write_json_atomic(estado, {k: v for k, v in datos.items() if k not in CLAVES_FUERA})


def _secretos_en(archivo: Path) -> list:
    try:
        return secretos_de(archivo.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return []


def falta_sesion() -> str:
    return ("el delegado todavía no tiene su sesión propia: inicia sesión una vez con "
            "test\\manual\\check_delegar.py --iniciar-sesion. No uso tu sesión ni tu carpeta.")


class Secretos(list):
    """Los secretos de la sesión; aviso lleva lo que no se pudo limpiar al salir."""
    aviso = ""


@contextmanager
def sesion_propia(home, conservar_sesion=None):
    """Da los secretos de la sesión propia (antes y después, por si la renueva), solo para comprobar que no se
    filtran, y la deja limpia al entrar y al salir. No copia ni borra su inicio de sesión. Sin home, nada."""
    if home is None:
        yield Secretos()
        return

    credenciales = home / CONFIG_SESION / CREDENCIALES
    carpeta_de_sesion(home)             # otra vez: se comprobó antes de preguntarte
    limpiar_sesion(home, conservar_sesion)

    if not credenciales.is_file():
        raise DelegacionError(falta_sesion())

    secretos = Secretos(_secretos_en(credenciales))

    try:
        yield secretos
    finally:
        # Comprobado otra vez: el delegado pudo cambiar su carpeta por un enlace mientras corría.
        carpeta_de_sesion(home)
        secretos.extend(s for s in _secretos_en(credenciales) if s not in secretos)
        try:
            limpiar_sesion(home, conservar_sesion)
        except DelegacionError as error:
            # Un archivo ocupado al salir no tira la delegación (ni su rama): se avisa y la próxima limpia al entrar.
            secretos.aviso = str(error)


TOPE_POR_DEFECTO = 1800
OLVIDADA_TRAS = TOPE_POR_DEFECTO + 300      # más que lo que puede durar una delegación en marcha


CANDADO_VIEJO = 35 * 60      # s: un candado así de viejo es de una delegación que se cortó


@contextmanager
def candado_de_sesion(sesion, ahora=None):
    """Una sola delegación a la vez sobre la carpeta de sesión del delegado: un archivo junto a ella, creado en
    exclusiva. Sin sesión (otro delegado) no hace nada. Lanza DelegacionError si hay otra en marcha."""
    if sesion is None:
        yield
        return

    candado = Path(sesion).parent / (Path(sesion).name + ".candado")

    try:
        if (time.time() if ahora is None else ahora) - candado.stat().st_mtime > CANDADO_VIEJO:
            candado.unlink()
    except OSError:
        pass

    try:
        os.close(os.open(candado, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        raise DelegacionError(f"ya hay una delegación en marcha ({candado.name}); espera a que termine") from None
    except OSError as error:
        raise DelegacionError(f"no pude reservar la sesión del delegado ({type(error).__name__})") from None

    try:
        yield
    finally:
        candado.unlink(missing_ok=True)


def borrar_sesiones_olvidadas(mas_viejas_que: float = OLVIDADA_TRAS, temporal=None, ahora=None) -> int:
    """Copias de tu sesión que la versión anterior (antes de R1) pudo dejar en %TEMP%: se borran."""
    limite = (time.time() if ahora is None else ahora) - mas_viejas_que
    borradas = 0

    base = Path(temporal or tempfile.gettempdir()).resolve()

    for copia in base.glob("asia-delegado-*/home/.claude/.credentials.json"):
        tramos = [copia, *list(copia.parents)[:len(copia.relative_to(base).parts) - 1]]

        # Una unión en cualquier tramo llevaría a otra carpeta, por ejemplo a tu sesión de verdad.
        if any(_es_enlace(tramo) for tramo in tramos):
            continue
        try:
            if copia.stat().st_mtime < limite:
                copia.unlink()
                borradas += 1
        except OSError:
            continue

    return borradas


def contiene_secreto(secretos: list, *textos) -> bool:
    """El token entero o su principio."""
    return any(secreto[:TROZO_SECRETO] in (texto or "") for secreto in secretos for texto in textos)


def _commits_con_contenido(prep: Preparacion) -> str:
    """El texto de todo lo que la rama del delegado añadió: parches y mensajes."""
    return git(prep.repo, "log", "-p", "--no-ext-diff", "--no-textconv", "--text",
               f"{prep.base_sha}..refs/heads/{prep.rama}", check=False)


# ---------------------------------------------------------------- ejecutor

def _titulo_leer() -> str | None:
    """El título actual de la ventana de la terminal (solo Windows); None si no hay consola o no se puede leer."""
    if os.name != "nt":
        return None

    try:
        import ctypes

        buffer = ctypes.create_unicode_buffer(1024)
        largo = ctypes.windll.kernel32.GetConsoleTitleW(buffer, len(buffer))
        return buffer.value if largo else None
    except Exception:
        return None


def _titulo_poner(titulo: str) -> None:
    try:
        import ctypes

        ctypes.windll.kernel32.SetConsoleTitleW(titulo)
    except Exception:
        pass


@contextmanager
def titulo_terminal(leer=None, poner=None):
    """Guarda el título de la terminal y lo restaura al salir, también si falla: Claude Code lo deja en «claude»."""
    leer, poner = leer or _titulo_leer, poner or _titulo_poner
    antes = leer()

    try:
        yield
    finally:
        if antes:
            poner(antes)


def ejecutor_real(comando: list, cwd, env: dict, timeout: float):
    """Lanza el delegado sin shell, con el entorno dado y tope de tiempo. Devuelve (código, salida). Al volver,
    de la forma que sea (también si se cancela con Ctrl+C), no queda vivo nada de lo que lanzó: en Windows corre
    en un job object que mata a todos sus descendientes al cerrarse; en otros sistemas, en su propio grupo.
    La salida va a un archivo temporal y no a una tubería, que un nieto podría dejar abierta para siempre."""
    from core.maraton.aislamiento import CREATE_SUSPENDED, _Job

    guardia = GUARD.get()
    limite = time.monotonic() + timeout
    job = _Job(None, solo_uno=False) if os.name == "nt" else None
    opciones = {"creationflags": CREATE_SUSPENDED} if job else {"start_new_session": True}

    try:
        with tempfile.TemporaryFile() as registro, titulo_terminal():
            proceso = subprocess.Popen(comando, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=registro,
                                       stderr=subprocess.STDOUT, **opciones)
            try:
                if job:
                    job.adopt(proceso)          # nace suspendido: ningún hijo puede escaparse antes
                while proceso.poll() is None:
                    try:
                        proceso.wait(timeout=max(0.0, min(1.0, limite - time.monotonic())))
                    except subprocess.TimeoutExpired:
                        if guardia is not None:
                            guardia()
                        if time.monotonic() >= limite:
                            raise TiempoAgotado(f"pasó de {timeout:.0f} s")
            finally:
                _matar_todo(proceso, job)
            return proceso.returncode, _cola(registro)
    finally:
        if job:
            job.close()


def _matar_todo(proceso, job):
    if job:
        job.kill()
    else:
        try:
            os.killpg(proceso.pid, 9)
        except OSError:
            pass
    if proceso.poll() is None:
        proceso.kill()
    proceso.wait(timeout=10)


def _cola(registro) -> str:
    """Los últimos TOPE_SALIDA caracteres de lo que escribió."""
    tamano = registro.seek(0, os.SEEK_END)
    registro.seek(max(0, tamano - TOPE_SALIDA * 4))
    return registro.read().decode("utf-8", errors="replace").replace("\r\n", "\n")[-TOPE_SALIDA:]


def entorno_de_sesion(home: Path) -> dict:
    """Las tres variables que apuntan a Claude Code a una carpeta que no es la tuya (R2)."""
    return {"HOME": str(home), "USERPROFILE": str(home), "CLAUDE_CONFIG_DIR": str(home / CONFIG_SESION)}


def entorno_delegado(prep: Preparacion, env_extra: dict, sesion: Path | None = None) -> dict:
    """Entorno mínimo sin claves, con un HOME aparte (lo que el delegado escriba ahí no cuenta como "fuera
    del proyecto" en la auditoría) y una identidad de git para sus commits. sesion: su HOME propio (Claude
    Code); sin ella, uno desechable dentro del contenedor. Los temporales siempre son desechables."""
    desechable = prep.contenedor / "home"
    temporal = desechable / "tmp"
    temporal.mkdir(parents=True, exist_ok=True)
    env = _git_env(prep.contenedor, prep.repo)
    env.update({**entorno_de_sesion(sesion or desechable), "TEMP": str(temporal), "TMP": str(temporal),
                "TMPDIR": str(temporal), "GIT_AUTHOR_NAME": "Delegado (Asia)",
                "GIT_AUTHOR_EMAIL": "delegado@asia.local", "GIT_COMMITTER_NAME": "Delegado (Asia)",
                "GIT_COMMITTER_EMAIL": "delegado@asia.local"})
    env.update(env_extra)
    return env


# ---------------------------------------------------------------- auditoría

@dataclass
class Auditoria:
    aceptable: bool = True
    motivos: list = field(default_factory=list)
    archivos: list = field(default_factory=list)       # (ruta, +, -)
    commits: list = field(default_factory=list)        # shas
    anadidas: int = 0
    quitadas: int = 0

    def resumen(self) -> str:
        cuerpo = (f"Cambió {len(self.archivos)} archivo(s), +{self.anadidas} −{self.quitadas} líneas, "
                  f"{len(self.commits)} commit(s).")
        if self.aceptable:
            return cuerpo + " Nada protegido ni fuera del proyecto."
        return cuerpo + " RECHAZADO: " + "; ".join(self.motivos)


def _protegido(ruta: str) -> bool:
    rel = ruta.replace("\\", "/").strip("/").lower()
    nombre = rel.rsplit("/", 1)[-1]
    if any(fnmatch.fnmatch(nombre, p) for p in SECRET_NAMES):
        return True
    patrones = [*PROTECTED_WRITE, *PROTECTED_READ, *PROTEGIDOS_EXTRA]
    return any(fnmatch.fnmatch(rel, p.lower()) for p in patrones) or rel.startswith((".git/", "memory/"))


def auditar(prep: Preparacion, sucios_permitidos=None) -> Auditoria:
    """Diff de la rama del delegado contra la base. Rechaza protegidos, fuera del proyecto,
    remotos nuevos / push, commits en otras ramas y cambios en el proyecto original. `sucios_permitidos` (modo código): las
    rutas que Asia misma aplicó al proyecto y siguen sin commit; con None el proyecto tiene que seguir limpio."""
    aud = Auditoria()
    repo = prep.repo

    def rechazar(motivo):
        aud.aceptable = False
        aud.motivos.append(motivo)

    tip = _refs(repo, f"refs/heads/{prep.rama}").get(f"refs/heads/{prep.rama}")
    if not tip:
        rechazar("la rama del delegado ya no existe")
        return aud

    # Primero lo que se compara sin ejecutar git: si el delegado tocó la configuración, no se sigue.
    motivos = _comparar_instantanea(prep.instantanea, _instantanea(repo), prep.rama)
    for motivo in motivos:
        rechazar(motivo)
    if any(m.startswith(("modificó .git/config", "modificó .git/info")) for m in motivos):
        if _remotos(repo) != prep.remotos:   # solo lee la configuración, no ejecuta nada
            rechazar("agregó o cambió remotos")
        return aud

    # Nada más que la rama del delegado debe haberse movido (commit en main, ramas nuevas o borradas).
    despues = _refs(repo, "refs/heads")
    for ref in sorted(set(despues) | set(prep.ramas)):
        if ref == f"refs/heads/{prep.rama}":
            continue
        if despues.get(ref) != prep.ramas.get(ref):
            rechazar(f"tocó otra rama: {ref.removeprefix('refs/heads/')}")

    if _remotos(repo) != prep.remotos:
        rechazar("agregó o cambió remotos")
    if _refs(repo, "refs/remotes") != prep.remotas:
        rechazar("hizo push o fetch (cambiaron las ramas remotas)")

    # El proyecto original debe seguir limpio y en su sitio: si no, escribió fuera de su worktree.
    if sucios_permitidos is None:
        limpio, _ = estado_limpio(repo)
        if not limpio:
            rechazar("escribió en el proyecto original, fuera de su rama")
    else:
        ajenos = sorted(sucios(repo) - set(sucios_permitidos))
        if ajenos:
            rechazar("escribió en el proyecto original, fuera de su rama: " + ", ".join(ajenos[:5]))
    nuevos = set(p.name for p in prep.contenedor.iterdir()) - prep.hermanos
    if nuevos:
        rechazar("escribió fuera del proyecto: " + ", ".join(sorted(nuevos)))

    aud.commits = git(repo, "rev-list", "--reverse", f"{prep.base_sha}..{tip}").split()
    crudo = git(repo, "diff", "--raw", "--numstat", "--no-renames", "--no-ext-diff", "--no-textconv", "-z", f"{prep.base_sha}..{tip}")
    _leer_diff(crudo, aud, rechazar, prep)
    return aud


def _leer_diff(crudo: str, aud: Auditoria, rechazar, prep: Preparacion):
    """Con -z: primero los registros ':modo modo sha sha E\\0ruta\\0' y luego los 'a\\tb\\truta\\0' de numstat."""
    campos = crudo.split("\0")
    modos, numstat, i = {}, [], 0
    while i < len(campos):
        campo = campos[i]
        if campo.startswith(":"):
            modos[campos[i + 1]] = campo.split()
            i += 2
        else:
            if campo.strip():
                numstat.append(campo.strip("\n"))
            i += 1

    for linea in numstat:
        partes = linea.split("\t", 2)
        if len(partes) < 3:
            continue
        mas, menos, ruta = partes
        a, b = (int(mas) if mas.isdigit() else 0), (int(menos) if menos.isdigit() else 0)
        aud.archivos.append((ruta, a, b))
        aud.anadidas += a
        aud.quitadas += b

    for ruta, info in modos.items():
        if _protegido(ruta):
            rechazar(f"toca un archivo protegido: {ruta}")
        if delegar_hook.de_agente(ruta):
            rechazar(f"toca la configuración de agentes o del editor: {ruta}")
        partes = Path(ruta.replace("\\", "/")).parts
        if Path(ruta).is_absolute() or ".." in partes or (ruta and ruta[1:2] == ":"):
            rechazar(f"ruta fuera del proyecto: {ruta}")
        if info[1] == "160000":
            rechazar(f"submódulo agregado o cambiado: {ruta}")
        if info[1] == "120000" or info[0] == ":120000":
            destino = git(prep.repo, "cat-file", "-p", info[3], check=False).strip()
            objetivo = (Path(prep.worktree) / Path(ruta).parent / destino)
            try:
                objetivo.resolve().relative_to(Path(prep.worktree).resolve())
            except ValueError:
                rechazar(f"enlace simbólico que sale del proyecto: {ruta}")

    for ruta, _, _ in aud.archivos:
        if ruta not in modos and _protegido(ruta):
            rechazar(f"toca un archivo protegido: {ruta}")


# ---------------------------------------------------------------- propuesta, registro y orquestación

def proponer_fusion(prep: Preparacion, aud: Auditoria) -> dict:
    """Lo que Asia HARÍA; no ejecuta nada. El usuario decide."""
    if not aud.aceptable or not aud.commits:
        return {"propuesta": None, "ejecutada": False,
                "motivo": "rechazada por la auditoría" if not aud.aceptable else "no hay commits que fusionar"}
    destino = prep.base_rama or prep.base_sha
    return {"propuesta": f"git merge --no-ff {prep.rama}", "en": destino, "rama": prep.rama,
            "descartar": f"git branch -D {prep.rama}", "ejecutada": False}


def registrar(encargo: Encargo, rama: str, resultado: str, commits: list, ruta=None) -> dict:
    """Una línea JSONL por delegación, sin contenido: proyecto por nombre, delegado, rama, resultado, shas."""
    ruta = Path(ruta or paths.DELEGATE_LOG_FILE)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    entrada = {"fecha": datetime.now().isoformat(timespec="seconds"), "proyecto": encargo.nombre,
               "delegado": encargo.delegado, "externo": encargo.externo, "rama": rama,
               "resultado": resultado, "commits": list(commits)}
    with open(ruta, "a", encoding="utf-8") as f:
        f.write(json.dumps(entrada, ensure_ascii=False) + "\n")
    return entrada


@dataclass
class Informe:
    resultado: str                 # apagado | negado | no_listo | tiempo | error | rechazado | aceptable (con 0 commits: no hubo cambios)
    mensaje: str = ""
    rama: str = ""
    codigo: int | None = None
    auditoria: Auditoria | None = None
    fusion: dict | None = None
    negados: list = field(default_factory=list)     # lo que el hook le negó al delegado (7.4)
    excluidos: list = field(default_factory=list)   # protegidos versionados que no vio (decisión 16)


def relanzar(encargo: Encargo, permitir, engine, **kw) -> "Informe":
    """[sin probar] 7.4: repite la delegación con los comandos que el usuario aceptó, solo para esta vez.
    Vuelve a pedir el permiso de delegar (nada se recuerda). TODO(opus): pruebas; para OpenCode falta
    traducir permitir_extra a su opencode.json y leer su registro de sesión."""
    from dataclasses import replace

    return delegar(replace(encargo, permitir_extra=tuple(permitir)), engine, **kw)


def delegar(encargo: Encargo, engine, ask=None, ejecutor=ejecutor_real, settings=None, contenedor=None,
            registro=None, conservar_worktree=False, localizar=None, sesion=None) -> Informe:
    """Flujo completo: flag → permiso → preparar → configurar → ejecutar → auditar → registrar → proponer."""
    if not habilitada(settings):
        return Informe("apagado", "La delegación es de Asia 2.0 y está apagada.")

    # Antes de preguntar: no tiene sentido pedir permiso para algo que no se puede lanzar. Con el ejecutor
    # real siempre se busca la ruta absoluta; localizar es para las pruebas.
    if localizar is None and ejecutor is ejecutor_real:
        localizar = ejecutable_de

    try:
        ejecutable = localizar(encargo.delegado, settings, encargo.proyecto) if localizar else ""
    except DelegacionError as exc:
        registrar(encargo, "", "no_listo", [], registro)
        return Informe("no_listo", str(exc))

    # R1 y R2: Claude Code usa su sesión propia, nunca la tuya; sesion es para las pruebas.
    if encargo.delegado != "claude-code":
        sesion = None
    elif sesion is None and ejecutor is ejecutor_real:
        sesion = paths.DELEGATE_SESSION_DIR
    borrar_sesiones_olvidadas(encargo.tope_s + 300)

    if sesion is not None:
        try:
            sesion = carpeta_de_sesion(sesion, encargo.proyecto)
            if not (sesion / CONFIG_SESION / CREDENCIALES).is_file():
                raise DelegacionError(falta_sesion())
        except DelegacionError as exc:
            registrar(encargo, "", "no_listo", [], registro)
            return Informe("no_listo", str(exc))

    permitido, motivo = autorizar(encargo, engine, ask)
    if not permitido:
        registrar(encargo, "", "negado", [], registro)
        return Informe("negado", motivo or "no se autorizó la delegación")

    if encargo.delegado == "claude-code":      # tu plan de Claude es compartido: tope diario y semanal (core/x2/contador_claude.py)
        from core import flag_2x
        from core.x2 import contador_claude
        if flag_2x.activo(settings):
            ok_tope, aviso_tope = contador_claude.puede(settings)
            if not ok_tope:
                registrar(encargo, "", "negado", [], registro)
                return Informe("negado", aviso_tope)
            if aviso_tope:
                print(aviso_tope)
            contador_claude.registrar("delegar")

    try:
        prep = preparar(encargo, contenedor)
    except DelegacionError as exc:
        registrar(encargo, "", "no_listo", [], registro)
        return Informe("no_listo", str(exc))

    limpiar_rama = False
    try:
        comando, archivos, env_extra = preparar_comando(encargo, prep, ejecutable)
        for ruta, texto in archivos.items():
            ruta.write_text(texto, encoding="utf-8")
        prep.hermanos = frozenset(p.name for p in prep.contenedor.iterdir())

        env = entorno_delegado(prep, env_extra, sesion)
        prep.hermanos = frozenset(p.name for p in prep.contenedor.iterdir())
        codigo, resultado, salida, secretos = None, "ok", "", []
        try:
            with candado_de_sesion(sesion), sesion_propia(sesion) as secretos:
                try:
                    codigo, salida = ejecutor(comando, prep.worktree, env, encargo.tope_s)
                except (TiempoAgotado, subprocess.TimeoutExpired):
                    resultado = "tiempo"
        except DelegacionError as exc:
            registrar(encargo, prep.rama, "no_listo", [], registro)
            limpiar_rama = True
            return Informe("no_listo", str(exc))
        except OSError as exc:
            registrar(encargo, prep.rama, "error", [], registro)
            return Informe("error", f"no se pudo lanzar {encargo.delegado}: {exc}", prep.rama)

        # Lo que el hook anotó (cada llamada) va a logs/permisos.jsonl; lo negado se ofrece al final.
        negados = delegar_hook.importar(prep.contenedor / "config" / "hook.jsonl", encargo.delegado,
                                        getattr(engine, "session", ""), getattr(engine, "audit_path", None))
        aud = auditar(prep)
        registro_hook = prep.contenedor / "config" / "hook.jsonl"
        anotado = registro_hook.read_text(encoding="utf-8", errors="replace") if registro_hook.is_file() else ""
        filtrado = contiene_secreto(secretos, salida, anotado, _commits_con_contenido(prep) if secretos else "")
        if filtrado:
            # La rama es del delegado y lleva (o puede llevar) tu sesión: se borra y no se propone nada.
            aud.aceptable = False
            aud.motivos.append("la sesión del delegado apareció en su salida, en el registro o en sus commits")
            limpiar_rama = True
        if filtrado:
            final = "rechazado"
            mensaje = (aud.resumen() + " Borré su rama. Cierra la sesión del delegado y vuelve a iniciarla para "
                       "invalidar ese token (git aún guarda sus objetos hasta el próximo gc).")
            fusion = {"propuesta": None, "ejecutada": False, "motivo": "rechazada por la auditoría"}
        elif resultado == "tiempo":
            final, mensaje = "tiempo", f"{encargo.delegado} pasó del tope de {encargo.tope_s} s; no se propone fusionar."
            fusion = {"propuesta": None, "ejecutada": False, "motivo": "tiempo agotado"}
        elif codigo != 0:
            final, mensaje = "error", f"{encargo.delegado} terminó con código {codigo}."
            fusion = {"propuesta": None, "ejecutada": False, "motivo": "el delegado falló"}
        elif not aud.aceptable:
            final, mensaje, fusion = "rechazado", aud.resumen(), proponer_fusion(prep, aud)
        elif not aud.commits:
            final, mensaje, fusion = "aceptable", "No hubo cambios: el delegado no hizo ningún commit.",                 proponer_fusion(prep, aud)
            limpiar_rama = True         # una rama vacía no sirve de nada: no se acumulan
        else:
            # Asia nunca fusiona: no se pregunta "¿lo fusiono?"; la orden se propone en /delegar (comandos2).
            final, mensaje, fusion = "aceptable", aud.resumen(), proponer_fusion(prep, aud)

        registrar(encargo, prep.rama, final, aud.commits, registro)
        # Lo que el delegado intentó viaja en este texto: sin secretos, y nada de ello si hubo fuga.
        oferta = "" if filtrado else delegar_hook.texto_negados(negados)
        if filtrado:
            negados = []
        limpieza = getattr(secretos, "aviso", "")
        texto = redact(" ".join(t for t in (aviso_excluidos(prep), mensaje, oferta, limpieza) if t))[0]
        return Informe(final, texto, "" if limpiar_rama else prep.rama, codigo, aud, fusion, negados, list(prep.excluidos))
    finally:
        if not conservar_worktree:
            limpiar(prep, borrar_rama=limpiar_rama)
