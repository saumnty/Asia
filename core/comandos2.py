"""Comandos de 2.0: /permisos, /deshacer, /mcp, /laboratorio, /m y /delegar, sobre el motor de permisos.

Brain los usa desde B2 (core/actions/comandos_2_0.py), detrás del flag `asia_2_0` (apagado por
defecto); sus nombres están en core/commands.py, COMMANDS_2_0, aparte de la tabla de 1.0.
`Comandos2.handle(texto)` devuelve la respuesta, o None si el texto no es uno de estos comandos
(o el flag está apagado).

    /permisos                      modo, reglas propias y permisos dados (sesión y siempre)
    /permisos log [n]              últimas n decisiones de logs/permisos.jsonl (10 por defecto)
    /permisos log hoy [n]          qué has hecho hoy: conteos por decisión y nivel, y las últimas n
    /permisos revocar <n>|sesion   quita el permiso "siempre" n, o todos los de la sesión
    /deshacer [n]                  revierte las n últimas acciones reversibles de la sesión
    /laboratorio [repo]            corre los analizadores instalados sobre un repo permitido y deja el reporte
    /mcp                           servidores permitidos y sus herramientas
    /mcp listar [ruta]             lista una carpeta con el servidor de archivos (solo lectura)
    /mcp leer <ruta>               lee un archivo con el servidor de archivos
    /mcp usar <servidor> <herramienta> [json]   llama a una herramienta de un servidor de `mcp_servers`
    /m plan|hacer|retomar|estado   el agente M (core/maraton/comandos.py)
    /delegar <tarea>               la hace Claude Code en una rama aparte de tu repo; la fusión solo se propone
"""
import json
from dataclasses import dataclass, field

from core import flag_2x, paths
from core.mcp.client import MCPError
from core.mcp.tools import MCPHub, files_server
from core.permissions import PermissionEngine
from core.permissions import audit
from core.permissions.undo import UndoJournal

FLAG = "asia_2_0"
FILES = "archivos"
MAX_UNDO = 20
MAX_LOG = 100
NAMES = ("/permisos", "/deshacer", "/mcp", "/laboratorio", "/m", "/delegar")


def enabled(settings) -> bool:
    getter = getattr(settings, "get", None)
    return bool(getter(FLAG, False)) if getter else False


