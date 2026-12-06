"""M, el modo maratón: una tarea larga en pasos chicos dentro de un sandbox con git.

Ciclo por paso (ROADMAP, "M modo maratón"):

    constructor propone archivos → el motor de permisos los autoriza → se escriben
    → pytest → si pasa: PLAN.md marcado y commit (código + PLAN.md juntos)
             → si falla: se revierte al último commit y se anota en NOTAS.md

Escalera de ayuda cuando un paso falla: reintentar (3 veces) → buscar en la
biblioteca → dividir el paso (una sola vez) → modelo fuerte (con permiso: es un
envío externo) → parar con un reporte. El modelo fuerte diseña y revisa
(planner, strong); el local construye (builder). Todos son funciones que se pasan
al crear Marathon, así que el ciclo se prueba sin modelo. Un planner externo
pide el mismo permiso que el modelo fuerte (planner_local=True si es local).

Las pruebas ejecutan código del modelo, así que nada de lo que dejen en el sandbox cuenta: tras un pytest en verde
el commit lleva solo lo que M escribió (comprobado por sha256) y PLAN.md; si cambiaron eso u otro archivo del
repositorio, el intento falla, y todo lo demás que hayan creado (ignorado o no) se borra.

El sandbox es una carpeta propia con su repositorio git: M nunca escribe fuera de
ella (aunque el usuario dijera que sí) ni hace push; git no sube a repositorios de
carpetas superiores ni corre hooks. Al terminar con éxito borra PLAN.md y NOTAS.md
y deja un resumen de ≤ 20 líneas en la biblioteca de lecciones (data/lecciones/).
"Hasta dónde llegó" (pasos hechos / pasos) es la métrica de check_m.

Las pruebas corren con una guardia (aislamiento.py, decisión 6 del maratón): job
object de Windows con un solo proceso y timeout, y un audit hook que niega red,
procesos y escribir fuera del sandbox. La guardia vive en el mismo proceso y no es
una garantía (residuo conocido en aislamiento.KNOWN_RESIDUAL). B1.2: correrlas
pregunta SIEMPRE, antes de cada ejecución, aunque la autoprueba de la guardia pase
entera; sin nadie presente, no corren. Un "no" (o sin respuesta) para la corrida: M no
vuelve a llamar al modelo ni a preguntar; se retoma después desde el último commit. Un comando de pruebas propio corre sin guardia
y también pregunta cada vez.
"""
import ast
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core import paths, programas
from core.maraton.plan import HECHO, NOTES_NAME, PARADO, PENDIENTE, PLAN_NAME, Plan, Step, add_note, one_line, read_notes
from core.maraton import aislamiento
from core.permissions import LIBRE, PREGUNTAR, PermissionEngine, Request, Rule

RETRIES = 3
TEST_TIMEOUT_S = 300
SNAPSHOT_MAX_CHARS = 60_000
OUTPUT_TAIL = 1500
LESSON_LINES = 20
PYTEST_NO_TESTS = 5
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"   # el árbol vacío de git: base sin archivos iniciales
DETAIL_FILES = 8
GIT_TOOL = "git-sandbox"   # herramienta propia: estas reglas no valen para los comandos de nadie más
GUARDED_TESTS_TOOL = "pruebas-aisladas-m"
EXCLUDED = (NOTES_NAME, ".pytest_cache/", "__pycache__/", "REPORTE_M.md")
# Lo que el constructor no escribe: lo maneja M o cambia cómo se comporta git.
RESERVED_FILES = {PLAN_NAME.lower(), NOTES_NAME.lower(), "reporte_m.md", ".gitignore", ".gitattributes",
                  ".gitmodules", ".gitconfig", ".mailmap"}
WINDOWS_DEVICES = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$", re.IGNORECASE)
BAD_CHARS = set('<>:"|?*') | {chr(c) for c in range(32)}

SANDBOX_RULES = (
    Rule("m-sandbox-archivos", LIBRE, "archivo", "crear", "@dentro", "M escribe libre dentro de su sandbox"),
    Rule("m-sandbox-escribir", LIBRE, "archivo", "escribir", "@dentro", "M escribe libre dentro de su sandbox"),
    Rule("m-sandbox-borrar", LIBRE, "archivo", "borrar", "@dentro", "en el sandbox todo vuelve con git"),
    Rule("m-git", LIBRE, GIT_TOOL, "ejecutar", "*", "git dentro del sandbox, sin push"),
    # B1.2: la guardia se usa, pero no sustituye a la pregunta (el motor pregunta igual: codigo-de-agente).
    Rule("m-pruebas-aisladas", PREGUNTAR, GUARDED_TESTS_TOOL, "ejecutar", "*",
         "las pruebas ejecutan el código de M: se pregunta cada vez, también con la guardia"),
    Rule("m-pruebas-sin-aislar", PREGUNTAR, "comando", "ejecutar", "*",
         "sin aislamiento, el código de las pruebas corre con tus permisos"),
)


