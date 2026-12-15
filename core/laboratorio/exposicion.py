"""Auditoría de lo que git sigue (decisión R3; idea y chequeos del parche 3 de rea).

Dos partes, y las dos tienen que completarse para poder decir "limpio":

- el disco: los archivos que git sigue, como están ahora;
- lo pendiente de subir: CADA commit de origin/main..main (no solo el resultado final: un secreto que se
  añadió y se borró después sigue viajando en el commit), con su mensaje. Si no se puede saber qué falta
  por subir, esa parte es "desconocido".

Solo lee. git corre sin hooks, sin fsmonitor, sin objetos de reemplazo, sin traer objetos que falten y sin
ningún protocolo de red, y pasa por el motor de permisos como los demás analizadores. No consulta el
remoto: origin/main es lo que git sabía en tu último fetch o push. Nunca copia el valor de un secreto, y lo
que por su nombre es un .env, una llave o un dato personal ni siquiera se abre.
"""
import fnmatch
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from core import programas
from core.laboratorio.adaptadores import ALTA, BAJA, DESCONOCIDO, MEDIA, Adaptador, _nada, hallazgo
from core.permissions.engine import SECRET_NAMES
from core.permissions.rules import Request
from core.secrets_filter import PATTERNS, PERSONALES as DATOS_PERSONALES
from tools.sandbox import minimal_env

NOMBRE = "exposicion"
# Lo que se enseña en la pregunta de la corrida y lo que cubre su "sí". Sin la palabra de subir: el motor
# tomaría "git … push" por un push y lo prohibiría.
COMANDO = ("git en solo lectura (ls-files, rev-parse, rev-list, diff-tree, cat-file), sin hooks ni fsmonitor: "
           "archivos que git sigue y commits de origin/main..main")
REMOTO, LOCAL = "refs/remotes/origin/main", "refs/heads/main"
MAX_BYTES_TEXTO = 1024 * 1024
MAX_COMMITS, MAX_BLOBS = 300, 3000
SEGUNDOS = 60
# Los patrones genéricos (.env, "contraseña") dan falsos positivos en código (API_KEY = os.environ[...]).
GENERICOS = {"variable secreta (.env)", "contraseña"}
# Tampoco los datos de una persona (tarjetas, PIN, códigos): en un repo son casi siempre datos de prueba.
PATRONES = [(tipo, rx) for tipo, rx in PATTERNS if tipo not in GENERICOS | DATOS_PERSONALES]
ENV_DE_EJEMPLO = {".env.example", ".env.sample", ".env.template"}
LLAVES = (*(p for p in SECRET_NAMES if not p.startswith(".env")), "*.keystore", "*.jks")
PERSONALES = ("memory/*.json", "logs/*", "config/settings.json", "data/*")
MARCAS = ("lab: permitido", "gitleaks:allow", "pragma: allowlist secret")
CHEQUEOS = {
    "exposicion.env": (ALTA, "archivo .env en git: quítalo con git rm --cached y cambia sus claves"),
    "exposicion.llave": (ALTA, "archivo de llaves o credenciales en git: quítalo y genera unas nuevas"),
    "exposicion.secreto": (ALTA, "secreto en un archivo de texto: muévelo a una variable de entorno y cámbialo"),
    "exposicion.datos_personales": (ALTA, "datos personales de Asia en git: git rm --cached y a .gitignore"),
    "exposicion.ignorado_seguido": (MEDIA, "git sigue un archivo que .gitignore excluye"),
    "exposicion.binario_grande": (BAJA, "binario o archivo de más de 1 MB en git: su contenido no se revisó"),
}
ENLACE, SUBMODULO = "120000", "160000"
# GIT_NO_LAZY_FETCH (no traer objetos que falten, lo que podría ejecutar el transporte que diga el repo) existe
# desde 2.44.
GIT_MINIMO = (2, 44)
PROTOCOLOS = ("ext", "file", "ssh", "git", "http", "https", "ftp", "ftps")
# Dos separadores al principio, de cualquier tipo y mezclados ("//x", "\\\\x", "/\\x"): Windows lo abre como una
# ruta de red.
DE_RED = re.compile(r"[\\/]{2}")


