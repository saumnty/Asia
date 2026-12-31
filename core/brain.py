from memory.memory_manager import MemoryManager
from core.intent_engine import IntentEngine
from tools.tool_registry import ToolRegistry
from providers.provider_router import ProviderRouter
from memory.project_memory import ProjectMemory
from config.settings_manager import SettingsManager
from core.actions.code import CodeActions
from core.actions.comandos_2_0 import Comandos2Actions
from core.actions.explore import ExploreActions
from core.actions.hide import HideActions
from core.actions.library import LibraryActions
from core.actions.memory import MemoryActions, whole_memory_text
from core.actions.models import ModelActions, command_text, model_command
from core.actions.confidential import ConfidentialActions, confidential_command
from core.permissions import puente
from core.actions.tasks import TaskActions
from core.actions.timing import TimingActions, timing_command
from core.actions.voice import VoiceActions, voice_command
from core.actions.affect import AffectActions, affect_command
from core import diagnostico
from core import timing
from core import ayuda_2x, flag_2x
from core.commands import is_launcher_command, options_text, resolve as resolve_command, unknown_message as unknown_command
from core.session import Session
from core.chat_memory import asks_whole_memory, is_recall
from core.early_load import EarlyLoad
from core.fast_chat import is_clear_chat
from core import file_lookup, pregunta_general, quien_es
from core.eco import NOTHING_SAID, asks_what_i_said, greeting_reply, literal_text
from core.clock import days_until
from core.fixed_intents import clock_question, fixed_intent, library_search, reminder_command, says_library
from core.reflection import asks_previous_session, load_summary, previous_session_text
from core.recent_facts import DEFAULT_KNOWN_UNTIL, asks_recent_fact, is_affirmative, offer_text
from tools.app_tool import AppTool
from core.provenance import USUARIO, Fragment, current_fragments, record, request_sources
from core.rag.library import Library
from core.rag.tokens import without_accents
# wants_synthesis y wants_unverified se importan desde aquí en las pruebas.
from core.actions.sandbox import RUN_CANCEL_PHRASES, RUN_CONFIRM_PHRASES, SandboxActions, normalized_command
from core.actions.review import ReviewActions, wants_synthesis, wants_unverified  # noqa: F401
from tools.sandbox import PendingRun
from pathlib import Path
import re
import threading


# El IntentEngine inventa rutas cuando el mensaje no trae ninguna
# ("path/to/your/file.py", "path_to_your_file.py") y la acción intentaba
# leerlas. Una ruta solo se usa si sale del mensaje del usuario.
FILE_PARAMS = ("file_path",)
FOLDER_PARAMS = ("folder_path", "project_path")
CURRENT_FOLDER = {"", ".", "./", ".\\"}

# El mensaje habla de un archivo concreto: "este archivo", "el script", "x.py".
FILE_WORDS = re.compile(
    r"\b(archivo|fichero|file|script|m[oó]dulo)s?\b|\b[\w-]+\.[a-z][a-z0-9]{0,4}\b",
    re.IGNORECASE
)

SUMMARY_ACTIONS = ("read_file_preview", "summarize_file")
SUMMARY_WORDS = re.compile(r"\bresum\w*", re.IGNORECASE)

MISSING_FILE_MESSAGE = (
    "Necesito la ruta del archivo: escríbela en el mensaje o adjúntalo con @ruta."
)

# Lo atiende el modo interactivo (launcher): usan el micrófono o preguntan uno por uno.
CALIBRATE_ONLY_INTERACTIVE = "La calibración de la voz es del modo interactivo: abre Asia y escribe /calibrar voz."
WINDOW_ONLY_INTERACTIVE = "La ventana es del modo interactivo: abre Asia y escribe /silencio y luego /ventana."
REVIEW_ONLY_INTERACTIVE = "La revisión de la memoria es del modo interactivo: abre Asia y escribe /revisar memoria."

# Acciones que trabajan sobre un archivo y sin file_path piden la ruta.
FILE_ACTIONS = {
    "summarize_file", "explain_file", "review_file", "review_file_deep",
    "smart_refactor", "read_file", "read_file_preview", "append_file",
}

# Las que leen: un nombre suelto se busca en las subcarpetas. append_file no, para no
# escribir en un archivo de otra carpeta sin que se diga.
LOOKUP_ACTIONS = FILE_ACTIONS - {"append_file"}


def is_multiline(text: str) -> bool:
    """Dos o más líneas con texto: casi siempre código pegado sin <<.

    En código, FILE_WORDS ve nombres de archivo en "self.x" o "df.loc", y
    pedir la ruta no tiene sentido: el contenido ya está en el mensaje.
    """
    return sum(1 for line in text.splitlines() if line.strip()) >= 2


