"""Vigía de repos (2.x): revisa repos de una lista, resume qué cambió, lo audita y PROPONE qué adaptar. Nunca aplica.

Funciones puras sobre un `git` inyectado (`git(args, cwd) -> str`); no hay git real aquí. Reglas (2x_DISENO.md, sección 2):
- La copia de `C:\\archivo_repos` no se toca: de ella solo se LEE la URL del remoto y el commit de partida (con un lector
  que se inyecta). Lo que se trae va a un repo bare PROPIO en `data/vigia/<id>.git`, en `refs/vigia/<fecha>/…`: nada se
  sobrescribe, y si el origen borra una rama o reescribe su historia, lo anterior sigue ahí.
- Solo `fetch`, y leer (`rev-list`, `diff`, `log`, `show`, `fsck`). Nunca pull, merge, checkout, submodule, worktree,
  prune, gc, push ni `remote update`. El git va con protocolos limitados a https, sin hooks, sin ayudantes de
  credenciales y sin redirecciones.
- Nivel Red: pregunta cada vez, prohibido en modo local y sin nadie presente (un fetch programado sería red sin «sí»).
- AGPL, GPL o licencia desconocida: solo se describe la idea; no hay parche ni se copia código.
- `aplicar` no existe aquí: aplicar es otra pieza, con su rama, su pytest preguntado y tu «sí» cada vez.
"""
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from core.aprendizaje.verificacion import es_inyeccion
from core.atomic_write import write_json_atomic
from core.permissions import RED, Request
from core.web.transporte import servidor_privado
from core.x2 import auditoria_cli as aud
from core.x2.comun import MODO_LOCAL, modo, puerta

ID_VALIDO = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")
LECTURA = {"rev-list", "diff", "log", "show", "cat-file", "fsck", "for-each-ref", "rev-parse", "show-ref", "config"}
ESCRITURA_PROPIA = {"init", "fetch"}
PROHIBIDOS = {"pull", "merge", "checkout", "switch", "submodule", "worktree", "gc", "prune", "push", "remote", "reset",
              "clean", "rebase", "cherry-pick", "apply", "am", "restore", "update-ref", "branch", "tag", "clone"}
OPCIONES_PROHIBIDAS = ("--prune", "--force", "-f", "--recurse-submodules=yes", "--upload-pack", "--exec", "--ext-diff", "--textconv", "--output")
GLOBALES = ["-c", "protocol.allow=never", "-c", "protocol.https.allow=always", "-c", "core.hooksPath=NUL",
            "-c", "core.fsmonitor=false", "-c", "http.followRedirects=false", "-c", "credential.helper=",
            "-c", "gc.auto=0", "-c", "fetch.fsckObjects=true", "-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=30"]
TOPE_PROPUESTAS = 20
MAX_REPOS = 30
MAX_ARCHIVOS = 2000                # de un resumen; más allá, el resumen sale «desconocido»
MAX_HALLAZGOS = 500
COMMIT_VALIDO = re.compile(r"^[0-9a-f]{7,40}$")
RAMA_VALIDA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,100}$")


def nombre_seguro(nombre) -> str:
    """Un nombre de archivo del repo vigilado como texto plano: sin controles, corto, y vacío si parece una orden."""
    limpio = "".join(c for c in str(nombre) if c.isprintable())[:200]
    return "" if es_inyeccion(limpio) else limpio
SOLO_IDEA = "Licencia copyleft o desconocida: solo se describe la idea; no se genera parche ni se copia código."


class ErrorVigia(Exception):
    pass


class ErrorTope(ErrorVigia):
    """Se pasó un tope de tiempo o de tamaño (core/x2/git_real.py)."""


