"""B2, paso 1: un motor de permisos por sesión y una pregunta pendiente general que sobrevive al turno.

Los consumidores del motor (/deshacer, MCP, el laboratorio…) preguntan con `ask(pregunta, detalle)` y
esperan la respuesta ahí mismo. Para que la respuesta llegue en el mensaje siguiente sin cambiarlos ni
repetir nada, cada uno corre en su propio hilo, que se queda esperando dentro de `ask`: la pregunta es la
salida del turno y el mensaje siguiente la contesta. Se turnan: mientras el hilo trabaja, el principal
espera. Cada efecto ocurre una sola vez.

El "sí" vale solo para SU pregunta y solo en el mensaje siguiente, por texto o por voz. No vale si la
pregunta quedó vieja (otra pregunta, otra carpeta u otro modo, más de MAX_S segundos) o si una regla
escrita mientras esperaba ya lo prohíbe. Un mensaje que no es sí ni no cuenta como no. Ante un error no
queda nada pendiente y no se hace.
"""
import contextvars
import hashlib
import re
import threading
import time
from dataclasses import dataclass

from core import paths
from core.permissions import puente
from core.permissions.answers import parse_answer
from core.permissions.engine import ASKING, GUARD, SI_ESCRITO, USER_VIAS, PermissionEngine
from core.provenance import record, request_sources
from core.session import Session

MAX_S = 600          # una pregunta de hace más de 10 minutos ya no vale
STOP_WAIT = 5        # lo más que se espera a que termine un hilo cancelado
INSISTIR = frozenset({"codigo"})     # preguntas que, ante algo que no es sí ni no, se repiten en vez de soltar el mensaje a la charla
MAX_REPETIR = 2
DESISTE = re.compile(r"(?i)^\W*(?:no\b|mejor no\b|olv[ií]da(?:lo)?\b|d[eé]ja(?:lo)?\b|cancela\w*|para\W*$)")
DESISTIDO = "De acuerdo: no hice nada."
REPITO = "No entendí un «sí» ni un «no», así que todavía no hice nada. {pregunta} (responde sí o no)"
SIN_RESPUESTA = ("No entendí tu respuesta: lo dejo como «no» y no hice nada. Vuelve a pedirlo si lo quieres.")
STALE = "Esa pregunta ya no vale: vuelve a pedirlo."
BUSY = "Todavía estoy terminando lo anterior. Inténtalo en un momento."


class PreguntaCancelada(BaseException):
    """La pregunta se olvidó: el hilo que esperaba se deshace sin hacer nada más. No es Exception para
    que los `except Exception` de los consumidores no la atrapen."""


@dataclass
class Pregunta:
    id: str                      # el de la decisión del motor
    texto: str                   # lo que se le enseña al usuario
    huella: str
    creada: float
    corrida: "Corrida"
    engine: PermissionEngine
    repetida: int = 0


@dataclass
class Turno:
    texto: str
    pendiente: Pregunta | None = None


def huella(decision, detalle="") -> str:
    """Lo que se preguntó, entero: si cambia, el "sí" no se aplica."""
    request = decision.request
    parts = (request.herramienta, request.accion, decision.clave, request.sha256, request.importe, decision.nivel,
             request.origen, sorted(request.etiquetas), hashlib.sha256(str(detalle or "").encode("utf-8")).hexdigest())
    return hashlib.sha256(repr(parts).encode("utf-8")).hexdigest()


def pregunta_en_pantalla(texto, detalle) -> str:
    """El detalle va entre corchetes: se ve en pantalla y la voz se lo salta (core/voice/speakable.py)."""
    if detalle == texto:           # la pregunta ya lo dice todo (el modo autónomo del aprendizaje)
        return texto

    shown = f"{texto} s/N"
    return f"{shown}\n\n[{detalle}]" if detalle else shown


