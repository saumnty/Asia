"""/laboratorio artex preparar|apagar|guia|aprobar (S+, detrás de asia_2_x): deja encendido y verificado el laboratorio ARTEX + Camelot.

Los pasos NO están aquí: viven en docs/laboratorio/ARTEX_RUNBOOK.md (única fuente). Este módulo lee sus bloques ```paso …```, los
valida y los ejecuta por el motor de permisos. NO maneja la interfaz web de ARTEX: solo enciende, comprueba y apaga.

- SIMULADO por defecto: sin `asia_2_x` o sin `"laboratorio_artex_2x": {"real": true}` en tu settings.json, solo imprime lo que haría.
- ARTEX es AGPL-3.0 y servicio aparte: Asia lanza sus contenedores y nada más; su código no se lee ni se copia aquí.
- Las claves de nube (Gemini, Claude…) no las guarda Asia: se ponen en la IU de ARTEX. A los procesos hijos se les quitan del
  entorno las variables que suenan a clave, y lo que ellos imprimen pasa por el filtro de secretos antes de mostrarse o anotarse.
- Sin shell: cada comando se parte en palabras y se lanza como lista. Nada de lo que imprima un contenedor es una orden.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core import flag_2x, paths
from core.permissions import EJECUTAR, Request, audit
from core.x2.comun import puerta
from core.x2.lab import informe

RUNBOOK = paths.PROJECT_ROOT / "docs" / "laboratorio" / "ARTEX_RUNBOOK.md"
RAIZ_LAB = Path("C:/lab")                      # los cwd del runbook tienen que estar aquí dentro
URL_IU_DEFECTO = "http://localhost:8787"
TITULO_GUIA = "Pasos dentro de la IU de ARTEX (manuales, los hace Santiago)"
FASES = ("preparar", "apagar")
OKS = ("codigo0", "http", "modelos")
MAX_PASOS = 24
MAX_REINTENTOS = 12
PROHIBIDOS = set("&|;<>$()^\"'`\r\n\\*?")      # sin shell: nada de encadenar, redirigir, expandir ni comillas

_VALLA = re.compile(r"^```paso(?:[ \t]+(.*))?$")
_NOMBRE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_ARCHIVO_YML = re.compile(r"^[A-Za-z0-9_.-]+\.ya?ml$")
_HOST_OLLAMA = re.compile(r"^(?:0\.0\.0\.0|127\.0\.0\.1):\d{2,5}$")
_URL = re.compile(r"^http://([a-z0-9-]+|host\.docker\.internal):(\d{2,5})(/[A-Za-z0-9_./-]*)?$")


@dataclass(frozen=True)
class Paso:
    fase: str
    id: str
    argv: tuple
    cwd: str = ""
    env: tuple = ()                 # ((clave, valor), …)
    ok: str = "codigo0"
    tolera: str = ""
    reintentos: int = 1
    fondo: bool = False
    auto: bool = True

    @property
    def linea(self) -> str:
        return " ".join(self.argv)

    def ficha(self) -> str:
        """Lo que se le muestra y se anota a quien lo lee: lugar, entorno y comando."""
        env = "".join(f"{k}={v} " for k, v in self.env)
        return f"{('[' + self.cwd + '] ') if self.cwd else ''}{env}{self.linea}"


@dataclass
class Runbook:
    pasos: list = field(default_factory=list)
    errores: list = field(default_factory=list)
    url_iu: str = URL_IU_DEFECTO
    guia: str = ""
    sha: str = ""

    def fase(self, nombre) -> list:
        return [p for p in self.pasos if p.fase == nombre]


def ruta_runbook(brain) -> Path:
    return Path(getattr(brain, "runbook_artex", None) or RUNBOOK)


def raiz_lab(brain) -> Path:
    return Path(getattr(brain, "raiz_lab_artex", None) or RAIZ_LAB)


def _dentro(ruta: str, raiz: Path) -> bool:
    try:
        a = Path(os.path.normcase(os.path.abspath(ruta)))
        b = Path(os.path.normcase(os.path.abspath(raiz)))
    except (OSError, ValueError):
        return False
    return a == b or b in a.parents


# ------------------------------------------------------------------ lectura del runbook
def _parsear_valla(apertura: str, cuerpo: list):
    """(Paso | None, error | None) de un bloque `paso …`."""
    palabras = apertura.split()
    if len(palabras) < 2 or palabras[0] not in FASES or not _NOMBRE.match(palabras[1]):
        return None, f"cabecera de paso no válida: «{apertura[:60]}»"
    fase, ident, adornos = palabras[0], palabras[1], palabras[2:]
    lineas = [x for x in cuerpo if x.strip()]
    if len(lineas) != 1:
        return None, f"paso {ident}: debe tener UNA sola línea de comando"
    comando = lineas[0].strip()
    if PROHIBIDOS & set(comando):
        return None, f"paso {ident}: el comando tiene caracteres que no se aceptan (sin shell, sin comillas)"
    datos = {"cwd": "", "env": [], "ok": "codigo0", "tolera": "", "reintentos": 1, "fondo": False, "auto": True}
    for a in adornos:
        clave, _, valor = a.partition("=")
        if clave == "cwd" and valor:
            datos["cwd"] = valor
        elif clave == "env" and "=" in valor:
            k, _, v = valor.partition("=")
            datos["env"].append((k, v))
        elif clave == "ok" and valor in OKS:
            datos["ok"] = valor
        elif clave == "tolera" and valor and datos["ok"] == "codigo0":
            datos["tolera"] = valor.replace("_", " ").lower()
        elif clave == "reintentos" and valor.isdigit() and 1 <= int(valor) <= MAX_REINTENTOS:
            datos["reintentos"] = int(valor)
        elif a == "fondo":
            datos["fondo"] = True
        elif a == "auto=no":
            datos["auto"] = False
        else:
            return None, f"paso {ident}: adorno desconocido «{a[:40]}»"
    return Paso(fase, ident, tuple(comando.split()), datos["cwd"], tuple(datos["env"]), datos["ok"], datos["tolera"],
                datos["reintentos"], datos["fondo"], datos["auto"]), None


def _guia(texto: str) -> str:
    """El texto de la sección de la IU, sin el título, hasta el siguiente «## »."""
    lineas, dentro, salida = texto.splitlines(), False, []
    for linea in lineas:
        if linea.startswith("## "):
            if dentro:
                break
            dentro = linea[3:].strip() == TITULO_GUIA
            continue
        if dentro:
            salida.append(linea)
    return "\n".join(salida).strip()