class GitSeguro:
    """Envuelve el git inyectado: valida cada orden antes de pasarla y le añade las opciones de seguridad."""

    def __init__(self, git, base_vigia, archivos=()):
        self.git, self.base = git, Path(base_vigia).resolve()
        self.archivos = [Path(a).resolve() for a in archivos]

    def iniciar(self):
        """Pone a cero el tiempo total, si el git inyectado lo lleva."""
        getattr(self.git, "iniciar", lambda: None)()

    def __call__(self, args, cwd) -> str:
        args, cwd = [str(a) for a in args], Path(cwd).resolve()

        if not args or args[0] in PROHIBIDOS or args[0] not in LECTURA | ESCRITURA_PROPIA:
            raise ErrorVigia(f"git {args[0] if args else ''}: no está permitido en el vigía")
        if any(a == o or a.startswith(o + "=") for a in args for o in OPCIONES_PROHIBIDAS):
            raise ErrorVigia("opción de git no permitida en el vigía")
        if args[0] == "config" and "--get" not in args:
            raise ErrorVigia("el vigía no escribe configuración")
        if self.base != cwd and self.base not in cwd.parents:
            raise ErrorVigia("git solo corre dentro de data/vigia")
        if any(a == cwd or a in cwd.parents or cwd in a.parents for a in self.archivos):
            raise ErrorVigia("git no corre en la copia de archivo ni sobre ella")

        return self.git([*GLOBALES, *args], cwd)


@dataclass
class Resumen:
    repo: str
    desde: str
    hasta: str
    commits: int = 0
    archivos: list = field(default_factory=list)
    licencia: str = "desconocida"
    licencia_cambio: bool = False
    hallazgos: list = field(default_factory=list)
    mensajes_con_ordenes: int = 0
    incompleto: str = ""

    @property
    def estado(self) -> str:
        return "desconocido" if self.incompleto else ("con_hallazgos" if self.hallazgos else "limpio")


def url_valida(url: str, resolver=None) -> str:
    try:
        partes = urlsplit(url)
    except ValueError:
        return "URL mal formada"
    if partes.scheme != "https" or not partes.hostname or partes.username or partes.password:
        return "solo https, sin usuario ni contraseña"
    if servidor_privado(partes.hostname, resolver):
        return "el servidor es de esta máquina o de tu red"
    return ""


