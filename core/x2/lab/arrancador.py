"""Arrancador genérico de herramientas del laboratorio (2.x): deja prendida la herramienta que /laboratorio revisar necesita y,
al final, ofrece apagar SOLO lo que Asia prendió.

Una herramienta es una fila del REGISTRO (carpeta compose, archivos compose, contenedor, URL de salud). Para sumar otra (Shannon…)
se agrega una fila con `registrar(Herramienta(...))`: ver docs/laboratorio/REVISAR.md. Nada de esto abre puertos: los comandos salen
de la fila (nunca del texto de un usuario), con `-f` de archivos .yml sueltos dentro de C:\\lab, y la salud/login solo van a 127.0.0.1.

Flujo de `asegurar`: salud → (¿Docker Desktop corre? si no, tu «sí» para abrirlo) → tu «sí» para `docker compose up -d` → espera con
tope → si responde vacío/000, un `restart` con tu «sí». `cerrar` pregunta si apaga lo que Asia prendió (y solo eso) y borra el token.

Token: si falta o la API da 401, se pide usuario y contraseña con entrada OCULTA (core/x2/secreto.py), un único login a
127.0.0.1:<puerto>/api/auth/login, y el JWT queda SOLO en la variable ARTEX_API_TOKEN de ESTE proceso: nunca en disco, bitácora, informe
ni mensaje; se quita al terminar la revisión. La contraseña no se guarda ni se vuelve a usar.
"""
import http.client
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from core.permissions import EJECUTAR, RED, Request
from core.x2.comun import puerta
from core.x2.lab import auditor_datos, banco_pruebas

TOPE_SALUD_S = 120            # cuánto espero a que la herramienta responda antes de rendirme (o de pedir el restart)
TOPE_DOCKER_S = 180           # lo mismo para que Docker Desktop esté listo (el primer arranque del día tarda)
PASO_S = 5
VARIABLE_TOKEN = "ARTEX_API_TOKEN"

_NOMBRE = re.compile(r"^[a-z][a-z0-9_-]{0,30}$")
_YML = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*\.ya?ml$")
_LOOPBACK = re.compile(r"^http://127\.0\.0\.1:(\d{2,5})(/[A-Za-z0-9_./-]*)?$")


@dataclass(frozen=True)
class Herramienta:
    nombre: str
    carpeta: str                    # donde están los compose (dentro de C:\lab)
    archivos: tuple                 # docker-compose*.yml, en orden de `-f`
    contenedor: str                 # solo informativo (mensajes)
    salud: str                      # http://127.0.0.1:<puerto>/<ruta> sin sesión
    login: str = ""                 # ruta del login (vacío = no necesita token)
    sonda_sesion: str = "/api/tasks"    # ruta que da 401 sin sesión
    bind_env: str = ""              # variable del compose que fija la IP de publicación (se fuerza a 127.0.0.1)
    servicio: str = ""              # si no publica ningún puerto: el servicio cuyo contenedor «arriba» es la salud (y `salud` va vacía)
    red: str = ""                   # la red interna del compose (solo informativa y para validar que no es host/bridge)
    tope_up_s: int = 180            # lo que se espera al `compose up` (una app que se construye tarda más)
    vedadas: tuple = ()             # subcarpetas de `carpeta` que la revisión de código NO lee (datos, trazas, informes de la herramienta)


REGISTRO = {
    "artex": Herramienta("artex", "C:/lab/artex-src", ("docker-compose.yml", "docker-compose.desktop.yml"), "artex-src-artex-1",
                         "http://127.0.0.1:8787/api/health", login="/api/auth/login", bind_env="ARTEX_BIND_ADDR",
                         vedadas=("data",)),       # data/ es lo que dejó el pentester (trazas, tokens, informes): no se revisa como código
    # Camelot: el objetivo de prueba. Sin puertos publicados: vive en una red interna (camelot_lab) y su salud es «contenedor app arriba».
    "camelot": Herramienta("camelot", "C:/lab/camelot", ("compose.yml",), "camelot-app-1", "", servicio="app", red="camelot_lab", tope_up_s=900),
    # Shannon: SOLO la fila y lo que le falta, deshabilitada (ver DESHABILITADAS y docs/laboratorio/REVISAR.md). No está en el registro.
}