class ErrorGit(Exception):
    """git no respondió. El mensaje dice qué orden falló, sin su salida."""


def programa_git(repo=None) -> str | None:
    """git.exe por las carpetas ABSOLUTAS del PATH, nunca uno de dentro del repo auditado (un git.bat tampoco
    vale)."""
    return programas.git(evitar=repo)


def _de_red(valor: str) -> bool:
    return bool(DE_RED.match(valor.strip().removeprefix(":(optional)")))


def claves_de(repo: Path, archivo: Path) -> list:
    """[(clave, valor)] como los lee git, solo de ese archivo: sin seguir includes y sin abrir el repo (git
    corre en una carpeta temporal). Así las comillas, los escapes y las líneas partidas no esconden nada."""
    datos = _lanzar(repo, ["config", "--file", str(archivo.absolute()), "--no-includes", "--list", "-z"])
    return [tuple(entrada.partition("\n")[::2]) for entrada in _texto(datos).split("\0") if entrada]


def configuracion_peligrosa(repo: Path) -> str:
    """"" si se puede lanzar git en el repo; si no, por qué. Se mira antes de abrirlo: git lee su configuración
    al arrancar, y una ruta de red en ella (o en sus alternates) contactaría otra máquina sin preguntar. Vale
    para cualquier clave, no solo para las que se sabe que git abre."""
    marca = Path(repo) / ".git"

    try:
        gitdir = marca
        if marca.is_file():
            destino = marca.read_text(encoding="utf-8", errors="replace").removeprefix("gitdir:").strip()
            if _de_red(destino):
                return "su .git apunta a una ruta de red"
            gitdir = Path(destino) if os.path.isabs(destino) else Path(repo) / destino

        carpetas = [gitdir]
        comun = gitdir / "commondir"
        if comun.is_file():
            destino = comun.read_text(encoding="utf-8", errors="replace").strip()
            if _de_red(destino):
                return "su .git apunta a una ruta de red"
            carpetas.append(Path(destino) if os.path.isabs(destino) else gitdir / destino)

        # Primero lo que se ve sin lanzar nada.
        for carpeta in carpetas:
            for nombre in ("alternates", "http-alternates"):
                archivo = carpeta / "objects" / "info" / nombre
                if archivo.is_file() and archivo.read_text(encoding="utf-8", errors="replace").strip():
                    return "usa objetos de otra carpeta (alternates)"

        for carpeta in carpetas:
            for nombre in ("config", "config.worktree"):
                archivo = carpeta / nombre
                if not archivo.is_file():
                    continue
                claves = claves_de(repo, archivo)
                if any(clave.startswith(("include.", "includeif.")) for clave, _ in claves):
                    return "su configuración de git incluye otros archivos, que no reviso"
                if any(_de_red(valor) for _, valor in claves):
                    return "su configuración de git tiene una ruta de red"
    except (OSError, ErrorGit):
        return "no pude leer su configuración de git"

    return ""


