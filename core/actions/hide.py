"""Z4: "/ocultar" y "/mostrar", la pregunta de minimizar y su enganche con el modo silencioso.

La lógica de ventanas está en core/hide_windows.py. Aquí se pregunta y se
decide: minimizar es de nivel Ejecutar y solo pasa tras un "sí" (o una regla
libre que escribas en config/permisos.json). Con el flag asia_2_0 pregunta el
motor de permisos; con él apagado, el puente de 1.0.

La pregunta pendiente (pending_hide) y la última lista numerada (hide_listing)
son de cada conversación (core/window_session.py): un "sí" en la terminal no
contesta una pregunta de la ventanita. Lo minimizado y la vigilancia son de la
sesión (HideSession).

Nada de esto queda en el historial del chat ni en el resumen de la sesión: qué
apps tienes abiertas no es para el modelo.
"""
import threading
from dataclasses import dataclass

from core import hide_windows as hw
from core.actions.models import command_text
from core.actions.voice import SILENT_SETTING
from core.confirm import confirmation
from core.permissions import puente
from core.permissions.answers import parse_answer
from core.permissions.rules import LIBRE, PREGUNTAR, Request

ACTION = "hide_windows"
CONFIG_KEY = "ocultar_ventanas"
DEFAULT_INTERVAL = 2.0
EMPTY_WORDS = {"nada", "ninguna", "ninguno", "vaciar", "borrar"}

CHOOSE_HELP = (
    'Elige con "/ocultar 1 3" o "/ocultar whatsapp chrome" (reemplaza tu lista; "/ocultar nada" la vacía). '
    'Para solo las ventanas cuyo título contenga un texto: /ocultar chrome:"mi perfil".'
)
HIDDEN_IN_TERMINAL = (
    "No muestro las apps abiertas aquí: esta terminal se ve al compartir pantalla. Elige con /ventana abierta "
    "o fuera del modo silencioso."
)
NOTHING_TO_SHOW = "No tengo ventanas minimizadas que restaurar."
LEFT_ALONE = "Vale, no minimizo nada."
# La misma que hace el motor cuando todavía no hay ninguna a la vista.
NEW_ONLY_QUESTION = "¿Minimizo las ventanas nuevas de tu lista?"
STALE = ('Esa pregunta era de antes (cambió la lista, se restauró o saliste del silencio): no minimizo nada. '
         '"/silencio" vuelve a preguntar.')
KEPT_MINIMIZED = 'Vale, las dejo minimizadas. "/mostrar" las restaura cuando quieras.'
DO_NOT_DISTURB = 'Z4 no tapa las notificaciones: activa "No molestar" en Windows.'


@dataclass
class PendingHide:
    kind: str                 # "minimize" o "restore" (al arrancar)
    generation: int = 0       # si desde la pregunta cambió la lista, se restauró o se salió del silencio, no vale
    entries: tuple = ()       # lo que nombraba la pregunta: el "sí" no minimiza nada más
    target: str = ""          # lo que ve el motor y la bitácora: "4 ventanas de tu lista"
    engine: object = None     # con asia_2_0, el motor que preguntó: la respuesta va a ese mismo


class HideSession:
    """Lo que es de la sesión y no de una conversación: la vigilancia de ventanas nuevas."""

    def __init__(self, api_factory=None):
        self.api_factory = api_factory
        self._api = None
        self.watch = None
        self.entries = []
        self.generation = 0       # sube cada vez que se retira el permiso
        self.notice = None        # aviso de la vigilancia, para mostrarlo en el turno siguiente
        self.lock = threading.RLock()

    @property
    def api(self):
        if self._api is None:
            self._api = (self.api_factory or hw.default_api)()

        return self._api

    def revoke(self):
        """Se acaba el permiso: ni vigilancia ni preguntas anteriores, sean de la conversación que sean."""
        with self.lock:
            self.watch, self.entries = None, []
            self.generation += 1


def count_text(number: int) -> str:
    return f"{number} {'ventana' if number == 1 else 'ventanas'}"


def listed_names(api, windows) -> str:
    return ", ".join(g.name for g in hw.group_apps(api, windows))


