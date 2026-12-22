"""Puente entre Asia 1.0 y el motor de permisos (fase F1).

Las confirmaciones de 1.0 siguen siendo las suyas; las preguntas del motor de 2.0 las lleva
core/permissions/sesion.py. Este módulo es lo poco que las une con 2.0, sin cambiar lo que el usuario ve:

- `antes(accion, objetivo, etiquetas=…)`: consulta el motor antes de una acción confirmable de 1.0
  y devuelve un motivo solo si una política fija la PROHÍBE (archivo protegido, .env, claves, lo
  emocional hacia fuera…). Si no, 1.0 sigue con su confirmación de siempre: mismas frases, mismos
  pendientes, mismos textos. Con el flag `asia_2_0` (B1.3) usa `engine.veto`: además el modo local en
  lo que toca la red y las reglas PROHIBIDO de config/permisos.json, y falla cerrado ante un error.
- `vetado(…)`: lo mismo para los caminos de 1.0 que no preguntan (app por nombre exacto, crear o anexar
  un archivo, remember, add_task…), solo con el flag; sin él, None sin consultar nada.
- `resuelto(accion, objetivo, permitido, via)`: anota en logs/permisos.jsonl lo que respondió el
  usuario (preguntar→si / preguntar→no, decidió usuario:texto o usuario:voz).
- `entrada(via)`: el launcher dice si el mensaje en curso llegó por voz o por texto.
- `frase(texto, settings)`: frases fijas de 2.0, por texto exacto y solo con el flag `asia_2_0`
  ("qué has hecho hoy" → resumen de hoy de logs/permisos.jsonl; "deshaz eso" → /deshacer 1).
- `reversible(accion, almacen, settings)`: copia previa del JSON de memoria que una acción
  (remember, forget, add_task, close_task) va a cambiar, para que /deshacer lo restaure. Solo con
  el flag: sin él nada podría restaurarla y no se guardan copias de la memoria.

Nada de aquí rompe a quien llama: sin flag o sin ajustes, `frase` devuelve None y `reversible`
no copia nada; si la copia o la bitácora fallan, la acción sigue igual. Sin el flag, `antes` y
`resuelto` no cambian lo que se ve, salvo que una política fija prohíba la acción. Un
config/permisos.json roto sí la detiene (ignorarlo podría abrir lo que una regla prohíbe).
"""
import os
import uuid
from contextlib import contextmanager
from pathlib import Path

from core import paths
from core.actions.models import command_text
from core.permissions import audit
from core.permissions.engine import USER_VIAS, PermissionEngine, looks_like_path
from core.permissions.rules import Request
from core.permissions.undo import UndoJournal, file_sha
from memory.project_memory import OUTSIDE_PROJECTS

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
REUNION = "reunion"
# Lo oído en la conversación seguida (2.x), sin Enter ni palabra de activación: puede ser la sala o la tele, así que
# tampoco es una vía del usuario.
SEGUIDA = "seguida"
_via = "texto"
CONFIG_ROTA = "No lo hago: config/permisos.json no se puede leer ({error}). Corrígelo o bórralo."
ERROR = "No lo hago: no pude comprobar los permisos ({error})."
FUERA_DE_PROYECTOS = OUTSIDE_PROJECTS     # la misma frase que sin el flag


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


_WIKIPEDIA_SESION = False       # tu «sí» a /wikipedia sesion: solo vive en este proceso (hasta que cierres Asia)


def wikipedia_en_sesion(valor: bool | None = None) -> bool:
    """Lee (o pone) el «sí por sesión» de Wikipedia. Solo lo pone /wikipedia sesion, tras tu respuesta."""
    global _WIKIPEDIA_SESION

    if valor is not None:
        _WIKIPEDIA_SESION = bool(valor)

    return _WIKIPEDIA_SESION


def wikipedia_sin_preguntar(settings) -> bool:
    """web.wikipedia_sin_preguntar (apagado por defecto desde el 21-dic) o tu «sí por sesión»; sin ajustes, o si fallan, solo el segundo."""
    try:
        web = settings.get("web")
        return (isinstance(web, dict) and web.get("wikipedia_sin_preguntar") is True) or _WIKIPEDIA_SESION
    except Exception:
        return _WIKIPEDIA_SESION


def motor(settings=None) -> PermissionEngine:
    """El motor para la carpeta desde donde se llamó a Asia, con las reglas de config/permisos.json.
    Se crea en cada uso (la carpeta y el modo pueden cambiar); la sesión es la del proceso."""
    from core.session import Session

    return PermissionEngine(folders=[Session.get_user_cwd()], mode=modo(settings), session=SESION,
                            wikipedia_sin_preguntar=wikipedia_sin_preguntar(settings))


def diario() -> UndoJournal:
    return UndoJournal(session=SESION)


# ------------------------------------------------------------ confirmaciones de 1.0