# Herramientas conocidas que NO se arrancan: nombre → lo que falta antes de poder habilitarlas. `asegurar` las rechaza con ese motivo.
DESHABILITADAS = {
    "shannon": "deshabilitada: sigue como mirror de solo lectura. Antes de habilitarla falta: su compose real revisado y fijado en C:\\lab\\shannon, "
               "el puerto/URL de salud en 127.0.0.1, su forma de login (si pide sesión), una red interna que no salga a internet y la revisión de "
               "seguridad de Opus 5.5 sobre esa fila. Nada de eso existe todavía.",
}


def registrar(h: Herramienta):
    """Suma una herramienta al registro (las pruebas y futuras herramientas). No arranca nada."""
    REGISTRO[h.nombre] = h


def invalida(h: Herramienta, raiz: Path) -> str:
    """Motivo por el que la fila no vale (vacío = vale): nombre sencillo, carpeta dentro de C:\\lab, .yml sueltos y salud en loopback."""
    if not _NOMBRE.match(h.nombre):
        return "nombre de herramienta no válido"
    try:
        dentro = Path(h.carpeta).resolve() == Path(raiz).resolve() or Path(raiz).resolve() in Path(h.carpeta).resolve().parents
    except (OSError, ValueError):
        dentro = False
    if not dentro:
        return f"la carpeta no está dentro de {raiz} (ni por enlaces)"
    if not h.archivos or not all(_YML.match(a) for a in h.archivos):
        return "los archivos compose tienen que ser .yml sueltos, sin rutas"
    if h.servicio:
        if h.salud or not _NOMBRE.match(h.servicio) or not _NOMBRE.match(h.red) or h.red in ("host", "bridge", "none"):
            return "una herramienta sin puertos pide servicio sencillo, red interna propia y la salud vacía"
        if not 60 <= h.tope_up_s <= 1800:
            return "tope del up fuera de rango"
    else:
        m = _LOOPBACK.match(h.salud)
        if not m or not 1 <= int(m.group(1)) <= 65535:
            return "la URL de salud solo puede ser http://127.0.0.1:puerto"
    if h.bind_env and not re.match(r"^[A-Z][A-Z0-9_]{1,40}$", h.bind_env):
        return "bind_env no válido"
    if h.login and not h.login.startswith("/api/"):
        return "la ruta de login tiene que empezar por /api/"
    return ""


def argv_compose(h: Herramienta, verbo: str, servicio: str = "") -> list:
    if verbo not in ("up", "restart", "stop", "ps"):
        raise ValueError(verbo)
    return ["docker", "compose", *[x for a in h.archivos for x in ("-f", a)], verbo,
            *(["-d"] if verbo == "up" else ["-q", "--status", "running", *([servicio] if servicio else [])] if verbo == "ps" else [])]


def carpetas_permitidas(raiz=None) -> list:
    """Las carpetas de las filas VÁLIDAS del registro (dentro de C:\\lab). Solo esas: nada que no esté en `REGISTRO`."""
    raiz = Path(raiz or banco_pruebas.RAIZ_LAB)
    return [Path(h.carpeta).resolve() for h in REGISTRO.values() if not invalida(h, raiz)]


def vedadas_del_repo(repo, raiz=None) -> tuple:
    """Rutas (desde la raíz del repo, con «/») que la revisión de código no lee: las `vedadas` de cada fila del registro que queden dentro
    de `repo`, a cualquier profundidad (revisar C:\\lab no abre artex-src/data). Cuenta aunque la fila esté inválida; ante un error devuelve
    lo mínimo posible vedado: falla cerrado, nunca abierto."""
    try:
        destino = Path(repo).resolve()
        salida = []

        for h in REGISTRO.values():
            carpeta = Path(h.carpeta).resolve()

            for v in h.vedadas:
                vedada = (carpeta / v).resolve()

                if vedada == destino or destino not in vedada.parents:
                    continue

                salida.append(vedada.relative_to(destino).as_posix())

        return tuple(salida)
    except (OSError, ValueError, RuntimeError):
        return ("data",)


# ------------------------------------------------------------------ el mundo real (se sustituye en las pruebas con brain.mundo_arrancador)

_EXE_DESKTOP = "docker desktop.exe"


def _es_exe_desktop(ruta) -> bool:
    try:
        p = Path(ruta)
        return p.is_absolute() and not str(p.drive).startswith("\\\\") and p.name.lower() == _EXE_DESKTOP and p.is_file()   # sin rutas de red (UNC)
    except (OSError, ValueError, TypeError):
        return False