class HideActions:
    def hiding(self) -> HideSession:
        session = getattr(self, "hide_session", None)

        if session is None:
            session = self.hide_session = HideSession()

        return session

    def hide_config(self) -> dict:
        return self.settings.get(CONFIG_KEY) or {}

    def list_windows(self):
        return hw.list_windows(self.hiding().api, self.hide_config().get("excluir") or ())

    def silent_in_terminal(self) -> bool:
        """En silencio y fuera de la ventanita: lo que se escriba aquí puede estar viéndose."""
        return bool(self.settings.get(SILENT_SETTING)) and not getattr(self, "in_window", False)

    # ------------------------------------------------------------ /ocultar

    def handle_hide(self, argument: str) -> str:
        reason = hw.unsupported_reason()

        if reason:
            return reason

        try:
            argument = (argument or "").strip()

            if not argument:
                return self.show_apps()

            if command_text(argument) in EMPTY_WORDS:
                return self.empty_list()

            return self.choose_apps(argument)
        except (hw.HideError, OSError) as error:
            return str(error)

    def show_apps(self) -> str:
        saved = hw.load_list()

        if self.silent_in_terminal():
            names = ", ".join(self.saved_name(e) for e in saved)
            return (f"En tu lista: {names}." if names else "Tu lista está vacía.") + f" {HIDDEN_IN_TERMINAL}"

        windows, protected = self.list_windows()
        groups = hw.group_apps(self.hiding().api, windows)
        self.hide_listing = groups
        mine = {e.app: e for e in saved}
        lines = ["Apps con ventanas:" if groups else "No veo apps con ventanas que pueda ofrecer."]

        for number, group in enumerate(groups, 1):
            count = f" ({group.count})" if group.count > 1 else ""
            entry = mine.get(group.app)
            mark = "" if entry is None else " · en tu lista" + (" (con filtro de título)" if entry.title else "")
            lines.append(f"  {number} {group.name}{count}{mark}")

        open_apps = {g.app for g in groups}
        closed = [self.saved_name(e) for e in saved if e.app not in open_apps]

        if closed:
            lines.append(f"En tu lista y sin ventanas ahora: {', '.join(closed)}.")

        if protected:
            lines.append(f"Además, {count_text(protected)} (protegida): no sé de qué app es y no la ofrezco.")

        lines.append(CHOOSE_HELP)
        return "\n".join(lines)

    @staticmethod
    def saved_name(entry) -> str:
        return hw.name_from_key(entry.app) + (" (con filtro de título)" if entry.title else "")

    def empty_list(self) -> str:
        self.expire_hide_question()
        self.hiding().revoke()
        hw.save_list([])
        rest = ' Lo que ya minimicé sigue así: "/mostrar" lo restaura.' if hw.load_state() else ""
        return f"Tu lista quedó vacía.{rest}"

    def choose_apps(self, argument: str) -> str:
        saved = hw.load_list()
        windows, _ = self.list_windows()
        groups = hw.group_apps(self.hiding().api, windows)
        # Una app de tu lista que ahora está cerrada también se puede volver a elegir.
        open_apps = {g.app for g in groups}
        groups += [hw.AppGroup(e.app, hw.name_from_key(e.app), 0) for e in saved if e.app not in open_apps]
        # En la terminal en silencio, una parte del nombre o un número enseñaría una app que no escribiste.
        hidden = self.silent_in_terminal()
        listing = () if hidden else getattr(self, "hide_listing", None) or ()
        chosen, problems = hw.choose(argument, groups, listing, exact_only=hidden)

        if problems or not chosen:
            return self.choose_problem(problems)

        entries = [hw.Entry(group.app, title) for group, title in chosen]
        hw.save_list(entries)
        # El "sí" valía para la lista de antes: con otra, se pregunta otra vez.
        self.hiding().revoke()
        names = ", ".join(group.name + (" (con filtro de título)" if title else "") for group, title in chosen)
        saved_line = f"Guardé tu lista: {names}."

        if not self.settings.get(SILENT_SETTING):
            return f"{saved_line} Te preguntaré si las minimizo al entrar en /silencio."

        question = self.ask_to_hide()
        return f"{saved_line}\n{question}" if question else saved_line

    def choose_problem(self, problems) -> str:
        lines = []

        for kind, word, found in problems:
            if kind != "varias" and self.silent_in_terminal():
                lines.append(f"Aquí, en silencio, solo vale el nombre completo (no «{word}»); o elige con /ventana "
                             "abierta.")
            elif kind == "numero":
                lines.append(f'No hay una app {word} en la última lista: escribe "/ocultar" para verla.')
            elif kind == "ninguna":
                lines.append(f"No encuentro una app abierta que se llame «{word}».")
            elif self.silent_in_terminal():
                lines.append(f"«{word}» coincide con varias apps: elige con /ventana abierta o fuera del silencio.")
            else:
                lines.append(f"«{word}» coincide con varias: {', '.join(g.name for g in found)}. Sé más preciso.")

        lines = lines or ['No entendí qué apps. Escribe "/ocultar" para ver la lista.']
        return "\n".join([*lines, "No cambié tu lista."])

    # ------------------------------------------------------------ la pregunta

    def ask_to_hide(self) -> str:
        """Al entrar en silencio (o al cambiar la lista en silencio): la pregunta, lo que haya que
        decir en su lugar, o "" si no tienes lista."""
        self.expire_hide_question()

        try:
            entries = hw.load_list()

            if not entries:
                return ""

            if hw.unsupported_reason():
                return hw.UNSUPPORTED

            session = self.hiding()
            windows, _ = self.list_windows()
            visible = [w for w in hw.targets(session.api, windows, entries) if not w.minimized]

            # Sin ventanas a la vista se pregunta igual: el "sí" vale para vigilar las que abras.
            if not visible and not self.hide_config().get("vigilar_nuevas", True):
                return ("No hay ventanas de tu lista a la vista y la vigilancia de nuevas está apagada: no hay nada "
                        f"que preguntar. {DO_NOT_DISTURB}")

            return self.hide_question(session, entries, visible)
        except (hw.HideError, OSError) as error:
            return f"No puedo ocultar ventanas: {error}"

    def hide_question(self, session, entries, visible) -> str:
        number = len(visible)
        target = f"{count_text(number)} de tu lista"
        engine, question = None, f"¿Minimizo {target}?"

        if puente.activo(self.settings):
            try:
                engine = puente.motor(self.settings)
            except (ValueError, KeyError, TypeError) as error:
                return puente.CONFIG_ROTA.format(error=type(error).__name__)

            # B1.3: una regla prohibido para "minimizar" también lo para; check ya ve las de hide_windows.
            try:
                vetoed = engine.veto(Request("asia", ACTION, target))
                decision = None if vetoed else engine.check(Request("asia", ACTION, target))
            except Exception as error:                        # falla cerrado
                return puente.ERROR.format(error=type(error).__name__)

            if vetoed:
                return f"No minimizo nada: {vetoed.motivo}."

            if decision.efecto == LIBRE:                      # una regla tuya en config/permisos.json
                return self.hide_now(entries)

            if decision.efecto != PREGUNTAR:
                return f"No minimizo nada: {decision.motivo}."

            question = decision.pregunta
        else:
            forbidden = puente.antes(ACTION, target, settings=self.settings)

            if forbidden:
                return forbidden

        vigilant = self.hide_config().get("vigilar_nuevas", True)
        open_apps = {w.app for w in visible}
        asked = tuple(e for e in entries if vigilant or e.app in open_apps)
        self.pending_hide = PendingHide("minimize", session.generation, asked, target, engine)
        every = ", ".join(self.saved_name(e) for e in entries)

        if not visible:
            if engine is None:
                question = NEW_ONLY_QUESTION

            text = (f"Ahora no hay ventanas de tu lista a la vista. {question.rstrip('?')} ({every}) mientras dure "
                    "el silencio?")
        else:
            text = f"{question.rstrip('?')} ({listed_names(session.api, visible)})?"

            if vigilant and all(e.app in open_apps for e in entries):
                text += " También las nuevas de esas apps mientras dure el silencio."
            elif vigilant:
                text += f" También las nuevas de las apps de tu lista ({every}) mientras dure el silencio."

        lines = [f"{text} (s/N)"]
        browsers = [e for e in entries if e.app in hw.BROWSERS and not e.title]

        if browsers:
            names = ", ".join(self.saved_name(e) for e in browsers)
            lines.append(f"Ojo: si tu reunión (Meet) está en {names}, también se minimizaría.")

        lines.append(DO_NOT_DISTURB)
        return "\n".join(lines)

    def hide_confirmation(self, text, pending):
        """La respuesta a la pregunta pendiente, que vale solo para este mensaje. None si el mensaje es
        otra cosa: la pregunta se olvida (queda como no) y el mensaje sigue su camino."""
        if pending.kind == "restore":
            wanted = confirmation(text)

            if wanted is None:
                return None

            return self.show_windows() if wanted else KEPT_MINIMIZED

        if pending.generation != self.hiding().generation or not self.settings.get(SILENT_SETTING):
            # Antes de contestar al motor: no queda anotado un "sí" que no minimiza nada.
            parse = parse_answer if pending.engine is not None else confirmation
            self.discard_question(pending)
            return None if parse(text) is None else STALE

        if pending.engine is not None:
            is_answer = parse_answer(text) is not None
            # El motor anota la respuesta; lo que no es sí ni no, como no.
            result = pending.engine.answer(text, puente.via_actual())

            if not is_answer:
                return None

            if not (result and result.permitido):
                return LEFT_ALONE

            note = result.mensaje
        else:
            wanted = confirmation(text)
            puente.resuelto(ACTION, pending.target, bool(wanted),
                            via=puente.ACTUAL if wanted is not None else None, settings=self.settings)

            if wanted is None:
                return None

            if not wanted:
                return LEFT_ALONE

            note = ""

        try:
            answer = self.hide_now(pending.entries)
        except (hw.HideError, OSError) as error:
            return f"No puedo ocultar ventanas: {error}"

        return f"{note}\n{answer}" if note else answer

    def expire_hide_question(self):
        """Olvida la pregunta sin respuesta (queda anotada como no)."""
        pending, self.pending_hide = getattr(self, "pending_hide", None), None

        if pending is not None and pending.kind == "minimize":
            self.discard_question(pending)

    def discard_question(self, pending):
        if pending.engine is not None:
            pending.engine.expire_pending()
        else:
            puente.resuelto(ACTION, pending.target, False, via=None, settings=self.settings)

    # ------------------------------------------------------------ minimizar y restaurar

    def hide_now(self, entries) -> str:
        """Minimiza las de la lista que haya ahora y empieza a vigilar. Solo se llama con permiso."""
        session = self.hiding()

        with session.lock:
            windows, _ = self.list_windows()
            matching = hw.targets(session.api, windows, entries)
            visible = [w for w in matching if not w.minimized]
            done, failed = hw.minimize(session.api, visible)

            vigilant = self.hide_config().get("vigilar_nuevas", True)

            if vigilant:
                # Vistas, todas las abiertas de esas apps: una que no pasa el filtro no es "nueva" después.
                session.watch, session.entries = hw.Watch(hw.of_apps(windows, entries)), list(entries)

        if vigilant and not visible:
            return ('Desde ahora minimizo las ventanas nuevas de tu lista. "/mostrar" o "/sin silencio" dejan de '
                    "vigilar.")

        lines = [f"Minimicé {len(done)} de {count_text(len(visible))}."]

        if failed:
            lines.append(f"No pude con {len(failed)} de {listed_names(session.api, failed)} (puede ser un programa "
                         "de administrador o que no responde): minimízala o ciérrala tú.")

        if done:
            lines.append('"/mostrar" las restaura; "/sin silencio" también.')

        return " ".join(lines)

    def show_windows(self) -> str:
        """"/mostrar": restaura lo que Asia minimizó y deja de vigilar. No pregunta."""
        session = self.hiding()

        with session.lock:
            self.expire_hide_question()
            stopped = " Dejo de vigilar las ventanas nuevas." if session.watch is not None else ""
            session.revoke()

            try:
                if not hw.load_state():
                    return NOTHING_TO_SHOW + stopped

                if hw.unsupported_reason():
                    return hw.UNSUPPORTED

                result = hw.restore(session.api)
            except (hw.HideError, OSError) as error:
                return f"No pude restaurar: {error}"

        if not any(vars(result).values()):
            return NOTHING_TO_SHOW + stopped

        lines = [f"Restauré {count_text(result.restored)}."]

        if result.already_open:
            lines.append(f"Ya abiertas por ti: {result.already_open}.")

        if result.closed:
            lines.append(f"Ya cerradas: {result.closed}.")

        if result.failed:
            lines.append(f'Sin respuesta y aún minimizadas: {result.failed} (prueba "/mostrar" otra vez o usa la '
                         "barra de tareas).")

        if result.unmaximized:
            lines.append(f"Que no volvieron maximizadas: {result.unmaximized}.")

        return " ".join(lines)

    def leave_silence(self) -> str:
        """Al quitar el modo silencioso: se acaba el permiso y se restaura."""
        session = getattr(self, "hide_session", None)
        self.expire_hide_question()

        if session is not None:
            session.revoke()

        try:
            pending = bool(hw.load_state())
        except hw.HideError as error:
            return f"No pude restaurar: {error}"

        return self.show_windows() if pending else ""

    # ------------------------------------------------------------ arranque, salida y vigilancia

    def offer_restore(self) -> str:
        """Al arrancar: si quedaron ventanas minimizadas por Asia, pregunta si las restaura."""
        try:
            if not hw.load_state() or hw.unsupported_reason():
                return ""

            count = hw.pending_restore(self.hiding().api)
        except (hw.HideError, OSError) as error:
            return f"No puedo revisar las ventanas que dejé minimizadas: {error}"

        if not count:
            return ""

        self.pending_hide = PendingHide("restore")
        return f"La última vez dejé {count_text(count)} sin restaurar. ¿Restauro? (s/N)"

    def hidden_warning(self) -> str:
        """Al salir de Asia con ventanas que ella minimizó: no se restauran (la reunión puede seguir); se avisa.
        Vale salga como salga ("/salir", Ctrl+C, fin de la entrada) y aunque el silencio ya no figure: lo que
        manda es lo que Asia dejó minimizado. No borra el archivo: al volver a abrir, "offer_restore" pregunta."""
        try:
            records = hw.load_state()

            if not records:
                return ""

            minimized = sum(1 for record in records if not record.get(hw.UNCONFIRMED))
            count = hw.count_minimized(self.hiding().api)
        except (hw.HideError, OSError) as error:
            return f"No sé si quedan ventanas minimizadas: {error}"

        if not count:
            return ""

        warning = (f"No restauro: dejo {count_text(count)} sin restaurar, por si la reunión sigue. Al volver a abrir Asia te "
                   "pregunto; también puedes usar la barra de tareas.")

        if count < minimized:
            warning += (f" Minimicé {minimized}: {minimized - count} ya no figura minimizada (la abriste, o su app "
                        "la cerró o la escondió).")

        return warning

    def hide_tick(self):
        """Una vuelta de la vigilancia (otro hilo): minimiza las ventanas nuevas de la lista. No imprime."""
        session = getattr(self, "hide_session", None)

        if session is None or session.watch is None:
            return

        with session.lock:
            # Pudo quitarse mientras se esperaba el turno.
            if session.watch is None or not self.settings.get(SILENT_SETTING):
                return

            try:
                windows, _ = self.list_windows()
                new = session.watch.new_windows(
                    session.api, hw.of_apps(windows, session.entries),
                    lambda window: bool(hw.targets(session.api, [window], session.entries)))

                if new:
                    hw.minimize(session.api, new)
            except Exception as error:
                session.revoke()
                session.notice = (f"Dejé de vigilar las ventanas nuevas ({type(error).__name__}). "
                                  '"/silencio" vuelve a preguntar.')

    def take_hide_notice(self):
        session = getattr(self, "hide_session", None)

        if session is None:
            return None

        notice, session.notice = session.notice, None
        return notice