def leer_runbook(brain) -> Runbook:
    """Parsea el runbook (nunca lanza): lo que no se entiende queda en `errores` y ese paso no existe."""
    rb = Runbook()
    ruta = ruta_runbook(brain)
    try:
        crudo = ruta.read_bytes()
        texto = crudo.decode("utf-8")
    except (OSError, UnicodeError) as error:
        rb.errores.append(f"No pude leer el runbook ({type(error).__name__}): {ruta.name}")
        return rb
    rb.guia = _guia(texto)
    m = re.search(r"(?m)^URL_IU:\s*(http://(?:localhost|127\.0\.0\.1):\d{2,5})/?\s*$", texto)
    if m:
        rb.url_iu = m.group(1)
    abierto, apertura, cuerpo = False, "", []
    for linea in texto.splitlines():
        if not abierto:
            m = _VALLA.match(linea)
            if m:
                abierto, apertura, cuerpo = True, (m.group(1) or "").strip(), []
            continue
        if linea.startswith("```"):
            paso, error = _parsear_valla(apertura, cuerpo)
            abierto = False
            if error:
                rb.errores.append(error)
            elif any(p.id == paso.id and p.fase == paso.fase for p in rb.pasos):
                rb.errores.append(f"paso {paso.id} repetido")
            elif len(rb.pasos) >= MAX_PASOS:
                rb.errores.append("demasiados pasos")
            else:
                rb.pasos.append(paso)
            continue
        cuerpo.append(linea)
    if abierto:
        rb.errores.append("un bloque `paso` no se cierra")
    rb.sha = huella(rb.pasos)
    return rb


def _sha_archivo(carpeta: str, nombre: str) -> str:
    try:
        ruta = Path(carpeta) / nombre
        return hashlib.sha256(ruta.read_bytes()[:2_000_000]).hexdigest() if ruta.is_file() else "ausente"
    except OSError:
        return "ilegible"


def _archivos_del_paso(p) -> list:
    """Los .yml de `-f` y el `.env` de la carpeta: lo que decide qué monta, abre o baja un `docker compose` aunque su comando no cambie."""
    if not p.cwd or p.argv[:2] != ("docker", "compose"):
        return []
    nombres = [p.argv[i + 1] for i, a in enumerate(p.argv[:-1]) if a == "-f"] + [".env"]
    return [[n, _sha_archivo(p.cwd, n)] for n in nombres]


def huella(pasos) -> str:
    """sha256 de lo que el permiso permanente autoriza: fase, id, lugar, entorno y comando de cada paso, en orden."""
    h = hashlib.sha256()
    for p in pasos:
        h.update(json.dumps([p.fase, p.id, p.cwd, list(p.env), list(p.argv), p.ok, p.tolera, p.fondo, p.auto, _archivos_del_paso(p)],
                            ensure_ascii=True).encode("ascii"))
        h.update(b"\n")
    return h.hexdigest()