def _lanzar(repo: Path, argumentos: list, en_el_repo: bool = False) -> bytes:
    """git con todo lo que lo hace de solo lectura. en_el_repo: abre ese repo y ninguno más; si no, corre en
    una carpeta temporal sin abrir ninguno."""
    programa = programa_git(repo)

    if not programa:
        raise ErrorGit("git no está disponible")

    with tempfile.TemporaryDirectory(prefix="asia_lab_git_") as temporal:
        env = minimal_env(Path(temporal))
        env["PATH"] = os.pathsep.join([env.get("PATH", ""), str(Path(programa).parent)])
        env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1",
                   GIT_OPTIONAL_LOCKS="0", GIT_CONFIG_NOSYSTEM="1")

        if en_el_repo:
            # Fijos: git no busca un .git en las carpetas de arriba (su configuración no la ha revisado nadie).
            env.update(GIT_DIR=str(Path(repo) / ".git"), GIT_WORK_TREE=str(repo),
                       GIT_CEILING_DIRECTORIES=str(Path(repo).parent))
        else:
            env["GIT_CEILING_DIRECTORIES"] = str(Path(temporal).resolve().parent)

        orden = [programa, "--no-pager", "--no-replace-objects", "-c", f"core.hooksPath={os.devnull}",
                 "-c", "core.fsmonitor=false", "-c", "diff.external=", "-c", "protocol.allow=never",
                 # Uno por uno: un protocol.<x>.allow en la configuración del repo gana al general.
                 *(parte for nombre in PROTOCOLOS for parte in ("-c", f"protocol.{nombre}.allow=never")),
                 "-C", str(repo) if en_el_repo else temporal, *argumentos]

        try:
            hecho = subprocess.run(orden, capture_output=True, env=env, stdin=subprocess.DEVNULL, timeout=SEGUNDOS)
        except (OSError, subprocess.TimeoutExpired):
            raise ErrorGit(f"git {argumentos[0]} no respondió") from None

    if hecho.returncode != 0:
        raise ErrorGit(f"git {argumentos[0]} falló")

    return hecho.stdout


def git(repo: Path, *args) -> bytes:
    return _lanzar(repo, list(args), en_el_repo=True)


def _texto(datos: bytes) -> str:
    return datos.decode("utf-8", errors="replace")


def _coincide(ruta: str, patrones) -> bool:
    ruta = ruta.lower()
    nombre = PurePosixPath(ruta).name
    return any(fnmatch.fnmatchcase(ruta, p) or fnmatch.fnmatchcase(nombre, p) for p in patrones)


def por_nombre(ruta: str) -> list:
    """Los chequeos que dispara la ruta sola."""
    nombre = PurePosixPath(ruta).name.lower()
    hallados = []

    if (nombre == ".env" or nombre.startswith(".env.")) and nombre not in ENV_DE_EJEMPLO:
        hallados.append("exposicion.env")
    if _coincide(ruta, LLAVES):
        hallados.append("exposicion.llave")
    if _coincide(ruta, PERSONALES):
        hallados.append("exposicion.datos_personales")

    return hallados


