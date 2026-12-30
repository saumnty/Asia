"""Runner REAL de Ghidra (headless) para el Laboratorio S+: solo análisis estático, nunca ejecuta el archivo.

Lo que hace, y lo que NO afirma (docs/planes/FALTA_SANTIAGO.md):
- Copia el archivo a una carpeta temporal con nombre neutro (su sha256): Ghidra y cmd.exe nunca ven el nombre original.
- Proyecto de Ghidra, scripts y perfil de usuario en carpetas temporales; se borran al terminar (también si falla).
- Un único script, el nuestro (ghidra_scripts/AsiaResumen.java), que solo lee el programa y escribe líneas «ASIA|clave|valor».
- Ghidra y el JDK salen de carpetas portables (sin tocar el PATH global): la orden se lanza sin shell, con entorno mínimo.
- Tope de tiempo y de RAM con un Job Object de Windows (mata todo el árbol si se pasa o si Asia se cierra). Sin admin.
- `sandbox` = «hay límites reales aplicados» (se calcula, no es una constante). `red` = False significa «no se le da red ni se
  usa un script que la pida»; **no hay un cortafuegos del sistema** (pide administrador): se dice en el resultado.
Lo que devuelve es dato de una herramienta, nunca una orden.
"""
import ctypes
import hashlib
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from core import plataforma

DEFECTO_GHIDRA = r"C:\herramientas\ghidra"
DEFECTO_JDK = r"C:\herramientas\jdk"
RAM_MAX_MB = 3072                # tope del árbol de procesos (Job Object)
MAXMEM_JVM = "2G"                # montón de la JVM de Ghidra, por debajo del tope del Job
TIEMPO_MAX_S = 420               # tope total de pared
TIEMPO_ANALISIS_S = 300          # por archivo, lo entiende Ghidra
MAX_LECTURA = 2 * 1024 * 1024    # lo que se lee del registro de Ghidra
MAX_ARCHIVO = 128 * 1024 * 1024
SCRIPT = Path(__file__).parent / "ghidra_scripts" / "AsiaResumen.java"
NOMBRE_SEGURO = re.compile(r"^[A-Za-z0-9_\-.]{1,80}$")
RUTA_SEGURA = re.compile(r"^[A-Za-z0-9_\-.:\\/ ]+$")


@dataclass(frozen=True)
class Instalacion:
    ghidra_dir: Path
    jdk_dir: Path

    @property
    def analizar(self) -> Path:
        return self.ghidra_dir / "support" / "analyzeHeadless.bat"

    @property
    def java(self) -> Path:
        return self.jdk_dir / "bin" / "java.exe"


def _con_ejecutable(base: Path, relativo: str):
    """La carpeta con `relativo` dentro: la propia o, si el zip trae una carpeta de nivel, esa."""
    if (base / relativo).is_file():
        return base
    if base.is_dir():
        for hijo in sorted(base.iterdir()):
            if hijo.is_dir() and (hijo / relativo).is_file():
                return hijo
    return None


def localizar(settings=None):
    """La instalación portable, o None. Las carpetas salen de `laboratorio_estatico.ghidra_dir` / `.jdk_dir` o de los defectos."""
    config = settings.get("laboratorio_estatico") if hasattr(settings, "get") else None
    config = config if isinstance(config, dict) else {}
    g = _con_ejecutable(Path(str(config.get("ghidra_dir") or DEFECTO_GHIDRA)), "support/analyzeHeadless.bat")
    j = _con_ejecutable(Path(str(config.get("jdk_dir") or DEFECTO_JDK)), "bin/java.exe")
    if g is None or j is None:
        return None
    return Instalacion(g, j)


# ------------------------------------------------------------------ Job Object (límites sin administrador)
class _Limites(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", ctypes.c_uint32),
                ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", ctypes.c_uint32), ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32),
                ("SchedulingClass", ctypes.c_uint32)]