@dataclass
class Edit:
    path: str                  # relativa al sandbox
    content: str | None        # None = borrar


@dataclass
class Context:
    """Lo que ve el constructor en cada intento."""
    tarea: str
    paso: str
    numero: int
    plan: str
    notas: str
    archivos: dict             # ruta relativa → contenido (texto, recortado)
    pistas: list               # de la biblioteca, del modelo fuerte o de los fallos anteriores
    intento: int


@dataclass
class MarathonResult:
    exito: bool
    pasos_ok: int
    pasos_total: int
    ultimo_ok: str | None
    pasos_usados: int
    motivo_fin: str            # exito | tope_pasos | escalera_agotada | permiso_negado | error
    commits: list = field(default_factory=list)
    reporte: str = ""
    leccion: Path | None = None
    ayudas: list = field(default_factory=list)   # peldaños usados: "reintento", "biblioteca", "dividir", "fuerte"

    @property
    def fraccion(self) -> float:
        return self.pasos_ok / self.pasos_total if self.pasos_total else 0.0


class StepFailed(Exception):
    pass


class TopeAlcanzado(Exception):
    pass


class PruebasNegadas(Exception):
    """No dejaron correr las pruebas: la corrida para (insistir sería volver a preguntar lo mismo)."""


def _parse(source: str):
    try:
        return ast.parse(source)
    except (SyntaxError, ValueError):
        return None


def _top_level(body):
    """Las sentencias de módulo, también las que van dentro de if, try o with."""
    for node in body:
        yield node
        if isinstance(node, (ast.If, ast.Try, ast.With)):
            for block in ("body", "orelse", "finalbody"):
                yield from _top_level(getattr(node, block, []))
            for handler in getattr(node, "handlers", []):
                yield from _top_level(handler.body)


def definitions(source: str) -> set:
    """Las funciones y clases que define un módulo (sin métodos)."""
    tree = _parse(source)
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    return {n.name for n in _top_level(tree.body) if isinstance(n, kinds)} if tree else set()


def bound_names(source: str) -> set:
    """Los nombres que un módulo sigue ofreciendo: definidos, importados o asignados."""
    names = definitions(source)
    tree = _parse(source)
    for node in _top_level(tree.body) if tree else ():
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names |= {(a.asname or a.name).split(".")[0] for a in node.names}
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names |= {t.id for t in targets if isinstance(t, ast.Name)}
    return names


def used_names(source: str) -> set:
    """Los nombres que un archivo usa o importa (comentarios y cadenas no cuentan)."""
    tree = _parse(source)
    names = set()
    for node in ast.walk(tree) if tree else ():
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.ImportFrom):
            names |= {a.name for a in node.names}
    return names


def is_test_file(relative: str) -> bool:
    name = relative.rsplit("/", 1)[-1].lower()
    return name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"


# La tarea o el paso piden quitar algo por su nombre: ahí borrarlo no es un descuido.
REMOVAL = re.compile(r"\b(borr|elimin|quit|suprim|renombr|reemplaz|sustitu|mueve|mover|delete|remove|rename)\w*",
                     re.IGNORECASE)


def asked_to_remove(name: str, text: str) -> bool:
    """Una misma frase dice borrar (o renombrar, mover…) y nombra la función o clase."""
    return any(REMOVAL.search(sentence) and re.search(rf"\b{re.escape(name)}\b", sentence)
               for sentence in re.split(r"(?<=[.;!?])\s+|\n", text))


