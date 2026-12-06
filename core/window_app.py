"""La ventanita del modo silencioso (Z2): el proceso que la dibuja.

La abre core/window.py como un proceso aparte, con "python -I <este archivo>":
por eso solo usa la biblioteca estándar y no importa nada de Asia. Tk va así en
su propio hilo principal, sin cruzarse con el prompt de la terminal.

La ventana no debe salir en pantalla compartida ni en grabaciones
(SetWindowDisplayAffinity con WDA_EXCLUDEFROMCAPTURE). La regla es cerrar ante
la duda: se prepara oculta, la exclusión se aplica y se lee de vuelta, y solo
entonces se muestra. Si no se puede confirmar, o si se pierde, no se muestra.
No crea menús, avisos ni otras ventanas: no tendrían la exclusión.

Habla con Asia por stdin y stdout, un JSON por línea (solo ASCII):
  entra: {"type": "append", "text": ...} y {"type": "close"}
  sale:  {"type": "ready"}, {"type": "message", "text": ...},
         {"type": "error", "text": ...} y {"type": "closed"}
"""
import json
import queue
import sys
import threading

WDA_EXCLUDEFROMCAPTURE = 0x00000011
GA_ROOT = 2
# Windows 10 2004. Antes, la ventana saldría como un rectángulo negro o sin exclusión.
MIN_BUILD = 19041
POLL_MS = 50
WATCH_MS = 250
MAX_LINES = 2000

NOT_PROTECTED = "Windows no confirmó que la ventana quede fuera de las capturas"
LOST = "la ventana dejó de estar fuera de las capturas"


class NotProtected(Exception):
    pass


def unsupported_reason(platform=None, build=None):
    """Por qué aquí no se puede ocultar una ventana de las capturas; None si se puede."""
    platform = platform or sys.platform

    if platform != "win32":
        name = {"darwin": "macOS", "linux": "Linux"}.get(platform, platform)
        return f"en {name} no puedo ocultar una ventana al compartir pantalla"

    build = sys.getwindowsversion().build if build is None else build

    if build < MIN_BUILD:
        return f"hace falta Windows 10 2004 (compilación {MIN_BUILD}) o posterior y esta es la {build}"

    return None


def load_user32():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    user32.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowDisplayAffinity.restype = wintypes.BOOL
    return user32


class Shield:
    """La exclusión de capturas de una ventana de Tk."""

    def __init__(self, user32):
        self.user32 = user32

    def top_level(self, root):
        """El HWND de la ventana de nivel superior (winfo_id es el de su contenido)."""
        return self.user32.GetAncestor(root.winfo_id(), GA_ROOT)

    def affinity(self, hwnd):
        import ctypes
        from ctypes import wintypes

        value = wintypes.DWORD(0)
        return value.value if self.user32.GetWindowDisplayAffinity(hwnd, ctypes.byref(value)) else None

    def protected(self, hwnd) -> bool:
        return bool(hwnd) and self.affinity(hwnd) == WDA_EXCLUDEFROMCAPTURE

    def protect(self, hwnd) -> bool:
        """True solo si Windows la aplica y al leerla es la que se pidió."""
        return bool(hwnd) and bool(self.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)) \
            and self.protected(hwnd)


def show_protected(root, shield):
    """Muestra root solo si queda fuera de las capturas; devuelve su HWND. root llega oculta."""
    # wm_frame crea la ventana de nivel superior aunque siga oculta.
    root.update_idletasks()
    root.wm_frame()
    hwnd = shield.top_level(root)

    if not shield.protect(hwnd):
        raise NotProtected(NOT_PROTECTED)

    root.deiconify()
    root.update()

    # Al mostrarla, Tk podría haber creado otra ventana: se comprueba la que se ve.
    if shield.top_level(root) != hwnd or not shield.protected(hwnd):
        root.withdraw()
        raise NotProtected(NOT_PROTECTED)

    return hwnd


