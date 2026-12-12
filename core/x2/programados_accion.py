"""Programados de tipo acción (2.x, flag asia_2_x): el tick los corre solo, por el motor y con un «sí» previo.

    /programar <cuándo>: !nota <texto>     añade una línea a data/programacion/notas.txt
    /programar <cuándo>: !pendientes       dice cuántos pendientes tienes abiertos

- **Lista cerrada** (`ACCIONES`): nada de red, dinero, ejecutar ni rutas que venga del texto.
- **El «sí» previo** se pide al crear, una vez por programado (nunca «en esta sesión» ni «siempre»), y queda como una
  huella de la acción, su texto y su horario. Si algo de eso cambia en el archivo, no corre.
- **Al vencer**, va por el motor sin nadie presente, con un permiso exacto para esa acción en una copia del motor: las
  políticas fijas, el modo local y tus reglas «prohibido» siguen ganando.
- La huella no lleva clave: protege de un descuido, no de un proceso de tu usuario que reescriba el archivo (igual que
  Duet, 2x_DISENO.md 13.B). Asia no puede escribir programados.json fuera de su módulo.
"""
import copy
from datetime import datetime
from pathlib import Path

from core import flag_2x, paths
from core.permissions import Request
from core.permissions.engine import Grant
from core.tasks import TaskList
from core.x2 import comun

HERRAMIENTA = "x2-programado"
APROBAR = "x2-programado-aprobar"        # el motor la trata como «solo una vez»
# nombre -> (verbo para el motor, qué hace). El verbo da el nivel; un verbo desconocido contaría como red.
ACCIONES = {
    "nota": ("anexar", "añadir una línea a data/programacion/notas.txt"),
    "pendientes": ("leer", "decir cuántos pendientes tienes abiertos"),
}
MAX_TEXTO = 200
MAX_NOTAS = 256 * 1024
USO = "Acciones programables: " + "; ".join(f"!{n} ({d})" for n, (_, d) in ACCIONES.items()) + "."


class Aprobadas:
    def __init__(self, settings, notas=None, pendientes=None):
        self.settings = settings
        self.notas = Path(notas or paths.PROGRAMADOS_NOTAS_FILE)
        self.pendientes = pendientes

    def interpretar(self, cuerpo: str):
        """(acción, texto) de «!nota comprar pan»; None si no empieza por «!»; ValueError si no vale."""
        if not flag_2x.activo(self.settings) or not cuerpo.startswith("!"):
            return None

        nombre, _, texto = cuerpo[1:].partition(" ")
        nombre, texto = nombre.lower(), " ".join(texto.split())

        if nombre not in ACCIONES:
            raise ValueError(USO)

        if nombre == "nota" and not texto:
            raise ValueError("Falta el texto de la nota: !nota <texto>.")

        if len(texto) > MAX_TEXTO:
            raise ValueError(f"El texto pasa de {MAX_TEXTO} caracteres.")

        return (HERRAMIENTA, ACCIONES[nombre][0], nombre), cuerpo.strip()

    def es_suya(self, accion) -> bool:
        return bool(accion) and accion[0] == HERRAMIENTA

    def pedir_si(self, engine, ask, accion, texto: str, cuando: datetime, repetir) -> bool:
        verbo, nombre = accion[1], accion[2]
        horario = repetir or f"una vez, el {cuando:%d/%m a las %H:%M}"
        detalle = (f"{ACCIONES[nombre][1]} · «{texto[:MAX_TEXTO]}» · {horario} · correrá sola, sin volver a preguntar")
        return engine.authorize(Request(APROBAR, "escribir", nombre, detalle=detalle, origen="programados"),
                                ask).permitido

    def huella(self, p) -> str:
        if p.repetir in ("diario", "semanal"):
            hora = p.cuando.strftime("%H:%M") + (f" {p.cuando.weekday()}" if p.repetir == "semanal" else "")
        else:
            hora = "" if p.repetir else p.cuando.isoformat(timespec="seconds")

        return comun.sha256("\n".join([*p.accion, p.texto, p.repetir or "", hora]))

    def correr(self, p, engine):
        """(estado, mensaje) para el tick."""
        if not flag_2x.activo(self.settings):
            return "necesita_si", f"Necesito asia_2_x encendido para: {p.texto}"

        nombre = p.accion[2]
        verbo = ACCIONES[nombre][0] if nombre in ACCIONES else None

        if verbo is None or p.accion != (HERRAMIENTA, verbo, nombre) or p.aprobado != self.huella(p):
            return "necesita_si", f"Necesito tu sí para: {p.texto} (cambió o no se aprobó; vuelve a programarlo)"

        desatendido = copy.copy(engine)
        desatendido.attended = False
        desatendido.pending = None
        desatendido.grants = [*engine.grants, Grant(HERRAMIENTA, verbo, nombre, "sesion")]   # lista nueva: solo aquí
        permiso = desatendido.authorize(Request(HERRAMIENTA, verbo, nombre, origen="programados"), None)

        if not permiso.permitido:
            return "necesita_si", f"El motor de permisos no deja correr: {p.texto}"

        try:
            return "ejecutada", getattr(self, f"_{nombre}")(p)
        except (OSError, ValueError, KeyError, TypeError) as error:
            return "error", f"Falló «{p.texto}»: {type(error).__name__}"

    def _nota(self, p) -> str:
        texto = p.texto.partition(" ")[2]
        limpio = "".join(c for c in " ".join(texto.split()) if c.isprintable())[:MAX_TEXTO]

        if self.notas.exists() and self.notas.stat().st_size > MAX_NOTAS:
            raise ValueError("notas llenas")

        self.notas.parent.mkdir(parents=True, exist_ok=True)

        with open(self.notas, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M} {limpio}\n")

        return f"Hecho: anoté «{limpio}»."

    def _pendientes(self, p) -> str:
        abiertos = (self.pendientes or TaskList()).open_tasks()
        return f"Tienes {len(abiertos)} pendiente(s) abierto(s); /pendientes los lista."
