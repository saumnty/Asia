"""2.x, SIMULADO (sin cablear): pulsar-y-hablar y conversación seguida sobre una VoiceSession.

No hay gancho de teclado ni comando: la tecla, la sesión de voz y quien responde los pone quien llama (en las pruebas,
falsos). Encender cualquiera de las dos pasa por asia_2_x y el motor de permisos.

La conversación seguida no escucha mientras haya una confirmación pendiente: un "sí" que se cuele de la sala no puede
aprobar nada.
"""
from contextlib import contextmanager

from core.permissions import EJECUTAR, Request
from core.x2.comun import puerta

ESPERA_S = 8                # lo que espera a que sigas hablando
MAX_TURNOS = 10             # una sala con ruido no deja el micrófono abierto para siempre
SIN_FIN_MS = 10 ** 9        # con la tecla pulsada, una pausa no corta la frase
DESPEDIDAS = frozenset({"ya", "gracias", "nada mas", "nada más", "para", "silencio", "adios", "adiós"})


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


def despedida(texto: str) -> bool:
    return " ".join(texto.lower().strip(" .,!¡¿?").split()) in DESPEDIDAS


def conversacion_seguida(session, responder, hay_pendiente, max_turnos: int = MAX_TURNOS) -> int:
    """Tras una respuesta, sigue escuchando ESPERA_S sin palabra de activación. responder(texto) atiende cada frase.
    Termina con silencio, una despedida, una confirmación pendiente o max_turnos. Devuelve las frases atendidas."""
    turnos = 0

    while turnos < max_turnos and not hay_pendiente():
        session.wait_reading()                      # que no se oiga a sí misma

        with _config(session, start_timeout_s=ESPERA_S):
            oido = session.listen()

        # Otra vez: la pregunta pudo salir mientras escuchaba.
        if not oido.text or despedida(oido.text) or hay_pendiente():
            break

        responder(oido.text)
        turnos += 1

    return turnos
