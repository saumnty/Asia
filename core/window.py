"""La ventanita del modo silencioso (Z2), vista desde Asia: "/ventana" y "/sin ventana".

La dibuja otro proceso (core/window_app.py), que solo se declara listo cuando
Windows confirma que no sale en las capturas. Asia no le manda nada antes. Si
ese proceso termina o falla, lo que se le iba a escribir se descarta: nunca
cae en la terminal, que sí se ve al compartir pantalla.
"""
import io
import json
import queue
import subprocess
import sys
import threading
from pathlib import Path

from core import estado_ventana, plataforma
from core.window_app import unsupported_reason

APP = Path(__file__).with_name("window_app.py")
START_TIMEOUT = 20
# Si un mensaje sigue sin atenderse pasado esto, la ventana dice que está en cola.
BUSY_AFTER = 1.5
QUEUED = "(En cola: Asia está ocupada o la terminal espera una respuesta.)\n"
CLOSE_TIMEOUT = 3


class WindowError(Exception):
    pass


def app_command():
    # -I: sin la carpeta actual ni variables de Python; no se importa nada de donde se llamó a Asia.
    return [sys.executable, "-I", str(APP)]


class CaptureWindow:
    """on_activity() se llama desde otro hilo cuando llega un mensaje o la ventana se cierra."""

    def __init__(self, on_activity=lambda: None, command=None, timeout=START_TIMEOUT, busy_after=BUSY_AFTER):
        self.on_activity = on_activity
        self.busy_after = busy_after
        # La conversación de esta ventana (core/window_session.py); se va con ella.
        self.conversation = {}
        self.con_estado = False      # lo pone el launcher con el flag asia_2_x
        self.command = command
        self.timeout = timeout
        self.process = None
        self.ready = False
        self.error = None
        self.alive = False
        self.messages = queue.Queue()
        self.started = threading.Event()
        self.lock = threading.Lock()

    def start(self):
        """Abre la ventana; WindowError si no se puede garantizar que no salga en las capturas."""
        if self.command is None:
            reason = unsupported_reason(plataforma.nombre())

            if reason:
                raise WindowError(reason)

        try:
            self.process = subprocess.Popen(
                self.command or app_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as e:
            raise WindowError(f"no pude arrancar la ventana ({e})") from e

        threading.Thread(target=self.read_events, name="asia-ventana", daemon=True).start()
        self.started.wait(self.timeout)

        if not self.ready or not self.alive:
            reason = self.error or "la ventana no respondió"
            self.close()
            raise WindowError(reason)

        return self

    def read_events(self):
        try:
            for line in self.process.stdout:
                try:
                    self.receive(json.loads(line))
                except (ValueError, AttributeError):
                    continue
        except (OSError, ValueError):
            pass

        self.finished()

    def receive(self, event):
        kind = event.get("type")

        if kind == "ready":
            self.ready = self.alive = True
            self.started.set()
        elif kind == "error":
            self.error = event.get("text")
            self.finished()
        elif kind == "closed":
            self.finished()
        elif kind == "message" and self.alive:
            self.messages.put(event.get("text", ""))
            self.on_activity()
            timer = threading.Timer(self.busy_after, self.say_if_queued)
            timer.daemon = True
            timer.start()

    def say_if_queued(self):
        if not self.messages.empty():
            self.write(QUEUED)

    def finished(self):
        was_alive, self.alive = self.alive, False
        self.started.set()

        if was_alive:
            self.on_activity()

    def next_message(self):
        """El siguiente mensaje escrito en la ventana, o None."""
        try:
            return self.messages.get_nowait()
        except queue.Empty:
            return None

    def take_enter(self) -> bool:
        """True si en la ventana se pulsó Enter con el campo vacío, y lo quita de la cola (así se deja
        de oír la reunión). Lo escrito sigue en la cola."""
        with self.messages.mutex:
            if "" not in self.messages.queue:
                return False

            self.messages.queue.remove("")

        return True

    def estado(self, estado: str, niveles=()):
        """2.x (asia_2_x): la línea de estado y la onda de la ventana. Sin el flag (con_estado) no hace nada. Solo
        manda texto fijo (core/estado_ventana.py): nunca lo escrito, oído ni respondido."""
        if self.con_estado and self.alive:
            self.send(estado_ventana.linea(estado, niveles))

    def write(self, text: str):
        if text and self.alive:
            self.send({"type": "append", "text": text})

    def send(self, event):
        with self.lock:
            try:
                self.process.stdin.write(json.dumps(event, ensure_ascii=True) + "\n")
                self.process.stdin.flush()
            except (OSError, ValueError):
                self.alive = False

    def close(self):
        """Cierra la ventana y espera a su proceso. Se puede llamar más de una vez."""
        self.alive = False

        if self.process is None:
            return

        self.send({"type": "close"})

        try:
            self.process.stdin.close()
        except (OSError, ValueError):
            pass

        try:
            self.process.wait(CLOSE_TIMEOUT)
        except subprocess.TimeoutExpired:
            self.process.kill()


class WindowOutput(io.TextIOBase):
    """stdout y stderr mientras se atiende un mensaje de la ventana: todo va a la ventana."""

    def __init__(self, window):
        self.window = window

    def writable(self):
        return True

    def write(self, text):
        self.window.write(text)
        return len(text)