def _desde_registro() -> list:
    """Carpetas que Docker anota en el registro (solo HKLM, `Docker Inc.\\Docker\\1.0`). Sin winreg (no Windows) no hay nada."""
    try:
        import winreg
    except ImportError:
        return []
    salida = []
    for raiz in (winreg.HKEY_LOCAL_MACHINE,):          # HKCU lo puede escribir cualquier proceso del usuario: no se mira
        for vista in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(raiz, r"SOFTWARE\Docker Inc.\Docker\1.0", 0, winreg.KEY_READ | vista) as clave:
                    for nombre in ("AppPath", "InstallPath", "InstallDir", "BinPath"):
                        try:
                            valor, _ = winreg.QueryValueEx(clave, nombre)
                        except OSError:
                            continue
                        if isinstance(valor, str) and valor:
                            salida.append(valor)
            except OSError:
                continue
    return salida


def ubicar_docker_desktop(fijada: str = "", entorno=None, registro=None, cual=None) -> str:
    """Dónde está «Docker Desktop.exe», en este orden: la ruta que fijaste en settings (`laboratorio_artex_2x.docker_desktop`), el registro de
    Docker, Program Files, %LOCALAPPDATA%\\Programs\\DockerDesktop y, por último, deducida de `docker` en el PATH subiendo de resources\\bin.
    Solo vale un archivo llamado «Docker Desktop.exe». Devuelve «» si no está (entonces se prueba `docker desktop start`)."""
    entorno = os.environ if entorno is None else entorno
    candidatos = []
    if fijada:
        candidatos.append(fijada)
    for base in (registro() if callable(registro) else _desde_registro()):
        p = Path(base)
        candidatos += [base if p.suffix.lower() == ".exe" else p / "Docker Desktop.exe", p.parent / "Docker Desktop.exe"]
    for var in ("ProgramFiles", "ProgramW6432"):
        if entorno.get(var):
            candidatos.append(Path(entorno[var]) / "Docker" / "Docker" / "Docker Desktop.exe")
    candidatos.append(Path("C:/Program Files/Docker/Docker/Docker Desktop.exe"))
    if entorno.get("LOCALAPPDATA"):
        candidatos.append(Path(entorno["LOCALAPPDATA"]) / "Programs" / "DockerDesktop" / "Docker Desktop.exe")
    docker = (cual or shutil.which)("docker")
    if docker:
        candidatos += [padre / "Docker Desktop.exe" for padre in list(Path(docker).parents)[:4]]
    for c in candidatos:
        if _es_exe_desktop(c):
            return str(c)
    return ""


class Mundo(banco_pruebas.Ejecutor):
    """Lo que toca el equipo: salud, Docker y login. Las pruebas ponen uno falso en `brain.mundo_arrancador`."""

    def salud(self, url: str) -> int:
        if not _LOOPBACK.match(url):
            return 0
        try:
            abrir = urllib.request.build_opener(urllib.request.ProxyHandler({}), auditor_datos._SinRedirecciones).open
            with abrir(urllib.request.Request(url, method="GET"), timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as error:
            return error.code
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException):
            return 0

    def contenedor_arriba(self, h) -> bool:
        """¿Corre el contenedor del servicio de la fila? (`docker compose ps -q --status running <servicio>` con salida)."""
        rc, out, _ = self.correr(argv_compose(h, "ps", h.servicio), h.carpeta, banco_pruebas.entorno_limpio(), 60)
        return rc == 0 and bool(out.strip())

    def docker_responde(self) -> bool:
        rc, _, _ = self.correr(["docker", "info"], None, banco_pruebas.entorno_limpio(), 20)
        return rc == 0

    def docker_desktop_abierto(self) -> bool:
        rc, out, _ = self.correr(["tasklist", "/FI", "IMAGENAME eq Docker Desktop.exe", "/NH"], None, banco_pruebas.entorno_limpio(), 20)
        return rc == 0 and "docker desktop.exe" in out.lower()

    def ubicar_docker_desktop(self, fijada: str = "") -> str:
        """Ruta de «Docker Desktop.exe» o «» (ver `ubicar_docker_desktop`). Solo mira: no abre nada."""
        return ubicar_docker_desktop(fijada)

    def abrir_docker_desktop(self, exe: str = "") -> bool:
        """Abre el programa que `ubicar_docker_desktop` encontró; si no hay ruta, prueba `docker desktop start` (CLI reciente)."""
        if exe:
            try:
                subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 creationflags=banco_pruebas.NO_VENTANA | getattr(subprocess, "DETACHED_PROCESS", 0))
                return True
            except OSError:
                return False
        rc, _, _ = self.correr(["docker", "desktop", "start"], None, banco_pruebas.entorno_limpio(), 60)
        return rc == 0

    def login(self, base: str, ruta: str, usuario: str, clave: str) -> tuple:
        """(estado, token|None). POST de un solo intento a 127.0.0.1; sin proxy, sin redirecciones, respuesta con tope."""
        if not auditor_datos.url_api_valida(base) or not ruta.startswith("/api/"):
            return 0, None
        cuerpo = json.dumps({"username": usuario, "password": clave}).encode("utf-8")
        peticion = urllib.request.Request(base.rstrip("/") + ruta, data=cuerpo, method="POST",
                                          headers={"Content-Type": "application/json", "Accept": "application/json"})
        abrir = urllib.request.build_opener(urllib.request.ProxyHandler({}), auditor_datos._SinRedirecciones).open
        try:
            with abrir(peticion, timeout=10) as r:
                datos = json.loads(r.read(65536).decode("utf-8", "replace"))
                token = datos.get("token") if isinstance(datos, dict) else None
                return r.status, token if isinstance(token, str) and token.count(".") == 2 else None
        except urllib.error.HTTPError as error:
            return error.code, None
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException):
            return 0, None