class Vigia:
    def __init__(self, settings, engine, ask, git, base, lista, archivos=(), lector_url=None, lector_commit=None,
                 resolver=None, ahora=None):
        """base: data/vigia; lista: el JSON con los repos dados de alta; archivos: carpetas de archivo que no se tocan."""
        self.settings, self.engine, self.ask = settings, engine, ask
        self.git = GitSeguro(git, base, archivos)
        self.base, self.lista = Path(base), Path(lista)
        self.lector_url, self.lector_commit, self.resolver = lector_url, lector_commit, resolver
        self.ahora = ahora or datetime.now
        self.error = ""

    # ---- la lista
    def repos(self) -> dict:
        """Los repos dados de alta. Una lista rota se aparta a .roto (no se pisa en el siguiente alta) y queda en
        self.error; una entrada sin id o sin URL válidos se salta."""
        self.error = ""

        try:
            datos = json.loads(self.lista.read_text(encoding="utf-8-sig"))

            if not isinstance(datos, dict):
                raise ValueError("no es una lista de repos")
        except FileNotFoundError:
            return {}
        except (ValueError, RecursionError) as error:
            self._apartar(type(error).__name__)
            return {}
        except OSError as error:
            self.error = f"no pude leer {self.lista.name} ({type(error).__name__})"
            return {}

        validos = {i: d for i, d in datos.items()
                   if ID_VALIDO.match(i) and isinstance(d, dict) and isinstance(d.get("url"), str) and d["url"]}

        if len(validos) < len(datos):
            self.error = f"salté {len(datos) - len(validos)} entradas no válidas de {self.lista.name}"

        return validos

    def _apartar(self, tipo: str):
        destino, n = self.lista.with_name(self.lista.name + ".roto"), 1

        while destino.exists():
            n += 1
            destino = self.lista.with_name(f"{self.lista.name}.roto{n}")

        try:
            self.lista.replace(destino)
            self.error = f"{self.lista.name} estaba roto ({tipo}); copia en {destino.name}"
        except OSError:
            self.error = f"{self.lista.name} está roto ({tipo}) y no pude apartarlo"

    def _guardar_lista(self, datos: dict):
        self.lista.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(self.lista, datos, indent=1)

    def _bare(self, id_: str) -> Path:
        return self.base / f"{id_}.git"

    def _sin_red(self) -> str:
        """Antes de resolver ningún nombre: en modo local o sin nadie presente, ni siquiera una consulta DNS."""
        if modo(self.settings) == "local" or getattr(self.engine, "mode", "normal") == "local":
            return MODO_LOCAL
        return "sin nadie presente no salgo a la red (sin tu sí)" if self.ask is None else ""

    def _red(self, accion: str, host: str, detalle: str):
        frase = "¿Doy de alta el repo y descargo de" if accion == "alta" else "¿Descargo lo nuevo de"
        return puerta(self.settings, self.engine, Request("vigia", accion, host, nivel=RED, origen="vigia", detalle=detalle,
                                                          pregunta=f"{frase} {host}?"), self.ask, red=True)

    # ---- alta
    def alta(self, id_: str, ruta_copia, rama: str = "main") -> dict:
        """Da de alta un repo de archivo: lee su URL y su commit (sin tocarlo) y crea el bare propio. Es una descarga: pregunta."""
        if not ID_VALIDO.match(id_ or ""):
            return {"ok": False, "motivo": "el id debe ser minúsculas, números, guion y guion bajo"}
        repos = self.repos()

        if self.error and not repos:
            return {"ok": False, "motivo": self.error}
        if id_ in repos:
            return {"ok": False, "motivo": "ya está en la lista"}
        if len(repos) >= MAX_REPOS:
            return {"ok": False, "motivo": f"ya hay {MAX_REPOS} repos vigilados: quita alguno de la lista"}

        if (corte := self._sin_red()):
            return {"ok": False, "motivo": corte}

        url = self.lector_url(ruta_copia)
        problema = url_valida(url, self.resolver)
        if problema:
            return {"ok": False, "motivo": problema}

        paso = self._red("alta", urlsplit(url).hostname, f"Doy de alta «{id_}» y lo traeré de {url} a un repo propio. "
                                                         "Tu copia de archivo no se toca. El primer fetch es una descarga.")
        if not paso:
            return {"ok": False, "motivo": paso.motivo or "sin tu sí"}

        self.base.mkdir(parents=True, exist_ok=True)
        self.git.iniciar()
        try:
            self.git(["init", "--bare", self._bare(id_).name], self.base)
        except ErrorVigia as error:
            return {"ok": False, "motivo": str(error)}
        datos = self.repos()
        datos[id_] = {"url": url, "commit_base": self._commit_valido(self.lector_commit(ruta_copia) if self.lector_commit else ""),
                      "rama": rama if RAMA_VALIDA.match(str(rama)) else "main",
                      "alta": self.ahora().isoformat(timespec="seconds")}
        self._guardar_lista(datos)
        return {"ok": True, "url": url}

    @staticmethod
    def _commit_valido(valor) -> str:
        valor = str(valor or "").strip().lower()
        return valor if COMMIT_VALIDO.match(valor) else ""

    # ---- revisar
    def revisar(self, id_: str, ruta_copia=None, rama: str | None = None) -> Resumen | dict:
        """Trae lo nuevo a refs/vigia/<fecha>/ y lo resume. Una URL que cambió en la copia no se sigue: se avisa."""
        entrada = self.repos().get(id_)
        if not entrada:
            return {"ok": False, "motivo": "no está en la lista"}

        if ruta_copia is not None and self.lector_url and self.lector_url(ruta_copia) != entrada["url"]:
            return {"ok": False, "motivo": "la URL del remoto cambió en la copia: no la sigo; dilo y la vuelvo a dar de alta"}

        rama = rama or entrada.get("rama") or "main"

        if not RAMA_VALIDA.match(str(rama)):
            return {"ok": False, "motivo": "nombre de rama no válido"}
        if (corte := self._sin_red()):
            return {"ok": False, "motivo": corte}
        problema = url_valida(entrada["url"], self.resolver)
        if problema:
            return {"ok": False, "motivo": f"la URL guardada ya no vale: {problema}"}

        paso = self._red("revisar", urlsplit(entrada["url"]).hostname,
                         f"Reviso «{id_}»: fetch de {entrada['url']} a data/vigia (se corta si va muy lento). Nada se aplica.")
        if not paso:
            return {"ok": False, "motivo": paso.motivo or "sin tu sí"}

        carpeta, fecha = self._bare(id_), self.ahora().strftime("%Y%m%d-%H%M%S")
        destino = f"refs/vigia/{fecha}/{rama}"
        self.git.iniciar()
        try:
            self.git(["fetch", "--no-tags", "--no-recurse-submodules", entrada["url"], f"+refs/heads/{rama}:{destino}"], carpeta)
        except ErrorVigia as error:
            return {"ok": False, "motivo": f"{error}: revisión incompleta, no es «sin cambios»"}
        resumen = Resumen(id_, self._commit_valido(entrada.get("commit_base", "")), destino)

        try:
            self.git(["fsck", "--no-dangling"], carpeta)
            desde = resumen.desde
            rango = f"{desde}..{destino}" if desde else destino
            resumen.commits = int(self.git(["rev-list", "--count", rango], carpeta).strip() or 0)
            for fila in self.git(["diff", "--numstat", "--no-ext-diff", "--no-textconv", desde or destino, destino], carpeta).splitlines():
                nombre = nombre_seguro(fila.split("\t")[-1])
                if nombre and len(resumen.archivos) >= MAX_ARCHIVOS:
                    resumen.incompleto = f"cambiaron más de {MAX_ARCHIVOS} archivos: no los miré todos"
                    break
                if nombre:
                    resumen.archivos.append(nombre)
                else:
                    resumen.mensajes_con_ordenes += 1
            for mensaje in self.git(["log", "--format=%s", rango], carpeta).splitlines():
                resumen.mensajes_con_ordenes += 1 if es_inyeccion(mensaje) else 0
            resumen.licencia = self._licencia(destino, carpeta)
            if desde:
                resumen.licencia_cambio = resumen.licencia != self._licencia(desde, carpeta)
            cambios = self.git(["diff", "-U0", "--no-ext-diff", "--no-textconv", desde or destino, destino], carpeta)
            archivo = ""
            for linea in cambios.splitlines():
                if linea.startswith("+++ b/"):
                    archivo = nombre_seguro(linea[6:])
                elif linea.startswith("+") and not linea.startswith("+++"):
                    for categoria, severidad, patron in aud.PATRONES:
                        if len(resumen.hallazgos) < MAX_HALLAZGOS and patron.search(linea[:aud.MAX_LINEA]):
                            resumen.hallazgos.append(aud.Hallazgo(categoria, severidad, archivo, 0))
        except (ErrorVigia, ValueError, OSError) as error:
            resumen.incompleto = f"no pude leer todo ({error}): no es «sin cambios», es «desconocido»"
        return resumen

    def _licencia(self, commit: str, carpeta) -> str:
        """Sin archivo LICENSE git falla: es «desconocida», no un resumen a medias. Un tope sí corta."""
        try:
            return aud.licencia_de(self.git(["show", f"{commit}:LICENSE"], carpeta))
        except ErrorTope:
            raise
        except ErrorVigia:
            return aud.licencia_de("")


