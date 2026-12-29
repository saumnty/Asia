"""Lo común de las piezas de 2.x: el flag, el modo confidencial y la puerta del motor de permisos."""
import hashlib
from dataclasses import dataclass

from core import flag_2x
from core.permissions import puente

FLAG_APAGADO = "Esto es de 2.x: enciende asia_2_x en tu settings.json."
MODO_LOCAL = "En modo local no sale nada a la red."
# Sin esto, un modelo pequeño toma «Asia» por el continente (lo vimos en /debate y al crear un Word).
CONTEXTO_ASIA = ("Contexto: «Asia» (A.S.I.A.) es el asistente de IA local del usuario, un proyecto de software en Python que "
                 "corre en su computadora. No es el continente ni un lugar: si el pedido la menciona, habla de ese programa.")


@dataclass
class Puerta:
    permitido: bool
    motivo: str = ""

    def __bool__(self):
        return self.permitido


def modo(settings) -> str:
    return puente.modo(settings)


def motor_vigente(brain, engine):
    """Para lo que llega por HTTP: un motor nuevo con la carpeta, el modo y las reglas de AHORA, sin tocar el de la
    terminal (su pregunta pendiente). Sin sesión de permisos (pruebas), el que se dio. permisos.json roto: lanza."""
    sesion = getattr(brain, "sesion_permisos", None)
    return sesion()._nuevo() if callable(sesion) else engine


def sha256(texto) -> str:
    datos = texto if isinstance(texto, bytes) else str(texto).encode("utf-8", "replace")
    return hashlib.sha256(datos).hexdigest()


def puerta(settings, engine, request, ask=None, *, red=False) -> Puerta:
    """Flag encendido, modo confidencial y motor de permisos, en ese orden. Con red=True, el modo local la corta
    sin preguntar. Sin nadie que conteste (ask=None), lo que preguntaría se niega."""
    if not flag_2x.activo(settings):
        return Puerta(False, FLAG_APAGADO)

    if red and (modo(settings) == "local" or getattr(engine, "mode", "normal") == "local"):
        return Puerta(False, MODO_LOCAL)

    resultado = engine.authorize(request, ask)
    return Puerta(bool(resultado.permitido), resultado.mensaje or "")


def confirmar(settings, engine, herramienta, accion, objetivo, pregunta, detalle="", ask=None) -> Puerta:
    """Una pregunta explícita («¿Borro…?»): nivel EJECUTAR, así que el motor SIEMPRE pregunta; sin nadie que conteste, se niega.
    La frase es la tuya: el motor solo la usa para (herramienta, accion) conocidas (core/permissions/engine.py)."""
    from core.permissions import EJECUTAR, Request

    return puerta(settings, engine, Request(herramienta, accion, objetivo, nivel=EJECUTAR, origen="asia", pregunta=pregunta, detalle=detalle), ask)