def _docker_fijado(brain) -> str:
    """`laboratorio_artex_2x.docker_desktop` de tu settings (solo lectura): la ruta de «Docker Desktop.exe» si la quieres fijar."""
    try:
        ruta = (brain.settings.get("laboratorio_artex_2x") or {}).get("docker_desktop", "")
    except (AttributeError, TypeError, ValueError):
        return ""
    return ruta if isinstance(ruta, str) else ""


def mundo(brain):
    return getattr(brain, "mundo_arrancador", None) or Mundo()


@dataclass
class Arranque:
    herramienta: str
    ya_corria: bool = False
    prendio_herramienta: bool = False
    prendio_docker: bool = False
    token_puesto: bool = False
    token_anterior: str = ""       # el que tenías antes (en memoria), para devolvértelo
    listo: bool = False
    avisos: list = field(default_factory=list)
    notas: list = field(default_factory=list)       # lo que se hizo, para el informe


# ------------------------------------------------------------------ permisos y bitácora

def _anotar(brain, h: Herramienta, accion: str, resultado: str):
    """Una línea por acción real: fecha, herramienta, acción y resultado. Nunca salidas, usuario, contraseña ni token."""
    from datetime import datetime
    from core.permissions import audit
    ruta = banco_pruebas.ruta_bitacora(brain).with_name("arrancador_lab.jsonl")
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(json.dumps(audit.redacted({"fecha": datetime.now().isoformat(timespec="seconds"), "herramienta": h.nombre,
                                               "accion": accion, "resultado": resultado}), ensure_ascii=False) + "\n")
    except OSError:
        pass


def _permiso(brain, engine, ask, ficha: str, detalle: str, nivel=EJECUTAR):
    return puerta(brain.settings, engine, Request("comando", "ejecutar", ficha, nivel=nivel, origen="laboratorio-arrancador", detalle=detalle), ask)


def _responde(h, m) -> bool:
    """Con URL de salud: responde 2xx/3xx. Sin puertos: el contenedor del servicio está arriba."""
    return m.contenedor_arriba(h) if h.servicio else 200 <= m.salud(h.salud) < 400


def _donde(h) -> str:
    return f"el contenedor «{h.servicio}»" if h.servicio else h.salud


def _esperar_salud(h, m, tope=TOPE_SALUD_S) -> bool:
    esperado = 0
    while True:
        if _responde(h, m):
            return True
        if esperado >= tope:
            return False
        m.esperar(PASO_S)
        esperado += PASO_S


def _entorno(h) -> dict:
    """Sin claves ni DOCKER_*/COMPOSE_*; y la IP de publicación forzada a 127.0.0.1 (el entorno gana al .env del compose)."""
    return banco_pruebas.entorno_limpio(((h.bind_env, "127.0.0.1"),) if h.bind_env else ())