@dataclass
class _Auditoria:
    repo: Path
    hallazgos: list
    permitidas: int = 0          # líneas con una marca de "secreto falso a propósito"
    puerta: bool = False         # para la puerta del MCP de git (puerta_git), no para el informe

    def anotar(self, chequeo, ruta, linea=0, extra="", donde=""):
        severidad, mensaje = CHEQUEOS[chequeo]
        texto = (f"{mensaje} ({extra})" if extra else mensaje) + (f" [{donde}]" if donde else "")
        self.hallazgos.append(hallazgo(NOMBRE, severidad, ruta, linea, chequeo, texto))

    def contenido(self, ruta: str, datos: bytes, donde=""):
        if b"\x00" in datos[:8192]:
            # git_show y git_diff no enseñan el contenido de un binario ("Binary files differ"): la puerta no lo cuenta.
            if not self.puerta:
                self.anotar("exposicion.binario_grande", ruta, extra="binario", donde=donde)
            return

        self.secretos(ruta, _texto(datos), donde)

    def secretos(self, ruta: str, texto: str, donde=""):
        lineas = texto.split("\n")

        for tipo, patron in PATRONES:
            for hallado in patron.finditer(texto):
                numero = texto.count("\n", 0, hallado.start()) + 1

                # En la puerta, el repo no calla a la auditoría (como en la decisión 2): git_show enseña esa línea.
                if not self.puerta and any(marca in lineas[numero - 1] for marca in MARCAS):
                    self.permitidas += 1
                    continue

                self.anotar("exposicion.secreto", ruta, numero, f"posible {tipo}", donde)

    # ------------------------------------------------------------ el disco

    def disco(self) -> tuple:
        """(archivos seguidos, cuántos no se pudieron leer)."""
        entradas = {}

        for fila in _texto(git(self.repo, "ls-files", "-z", "-s")).split("\0"):
            if fila:
                datos, ruta = fila.split("\t", 1)
                entradas[ruta] = datos.split()[0]

        ignorados = set(_texto(git(self.repo, "ls-files", "-z", "--cached", "--ignored",
                                   "--exclude-standard")).split("\0"))
        sin_leer = 0

        for ruta, modo in entradas.items():
            nombres = por_nombre(ruta)

            for chequeo in nombres:
                self.anotar(chequeo, ruta)
            if ruta in ignorados:
                self.anotar("exposicion.ignorado_seguido", ruta)
            # Un secreto reconocido por su nombre no se abre; de un enlace o un submódulo no hay contenido propio.
            if nombres or modo in (ENLACE, SUBMODULO):
                continue

            archivo = self.repo / ruta

            try:
                if not os.path.lexists(archivo):
                    continue                       # borrado en disco: lo que se suba sale en los commits
                if archivo.is_symlink() or not archivo.resolve().is_relative_to(self.repo):
                    sin_leer += 1                  # un enlace podría llevar fuera del repo: no se sigue
                    continue
                tamano = archivo.stat().st_size
                if tamano > MAX_BYTES_TEXTO:
                    self.anotar("exposicion.binario_grande", ruta, extra=f"{tamano // 1024} KB")
                    continue
                self.contenido(ruta, archivo.read_bytes())
            except OSError:
                sin_leer += 1

        return len(entradas), sin_leer

    # ------------------------------------------------------------ lo pendiente de subir

    def commits_pendientes(self) -> list:
        if _texto(git(self.repo, "rev-parse", "--is-shallow-repository")).strip() != "false":
            raise ErrorGit("el repositorio es superficial (shallow)")

        if self.puerta:
            # git_log y git_show llegan a cualquier rama, etiqueta o stash: todo lo alcanzable que no esté en
            # origin/main (sin origin/main no se ha subido nada: todo), con los mismos topes.
            try:
                git(self.repo, "rev-parse", "--verify", "--quiet", REMOTO + "^{commit}")
                hasta = ["--not", REMOTO]
            except ErrorGit:
                hasta = []
            return _texto(git(self.repo, "rev-list", "--reverse", "--all", *hasta, "--")).split()

        for referencia in (REMOTO, LOCAL):
            try:
                git(self.repo, "rev-parse", "--verify", "--quiet", referencia + "^{commit}")
            except ErrorGit:
                raise ErrorGit(f"no existe {referencia.split('/', 2)[2]}") from None

        return _texto(git(self.repo, "rev-list", "--reverse", f"{REMOTO}..{LOCAL}", "--")).split()

    def pendientes(self, commits: list):
        vistos, anotados, leidos = set(), set(), 0

        for sha in commits:
            donde = f"commit {sha[:8]}, pendiente de subir"
            self.secretos("(mensaje del commit)", _texto(git(self.repo, "cat-file", "commit", sha)), donde)
            # -m: en una fusión, contra cada padre. --root: también un commit sin padres.
            campos = _texto(git(self.repo, "diff-tree", "-r", "-m", "--root", "--no-commit-id", "--no-renames",
                                "--no-ext-diff", "--no-textconv", "-z", sha)).split("\0")

            for cabecera, ruta in zip(campos[::2], campos[1::2]):
                partes = cabecera.lstrip(":").split()

                if len(partes) < 5 or partes[4].startswith("D") or partes[1] == SUBMODULO:
                    continue

                modo, blob = partes[1], partes[3]
                nombres = por_nombre(ruta)

                for chequeo in nombres:
                    if (chequeo, ruta) not in anotados:
                        anotados.add((chequeo, ruta))
                        self.anotar(chequeo, ruta, donde=donde)
                if nombres or modo == ENLACE or (ruta, blob) in vistos:
                    continue

                vistos.add((ruta, blob))
                leidos += 1

                if leidos > MAX_BLOBS:
                    raise ErrorGit(f"lo pendiente pasa de {MAX_BLOBS} versiones de archivos")

                tamano = int(git(self.repo, "cat-file", "-s", blob).strip())

                if tamano > MAX_BYTES_TEXTO:
                    self.anotar("exposicion.binario_grande", ruta, extra=f"{tamano // 1024} KB", donde=donde)
                    continue

                self.contenido(ruta, git(self.repo, "cat-file", "blob", blob), donde)

    def historial_por_nombre(self):
        """Para la puerta: el nombre de cada archivo de cualquier commit (todas las ramas, etiquetas, stash y
        reflog, también antes de origin/main). Solo nombres, sin abrir nada: un solo git, sin tope."""
        anotados = {(h.codigo, h.archivo) for h in self.hallazgos}
        salida = _texto(git(self.repo, "log", "--all", "--reflog", "--format=", "--name-only", "--no-renames",
                            "--diff-merges=separate", "--no-show-signature", "--no-ext-diff", "--no-textconv", "-z"))

        for ruta in dict.fromkeys(r.strip("\n") for r in salida.split("\0")):
            for chequeo in por_nombre(ruta) if ruta else ():
                if (chequeo, ruta) not in anotados:
                    anotados.add((chequeo, ruta))
                    self.anotar(chequeo, ruta, donde="en el historial")


