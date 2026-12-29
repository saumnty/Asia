"""X1 · Escritorio aislado (Linux en contenedor: Xvfb + noVNC), SIMULADO (solo con asia_2_x). Diseño en
docs/planes/ESCRITORIO_AISLADO.md. X3 (Windows Sandbox) no aplica: el Windows del usuario es Home.

    /aislado [estado] | arrancar | apagar

Este módulo arma las órdenes de Docker como LISTAS fijas y se las da a un `Backend`. El único que hay es el simulado: no
ejecuta nada. No instala Docker, no descarga imágenes y no abre puertos.

Lo que las órdenes garantizan (y las pruebas exigen): red **interna** (sin salida a internet), sin root, sin
`--privileged`, sin capacidades, sin el socket de Docker, sin montajes del anfitrión salvo `entrada` (solo lectura) y
`salida`; topes de memoria, CPU y procesos; noVNC publicado solo en 127.0.0.1 a través de un relevo; imagen fijada por
sha256. Settings "aislado_2x": {"imagen": "nombre@sha256:…", "relevo": "nombre@sha256:…", "puerto": 6080}.
"""
import re
import secrets
from pathlib import Path

from core import paths
from core.permissions import EJECUTAR, Request
from core.x2 import comun

USO = "Uso: /aislado [estado] | arrancar | apagar"
RED, ESCRITORIO, RELEVO = "asia-aislado", "asia-aislado-escritorio", "asia-aislado-relevo"
IMAGEN = re.compile(r"^[a-z0-9][a-z0-9._/-]{0,100}@sha256:[0-9a-f]{64}$")
IMAGEN_SIMULADA = "asia/escritorio@sha256:" + "0" * 64
RELEVO_SIMULADO = "asia/relevo@sha256:" + "0" * 64
PUERTO, PUERTO_INTERNO = 6080, 6080
SIMULADO = "[simulado] no se ejecutó nada: falta Docker, las imágenes y tu «sí»."


class BackendSimulado:
    simulado = True

    def __init__(self):
        self.ordenes = []

    def correr(self, argv: list) -> bool:
        self.ordenes.append(list(argv))
        return True


def ajustes(settings) -> dict:
    valor = settings.get("aislado_2x") if hasattr(settings, "get") else None
    return valor if isinstance(valor, dict) else {}


def configuracion(settings, simulado=True) -> tuple:
    """(imagen, relevo, puerto). Con un backend real, las dos imágenes tienen que venir de tus ajustes, fijadas por sha256."""
    c = ajustes(settings)
    imagen = c.get("imagen") or (IMAGEN_SIMULADA if simulado else "")
    relevo = c.get("relevo") or (RELEVO_SIMULADO if simulado else "")
    puerto = c.get("puerto", PUERTO)
    if not all(isinstance(i, str) and IMAGEN.match(i) for i in (imagen, relevo)):
        raise ValueError("faltan las imágenes fijadas por sha256 (aislado_2x.imagen y aislado_2x.relevo)")
    if not isinstance(puerto, int) or isinstance(puerto, bool) or not 1024 <= puerto <= 65535:
        raise ValueError("aislado_2x.puerto va de 1024 a 65535")
    return imagen, relevo, puerto


def _carpeta(ruta: Path) -> str:
    texto = str(ruta.resolve())
    if "," in texto or "\n" in texto or texto.startswith("\\\\"):
        raise ValueError("la ruta de trabajo no puede llevar comas ni ser de red")
    return texto


def ordenes_de_arranque(imagen, relevo, puerto, trabajo: Path, clave: str) -> list:
    """Las cuatro órdenes, en orden. Nada de lo que contienen sale de un modelo ni de un cliente."""
    comunes = ["--rm", "-d", "--user", "1000:1000", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
               "--read-only", "--tmpfs", "/tmp:rw,size=256m"]
    return [
        ["docker", "network", "create", "--internal", RED],
        ["docker", "run", "--name", ESCRITORIO, "--network", RED, *comunes,
         "--memory", "1g", "--cpus", "2", "--pids-limit", "256",
         "--mount", f"type=bind,source={_carpeta(trabajo / 'entrada')},target=/entrada,readonly",
         "--mount", f"type=bind,source={_carpeta(trabajo / 'salida')},target=/salida",
         "--env", f"VNC_PASSWORD_FILE={clave}", imagen],
        # El escritorio no tiene salida ni puertos; el relevo es lo único publicado, y solo en este equipo.
        ["docker", "run", "--name", RELEVO, *comunes, "--memory", "64m", "--pids-limit", "32",
         "--publish", f"127.0.0.1:{puerto}:{PUERTO_INTERNO}", relevo, ESCRITORIO],
        ["docker", "network", "connect", RED, RELEVO],
    ]