def _compose(brain, engine, ask, h, m, verbo: str, detalle: str):
    """(ok, motivo, salida). Un `docker compose -f … <verbo>` de la fila, con tu «sí»."""
    argv = argv_compose(h, verbo)
    paso = _permiso(brain, engine, ask, " ".join(argv), f"{detalle} Corre en tu PC dentro de {h.carpeta}. {banco_pruebas.aviso_descarga(' '.join(argv))} Publica solo en 127.0.0.1" + (f" (fuerzo {h.bind_env}=127.0.0.1)" if h.bind_env else "; esta fila no tiene variable para fijarlo: revisa su compose") + ".")
    if not paso:
        return False, paso.motivo or f"No dijiste que sí a `docker compose {verbo}`.", ""
    rc, out, _ = m.correr(argv, h.carpeta, _entorno(h), h.tope_up_s if verbo == "up" else 180)
    _anotar(brain, h, f"compose {verbo}", "ok" if rc == 0 else f"código {rc}")
    # sin el stderr de docker: suele traer rutas con tu nombre de usuario (el detalle queda en `docker compose logs`)
    return (rc == 0), ("" if rc == 0 else f"`docker compose {verbo}` falló (código {rc}); mira `docker compose logs` en {h.carpeta}"), out


# ------------------------------------------------------------------ arrancar

def asegurar(brain, nombre: str, engine, ask, arranques=None) -> Arranque:
    """Deja la herramienta respondiendo (o dice por qué no). No revienta: todo lo que falla vuelve como aviso."""
    a = Arranque(nombre)
    if arranques is not None:
        arranques.append(a)          # antes de la primera acción: `cerrar` siempre sabe qué hay que deshacer
    h = REGISTRO.get(nombre)
    if h is None:
        a.avisos.append(f"{nombre}: {DESHABILITADAS[nombre]}" if nombre in DESHABILITADAS else f"No conozco la herramienta «{nombre}» del laboratorio.")
        return a
    motivo = invalida(h, banco_pruebas.raiz_lab(brain))
    if motivo:
        a.avisos.append(f"{nombre}: la fila del registro no vale ({motivo}); no arranco nada.")
        return a
    if not banco_pruebas.modo_real(brain):
        a.avisos.append(f"{nombre}: modo simulado, no arranco nada.")
        return a
    m = mundo(brain)
    try:
        if _responde(h, m):
            a.ya_corria = a.listo = True
            a.notas.append(f"{nombre} ya estaba corriendo (no lo prendí yo, así que no lo apagaré).")
        else:
            _levantar(brain, h, m, engine, ask, a)
        if a.listo and h.login:
            _asegurar_token(brain, h, m, engine, ask, a)
    except Exception as error:               # KeyboardInterrupt no: sube, pero `cerrar` (en revisar) limpia el token
        a.listo = False
        a.avisos.append(f"{nombre}: el arranque falló ({type(error).__name__}).")
    return a


def _aislada(h, m) -> str:
    """'' si el compose de la fila (ya resuelto por `docker compose config`) no publica puertos y todas sus redes son internas; si no, el motivo."""
    rc, out, _ = m.correr(["docker", "compose", *[x for f in h.archivos for x in ("-f", f)], "config", "--format", "json"], h.carpeta, _entorno(h), 60)
    try:
        cfg = json.loads(out) if rc == 0 else None
    except ValueError:
        cfg = None
    if not isinstance(cfg, dict):
        return "no pude comprobar su compose (`docker compose config`): sin esa comprobación no lo expongo."
    for nombre, svc in (cfg.get("services") or {}).items():
        if not isinstance(svc, dict):
            return "su compose tiene un servicio ilegible."
        if svc.get("ports"):
            return f"el servicio «{nombre}» publica puertos: Camelot es vulnerable a propósito y no puede quedar expuesto."
        if svc.get("network_mode") or not svc.get("networks"):
            return f"el servicio «{nombre}» no usa una red propia del compose."
    redes = cfg.get("networks") or {}
    if not redes or not all(isinstance(r, dict) and r.get("internal") is True for r in redes.values()):
        return "alguna red de su compose no es `internal: true` (tendría salida a internet)."
    return ""


