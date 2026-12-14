"""2.x: pulsar-y-hablar y conversación seguida sobre una VoiceSession. Comandos: /pulsar y /conversacion (on|off).

Cableado al launcher detrás de asia_2_x; **simulado, sin probar con micrófono ni teclado reales**. Encender cualquiera
de las dos pasa por el motor de permisos y vale solo para la sesión. Sin tecla por defecto: la de pulsar-y-hablar la
pones tú en settings.json («tecla_hablar_2x»: "F8", de F1 a F12) y solo se consulta, sin gancho de teclado.

La conversación seguida no escucha mientras haya una confirmación pendiente: un "sí" que se cuele de la sala no puede
aprobar nada.
"""
import re
import sys
import threading
from contextlib import contextmanager

from core.permissions import EJECUTAR, Request
from core.x2.comun import puerta

ESPERA_S = 8                # lo que espera a que sigas hablando
MAX_TURNOS = 10             # una sala con ruido no deja el micrófono abierto para siempre
SIN_FIN_MS = 10 ** 9        # con la tecla pulsada, una pausa no corta la frase
DESPEDIDAS = frozenset({"ya", "gracias", "nada mas", "nada más", "para", "silencio", "adios", "adiós"})
CONVERSACION = "conversacion_seguida_2x"      # valores de sesión
PULSAR = "pulsar_hablar_2x"
TECLA = "tecla_hablar_2x"                     # de tu settings.json; sin valor por defecto
CADA_S = 0.05
SIN_TECLA = f'Falta la tecla: pon "{TECLA}": "F8" (de F1 a F12) en config/settings.json. No hay una por defecto.'


def activar(que: str, settings, engine, ask=None):
    """La puerta (flag y tu «sí») para "pulsar-y-hablar" o "conversación seguida"."""
    return puerta(settings, engine, Request(
        "voz", "ejecutar", que, nivel=EJECUTAR, origen="voz_manos",
        pregunta=f"¿Activo {que}? Usa tu micrófono.", detalle="El audio no se guarda en disco."), ask)


@contextmanager
def _config(session, **cambios):
    antes = session.config
    session.config = {**antes, **cambios}

    try:
        yield
    finally:
        session.config = antes


def pulsar_y_hablar(session, pulsada):
    """Escucha mientras pulsada() sea True. Devuelve lo oído, o None si la tecla no estaba pulsada."""
    if not pulsada():
        return None

    with _config(session, silence_ms=SIN_FIN_MS):
        return session.listen(stop_requested=lambda: not pulsada())


def tecla_pulsada(nombre):
    """Una función pulsada() para F1…F12 (Windows), o None si no hay tecla válida."""
    hallada = re.fullmatch(r"[fF]([1-9]|1[0-2])", str(nombre or "").strip())

    if not hallada or sys.platform != "win32":
        return None

    import ctypes

    codigo = 0x70 + int(hallada[1]) - 1                     # VK_F1 = 0x70
    return lambda: bool(ctypes.windll.user32.GetAsyncKeyState(codigo) & 0x8000)


class VigiaTecla:
    """Mientras se espera el mensaje, mira la tecla y avisa una vez al pulsarla."""

    def __init__(self, pulsada, avisar, cada: float = CADA_S):
        self.pulsada, self.avisar, self.cada = pulsada, avisar, cada
        self._fin = threading.Event()
        self._hilo = threading.Thread(target=self._mirar, name="asia-tecla", daemon=True)

    def start(self):
        self._hilo.start()
        return self

    def _mirar(self):
        # Una tecla que ya estaba pulsada al empezar no cuenta: hay que soltarla antes.
        antes = True

        while not self._fin.wait(self.cada):
            ahora = bool(self.pulsada())

            if ahora and not antes:
                self.avisar()
                return

            antes = ahora

    def stop(self):
        self._fin.set()
        self._hilo.join(1)


def despedida(texto: str) -> bool:
    return " ".join(texto.lower().strip(" .,!¡¿?").split()) in DESPEDIDAS


def conversacion_seguida(session, responder, hay_pendiente, max_turnos: int = MAX_TURNOS) -> int:
    """Tras una respuesta, sigue escuchando ESPERA_S sin palabra de activación. responder(texto) atiende cada frase.
    Termina con silencio, una despedida, una confirmación pendiente o max_turnos. Devuelve las frases atendidas."""
    turnos = 0

    while turnos < max_turnos and (oido := escuchar_seguido(session, hay_pendiente)) is not None:
        responder(oido.text)
        turnos += 1

    return turnos


def escuchar_seguido(session, hay_pendiente, parar=lambda: False):
    """Una frase de seguimiento, o None: con algo pendiente, silencio o una despedida no hay más."""
    if hay_pendiente():
        return None

    session.wait_reading()                          # que no se oiga a sí misma

    with _config(session, start_timeout_s=ESPERA_S):
        oido = session.listen(parar)

    # Otra vez: la pregunta pudo salir mientras escuchaba.
    if not oido.text or despedida(oido.text) or hay_pendiente():
        return None

    return oido


def _interruptor(brain, resto, engine, ask, que: str, clave: str, uso: str) -> str:
    from core.actions.models import set_session

    accion = str(resto or "").strip().lower()

    if accion == "off":
        set_session(**{clave: None})
        return f"Apagado: {que}."

    if accion != "on":
        return f"{uso} · ahora: {'on' if brain.settings.get(clave) else 'off'}."

    if clave == PULSAR and not re.fullmatch(r"[fF]([1-9]|1[0-2])", str(brain.settings.get(TECLA) or "").strip()):
        return SIN_TECLA

    puerta_ = activar(que, brain.settings, engine, ask)

    if not puerta_.permitido:
        return puerta_.motivo or "No lo activé."

    set_session(**{clave: True})
    return f"Activado para esta sesión: {que}. Necesita el modo voz (/voz) y no funciona en /silencio."


def comando_conversacion(brain, resto, engine, ask) -> str:
    return _interruptor(brain, resto, engine, ask, "conversación seguida", CONVERSACION, "Uso: /conversacion on|off")


def comando_pulsar(brain, resto, engine, ask) -> str:
    return _interruptor(brain, resto, engine, ask, "pulsar-y-hablar", PULSAR, "Uso: /pulsar on|off")
