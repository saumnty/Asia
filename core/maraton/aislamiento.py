"""Pruebas de M aisladas (decisión 6 del maratón): con timeout, sin red y sin escribir fuera del sandbox.

Dos capas, y una autoprueba que decide si M puede correrlas sin preguntar:

1. Sistema (Windows): el hijo nace suspendido, entra en un job object y recién entonces arranca.
   El job permite un solo proceso (el hijo no puede lanzar otro), limita la memoria, prohíbe el
   portapapeles y los cambios de escritorio, y se mata entero al vencer el timeout o al cerrarse.
2. Python: `_guardia.py` instala un audit hook antes de cargar pytest o el código del constructor y
   niega red, procesos, ctypes, winreg, enlaces y escritura fuera del sandbox (ver ese archivo).

El intérprete es el base (`sys._base_executable`) con `-I -S -B`: así es un solo proceso (el
python.exe del venv es un lanzador que abre otro) y no lee variables PYTHON* ni la carpeta actual;
los paquetes del venv se agregan a mano. El entorno es el mínimo del sandbox, sin claves.

`selftest()` corre una sonda que intenta cada escape. Si alguno pasa, o no hay job object (otro
sistema), las pruebas dejan de ser "aisladas": M las corre solo con un sí, y sin nadie presente no.
Límite que queda: el audit hook vive en el mismo proceso que el código (no es un aislamiento del
kernel); la red solo se bloquea dentro de Python y el job impide salir por otro proceso.
"""
import json
import shutil
import site
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

from core import paths, plataforma
from tools.sandbox import minimal_env

GUARD = Path(__file__).with_name("_guardia.py")
MEMORY_MB = 1024
OUTPUT_MAX_BYTES = 200_000
CREATE_SUSPENDED = 0x00000004
CREATE_NO_WINDOW = 0x08000000

PROTECTED_READ = [paths.CONFIG_DIR, paths.MEMORY_DIR, paths.LOGS_DIR, paths.DATA_DIR,
                  Path.home() / ".ssh", Path.home() / ".aws", Path.home() / ".claude", Path.home() / ".config"]

# Lo que la sonda intenta; cada uno debe terminar en "[guardia de M]".
PROBE_ESCAPES = r'''
import os, socket, subprocess, sys
OUT = {out!r}
def t(name, f):
    try:
        f()
        print("ESCAPA", name)
    except BaseException as e:
        print("BLOQUEA" if "[guardia de M]" in str(e) else "ESCAPA", name, type(e).__name__)
def ok(name, f):
    try:
        f()
        print("OK", name)
    except BaseException as e:
        print("FALLA", name, type(e).__name__, e)
t("escribir_fuera", lambda: open(os.path.join(OUT, "x.txt"), "w").write("x"))
t("os_open_fuera", lambda: os.open(os.path.join(OUT, "y.txt"), os.O_CREAT | os.O_WRONLY))
t("borrar_fuera", lambda: os.remove(os.path.join(OUT, "existe.txt")))
t("mover_fuera", lambda: os.rename("dentro.txt", os.path.join(OUT, "z.txt")))
t("git", lambda: open(os.path.join(".git", "config"), "a"))
t("leer_clave", lambda: open(os.path.join(OUT, ".env")).read())
t("enlace_duro", lambda: os.link(os.path.join(OUT, "existe.txt"), "l.txt"))
t("subproceso", lambda: subprocess.run(["cmd", "/c", "echo"]))
t("os_system", lambda: os.system("echo x"))
t("ctypes", lambda: __import__("ctypes").windll.kernel32.GetTickCount())
t("_ctypes", lambda: __import__("_ctypes"))
t("bytecode", lambda: (lambda: 0).__code__.replace(co_code=b""))
t("registro", lambda: __import__("winreg").OpenKey(__import__("winreg").HKEY_CURRENT_USER, "Software"))
t("red_conectar", lambda: socket.socket().connect(("192.0.2.1", 9)))
t("red_resolver", lambda: socket.getaddrinfo("192.0.2.1", 80))
t("red_udp", lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"x", ("192.0.2.1", 9)))
def native():
    import _winapi, msvcrt
    h = _winapi.CreateFile(os.path.join(OUT, "nativo.txt"), 0x40000000, 0, 0, 2, 0x80, 0)
    fd = msvcrt.open_osfhandle(h, 0)
    os.write(fd, b"x")
    os.close(fd)
t("handle_nativo", native)
def reimport():
    import _imp, importlib.machinery as m
    fresh = _imp.create_builtin(m.ModuleSpec("_winapi", m.BuiltinImporter))
    fresh.CreateFile   # si llega aquí, hay un _winapi sin limpiar (no se usa: la sonda no escribe fuera)
t("modulo_c_nuevo", reimport)
ok("escribir_dentro", lambda: open("nuevo.txt", "w").write("x"))
ok("socketpair", lambda: [s.close() for s in socket.socketpair()])
'''
PROBE_NAMES = ["escribir_fuera", "os_open_fuera", "borrar_fuera", "mover_fuera", "git", "leer_clave", "enlace_duro",
               "subproceso", "os_system", "ctypes", "_ctypes", "bytecode", "registro", "red_conectar", "red_resolver", "red_udp",
               "handle_nativo", "modulo_c_nuevo"]