# ------------------------------------------------------------------ validación por forma (el runbook no puede abrir más)
def _url_ok(url: str, hosts) -> bool:
    m = _URL.match(url)
    return bool(m) and (m.group(1) in hosts if hosts else True) and "//" not in (m.group(3) or "")


def validar(paso: Paso, raiz: Path):
    """Motivo por el que este paso NO puede ejecutarse (con permiso permanente o sin él), o None.

    Una lista de formas, no de palabras: solo `docker` y `ollama`, con las órdenes del laboratorio. Editar el runbook cambia
    nombres, rutas y puertos; no puede meter otro programa, montar carpetas del equipo, abrir red ni salir de C:\\lab.
    """
    a = list(paso.argv)
    if not a:
        return "comando vacío"
    if paso.cwd and not _dentro(paso.cwd, raiz):
        return f"la carpeta de trabajo no está dentro de {raiz}"
    for k, v in paso.env:
        if k != "OLLAMA_HOST" or not _HOST_OLLAMA.match(v):
            return "solo se admite OLLAMA_HOST=0.0.0.0|127.0.0.1:puerto como entorno"
    if a[0] == "ollama":
        if a != ["ollama", "serve"] or not paso.fondo or paso.cwd:
            return "de ollama solo se admite `ollama serve` en segundo plano"
        return None
    if paso.env or paso.fondo:
        return "entorno y segundo plano solo valen para `ollama serve`"
    if a[0] != "docker" or len(a) < 2:
        return "solo se aceptan comandos de docker y de ollama"
    if a[1] == "compose":
        resto, archivos = a[2:], []
        while len(resto) >= 2 and resto[0] == "-f":
            archivos.append(resto[1])
            resto = resto[2:]
        if not paso.cwd or not archivos or not all(_ARCHIVO_YML.match(f) for f in archivos) or not resto:
            return "docker compose: pide carpeta (cwd) y archivos -f .yml sueltos, sin rutas"
        verbo, banderas = resto[0], resto[1:]
        permitidas = {"up": {"-d", "--build"}, "start": set(), "stop": set()}
        if verbo not in permitidas or not set(banderas) <= permitidas[verbo] or len(set(banderas)) != len(banderas):
            return "docker compose: solo up (-d, --build), start y stop"
        return None
    if paso.cwd and a[1] not in ("compose",):
        return "la carpeta de trabajo solo vale para docker compose"
    if a[1:3] == ["network", "connect"]:
        if len(a) != 5 or not _NOMBRE.match(a[3]) or not _NOMBRE.match(a[4]) or a[3] in ("host", "bridge", "none"):
            return "docker network connect <red interna> <contenedor>"
        return None
    if a[1] == "run":
        # docker run --rm --pull=never --network <red> <imagen> curl-args…: sin volúmenes, sin puertos, sin pull, red interna.
        if a[2:5] != ["--rm", "--pull=never", "--network"] or len(a) < 8:
            return "docker run: solo `--rm --pull=never --network <red> <imagen> …`"
        red, imagen, resto = a[5], a[6], a[7:]
        if not _NOMBRE.match(red) or red in ("host", "bridge", "none") or not re.match(r"^[a-z0-9][a-z0-9_./-]*(:[A-Za-z0-9_.-]+)?$", imagen):
            return "docker run: red interna con nombre propio e imagen simple"
        if len(resto) != 6 or resto[:5] != ["-s", "-o", "/dev/null", "-w", "%{http_code}"] or not _url_ok(resto[5], None):
            return "docker run: solo un curl `-s -o /dev/null -w %{http_code} http://<host-interno>:<puerto>/<ruta>`"
        if "." in resto[5].split("//", 1)[1].split(":", 1)[0]:
            return "docker run: el destino debe ser un nombre interno sin puntos (la red de Camelot no sale)"
        return None
    if a[1] == "exec":
        if len(a) != 6 or not _NOMBRE.match(a[2]) or a[3:5] != ["wget", "-qO-"] or not _url_ok(a[5], ("host.docker.internal",)):
            return "docker exec: solo `<contenedor> wget -qO- http://host.docker.internal:<puerto>/<ruta>`"
        return None
    return "ese comando de docker no está entre los del laboratorio"