def path_in_text(value: str, text: str) -> bool:
    """True si la ruta value sale del mensaje del usuario.

    Vale la ruta tal cual, su nombre con extensión ("core/brain.py" si el
    usuario escribió "brain.py") o, si la ruta existe, su nombre sin extensión
    ("explica el archivo brain", "revisa utils" para core/utils).
    """
    def norm(s):
        return s.replace("\\", "/").lower().strip().strip("\"'")

    path, message = norm(value), norm(text)

    if not path:
        return False

    # Como palabra completa: "brain.py" no sale de "mybrain.py".
    def word(w):
        return bool(w) and re.search(rf"(?<![\w.]){re.escape(w)}(?![\w])", message)

    name = path.rstrip("/").rsplit("/", 1)[-1]

    if word(path) or ("." in name and word(name)):
        return True

    # Un nombre sin extensión ("archivo", "brain") es una palabra común: solo
    # cuenta si la ruta existe. Si no, "ruta/al/archivo" pasaría con
    # "explica este archivo".
    return Path(value).exists() and (word(name) or word(Path(name).stem))


def drop_invented_paths(text: str, params: dict):
    """Quita de params las rutas que no salen del mensaje.

    Devuelve (params, falta_archivo). Una carpeta inventada pasa a ser la
    carpeta actual; un archivo inventado se quita y falta_archivo es True.
    """
    params = dict(params)
    missing_file = False

    for key in FILE_PARAMS:
        value = params.get(key)

        if isinstance(value, str) and not path_in_text(value, text):
            del params[key]
            missing_file = True

    for key in FOLDER_PARAMS:
        value = params.get(key)

        if isinstance(value, str) and value.strip() not in CURRENT_FOLDER and not path_in_text(value, text):
            params[key] = "."

    return params, missing_file


DIRECT_TOOL_ACTIONS = [
    "open_app",
    "create_file",
    "read_file",
    "list_folder",
    "append_file",
    "search_files",
    "search_text",
    "read_file_preview",
]


# 2.x, conversación seguida: lo único que se hace con una frase oída sin que te dirigieras a Asia. Leer, buscar en
# local y abrir una app; nada que escriba, borre, ejecute, envíe o cambie ajustes.
SEGUIDA_ACTIONS = frozenset({
    "chat", "show_time", "recall", "read_file", "read_file_preview", "explain_file", "summarize_file", "list_folder",
    "search_files", "search_text", "search_project_rag", "open_app",
    "list_tasks", "list_sources", "show_glossary", "show_active_project", "show_pending_change", "ask_project_memory",
    "find_references", "find_dependencies",
})
# Las que buscan algo: con una pregunta de seguimiento («¿y eso?») el tema lo tiene la charla, no la búsqueda.
SEGUIDA_LOOKUPS = frozenset({"recall", "search_text", "search_files", "search_project_rag"})
# Verbos que piden cambiar, ejecutar o enviar algo. Sin ninguno, una frase que el clasificador tomó por un cambio es
# charla: se contesta en vez de negarse (en los dos casos no se hace nada).
PIDE_CAMBIO = re.compile(
    r"\b(?:(?:guard|anot|apunt|borr|elimin|olvid|recuerd|acuerd|cre|gener|escrib|agreg|anad|cierr|marc|cambi|ejecut|"
    r"corr|aplic|cancel|confirm|refactoriz|mejor|index|actualiz|envi|mand|instal|descarg|muev|renombr|modific|quit|"
    r"activ|desactiv|program|public|sustitu|reemplaz|arregl|corrig)(?:a|e|ar|er|ir)(?:me|te|nos|le|se)?(?:lo|la|los|las)?"
    r"|(?:pon|haz)(?:me|le)?(?:lo|la|los|las)?)\b")
SOLO_LLAMANDO = "En la conversación seguida no hago cambios: di «Oye Asia» o pulsa Enter y repítelo."

# Frases exactas (en minúsculas, sin puntuación final) que no necesitan al
# IntentEngine: son comandos fijos y una mala clasificación aplicaría o
# descartaría un cambio por error. "confirmar ejecución" y "cancelar
# ejecución" están en core/actions/sandbox.py; "salir" lo atiende el launcher.
SHORTCUT_ACTIONS = {
    **dict.fromkeys(
        ["confirmar cambio", "confirmar el cambio", "confirma el cambio",
         "aplicar cambio", "aplicar el cambio", "aplica el cambio"],
        "apply_change"
    ),
    **dict.fromkeys(
        ["cancelar cambio", "cancelar el cambio", "cancela el cambio"],
        "cancel_change"
    ),
    **dict.fromkeys(
        ["muestra el cambio pendiente", "mostrar el cambio pendiente", "mostrar cambio pendiente",
         "ver el cambio pendiente", "ver cambio pendiente", "cambio pendiente"],
        "show_pending_change"
    ),
}