@dataclass
class Comandos2:
    engine: PermissionEngine
    journal: UndoJournal | None = None
    hub: MCPHub | None = None
    ask: object = None                    # ask(pregunta, detalle) → (texto, via) o None
    settings: object = field(default_factory=dict)
    files_root: str | None = None         # raíz del servidor de archivos; por defecto la carpeta de trabajo
    m_chat: object = None                 # () -> chat(prompt) de M; por defecto, el modelo local de código
    delegado: dict | None = None          # solo pruebas: argumentos de core.delegar.delegar (ejecutor falso…)
    mcp_autorizados: object = None        # solo pruebas: el archivo de autorizados (2.x)

    def __post_init__(self):
        if self.journal is None:
            self.journal = UndoJournal(session=self.engine.session)
        # Las copias previas de más de 30 días se borran al arrancar (docs/DISENO_PERMISOS.md, sección 6).
        try:
            self.journal.purge()
        except OSError:
            pass

    # ------------------------------------------------------------ despacho

    def handle(self, text: str) -> str | None:
        if not enabled(self.settings):
            return None
        words = (text or "").strip().split()
        if not words or words[0].lower() not in NAMES:
            return None
        name, args = words[0].lower(), words[1:]
        if name == "/permisos":
            return self.permisos(args)
        if name == "/deshacer":
            return self.deshacer(args)
        if name == "/laboratorio":
            return self.laboratorio((text or "").strip()[len(words[0]):].strip())
        if name == "/m":
            return self.maraton((text or "").strip()[len(words[0]):].strip())
        if name == "/delegar":
            return self.delegar((text or "").strip()[len(words[0]):].strip())
        return self.mcp(args, (text or "").strip()[len(words[0]):].strip())

    # ------------------------------------------------------------ /permisos

    def permisos(self, args) -> str:
        if not args:
            return self._overview()
        sub = args[0].lower()
        if sub == "log":
            today = len(args) > 1 and args[1].lower() == "hoy"
            limit = self._number(args[2:] if today else args[1:], audit.DEFAULT_SHOWN, MAX_LOG)
            if limit is None:
                return "Uso: /permisos log [n] o /permisos log hoy [n], con n entre 1 y 100."
            show = audit.today_summary if today else audit.summary
            return show(limit, self.engine.audit_path)
        if sub == "revocar":
            return self._revoke(args[1:])
        return "Uso: /permisos · /permisos log [n] · /permisos log hoy · /permisos revocar <n>|sesion"

    def _overview(self) -> str:
        engine = self.engine
        lines = [f"Modo: {engine.mode}. " + ("Hay alguien presente." if engine.attended
                                             else "Sin nadie presente: lo que preguntaría se niega.")]
        rules = [*engine.file_rules, *engine.rules]
        lines.append(f"Reglas propias: {len(rules)}." if rules else "Reglas propias: ninguna (valen las de fábrica).")
        for rule in rules[:15]:
            lines.append(f"  - {rule.id}: {rule.efecto} · {rule.herramienta}/{rule.accion} · {rule.objetivo}")
        lines.append("Permisos de esta sesión: " + (str(len(engine.grants)) if engine.grants else "ninguno."))
        for grant in engine.grants:
            lines.append(f"  - {grant.herramienta}/{grant.accion} · {self._grant_target(grant)} · {grant.alcance}")
        always = engine.permanent_grants()
        lines.append("Permisos «siempre»: " + (str(len(always)) if always else "ninguno."))
        for number, grant in enumerate(always, 1):
            lines.append(f"  {number}. {grant.herramienta}/{grant.accion} · {self._grant_target(grant)}")
        if always:
            lines.append("Para quitar uno: /permisos revocar <número>.")
        return "\n".join(lines)

    def _grant_target(self, grant) -> str:
        if grant.todo:
            return "todo dentro de la carpeta de trabajo"
        target = grant.objetivo
        for folder in self.engine.folders:
            prefix = str(folder).replace("\\", "/").lower().rstrip("/") + "/"
            if target.startswith(prefix):
                target = target[len(prefix):]
        return target + ("/ (carpeta)" if grant.carpeta else "")

    def _revoke(self, args) -> str:
        if args and args[0].lower() in ("sesion", "sesión"):
            count = len(self.engine.grants)
            self.engine.grants.clear()
            return f"Quité {count} permiso(s) de esta sesión." if count else "No había permisos de esta sesión."
        number = self._number(args, None, 10_000)
        if number is None:
            return "Uso: /permisos revocar <número> (el de /permisos) o /permisos revocar sesion."
        grant = self.engine.revoke_always(number)
        if grant is None:
            return f"No hay un permiso «siempre» número {number}."
        return f"Quitado: {grant.herramienta}/{grant.accion} · {self._grant_target(grant)}."

    # ------------------------------------------------------------ /deshacer

    def deshacer(self, args) -> str:
        count = self._number(args, 1, MAX_UNDO)
        if count is None:
            return f"Uso: /deshacer [n], con n entre 1 y {MAX_UNDO}."
        if not self.journal.pending():
            return "No hay nada que deshacer en esta sesión."
        lines = []
        engine = self.engine
        if flag_2x.activo(self.settings):            # modo código: lo que Asia escribió en el proyecto de la sesión también se deshace
            from core.x2 import modo_codigo

            proyecto = modo_codigo.proyecto_activo(self.settings)
            if proyecto is not None and not any(proyecto == f or f in proyecto.parents for f in engine.folders):
                engine = modo_codigo.motor_con_proyecto(engine, proyecto)
        for outcome in self.journal.undo(engine, count, self.ask):
            lines.append(outcome.mensaje)
            if outcome.diff:
                lines.append("Te lo dejo como propuesta (lo que cambiaría):\n" + outcome.diff)
        return "\n".join(lines)

    # ------------------------------------------------------------ /laboratorio

    def laboratorio(self, repo: str) -> str:
        """Analiza un repo de la lista `laboratorio_repos` (el primero si no se dice cuál). Usa un motor propio
        con ese repo como carpeta de trabajo (mismo modo, presencia, sesión y reglas): se pregunta una vez por
        la corrida y aparte lo que consulte internet."""
        if flag_2x.activo(self.settings):           # S+ (asia_2_x): binario, apk, firmware… son análisis estático de archivos
            from core.x2.lab import comando as estatico

            if estatico.es_subcomando(repo):
                return estatico.manejar(self, repo, self.engine, self.ask)

        from core.laboratorio import analizar, repo_permitido, repos_permitidos

        repos = repos_permitidos(self.settings)
        ruta = repo_permitido(repo, self.settings) if repo else (repos[0] if repos else None)
        if ruta is None:
            listados = ", ".join(str(r) for r in repos) or "ninguno"
            return f"Ese repo no está en la lista del laboratorio (laboratorio_repos). Permitidos: {listados}."
        engine = PermissionEngine(folders=[ruta], mode=self.engine.mode, attended=self.engine.attended,
                                  session=self.engine.session, audit_path=self.engine.audit_path,
                                  config_path=self.engine.config_path)
        return analizar(ruta, engine, self.ask, self.settings).resumen()

    # ------------------------------------------------------------ /m

    def maraton(self, rest: str) -> str:
        """M sobre la carpeta de trabajo del motor de la sesión; sus pruebas preguntan por self.ask."""
        from core.maraton import comandos

        if not self.engine.folders:
            return "M necesita una carpeta de trabajo."

        return comandos.manejar(rest, self.engine, self.engine.folders[0], self.ask, self.settings,
                                chat_factory=self.m_chat)

    # ------------------------------------------------------------ /delegar

    def delegar(self, tarea: str) -> str:
        """Solo Claude Code (decisión 6), con la pregunta externa en cada delegación. Nunca fusiona."""
        from core import delegar

        if not tarea:
            return "Uso: /delegar <tarea> (desde la carpeta de un repositorio sin cambios pendientes)"
        if not self.engine.folders:
            return "/delegar necesita una carpeta de trabajo."

        try:
            encargo = delegar.Encargo(self.engine.folders[0], tarea, "claude-code", modelo_local=False)
            informe = delegar.delegar(encargo, self.engine, self.ask, settings=self.settings, **(self.delegado or {}))
        except (delegar.DelegacionError, OSError, ValueError) as error:
            return f"No pude delegar: {error}"

        lines = [informe.mensaje]

        hubo_cambios = bool(informe.auditoria and informe.auditoria.commits)

        if informe.rama and informe.resultado not in ("negado", "no_listo") and hubo_cambios:
            lines.append(f"Su trabajo está en la rama {informe.rama}.")

        fusion = informe.fusion or {}

        if fusion.get("propuesta"):
            lines.append(f"No fusiono nada. Revísalo y, si te convence, estando en {fusion['en']}: "
                         f"{fusion['propuesta']}")
            lines.append(f"Para descartarlo: {fusion['descartar']}")

        return "\n".join(lines)

    # ------------------------------------------------------------ /mcp

    def _hub(self) -> MCPHub:
        if self.hub is None:
            root = self.files_root or (self.engine.folders[0] if self.engine.folders else None)
            if root is None:
                raise MCPError("no hay carpeta de trabajo para el servidor de archivos")
            # Solo los servidores de la lista `mcp_servers` (config/defaults.json: vacía) y el de archivos de Asia.
            getter = getattr(self.settings, "get", None)
            listed = (getter("mcp_servers", None) if getter else None) or {}
            if not isinstance(listed, dict):
                raise MCPError("mcp_servers debe ser un objeto {nombre: servidor}")
            if flag_2x.activo(self.settings):           # 2.x: solo se lanza lo que autorizaste
                from core.x2 import mcp_autorizar

                listed = mcp_autorizar.separar(listed, self._recordados())[0]

                if self.engine.mode == "local":         # un remoto o un instalador saldría al arrancar
                    listed = {n: s for n, s in listed.items() if not mcp_autorizar.sale_a_la_red(s)}
            self.hub = MCPHub({**listed, FILES: files_server(root)}, self.engine, ask=self.ask)
        return self.hub

    def _recordados(self):
        from core.x2 import mcp_politica

        return mcp_politica.Recordados(self.mcp_autorizados or paths.MCP_AUTH_FILE)

    def _mcp_2x(self, args) -> str | None:
        """"/mcp autorizar|politica <nombre>" y el aviso de lo que falta por autorizar. Solo con asia_2_x."""
        from core.x2 import mcp_autorizar

        listed = self.settings.get("mcp_servers", None) or {}
        listed = listed if isinstance(listed, dict) else {}
        sub = args[0].lower() if args else ""

        if sub in ("autorizar", "politica"):
            if len(args) != 2 or not isinstance(listed.get(args[1]), dict) or args[1] == FILES:
                return f"Uso: /mcp {sub} <servidor de mcp_servers>"

            name, server = args[1], listed[args[1]]

            if sub == "politica":
                decision = mcp_autorizar.decidir(name, server, self.settings, self._recordados())
                return f"{name}: {decision.accion} ({decision.motivo})."

            answer = mcp_autorizar.autorizar(name, server, self.settings, self.engine, self.ask, self._recordados())
            self.close()
            self.hub = None                 # el siguiente /mcp ya lo ve
            return answer

        if args:
            server = args[1] if sub == "usar" and len(args) > 1 else None

            if server in mcp_autorizar.separar(listed, self._recordados())[1]:
                return f"{server} está sin autorizar: /mcp autorizar {server}"

        return None

    def mcp(self, args, rest: str) -> str:
        try:
            if flag_2x.activo(self.settings) and (answer := self._mcp_2x(args)) is not None:
                return answer
            hub = self._hub()
            if not args:
                lines = ["Servidores MCP permitidos:"]
                for name in hub.servers:
                    lines.append(f"- {name}:")
                    for tool in hub.list_tools(name):
                        lines.append(f"    {tool['nombre']} ({tool['accion']}): {tool['descripcion']}")
                if flag_2x.activo(self.settings):
                    from core.x2 import mcp_autorizar

                    listed = self.settings.get("mcp_servers", None) or {}
                    lines += [f"- {name}: sin autorizar (/mcp autorizar {name})"
                              for name in mcp_autorizar.separar(listed, self._recordados())[1]]
                return "\n".join(lines)
            sub = args[0].lower()
            if sub in ("listar", "leer"):
                path = rest[len(args[0]):].strip()
                if sub == "leer" and not path:
                    return "Uso: /mcp leer <ruta>"
                result = hub.call(FILES, sub, {"ruta": path or "."})
                if not result.permitido:
                    return result.mensaje or "Permiso negado."
                if result.error:
                    return result.texto or result.mensaje or "El servidor devolvió un error."
                return result.texto + ("\n(recortado)" if result.recortado else "")
            if sub == "usar":
                # [sin probar] El resultado sale como dato delimitado (etiqueta "herramienta" o "desconocido").
                if len(args) < 3:
                    return "Uso: /mcp usar <servidor> <herramienta> [argumentos en JSON]"
                server, tool = args[1], args[2]
                if server not in hub.servers:
                    return f"{server} no está en la lista de servidores permitidos (mcp_servers)."
                raw = rest.split(None, 3)[3] if len(rest.split(None, 3)) > 3 else "{}"
                try:
                    arguments = json.loads(raw)
                except json.JSONDecodeError:
                    return "Los argumentos deben ser un objeto JSON, p. ej. {\"ruta\": \"a.txt\"}."
                if not isinstance(arguments, dict):
                    return "Los argumentos deben ser un objeto JSON."
                result = hub.call(server, tool, arguments)
                if not result.permitido:
                    return result.mensaje or "Permiso negado."
                return result.as_data() + ("\n(recortado)" if result.recortado else "")
            return "Uso: /mcp · /mcp listar [ruta] · /mcp leer <ruta> · /mcp usar <servidor> <herramienta> [json]"
        except MCPError as error:
            return f"MCP: {error}"

    def close(self):
        if self.hub:
            self.hub.close()

    # ------------------------------------------------------------ ayuda

    @staticmethod
    def _number(args, default, maximum):
        if not args:
            return default
        try:
            value = int(args[0])
        except ValueError:
            return None
        return value if 1 <= value <= maximum else None