class Corrida:
    """Una función consumidora fn(ask) -> str en su hilo."""

    def __init__(self, fn, nombre: str, clock=time.monotonic):
        self.fn, self.nombre, self.clock = fn, nombre, clock
        self.pregunta: Pregunta | None = None
        self.resultado, self.error = "", None
        self.terminada = self.cancelada = False
        self.fuentes: list = []
        self._anotadas = 0
        self._reply = None
        self._salida, self._entrada = threading.Event(), threading.Event()
        self.thread = threading.Thread(target=lambda: contextvars.Context().run(self._cuerpo),
                                       name="asia-permisos", daemon=True)

    @property
    def viva(self) -> bool:
        return self.thread.is_alive()

    # ------------------------------------------------------------ hilo trabajador

    def _guardia(self):
        if self.cancelada:
            raise PreguntaCancelada()

    def _cuerpo(self):
        GUARD.set(self._guardia)

        try:
            with request_sources() as fuentes:
                self.fuentes = fuentes
                self.resultado = self.fn(self.ask) or ""
        except PreguntaCancelada:
            pass
        except Exception as error:
            self.error = error
        finally:
            self.terminada = True
            self._salida.set()

    def ask(self, pregunta, detalle=""):
        """Publica la pregunta y espera la respuesta: (texto, via), o None si no se sabe quién pregunta."""
        if self.cancelada:
            raise PreguntaCancelada()

        if threading.current_thread() is not self.thread:
            return None

        asking = ASKING.get()
        engine, decision = asking if asking else (None, None)

        if engine is None or decision is None or engine.pending is not decision:
            return None

        texto = SI_ESCRITO if engine.voice_rejected else pregunta
        self.pregunta = Pregunta(decision.id, pregunta_en_pantalla(texto, detalle), huella(decision, detalle),
                                 self.clock(), self, engine)
        self.detalle = detalle
        self._entrada.clear()
        self._guardia()          # pudo cancelarse justo antes del clear(): sin esto esperaría para siempre
        self._salida.set()
        self._entrada.wait()

        if self.cancelada:
            raise PreguntaCancelada()

        return self._reply

    # ------------------------------------------------------------ hilo principal

    def empezar(self) -> Turno:
        self.thread.start()
        return self._esperar()

    def responder(self, texto, via) -> Turno:
        self._reply, self.pregunta = (texto, via), None
        self._salida.clear()
        self._entrada.set()
        return self._esperar()

    def cancelar(self):
        self.cancelada, self.pregunta = True, None
        self._entrada.set()

        if self.thread.is_alive():
            self.thread.join(timeout=STOP_WAIT)

    def _esperar(self) -> Turno:
        try:
            # En trozos: en Windows un wait() sin límite no deja llegar Ctrl+C.
            while not self._salida.wait(0.2):
                pass
        except KeyboardInterrupt:
            self._olvidar_en_motor()
            self.cancelar()
            raise

        # Lo que leyó el consumidor entra en la procedencia de este turno.
        nuevas, self._anotadas = self.fuentes[self._anotadas:], len(self.fuentes)
        record(*nuevas)

        if not self.terminada:
            return Turno(self.pregunta.texto, self.pregunta)

        if self.error is not None:
            return Turno(puente.ERROR.format(error=type(self.error).__name__))

        return Turno(self.resultado)

    def _olvidar_en_motor(self):
        if self.pregunta is not None:
            self.pregunta.engine.expire_pending()