def auditar(repo: Path, puerta: bool = False) -> tuple:
    """(hallazgos, nota, alcance). nota: "" si las dos partes se completaron; si no, "desconocido: …" (o, si
    ni siquiera es un repositorio, por qué no se evaluó)."""
    repo = Path(repo).resolve()

    # Sin .git propio no se lanza nada: git subiría a buscarlo y cargaría una configuración sin revisar.
    if not os.path.lexists(repo / ".git"):
        return [], "no evaluado: la carpeta no es la raíz de un repositorio git (no tiene .git propio)", ""

    peligro = configuracion_peligrosa(repo)

    if peligro:
        return [], f"no evaluado: no lanzo git aquí, {peligro}", ""

    try:
        version = re.search(r"(\d+)\.(\d+)", _texto(git(repo, "version")))

        if not version or (int(version[1]), int(version[2])) < GIT_MINIMO:
            return [], f"no evaluado: hace falta git {GIT_MINIMO[0]}.{GIT_MINIMO[1]} o posterior", ""

        raiz = Path(_texto(git(repo, "rev-parse", "--show-toplevel")).strip()).resolve()
    except ErrorGit as error:
        return [], f"no evaluado: no es un repositorio git o git no responde ({error})", ""

    if os.path.normcase(str(raiz)) != os.path.normcase(str(repo)):
        return [], "no evaluado: la carpeta no es la raíz de su repositorio git", ""

    auditoria = _Auditoria(repo, [], puerta=puerta)
    revisado, dudas = [], []

    try:
        total, sin_leer = auditoria.disco()
        revisado.append(f"{total} archivo(s) que git sigue, como están en disco")
        if sin_leer:
            dudas.append(f"no pude leer {sin_leer} archivo(s) en disco (enlaces o sin acceso)")
    except (ErrorGit, ValueError) as error:
        dudas.append(f"el disco: {error}")

    try:
        commits = auditoria.commits_pendientes()
        auditoria.pendientes(commits[:MAX_COMMITS])
        if len(commits) > MAX_COMMITS:
            raise ErrorGit(f"hay {len(commits)} commits pendientes y solo revisé {MAX_COMMITS}")
        revisado.append(f"{len(commits)} commit(s) pendiente(s) de subir (origin/main..main según tu último "
                        "fetch; no consulto el remoto)")
    except (ErrorGit, ValueError) as error:
        dudas.append(f"lo pendiente de subir: {error}")

    if puerta:
        try:
            auditoria.historial_por_nombre()
        except (ErrorGit, ValueError) as error:
            dudas.append(f"el historial: {error}")

    fuera = ["el historial anterior a origin/main", "otras ramas, etiquetas y stash",
             "lo preparado sin commit que difiera del disco", "los archivos que git no sigue"]
    if auditoria.permitidas:
        fuera.append(f"{auditoria.permitidas} coincidencia(s) en líneas marcadas como permitidas")
    alcance = f"Revisé: {'; '.join(revisado) or 'nada completo'}. No revisé: {'; '.join(fuera)}."
    nota = f"{DESCONOCIDO}: {'; '.join(dudas)}" if dudas else ""
    return auditoria.hallazgos, nota, alcance