def proponer(resumen: Resumen) -> list:
    """Texto: qué cambió y qué podría servirle a Asia. Nunca un parche. Con licencia copyleft o desconocida, solo la idea."""
    lineas = [f"{resumen.repo}: {resumen.commits} commits y {len(resumen.archivos)} archivos cambiados "
              f"(licencia {resumen.licencia}{', CAMBIÓ' if resumen.licencia_cambio else ''})."]
    if resumen.incompleto:
        lineas.append(resumen.incompleto)
    if resumen.mensajes_con_ordenes:
        lineas.append(f"{resumen.mensajes_con_ordenes} mensajes de commit parecen órdenes para un asistente: se ignoran.")
    solo_idea = resumen.licencia in aud.COPYLEFT or resumen.licencia == "desconocida"
    for archivo in resumen.archivos[:TOPE_PROPUESTAS]:
        lineas.append(f"- Mirar {archivo}" + (": describir la idea, sin copiar código." if solo_idea else ": ver si se adapta."))
    if solo_idea:
        lineas.append(SOLO_IDEA)
    lineas.append("Esto es una propuesta. Aplicar es aparte, con tu «sí» cada vez; el vigía nunca aplica ni copia.")
    return lineas


def informe(resumen: Resumen) -> str:
    cuentas = {}
    for h in resumen.hallazgos:
        cuentas[h.categoria] = cuentas.get(h.categoria, 0) + 1
    return "\n".join([f"# Vigía · {resumen.repo}", f"Estado: **{resumen.estado}**",
                      f"Hallazgos en lo nuevo: {', '.join(f'{k} {v}' for k, v in sorted(cuentas.items())) or 'ninguno'}",
                      "", *proponer(resumen),
                      "", "No hallar nada no prueba que sea seguro. No se ejecutó nada del repo vigilado."]) + "\n"
