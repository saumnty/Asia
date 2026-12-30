"""Z4: ocultar ventanas ajenas en modo silencioso (docs/planes/Z4_PLAN.md).

Minimiza las ventanas de las apps de una lista que eliges y las restaura. Aquí
viven la capa de Windows (Win32Api, con ctypes) y la lógica, que recibe esa capa
como parámetro: las pruebas le pasan una falsa. Nada de este módulo pregunta ni
decide si se puede: eso es de core/actions/hide.py y del motor de permisos.

Una app se identifica por su .exe en minúsculas o, si es empaquetada y no se
puede saber su .exe, por "aumid:<familia>". Los títulos de las ventanas solo se
leen para las apps a las que pusiste un filtro de título; se comparan en memoria
y nunca se guardan ni se muestran.

A disco van tu lista (data/ventanas/lista.json) y, mientras haya ventanas
minimizadas por Asia, sus datos técnicos (data/ventanas/minimizadas.json).
"""
import json
import re
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from core import paths, plataforma
from core.atomic_write import write_json_atomic

FRAME_CLASS = "ApplicationFrameWindow"
CORE_CLASS = "Windows.UI.Core.CoreWindow"
AUMID_PREFIX = "aumid:"
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
SW_SHOWMINIMIZED = 2
SW_SHOWMAXIMIZED = 3
SW_SHOWNOACTIVATE = 4
SW_SHOWMINNOACTIVE = 7
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0010
HWND_TOP = 0              # arriba de las normales; las "siempre encima" siguen por delante
HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
WPF_RESTORETOMAXIMIZED = 0x0002
WPF_ASYNCWINDOWPLACEMENT = 0x0004
# Lo que se espera a que Windows confirme: tramos de POLL_S, mínimo MIN_POLLS y máximo MAX_POLLS.
POLL_S = 0.1
UNCONFIRMED = "sin_confirmar"
MIN_POLLS = 3
MAX_POLLS = 10

# Nunca se ofrecen ni se minimizan, diga lo que diga la configuración (ocultar_ventanas.excluir solo añade):
# la terminal, Asia y su ventanita, el escritorio y la barra, y las apps de reunión.
ALWAYS_EXCLUDED = frozenset({
    "windowsterminal.exe", "openconsole.exe", "conhost.exe", "python.exe", "pythonw.exe", "explorer.exe",
    "zoom.exe", "ms-teams.exe", "teams.exe",
})
EXCLUDED_CLASSES = frozenset({"progman", "workerw", "shell_traywnd"})
# Con una de estas en la lista se avisa: la reunión (Meet) puede estar ahí.
BROWSERS = frozenset({"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"})

UNSUPPORTED = "Ocultar ventanas solo funciona en Windows."


class HideError(Exception):
    """Un archivo de Z4 que no se puede leer o escribir: se dice, no se adivina."""


def unsupported_reason(platform=None):
    return None if (platform or plataforma.nombre()) == "win32" else UNSUPPORTED


# ---------------------------------------------------------------- Windows

