"""J4 · Voz en segundo plano, SIMULADA (solo con asia_2_x). Sin micrófono: las frases las trae un `oido` inyectado.

    /fondo on | off | estado

Lo que garantiza el ciclo (`Fondo.paso`), haya micrófono o no:
- solo atiende frases que empiezan por «oye Asia»; el resto se descarta sin guardarse;
- en /silencio (reunión) no escucha; con una confirmación pendiente descarta lo oído: **de fondo nunca se contesta un sí**;
- no acepta comandos «/»; lo oído entra como conversación «seguida», que no sale a ningún externo sin tu sí por envío;
- encenderlo pide tu «sí» y vale solo para la sesión; el audio no se guarda.
El hilo real (palabra de activación de core/voice/wake.py con el launcher) queda pendiente.
"""
import re

from core.permissions import EJECUTAR, Request, puente
from core.x2 import comun

ACTIVACION = re.compile(r"^\W*(?:oye|hey|ey)[\s,]+asia\b[\s,:.!¿¡]*", re.I)
MAX_FRASE = 500
USO = "Uso: /fondo on|off|estado"
SIN_MICROFONO = "Encendido, pero sin micrófono de fondo conectado (hoy es simulado): no hay nada escuchando."


class Fondo:
    def __init__(self, oido, responder, hay_pendiente, silenciado):
        """oido() -> texto o None; responder(texto); hay_pendiente() y silenciado() -> bool."""
        self.oido, self.responder, self.hay_pendiente, self.silenciado = oido, responder, hay_pendiente, silenciado
        self.encendido = False

    def paso(self) -> str:
        """Una vuelta: "apagado", "silencio", "nada", "descartado", "pendiente" o "atendido"."""
        if not self.encendido:
            return "apagado"
        if self.silenciado():
            return "silencio"                       # ni siquiera se pide al micrófono
        oido = self.oido()
        if not oido:
            return "nada"
        hallado = ACTIVACION.match(str(oido))
        if not hallado:
            return "descartado"
        if self.silenciado():
            return "silencio"
        if self.hay_pendiente():
            return "pendiente"
        frase = str(oido)[hallado.end():].strip()[:MAX_FRASE]
        if not frase or frase.startswith("/") or frase.lower().startswith("barra "):
            return "descartado"
        antes = puente.via_actual()
        puente.entrada(puente.SEGUIDA)
        try:
            self.responder(frase)
        finally:
            puente.entrada(antes)
        return "atendido"


def _pendiente(brain) -> bool:
    from launcher import awaiting_confirmation          # la misma lista que usa la conversación seguida

    return awaiting_confirmation(brain)


def comando_fondo(brain, resto, engine, ask) -> str:
    accion = str(resto or "").strip().lower() or "estado"
    fondo = getattr(brain, "fondo", None)
    if accion == "estado":
        return f"Voz en segundo plano: {'encendida' if fondo and fondo.encendido else 'apagada'} (simulada). {USO}"
    if accion == "off":
        if fondo:
            fondo.encendido = False
        return "Voz en segundo plano apagada."
    if accion != "on":
        return USO
    paso = comun.puerta(brain.settings, engine, Request(
        "voz", "ejecutar", "voz en segundo plano", nivel=EJECUTAR, origen="voz_manos",
        pregunta="¿Dejo la escucha en segundo plano («oye Asia») en esta sesión?",
        detalle="Usa tu micrófono. El audio no se guarda; de fondo nunca se contesta un sí."), ask)
    if not paso:
        return paso.motivo or "No la encendí."
    oido = getattr(brain, "oido_fondo", None)
    if fondo is None:
        fondo = brain.fondo = Fondo(oido or (lambda: None), getattr(brain, "responder_fondo", None) or (lambda t: None),
                                    getattr(brain, "hay_pendiente_fondo", None) or (lambda: _pendiente(brain)),
                                    lambda: bool(getattr(brain, "silent", False)))
    fondo.encendido = True
    return "Voz en segundo plano encendida (simulada)." if oido else SIN_MICROFONO
