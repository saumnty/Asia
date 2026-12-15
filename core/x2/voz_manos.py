"""2.x: pulsar-y-hablar y conversación seguida sobre una VoiceSession. Comandos: /pulsar y /conversacion (on|off).

Cableado al launcher detrás de asia_2_x; **simulado, sin probar con micrófono ni teclado reales**. Encender cualquiera
de las dos pasa por el motor de permisos y vale solo para la sesión. Sin tecla por defecto: la de pulsar-y-hablar la
por defecto es Ctrl+Espacio (15-dic) y la puedes cambiar en settings.json («tecla_hablar_2x»: "F8", de F1 a F12, o
"ctrl+espacio", "ctrl+f8"…); solo se consulta, sin gancho de teclado.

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
TECLA = "tecla_hablar_2x"                     # de tu settings.json
TECLA_DEFECTO = "ctrl+espacio"
VENTANA = "ventana_hablar_2x"                 # valor de sesión: la ventana donde encendiste /pulsar
CADA_S = 0.05
SIN_TECLA = f'La tecla de "{TECLA}" no vale: usa "ctrl+espacio", "F8" (de F1 a F12) o "ctrl+f8".'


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


def _primer_plano() -> int:
    if sys.platform != "win32":
        return 0

    import ctypes

    return int(ctypes.windll.user32.GetForegroundWindow() or 0)


def _consola() -> int:
    if sys.platform != "win32":
        return 0

    import ctypes

    return int(ctypes.windll.kernel32.GetConsoleWindow() or 0)


def en_foco(ventana) -> bool:
    """La ventana activa es la de Asia: su consola o aquella donde encendiste /pulsar."""
    activa = _primer_plano()
    return bool(activa) and activa in (ventana, _consola())


VK_CTRL, VK_ESPACIO, VK_F1 = 0x11, 0x20, 0x70


def codigos_de(nombre) -> tuple:
    """Los códigos de tecla de «ctrl+espacio», «F8» o «ctrl+f8»; () si no vale. Sin nombre: la de por defecto."""
    partes = [p.strip().lower() for p in str(nombre or TECLA_DEFECTO).split("+")]
    teclas = {"ctrl": VK_CTRL, "control": VK_CTRL, "espacio": VK_ESPACIO, "space": VK_ESPACIO}
    codigos = []

    for p in partes:
        funcion = re.fullmatch(r"f([1-9]|1[0-2])", p)
        codigo = VK_F1 + int(funcion[1]) - 1 if funcion else teclas.get(p)

        if codigo is None or codigo in codigos:
            return ()

        codigos.append(codigo)

    # válidas: una tecla de función sola, o Ctrl + (espacio o una tecla de función). Espacio solo, nunca.
    esfuncion = lambda c: VK_F1 <= c <= VK_F1 + 11
    valida = (len(codigos) == 1 and esfuncion(codigos[0])) or \
             (len(codigos) == 2 and codigos[0] == VK_CTRL and (codigos[1] == VK_ESPACIO or esfuncion(codigos[1])))
    return tuple(codigos) if valida else ()


def _abajo(codigo) -> bool:
    import ctypes

    return bool(ctypes.windll.user32.GetAsyncKeyState(codigo) & 0x8000)


def tecla_pulsada(nombre, ventana=None):
    """Una función pulsada() para la tecla (Windows), o None si no vale. La tecla es global, así que solo cuenta con
    la ventana de Asia delante: Ctrl+Espacio en otro programa no abre el micrófono."""
    codigos = codigos_de(nombre)

    if not codigos or sys.platform != "win32":
        return None

    return lambda: all(_abajo(c) for c in codigos) and en_foco(ventana)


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

    if clave == PULSAR and not codigos_de(brain.settings.get(TECLA)):
        return SIN_TECLA

    puerta_ = activar(que, brain.settings, engine, ask)

    if not puerta_.permitido:
        return puerta_.motivo or "No lo activé."

    if clave == PULSAR:
        set_session(**{VENTANA: _primer_plano() or None})

    set_session(**{clave: True})
    return f"Activado para esta sesión: {que}. Necesita el modo voz (/voz) y no funciona en /silencio."


def comando_conversacion(brain, resto, engine, ask) -> str:
    return _interruptor(brain, resto, engine, ask, "conversación seguida", CONVERSACION, "Uso: /conversacion on|off")


def comando_pulsar(brain, resto, engine, ask) -> str:
    return _interruptor(brain, resto, engine, ask, "pulsar-y-hablar", PULSAR, "Uso: /pulsar on|off")