OPEN_IT = {"abrelo", "si abrelo", "abre", "si abre", "si por favor abrelo"}
DONT_OPEN = {"n", "no", "no gracias", "nada", "cancela", "cancelar", "dejalo"}


def app_confirmation(text, pending, app_tool):
    """Respuesta a "¿Abro X? s/N": abre con un sí (escrito o dicho), lo deja con un no;
    None si el mensaje es otra cosa (y entonces la pregunta se olvida)."""
    words = " ".join(re.findall(r"\w+", command_text(text or "")))

    if is_affirmative(text) or words in OPEN_IT:
        puente.resuelto("open_app", pending[0], True)
        return app_tool.open_pending(pending)

    if words in DONT_OPEN:
        puente.resuelto("open_app", pending[0], False)
        return f"Vale, no abro {pending[0]}."

    puente.resuelto("open_app", pending[0], False, via=None)
    return None


class Brain(MemoryActions, ExploreActions, ReviewActions, CodeActions, SandboxActions, ModelActions, ConfidentialActions,
            TimingActions, VoiceActions, TaskActions, LibraryActions, AffectActions, HideActions,
            Comandos2Actions):
    # Acción del IntentEngine -> método que la atiende (ver core/actions).
    HANDLERS = {
        **MemoryActions.HANDLERS,
        **ExploreActions.HANDLERS,
        **ReviewActions.HANDLERS,
        **CodeActions.HANDLERS,
        **SandboxActions.HANDLERS,
        **TaskActions.HANDLERS,
        **LibraryActions.HANDLERS,
    }

    def __init__(self):
        self.memory = MemoryManager()
        self.intent_engine = IntentEngine()
        self.provider_router = ProviderRouter()
        self.tool_registry = ToolRegistry(self.provider_router)
        self.project_memory = ProjectMemory()
        self.settings = SettingsManager()
        # El launcher le pasa lo que se va escribiendo (core/early_load.py).
        self.early_load = EarlyLoad(self.settings, self.intent_engine.preload)
        # El de la sesión anterior: durante esta, el archivo se va reescribiendo con la actual.
        self.previous_session = load_summary()
        self.last_debug_report = None
        self.pending_run = PendingRun()
        # El dato que espera un sí para borrarse ("¿Borro «color»? s/N"), o None.
        self.pending_forget = None
        # True si "confirmar cambio" no escribió porque el archivo cambió y espera un sí para volver a proponer.
        self.pending_repropose = None
        # Z4: la pregunta "¿Minimizo…?" o "¿Restauro?" sin responder, y la última lista numerada de /ocultar.
        self.pending_hide = None
        self.hide_listing = None
        # B2: el motor de la sesión (solo con el flag asia_2_0, al primer uso), su pregunta sin responder y si
        # hay alguien que pueda contestarla (el modo interactivo).
        self.permisos = None
        self.pending_permiso = None
        self.permisos_interactivos = False
        # Qué hizo el último mensaje (resumen de la sesión): una acción, "chat" o
        # None si fue un comando de sesión.
        self.last_action = None

    def offer_wikipedia(self, text):
        """No lo sé; ¿lo busco en Wikipedia? El "sí" del mensaje siguiente lo busca."""
        from core.rag.library import ENCYCLOPEDIA, Library

        source = next((s for s in Library().all() if s.kind == ENCYCLOPEDIA and s.name.lower() == "wikipedia"), None)
        self.last_action = "chat"
        self.offered_search = text.strip().rstrip("?¿ ").lstrip("¿") if source else None
        # La procedencia de la pregunta, no la del «sí»: con ella se decide si puede salir a la web.
        self.offered_sources = tuple(current_fragments())
        return offer_text(source)

    def limit(self, name):
        """Límite de contexto configurado en context_limits (settings)."""
        return self.settings.get("context_limits")[name]

    def preload_in_background(self):
        """Calienta el modelo del IntentEngine (carga y prompt) en un hilo, sin bloquear la entrada."""
        preload = getattr(self.intent_engine, "warm", None) or getattr(self.intent_engine, "preload", None)

        if preload is None:
            return None

        thread = threading.Thread(target=preload, name="asia-preload", daemon=True)
        thread.start()
        return thread

    def app_names(self):
        """Nombres de apps conocidas: con uno en el mensaje decide el IntentEngine."""
        try:
            return list(AppTool().known_apps())
        except Exception:
            return []

    def active_project(self):
        return self.settings.get("active_project").lower().strip()

    def process(self, text):
        """Ejecuta la acción detectada en el texto.

        Devuelve None si el mensaje es conversación normal (acción "chat" o
        no reconocida); en ese caso quien llama debe usar provider_router.chat.

        Lo que lean las acciones queda anotado con su procedencia
        (core/provenance.py); si el launcher ya abrió el registro, se suma.
        """
        # Si el 7B de "a fondo" aún se está cambiando por qwen3, se espera lo que falte.
        with timing.stage("restore_wait"):
            self.wait_for_restore()

        with request_sources(Fragment(USUARIO, text)):
            answer = self.process_labeled(text)

            # El resultado de una acción queda en el historial de la charla: tras
            # /buscar, "¿y eso para qué sirve?" no sabía de qué se hablaba.
            remember = getattr(getattr(self, "provider_router", None), "remember_action", None)

            if remember and isinstance(answer, str) and answer.strip() and self.last_action not in (None, "chat"):
                remember(text, answer, current_fragments())

            return answer

    # ------------------------------------------------------------ B2: permisos de 2.0 (core/permissions/sesion.py)

    def sesion_permisos(self):
        """La sesión de permisos. Solo se usa con el flag asia_2_0."""
        from core.permissions.sesion import SesionPermisos

        if getattr(self, "permisos", None) is None:
            self.permisos = SesionPermisos(self.settings, getattr(self, "permisos_interactivos", False))

        return self.permisos

    def correr_con_permisos(self, nombre, fn) -> str:
        """Corre fn(ask) -> str. Si pregunta, la respuesta de este turno es la pregunta y el mensaje
        siguiente la contesta."""
        self.olvidar_permiso()
        return self.turno_de_permisos(self.sesion_permisos().correr(fn, nombre))

    def turno_de_permisos(self, turno) -> str:
        self.pending_permiso = turno.pendiente
        # Ni la pregunta ni el resultado entran en el historial: pueden traer contenido de archivos o de
        # herramientas.
        self.last_action = None
        return turno.texto

    def olvidar_permiso(self):
        """La pregunta de esta conversación se olvida como un no (queda anotada)."""
        pending, self.pending_permiso = getattr(self, "pending_permiso", None), None

        if pending is not None:
            self.sesion_permisos().olvidar(pending)

    def deshacer_ultima(self) -> str:
        """"deshaz eso": /deshacer 1 con el motor de la sesión, que puede preguntar."""
        from core.comandos2 import Comandos2

        sesion = self.sesion_permisos()

        try:
            engine = sesion.motor()
        except (ValueError, KeyError, TypeError) as error:
            return puente.CONFIG_ROTA.format(error=type(error).__name__)

        return self.correr_con_permisos("deshacer", lambda ask: Comandos2(
            engine, journal=puente.diario(), settings=self.settings, ask=ask).handle("/deshacer 1"))

    def remember_said(self, text):
        """Guarda lo que acabas de decir, para «repite lo que dije»; devuelve lo anterior. Un bloque pegado sin
        instrucción no lo dijiste tú: se olvida lo anterior y no queda nada que repetir."""
        previous = getattr(self, "last_user_text", None)

        if not asks_what_i_said(text):
            pasted = any(f.label != USUARIO and f.text == text for f in current_fragments())
            self.last_user_text = None if pasted else text

        return previous

    def solo_llamando(self, action):
        """La negativa si la frase se oyó en la conversación seguida y la acción no es de las que ahí se hacen."""
        if puente.via_actual() != puente.SEGUIDA or action in SEGUIDA_ACTIONS:
            return None

        return SOLO_LLAMANDO if action in self.HANDLERS or action in DIRECT_TOOL_ACTIONS else None

    @staticmethod
    def cambio_fijo_en_seguida(text):
        """Frases fijas que cambian algo y se atienden sin IntentEngine («confirmar cambio», confirmar o cancelar la ejecución,
        cualquier «/» y «cifra…»/«descifra…»): oídas en la conversación seguida no se hacen."""
        if str(text or "").lstrip().startswith("/") or reminder_command(text):
            return True

        command = normalized_command(text)
        accion = SHORTCUT_ACTIONS.get(command)

        if (accion and accion not in SEGUIDA_ACTIONS) or command in RUN_CONFIRM_PHRASES or command in RUN_CANCEL_PHRASES:
            return True

        from core.x2 import cifrado_cmd

        return cifrado_cmd.entender(text) is not None

    def process_labeled(self, text):
        self.last_action = None

        if puente.via_actual() == puente.SEGUIDA and (
                confidential_command(text) or (model_command(text) or ("show",))[0] != "show"
                or puente.pide_deshacer(text, self.settings)
                or self.cambio_fijo_en_seguida(text)):
            diagnostico.anotar("V05", "seguida_no_cambia", settings=getattr(self, "settings", None), motivo="orden fija")
            return SOLO_LLAMANDO
        previous = self.remember_said(text)
        # "¿Lo busco en internet?" (core/pregunta_general.py): vale solo para este mensaje.
        pending_web, self.pending_web = getattr(self, "pending_web", None), None
        # La pregunta del motor de 2.0 fue lo último que se preguntó: vale solo para este mensaje.
        pending_permiso, self.pending_permiso = getattr(self, "pending_permiso", None), None

        if pending_permiso:
            turno = self.sesion_permisos().contestar(pending_permiso, text, puente.via_actual())

            if turno is not None:
                return self.turno_de_permisos(turno)

        # "¿Minimizo N ventanas de tu lista?" (core/actions/hide.py): vale solo para este mensaje.
        pending_hide, self.pending_hide = getattr(self, "pending_hide", None), None

        if pending_hide:
            answer = self.hide_confirmation(text, pending_hide)

            if answer:
                return answer

        # "¿Abro Outlook? s/N" (tools/app_tool.py): vale solo para este mensaje.
        app_tool = getattr(getattr(self, "tool_registry", None), "app_tool", None)
        pending_app = app_tool.take_pending() if hasattr(app_tool, "take_pending") else None

        if pending_app:
            answer = app_confirmation(text, pending_app, app_tool)

            if answer:
                self.last_action = "open_app"
                return answer

        # "¿Borro «color»? s/N" (core/actions/memory.py): vale solo para este mensaje; sin un sí, el dato se queda.
        pending_forget, self.pending_forget = getattr(self, "pending_forget", None), None

        if pending_forget:
            answer = self.forget_confirmation(text, pending_forget)

            if answer:
                self.last_action = "forget"
                return answer

        # "El archivo cambió desde la propuesta… ¿Vuelvo a proponer? s/N" (core/actions/code.py): vale solo para este mensaje.
        pending_repropose, self.pending_repropose = getattr(self, "pending_repropose", None), None

        if pending_repropose:
            answer = self.repropose_confirmation(text)

            if answer:
                self.last_action = "apply_change"
                return answer

        # "Hay varios timing.py… ¿Cuál?" (core/file_lookup.py): vale solo para este mensaje.
        pending_file, self.pending_file = getattr(self, "pending_file", None), None

        if pending_file:
            action, params, asked, matches = pending_file
            path = file_lookup.chosen(text, matches)

            if path is False:
                return "Vale, lo dejo."

            if path:
                self.last_action = action
                return self.run_file_action(action, asked, {**params, "file_path": path})

        # Si mientras se escribía empezó a cargarse el modelo de código, la
        # intención de este mensaje va con él (core/early_load.py).
        early = getattr(self, "early_load", None)
        preloaded = early.take() if early else None

        # «repite lo que dije»: el mensaje anterior, sin modelo. El propio pedido no cuenta como lo dicho.
        if asks_what_i_said(text):
            self.offered_search = None
            return previous or NOTHING_SAID

        if (greeting := greeting_reply(text)) is not None:
            self.offered_search = None
            return greeting

        # «Repite tal cual: X»: X y nada más, sin modelo (core/eco.py). Fuera del historial.
        literal = literal_text(text)

        if literal is not None:
            self.offered_search = None      # «¿Lo busco en Wikipedia?» valía solo para el mensaje siguiente
            return literal

        # "recuérdame en 20 minutos que X": es /programar (core/fixed_intents.py), no un dato para la memoria.
        reminder = reminder_command(text)

        if reminder and self.command_2_0(reminder):
            text = reminder

        # Los "/" de 2.0 (core/actions/comandos_2_0.py): solo con el flag asia_2_0.
        if self.command_2_0(text):
            self.offered_search = None      # "¿Lo busco en Wikipedia?" valía solo para este mensaje
            return self.handle_command_2_0(text)

        # Comandos "/" (core/commands.py): se traducen a su frase, que se
        # atiende abajo como siempre.
        # 2.x (asia_2_x): "/ayuda <comando>" y "¿Quisiste decir…?" (core/ayuda_2x.py).
        mejoras = flag_2x.activo(getattr(self, "settings", None))
        dos = puente.activo(getattr(self, "settings", None))

        if mejoras and (ayuda := ayuda_2x.ayuda(text, dos)) is not None:
            return ayuda

        if mejoras:
            from core.x2 import cableado

            # Charla abierta con un bot (/bots hablar): el mensaje siguiente es para él.
            if (respuesta := cableado.charla_bot(self, text)) is not None:
                self.offered_search = None
                return respuesta

            if (respuesta := cableado.comando(self, text)) is not None:
                self.offered_search = None
                return respuesta

            # Con /codigo abierto, lo que escribes es un pedido de código (core/x2/modo_codigo.py).
            if (respuesta := cableado.codigo(self, text)) is not None:
                self.offered_search = None
                return respuesta

            # «Crea un Excel con 3 frutas…»: un archivo nuevo, con tu permiso de escritura (core/x2/documentos.py).
            if (respuesta := cableado.documento(self, text)) is not None:
                self.offered_search = None
                return respuesta

        slash = resolve_command(text)

        if slash:
            if slash.unknown:
                return ayuda_2x.desconocido(slash.unknown, dos) if mejoras else unknown_command(slash.unknown)

            if slash.command.special == "opciones":
                return options_text(two=puente.activo(getattr(self, "settings", None))) + (ayuda_2x.opciones_2x() if mejoras else "")

            if slash.command.special == "calibrar":
                return CALIBRATE_ONLY_INTERACTIVE

            if slash.command.special in ("ventana", "sin_ventana"):
                return WINDOW_ONLY_INTERACTIVE

            # Z4: sin last_action, la lista de apps no entra en el historial ni en el resumen de la sesión.
            if slash.command.special == "ocultar":
                return self.handle_hide(slash.arg)

            if slash.command.special in ("mostrar", "sin_ocultar"):
                return self.show_windows()

            if slash.command.special in ("revisar_memoria", "revisar_memoria_a_fondo"):
                return REVIEW_ONLY_INTERACTIVE

            if slash.command.action:
                action, param = slash.command.action
                return self.llamar_manejador(action, text, {param: slash.arg})

            text = slash.phrase or text

        if is_launcher_command(text, "calibrar"):
            return CALIBRATE_ONLY_INTERACTIVE

        if is_launcher_command(text, "revisar_memoria") or is_launcher_command(text, "revisar_memoria_a_fondo"):
            return REVIEW_ONLY_INTERACTIVE

        if is_launcher_command(text, "carpeta"):
            return f"Carpeta desde donde llamaste a Asia: {Session.get_user_cwd()}"

        command = normalized_command(text)

        # "¿Lo busco en Wikipedia?" y la respuesta es "sí" (core/recent_facts.py).
        offered, self.offered_search = getattr(self, "offered_search", None), None

        if offered:
            wanted = is_affirmative(text)
            # Con el flag asia_2_0, una regla prohibido (o el modo local, si tocara la red) lo para.
            vetoed = puente.vetado("wikipedia", settings=getattr(self, "settings", None)) if wanted else None

            if vetoed:
                return vetoed

            puente.resuelto("wikipedia", permitido=wanted, via=puente.ACTUAL if wanted else None)

        if offered and is_affirmative(text):
            for fragment in getattr(self, "offered_sources", ()):
                record(fragment)

            return self.handle_search_project_rag(text, {"question": f"{offered} en wikipedia"})

        if pending_web and is_affirmative(text):
            return pregunta_general.search(self, pending_web)

        # Comandos fijos: texto exacto, sin pasar por el IntentEngine.
        shortcut = SHORTCUT_ACTIONS.get(command)

        if shortcut:
            return self.llamar_manejador(shortcut, text, {})

        if command in RUN_CONFIRM_PHRASES:
            return self.confirm_run()

        if command in RUN_CANCEL_PHRASES:
            return self.cancel_run()

        # Ver o cambiar el modelo (core/actions/models.py): texto fijo, sin LLM.
        model_cmd = model_command(text)

        if model_cmd:
            return self.handle_model_command(*model_cmd)

        # Frases fijas de 2.0 ("qué has hecho hoy", "deshaz eso"; core/permissions/puente.py): solo con el flag asia_2_0.
        if puente.pide_deshacer(text, getattr(self, "settings", None)):
            return self.deshacer_ultima()

        fixed_2_0 = puente.frase(text, getattr(self, "settings", None))

        if fixed_2_0 is not None:
            return fixed_2_0

        # Modo confidencial (core/actions/confidential.py): texto fijo, sin LLM.
        confidential_cmd = confidential_command(text)

        if confidential_cmd:
            return self.handle_confidential_command(confidential_cmd)

        voice_cmd = voice_command(text)

        if voice_cmd:
            return self.handle_voice_command(voice_cmd)

        # Núcleo afectivo (core/actions/affect.py): /estado, /afecto y la corrección del usuario.
        affect_cmd = affect_command(text, getattr(self, "settings", None))

        if affect_cmd:
            return self.handle_affect_command(affect_cmd, text)

        timing_cmd = timing_command(text)

        if timing_cmd:
            return self.handle_timing_command(timing_cmd)

        # Charla clara (saludo, gracias, "qué es X"): directo al chat, sin
        # los ~20 s del IntentEngine (core/fast_chat.py).
        # Un hecho concreto posterior a lo que sabe el modelo: no se contesta de memoria.
        settings = getattr(self, "settings", None)
        known_until = (settings.get("knowledge_until_year") if settings else None) or DEFAULT_KNOWN_UNTIL

        # La hora y la fecha locales, sin modelo (core/clock.py): antes que la charla clara, que contestaba
        # "no tengo acceso a la hora".
        if clock_question(text):
            self.last_action = "show_time"
            return self.handle_show_time(text, {})

        # «cuántos días faltan para el 3 de mayo»: la resta con la fecha local, sin modelo (core/clock.py).
        if remaining := days_until(text):
            self.last_action = "show_time"
            return remaining

        # "busca en la biblioteca X" (core/fixed_intents.py): antes que la charla clara, que se
        # quedaba con "busca en wikipedia qué es…".
        library = library_search(text)

        if library:
            params = {**library["params"], "enciclopedia": True} if says_library(text) else library["params"]
            return self.handle_search_project_rag(text, params)

        if asks_recent_fact(text, known_until):
            return self.offer_wikipedia(text)

        # "¿Qué hicimos en la sesión anterior?": el resumen de sesión (fase R), no
        # el del proyecto, que iba por ask_project_memory y podía ser de hace meses.
        if asks_whole_memory(text) and hasattr(getattr(self, "memory", None), "load"):
            self.last_action = "recall"
            return whole_memory_text(self.memory.load())

        if asks_previous_session(text):
            self.last_action = "chat"
            return previous_session_text(getattr(self, "previous_session", None) or load_summary())

        # «quién es X»: Wikipedia, la copia local primero (core/quien_es.py). Si no es por alguien, la charla.
        if (reply := quien_es.answer(self, text)) is not None:
            return reply

        if is_clear_chat(text, self.app_names()):
            self.last_action = "chat"
            return None

        # Órdenes inequívocas ("abre X", "muestra el proyecto activo"): sin
        # IntentEngine (core/fixed_intents.py).
        intent = fixed_intent(text)

        if intent is None:
            with timing.intent_stage():
                intent = self.intent_engine.detect(text, model=preloaded) if preloaded else self.intent_engine.detect(text)

        action = intent.get("action")
        params = intent.get("params")

        # qwen3 mandaba "¿cuál es tu color favorito?" a recall (y contestaba
        # "color_favorito: amarillo") y "¿qué sabes de mí?" a recall del nombre.
        if action == "recall" and not is_recall(text):
            action = "chat"

        # Conversación seguida: «no hago cambios» solo si la frase pide uno.
        if puente.via_actual() == puente.SEGUIDA and action != "chat" \
                and not PIDE_CAMBIO.search(without_accents(str(text).lower())) \
                and (action not in SEGUIDA_ACTIONS or action in SEGUIDA_LOOKUPS and pregunta_general.is_follow_up(text)):
            diagnostico.anotar("V05", "intencion", settings=self.settings, via=puente.via_actual(), accion=action, queda="chat")
            self.last_action = "chat"
            return None

        self.last_action = action if action in self.HANDLERS or action in DIRECT_TOOL_ACTIONS else "chat"

        if puente.via_actual() in ("voz", puente.SEGUIDA):
            diagnostico.anotar("V05", "intencion", settings=self.settings, via=puente.via_actual(), accion=action,
                               queda=self.last_action)

        if not isinstance(params, dict):
            params = {}

        params, missing_file = drop_invented_paths(text, params)

        # Una pregunta del mundo no se busca en la biblioteca del proyecto (core/pregunta_general.py).
        if action == "search_project_rag" and not pregunta_general.about_project(
                text, Library().all(), self.active_project()):
            # Una pregunta de seguimiento ("¿y cuánto se tarda en aprenderlo?") la contesta la charla, que tiene el tema.
            if pregunta_general.is_follow_up(text):
                self.last_action = "chat"
                return None

            return pregunta_general.offer(self, text)

        # Sin archivo, run_sandbox prueba el cambio pendiente.
        if action == "run_sandbox":
            return self.solo_llamando(action) or self.read_refused(action, params) \
                or self.llamar_manejador(action, text, params)

        # Varias líneas sin ruta válida: es texto pegado para el chat, no un
        # archivo que falte.
        if is_multiline(text) and (missing_file or action in FILE_ACTIONS and not params.get("file_path")):
            return None

        # Ruta inventada: si el mensaje (corto) habla de un archivo se pide la
        # ruta; si no ("explica qué es una closure"), es conversación normal.
        if missing_file:
            # "muéstrame un resumen" (sin decir de qué): pide el archivo en vez de dejar que la charla invente uno.
            pide_resumen = action in SUMMARY_ACTIONS and SUMMARY_WORDS.search(text)
            return MISSING_FILE_MESSAGE if FILE_WORDS.search(text) or pide_resumen else None

        # "explica timing.py" sin estar en la carpeta abierta: se busca (core/file_lookup.py).
        name = params.get("file_path")
        bare = file_lookup.is_bare_name(name)

        # Sin extensión ("explica ROADMAP"): se prueba con .md, .txt y .py.
        if action in LOOKUP_ACTIONS and (bare or file_lookup.is_stem(name)) and not (Session.get_user_cwd() / name).exists():
            find = file_lookup.find_named if bare else file_lookup.find_with_extensions
            matches = find(Session.get_user_cwd(), name)

            # Whisper oyó "con texto" por "contexto": sin coincidencia exacta, se compara con los
            # nombres reales (lo extraído y lo dicho después de "el archivo").
            if not matches:
                matches = file_lookup.find_similar(Session.get_user_cwd(), [name, file_lookup.spoken_name(text)])

            if len(matches) == 1:
                params = {**params, "file_path": matches[0]}
            elif matches:
                self.pending_file = (action, params, text, matches)
                return file_lookup.which_question(name, matches)

        return self.run_file_action(action, text, params)

    def read_refused(self, action, params):
        """"lee/muestra/abre config/settings.json": se niega antes de leerlo o de pasarlo a un modelo. Crear y
        anexar tienen su propia negativa (la de escritura)."""
        if action in ("create_file", "append_file"):
            return None

        for key in ("file_path", "app_name"):
            value = params.get(key)

            if not isinstance(value, str) or not value.strip():
                continue

            path = Path(value.strip().strip("\"'"))
            # Las tools resuelven desde la carpeta del proceso; la búsqueda por nombre, desde la del usuario.
            candidates = [path] if path.is_absolute() else [Session.get_user_cwd() / path, Path.cwd() / path]

            for candidate in candidates:
                refused = puente.protegido_lectura(candidate, settings=getattr(self, "settings", None))

                if refused:
                    return refused

        return None

    def llamar_manejador(self, action, text, params):
        """El único sitio que corre un manejador de HANDLERS. Con asia_2_x, antes elige el nivel por el tipo de tarea
        (core/x2/tareas.py; ver cableado.por_niveles). Sin él, es la llamada de siempre."""
        ejecutar = lambda: getattr(self, self.HANDLERS[action])(text, params)

        if not flag_2x.activo(getattr(self, "settings", None)):
            return ejecutar()

        from core.x2 import cableado

        return cableado.por_niveles(self, action, text, params, ejecutar)

    def run_file_action(self, action, text, params):
        """La acción del IntentEngine con sus parámetros: su handler o la tool directa; None es charla."""
        refused = self.solo_llamando(action) or self.read_refused(action, params)

        if refused:
            return refused

        # 2.x: un archivo nuevo que el modelo decide crear (sea cual sea la redacción del pedido) se pregunta antes.
        if action == "create_file" and flag_2x.activo(getattr(self, "settings", None)):
            from core.x2 import cableado

            if (respuesta := cableado.crear_preguntando(self, params)) is not None:
                return respuesta

        handler = self.HANDLERS.get(action)

        if handler:
            return self.llamar_manejador(action, text, params)

        # Acciones que van directo a una tool con los parámetros del IntentEngine.
        if action in DIRECT_TOOL_ACTIONS:
            return self.tool_registry.execute(action, **params)

        # "chat" o acción no reconocida: conversación normal. El launcher la
        # envía a provider_router.chat (con memoria, historial y streaming).
        return None