def entrada(via):
    """Cómo llegó el mensaje en curso: "voz" o "texto" (lo dice el launcher en cada turno), o "reunion" (lo
    oído en la reunión), que no es una vía del usuario: nunca contesta un sí."""
    global _via
    _via = via if via in USER_VIAS or via in (REUNION, SEGUIDA) else "texto"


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


def ajustes(settings=None):
    """Los ajustes de quien llama o, si no trae (las tools de 1.0), los de Asia: settings.json y los de la
    sesión (SettingsManager.overrides), que es donde se enciende el flag. None si no se pueden crear."""
    if settings is not None:
        return settings

    try:
        from config.settings_manager import SettingsManager

        return SettingsManager()
    except Exception:
        return None


def antes(accion, objetivo="", etiquetas=(), settings=None, alias=()) -> str | None:
    """El motivo, ya anotado en la bitácora, si el motor prohíbe la acción; None si 1.0 puede seguir con su
    confirmación de siempre. Sin el flag asia_2_0, solo las políticas fijas. Con el flag (B1.3), también el
    modo local en lo que toca la red y las reglas PROHIBIDO de config/permisos.json, comparadas con el
    objetivo y con `alias` (otros nombres del mismo objetivo; no van a la bitácora), y un error inesperado
    también lo detiene (falla cerrado)."""
    if activo(ajustes(settings)):
        return _veto(accion, objetivo, etiquetas, ajustes(settings), alias)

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


def vetado(accion, objetivo="", etiquetas=(), settings=None, alias=()) -> str | None:
    """Para los caminos de 1.0 que no preguntan (abrir una app por su nombre exacto, crear o anexar un
    archivo, remember, add_task…): sin el flag, None (como hoy, sin consultar nada); con él, `antes`."""
    return antes(accion, objetivo, etiquetas, settings, alias) if activo(ajustes(settings)) else None


def protegido(accion, ruta, settings=None) -> str | None:
    """Escribir, anexar o crear un archivo protegido de Asia (config/defaults.json…): el motivo, con o sin el flag
    y aunque el motor falle (escritura_protegida no depende de él); None si no es protegido. La negativa va a la
    bitácora por el motor cuando se puede."""
    from core.permissions.engine import PROTECTED_MESSAGE, RED_MESSAGE, es_ruta_de_red, escritura_protegida

    nombre = escritura_protegida(ruta)

    if not nombre:
        return None

    # Una ruta de red o de dispositivo también se niega aquí, pero no es «un archivo protegido de Asia»: se dice lo que es.
    try:
        motivo = antes(accion, str(Path(os.path.abspath(str(ruta)))), settings=settings)   # deja la negativa en la bitácora
    except Exception:
        motivo = None

    if es_ruta_de_red(ruta):
        return RED_MESSAGE.format(nombre=str(ruta)[:200])

    return motivo if motivo and "protegido" in motivo else PROTECTED_MESSAGE.format(nombre=nombre)


def protegido_lectura(ruta, settings=None) -> str | None:
    """Leer o mostrar un archivo que el motor no deja leer (config/settings.json), con o sin el flag y aunque el
    motor falle (lectura_protegida no depende de él): el motivo, ya anotado en la bitácora; None si no lo es."""
    from core.permissions.engine import READ_PROTECTED_MESSAGE, lectura_protegida

    nombre = lectura_protegida(ruta)

    if not nombre:
        return None

    absoluta = os.path.abspath(str(ruta).strip().strip("\"'"))

    try:
        anotada = antes("read_file", absoluta, settings=settings)   # el motor la deja en la bitácora
    except Exception:
        anotada = None

    if not anotada:
        _anotar_negativa(pedido("read_file", absoluta), "protegido")   # una variante que la política no reconoce

    return READ_PROTECTED_MESSAGE.format(nombre=nombre)


def ruta_resumen(project_memory, nombre) -> Path | None:
    """El .md del resumen de ese proyecto, resuelto, o None si el nombre lo sacaría de memory/projects
    ("..\\..\\x", "c:\\x", "a/b", "x:flujo")."""
    from memory.project_memory import ProjectMemory

    base = Path(getattr(project_memory, "projects_dir", None) or paths.PROJECTS_DIR).resolve()
    ruta = (base / ProjectMemory.file_name(str(nombre))).resolve()
    return ruta if ruta.parent == base and ":" not in ruta.name else None


def vetado_proyecto(project_memory, nombre, tecleado="", settings=None) -> str | None:
    """Cambiar el proyecto activo (escribe config/settings.json). Sin el flag, None. Con él: el nombre no puede
    sacar el resumen de memory/projects, y lo para una regla prohibido sobre la acción, el proyecto (o el alias
    tecleado) o la escritura de config/settings.json."""
    settings = ajustes(settings)

    if not activo(settings):
        return None

    fuera = _fuera_de_proyectos("set_active_project", project_memory, nombre)

    if fuera:
        return fuera

    archivo = getattr(settings, "path", None) or paths.SETTINGS_FILE
    return vetado("set_active_project", nombre, settings=settings,
                  alias=(str(archivo), "config/settings.json", tecleado))


