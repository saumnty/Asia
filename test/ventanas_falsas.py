"""Una capa de Windows falsa para las pruebas de Z4: ninguna ventana real."""
from core import hide_windows as hw


class FakeWindow:
    def __init__(self, hwnd, pid, exe, title="", cls="Ventana", **extra):
        self.hwnd, self.pid, self.exe, self.title, self.cls = hwnd, pid, exe, title, cls
        self.visible, self.owner, self.ex_style, self.cloaked = True, False, 0, False
        self.iconic, self.maximized, self.hung = False, False, False
        self.admin = False          # UIPI: ShowWindowAsync "funciona" y no pasa nada
        self.children = []
        self.restore_maximized = False
        self.ignora_la_bandera = False   # SW_SHOWNOACTIVATE la devuelve normal aunque se pidiera maximizada
        self.nunca_maximiza = False      # ni siquiera SW_SHOWMAXIMIZED la deja maximizada
        self.placement = {"flags": 0, "show": 1, "min": [-1, -1], "max": [-1, -1], "normal": [10, 20, 300, 400]}

        for name, value in extra.items():
            setattr(self, name, value)


class FakeApi:
    def __init__(self, *windows):
        self.windows = {}
        self.order = []             # de arriba abajo
        self.calls = []             # ("show", hwnd, comando) y ("placement", hwnd, datos)
        self.titles_read = []
        self.starts = {}
        self.paths = {}
        self.descriptions = {}
        self.families = {}
        self.slept = 0.0
        self.focus = None           # la ventana con el foco (hwnd) o None

        for window in windows:
            self.add(window)

    def add(self, window, top=False, listed=True):
        self.windows[window.hwnd] = window

        if listed:
            self.order.insert(0 if top else len(self.order), window.hwnd)

        self.starts.setdefault(window.pid, 1000 + window.pid)

        if window.exe is not None:
            self.paths.setdefault(window.pid, f"C:\\Apps\\{window.exe}")

        return window

    def close(self, hwnd):
        self.windows.pop(hwnd)
        self.order.remove(hwnd)

    def enum_windows(self):
        return list(self.order)

    def child_windows(self, hwnd):
        return list(self.windows[hwnd].children)

    def is_window(self, hwnd):
        return hwnd in self.windows

    def is_visible(self, hwnd):
        return self.windows[hwnd].visible

    def is_iconic(self, hwnd):
        return hwnd in self.windows and self.windows[hwnd].iconic

    def is_zoomed(self, hwnd):
        return self.windows[hwnd].maximized

    def is_hung(self, hwnd):
        return self.windows[hwnd].hung

    def has_owner(self, hwnd):
        return self.windows[hwnd].owner

    def ex_style(self, hwnd):
        return self.windows[hwnd].ex_style

    def is_cloaked(self, hwnd):
        return self.windows[hwnd].cloaked

    def window_pid(self, hwnd):
        return self.windows[hwnd].pid

    def class_name(self, hwnd):
        return self.windows[hwnd].cls

    def title(self, hwnd):
        self.titles_read.append(hwnd)
        return self.windows[hwnd].title

    def exe_path(self, pid):
        return self.paths.get(pid)

    def process_start(self, pid):
        return self.starts.get(pid) if pid in self.paths else None

    def aumid_family(self, pid):
        return self.families.get(pid)

    def file_description(self, path):
        return self.descriptions.get(path.rsplit("\\", 1)[-1])

    def get_placement(self, hwnd):
        window = self.windows[hwnd]
        data = dict(window.placement)

        if window.maximized:
            data["show"] = hw.SW_SHOWMAXIMIZED

        return data

    def set_placement(self, hwnd, placement):
        self.calls.append(("placement", hwnd, placement))
        self.windows[hwnd].restore_maximized = bool(placement["flags"] & hw.WPF_RESTORETOMAXIMIZED)
        return True

    def show_async(self, hwnd, command):
        self.calls.append(("show", hwnd, command))
        window = self.windows[hwnd]

        if window.admin:
            return True

        if command == hw.SW_SHOWMINNOACTIVE:
            window.restore_maximized, window.maximized, window.iconic = window.maximized, False, True
            self._al_fondo(hwnd)     # una minimizada baja al fondo de la pila
        elif command == hw.SW_SHOWNOACTIVATE:
            window.iconic, window.maximized = False, window.restore_maximized and not window.ignora_la_bandera
            self._al_fondo(hwnd)     # Windows devuelve la restaurada al fondo de la pila
        elif command == hw.SW_SHOWMAXIMIZED:
            window.iconic, window.maximized = False, not window.nunca_maximiza
            self.focus = hwnd       # esta sí activa la ventana
            if hwnd in self.order:  # y activarla la sube arriba del todo
                self.order.remove(hwnd)
                self.order.insert(0, hwnd)

        return True

    def _al_fondo(self, hwnd):
        if hwnd in self.order:
            self.order.remove(hwnd)
            self.order.append(hwnd)

    def place_below(self, hwnd, above):
        """SetWindowPos(hwnd, above, ...): hwnd queda justo debajo de above, sin activarse."""
        self.calls.append(("debajo", hwnd, above))
        if above == hw.HWND_TOP and hwnd in self.order:      # arriba de las normales
            self.order.remove(hwnd)
            fijas = [i for i, h in enumerate(self.order) if self.windows[h].ex_style & hw.WS_EX_TOPMOST]
            self.order.insert(max(fijas) + 1 if fijas else 0, hwnd)
        elif hwnd in self.order and above in self.order and hwnd != above:
            self.order.remove(hwnd)
            self.order.insert(self.order.index(above) + 1, hwnd)
        return True

    def foreground(self):
        return self.focus

    def set_foreground(self, hwnd):
        self.calls.append(("foco", hwnd))
        self.focus = hwnd
        return True

    def sleep(self, seconds):
        self.slept += seconds

    def shown(self, command=None):
        return [c[1] for c in self.calls if c[0] == "show" and (command is None or c[2] == command)]
