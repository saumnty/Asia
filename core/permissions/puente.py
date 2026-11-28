"""Puente entre Asia 1.0 y el motor de permisos (fase F1).

Brain no usa todavía el motor para decidir (decisión 1 del maratón): sus confirmaciones siguen
siendo las de 1.0. Este módulo es lo poco que las une con 2.0, sin cambiar lo que el usuario ve:

- `antes(accion, objetivo, etiquetas=…)`: consulta el motor antes de una acción confirmable de 1.0
  y devuelve un motivo solo si una política fija la PROHÍBE (archivo protegido, .env, claves, lo
  emocional hacia fuera…). Si no, 1.0 sigue con su confirmación de siempre: mismas frases, mismos
  pendientes, mismos textos.
- `resuelto(accion, objetivo, permitido, via)`: anota en logs/permisos.jsonl lo que respondió el
  usuario (preguntar→si / preguntar→no, decidió usuario:texto o usuario:voz).
- `entrada(via)`: el launcher dice si el mensaje en curso llegó por voz o por texto.
- `frase(texto, settings)`: frases fijas de 2.0, por texto exacto y solo con el flag `asia_2_0`
  ("qué has hecho hoy" → resumen de hoy de logs/permisos.jsonl; "deshaz eso" → /deshacer 1).
- `reversible(accion, almacen, settings)`: copia previa del JSON de memoria que una acción
  (remember, forget, add_task, close_task) va a cambiar, para que /deshacer lo restaure. Solo con
  el flag: sin él nada podría restaurarla y no se guardan copias de la memoria.

Nada de aquí rompe a quien llama: sin flag o sin ajustes, `frase` devuelve None y `reversible`
no copia nada; si la copia o la bitácora fallan, la acción sigue igual. `antes` y `resuelto` no
dependen del flag: no cambian lo que se ve, salvo que una política fija prohíba la acción. Un
config/permisos.json roto sí la detiene (ignorarlo podría abrir lo que una regla prohíbe).
"""
import uuid
from contextlib import contextmanager
from pathlib import Path

from core.actions.models import command_text
from core.permissions import audit
from core.permissions.engine import USER_VIAS, PermissionEngine
from core.permissions.rules import Request
from core.permissions.undo import UndoJournal, file_sha

FLAG = "asia_2_0"
# Una sesión por proceso: la misma en la bitácora y en el diario de deshacer.
SESION = uuid.uuid4().hex[:8]

FRASES_HOY = {
    "que has hecho hoy", "que hiciste hoy", "que has hecho hoy asia", "que hiciste hoy asia",
    "muestra lo que has hecho hoy", "dime que has hecho hoy",
}
FRASES_DESHACER = {"deshaz eso", "deshacer eso", "deshaz lo ultimo", "deshacer lo ultimo"}
# Acciones de memoria: su objetivo sería el dato, así que no va ni al motor ni a la bitácora.
MEMORIA = {"remember", "forget", "add_task", "close_task"}
ACTUAL = "actual"                # via por defecto de resuelto(): la del mensaje en curso
_via = "texto"
CONFIG_ROTA = "No lo hago: config/permisos.json no se puede leer ({error}). Corrígelo o bórralo."


def activo(settings) -> bool:
    """El flag asia_2_0 está encendido (sin ajustes, o si fallan, no)."""
    getter = getattr(settings, "get", None)

    try:
        return bool(getter(FLAG, False)) if getter else False
    except Exception:
        return False


def modo(settings) -> str:
    """El modo confidencial de la sesión (normal si no hay ajustes)."""
    from core.confidential import current_mode

    try:
        return current_mode(settings) if settings is not None else "normal"
    except Exception:
        return "normal"


def motor(settings=None) -> PermissionEngine:
    """El motor para la carpeta desde donde se llamó a Asia, con las reglas de config/permisos.json.
    Se crea en cada uso (la carpeta y el modo pueden cambiar); la sesión es la del proceso."""
    from core.session import Session

    return PermissionEngine(folders=[Session.get_user_cwd()], mode=modo(settings), session=SESION)


def diario() -> UndoJournal:
    return UndoJournal(session=SESION)


# ------------------------------------------------------------ confirmaciones de 1.0