def _levantar(brain, h, m, engine, ask, a: Arranque):
    if not m.docker_responde():
        exe = m.ubicar_docker_desktop(_docker_fijado(brain)) if not m.docker_desktop_abierto() else ""
        como = (f"el programa de tu PC ({exe})" if exe else "ya está abierto; solo espero a que quede listo" if m.docker_desktop_abierto()
                else "con `docker desktop start` (no encontré el programa en las rutas habituales)")
        paso = _permiso(brain, engine, ask, f"abrir Docker Desktop: {exe or 'docker desktop start'}", f"Docker no responde. Abro Docker Desktop: {como}; no instala nada.")
        if not paso:
            a.avisos.append(f"{h.nombre}: Docker no está corriendo y " + (paso.motivo or "no dijiste que sí a abrir Docker Desktop."))
            return
        if m.docker_desktop_abierto():
            a.notas.append("Docker Desktop ya estaba abierto (no lo abrí yo); espero a que quede listo.")
        elif not m.abrir_docker_desktop(exe):
            _anotar(brain, h, "abrir Docker Desktop", "no se pudo")
            a.avisos.append(f"{h.nombre}: no pude abrir Docker Desktop (ni con su ruta ni con `docker desktop start`). Ábrelo tú, o fija la ruta en "
                            "settings: \"laboratorio_artex_2x\": {\"docker_desktop\": \"C:\\\\…\\\\Docker Desktop.exe\"}.")
            return
        else:
            a.prendio_docker = True
            _anotar(brain, h, "abrir Docker Desktop", "ok")
        esperado = 0
        while not m.docker_responde():
            if esperado >= TOPE_DOCKER_S:
                a.avisos.append(f"{h.nombre}: Docker Desktop no quedó listo (`docker info`) en {TOPE_DOCKER_S} s; el primer arranque puede tardar más: espera a que diga «running» y reintenta.")
                return
            m.esperar(PASO_S)
            esperado += PASO_S
        if a.prendio_docker:
            a.notas.append(f"Asia abrió Docker Desktop y `docker info` respondió tras ~{esperado} s.")
    if h.servicio:
        motivo = _aislada(h, m)
        if motivo:
            a.avisos.append(f"{h.nombre}: no lo levanto, {motivo}")
            return
    ya_arriba = bool(m.correr(argv_compose(h, "ps"), h.carpeta, _entorno(h), 60)[1].strip())   # ya corría (solo no respondía): no es de Asia
    ok, motivo, _ = _compose(brain, engine, ask, h, m, "up", f"{h.nombre} no responde en {_donde(h)}. Lo levanto con docker compose up -d.")
    if not ok:
        a.avisos.append(f"{h.nombre}: {motivo}")
        return
    a.prendio_herramienta = not ya_arriba
    if _esperar_salud(h, m):
        a.listo = True
        a.notas.append(f"Asia levantó {h.nombre} (docker compose up -d) y respondió.")
        return
    # responde vacío / 000: un restart, con tu «sí»
    ok, motivo, _ = _compose(brain, engine, ask, h, m, "restart", f"{h.nombre} no respondió en {TOPE_SALUD_S} s tras el up (vacío/000). Lo reinicio una vez.")
    if not ok:
        a.avisos.append(f"{h.nombre}: no respondió y {motivo}")
        return
    if _esperar_salud(h, m):
        a.listo = True
        a.notas.append(f"Asia levantó {h.nombre} (up + un restart) y respondió.")
    else:
        a.avisos.append(f"{h.nombre}: no respondió en {_donde(h)} ni tras el restart ({TOPE_SALUD_S} s + {TOPE_SALUD_S} s). Revisa `docker compose logs` en {h.carpeta}.")


# ------------------------------------------------------------------ token

def _sonda(brain, h, base: str) -> int:
    http = getattr(brain, "http_auditor", None)
    estado, _ = http(h.sonda_sesion) if http else auditor_datos.pedir_http(base, h.sonda_sesion)
    return estado


