"""2.x (i): detecta que estás en una reunión (Zoom, Meet, Teams) y PROPONE /silencio. Nunca lo activa.

- Detrás de asia_2_x y del motor de permisos (listar ventanas es leer; en modo local también se puede: no sale nada).
- Solo mira el programa y el título de cada ventana, contra una lista conocida. No lee contenido de ventanas,
  no captura pantalla y no guarda ni registra los títulos: del resultado sale únicamente el nombre de la app.
- Propone con una pregunta; si dices que no, no vuelve a preguntar por esa app hasta que la reunión termine.
- Este módulo no tiene ninguna función que active el modo silencioso: quien llama lo activa solo si dijiste que sí.
- Las ventanas las da un lector inyectado (en pruebas, simulado). El lector real usa core/hide_windows.
"""
import re
from dataclasses import dataclass, field

from core import flag_2x
from core.permissions import Request

from core.x2 import comun

# app -> (programas, patrón de título de reunión, patrón de título de "estás compartiendo")
APPS = {
    "Zoom": (("zoom.exe",), re.compile(r"^zoom (?:meeting|workplace - )|^reunión de zoom", re.I),
             re.compile(r"share toolbar|compartiendo|you are screen sharing|estás compartiendo", re.I)),
    "Teams": (("ms-teams.exe", "teams.exe", "msteams.exe"),
              re.compile(r"\| microsoft teams", re.I),
              re.compile(r"sharing toolbar|compartiendo|está compartiendo|you're sharing|estás compartiendo", re.I)),
    "Google Meet": (("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"),
                    re.compile(r"^meet\s[-–]\s|meet\.google\.com", re.I),
                    re.compile(r"presentando|you're presenting|estás presentando|compartiendo", re.I)),
}
NO_SILENCIO_YA = "El modo silencioso ya está activo."


@dataclass(frozen=True)
class Ventana:
    programa: str
    titulo: str


@dataclass
class Deteccion:
    app: str
    compartiendo: bool


@dataclass
class Propuesta:
    app: str
    compartiendo: bool
    pregunta: str


def _nombre(programa) -> str:
    return str(programa or "").replace("\\", "/").rsplit("/", 1)[-1].lower()


def detectar(ventanas) -> list:
    """Las reuniones que se ven en la lista de ventanas. Solo programa y título; devuelve nombres, no títulos."""
    halladas = {}
    for v in ventanas or []:
        programa, titulo = _nombre(getattr(v, "programa", "")), str(getattr(v, "titulo", "") or "")
        for app, (programas, reunion, compartir) in APPS.items():
            if programa not in programas:
                continue
            en_reunion, comparte = bool(reunion.search(titulo)), bool(compartir.search(titulo))
            if app == "Google Meet" and comparte and not en_reunion:
                continue                       # «compartiendo» suelto en un navegador no prueba nada
            if en_reunion or (comparte and app != "Google Meet"):
                previo = halladas.get(app)
                halladas[app] = Deteccion(app, comparte or bool(previo and previo.compartiendo))
    return list(halladas.values())


def pregunta_de(d: Deteccion) -> str:
    estado = "y compartiendo pantalla" if d.compartiendo else "en una reunión"
    return f"Parece que estás {estado} ({d.app}). ¿Activo el modo silencioso (/silencio)?"


class Vigilante:
    """Mira las ventanas cuando se le pide (no corre solo) y propone, sin repetirse."""

    def __init__(self, settings, engine, lector, silencio_activo=lambda: False):
        self.settings, self.engine, self.lector = settings, engine, lector
        self.silencio_activo = silencio_activo
        self.rechazadas = set()                # apps a las que dijiste que no, mientras sigan en reunión
        self.motivo = ""

    def _permiso(self, ask):
        pedido = Request("ventanas", "leer", "títulos de ventana", nivel="leer", etiquetas=frozenset({"usuario"}))
        return comun.puerta(self.settings, self.engine, pedido, ask)

    def propuestas(self, ask=None) -> list:
        """Las propuestas nuevas (puede estar vacía). Nada se activa aquí."""
        self.motivo = ""
        puerta = self._permiso(ask)
        if not puerta:
            self.motivo = puerta.motivo
            return []
        try:
            ventanas = list(self.lector())
        except Exception as exc:               # el motivo lleva el tipo, nunca títulos
            self.motivo = f"no pude listar las ventanas ({type(exc).__name__})"
            return []

        detectadas = detectar(ventanas)
        self.rechazadas &= {d.app for d in detectadas}          # terminó la reunión: vuelve a poder preguntar
        if self.silencio_activo():
            self.motivo = NO_SILENCIO_YA
            return []
        return [Propuesta(d.app, d.compartiendo, pregunta_de(d)) for d in detectadas if d.app not in self.rechazadas]

    def preguntar(self, propuesta: Propuesta, ask) -> bool:
        if not flag_2x.activo(self.settings):
            return False
        """True solo si dijiste que sí. Sin quien conteste o con un no, False (y no se repite esa reunión)."""
        respuesta = None
        if ask is not None:
            try:
                respuesta = ask(propuesta.pregunta, "No leo lo que hay en tus ventanas; solo veo qué programa es.")
            except Exception:
                respuesta = None
        dijo_si = bool(respuesta) and str(respuesta[0]).strip().lower() in ("sí", "si", "s", "yes")
        if not dijo_si:
            self.rechazadas.add(propuesta.app)
        return dijo_si


def lector_real(api=None):
    """Lector de ventanas visibles con core/hide_windows (solo Windows). Devuelve [Ventana]; sin leer contenido."""
    def leer():
        from core.hide_windows import Win32Api
        win = api or Win32Api()
        salida = []
        for hwnd in win.enum_windows():
            if not win.is_visible(hwnd):
                continue
            titulo = win.title(hwnd)
            if titulo:
                salida.append(Ventana(_nombre(win.exe_path(win.window_pid(hwnd))), titulo))
        return salida
    return leer