class AsiaWindow:
    def __init__(self, root, shield, send):
        import tkinter as tk

        self.tk = tk
        self.root = root
        self.shield = shield
        self.send = send
        self.hwnd = None
        self.closed = False

        root.title("Asia")
        width, height = 380, 420
        left = max(root.winfo_screenwidth() - width - 24, 0)
        top = max(root.winfo_screenheight() - height - 90, 0)
        root.geometry(f"{width}x{height}+{left}+{top}")
        root.minsize(280, 220)
        # Siempre encima. Como ventana de herramientas no tiene botón en la barra de tareas
        # (que sí se vería al compartir la pantalla) ni sale en Alt+Tab.
        root.attributes("-topmost", True)
        root.attributes("-toolwindow", True)
        root.configure(bg="#1e1e1e")
        root.protocol("WM_DELETE_WINDOW", self.close)

        # 2.x (asia_2_x): una línea con el estado y la onda; vacía hasta que llega el primer evento "estado".
        self.estado = tk.Label(root, text="", anchor="w", bg="#1e1e1e", fg="#9cdcfe", font=("Consolas", 9))
        self.estado_visible = False        # sin el flag no llega ningún evento "estado": ni franja vacía

        self.entry = tk.Entry(root, bg="#2d2d2d", fg="#f0f0f0", insertbackground="#f0f0f0",
                              relief="flat", font=("Segoe UI", 10))
        self.entry.pack(side="bottom", fill="x", padx=8, pady=8, ipady=5)
        self.entry.bind("<Return>", self.submit)

        bar = tk.Scrollbar(root)
        bar.pack(side="right", fill="y")
        self.text = tk.Text(root, wrap="word", bg="#1e1e1e", fg="#f0f0f0", relief="flat",
                            font=("Segoe UI", 10), padx=8, pady=6, state="disabled", yscrollcommand=bar.set)
        self.text.pack(side="left", fill="both", expand=True)
        bar.configure(command=self.text.yview)

    def open(self):
        self.hwnd = show_protected(self.root, self.shield)
        self.entry.focus_force()

    def append(self, text: str):
        self.text.configure(state="normal")
        self.text.insert("end", text)
        extra = int(self.text.index("end-1c").split(".")[0]) - MAX_LINES

        if extra > 0:
            self.text.delete("1.0", f"{extra + 1}.0")

        self.text.configure(state="disabled")
        self.text.see("end")

    def submit(self, event=None):
        if not self.still_protected():
            return "break"

        message = self.entry.get().strip()

        self.entry.delete(0, "end")

        if message:
            self.append(f"\nTú: {message}\n")

        # Vacío también se manda: con la escucha de la reunión (Z3), Enter oye o deja de oír.
        self.send({"type": "message", "text": message})

        return "break"

    def handle(self, event):
        """Un mensaje de Asia; None es que se cerró la entrada (Asia terminó)."""
        if event is None or event.get("type") == "close":
            self.close()
        elif event.get("type") == "append" and self.still_protected():
            self.append(event.get("text", ""))
        elif event.get("type") == "estado" and self.still_protected():
            if not self.estado_visible:
                self.estado.pack(side="top", fill="x", padx=8, pady=(4, 0), before=self.entry)
                self.estado_visible = True
            self.estado.configure(text=linea_de_estado(event))

    def still_protected(self) -> bool:
        """Si la exclusión se perdió, se oculta antes de escribir nada más y se cierra."""
        if self.closed:
            return False

        if self.shield.top_level(self.root) == self.hwnd and self.shield.protected(self.hwnd):
            return True

        self.root.withdraw()
        self.send({"type": "error", "text": LOST})
        self.close()
        return False

    def close(self):
        if not self.closed:
            self.closed = True
            self.send({"type": "closed"})
            self.root.destroy()


# Esta ventana corre aparte (python -I): no importa core/. Estas listas repiten las de core/estado_ventana.py (una
# prueba comprueba que son iguales).
ESTADOS_VISIBLES = ("Lista", "Pensando…", "Escuchando la reunión…")
BLOQUES_ONDA = "▁▂▃▄▅▆▇█"
ANCHO_ONDA = 24


def linea_de_estado(event) -> str:
    """El texto de la línea de estado: solo un estado de la lista y la onda de bloques (nada más de lo que llegue)."""
    texto = event.get("texto")
    texto = texto if texto in ESTADOS_VISIBLES else ESTADOS_VISIBLES[0]
    onda = str(event.get("onda", ""))
    onda = onda if len(onda) <= ANCHO_ONDA and set(onda) <= set(BLOQUES_ONDA) else ""

    return f"● {texto}  {onda}".rstrip()


def read_events(stream, events):
    """En un hilo: cada línea de Asia a la cola, y None cuando se cierra la entrada."""
    for line in stream:
        try:
            events.put(json.loads(line))
        except ValueError:
            continue

    events.put(None)


def send_to(stream):
    def send(event):
        try:
            stream.write(json.dumps(event, ensure_ascii=True) + "\n")
            stream.flush()
        except (OSError, ValueError):
            pass

    return send


def main():
    send = send_to(sys.stdout)
    reason = unsupported_reason()

    if reason:
        send({"type": "error", "text": reason})
        return 1

    try:
        import ctypes
        import tkinter as tk

        try:
            # Sin esto el texto se ve borroso con la escala de Windows.
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass

        root = tk.Tk()
        root.withdraw()
        window = AsiaWindow(root, Shield(load_user32()), send)
        window.open()
    except Exception as e:
        send({"type": "error", "text": str(e) or type(e).__name__})
        return 1

    events = queue.Queue()
    threading.Thread(target=read_events, args=(sys.stdin, events), daemon=True).start()

    def poll():
        while not window.closed and not events.empty():
            window.handle(events.get())

        if not window.closed:
            root.after(POLL_MS, poll)

    def watch():
        if window.still_protected():
            root.after(WATCH_MS, watch)

    window.append("Ventana de Asia: no sale al compartir pantalla ni en grabaciones.\n"
                  '"/sin ventana" la cierra.\n')
    send({"type": "ready"})
    root.after(POLL_MS, poll)
    root.after(WATCH_MS, watch)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