def vetado_resumen(accion, project_memory, nombre, settings=None) -> str | None:
    """Guardar o actualizar el resumen de un proyecto (memory/projects/<nombre>.md), antes de leer la carpeta o
    de llamar al modelo. Sin el flag, None. A la bitácora solo va la ruta; nunca la nota ni el resumen."""
    settings = ajustes(settings)

    if not activo(settings):
        return None

    fuera = _fuera_de_proyectos(accion, project_memory, nombre)

    if fuera:
        return fuera

    ruta = ruta_resumen(project_memory, nombre)
    # El prefijo fijo: "memory/projects/**" vale desde cualquier carpeta de trabajo.
    otros = ("memory/projects/" + ruta.name, "" if looks_like_path(str(nombre)) else nombre)
    return vetado(accion, str(ruta), settings=settings, alias=otros)


def vetado_indexar(accion, nombre, ruta=None, settings=None) -> str | None:
    """Indexar o añadir una fuente (también un .zim). Sin el flag, None sin mirar nada. Con él se compara la
    ruta que de verdad se leería (la dada o la que ya tenga la fuente) y el nombre; ni la url ni la licencia."""
    settings = ajustes(settings)

    if not activo(settings):
        return None

    try:
        from core.rag.library import Library

        known = None if ruta else Library().get(nombre)
        efectiva = str(Path(ruta or (known.path if known else ".")).resolve())   # como core/rag/indexer.py
    except Exception as error:
        return _fallo(pedido(accion, nombre), error)

    return vetado(accion, efectiva, settings=settings, alias=(nombre,))


def vetado_leer_carpeta(carpeta, settings=None) -> str | None:
    """Leer una carpeta para resumirla y guardarla. Sin el flag, None sin mirar nada."""
    settings = ajustes(settings)

    if not activo(settings):
        return None

    try:
        ruta = str(Path(carpeta or ".").resolve())     # como tools/file_tool.py: desde la carpeta del proceso
    except Exception as error:
        return _fallo(pedido("read_folder_context", carpeta), error)

    return vetado("read_folder_context", ruta, settings=settings)


def _fuera_de_proyectos(accion, project_memory, nombre) -> str | None:
    try:
        ruta = ruta_resumen(project_memory, nombre)
    except Exception as error:
        return _fallo(pedido(accion, nombre), error)

    if ruta is not None:
        return None

    _anotar_negativa(pedido(accion, nombre), "fuera-de-proyectos")
    return FUERA_DE_PROYECTOS


def _veto(accion, objetivo, etiquetas, settings, alias) -> str | None:
    request = pedido(accion, objetivo, etiquetas)

    try:
        engine = motor(settings)
    except (ValueError, KeyError, TypeError) as error:
        return CONFIG_ROTA.format(error=type(error).__name__)
    except Exception as error:
        return _fallo(request, error)

    try:
        decision = engine.veto(request, also=tuple(alias or ()) + _clave(accion, objetivo))
    except Exception as error:
        return _fallo(request, error)

    return f"No lo hago: {decision.motivo}." if decision else None


def _clave(accion, objetivo) -> tuple:
    """La clave de una acción de memoria, para compararla con las reglas (pedido no la pasa al motor)."""
    return (str(objetivo),) if accion in MEMORIA and objetivo else ()


def _fallo(request, error) -> str:
    """Falla cerrado: no se hace y, si se puede, queda anotado."""
    _anotar_negativa(request, "error")
    return ERROR.format(error=type(error).__name__)


def _anotar_negativa(request, regla) -> None:
    """Una negativa que no decide el motor, en la bitácora (sin el dato de las acciones de memoria)."""
    try:
        objetivo = "" if request.accion in MEMORIA else Path(str(request.objetivo).replace("\\", "/")).name
        audit.log_decision({"sesion": SESION, "origen": request.origen, "herramienta": request.herramienta,
                            "accion": request.accion, "parametros": {"objetivo": audit.clean_target(objetivo)},
                            "nivel": request.level, "etiquetas": sorted(request.etiquetas), "decision": "negar",
                            "decidio": f"regla:{regla}", "regla": regla, "alcance": None, "deshacer": None,
                            "sha256": None})
    except Exception:
        pass


def resuelto(accion, objetivo="", permitido=True, via=ACTUAL, etiquetas=(), sha256=None, settings=None) -> None:
    """Anota lo que respondió el usuario a una confirmación de 1.0. via: "texto", "voz", la del mensaje
    en curso (por defecto) o None si el mensaje no respondía a la pregunta (cuenta como no). Nunca falla."""
    try:
        motor(settings).record_answer(pedido(accion, objetivo, etiquetas, sha256), permitido,
                                      _via if via == ACTUAL else via)
    except Exception:
        pass


# ------------------------------------------------------------ frases fijas

def pide_deshacer(texto, settings=None) -> bool:
    """Es "deshaz eso" (texto exacto) con el flag: Brain lo corre con la sesión, que puede preguntar."""
    return activo(settings) and command_text(texto) in FRASES_DESHACER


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