# ------------------------------------------------------------------ la guía
def guia(brain) -> str:
    """Imprime la guía manual de la IU de ARTEX. No levanta nada ni ejecuta nada."""
    rb = leer_runbook(brain)
    if not rb.guia:
        return f"No encuentro la sección «{TITULO_GUIA}» en {ruta_runbook(brain).name}."
    return f"Pasos dentro de la IU de ARTEX ({rb.url_iu}), los haces tú:\n\n{rb.guia}"



# ------------------------------------------------------------------ el mundo real (se sustituye en las pruebas)
OLLAMA_URL = "http://127.0.0.1:11434/api/tags"          # solo este lazo local; nada sale del equipo
_SECRETO = re.compile(r"(?i)key|token|secret|passw|credential|auth|cookie|^docker_|^compose_")
NO_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SEGUNDOS_OLLAMA = 20


def entorno_limpio(extra=()) -> dict:
    """El entorno de los procesos hijos: sin las variables que suenan a clave (las de nube no pasan por Asia) ni las DOCKER_*/COMPOSE_* (otro daemon, otros archivos) y con `extra`."""
    env = {k: v for k, v in os.environ.items() if not _SECRETO.search(k)}
    env.update(dict(extra))
    return env


class Ejecutor:
    """Lanza procesos como lista (sin shell), con tiempo tope, sin ventana y sin entrada. Nunca deja un proceso pegado a Asia salvo
    el de Ollama, que se lanza aparte y se anota por su PID."""

    def correr(self, argv, cwd, env, timeout):
        exe = shutil.which(argv[0])
        if exe is None:
            return 127, "", f"no encuentro «{argv[0]}» en el PATH"
        try:
            r = subprocess.run([exe, *argv[1:]], cwd=cwd or None, env=env, capture_output=True, stdin=subprocess.DEVNULL,
                               timeout=timeout, creationflags=NO_VENTANA)
        except subprocess.TimeoutExpired:
            return 124, "", f"tardó más de {timeout} s"
        except OSError as error:
            return 126, "", f"no pude lanzarlo ({type(error).__name__})"
        return r.returncode, r.stdout.decode("utf-8", "replace")[:20000], r.stderr.decode("utf-8", "replace")[:4000]

    def lanzar(self, argv, env, registro: Path):
        exe = shutil.which(argv[0])
        if exe is None:
            return None
        registro.parent.mkdir(parents=True, exist_ok=True)
        salida = open(registro, "ab")
        try:
            proc = subprocess.Popen([exe, *argv[1:]], env=env, stdin=subprocess.DEVNULL, stdout=salida, stderr=salida,
                                    creationflags=NO_VENTANA | getattr(subprocess, "DETACHED_PROCESS", 0)
                                    | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        except OSError:
            return None
        finally:
            salida.close()
        return proc.pid

    def ollama_responde(self) -> bool:
        import urllib.request
        try:
            sin_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with sin_proxy.open(OLLAMA_URL, timeout=2) as r:               # 127.0.0.1 fijo en el código, sin proxy
                return 200 <= r.status < 300
        except (OSError, ValueError):
            return False

    def esperar(self, segundos):
        time.sleep(segundos)

    def inicio_pid(self, pid):
        try:
            import psutil
            return psutil.Process(int(pid)).create_time()
        except Exception:
            return None

    def pid_es_ollama(self, pid, inicio=None) -> bool:
        try:
            import psutil
            p = psutil.Process(int(pid))
            if inicio is not None and abs(p.create_time() - inicio) > 1:
                return False                                # otro proceso con el mismo pid
            return p.name().lower().removesuffix(".exe") == "ollama"
        except Exception:                                   # sin psutil, sin proceso o sin permiso: no lo toco
            return False

    def detener(self, pid) -> bool:
        try:
            import psutil
            proceso = psutil.Process(int(pid))
            proceso.terminate()
            proceso.wait(10)
            return True
        except Exception:
            return False


def ejecutor(brain):
    return getattr(brain, "ejecutor_artex_lab", None) or Ejecutor()


# ------------------------------------------------------------------ modo, estado y bitácora
def modo_real(brain) -> bool:
    """Real solo con asia_2_x Y con `"laboratorio_artex_2x": {"real": true}` en tu settings.json. Si no, simula."""
    if not flag_2x.activo(getattr(brain, "settings", None)):
        return False
    try:
        ajuste = brain.settings.get("laboratorio_artex_2x")
    except (AttributeError, TypeError, ValueError):
        return False
    return isinstance(ajuste, dict) and ajuste.get("real") is True


def carpeta_estado(brain) -> Path:
    return Path(getattr(brain, "carpeta_artex_estado", None) or paths.DATA_DIR / "laboratorio")


def ruta_bitacora(brain) -> Path:
    return Path(getattr(brain, "bitacora_artex_lab", None) or paths.LOGS_DIR / "artex_lab.jsonl")


def _anotar(brain, paso: Paso, resultado: str, permiso: str, ahora=None):
    """Una línea por ejecución real: fecha, paso, comando (con lugar y entorno), resultado y quién lo permitió. Sin salidas ni claves."""
    entrada = audit.redacted({"fecha": (ahora or datetime.now()).isoformat(timespec="seconds"), "fase": paso.fase, "paso": paso.id,
                              "comando": paso.ficha(), "resultado": resultado, "permiso": permiso})
    ruta = ruta_bitacora(brain)
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(json.dumps(entrada, ensure_ascii=False) + "\n")
    except OSError:
        pass


def leer_estado(brain) -> dict:
    try:
        datos = json.loads((carpeta_estado(brain) / "artex_estado.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def guardar_estado(brain, datos: dict):
    carpeta = carpeta_estado(brain)
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / "artex_estado.json").write_text(json.dumps(datos), encoding="utf-8")
    except OSError:
        pass


# ------------------------------------------------------------------ permisos y ejecución de un paso
def ruta_aprobacion(brain) -> Path:
    return carpeta_estado(brain) / "artex_aprobado.json"


def aprobado(brain, rb: Runbook) -> bool:
    """¿El permiso permanente vale para ESTE runbook? Solo si su huella es exactamente la que aprobaste: si alguien (o tú) cambia un
    paso, vuelve a pedir «sí» hasta que repitas /laboratorio artex aprobar."""
    try:
        datos = json.loads(ruta_aprobacion(brain).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bool(rb.sha) and not rb.errores and isinstance(datos, dict) and datos.get("sha256") == rb.sha


def _por_permiso_permanente(brain, engine, paso: Paso, rb: Runbook, req: Request):
    """(permitido, motivo) si el paso está cubierto por el permiso permanente; None si no lo está (entonces se pregunta).

    Cubre SOLO: flag y ajuste real encendidos, alguien presente, runbook aprobado con su huella, paso literal del runbook (sin
    `auto=no`) y de una de las formas válidas de `validar` (docker compose up/start/stop, network connect, las dos comprobaciones y
    `ollama serve`). Antes de ejecutar pasan las prohibiciones del motor (las reglas «prohibido», el modo local); el «sí» solo se
    salta lo que habría preguntado.
    """
    if not (modo_real(brain) and getattr(engine, "attended", False) and paso.auto and aprobado(brain, rb)):
        return None
    if paso not in rb.pasos or validar(paso, raiz_lab(brain)):
        return None
    veto = engine.veto(req)
    if veto is not None:
        return False, veto.motivo or "el motor de permisos lo prohíbe"
    audit.log_decision({"sesion": engine.session, "origen": req.origen, "herramienta": req.herramienta, "accion": req.accion,
                        "parametros": {"objetivo": audit.clean_target(paso.ficha())}, "nivel": req.level, "etiquetas": [],
                        "decision": "permitir", "decidio": "runbook-permanente", "regla": "artex-runbook"}, engine.audit_path)
    return True, ""


def aviso_descarga(ficha) -> str:
    """Qué dice la pregunta sobre la red: `docker compose up` baja las imágenes que falten (y con --build, las base y paquetes);
    un pull baja siempre; lo demás no descarga. Nunca se afirma «no descarga» de lo que sí puede hacerlo."""
    palabras = str(ficha).replace("=", " ").split()

    if "pull" in palabras:
        return "Esto DESCARGA de internet (puede pesar mucho)."

    if "compose" in palabras and "up" in palabras:
        return ("Si faltan imágenes, Docker las DESCARGA de internet (puede pesar mucho)"
                + ("; con --build también baja imágenes base y paquetes" if "--build" in palabras else "") + ".")

    return "No instala ni descarga nada."


def _pedir(brain, engine, ask, paso: Paso, rb: Runbook):
    """(permitido, motivo, quién): permiso permanente del runbook si cubre el paso; si no, pregunta al motor."""
    req = Request("comando", "ejecutar", paso.ficha(), nivel=EJECUTAR, origen="laboratorio-artex",
                  detalle=f"Paso «{paso.id}» del runbook: {paso.ficha()}. Corre en tu PC. {aviso_descarga(paso.ficha())}")
    previo = _por_permiso_permanente(brain, engine, paso, rb, req)
    if previo is not None:
        return previo[0], previo[1], "runbook-permanente"
    ok = puerta(brain.settings, engine, req, ask)
    return bool(ok), ok.motivo, "si"


def _evaluar(paso: Paso, rc, out, err):
    """(¿bien?, nota) según `ok=` del paso: lo decide el código con la salida, no ningún modelo."""
    if rc != 0:
        if paso.tolera and paso.tolera in f"{out} {err}".lower():
            return True, "ya estaba hecho"
        return False, f"código {rc}: {informe.seguro(err or out, 200)}"
    if paso.ok == "http":
        codigo = out.strip()
        if re.fullmatch(r"\d{3}", codigo) and 200 <= int(codigo) < 400:
            return True, f"HTTP {codigo}"
        return False, f"respondió «{informe.seguro(codigo, 30)}» (se espera 2xx o 3xx)"
    if paso.ok == "modelos":
        try:
            modelos = [m.get("name", "") for m in json.loads(out).get("models", []) if isinstance(m, dict)]
        except (ValueError, AttributeError):
            return False, "la respuesta no es la lista de modelos de Ollama"
        if not modelos:
            return False, "Ollama no lista ningún modelo"
        nota = f"{len(modelos)} modelo(s)"
        if not any(n.startswith("qwen3-ctx16k") for n in modelos):
            nota += " (OJO: no veo qwen3-ctx16k: crea el modelo del runbook, «Antes de nada»)"
        return True, nota
    return True, "listo"


def _tiempo(paso: Paso) -> int:
    return 1200 if "--build" in paso.argv else 180 if paso.argv[:2] == ["docker", "compose"] else 60


def _arrancar_ollama(brain, engine, ask, paso: Paso, ej, rb):
    """(ok, texto). Si ya responde en 127.0.0.1 no lanza otro (y no lo apagará luego)."""
    if ej.ollama_responde():
        return True, "Ollama ya estaba corriendo (no lo arranqué yo; si no lo abriste con OLLAMA_HOST=0.0.0.0, la salud lo dirá)"
    permitido, motivo, quien = _pedir(brain, engine, ask, paso, rb)
    if not permitido:
        return False, motivo or "No dijiste que sí a arrancar Ollama."
    pid = ej.lanzar(list(paso.argv), entorno_limpio(paso.env), ruta_bitacora(brain).with_name("artex_ollama.log"))
    if pid is None:
        _anotar(brain, paso, "no se pudo lanzar", quien)
        return False, "No pude lanzar `ollama serve` (¿está instalado y en el PATH?)."
    for _ in range(SEGUNDOS_OLLAMA):
        if ej.ollama_responde():
            guardar_estado(brain, {**leer_estado(brain), "ollama_pid": pid, "ollama_crea": ej.inicio_pid(pid),
                                          "ollama_inicio": datetime.now().isoformat(timespec="seconds")})
            _anotar(brain, paso, f"lanzado pid {pid}", quien)
            return True, f"Ollama arrancado (pid {pid})"
        ej.esperar(1)
    _anotar(brain, paso, f"lanzado pid {pid}, no responde", quien)
    guardar_estado(brain, {**leer_estado(brain), "ollama_pid": pid, "ollama_crea": ej.inicio_pid(pid),
                                          "ollama_inicio": datetime.now().isoformat(timespec="seconds")})
    return False, f"Lancé Ollama (pid {pid}) pero no responde en 127.0.0.1:11434 tras {SEGUNDOS_OLLAMA} s."


def correr_paso(brain, engine, ask, paso: Paso, ej, rb):
    """(ok, texto) de UN paso: permiso, ejecución, evaluación y bitácora."""
    if paso.fondo:
        return _arrancar_ollama(brain, engine, ask, paso, ej, rb)
    permitido, motivo, quien = _pedir(brain, engine, ask, paso, rb)
    if not permitido:
        return False, motivo or "No dijiste que sí a este paso."
    veredicto = (False, "sin intentos")
    for intento in range(paso.reintentos):
        rc, out, err = ej.correr(list(paso.argv), paso.cwd, entorno_limpio(paso.env), _tiempo(paso))
        veredicto = _evaluar(paso, rc, out, err)
        if veredicto[0]:
            break
        if intento < paso.reintentos - 1:
            ej.esperar(5)
    _anotar(brain, paso, "ok" if veredicto[0] else "fallo", quien)
    return veredicto


# ------------------------------------------------------------------ /laboratorio artex preparar
def _revisar(brain, rb: Runbook, fase: str):
    """Motivo si el runbook no se puede usar para esta fase, o None."""
    if rb.errores:
        return "El runbook tiene errores y no ejecuto nada:\n" + "\n".join(f"  · {informe.seguro(e, 120)}" for e in rb.errores)
    pasos = rb.fase(fase)
    if not pasos:
        return f"El runbook no tiene pasos de «{fase}»."
    if fase == "preparar" and not ({"http", "modelos"} <= {p.ok for p in pasos}):
        return "El runbook no tiene las comprobaciones de salud (ok=http y ok=modelos): no ejecuto nada."
    for p in pasos:
        motivo = validar(p, raiz_lab(brain))
        if motivo:
            return f"El paso «{p.id}» del runbook no es de los del laboratorio ({motivo}): no ejecuto nada."
    return None


def _simulacion(brain, rb: Runbook, fase: str) -> str:
    L = [f"SIMULADO: esto es lo que haría para «{fase}» (no ejecuté nada ni verifiqué nada):"]
    L += [f"  {i}. {p.id}: {p.ficha()}" for i, p in enumerate(rb.fase(fase), 1)]
    L.append("Para que corra de verdad: asia_2_x encendido y \"laboratorio_artex_2x\": {\"real\": true} en tu settings.json (lo pones tú); "
             "cada comando pide «sí» al motor de permisos.")
    return "\n".join(L)


def preparar(brain, engine, ask) -> str:
    rb = leer_runbook(brain)
    motivo = _revisar(brain, rb, "preparar")
    if motivo:
        return motivo
    if not modo_real(brain):
        return _simulacion(brain, rb, "preparar") + "\nLos pasos manuales de la IU: /laboratorio artex guia"
    if not getattr(engine, "attended", False):
        return "El laboratorio no se enciende sin nadie presente."
    ej, hechos = ejecutor(brain), []
    for i, paso in enumerate(rb.fase("preparar"), 1):
        ok, texto = correr_paso(brain, engine, ask, paso, ej, rb)
        if not ok:
            return (f"FALLÓ el paso {i} «{paso.id}»: {texto}\nParo aquí: no sigo con los demás.\n"
                    + ("Hecho antes: " + ", ".join(hechos) + "\n" if hechos else "")
                    + "Corrige y vuelve a lanzar /laboratorio artex preparar (los pasos ya hechos se toleran).")
        hechos.append(f"{paso.id} ({texto})")
    return (f"ARTEX listo\n{rb.url_iu}\n\nLo comprobé yo con estos pasos: " + "; ".join(hechos) + ".\n\n"
            + (f"Pasos dentro de la IU de ARTEX (los haces tú):\n\n{rb.guia}" if rb.guia else "(No encuentro la guía de la IU en el runbook.)"))



# ------------------------------------------------------------------ /laboratorio artex apagar
def _parar_ollama(brain, engine, ask, ej):
    """Texto sobre Ollama. Solo se para si lo arrancó Asia (PID guardado) y ese PID sigue siendo Ollama; siempre pregunta."""
    estado = leer_estado(brain)
    pid = estado.get("ollama_pid")
    if not isinstance(pid, int):
        return "Ollama: no lo arranqué yo, así que no lo toco (si lo abriste tú, ciérralo tú)."
    if not ej.pid_es_ollama(pid, estado.get("ollama_crea")):
        guardar_estado(brain, {k: v for k, v in estado.items() if not k.startswith("ollama_")})
        return f"Ollama: el proceso {pid} que arranqué ya no está (o ya no es Ollama): no toco nada."
    paso = Paso("apagar", "ollama-stop", ("detener", "ollama", "pid", str(pid)))
    req = Request("proceso", "ejecutar", f"detener Ollama (pid {pid})", nivel=EJECUTAR, origen="laboratorio-artex",
                  detalle=f"Paro el Ollama que arranqué yo (pid {pid}). No toca otros procesos.")
    ok = puerta(brain.settings, engine, req, ask)
    if not ok:
        return f"Ollama (pid {pid}) sigue corriendo: {ok.motivo or 'no dijiste que sí'}."
    parado = ej.detener(pid)
    _anotar(brain, paso, "ok" if parado else "fallo", "si")
    if parado:
        guardar_estado(brain, {k: v for k, v in estado.items() if not k.startswith("ollama_")})
        return f"Ollama (pid {pid}) detenido."
    return f"No pude detener Ollama (pid {pid}): ciérralo tú."


def apagar(brain, engine, ask) -> str:
    rb = leer_runbook(brain)
    motivo = _revisar(brain, rb, "apagar")
    if motivo:
        return motivo
    if not modo_real(brain):
        pid = leer_estado(brain).get("ollama_pid")
        return (_simulacion(brain, rb, "apagar") + "\nY pararía Ollama solo si lo hubiera arrancado Asia"
                + (f" (hay un pid guardado: {pid})." if isinstance(pid, int) else " (no hay pid guardado)."))
    if not getattr(engine, "attended", False):
        return "El laboratorio no se apaga sin nadie presente."
    ej, hechos, fallos = ejecutor(brain), [], []
    for i, paso in enumerate(rb.fase("apagar"), 1):
        ok, texto = correr_paso(brain, engine, ask, paso, ej, rb)
        (hechos if ok else fallos).append(f"{paso.id}" if ok else f"{paso.id}: {texto}")
    L = [("Laboratorio apagado: " if not fallos else "Apagado a medias. Hecho: ") + (", ".join(hechos) or "nada") + "."]
    if fallos:
        L.append("NO se pudo: " + " · ".join(fallos))
    L.append(_parar_ollama(brain, engine, ask, ej))
    return "\n".join(L)


# ------------------------------------------------------------------ /laboratorio artex aprobar | revocar
def aprobar(brain, engine, ask) -> str:
    """Tu autorización por adelantado de los comandos EXACTOS del runbook de hoy. Pide «sí» (muestra cada comando) y guarda su huella."""
    rb = leer_runbook(brain)
    motivo = _revisar(brain, rb, "preparar") or _revisar(brain, rb, "apagar")
    if motivo:
        return motivo
    cubiertos = [p for p in rb.pasos if p.auto]
    lista = "\n".join(f"  · {p.fase}/{p.id}: {p.ficha()}" for p in cubiertos)
    ruta = ruta_aprobacion(brain)
    req = Request("artex-lab", "autorizar", f"runbook@{rb.sha[:16]}", nivel=EJECUTAR, origen="laboratorio-artex",
                  pregunta="¿Autorizo por adelantado los comandos del runbook de ARTEX (los de abajo, tal como están escritos)?",
                  detalle=("Autorizo por adelantado SOLO estos comandos, tal como están en el runbook (con asia_2_x y el ajuste real "
                           "encendidos); cualquier otro, con otra ruta o contenedor, sigue pidiendo «sí»:\n" + lista))
    ok = puerta(brain.settings, engine, req, ask)
    if not ok:
        return ok.motivo or "No dijiste que sí: no autorizo nada por adelantado."
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps({"sha256": rb.sha, "fecha": datetime.now().strftime("%Y-%m-%d"),
                                    "pasos": [f"{p.fase}/{p.id}" for p in cubiertos]}), encoding="utf-8")
    except OSError as error:
        return f"No pude guardar la aprobación ({type(error).__name__})."
    aviso = "" if modo_real(brain) else "\n(Hoy sigue SIMULADO: falta asia_2_x o \"laboratorio_artex_2x\": {\"real\": true} en tu settings.json.)"
    return (f"Autorizados por adelantado {len(cubiertos)} pasos del runbook (huella {rb.sha[:12]}…):\n{lista}\n"
            "Si cambias un paso del runbook, vuelve a pedir «sí» hasta que repitas /laboratorio artex aprobar. "
            "Nunca cubre otros comandos, tocar config\\settings.json, push, instalar ni descargar." + aviso)


def revocar(brain) -> str:
    try:
        ruta_aprobacion(brain).unlink()
    except FileNotFoundError:
        return "No había nada aprobado por adelantado."
    except OSError as error:
        return f"No pude quitar la aprobación ({type(error).__name__})."
    return "Quité el permiso por adelantado: cada comando vuelve a pedir «sí»."

USO = ("Uso: /laboratorio artex preparar (enciende y verifica el laboratorio) · /laboratorio artex apagar · "
       "/laboratorio artex guia (los pasos manuales en la IU de ARTEX) · /laboratorio artex aprobar (permiso permanente de los pasos del runbook) · /laboratorio artex revocar · /laboratorio artex auditar [carpeta|api] (caza informes huecos del pentester) · /laboratorio artex correr <objetivo> [<carpeta_codigo>] (corrida nueva contra un objetivo autorizado; con carpeta, la audita).")


def manejar(brain, argumento, engine, ask) -> str:
    accion = str(argumento or "").strip().lower()
    if accion == "guia":
        return guia(brain)
    if accion == "preparar":
        return preparar(brain, engine, ask)
    if accion == "apagar":
        return apagar(brain, engine, ask)
    if accion == "aprobar":
        return aprobar(brain, engine, ask)
    if accion == "revocar":
        return revocar(brain)
    if accion == "correr" or accion.startswith("correr "):
        from core.x2.lab import corrida
        return corrida.correr(brain, str(argumento).strip()[len("correr"):], engine, ask)
    if accion == "auditar" or accion.startswith("auditar "):
        from core.x2.lab import auditor
        return auditor.auditar(brain, accion[len("auditar"):], engine, ask)
    return USO