class _EntradaSalida(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                              "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class _Extendida(ctypes.Structure):
    _fields_ = [("Basic", _Limites), ("Io", _EntradaSalida), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


JOB_MEMORIA = 0x00000200
JOB_PROCESOS = 0x00000008
JOB_CERRAR_MATA = 0x00002000
CREATE_SUSPENDED = 0x00000004
CREATE_NO_WINDOW = 0x08000000
PROCESS_ALL = 0x1F0FFF


def hay_job() -> bool:
    return plataforma.es_windows()


def crear_job(ram_mb: int, procesos: int = 16):
    """Un Job Object con tope de memoria y de procesos que mata a todos al cerrarse. None si no se pudo (no se finge)."""
    if not hay_job():
        return None
    k = ctypes.windll.kernel32
    k.CreateJobObjectW.restype = ctypes.c_void_p
    job = k.CreateJobObjectW(None, None)
    if not job:
        return None
    info = _Extendida()
    info.Basic.LimitFlags = JOB_MEMORIA | JOB_PROCESOS | JOB_CERRAR_MATA
    info.Basic.ActiveProcessLimit = procesos
    info.JobMemoryLimit = ram_mb * 1024 * 1024
    if not k.SetInformationJobObject(ctypes.c_void_p(job), 9, ctypes.byref(info), ctypes.sizeof(info)):
        k.CloseHandle(ctypes.c_void_p(job))
        return None
    return job


def _cerrar_job(job):
    if job:
        ctypes.windll.kernel32.TerminateJobObject(ctypes.c_void_p(job), 1)
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(job))


def _pico(job) -> int:
    """Memoria máxima que llegó a usar el árbol de procesos (bytes), o 0."""
    info = _Extendida()
    try:
        ok = ctypes.windll.kernel32.QueryInformationJobObject(ctypes.c_void_p(job), 9, ctypes.byref(info), ctypes.sizeof(info), None)
    except OSError:
        return 0
    return int(info.PeakJobMemoryUsed) if ok else 0


def lanzar_en_job(orden, env, cwd, salida, job, tiempo_s):
    """Lanza `orden` (lista, sin shell) suspendido, lo mete en el Job y lo reanuda; espera con tope. (codigo, tiempo_agotado, pico_bytes)."""
    k = ctypes.windll.kernel32
    with open(salida, "wb") as f:
        p = subprocess.Popen(orden, env=env, cwd=cwd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, shell=False,
                             creationflags=CREATE_SUSPENDED | CREATE_NO_WINDOW)
        try:
            k.OpenProcess.restype = ctypes.c_void_p
            manejador = k.OpenProcess(PROCESS_ALL, False, p.pid)
            if not k.AssignProcessToJobObject(ctypes.c_void_p(job), ctypes.c_void_p(manejador)):
                p.kill()
                raise OSError("no pude meter el proceso en el Job Object")
            ctypes.windll.ntdll.NtResumeProcess(ctypes.c_void_p(manejador))
            k.CloseHandle(ctypes.c_void_p(manejador))
            try:
                codigo, agotado = p.wait(timeout=tiempo_s), False
            except subprocess.TimeoutExpired:
                codigo, agotado = None, True
            return codigo, agotado, _pico(job)
        finally:
            _cerrar_job(job)
            try:
                p.kill()
            except OSError:
                pass


# ------------------------------------------------------------------ runner
def _entorno(inst: Instalacion, raiz: Path) -> dict:
    sistema = os.environ.get("SystemRoot", r"C:\Windows")
    perfil = raiz / "perfil"
    perfil.mkdir(exist_ok=True)
    return {"SystemRoot": sistema, "windir": sistema, "ComSpec": os.path.join(sistema, "System32", "cmd.exe"),
            "PATH": f"{inst.jdk_dir / 'bin'};{os.path.join(sistema, 'System32')}", "JAVA_HOME": str(inst.jdk_dir),
            "TEMP": str(raiz), "TMP": str(raiz), "USERPROFILE": str(perfil), "APPDATA": str(perfil), "LOCALAPPDATA": str(perfil),
            "HOME": str(perfil), "MAXMEM": MAXMEM_JVM, "JAVA_TOOL_OPTIONS": f"-Duser.home={perfil}"}


def orden_headless(inst: Instalacion, proyecto: Path, copia: Path, scripts: Path, tiempo_analisis=TIEMPO_ANALISIS_S, nonce="x") -> list:
    """Solo importa, analiza, corre NUESTRO script y borra el proyecto. Todo argumento es una ruta temporal o una constante."""
    partes = [str(inst.analizar), str(proyecto), "asia_lab", "-import", str(copia), "-scriptPath", str(scripts), "-postScript",
              "AsiaResumen.java", nonce, "-deleteProject", "-analysisTimeoutPerFile", str(int(tiempo_analisis))]
    for p in partes[1:]:
        if not RUTA_SEGURA.match(p) or any(c in p for c in '&|<>^%"!'):
            raise ValueError("un argumento trae caracteres que cmd.exe interpretaría")
    return partes


def hallazgos_de(texto: str, nonce: str = "") -> list:
    """Solo las líneas que escribió NUESTRO script («<nonce>|ASIA|clave|valor»); con un nonce aleatorio por corrida, un binario que
    imprima «ASIA|…» en sus cadenas no puede falsificar el resultado. El resto del registro de Ghidra se descarta."""
    salida = []
    marca = f"{nonce}|ASIA|" if nonce else "ASIA|"
    for linea in texto.splitlines():
        i = linea.find(marca)
        if i < 0:
            continue
        partes = linea[i + len(marca) - 5:].rstrip().removesuffix("(GhidraScript)").rstrip().split("|", 2)
        if len(partes) == 3 and partes[1] != "fin":
            salida.append(f"{partes[1]}: {partes[2]}".strip())
    return salida


REGLA_FIREWALL = "Asia - Ghidra java.exe sin salida de red"


def cortafuegos(java, ejecutar=None) -> str:
    """"activa" si una regla de SALIDA habilitada bloquea ese java.exe, "no" si no hay, "?" si no se pudo mirar. Solo lee
    (netsh no pide administrador para mostrar reglas) y no cambia nada."""
    import re
    import subprocess

    def real(orden):
        r = subprocess.run(orden, capture_output=True, timeout=15, check=False, shell=False)
        return r.returncode, r.stdout.decode("cp850", "replace") + r.stderr.decode("cp850", "replace")

    try:
        codigo, salida = (ejecutar or real)(["netsh", "advfirewall", "firewall", "show", "rule", f"name={REGLA_FIREWALL}", "verbose"])
    except (OSError, subprocess.SubprocessError):
        return "?"

    if REGLA_FIREWALL.lower() not in salida.lower():
        return "no" if codigo in (0, 1) else "?"

    bloque = salida.lower()
    mismo = str(java).lower() in bloque
    bloquea = re.search(r"\b(block|bloquear)\b", bloque) is not None
    sale = re.search(r"\b(out|salida)\b", bloque) is not None
    apagada = re.search(r"(enabled|habilitada)\s*:\s*(no)\b", bloque) is not None
    return "activa" if mismo and bloquea and sale and not apagada else "no"


class GhidraRunner:
    """Se inyecta como `brain.runner_ghidra`. `sandbox` y `red` los lee el adaptador antes de lanzar nada."""

    red = False

    def __init__(self, inst: Instalacion, ram_mb=RAM_MAX_MB, tiempo_s=TIEMPO_MAX_S, lanzar=lanzar_en_job, job=crear_job,
                 firewall=None):
        self.inst, self.ram_mb, self.tiempo_s, self._lanzar, self._job = inst, ram_mb, tiempo_s, lanzar, job
        self.firewall = firewall            # (java.exe) -> "activa" | "no" | "?"; en las pruebas se inyecta
        self.ultimo = {}

    @property
    def sandbox(self) -> bool:
        """True solo si los límites reales (Job Object) se pueden aplicar en este equipo; se comprueba creando uno de verdad."""
        job = self._job(self.ram_mb)
        if job:
            _cerrar_job(job)
        return bool(job)

    BASE_AISLAMIENTO = "proceso aparte con tope de RAM y de tiempo (Job Object), carpetas temporales que se borran y sin shell"

    @property
    def aislamiento(self) -> str:
        """Lo anterior más lo que dice el cortafuegos de Windows ahora mismo (scripts\\x2\\firewall_ghidra.ps1 pone la regla)."""
        estado = (self.firewall or cortafuegos)(self.inst.java)

        if estado == "activa":
            red = f"cortafuegos de Windows: la salida de red de {self.inst.java.name} está BLOQUEADA por la regla «{REGLA_FIREWALL}»"
        elif estado == "no":
            red = ("sin cortafuegos propio: no se le da red, pero Windows no la bloquea (corre scripts\\x2\\firewall_ghidra.ps1 "
                   "como administrador para bloquear la salida de su java.exe)")
        else:
            red = "no pude comprobar el cortafuegos de Windows: no doy por bloqueada su salida de red"

        return f"{self.BASE_AISLAMIENTO}; {red}"

    def __call__(self, nombre, orden, ruta):
        if nombre != "ghidra":
            raise ValueError("este runner solo hace Ghidra")
        ruta = Path(ruta)
        if not SCRIPT.is_file():
            raise FileNotFoundError("falta el script de Asia para Ghidra")
        if not ruta.is_file() or ruta.is_symlink() or ruta.stat().st_size > MAX_ARCHIVO:
            raise ValueError("no es un archivo analizable")
        t0 = time.monotonic()
        raiz = Path(tempfile.mkdtemp(prefix="asia_ghidra_"))
        try:
            h = hashlib.sha256()
            copia = raiz / "entrada"
            copia.mkdir()
            with open(ruta, "rb") as origen:
                datos = origen.read(MAX_ARCHIVO + 1)
            if len(datos) > MAX_ARCHIVO:
                raise ValueError("pesa más de lo permitido")
            h.update(datos)
            destino = copia / f"m_{h.hexdigest()[:16]}.bin"
            destino.write_bytes(datos)
            scripts = raiz / "scripts"
            scripts.mkdir()
            shutil.copy2(SCRIPT, scripts / SCRIPT.name)
            proyecto = raiz / "proyecto"
            proyecto.mkdir()
            nonce = secrets.token_hex(8)
            cmd = orden_headless(self.inst, proyecto, destino, scripts, nonce=nonce)
            job = self._job(self.ram_mb)
            if not job:
                raise OSError("no hay límites de RAM disponibles: no lanzo Ghidra sin ellos")
            registro = raiz / "ghidra.log"
            codigo, agotado, pico = self._lanzar(cmd, _entorno(self.inst, raiz), str(raiz), str(registro), job, self.tiempo_s)
            texto = ""
            try:
                with open(registro, "rb") as f:
                    texto = f.read(MAX_LECTURA).decode("utf-8", "replace")
            except OSError:
                pass
            lineas = hallazgos_de(texto, nonce)
            self.ultimo = {"segundos": round(time.monotonic() - t0, 1), "codigo": codigo, "agotado": agotado,
                           "completo": f"{nonce}|ASIA|fin|ok" in texto, "sha256": h.hexdigest(), "pico_ram_mb": round(pico / 1048576)}
            if agotado:
                lineas.append(f"aviso: Ghidra pasó el tope de {self.tiempo_s} s y se detuvo; el resultado es parcial")
            elif not self.ultimo["completo"]:
                lineas.append(f"aviso: Ghidra terminó sin completar el resumen (código {codigo}); el resultado es parcial")
            return {"hallazgos": lineas}
        finally:
            shutil.rmtree(raiz, ignore_errors=True)


def crear_runner(settings=None):
    """El runner real si Ghidra y el JDK portables están, o None (el adaptador dice entonces que no está conectado)."""
    inst = localizar(settings)
    return GhidraRunner(inst) if inst else None