# Decisión: no conectar el MCP de git a un repo sin pasarle antes esta auditoría, ni si versiona secretos (git_show,
# git_diff y git_log enseñan cualquier archivo versionado). Niegan el paso: .env, llaves, secretos en texto (también
# en líneas marcadas como permitidas), datos personales de Asia (el modelo los leería) y un archivo de más de 1 MB
# (no se revisó y git lo enseñaría). No lo niegan un binario (git no enseña su contenido) ni un ignorado que git
# sigue (su contenido sí se revisó).
NIEGAN_LA_PUERTA = {"exposicion.env", "exposicion.llave", "exposicion.secreto", "exposicion.datos_personales",
                    "exposicion.binario_grande"}


def puerta_git(carpeta) -> str:
    """"" si el MCP de git puede trabajar sobre el repositorio de `carpeta` (git sube desde una subcarpeta hasta
    su raíz); si no, por qué: chequeo y archivo, nunca el valor, y qué hacer. Sin caché: cada llamada mira el repo
    como está (un git_add o un git_commit del propio MCP lo cambia)."""
    repo = programas.raiz_del_proyecto(carpeta)

    try:
        hallazgos, nota, _ = auditar(repo, puerta=True)
    except Exception as error:                      # un formato inesperado tampoco es "pasó"
        hallazgos, nota = [], f"{DESCONOCIDO}: la auditoría falló ({type(error).__name__})"

    if nota:
        return (f"el MCP de git no trabaja en {repo.name} sin pasar antes la auditoría de exposición, y no se "
                f"completó ({nota}). Revísalo con /laboratorio o apunta a la raíz de un repositorio con git 2.44+")

    # El mismo hallazgo en el disco y en un commit pendiente se dice una vez (el segundo lleva " [commit …]").
    unicos = {}
    for h in sorted((h for h in hallazgos if h.codigo in NIEGAN_LA_PUERTA), key=lambda h: h.mensaje):
        sitio = h.archivo + (f":{h.linea}" if h.linea else "")
        unicos.setdefault((h.codigo, sitio, h.mensaje.split(" [commit ")[0]), h.mensaje)
    malos = sorted((codigo, sitio, mensaje) for (codigo, sitio, _), mensaje in unicos.items())

    if not malos:
        return ""

    lista = "; ".join(f"{codigo.removeprefix('exposicion.')} en {archivo}: {mensaje}"
                      for codigo, archivo, mensaje in malos[:5])
    mas = f" (y {len(malos) - 5} más)" if len(malos) > 5 else ""
    return (f"el MCP de git no trabaja en {repo.name}: versiona lo que git_show, git_diff o git_log enseñarían. "
            f"{lista}{mas}. Si ya está en un commit, quitarlo del disco no basta: reescribe el historial (git "
            "filter-repo) y cambia esas claves, o usa el MCP en un repositorio sin secretos")


class AuditoriaGit(Adaptador):
    """El adaptador de la auditoría: no lanza una herramienta, pero pide al motor el mismo permiso."""

    def instalada(self, repo=None) -> bool:
        return programa_git() is not None

    def correr(self, repo: Path, engine, ask=None, timeout=None, alcances=None):
        if not self.instalada():
            return [], "no instalada (para usarla: instala git)"

        permiso = engine.authorize(Request("comando", "ejecutar", self.comando, origen="laboratorio"), ask)

        if not permiso.permitido:
            return [], f"sin permiso: {permiso.mensaje}"

        try:
            hallazgos, nota, alcance = auditar(repo)
        except Exception as error:                      # un formato inesperado no tumba el reporte
            return [], f"{DESCONOCIDO}: la auditoría falló ({type(error).__name__})"

        if alcances is not None and alcance:
            alcances[self.nombre] = alcance

        return hallazgos, nota


ADAPTADOR = AuditoriaGit(NOMBRE, COMANDO, _nada, ejecutable="git")