def _asegurar_token(brain, h, m, engine, ask, a: Arranque):
    base = h.salud.split("/api/", 1)[0]
    if _sonda(brain, h, base) not in (401, 403):
        return                                          # con token válido (o sin auth): nada que hacer
    from core.x2 import secreto
    pedir = getattr(brain, "pedir_secreto_arrancador", None) or secreto.pedir
    paso = _permiso(brain, engine, ask, f"login en {base}{h.login}",
                    f"{h.nombre} pide sesión y {VARIABLE_TOKEN} falta o no vale. Te pido usuario y contraseña ocultos y hago UN login a 127.0.0.1; "
                    "el token queda solo en la memoria de Asia (nunca en disco) y se borra al terminar.", nivel=RED)
    if not paso:
        a.avisos.append(f"{h.nombre}: sin sesión (401) y " + (paso.motivo or "no dijiste que sí al login") + f". Pon {VARIABLE_TOKEN} tú mismo y reintenta.")
        return
    usuario = pedir(f"Usuario de {h.nombre} (oculto): ")
    clave = pedir(f"Contraseña de {h.nombre} (oculta): ") if usuario else None
    if not usuario or not clave:
        a.avisos.append(f"{h.nombre}: sin sesión (401) y no pude pedir usuario/contraseña ocultos (¿sin terminal?). Pon {VARIABLE_TOKEN} tú mismo y reintenta.")
        return
    estado, token = m.login(base, h.login, usuario, clave)
    usuario = clave = None
    _anotar(brain, h, "login", f"estado {estado}")
    if not token:
        a.avisos.append(f"{h.nombre}: el login no dio token (estado {estado}" + (": demasiados intentos, espera un rato" if estado == 429 else "") + "); sigo sin sesión.")
        return
    a.token_anterior = os.environ.get(VARIABLE_TOKEN, "")
    os.environ[VARIABLE_TOKEN] = token
    token = None
    a.token_puesto = True
    a.notas.append(f"Inicié sesión en {h.nombre} con tu usuario y contraseña; el token vive solo en la memoria de Asia durante esta revisión.")
    if _sonda(brain, h, base) in (401, 403):
        _quitar_token()
        a.token_puesto = False
        a.avisos.append(f"{h.nombre}: el token que obtuve tampoco fue aceptado; sigo sin sesión.")
        if a.token_anterior:
            os.environ[VARIABLE_TOKEN] = a.token_anterior   # el que había antes, tal cual (no lo toqué)


def _quitar_token():
    os.environ.pop(VARIABLE_TOKEN, None)


# ------------------------------------------------------------------ cerrar

def cerrar(brain, arranques, engine, ask) -> list:
    """Quita el token que Asia puso y pregunta si apaga lo que Asia prendió (solo eso). Devuelve líneas para el informe/pantalla."""
    L = []
    for a in arranques:
        if a.token_puesto:
            _quitar_token()
            a.token_puesto = False
            if a.token_anterior:
                os.environ[VARIABLE_TOKEN] = a.token_anterior
            L.append(f"{a.herramienta}: borré de la memoria el token que había pedido" + (" y dejé el que tenías." if a.token_anterior else "."))
        h = REGISTRO.get(a.herramienta)
        if h is None or not (a.prendio_herramienta or a.prendio_docker):
            continue
        m = mundo(brain)
        if a.prendio_herramienta:
            ok, motivo = _apagar(brain, engine, ask, h, m, ["docker", "compose", *[x for f in h.archivos for x in ("-f", f)], "stop"],
                                 f"La revisión terminó. ¿Apago {h.nombre}? Solo lo que Asia prendió: `docker compose stop` de {h.nombre}.", h.carpeta)
            L.append(f"{h.nombre}: " + ("lo apagué (lo había prendido Asia)." if ok else f"lo dejo prendido ({motivo})"))
        if a.prendio_docker:
            ok, motivo = _apagar(brain, engine, ask, h, m, ["docker", "desktop", "stop"],
                                 "¿Cierro también Docker Desktop? Lo abrió Asia en esta revisión.", None)
            L.append("Docker Desktop: " + ("lo cerré (lo había abierto Asia)." if ok else f"lo dejo abierto ({motivo})"))
    return L


def _apagar(brain, engine, ask, h, m, argv, detalle, cwd):
    paso = _permiso(brain, engine, ask, " ".join(argv), detalle)
    if not paso:
        return False, paso.motivo or "no dijiste que sí"
    rc, _, _ = m.correr(argv, cwd, _entorno(h), 120)
    _anotar(brain, h, " ".join(argv[:3] + argv[-1:]), "ok" if rc == 0 else f"código {rc}")
    return rc == 0, "" if rc == 0 else f"falló con código {rc}"


def simulacion(nombre: str = "artex") -> str:
    h = REGISTRO.get(nombre)
    if h is None:
        return ""
    return (f"  1b. {nombre}: si no responde en {_donde(h)}, con tu «sí» en cada acción: abrir Docker Desktop (si no corre), "
            f"`docker compose up -d` en {h.carpeta} (esperando hasta {TOPE_SALUD_S} s; si responde vacío, un restart) y, si pide sesión, "
            "usuario/contraseña ocultos para sacar el token (solo en memoria). Al final te pregunto si apago lo que Asia prendió.")
