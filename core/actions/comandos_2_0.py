"""B2: los comandos "/" de 2.0, solo con el flag asia_2_0 y sobre el motor de la sesión.

Se reconocen por su primera palabra exacta (core/commands.py, COMMANDS_2_0): ningún texto de 1.0 empieza así.
Lo que responden no entra en el historial de la charla ni en el resumen de la sesión (puede traer contenido
de archivos o de herramientas, y como "texto del usuario" saldría a un proveedor externo).
"""
from contextlib import contextmanager
from pathlib import Path

from core import flag_2x, prompts
from core.commands import COMMANDS_2_0, name_2_0
from core.permissions import puente
from core.permissions.rules import RED, Request
from core.provenance import PUBLICA, WEB, Fragment, record
from core.rag.tokens import without_accents
from core.session import Session

# Los "no lo encontré" de /buscar tras los que se puede ofrecer investigar (un archivo .zim que falta, no).
NOT_FOUND = (prompts.NOT_FOUND, prompts.NOT_FOUND_IN_DOCS, prompts.NOT_FOUND_IN_WIKIPEDIA, prompts.NOT_FOUND_IN_QA,
             prompts.NOT_FOUND_IN_SOURCES)
NO_EXTRACTOR = ("(No hay un modelo local que saque afirmaciones de las páginas: tu ollama_host no es local, así que "
                "no aprendo nada de ellas.)")
EXTRACTION_TOKENS = 1024