class SesionPermisos:
    """El motor de la sesión y, como mucho, una corrida viva."""

    def __init__(self, settings, interactiva: bool = False, audit_path=None, config_path=None, clock=time.monotonic):
        self.settings, self.interactiva, self.clock = settings, interactiva, clock
        self.audit_path, self.config_path = audit_path, config_path
        self.corrida: Corrida | None = None
        self._motor, self._clave, self._firma = None, None, None

    # ------------------------------------------------------------ motores

    def _nuevo(self, **extra) -> PermissionEngine:
        return PermissionEngine(folders=[Session.get_user_cwd()], mode=puente.modo(self.settings),
                                session=puente.SESION, audit_path=self.audit_path, config_path=self.config_path,
                                **extra)

    def _firma_reglas(self):
        path = self.config_path or paths.PERMISSIONS_FILE

        try:
            stat = path.stat()
        except OSError:
            return str(path), None

        return str(path), (stat.st_mtime_ns, stat.st_size)

    def motor(self) -> PermissionEngine:
        """El mismo mientras no cambien la carpeta ni el modo (al cambiar, la pregunta pendiente se olvida).
        Si cambia config/permisos.json, relee las reglas; un archivo roto lanza ValueError."""
        clave = (str(Session.get_user_cwd().resolve()), puente.modo(self.settings))
        firma = self._firma_reglas()

        if self._motor is None or clave != self._clave:
            self._olvidar_corrida()
            self._motor, self._clave, self._firma = self._nuevo(), clave, firma
        elif firma != self._firma:
            self._motor.reload_config()
            self._firma = firma

        # En cada uso: un cambio en los ajustes vale sin rehacer el motor.
        self._motor.wikipedia_sin_preguntar = puente.wikipedia_sin_preguntar(self.settings)
        return self._motor

    def motor_desatendido(self) -> PermissionEngine:
        """Para el tick y otros hilos de fondo: lo que preguntaría se niega y no toca la pregunta pendiente."""
        return self._nuevo(attended=False)

    # ------------------------------------------------------------ corridas

    def ask(self, pregunta, detalle=""):
        """Estable, para quien se crea una vez (MCPHub, Comandos2): va a la corrida del hilo actual."""
        corrida = self.corrida

        if corrida is None or threading.current_thread() is not corrida.thread:
            return None

        return corrida.ask(pregunta, detalle)

    def correr(self, fn, nombre: str) -> Turno:
        """Corre fn(ask) hasta que termine o pregunte. Sin sesión interactiva no hay a quién preguntar."""
        if not self.interactiva:
            return Turno(fn(lambda *args: None) or "")

        self._olvidar_corrida()

        if self.corrida is not None and self.corrida.viva:
            return Turno(BUSY)

        self.corrida = Corrida(fn, nombre, self.clock)
        return self.corrida.empezar()

    def contestar(self, pregunta: Pregunta, texto: str, via: str) -> Turno | None:
        """La respuesta del mensaje siguiente. None: no era una respuesta; la pregunta queda como no y el
        mensaje sigue su camino."""
        parsed = parse_answer(texto) if via in USER_VIAS else None

        if parsed is None:
            insiste = via in USER_VIAS and self._insiste(pregunta, texto)

            if insiste and DESISTE.match(str(texto)):
                self.olvidar(pregunta)
                # Corto («mejor no»): se contesta aquí. Si sigue con otra cosa («no, mejor cambia…»), sigue su camino.
                return Turno(DESISTIDO) if len(str(texto).split()) <= 3 else None

            if insiste:
                if pregunta.repetida >= MAX_REPETIR:
                    self.olvidar(pregunta)
                    return Turno(SIN_RESPUESTA)

                pregunta.repetida += 1
                return Turno(REPITO.format(pregunta=pregunta.texto.split("\n", 1)[0]), pregunta)

            self.olvidar(pregunta)
            return None

        try:
            problema = self._problema(pregunta, parsed.si)
        except Exception as error:                                    # falla cerrado
            problema = puente.ERROR.format(error=type(error).__name__)

        if problema:
            self.olvidar(pregunta)
            return Turno(problema)

        return pregunta.corrida.responder(texto, via)

    def _insiste(self, pregunta: Pregunta, texto) -> bool:
        """¿Se repite la pregunta? Solo las de INSISTIR, mientras sigan vivas; un comando «/» sigue su camino."""
        decision = pregunta.engine.pending

        return (not str(texto or "").lstrip().startswith("/") and decision is not None and decision.id == pregunta.id
                and decision.request.herramienta in INSISTIR and pregunta.corrida is self.corrida
                and pregunta.corrida.pregunta is pregunta and self.clock() - pregunta.creada <= MAX_S)

    def _problema(self, pregunta: Pregunta, si: bool) -> str:
        """Por qué la respuesta no se puede aplicar, o ""."""
        corrida = pregunta.corrida
        self.motor()                                  # otra carpeta u otro modo: la corrida se cancela
        decision = pregunta.engine.pending

        if corrida is not self.corrida or corrida.pregunta is not pregunta or corrida.cancelada \
                or decision is None or decision.id != pregunta.id \
                or huella(decision, corrida.detalle) != pregunta.huella \
                or self.clock() - pregunta.creada > MAX_S:
            return STALE

        if si:
            pregunta.engine.reload_config()
            vetoed = pregunta.engine.veto(decision.request)

            if vetoed:
                return f"No lo hago: {vetoed.motivo}."

        return ""

    def olvidar(self, pregunta: Pregunta | None) -> None:
        """La pregunta se olvida como un no (queda anotado) y su hilo termina sin hacer nada más."""
        if pregunta is None or pregunta.corrida.pregunta is not pregunta:
            return

        decision = pregunta.engine.pending

        if decision is not None and decision.id == pregunta.id:
            pregunta.engine.expire_pending()

        pregunta.corrida.cancelar()

    def _olvidar_corrida(self):
        corrida = self.corrida

        if corrida is None or threading.current_thread() is corrida.thread:
            return

        if corrida.pregunta is not None:
            self.olvidar(corrida.pregunta)
        elif corrida.viva:
            corrida.cancelar()
