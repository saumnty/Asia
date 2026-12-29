"""El «sí» desde la app de escritorio, en dos pasos (solo con asia_2_x).

1. La app pide una acción: no se cambia nada. Asia contesta con la pregunta del motor de permisos, lo que va a pasar y un
   boleto de un solo uso.
2. La app muestra eso y, si pulsas «Sí», manda lo mismo con el boleto. Solo entonces se hace.

El boleto vale CADUCA_S segundos, para ese dispositivo, esa acción, ese elemento y lo que se mostró: si algo cambió entre
los dos pasos no se hace. Cualquier intento fallido lo gasta. La petición es de la herramienta «x2-app», que el motor
pregunta SIEMPRE (ni regla libre, ni «sí siempre», ni modo abierto) y que se resuelve en una copia del motor: la pregunta
que tengas pendiente en la terminal no se toca.

**Límite**: el servidor no distingue tu clic de otro programa que tenga el token de tu navegador. Por eso desde la app
solo se QUITA acceso (revocar, olvidar); dar acceso, escribir o gastar se sigue haciendo en la terminal.
"""
import copy
import hashlib
import hmac
import json
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Callable

from core.permissions import PREGUNTAR, Request
from core.x2 import comun
from core.x2.emparejar import bitacora

CADUCA_S = 60
CAMBIO = "Cambió desde que lo viste: vuelve a pedirlo."
NO_VALE = "Esa confirmación ya no vale: vuelve a pedirlo."
SIN_PAREJA = "Para cambiar algo, empareja esta ventana primero."


@dataclass(frozen=True)
class Plan:
    """Lo que la acción va a hacer. Armarlo no cambia nada."""
    request: Request
    huella: str                 # de lo que se te muestra: si cambia, no vale
    hacer: Callable             # () -> "" o el motivo por el que no se pudo
    tambien: Request = None     # la misma cosa en la terminal: si una regla tuya la prohíbe, aquí tampoco


def huella(dato) -> str:
    return hashlib.sha256(json.dumps(dato, sort_keys=True, ensure_ascii=True, default=str).encode("ascii")).hexdigest()


def peticion(accion: str, objetivo: str, pregunta: str, detalle: str) -> Request:
    return Request("x2-app", accion, objetivo, nivel="escribir", origen="app", pregunta=pregunta, detalle=detalle)


class Confirmador:
    def __init__(self, settings, engine, reloj=time.monotonic, log=None):
        self.settings, self.engine, self.reloj, self.log = settings, engine, reloj, log
        self._boletos = {}                      # dispositivo -> lo pedido (uno: pedir otro anula el anterior)
        self._candado = threading.Lock()

    def _motor(self):
        """El mismo motor sin lo pendiente ni los permisos ya dados. Un permisos.json roto lanza: se niega."""
        motor = copy.copy(self.engine() if callable(self.engine) else self.engine)
        motor.pending, motor.voice_rejected, motor.grants = None, False, []
        motor.reload_config()
        motor.always = []
        return motor

    def _anotar(self, evento, dispositivo, accion):
        bitacora(evento, self.log, id=dispositivo, accion=accion)

    def pedir(self, dispositivo: str, pantalla: str, accion: str, ident, valor, plan: Plan) -> tuple:
        """({"id", "pregunta", "detalle", "caduca_s"}, "") o (None, motivo). No cambia nada."""
        if not dispositivo or dispositivo == "maestro":
            return None, SIN_PAREJA

        try:
            motor = self._motor()
            vetada = motor.veto(plan.tambien) if plan.tambien else None
            decision = vetada or motor.check(plan.request)
        except (OSError, ValueError, KeyError, TypeError):
            return None, "No pude leer tus permisos: no se hace."

        if decision.efecto != PREGUNTAR:        # prohibido; y si saliera libre, tampoco: desde la app siempre se pregunta
            self._anotar("app_negada", dispositivo, accion)
            return None, decision.motivo or "El motor de permisos no lo permite."

        boleto = secrets.token_urlsafe(24)

        with self._candado:
            self._boletos[dispositivo] = {
                "boleto": boleto, "vence": self.reloj() + CADUCA_S, "que": (pantalla, accion, huella([ident, valor])),
                "huella": plan.huella, "pregunta": decision.pregunta, "detalle": plan.request.detalle}

        self._anotar("app_pedida", dispositivo, accion)
        return {"id": boleto, "pregunta": decision.pregunta, "detalle": plan.request.detalle, "caduca_s": CADUCA_S}, ""

    def confirmar(self, dispositivo: str, pantalla: str, accion: str, ident, valor, dado, planear) -> tuple:
        """(True, "") hecho; (False, motivo) si no. `planear()` vuelve a mirar cómo está la cosa ahora."""
        with self._candado:
            guardado = self._boletos.pop(dispositivo, None)     # se gasta antes de mirar nada

        vale = (guardado is not None and isinstance(dado, str)
                and hmac.compare_digest(dado.encode("utf-8", "replace"), guardado["boleto"].encode("ascii"))
                and self.reloj() <= guardado["vence"] and guardado["que"] == (pantalla, accion, huella([ident, valor])))

        if not vale:
            self._anotar("app_negada", dispositivo, accion)
            return False, NO_VALE

        plan, motivo = planear()

        if plan is None or plan.huella != guardado["huella"]:
            self._anotar("app_negada", dispositivo, accion)
            return False, motivo or CAMBIO

        def si(pregunta, detalle):              # solo contesta a LA pregunta que viste; texto fijo, no el del cliente
            return ("sí", "texto") if (pregunta, detalle) == (guardado["pregunta"], guardado["detalle"]) else None

        try:
            motor = self._motor()

            if plan.tambien and motor.veto(plan.tambien) is not None:
                self._anotar("app_negada", dispositivo, accion)
                return False, "Lo prohíbe una regla tuya."

            paso = comun.puerta(self.settings, motor, plan.request, si, red=True)
        except (OSError, ValueError, KeyError, TypeError):
            return False, "No pude leer tus permisos: no se hace."

        if not paso:
            self._anotar("app_negada", dispositivo, accion)
            return False, paso.motivo or "El motor de permisos no lo permite."

        motivo = plan.hacer()
        self._anotar("app_negada" if motivo else "app_hecha", dispositivo, accion)
        return (False, motivo) if motivo else (True, "")