class Comandos2Actions:
    def command_2_0(self, text) -> str | None:
        """El nombre del comando de 2.0 con que empieza text, o None (también con el flag apagado)."""
        if not puente.activo(getattr(self, "settings", None)):
            return None

        from core.aprendizaje.comandos import HOY

        return name_2_0(text) or ("/aprendido" if HOY.match(without_accents((text or "").strip().lower())) else None)

    def handle_command_2_0(self, text) -> str:
        name = self.command_2_0(text)
        sesion = self.sesion_permisos()

        try:
            engine = sesion.motor()
        except (ValueError, KeyError, TypeError) as error:
            return puente.CONFIG_ROTA.format(error=type(error).__name__)

        handler = getattr(self, COMMANDS_2_0[name])
        return self.correr_con_permisos(name.lstrip("/"), lambda ask: handler(text, engine, ask))

    def comandos2(self, engine):
        """Comandos2 (y su servidor MCP) para el motor de la sesión; se rehace si el motor cambia."""
        from core.comandos2 import Comandos2

        current = getattr(self, "_comandos2", None)

        if current is None or current.engine is not engine:
            self.close_comandos2()
            current = self._comandos2 = Comandos2(engine, journal=puente.diario(), settings=self.settings,
                                                  ask=self.sesion_permisos().ask,
                                                  m_chat=getattr(self, "m_chat_factory", None),
                                                  delegado=getattr(self, "delegate_options", None))

        return current

    def close_comandos2(self):
        current, self._comandos2 = getattr(self, "_comandos2", None), None

        if current is not None:
            current.close()

    def run_comandos2(self, text, engine, ask) -> str:
        return self.comandos2(engine).handle(text)

    def run_gastos(self, text, engine, ask) -> str:
        from core.gastos.comandos import manejar
        from core.gastos.libro import LibroGastos

        libro = LibroGastos.desde_config({"gastos": self.settings.get("gastos")})
        return manejar(text, libro) or "Uso: /gastos"

    def run_wikipedia(self, text, engine, ask) -> str:
        """/wikipedia sesion: un solo «sí» para consultar es/en.wikipedia.org hasta que cierres Asia; /wikipedia no lo quita.
        Sin él (el valor por defecto) «¿quién es X?» y «… en wikipedia» NO consultan la web y lo dicen; nada sale sin tu «sí»."""
        palabras = without_accents((text or "").strip().lower()).split()[1:]

        if palabras == ["no"] or palabras == ["off"]:
            puente.wikipedia_en_sesion(False)
            fija = puente.wikipedia_sin_preguntar(getattr(self, "settings", None))
            return ("Quité tu sí de esta sesión, pero tu settings.json deja Wikipedia libre (web.wikipedia_sin_preguntar: true); eso solo lo cambias tú."
                    if fija else "Lista: Wikipedia no se consulta sin tu sí.")

        if palabras != ["sesion"]:
            estado = "libre, sin preguntar" if puente.wikipedia_sin_preguntar(getattr(self, "settings", None)) else "no se consulta sin tu sí"
            return f"Consulta a Wikipedia (es, en): {estado}. /wikipedia sesion lo deja libre hasta que cierres Asia; /wikipedia no lo quita."

        pedido = Request("web", "wikipedia-sesion", "wikipedia.org", nivel=RED, etiquetas=frozenset({PUBLICA}), origen="asia",
                         pregunta="¿Dejo que Asia consulte Wikipedia (es y en) esta sesión sin volver a preguntar?",
                         detalle="Sale el tema de tu pregunta (sin datos tuyos) a es/en.wikipedia.org por https, y cada consulta queda en la bitácora. "
                                 "Vale hasta que cierres Asia; /wikipedia no lo quita antes.")
        resultado = engine.authorize(pedido, ask)

        if not resultado.permitido:
            return "No: Wikipedia sigue preguntando cada vez."

        puente.wikipedia_en_sesion(True)
        return "Lista: Wikipedia queda libre hasta que cierres Asia (/wikipedia no lo quita)."

    def run_saber(self, text, engine, ask) -> str:
        from core import conocimiento

        base = conocimiento.BaseConocimiento(engine)

        if flag_2x.activo(self.settings):           # 2.x: BM25 + embeddings (core/x2/hibrido.py)
            from core.x2 import hibrido

            base = hibrido.base_para(self.settings, engine)
        vetoed = self.knowledge_veto(text, base)

        if vetoed:
            return vetoed

        answer = conocimiento.manejar(text, base, self.settings, ask)

        if answer and getattr(base, "aviso", ""):
            answer += "\n" + base.aviso

        # Lo que sale de la base es de archivos del usuario: etiqueta "rag" (no sale sin autorización).
        if text.split()[1:2] == ["buscar"]:
            record(Fragment(conocimiento.ETIQUETA, answer))

        return answer

    def knowledge_veto(self, text, base) -> str | None:
        """/saber agregar y reindexar añaden o indexan fuentes: las mismas reglas prohibido que /indexar."""
        words = text.split(None, 2)
        sub = words[1].lower() if len(words) > 1 else ""

        if sub == "agregar" and len(words) > 2:
            paths = [words[2].strip().strip('"')]
        elif sub == "reindexar":
            paths = [row[1] for row in base.fuentes()]
        else:
            paths = []

        for path in paths:
            vetoed = puente.vetado_indexar("add_source", "saber", str(Path(path).expanduser()), self.settings)

            if vetoed:
                return vetoed

        return None

    def run_arnes(self, text, engine, ask) -> str:
        from core import arnes

        return arnes.manejar(text, Session.get_user_cwd(), engine, puente.diario(), self.settings, ask)

    # ------------------------------------------------------------ recordatorios

    def run_programar(self, text, engine, ask) -> str:
        from core import programacion

        scheduler = programacion.Programador(engine, aprobadas=self._acciones_programadas())
        return programacion.manejar(text, scheduler, self.settings, ask) or "Uso: /programar <cuándo>: <texto>"

    def _acciones_programadas(self):
        """2.x: las acciones que el tick puede correr con un «sí» previo; None sin asia_2_x (como antes)."""
        from core import flag_2x

        if not flag_2x.activo(self.settings):
            return None

        from core.x2 import programados_accion

        return programados_accion.Aprobadas(self.settings)

    def reminder_tick(self, now=None) -> list:
        """Los avisos de los recordatorios que toquen; [] sin el flag. Desde el hilo del launcher: motor sin
        nadie presente (no toca la pregunta pendiente). Acciones: solo las de lista cerrada de 2.x con su «sí»
        previo (core/x2/programados_accion.py). En modo
        silencioso no mira nada: lo que venza se avisa al salir de él."""
        if not puente.activo(self.settings) or self.silent():
            return []

        from datetime import datetime

        from core import programacion

        now = now or datetime.now()
        # Un motor propio: este hilo no crea ni toca la sesión (ni su pregunta pendiente).
        engine = puente.motor(self.settings)
        engine.attended = False
        scheduler = programacion.Programador(engine, aprobadas=self._acciones_programadas())

        if not scheduler.almacen.ruta.exists():
            return []

        # El Programador se rehace cada vez: sin esto, "lo aparté" se repetiría cada 30 s.
        self._reminders_warned = getattr(self, "_reminders_warned", None) or set()
        scheduler._avisados = self._reminders_warned

        notices = [notice["mensaje"] for notice in scheduler.tick(now)]
        # Un programados.json roto se aparta a ".roto" y el tick no ve nada: sin esto, se perderían en silencio.
        broken = scheduler.almacen.error

        return ([f"Recordatorios: {broken}."] if broken else []) + notices

    def avisos_tick(self) -> list:
        """Duet (asia_2_x): lo que toque de los vigías de búsqueda; [] si no hay nada o el flag está apagado."""
        from core.x2 import cableado

        return cableado.avisos_tick(self)

    # ------------------------------------------------------------ aprendizaje de la web

    def extraction_model(self):
        """chat(prompt) del modelo de código en tu Ollama, para sacar afirmaciones de las páginas descargadas; se
        carga al primer uso. None si Ollama no es local: el texto de las páginas y la consulta no salen."""
        factory = getattr(self, "extraction_chat_factory", None)

        if factory is not None:
            return factory()

        from core.maraton.modelo import ChatLocal, ModeloNoLocal

        try:
            return ChatLocal(self.settings, max_tokens=EXTRACTION_TOKENS)
        except ModeloNoLocal:
            return None

    def new_learner(self, engine):
        """El Aprendiz de la sesión. Sin modelo para reescribir la consulta (solo la barrera de reglas); las
        afirmaciones las extrae el modelo local de código."""
        from core.aprendizaje.aprender import Aprendiz
        from core.gastos.libro import LibroGastos
        from core.web.busqueda import BuscadorWeb
        from core.web.descarga import Descargador
        from core.web.transporte import Transporte

        config = dict(self.settings.get("aprendizaje") or {})
        libro = LibroGastos.desde_config({"gastos": self.settings.get("gastos")})
        transporte = Transporte()

        # Con el flag apagado también se pasa si quedó algo enganchado: así se suelta.
        if flag_2x.activo(self.settings) or getattr(self, "completador_2x", None) is not None:           # 2.x: respaldo externo solo si lo pides (core/x2/cableado.py)
            from core.x2 import cableado

            cableado.proveedores(self, engine, self.sesion_permisos().ask)
        if flag_2x.activo(self.settings):          # 2.x: Wikipedia + Brave, verificador y confirmación (core/x2/aprender_2x.py)
            from core.x2 import aprender_2x

            return aprender_2x.crear(self, engine, config, libro, transporte, Descargador(engine, transporte, config),
                                     self.extraction_model(), self.personal_data())

        return Aprendiz(engine, BuscadorWeb(None, engine, libro, transporte, config),
                        Descargador(engine, transporte, config), None, modelo_extraccion=self.extraction_model(),
                        config=config, datos_personales=self.personal_data())

    def personal_data(self) -> list:
        """Los valores de la memoria, para quitarlos de lo que saldría."""
        load = getattr(getattr(self, "memory", None), "load", None)
        return [str(value) for value in (load() if load else {}).values()]

    def learner(self, engine):
        """El mismo mientras el motor no cambie: el modo autónomo dura la sesión."""
        current = getattr(self, "_learner", None)

        pedido = ()

        if flag_2x.activo(getattr(self, "settings", None)):
            from core.x2 import cableado

            pedido = tuple(cableado.externos_pedidos(self.settings))

        if current is None or current.engine is not engine or pedido != getattr(self, "_learner_2x", ()):
            current = self._learner = self.new_learner(engine)
            self._learner_2x = pedido

        return current

    @contextmanager
    def learning(self, engine):
        """El Aprendiz con su almacén abierto en este hilo (SQLite no cruza hilos)."""
        from core.aprendizaje.almacen import Almacen

        learner = self.learner(engine)
        learner.almacen = Almacen(config=learner.config)

        try:
            yield learner
        finally:
            learner.almacen.cerrar()

    def run_aprender(self, text, engine, ask) -> str:
        from core.aprendizaje.comandos import ComandosAprendizaje

        with self.learning(engine) as learner:
            if without_accents(text.strip().lower()).split() == ["/aprender", "auto", "on"]:
                return learner.auto(True, ask=ask)

            commands = ComandosAprendizaje(learner.almacen, learner)
            answer = commands.handle(text)

            if commands.pendiente is None:
                return answer

            # "¿Borro…?": la hace el motor, así la respuesta vale solo para ella.
            target = "todo lo aprendido" if commands.pendiente[1] == "todo" else f"la entrada {commands.pendiente[1]}"
            allowed = engine.authorize(Request("aprendizaje", "borrar", target, detalle=answer), ask).permitido
            return commands.handle("sí" if allowed else "no")

    def with_learning(self, text, question, answer, sources) -> str:
        """/buscar con el flag: aparte, lo aprendido de la web y aceptado; si la biblioteca no tiene nada, la
        oferta de investigarlo. sources: la procedencia del mensaje antes de buscar. Un fallo no pierde la
        respuesta."""
        if not puente.activo(getattr(self, "settings", None)) or getattr(self, "in_window", False):
            return answer

        try:
            learned = "" if self.voice_brief(text) else self.learned_block(question)

            if learned:
                record(Fragment(WEB, learned))
                return f"{answer}\n\n{learned}"

            return self.offer_learning(question, answer, sources) if answer in NOT_FOUND else answer
        except Exception:
            return answer

    def learned_block(self, question) -> str:
        from core.aprendizaje import almacen as storage
        from core.aprendizaje.comandos import cita_para_buscar

        if not storage.ruta_por_defecto().exists():
            return ""

        store = storage.Almacen(config=dict(self.settings.get("aprendizaje") or {}))

        try:
            return cita_para_buscar(store, question)
        finally:
            store.cerrar()

    def offer_learning(self, question, answer, sources) -> str:
        """"¿Lo investigo en la web?" como pregunta del motor; con el aprendizaje apagado, sin nadie presente,
        en modo local o si la consulta no puede salir, la respuesta queda como estaba."""
        config = self.settings.get("aprendizaje") or {}

        if not config.get("activo") or not getattr(self, "permisos_interactivos", False) \
                or puente.modo(self.settings) == "local":
            return answer

        from core.web.consulta import preparar_consulta

        engine = self.sesion_permisos().motor()
        learner = self.learner(engine)
        # La barrera mira la procedencia del mensaje que traía la duda, no la del "sí" del turno siguiente.
        outgoing = preparar_consulta(question, sources, None, learner.datos_personales,
                                     motores=learner.buscador.nombres_previstos())

        if not outgoing.ok:
            return answer

        def investigate(ask):
            request = Request("aprendizaje", "consultar", "web", nivel=RED, etiquetas=frozenset({PUBLICA}),
                              detalle=outgoing.mensaje)
            allowed = engine.authorize(request, ask)

            if not allowed.permitido:
                return allowed.mensaje

            return self._investigate(engine, question, sources, ask)

        return f"{answer}\n\n{self.correr_con_permisos('aprender', investigate)}"

    def _investigate(self, engine, question, sources, ask) -> str:
        with self.learning(engine) as active:
            report = active.investigar(question, sources, confirmado=True, ask=ask)

        notice = "" if active.modelo_extraccion else f"\n{NO_EXTRACTOR}"

        if flag_2x.activo(self.settings) and report.estado in ("hecho", "sin-resultados") \
                and "Brave" not in active.buscador.nombres_previstos():
            notice += ("\nBrave no está disponible (falta BRAVE_API_KEY): con una sola fuente independiente no "
                       "propongo guardar nada.")

        return report.mensaje + notice

    def learning_offer_engine(self):
        """El motor con el que un «No lo sé» se investiga con el Aprendiz de 2.x (dos fuentes, verificador y tu sí/no
        por hecho) en vez de con la búsqueda suelta; None si el aprendizaje no está activo o no hay a quién preguntar."""
        settings = getattr(self, "settings", None)

        if not (flag_2x.activo(settings) and (settings.get("aprendizaje") or {}).get("activo")
                and getattr(self, "permisos_interactivos", False)) or puente.modo(settings) == "local":
            return None

        return self.sesion_permisos().motor()

    def investigate_question(self, question, sources) -> str:
        """Tras el «sí» a «¿Lo busco en internet?». Cada salida a la red sigue preguntando aparte."""
        engine = self.sesion_permisos().motor()
        return self.correr_con_permisos("aprender", lambda ask: self._investigate(engine, question, sources, ask))