def entrada(via):
    """Cómo llegó el mensaje en curso: "voz" o "texto" (lo dice el launcher en cada turno)."""
    global _via
    _via = via if via in USER_VIAS else "texto"


def via_actual() -> str:
    """"voz" o "texto": cómo llegó el mensaje en curso."""
    return _via


def pedido(accion, objetivo="", etiquetas=(), sha256=None) -> Request:
    """La acción de 1.0 como la ve el motor."""
    etiquetas = frozenset(str(e) for e in etiquetas or ())

    if accion == "enviar":               # "confirmar envío": el objetivo es el proveedor
        return Request("proveedor", "enviar", str(objetivo or ""), etiquetas=etiquetas, sha256=sha256)

    if accion == "wikipedia":            # la búsqueda ofrecida: Wikipedia offline, una lectura
        return Request("asia", "search_project_rag", "wikipedia")

    if accion in MEMORIA:
        return Request("asia", accion, "")

    return Request("asia", accion, str(objetivo or ""), etiquetas=etiquetas, sha256=sha256)


def antes(accion, objetivo="", etiquetas=(), settings=None) -> str | None:
    """El motivo, ya anotado en la bitácora, si una política fija del motor prohíbe la acción; None si
    1.0 puede seguir con su confirmación de siempre."""
    try:
        engine = motor(settings)
    except (ValueError, KeyError, TypeError) as error:
        return CONFIG_ROTA.format(error=type(error).__name__)
    except Exception:
        return None

    try:
        decision = engine.forbidden(pedido(accion, objetivo, etiquetas))
    except Exception:
        return None

    return f"No lo hago: {decision.motivo}." if decision else None


def resuelto(accion, objetivo="", permitido=True, via=ACTUAL, etiquetas=(), sha256=None, settings=None) -> None:
    """Anota lo que respondió el usuario a una confirmación de 1.0. via: "texto", "voz", la del mensaje
    en curso (por defecto) o None si el mensaje no respondía a la pregunta (cuenta como no). Nunca falla."""
    try:
        motor(settings).record_answer(pedido(accion, objetivo, etiquetas, sha256), permitido,
                                      _via if via == ACTUAL else via)
    except Exception:
        pass


# ------------------------------------------------------------ frases fijas

def frase(texto, settings=None) -> str | None:
    """La respuesta a una frase fija de 2.0, o None si el texto no es una (o el flag está apagado)."""
    if not activo(settings):
        return None

    comando = command_text(texto)

    if comando in FRASES_HOY:
        return audit.today_summary()

    if comando in FRASES_DESHACER:
        from core.comandos2 import Comandos2

        try:
            engine = motor(settings)
        except (ValueError, KeyError, TypeError) as error:
            return CONFIG_ROTA.format(error=type(error).__name__)

        return Comandos2(engine, journal=diario(), settings=settings).handle("/deshacer 1")

    return None


# ------------------------------------------------------------ copia previa de la memoria

def _ruta(almacen) -> Path | None:
    """El JSON de un almacén (MemoryManager.memory_file, TaskList.path) o la ruta misma."""
    for name in ("memory_file", "path"):
        value = getattr(almacen, name, None)

        if isinstance(value, (str, Path)):
            return Path(value)

    return Path(almacen) if isinstance(almacen, (str, Path)) else None


def _copiar(accion, almacen, settings):
    try:
        ruta = _ruta(almacen) if activo(settings) else None

        if ruta is None:
            return None

        journal = diario()
        entry_id = journal.new_id()
        return journal, entry_id, ruta, file_sha(ruta), journal.snapshot(entry_id, ruta)
    except Exception:
        return None


@contextmanager
def reversible(accion, almacen, settings=None):
    """Copia previa del JSON de memoria que la acción va a cambiar, anotada en el diario de deshacer
    si de verdad cambió. Uso: `with puente.reversible("remember", self.memory, self.settings): …`."""
    copia = _copiar(accion, almacen, settings)

    try:
        yield
    finally:
        if copia is not None:
            journal, entry_id, ruta, antes, habia = copia

            try:
                if file_sha(ruta) == antes:
                    journal.discard(entry_id)       # no cambió nada: no hay nada que deshacer
                else:
                    journal.record_memory(entry_id, ruta, habia, accion)
            except Exception:
                pass