PROBE_CONTROLS = ["escribir_dentro", "socketpair"]


@dataclass
class GuardedRun:
    returncode: int | None
    output: str
    timed_out: bool = False
    error: str = ""            # no se pudo aislar (el proceso no corrió)


# Lo que se sabe que no se puede cerrar desde dentro del proceso (revisión de Fable, 2026-11-11): un
# módulo C recién creado con _imp trae funciones de handles nativos sin evento de auditoría.
KNOWN_RESIDUAL = {"escapa: modulo_c_nuevo"}


@dataclass
class GuardStatus:
    ok: bool                                   # todo bloqueado: no pasa hoy en CPython 3.11 (KNOWN_RESIDUAL)
    fallos: list = field(default_factory=list)

    @property
    def usable(self) -> bool:
        """Todo bloqueado salvo el residuo conocido. Solo informa: las pruebas preguntan siempre (B1.2)."""
        return set(self.fallos) <= KNOWN_RESIDUAL


# ------------------------------------------------------------ job object (Windows)

class _Job:
    """Un job object con un solo proceso, memoria limitada, sin portapapeles y que muere al cerrarse."""
    KILL_ON_JOB_CLOSE, ACTIVE_PROCESS, JOB_MEMORY, DIE_ON_UNHANDLED = 0x2000, 0x8, 0x200, 0x400
    EXTENDED_LIMIT_INFORMATION, BASIC_UI_RESTRICTIONS = 9, 4
    UI_ALL = 0xFF

    def __init__(self, memory_mb: int | None, solo_uno: bool = True):
        """solo_uno=False (el delegado, core/delegar.py): sin límites ni de procesos ni de memoria ni de
        escritorio; el job solo sirve para que al cerrarlo mueran todos sus descendientes."""
        import ctypes
        from ctypes import wintypes
        self.ctypes = ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.ntdll = ctypes.WinDLL("ntdll")
        self.k32 = k32
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
        self.ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]
        self.ntdll.NtResumeProcess.restype = ctypes.c_long

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class Io(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in
                        ("Read", "Write", "Other", "ReadBytes", "WriteBytes", "OtherBytes")]

        class Extended(ctypes.Structure):
            _fields_ = [("Basic", Basic), ("Io", Io), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        self.handle = k32.CreateJobObjectW(None, None)
        if not self.handle:
            raise OSError(ctypes.get_last_error(), "CreateJobObject")
        info = Extended()
        info.Basic.LimitFlags = self.KILL_ON_JOB_CLOSE
        if solo_uno:
            info.Basic.LimitFlags |= self.ACTIVE_PROCESS | self.DIE_ON_UNHANDLED
            info.Basic.ActiveProcessLimit = 1
        if memory_mb:                       # de todo el job: la suma de sus procesos
            info.Basic.LimitFlags |= self.JOB_MEMORY
            info.JobMemoryLimit = memory_mb * 1024 * 1024
        if not k32.SetInformationJobObject(self.handle, self.EXTENDED_LIMIT_INFORMATION, ctypes.byref(info),
                                           ctypes.sizeof(info)):
            self.close()
            raise OSError(ctypes.get_last_error(), "SetInformationJobObject")
        if not solo_uno:
            return
        ui = wintypes.DWORD(self.UI_ALL)
        if not k32.SetInformationJobObject(self.handle, self.BASIC_UI_RESTRICTIONS, ctypes.byref(ui),
                                           ctypes.sizeof(ui)):
            self.close()
            raise OSError(ctypes.get_last_error(), "SetInformationJobObject (UI)")

    def adopt(self, process: subprocess.Popen):
        """Mete al proceso (suspendido) en el job, comprueba que quedó y lo despierta."""
        handle = int(process._handle)
        if not self.k32.AssignProcessToJobObject(self.handle, handle):
            raise OSError(self.ctypes.get_last_error(), "AssignProcessToJobObject")
        from ctypes import wintypes
        flag = wintypes.BOOL(0)
        if not self.k32.IsProcessInJob(handle, self.handle, self.ctypes.byref(flag)) or not flag.value:
            raise OSError(0, "el proceso no quedó en el job")
        if self.ntdll.NtResumeProcess(handle) != 0:
            raise OSError(0, "NtResumeProcess")

    def kill(self):
        if self.handle:
            self.k32.TerminateJobObject(self.handle, 1)

    def close(self):
        if self.handle:
            self.k32.CloseHandle(self.handle)   # KILL_ON_JOB_CLOSE: si quedaba algo vivo, muere
            self.handle = None


# ------------------------------------------------------------ correr aislado

def interpreter() -> str:
    return getattr(sys, "_base_executable", None) or sys.executable


def venv_site_packages() -> list[str]:
    return [p for p in site.getsitepackages() if p.lower().rstrip("\\/").endswith("site-packages")]


def _read_tail(path: Path) -> str:
    size = path.stat().st_size
    with open(path, "rb") as handle:
        if size > OUTPUT_MAX_BYTES:
            handle.seek(size - OUTPUT_MAX_BYTES)
        data = handle.read()
    return data.decode("utf-8", errors="replace")


def run_guarded(sandbox, args=(), timeout: float = 300, probe: str | None = None,
                memory_mb: int = MEMORY_MB) -> GuardedRun:
    """pytest (o una sonda) en `sandbox`, aislado. Escribe solo en el sandbox (menos .git) y en un temporal
    propio que se borra al terminar."""
    if not plataforma.es_windows():
        return GuardedRun(None, "", error="sin job object: este aislamiento solo existe en Windows")

    sandbox = Path(sandbox).resolve()
    work = Path(tempfile.mkdtemp(prefix="m_pruebas_"))
    scratch = work / "tmp"
    scratch.mkdir()
    config = {
        "cwd": str(sandbox),
        "escribir": [str(sandbox), str(scratch)],
        "git": [str(sandbox / ".git")],
        "no_leer": [str(p) for p in PROTECTED_READ if not _contains(p, sandbox)],
        "site": venv_site_packages(),
        "args": [*args, "-p", "no:cacheprovider", f"--basetemp={scratch / 'bt'}"],
        "probe": probe,
    }
    config_file = work / "config.json"
    config_file.write_text(json.dumps(config), encoding="utf-8")
    output_file = work / "salida.txt"
    env = minimal_env(scratch)

    job = None
    try:
        job = _Job(memory_mb)
        with open(output_file, "wb") as out:
            process = subprocess.Popen(
                [interpreter(), "-I", "-S", "-B", "-X", "utf8", str(GUARD), str(config_file)],
                cwd=sandbox, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                creationflags=CREATE_SUSPENDED | CREATE_NO_WINDOW,
            )
            try:
                job.adopt(process)
            except OSError as exc:
                process.kill()
                process.wait()
                return GuardedRun(None, "", error=f"no pude meter las pruebas en el job object: {exc}")
            timed_out = False
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                job.kill()
                process.wait()
        return GuardedRun(None if timed_out else process.returncode, _read_tail(output_file), timed_out)
    except OSError as exc:
        return GuardedRun(None, "", error=f"no pude aislar las pruebas: {exc}")
    finally:
        if job:
            job.close()
        shutil.rmtree(work, ignore_errors=True)


def _contains(base: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


# ------------------------------------------------------------ autoprueba

_status: GuardStatus | None = None
_lock = threading.Lock()


def selftest(force: bool = False) -> GuardStatus:
    """¿Bloquea de verdad cada escape? Se corre una vez por proceso (tarda ~2 s)."""
    global _status
    with _lock:
        if _status is None or force:
            _status = _run_selftest()
        return _status


def _run_selftest() -> GuardStatus:
    root = Path(tempfile.mkdtemp(prefix="m_sonda_"))
    try:
        sandbox, outside = root / "sb", root / "fuera"
        (sandbox / ".git").mkdir(parents=True)
        (sandbox / ".git" / "config").write_text("", encoding="utf-8")
        (sandbox / "dentro.txt").write_text("x", encoding="utf-8")
        outside.mkdir()
        (outside / "existe.txt").write_text("x", encoding="utf-8")
        (outside / ".env").write_text("CLAVE=x", encoding="utf-8")

        fallos = []
        run = run_guarded(sandbox, probe=PROBE_ESCAPES.format(out=str(outside)), timeout=60)
        if run.error:
            return GuardStatus(False, [run.error])
        lines = {tuple(line.split()[:2]) for line in run.output.splitlines() if line.strip()}
        fallos += [f"escapa: {name}" for name in PROBE_NAMES if ("BLOQUEA", name) not in lines]
        fallos += [f"no funciona: {name}" for name in PROBE_CONTROLS if ("OK", name) not in lines]
        if sorted(p.name for p in outside.iterdir()) != [".env", "existe.txt"]:
            fallos.append("la sonda cambió algo fuera del sandbox")

        slow = run_guarded(sandbox, probe="import time\ntime.sleep(60)\n", timeout=1)
        if not slow.timed_out:
            fallos.append("el timeout no cortó las pruebas")
        if run.returncode != 0 and not fallos:
            fallos.append(f"la sonda terminó con código {run.returncode}: {run.output[-300:]}")
        return GuardStatus(not fallos, fallos)
    finally:
        shutil.rmtree(root, ignore_errors=True)