class Marathon:
    DEFAULT_TESTS = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]

    def __init__(self, sandbox, builder, engine: PermissionEngine | None = None, planner=None, library=None,
                 splitter=None, strong=None, strong_name="modelo fuerte", ask=None, test_command=None,
                 max_builder_calls=40, lessons_dir=None, log=print, planner_local=False,
                 planner_name="planificador externo", retomar_con=""):
        self.sandbox = Path(sandbox).resolve()
        self.builder, self.planner, self.library = builder, planner, library
        self.splitter, self.strong, self.strong_name = splitter, strong, strong_name
        self.planner_local, self.planner_name = planner_local, planner_name
        self.ask = ask   # ask(pregunta, detalle) → (texto, via) o None; sin ask, nadie presente
        self.test_command = test_command   # None: pruebas aisladas (aislamiento.py)
        self.max_builder_calls = max_builder_calls
        self.lessons_dir = Path(lessons_dir or paths.LESSONS_DIR)
        self.log = log
        self.retomar_con = retomar_con   # cómo seguir después; va en el detalle de la pregunta de pytest
        self.tests_denied = False
        self._untested: list = []        # lo que el intento en curso escribió y aún no se probó
        self._written: dict = {}         # ruta en minúsculas → (ruta, sha256 o None si se borró)
        # Motor propio, con el sandbox como única carpeta de trabajo: hereda del de Asia el modo, las reglas y
        # la bitácora, pero no sus permisos dados (mínimo privilegio), y sus reglas de sandbox no salen de aquí.
        parent = engine
        self.engine = PermissionEngine(
            folders=[self.sandbox], mode=parent.mode if parent else "normal",
            attended=ask is not None and (parent.attended if parent else True), origin="M",
            rules=[*(parent.rules if parent else []), *SANDBOX_RULES],
            config_path=parent.config_path if parent else None, audit_path=parent.audit_path if parent else None,
            project_root=parent.project_root if parent else None,
        )
        if parent:
            self.engine.session = parent.session

        self.no_hooks = Path(tempfile.mkdtemp(prefix="m_sin_hooks_"))
        self.builder_calls = 0
        self.commits, self.help_used, self.history = [], [], []

    # ------------------------------------------------------------ sandbox y git

    def prepare(self, files: dict | None = None):
        """Crea el sandbox con sus archivos iniciales y el primer commit. Si ya existe, no toca nada:
        retomar nunca pisa el progreso con los archivos iniciales."""
        self.sandbox.mkdir(parents=True, exist_ok=True)

        if (self.sandbox / ".git").exists():
            self._check_repo()
            return

        self._git("init", "-q", repo_check=False)
        exclude = self.sandbox / ".git" / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text("\n".join(EXCLUDED) + "\n", encoding="utf-8")

        for name, content in (files or {}).items():
            self._write(Edit(name, content), check=False)

        if self._git("status", "--porcelain", "--ignored").stdout.strip():
            # -f: un ignore global tuyo no deja fuera un archivo copiado (al revertir se borraría).
            self._commit("M: archivos iniciales")

    def _check_repo(self):
        if not (self.sandbox / ".git").is_dir():
            raise StepFailed("el sandbox perdió su carpeta .git: paro para no tocar otro repositorio")

    def _git_env(self) -> dict:
        env = dict(os.environ)
        # git no busca un repositorio por encima del sandbox (si .git desaparece, falla en lugar de usar el padre).
        env["GIT_CEILING_DIRECTORIES"] = str(self.sandbox.parent)
        env["GIT_DIR"] = str(self.sandbox / ".git")
        env["GIT_WORK_TREE"] = str(self.sandbox)
        for key in ("GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_CONFIG", "GIT_CONFIG_GLOBAL"):
            env.pop(key, None)
        return env

    def _git(self, *args, check=True, repo_check=True):
        if repo_check:
            self._check_repo()

        # El texto tras -m es el mensaje (sale de los pasos): no es parte del comando. Sin esto, un paso
        # "pila con push y pop" se tomaba por un git push. git recibe la lista: no puede colar otra cosa.
        # Igual con las rutas tras "--" (un archivo llamado "push").
        cut = args.index("--") + 1 if "--" in args else len(args)
        shown = [("(mensaje)" if i and args[i - 1] == "-m" else arg) for i, arg in enumerate(args[:cut])]
        shown += ["(rutas)"] if args[cut:] else []
        command = "git " + " ".join(shown)
        result = self.engine.authorize(Request(GIT_TOOL, "ejecutar", command, origen="M"), self.ask)

        if not result.permitido:
            raise StepFailed(f"permiso negado: {command}")

        identity = ["-c", "user.name=M (Asia)", "-c", "user.email=m@asia.local", "-c", "commit.gpgsign=false",
                    "-c", f"core.hooksPath={self.no_hooks}", "-c", "core.fsmonitor=false"]
        # Nunca el nombre suelto: en el sandbox escribe el modelo, y un git.exe suyo no puede correr.
        program = programas.git(evitar=self.sandbox)
        if not program:
            raise StepFailed("no encuentro git en el PATH")
        done = subprocess.run([program, *identity, *args], cwd=self.sandbox, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=programas.sin_carpeta_actual(self._git_env()))
        if check and done.returncode:
            raise StepFailed(f"git {args[0]} falló: {done.stderr.strip()[:300]}")
        return done

    def _names(self, *args) -> list:
        """La salida de un comando de git con -z, como lista de nombres."""
        return [name for name in self._git(*args).stdout.split(chr(0)) if name]

    def _commit(self, message, only=None):
        """only: las rutas que entran al commit. Sin ella, todo (solo los archivos iniciales)."""
        if only is None:
            self._git("add", "-A", "-f")
        else:
            tracked = {name.casefold() for name in self._names("ls-files", "-z")}
            present = [p for p in only if (self.sandbox / p).exists() or p.casefold() in tracked]
            if present:
                # Rutas literales: "a[1].py" no es un patrón que arrastre "a1.py".
                self._git("--literal-pathspecs", "add", "-A", "-f", "--", *present)
        # NOTAS.md nunca entra a un commit (aunque un .gitignore escrito por las pruebas la deje pasar).
        self._git("rm", "-q", "--cached", "--ignore-unmatch", "--", NOTES_NAME)
        self._git("commit", "-q", "-m", message)
        commit = self._git("rev-parse", "--short", "HEAD").stdout.strip()
        self.commits.append(commit)
        return commit

    def head(self) -> str:
        """El commit actual del sandbox, o el árbol vacío si todavía no hay ninguno."""
        done = self._git("rev-parse", "--verify", "-q", "HEAD", check=False)
        return done.stdout.strip() if done.returncode == 0 else EMPTY_TREE

    def diff(self, base: str) -> str:
        """Lo que cambió de base al último commit (solo lo que pasó las pruebas), sin PLAN.md."""
        return self._diff(base)

    def changed(self, base: str) -> list:
        """[(estado, ruta)] de lo mismo que diff(): A creado, M cambiado, D borrado."""
        names = self._diff(base, "--name-status", "-z").split(chr(0))
        return list(zip(names[::2], names[1::2]))

    def _diff(self, base, *options) -> str:
        base = base or EMPTY_TREE
        # base viene de maraton.json: solo un hash, nunca una opción de git ("--output=…").
        if not re.fullmatch(r"[0-9a-f]{40}([0-9a-f]{24})?", base):
            raise StepFailed("el commit de partida guardado no es válido")
        if self.head() == EMPTY_TREE:
            return ""
        return self._git("diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", *options,
                         base, "HEAD", "--", ".", f":(exclude){PLAN_NAME}").stdout

    def _revert(self, notes=None):
        """Vuelve al último commit y borra todo lo demás, también lo ignorado (un .gitignore y un conftest.py
        escritos por las pruebas falsearían las siguientes). NOTAS.md queda como diga notes; sin él, como esté."""
        notes = read_notes(self.sandbox) if notes is None else notes
        self._git("reset", "-q", "--hard", "HEAD")
        self._git("clean", "-q", "-fdx", "-e", NOTES_NAME)
        if not notes:
            (self.sandbox / NOTES_NAME).unlink(missing_ok=True)
        for cache in self.sandbox.rglob("__pycache__"):
            if ".git" not in cache.relative_to(self.sandbox).parts:
                shutil.rmtree(cache, ignore_errors=True)
        if notes:
            (self.sandbox / NOTES_NAME).write_text(notes, encoding="utf-8", newline="\n")

    # ------------------------------------------------------------ archivos

    def _inside(self, relative: str) -> Path:
        text = (relative or "").strip()
        if not text:
            raise StepFailed("ruta vacía")

        parts = Path(text.replace("\\", "/")).parts
        for part in parts:
            name = part.rstrip(". ").casefold()
            if set(part) & BAD_CHARS and not (part.endswith(":") and part == parts[0]):
                raise StepFailed(f"{relative}: nombre con caracteres no válidos")
            if WINDOWS_DEVICES.match(name) or name == ".git" or name.startswith("git~"):
                raise StepFailed(f"{relative}: nombre reservado")

        path = (self.sandbox / text).resolve()
        if path == self.sandbox or self.sandbox not in path.parents:
            raise StepFailed(f"{relative} queda fuera del sandbox: M no escribe fuera")
        if path.name.casefold() in RESERVED_FILES:
            raise StepFailed(f"{relative} lo maneja M, no el constructor")
        if path.is_dir():
            raise StepFailed(f"{relative} es una carpeta")
        return path

    def _check_untouched(self):
        """Tras un pytest en verde: lo que M escribió sigue igual y nada más del repositorio cambió. Lo que se va
        al commit es exactamente lo que se aprobó probar."""
        for relative, digest in self._written.values():
            path = self.sandbox / relative
            now = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            if now != digest or path.is_symlink():
                raise StepFailed(f"las pruebas cambiaron {relative} después de escribirlo: no vale")

        mine = {*self._written, PLAN_NAME.casefold()}
        other = [n for n in self._names("diff", "--name-only", "--no-renames", "-z", "HEAD")
                 if n.casefold() not in mine]
        if other:
            raise StepFailed(f"las pruebas cambiaron {', '.join(other[:3])}, que M no escribió en este paso: no vale")

    def _write(self, edit: Edit, check=True):
        path = self._inside(edit.path)
        relative = path.relative_to(self.sandbox).as_posix()
        digest = None if edit.content is None else hashlib.sha256(edit.content.encode("utf-8")).hexdigest()
        if check:
            action = "borrar" if edit.content is None else ("escribir" if path.exists() else "crear")
            result = self.engine.authorize(Request("archivo", action, relative, origen="M", sha256=digest), self.ask)
            if not result.permitido:
                raise StepFailed(f"permiso negado: {action} {relative}")
            # Lo oculto no se copia de tu carpeta y tampoco se propone (.vscode/tasks.json se ejecuta al
            # abrirla). Va después del motor: así un .env queda anotado como secreto.
            if any(part.startswith(".") for part in Path(relative).parts):
                raise StepFailed(f"{relative}: M no escribe archivos ocultos")

        try:
            if edit.content is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(edit.content, encoding="utf-8", newline="\n")
        except OSError as error:
            raise StepFailed(f"no se pudo escribir {relative}: {error.strerror or error}")

        self._written[relative.casefold()] = (relative, digest)

    def snapshot(self) -> dict:
        files, total = {}, 0

        for path in sorted(self.sandbox.rglob("*")):
            relative = path.relative_to(self.sandbox)
            if not path.is_file() or relative.parts[0] in (".git", ".pytest_cache") or "__pycache__" in relative.parts:
                continue
            if path.name in (PLAN_NAME, NOTES_NAME, "REPORTE_M.md"):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            if total + len(text) > SNAPSHOT_MAX_CHARS:
                continue
            files[relative.as_posix()] = text
            total += len(text)

        return files

    # ------------------------------------------------------------ lo que ya existía

    def _python_sources(self) -> dict:
        sources = {}
        for path in sorted(self.sandbox.rglob("*.py")):
            relative = path.relative_to(self.sandbox)
            if relative.parts[0] == ".git" or "__pycache__" in relative.parts or not path.is_file():
                continue
            try:
                sources[relative.as_posix()] = path.read_text(encoding="utf-8-sig")
            except (UnicodeDecodeError, OSError):
                continue
        return sources

    def _check_kept(self, before: dict, request: str):
        """Falla el intento si quitó una función o clase que ya existía y que ninguna prueba usa: pytest
        no lo notaría (el 7B reescribe el archivo entero y se deja lo anterior). Si alguna prueba la usa,
        decide pytest. Las funciones de los propios archivos de prueba no se vigilan."""
        after = self._python_sources()
        covered = set().union(*(used_names(s) for path, s in after.items() if is_test_file(path)))
        lost = [f"{name} ({path})"
                for path, source in before.items() if not is_test_file(path)
                for name in sorted(definitions(source) - bound_names(after.get(path, "")))
                if name not in covered and not asked_to_remove(name, request)]
        if lost:
            raise StepFailed(f"borraste sin prueba que lo cubra: {', '.join(lost[:3])}; consérvalo")

    # ------------------------------------------------------------ pruebas

    def run_tests(self) -> tuple[bool, str]:
        """Decisión 6 + B1.2: las pruebas ejecutan el código que escribió M, así que preguntan antes de
        CADA ejecución (sin nadie presente, se niegan). Sin comando propio corren con la guardia
        (aislamiento.py: timeout, sin red, sin escribir fuera), que se usa pero no sustituye a la pregunta."""
        if self.test_command is None:
            status = aislamiento.selftest()
            garantia = ("la autoprueba de la guardia pasó" if status.ok else
                        "la guardia no aísla del todo (" + "; ".join(status.fallos)[:200] + ")")
            request = Request(GUARDED_TESTS_TOOL, "ejecutar", f"python -m pytest -q en el sandbox de M ({self.sandbox.name})",
                              origen="M", detalle=f"ejecuta las pruebas y el código que escribió M en {self.sandbox}, "
                                                  f"con la guardia: timeout, sin red, sin escribir fuera; {garantia}"
                                                  f"{self._question_notes()}")
            if not self.engine.authorize(request, self.ask).permitido:
                self.tests_denied = True
                return False, "permiso negado para las pruebas (cada ejecución se pregunta)"
            return self._run_guarded_tests()

        reason = "comando de pruebas propio"
        command_line = self.test_command or self.DEFAULT_TESTS
        program = self._test_program(command_line[0])
        if not program:
            return False, f"no encuentro «{command_line[0]}» en el PATH (en el sandbox no se busca)"
        # La pregunta nombra lo que de verdad se lanza.
        shown = "python" if program == sys.executable else program.replace(os.sep, "/")
        command = " ".join([shown, *command_line[1:]])
        request = Request("comando", "ejecutar", command, origen="M",
                          detalle=f"pruebas SIN aislar: {reason}; el código de M corre con tus permisos"
                                  f"{self._question_notes()}")
        result = self.engine.authorize(request, self.ask)

        if not result.permitido:
            self.tests_denied = True
            return False, f"permiso negado para las pruebas sin aislar ({reason}): {command}"

        try:
            # Sin .pyc: un archivo revertido y reescrito en el mismo segundo con el mismo tamaño no debe
            # cargarse de un bytecode viejo.
            env = programas.sin_carpeta_actual({**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
            done = subprocess.run([program, *command_line[1:]], cwd=self.sandbox, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=TEST_TIMEOUT_S, env=env)
        except subprocess.TimeoutExpired:
            return False, f"las pruebas pasaron de {TEST_TIMEOUT_S} s"

        return self._judge(done.returncode, (done.stdout + done.stderr).strip())

    def _test_program(self, name: str) -> str | None:
        """El programa de un comando de pruebas propio. "python" es el de Asia; una ruta absoluta va tal cual;
        una relativa no vale (saldría del sandbox donde escribe el modelo)."""
        if name in ("python", "python3"):
            return sys.executable
        return programas.buscar(name, evitar=self.sandbox)

    def _question_notes(self) -> str:
        """Qué se va a probar y cómo seguir si ahora no se contesta que sí."""
        notes = ""
        if self._untested:
            shown = ", ".join(self._untested[:DETAIL_FILES])
            more = len(self._untested) - DETAIL_FILES
            notes += f". Cambios sin probar: {shown}" + (f" y {more} más" if more > 0 else "")
        if self.retomar_con:
            notes += f". Si dices que no o escribes otra cosa, M para; para seguir: {self.retomar_con}"
        return notes

    def _run_guarded_tests(self) -> tuple[bool, str]:
        """Solo después de un sí a la pregunta de run_tests."""
        run = aislamiento.run_guarded(self.sandbox, ["-q"], timeout=TEST_TIMEOUT_S)
        if run.error:
            return False, f"no pude aislar las pruebas: {run.error}"
        if run.timed_out:
            return False, run.output.strip()[-OUTPUT_TAIL:] + f"\nlas pruebas pasaron de {TEST_TIMEOUT_S} s"
        return self._judge(run.returncode, run.output.strip())

    @staticmethod
    def _judge(returncode, output) -> tuple[bool, str]:
        if returncode == PYTEST_NO_TESTS:
            return False, output[-OUTPUT_TAIL:] + "\nNo hay pruebas: cada paso necesita al menos una prueba que pase."
        return returncode == 0, output[-OUTPUT_TAIL:]

    # ------------------------------------------------------------ un paso

    def _attempt(self, plan: Plan, index: int, hints: list) -> tuple[bool, str]:
        if self.builder_calls >= self.max_builder_calls:
            raise TopeAlcanzado()

        self.builder_calls += 1
        self.tests_denied, self._untested, self._written = False, [], {}
        notes = read_notes(self.sandbox)         # antes de las pruebas: lo que ellas le escriban no cuenta
        step = plan.pasos[index]
        context = Context(plan.tarea, step.texto, index + 1, plan.render(), read_notes(self.sandbox),
                          self.snapshot(), list(hints), self.builder_calls)

        try:
            try:
                edits = self.builder(context) or []
            except Exception as error:   # el modelo o su adaptador fallaron: es un intento fallido
                raise StepFailed(f"el constructor falló: {type(error).__name__}: {str(error)[:200]}")
            if not edits:
                raise StepFailed("el constructor no propuso ningún cambio")
            before = self._python_sources()
            for edit in edits:
                self._write(edit)
                self._untested.append(one_line(edit.path))
            self._check_kept(before, f"{plan.tarea}\n{step.texto}")
            ok, output = self.run_tests()
            if ok:
                self._check_untouched()
                step.estado = HECHO
                plan.save(self.sandbox)
                only = [*(path for path, _ in self._written.values()), PLAN_NAME]
                commit = self._commit(f"M paso {index + 1}: {one_line(step.texto)[:60]}", only)
        except StepFailed as error:
            step.estado = PENDIENTE
            ok, output = False, str(error)

        if ok:
            self._revert(notes)                  # fuera lo que las pruebas hayan dejado
            self.history.append((index + 1, "hecho", commit))
            self.log(f"Paso {index + 1} hecho ({commit}).")
            return True, output

        self._revert(notes)
        add_note(self.sandbox, f"## Paso {index + 1}, intento {self.builder_calls}: falló\n{output}")
        self.history.append((index + 1, "falló", output))
        self.log(f"Paso {index + 1}: falló el intento ({self._last_line(output)}).")
        if self.tests_denied:
            raise PruebasNegadas(output)
        return False, output

    def _step(self, plan: Plan, index: int) -> bool:
        hints, output = [], ""

        for retry in range(RETRIES):
            if retry:
                self.help_used.append("reintento")
            ok, output = self._attempt(plan, index, hints)
            if ok:
                return True
            hints = hints + [f"Falló el intento anterior: {self._last_line(output)}"]

        step = plan.pasos[index]

        if self.library:
            found = self.library(step.texto, output)
            if found:
                self.help_used.append("biblioteca")
                add_note(self.sandbox, f"## Paso {index + 1}: biblioteca\n{found}")
                ok, output = self._attempt(plan, index, hints + [f"De la biblioteca: {found}"])
                if ok:
                    return True

        if self.splitter and not step.hijo:
            parts = [p for p in (self.splitter(step.texto, output) or []) if p.strip()]
            if len(parts) >= 2:
                self.help_used.append("dividir")
                plan.pasos[index:index + 1] = [Step(p, hijo=True) for p in parts]
                plan.save(self.sandbox)
                add_note(self.sandbox, f"## Paso {index + 1} dividido en {len(parts)}")
                return self._step(plan, index)

        if self.strong:
            notes = read_notes(self.sandbox)
            request = Request("proveedor", "enviar", self.strong_name, origen="M", etiquetas=frozenset({"proyecto"}),
                              detalle=f"Saldrían el paso, la salida de pytest ({len(output)} caracteres) y "
                                      f"NOTAS.md ({len(notes)} caracteres).")
            if self.engine.authorize(request, self.ask).permitido:
                advice = self.strong(step.texto, output, notes)
                if advice:
                    self.help_used.append("fuerte")
                    add_note(self.sandbox, f"## Paso {index + 1}: {self.strong_name}\n{advice}")
                    ok, output = self._attempt(plan, index, hints + [f"Del {self.strong_name}: {advice}"])
                    if ok:
                        return True

        plan.pasos[index].estado, plan.pasos[index].motivo = PARADO, "escalera agotada"
        plan.save(self.sandbox)
        return False

    # ------------------------------------------------------------ la tarea

    def _plan_steps(self, tarea):
        if not self.planner:
            return None
        if not self.planner_local:
            request = Request("proveedor", "enviar", self.planner_name, origen="M",
                              etiquetas=frozenset({"proyecto"}), detalle=f"Saldría la tarea ({len(tarea)} caracteres).")
            if not self.engine.authorize(request, self.ask).permitido:
                return None
        return self.planner(tarea)

    def run(self, titulo: str, tarea: str, pasos=None, files=None) -> MarathonResult:
        plan = Plan(titulo, tarea)
        try:
            self.prepare(files)
            # Una corrida cortada a medias (una pregunta sin responder, Ctrl+C, un cierre) pudo dejar archivos
            # sin probar o un PLAN.md cambiado: se vuelve al último commit ANTES de leer el plan.
            if self.head() != EMPTY_TREE:
                self._revert()
            loaded = Plan.load(self.sandbox)

            if loaded is None or not loaded.pasos:
                steps = pasos or self._plan_steps(tarea)
                if not steps:
                    return self._finish(plan, "error", "sin pasos: falta el plan (o el permiso para planear)")
                plan.pasos = [Step(s) for s in steps]
                plan.save(self.sandbox)
                self._commit("M: plan", [PLAN_NAME])
            else:
                plan = loaded
                if pasos and [s.texto for s in plan.pasos if not s.hijo] != [one_line(p) for p in pasos]:
                    self.log("Retomo el PLAN.md que ya estaba; los pasos nuevos no se usan.")
                for step in plan.pasos:
                    if step.estado == PARADO:
                        step.estado, step.motivo = PENDIENTE, ""

            while (index := plan.next_pending()) is not None:
                if not self._step(plan, index):
                    return self._finish(plan, "escalera_agotada", f"paré en el paso {index + 1}")

            (self.sandbox / PLAN_NAME).unlink(missing_ok=True)
            (self.sandbox / NOTES_NAME).unlink(missing_ok=True)
            self._commit("M: tarea terminada (sin PLAN.md ni NOTAS.md)", [PLAN_NAME])
        except TopeAlcanzado:
            plan.save(self.sandbox)
            return self._finish(plan, "tope_pasos", f"llegué al tope de {self.max_builder_calls} intentos")
        except PruebasNegadas as error:
            plan.save(self.sandbox)
            return self._finish(plan, "permiso_negado", self._last_line(str(error)))
        except (StepFailed, ValueError) as error:
            return self._finish(plan, "error", str(error))

        return self._finish(plan, "exito", "todos los pasos pasan las pruebas")

    def _finish(self, plan: Plan, reason: str, message: str) -> MarathonResult:
        done = [s.texto for s in plan.pasos if s.estado == HECHO]
        result = MarathonResult(
            exito=reason == "exito", pasos_ok=len(done), pasos_total=len(plan.pasos),
            ultimo_ok=done[-1] if done else None, pasos_usados=self.builder_calls, motivo_fin=reason,
            commits=list(self.commits), ayudas=list(self.help_used),
        )
        result.reporte = self.report(plan, result, message)

        if not result.exito and self.sandbox.is_dir():
            (self.sandbox / "REPORTE_M.md").write_text(result.reporte, encoding="utf-8", newline="\n")

        result.leccion = self.write_lesson(plan, result)
        return result

    def report(self, plan: Plan, result: MarathonResult, message: str) -> str:
        lines = [f"M · {one_line(plan.titulo) or 'tarea'}: {message}.",
                 f"Hasta dónde llegó: {result.pasos_ok} de {result.pasos_total} pasos "
                 f"({result.fraccion:.0%}), {result.pasos_usados} intentos, {len(result.commits)} commits."]

        for i, step in enumerate(plan.pasos, 1):
            mark = {"x": "hecho", "!": "parado", " ": "pendiente"}[step.estado]
            lines.append(f"- {i}. {one_line(step.texto)} — {mark}")

        if result.ayudas:
            lines.append("Ayudas usadas: " + ", ".join(sorted(set(result.ayudas))) + ".")

        return "\n".join(lines)

    def write_lesson(self, plan: Plan, result: MarathonResult) -> Path:
        """Hasta 20 líneas: qué se pidió, cómo terminó, qué falló y qué ayudó. Sin código."""
        def clean(text, limit):
            return one_line(text).replace("`", "")[:limit]

        failures = [f"- Paso {n}: {clean(self._last_line(why), 150)}"
                    for n, state, why in self.history if state == "falló"]
        head = [
            f"# Lección M · {clean(plan.titulo, 80) or 'tarea'}",
            f"Fecha: {datetime.now().isoformat(timespec='minutes')} · resultado: {result.motivo_fin} · "
            f"{result.pasos_ok}/{result.pasos_total} pasos · {result.pasos_usados} intentos",
            f"Tarea: {clean(plan.tarea, 200)}",
            "Pasos:",
        ]
        tail = ["Ayudas: " + ", ".join(sorted(set(result.ayudas)))] if result.ayudas else []
        room = LESSON_LINES - len(head) - len(tail) - 1
        steps = [f"- [{s.estado}] {clean(s.texto, 100)}" for s in plan.pasos]
        steps_room = max(1, room // 2 if failures else room)
        if len(steps) > steps_room:
            steps = steps[:steps_room - 1] + [f"- … y {len(steps) - steps_room + 1} pasos más"]
        failure_lines = (["Fallos:", *failures] if failures else ["Sin fallos."])[:max(1, room - len(steps))]
        lines = [*head, *steps, *failure_lines, *tail][:LESSON_LINES]

        self.lessons_dir.mkdir(parents=True, exist_ok=True)
        slug = "".join(c if c.isalnum() else "_" for c in clean(plan.titulo, 40).lower()).strip("_")
        path = self.lessons_dir / f"{datetime.now():%Y%m%d_%H%M%S}_{slug or 'tarea'}.md"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        return path

    @staticmethod
    def _last_line(text: str) -> str:
        lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
        return lines[-1][:200] if lines else "sin salida"