class Win32Api:
    """user32, kernel32, dwmapi y version, cargadas al crear el objeto."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self.ctypes, self.wintypes = ctypes, wintypes
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.dwmapi = ctypes.WinDLL("dwmapi")
        self.version = ctypes.WinDLL("version", use_last_error=True)

        class WINDOWPLACEMENT(ctypes.Structure):
            _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                        ("ptMinPosition", wintypes.POINT), ("ptMaxPosition", wintypes.POINT),
                        ("rcNormalPosition", wintypes.RECT)]

        self.WINDOWPLACEMENT = WINDOWPLACEMENT
        self.EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        self._declare()

    def _declare(self):
        c, w = self.ctypes, self.wintypes
        placement = c.POINTER(self.WINDOWPLACEMENT)
        signatures = (
            (self.user32, "EnumWindows", w.BOOL, [self.EnumProc, w.LPARAM]),
            (self.user32, "EnumChildWindows", w.BOOL, [w.HWND, self.EnumProc, w.LPARAM]),
            (self.user32, "IsWindow", w.BOOL, [w.HWND]),
            (self.user32, "IsWindowVisible", w.BOOL, [w.HWND]),
            (self.user32, "IsIconic", w.BOOL, [w.HWND]),
            (self.user32, "IsZoomed", w.BOOL, [w.HWND]),
            (self.user32, "IsHungAppWindow", w.BOOL, [w.HWND]),
            (self.user32, "GetWindow", w.HWND, [w.HWND, w.UINT]),
            (self.user32, "GetWindowLongW", w.LONG, [w.HWND, c.c_int]),
            (self.user32, "GetWindowThreadProcessId", w.DWORD, [w.HWND, c.POINTER(w.DWORD)]),
            (self.user32, "GetClassNameW", c.c_int, [w.HWND, w.LPWSTR, c.c_int]),
            (self.user32, "GetWindowTextLengthW", c.c_int, [w.HWND]),
            (self.user32, "GetWindowTextW", c.c_int, [w.HWND, w.LPWSTR, c.c_int]),
            (self.user32, "GetWindowPlacement", w.BOOL, [w.HWND, placement]),
            (self.user32, "SetWindowPlacement", w.BOOL, [w.HWND, placement]),
            (self.user32, "ShowWindowAsync", w.BOOL, [w.HWND, c.c_int]),
            (self.user32, "GetForegroundWindow", w.HWND, []),
            (self.user32, "SetForegroundWindow", w.BOOL, [w.HWND]),
            (self.user32, "SetWindowPos", w.BOOL, [w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT]),
            (self.kernel32, "OpenProcess", w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]),
            (self.kernel32, "CloseHandle", w.BOOL, [w.HANDLE]),
            (self.kernel32, "QueryFullProcessImageNameW", w.BOOL,
             [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]),
            (self.kernel32, "GetProcessTimes", w.BOOL, [w.HANDLE] + [c.POINTER(w.FILETIME)] * 4),
            (self.kernel32, "GetApplicationUserModelId", w.LONG, [w.HANDLE, c.POINTER(c.c_uint32), w.LPWSTR]),
            (self.dwmapi, "DwmGetWindowAttribute", c.c_long, [w.HWND, w.DWORD, c.c_void_p, w.DWORD]),
            (self.version, "GetFileVersionInfoSizeW", w.DWORD, [w.LPCWSTR, c.POINTER(w.DWORD)]),
            (self.version, "GetFileVersionInfoW", w.BOOL, [w.LPCWSTR, w.DWORD, w.DWORD, c.c_void_p]),
            (self.version, "VerQueryValueW", w.BOOL,
             [c.c_void_p, w.LPCWSTR, c.POINTER(c.c_void_p), c.POINTER(w.UINT)]),
        )

        for library, name, restype, argtypes in signatures:
            function = getattr(library, name)
            function.restype, function.argtypes = restype, argtypes

    def _collect(self, enumerate_into):
        found = []

        def add(hwnd, _):
            found.append(hwnd)
            return True

        enumerate_into(self.EnumProc(add))
        return found

    def enum_windows(self):
        """Las ventanas de nivel superior, de arriba abajo (orden z)."""
        return self._collect(lambda proc: self.user32.EnumWindows(proc, 0))

    def child_windows(self, hwnd):
        return self._collect(lambda proc: self.user32.EnumChildWindows(hwnd, proc, 0))

    def is_window(self, hwnd):
        return bool(self.user32.IsWindow(hwnd))

    def is_visible(self, hwnd):
        return bool(self.user32.IsWindowVisible(hwnd))

    def is_iconic(self, hwnd):
        return bool(self.user32.IsIconic(hwnd))

    def is_zoomed(self, hwnd):
        return bool(self.user32.IsZoomed(hwnd))

    def is_hung(self, hwnd):
        return bool(self.user32.IsHungAppWindow(hwnd))

    def has_owner(self, hwnd):
        return bool(self.user32.GetWindow(hwnd, 4))                       # GW_OWNER

    def ex_style(self, hwnd):
        return self.user32.GetWindowLongW(hwnd, -20)                      # GWL_EXSTYLE

    def is_cloaked(self, hwnd):
        value = self.wintypes.DWORD(0)
        failed = self.dwmapi.DwmGetWindowAttribute(hwnd, 14, self.ctypes.byref(value),     # DWMWA_CLOAKED
                                                   self.ctypes.sizeof(value))
        return not failed and bool(value.value)

    def window_pid(self, hwnd):
        value = self.wintypes.DWORD(0)
        self.user32.GetWindowThreadProcessId(hwnd, self.ctypes.byref(value))
        return value.value

    def class_name(self, hwnd):
        buffer = self.ctypes.create_unicode_buffer(256)
        self.user32.GetClassNameW(hwnd, buffer, len(buffer))
        return buffer.value

    def title(self, hwnd):
        length = self.user32.GetWindowTextLengthW(hwnd)
        buffer = self.ctypes.create_unicode_buffer(length + 1)
        self.user32.GetWindowTextW(hwnd, buffer, len(buffer))
        return buffer.value

    def _with_process(self, pid, read):
        handle = self.kernel32.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION

        if not handle:
            return None

        try:
            return read(handle)
        finally:
            self.kernel32.CloseHandle(handle)

    def exe_path(self, pid):
        def read(handle):
            buffer = self.ctypes.create_unicode_buffer(32768)
            size = self.wintypes.DWORD(len(buffer))
            ok = self.kernel32.QueryFullProcessImageNameW(handle, 0, buffer, self.ctypes.byref(size))
            return buffer.value if ok else None

        return self._with_process(pid, read)

    def process_start(self, pid):
        def read(handle):
            times = [self.wintypes.FILETIME() for _ in range(4)]

            if not self.kernel32.GetProcessTimes(handle, *(self.ctypes.byref(t) for t in times)):
                return None

            return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime

        return self._with_process(pid, read)

    def aumid_family(self, pid):
        def read(handle):
            size = self.ctypes.c_uint32(512)
            buffer = self.ctypes.create_unicode_buffer(size.value)
            failed = self.kernel32.GetApplicationUserModelId(handle, self.ctypes.byref(size), buffer)
            return None if failed else buffer.value.split("!")[0]

        return self._with_process(pid, read)

    def file_description(self, path):
        c = self.ctypes
        size = self.version.GetFileVersionInfoSizeW(path, None)

        if not size:
            return None

        data = c.create_string_buffer(size)

        if not self.version.GetFileVersionInfoW(path, 0, size, data):
            return None

        pointer, length = c.c_void_p(), self.wintypes.UINT(0)

        def query(block):
            ok = self.version.VerQueryValueW(data, block, c.byref(pointer), c.byref(length))
            return bool(ok and length.value)

        if not query("\\VarFileInfo\\Translation"):
            return None

        language, page = c.cast(pointer, c.POINTER(c.c_uint16))[0:2]

        if not query(f"\\StringFileInfo\\{language:04x}{page:04x}\\FileDescription"):
            return None

        return c.wstring_at(pointer).strip() or None

    def get_placement(self, hwnd):
        value = self.WINDOWPLACEMENT()
        value.length = self.ctypes.sizeof(value)

        if not self.user32.GetWindowPlacement(hwnd, self.ctypes.byref(value)):
            return None

        rect = value.rcNormalPosition
        return {"flags": value.flags, "show": value.showCmd,
                "min": [value.ptMinPosition.x, value.ptMinPosition.y],
                "max": [value.ptMaxPosition.x, value.ptMaxPosition.y],
                "normal": [rect.left, rect.top, rect.right, rect.bottom]}

    def set_placement(self, hwnd, placement):
        value = self.WINDOWPLACEMENT()
        value.length = self.ctypes.sizeof(value)
        value.flags, value.showCmd = placement["flags"], placement["show"]
        value.ptMinPosition = self.wintypes.POINT(*placement["min"])
        value.ptMaxPosition = self.wintypes.POINT(*placement["max"])
        value.rcNormalPosition = self.wintypes.RECT(*placement["normal"])
        return bool(self.user32.SetWindowPlacement(hwnd, self.ctypes.byref(value)))

    def show_async(self, hwnd, command):
        return bool(self.user32.ShowWindowAsync(hwnd, command))

    def foreground(self):
        return self.user32.GetForegroundWindow() or None

    def set_foreground(self, hwnd):
        return bool(self.user32.SetForegroundWindow(hwnd))

    def place_below(self, hwnd, above):
        """Pone hwnd justo debajo de above en la pila de ventanas, sin moverla, cambiarla de tamaño ni activarla.
        Con above = HWND_TOP, arriba de las normales. Medido el 11-dic con ventanas propias: desde un proceso sin el
        foco (Asia), SetWindowPos con HWND_TOP devuelve 1 y no mueve nada; "siempre encima" y luego "ya no" sí la
        deja arriba de las normales (y debajo de las "siempre encima")."""
        flags = SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE

        if above != HWND_TOP:
            return bool(self.user32.SetWindowPos(hwnd, above, 0, 0, 0, 0, flags))

        # "Siempre encima" y luego "ya no" también se lo quitaría a su dueña o a sus ventanas propias (una paleta,
        # un minirreproductor): si alguna lo es, no se toca.
        asociada = getattr(self, "asociada_fija", None)

        if asociada is not None and asociada(hwnd):
            return False

        if not self.user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags):
            return False

        # Si el segundo paso fallara, se queda "siempre encima": se insiste una vez.
        return any(bool(self.user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, flags)) for _ in range(2))

    def asociada_fija(self, hwnd):
        """True si la dueña de hwnd o alguna de sus ventanas propias es "siempre encima"."""
        dueña = self.user32.GetWindow(hwnd, 4)                            # GW_OWNER

        if dueña and self.ex_style(dueña) & WS_EX_TOPMOST:
            return True

        return any(self.user32.GetWindow(otra, 4) == hwnd and self.ex_style(otra) & WS_EX_TOPMOST
                   for otra in self.enum_windows())

    def sleep(self, seconds):
        time.sleep(seconds)


def default_api():
    return Win32Api()


# ---------------------------------------------------------------- qué ventanas hay

@dataclass(frozen=True)
class Window:
    hwnd: int
    pid: int            # el proceso de la ventana (en una empaquetada, el del marco)
    started: int        # su hora de inicio: con ella, un pid reutilizado no pasa por el mismo
    exe: str            # su .exe en minúsculas
    cls: str
    app: str            # con qué se identifica la app: .exe o "aumid:<familia>"
    path: str           # la ruta del .exe de la app ("" si no se sabe)
    z: int              # 0 = la de más arriba
    minimized: bool

    @property
    def key(self):
        return (self.hwnd, self.pid, self.started)


def exe_name(path) -> str:
    return (path or "").replace("\\", "/").rsplit("/", 1)[-1].lower()


def _real_app(api, hwnd, frame_pid):
    """(app, ruta) de una app empaquetada metida en un marco, o None si no se puede saber."""
    for child in api.child_windows(hwnd):
        if api.class_name(child) != CORE_CLASS:
            continue

        pid = api.window_pid(child)

        if pid == frame_pid:
            continue

        path = api.exe_path(pid)

        if path:
            return exe_name(path), path

        family = api.aumid_family(pid)
        return (AUMID_PREFIX + family.lower(), "") if family else None

    return None


def list_windows(api, excluded=()):
    """(ventanas que cuentan, cuántas a la vista no se pueden identificar: protegidas).

    Cuentan las visibles, sin dueña, que no son de herramientas ni están ocultas por Windows
    (UWP suspendidas, otros escritorios virtuales). Lo excluido no sale.
    """
    excluded = ALWAYS_EXCLUDED | {str(name).lower() for name in excluded}
    found, protected = [], 0

    for z, hwnd in enumerate(api.enum_windows()):
        if (not api.is_visible(hwnd) or api.has_owner(hwnd) or api.ex_style(hwnd) & WS_EX_TOOLWINDOW
                or api.is_cloaked(hwnd)):
            continue

        cls = api.class_name(hwnd)

        if cls.lower() in EXCLUDED_CLASSES:
            continue

        pid = api.window_pid(hwnd)
        path = api.exe_path(pid)
        started = api.process_start(pid)

        if not path or started is None:
            protected += not api.is_iconic(hwnd)
            continue

        exe = exe_name(path)

        if exe in excluded:
            continue

        app, app_path = exe, path

        if cls == FRAME_CLASS:
            real = _real_app(api, hwnd, pid)

            # Minimizada, una empaquetada suelta a su hija: sin ella no se sabe de qué app es.
            if real is None:
                protected += not api.is_iconic(hwnd)
                continue

            app, app_path = real

            if app in excluded:
                continue

        found.append(Window(hwnd, pid, started, exe, cls, app, app_path, z, api.is_iconic(hwnd)))

    return found, protected


def name_from_key(app: str) -> str:
    """Un nombre legible a partir de lo guardado: "whatsapp.exe" -> "Whatsapp"."""
    if app.startswith(AUMID_PREFIX):
        name = app[len(AUMID_PREFIX):].split("_")[0].split(".")[-1]
    else:
        name = app[:-4] if app.endswith(".exe") else app

    return name[:1].upper() + name[1:]


def app_name(api, window) -> str:
    """FileDescription del .exe o, si falta, el nombre del .exe."""
    description = api.file_description(window.path) if window.path else None
    return description or name_from_key(window.app)


@dataclass(frozen=True)
class AppGroup:
    app: str
    name: str
    count: int


def group_apps(api, windows):
    """Las apps con ventanas, por nombre: sin títulos."""
    by_app = {}

    for window in windows:
        by_app.setdefault(window.app, []).append(window)

    groups = [AppGroup(app, app_name(api, group[0]), len(group)) for app, group in by_app.items()]
    return sorted(groups, key=lambda g: (g.name.casefold(), g.app))


def plain(text: str) -> str:
    """Sin mayúsculas ni acentos, para comparar lo que escribes."""
    decomposed = unicodedata.normalize("NFD", (text or "").casefold())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn").strip()


# ---------------------------------------------------------------- elegir

# 'chrome:"mi perfil"', 'chrome:personal', "2" o "whatsapp".
CHOICE = re.compile(r'([^\s,:"]+)(?::(?:"([^"]*)"|([^\s,"]+)))?|"([^"]+)"')


def parse_choices(text: str):
    """[(nombre o número, filtro de título o None)]."""
    choices = []

    for match in CHOICE.finditer(text or ""):
        name, quoted, bare, whole = match.groups()
        title = (quoted if quoted is not None else bare) or None
        choices.append((whole or name, title.strip() if title else None))

    return choices


def _matches(word, groups, exact_only=False):
    """Las apps que se llaman así: primero por nombre exacto (visible o del .exe) y luego por parte de él."""
    word = plain(word)

    def names(group):
        return plain(group.name), plain(name_from_key(group.app)), plain(group.app)

    exact = [g for g in groups if word in names(g)]

    if exact_only:
        return exact

    # La parte no mira el ".exe": "exe" coincidiría con todas.
    return exact or [g for g in groups if any(word in name for name in names(g)[:2])]


def choose(text: str, groups, listing=(), exact_only=False):
    """(elegidas [(AppGroup, filtro)], problemas [(clase, lo escrito, candidatas)]).

    groups: las apps que hay ahora. listing: las de la última lista numerada que se mostró, en su orden
    (un número se refiere a esa). Clases: "numero", "ninguna", "varias". Una duda no se adivina.
    """
    choices = parse_choices(text)
    whole = (text or "").strip()

    # "google chrome" entero es un nombre: no son dos apps.
    if len(choices) > 1 and all(title is None for _, title in choices):
        full = [g for g in groups if plain(g.name) == plain(whole)]

        if len(full) == 1:
            choices = [(whole, None)]

    chosen, problems = {}, []

    for word, title in choices:
        if word.isdigit():
            number = int(word)

            if not 1 <= number <= len(listing):
                problems.append(("numero", word, []))
                continue

            found = [listing[number - 1]]
        else:
            found = _matches(word, groups, exact_only)

        if not found:
            problems.append(("ninguna", word, []))
        elif len(found) > 1:
            problems.append(("varias", word, found))
        else:
            previous = chosen.get(found[0].app)
            chosen[found[0].app] = (found[0], title or (previous[1] if previous else None))

    return list(chosen.values()), problems


# ---------------------------------------------------------------- lo que se guarda

@dataclass(frozen=True)
class Entry:
    app: str
    title: str | None = None   # filtro que escribiste: solo cuentan las ventanas cuyo título lo contenga


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise HideError(f"No puedo leer {path.name} ({type(error).__name__}). Corrígelo o bórralo.") from error


def _write_json(path: Path, data):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(path, data)
    except OSError as error:
        raise HideError(f"No puedo escribir {path.name} ({type(error).__name__}).") from error


def load_list(path=None):
    path = Path(path or paths.HIDE_LIST_FILE)
    data = _read_json(path)

    if data is None:
        return []

    try:
        return [Entry(str(item["app"]).lower(), item.get("titulo") or None) for item in data["apps"]]
    except (KeyError, TypeError, AttributeError) as error:
        raise HideError(f"{path.name} no tiene la forma esperada. Corrígelo o bórralo.") from error


def save_list(entries, path=None):
    items = [{"app": e.app, **({"titulo": e.title} if e.title else {})} for e in entries]
    _write_json(Path(path or paths.HIDE_LIST_FILE), {"apps": items})


def of_apps(windows, entries):
    """Las ventanas de las apps de la lista, sin mirar los filtros de título."""
    apps = {e.app for e in entries}
    return [w for w in windows if w.app in apps]


def targets(api, windows, entries):
    """Las ventanas de las apps de la lista. El título solo se lee si esa app tiene filtro."""
    by_app = {e.app: e for e in entries}
    chosen = []

    for window in windows:
        entry = by_app.get(window.app)

        if entry is None:
            continue

        if entry.title and plain(entry.title) not in plain(api.title(window.hwnd)):
            continue

        chosen.append(window)

    return chosen


def load_state(path=None):
    """Lo que Asia minimizó y aún no ha restaurado."""
    path = Path(path or paths.HIDE_STATE_FILE)
    data = _read_json(path)

    if data is None:
        return []

    try:
        records = list(data["ventanas"])

        for record in records:
            for field in ("hwnd", "pid", "inicio", "exe", "clase", "colocacion", "lote", "z"):
                record[field]
    except (KeyError, TypeError) as error:
        raise HideError(f"{path.name} no tiene la forma esperada. Corrígelo o bórralo.") from error

    return records


def save_state(records, path=None):
    path = Path(path or paths.HIDE_STATE_FILE)

    if records:
        _write_json(path, {"ventanas": records})
        return

    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        raise HideError(f"No puedo borrar {path.name} ({type(error).__name__}).") from error


def same_window(api, record) -> bool:
    """La anotada sigue siendo la misma: un HWND o un pid reutilizado no pasan."""
    hwnd = record["hwnd"]

    if not api.is_window(hwnd):
        return False

    pid = api.window_pid(hwnd)

    return (pid == record["pid"] and api.process_start(pid) == record["inicio"]
            and exe_name(api.exe_path(pid)) == record["exe"] and api.class_name(hwnd) == record["clase"])


# ---------------------------------------------------------------- minimizar y restaurar

def _wait(api, windows, done):
    """Espera (mínimo MIN_POLLS tramos, máximo MAX_POLLS) a que done(hwnd) valga para todas."""
    for turn in range(1, MAX_POLLS + 1):
        api.sleep(POLL_S)

        if turn >= MIN_POLLS and all(done(hwnd) for hwnd in windows):
            return


def _encima(api, pila, hwnd):
    """La ventana normal, a la vista, que estaba justo encima de hwnd (None si era la de más arriba). Puede ser
    otra de las que se minimizan a la vez: al restaurar, las de más arriba se colocan primero."""
    try:
        sitio = pila.index(hwnd)
    except ValueError:
        return None

    for otra in reversed(pila[:sitio]):
        if (api.is_window(otra) and api.is_visible(otra) and not api.is_iconic(otra) and not api.has_owner(otra)
                and not api.is_cloaked(otra) and not api.ex_style(otra) & WS_EX_TOOLWINDOW):
            return otra

    return None


def minimize(api, windows, state_path=None):
    """Minimiza sin robar el foco. Devuelve (las que quedaron minimizadas, las que no).

    Lo que se va a minimizar se escribe en disco antes; si no se puede escribir, no se minimiza
    nada. La que no se confirma a tiempo (de administrador o muy ocupada) sigue anotada, marcada:
    si al final se minimiza, se puede restaurar. Las colgadas no se tocan ni se anotan.
    """
    old = load_state(state_path)
    batch = max((r["lote"] for r in old), default=0) + 1
    records, sent, failed = {}, [], []
    pila = api.enum_windows()          # la pila antes de tocar nada: de ahí sale "quién estaba encima"

    for window in windows:
        if api.is_iconic(window.hwnd):
            continue

        placement = None if api.is_hung(window.hwnd) else api.get_placement(window.hwnd)

        if placement is None:
            failed.append(window)
            continue

        records[window.hwnd] = {"hwnd": window.hwnd, "pid": window.pid, "inicio": window.started, "exe": window.exe,
                                "clase": window.cls, "app": window.app, "colocacion": placement,
                                "lote": batch, "z": window.z, "encima": _encima(api, pila, window.hwnd)}
        sent.append(window)

    if not sent:
        return [], failed

    kept = [r for r in old if r["hwnd"] not in records]
    save_state(kept + list(records.values()), state_path)

    for window in sent:
        api.show_async(window.hwnd, SW_SHOWMINNOACTIVE)

    _wait(api, [w.hwnd for w in sent], api.is_iconic)
    done = [w for w in sent if api.is_iconic(w.hwnd)]
    failed += [w for w in sent if w not in done]
    for window in sent:
        if window not in done:
            records[window.hwnd][UNCONFIRMED] = True

    save_state(kept + list(records.values()), state_path)
    return done, failed


@dataclass
class Restored:
    restored: int = 0
    already_open: int = 0     # las habías abierto tú
    closed: int = 0           # ya no existen (o su HWND es de otra)
    failed: int = 0
    unmaximized: int = 0      # debían volver maximizadas y no volvieron así


def _was_maximized(placement) -> bool:
    """Se anota antes de minimizar, así que lo dice showCmd. flags no sirve: Windows deja puesto
    WPF_RESTORETOMAXIMIZED en una ventana que ya volvió a su tamaño normal (medido el 27-nov)."""
    return placement["show"] == SW_SHOWMAXIMIZED


def restore(api, state_path=None) -> Restored:
    """Restaura, sin activarlas, solo las anotadas que siguen siendo las mismas y siguen
    minimizadas; las de más abajo primero. Las que fallan quedan anotadas."""
    records = load_state(state_path)
    result = Restored()
    sent = []
    focus = getattr(api, "foreground", lambda: None)()       # antes de tocar nada: adonde vuelve el foco

    for record in sorted(records, key=lambda r: (r["lote"], -r["z"])):
        hwnd = record["hwnd"]

        same = same_window(api, record)

        if record.get(UNCONFIRMED) and not (same and api.is_iconic(hwnd)):
            continue              # nunca llegó a minimizarse: no hay nada que contar

        if not same:
            result.closed += 1
        elif not api.is_iconic(hwnd):
            result.already_open += 1
        elif api.is_hung(hwnd):
            sent.append((record, False))
        else:
            placement = record["colocacion"]

            if _was_maximized(placement):
                # Sigue minimizada, pero apuntando a maximizada; al mostrarla vuelve así, sin activarse.
                api.set_placement(hwnd, {**placement, "show": SW_SHOWMINNOACTIVE,
                                         "flags": WPF_RESTORETOMAXIMIZED | WPF_ASYNCWINDOWPLACEMENT})

            api.show_async(hwnd, SW_SHOWNOACTIVATE)
            sent.append((record, True))

    waiting = [r["hwnd"] for r, asked in sent if asked]

    if waiting:
        _wait(api, waiting, lambda hwnd: not api.is_iconic(hwnd))

    left, back, volvieron = [], [], []

    for record, asked in sent:
        if api.is_iconic(record["hwnd"]):
            result.failed += 1
            left.append(record)
            continue

        result.restored += 1
        volvieron.append(record)

        if _was_maximized(record["colocacion"]):
            back.append(record["hwnd"])

    # Una ventana que debía volver maximizada puede tardar en estarlo (o no volver así): se espera y, si
    # sigue normal, se la maximiza (SW_SHOWMAXIMIZED la activa, así que después se devuelve el foco).
    if back:
        result.unmaximized = _maximize_again(api, back, focus)

    _recolocar(api, volvieron, focus)
    save_state(left, state_path)
    return result


def _recolocar(api, records, focus=None):
    """Windows devuelve una ventana restaurada al fondo de la pila. Cada una vuelve justo debajo de la que tenía
    encima al minimizarla (si sigue ahí, a la vista y sin minimizar); si era la de más arriba (o encima solo había
    una "siempre encima"), arriba de las normales; si la de encima ya no sirve, debajo de la anterior ya colocada o
    de la que tenía el foco. Como la restauración es asíncrona, la que no haya quedado en su sitio se coloca una
    segunda vez. Es una aproximación: lo que cambió de sitio mientras tanto no se reconstruye. Un fallo al colocar
    no deshace la restauración."""
    colocar = getattr(api, "place_below", None)

    if colocar is None:
        return

    def sirve(hwnd):
        return hwnd is not None and api.is_window(hwnd) and api.is_visible(hwnd) and not api.is_iconic(hwnd)

    def fija(hwnd):
        return bool(api.ex_style(hwnd) & WS_EX_TOPMOST)

    previa = focus if sirve(focus) else None
    hechas = []

    for record in sorted(records, key=lambda r: (r["lote"], r["z"])):
        hwnd = record["hwnd"]
        encima = record.get("encima")

        # "Siempre encima": ni se recoloca ni sirve de ancla (SetWindowPos le quitaría o le daría esa condición).
        if not sirve(hwnd) or fija(hwnd):
            continue

        if "encima" in record and (encima is None or api.is_window(encima) and fija(encima)):
            ancla = HWND_TOP
        elif encima != hwnd and sirve(encima):
            ancla = encima
        elif previa is not None and fija(previa):
            ancla = HWND_TOP
        else:
            ancla = previa

        if ancla is None:
            continue

        try:
            colocar(hwnd, ancla)
        except OSError:
            continue

        hechas.append((hwnd, ancla))
        previa = hwnd

    _repasar(api, colocar, hechas)


def _repasar(api, colocar, hechas):
    """Una segunda vuelta, solo para las que no quedaron donde se pidió."""
    if not hechas:
        return

    api.sleep(POLL_S)

    for hwnd, ancla in hechas:
        pila = api.enum_windows()

        if hwnd not in pila or ancla != HWND_TOP and ancla not in pila:
            continue

        # Pudo volverse "siempre encima" entretanto: moverla se lo quitaría o se lo daría.
        if api.ex_style(hwnd) & WS_EX_TOPMOST or ancla != HWND_TOP and api.ex_style(ancla) & WS_EX_TOPMOST:
            continue

        if ancla == HWND_TOP:
            bien = all(api.ex_style(otra) & WS_EX_TOPMOST for otra in pila[:pila.index(hwnd)]
                       if api.is_visible(otra) and not api.is_iconic(otra))
        else:
            sitio, base = pila.index(hwnd), pila.index(ancla)
            # Entre las dos puede haber ventanas que no se ven.
            bien = base < sitio and not any(api.is_visible(otra) and not api.is_iconic(otra)
                                            for otra in pila[base + 1:sitio])

        if not bien:
            try:
                colocar(hwnd, ancla)
            except OSError:
                continue


def _maximize_again(api, hwnds, focus=None) -> int:
    """Las que, ya visibles, no están maximizadas. Les da un segundo intento; devuelve las que siguen sin
    estarlo. Solo cuenta como maximizada la que no está minimizada y a la vez IsZoomed."""
    def maximized(hwnd):
        return not api.is_iconic(hwnd) and api.is_zoomed(hwnd)

    if not all(maximized(hwnd) for hwnd in hwnds):
        _wait(api, hwnds, maximized)

    # Una que ya vuelve a estar minimizada (la minimizaste tú mientras tanto) no se toca.
    missing = [hwnd for hwnd in hwnds if not maximized(hwnd) and not api.is_iconic(hwnd)]

    if not missing:
        return 0

    for hwnd in missing:
        api.show_async(hwnd, SW_SHOWMAXIMIZED)

    _wait(api, missing, maximized)

    if focus is not None:
        api.set_foreground(focus)       # el segundo intento activa la ventana: el foco vuelve adonde estaba

    return sum(1 for hwnd in missing if not maximized(hwnd))


def count_minimized(api, state_path=None) -> int:
    """Cuántas anotadas siguen minimizadas, sin tocar el archivo (al salir: una lectura equivocada no debe
    borrar lo que hay que restaurar al volver)."""
    return sum(1 for r in load_state(state_path) if same_window(api, r) and api.is_iconic(r["hwnd"]))


def pending_restore(api, state_path=None) -> int:
    """Cuántas anotadas siguen minimizadas (al arrancar). Si ninguna, se olvida el archivo."""
    records = load_state(state_path)
    count = count_minimized(api, state_path)

    if records and not count:
        save_state([], state_path)

    return count


# ---------------------------------------------------------------- ventanas nuevas

class Watch:
    """Lo ya visto desde el "sí": una ventana vista no se vuelve a minimizar (si la restauras, se queda)."""

    def __init__(self, seen=()):
        self.seen = {w.key for w in seen}

    def new_windows(self, api, windows, wanted=lambda window: True):
        """De windows (todas las de las apps de la lista), las nuevas que cumplen wanted y están a la
        vista; quedan como vistas. Una nueva que aún no cumple (su título no cargó) se vuelve a mirar.

        Se olvidan las cerradas y las que la app escondió (al volver a mostrarlas cuentan como nuevas),
        no las de otro escritorio virtual.
        """
        self.seen = {key for key in self.seen if api.is_window(key[0]) and api.is_visible(key[0])}
        new = [w for w in windows if w.key not in self.seen and wanted(w)]
        self.seen.update(w.key for w in new)
        return [w for w in new if not w.minimized]
