"""Bots con credenciales LIMITADAS (solo con asia_2_x). Simulado: no hay ejecutores reales ni cuentas.

El ejecutor de un bot no recibe el entorno: recibe una `Caja` que solo entrega las variables que ESE bot declara, mientras
no lo hayas revocado y sin pasar de un tope de acciones por hora. Los valores no se registran y se tapan en lo que el
ejecutor devuelva. «/bots credenciales <bot>» dice qué variables declara y si existen, nunca su valor.
"""
import json
import os
import time
from pathlib import Path

from core import paths
from core.atomic_write import write_json_atomic
from core.x2 import bots as bt

POR_HORA = 10
TAPADO = "«credencial»"


class Estado:
    """Revocados y usos de la última hora (data/bots/credenciales.json)."""

    def __init__(self, ruta=None):
        self.ruta = Path(ruta or paths.BOT_CREDENTIALS_FILE)

    def leer(self) -> dict:
        try:
            d = json.loads(self.ruta.read_text(encoding="utf-8"))
            return {"revocados": [str(x) for x in d["revocados"]],
                    "usos": {str(k): [float(t) for t in v] for k, v in d["usos"].items()}}
        except FileNotFoundError:
            return {"revocados": [], "usos": {}}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {"revocados": ["*"], "usos": {}, "roto": True}     # roto: nadie usa nada hasta que lo mires

    def guardar(self, d: dict):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(self.ruta, d)

    def revocar(self, nombre: str, si: bool = True):
        d = self.leer()
        if d.get("roto"):                       # guardar encima dejaría a todos revocados para siempre
            raise bt.ErrorBot(f"no puedo leer {self.ruta}: revísalo o bórralo; mientras, ningún bot usa credenciales")
        d["revocados"] = sorted(set(d["revocados"]) - {nombre} | ({nombre} if si else set()))
        self.guardar(d)

    def revocado(self, nombre: str) -> bool:
        r = self.leer()["revocados"]
        return nombre in r or "*" in r


class Caja:
    def __init__(self, bot: bt.Bot, entorno, estado: Estado):
        self._bot, self._entorno, self._estado = bot, entorno, estado
        self.usadas, self._valores = [], []

    def usar(self, nombre: str) -> str:
        if self._estado.revocado(self._bot.nombre):
            raise bt.ErrorBot("las credenciales de este bot están revocadas")
        valor = bt.credencial(self._bot, nombre, self._entorno)        # solo las declaradas
        self.usadas.append(nombre)
        self._valores.append(valor)
        return valor

    def tapar(self, texto: str) -> str:
        for valor in sorted(self._valores, key=len, reverse=True):
            texto = texto.replace(valor, TAPADO)
        return texto


def ejecutar(settings, engine, bot: bt.Bot, accion: str, parametros, ask, ejecutor=None, entorno=None, estado=None,
             bitacora=None, reloj=time.time) -> bt.Resultado:
    """Como `bots.ejecutar`, pero `ejecutor(accion, parametros, caja)` solo alcanza las credenciales de su bot."""
    estado = estado or Estado()
    if estado.revocado(bot.nombre):
        return bt.Resultado(bot.nombre, str(accion)[:40], "-", texto="Ese bot está revocado (/bots permitir).")
    recientes = [t for t in estado.leer()["usos"].get(bot.nombre, []) if reloj() - t < 3600]
    if len(recientes) >= POR_HORA:
        return bt.Resultado(bot.nombre, str(accion)[:40], "-", texto=f"Ese bot ya hizo {POR_HORA} acciones en la última hora.")
    if ejecutor is None:
        return bt.ejecutar(settings, engine, bot, accion, parametros, ask, bitacora=bitacora)
    caja = Caja(bot, os.environ if entorno is None else entorno, estado)

    def con_caja(definida, datos):
        d = estado.leer()                     # se cuenta al intentarlo: un fallo también
        if d.get("roto"):
            raise bt.ErrorBot("estado de credenciales ilegible")
        d["usos"][bot.nombre] = [*recientes, reloj()]
        estado.guardar(d)
        return caja.tapar(str(ejecutor(definida, datos, caja)))

    return bt.ejecutar(settings, engine, bot, accion, parametros, ask, ejecutor=con_caja, bitacora=bitacora)


def informe(bot: bt.Bot, entorno=None, estado=None) -> str:
    entorno = os.environ if entorno is None else entorno
    estado = estado or Estado()
    lineas = [f"Bot «{bot.nombre}»" + (" · REVOCADO" if estado.revocado(bot.nombre) else ""),
              f"Permisos: {', '.join(sorted(bot.permisos))}. Tope: {POR_HORA} acciones por hora."]
    lineas += [f"- {logico}: variable {variable} ({'definida' if (entorno.get(variable) or '').strip() else 'sin definir'})"
               for logico, variable in bot.credenciales.items()] or ["- no declara credenciales"]
    return "\n".join(lineas)