def ordenes_de_apagado() -> list:
    return [["docker", "stop", RELEVO], ["docker", "stop", ESCRITORIO], ["docker", "network", "rm", RED]]


class EscritorioAislado:
    def __init__(self, settings, engine, backend=None, trabajo=None):
        self.settings, self.engine = settings, engine
        self.backend = backend or BackendSimulado()
        self.trabajo = Path(trabajo or paths.ISOLATED_DIR)
        self.encendido = False

    def _permiso(self, accion, pregunta, detalle, ask) -> str:
        paso = comun.puerta(self.settings, self.engine, Request(
            "x2-aislado", "ejecutar", f"{accion}-{secrets.token_hex(4)}", nivel=EJECUTAR, pregunta=pregunta, detalle=detalle), ask)
        return "" if paso else (paso.motivo or "No hice nada.")

    def arrancar(self, ask=None) -> str:
        if not comun.flag_2x.activo(self.settings):
            return comun.FLAG_APAGADO
        if self.encendido:
            return "El escritorio aislado ya está encendido."
        try:
            imagen, relevo, puerto = configuracion(self.settings, getattr(self.backend, "simulado", False))
            ordenes = ordenes_de_arranque(imagen, relevo, puerto, self.trabajo, "/run/secretos/vnc")
        except ValueError as error:
            return f"No lo arranco: {error}."
        if not getattr(self.backend, "simulado", False):
            # Nada crea ni monta todavía el archivo de la contraseña de VNC (docs/planes/ESCRITORIO_AISLADO.md).
            return "No lo arranco: falta resolver la contraseña de VNC; hoy solo funciona simulado."
        if motivo := self._permiso("arrancar", "¿Arranco el escritorio aislado (sin salida a internet)?",
                                   "\n".join(" ".join(o) for o in ordenes), ask):
            return motivo
        for carpeta in ("entrada", "salida"):
            (self.trabajo / carpeta).mkdir(parents=True, exist_ok=True)
        for orden in ordenes:
            if not self.backend.correr(orden):
                self.apagar_sin_preguntar()
                return "Falló al arrancar: deshice lo que había creado."
        self.encendido = True
        if getattr(self.backend, "simulado", False):
            return SIMULADO
        return f"Encendido: míralo en http://127.0.0.1:{puerto} (contraseña de la sesión)."

    def apagar_sin_preguntar(self):
        for orden in ordenes_de_apagado():
            self.backend.correr(orden)
        self.encendido = False

    def apagar(self) -> str:
        """Apagar no pregunta: solo quita lo que este módulo creó."""
        if not self.encendido:
            return "No está encendido."
        self.apagar_sin_preguntar()
        return SIMULADO if getattr(self.backend, "simulado", False) else "Apagado."


def comando_aislado(brain, resto, engine, ask) -> str:
    escritorio = getattr(brain, "escritorio_aislado", None)
    if escritorio is None:
        escritorio = brain.escritorio_aislado = EscritorioAislado(brain.settings, engine,
                                                                  getattr(brain, "backend_aislado", None))
    escritorio.settings, escritorio.engine = brain.settings, engine
    accion = str(resto or "").strip().lower() or "estado"
    if accion == "estado":
        modo = "simulado (sin Docker)" if getattr(escritorio.backend, "simulado", False) else "real"
        return f"Escritorio aislado: {'encendido' if escritorio.encendido else 'apagado'}, {modo}."
    if accion == "arrancar":
        return escritorio.arrancar(ask)
    if accion == "apagar":
        return escritorio.apagar()
    return USO
