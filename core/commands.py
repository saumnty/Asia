"""Comandos de sesión: una sola tabla para "/opciones", --help y el despacho.

Todos empiezan con "/". Cada comando con frase se traduce a la frase que ya
reconocen los atajos de texto (core/actions: modelos, modo confidencial,
tiempos, cambios y ejecución), que siguen valiendo como alias. Los de
sin frase (salir, carpeta, opciones) los atienden el launcher y Brain; "/proveedor"
va directo a la acción set_provider, sin el IntentEngine.

Un "/algo" que no está en la tabla no se manda al modelo: se responde con
la lista. Un texto como "/home/x/a.py" (con más barras) no cuenta como
comando.
"""
import re
from dataclasses import dataclass

from core.actions.models import command_text

ARG = "<"


@dataclass(frozen=True)
class Command:
    group: str
    slash: str
    description: str
    example: str
    # Frase equivalente que reconocen los atajos ({arg}: lo que va tras el comando).
    phrase: str | None = None
    aliases: tuple = ()
    # (acción, parámetro) de Brain.HANDLERS, para comandos sin frase fija.
    action: tuple | None = None
    # Sin frase: "salir" (launcher), "carpeta" y "opciones" (Brain y launcher).
    special: str | None = None
    # Sintaxis del mensaje (@ruta, << ... FIN), no un comando.
    syntax: bool = False


COMMANDS = [
    Command("modos", "/modo normal", "archivos, adjuntos, RAG, proyecto y memoria no salen sin tu autorización",
            "/modo normal", phrase="modo normal", aliases=("modo normal",)),
    Command("modos", "/modo local", "no sale nada de esta máquina, ni lo que escribes",
            "/modo local", phrase="modo local", aliases=("modo local",)),
    Command("modos", "/modo abierto",
            "todo lo que entra al prompt sale sin pedir autorización (con secretos filtrados; "
            "lo emocional nunca sale)",
            "/modo abierto", phrase="modo abierto", aliases=("modo abierto",)),

    Command("modelos", "/modelo", "muestra los modelos en uso",
            "/modelo", phrase="que modelo estas usando", aliases=("¿qué modelo estás usando?",)),
    Command("modelos", "/modelo normal", "quita el modelo fijado en la sesión",
            "/modelo normal", phrase="vuelve al modelo normal", aliases=("vuelve al modelo normal",)),
    Command("modelos", "/modelo <dominio o nombre>",
            "fija el chat en un dominio (matemáticas, código, general) o un modelo descargado",
            "/modelo matemáticas  ·  /modelo qwen3:4b", phrase="usa el modelo {arg}",
            aliases=("usa el modelo de matemáticas", "usa el modelo qwen3:4b")),
    Command("modelos", "/proveedor <nombre>",
            'proveedor para esta sesión; para que sea permanente, edita "default_provider" '
            "en config/settings.json",
            "/proveedor gemini", action=("set_provider", "provider"),
            aliases=("cambia el provider a gemini",)),

    Command("archivos y adjuntos", "@ruta", "adjunta un archivo al mensaje (también @\"ruta con espacios\")",
            "explica @core/brain.py", syntax=True),
    Command("archivos y adjuntos", "<< ... FIN",
            "un mensaje que termina en << sigue en varias líneas hasta FIN",
            "explica esto <<  (pega el código y termina con FIN)", syntax=True),
    Command("archivos y adjuntos", "/pegar <pregunta>",
            "adjunta la imagen del portapapeles y lee su texto con el OCR de Windows (local)",
            "/pegar qué dice este error", special="pegar"),
    Command("archivos y adjuntos", "/carpeta", "carpeta desde donde llamaste a Asia",
            "/carpeta", special="carpeta", aliases=("cwd", "donde estoy", "carpeta actual")),

    Command("confidencialidad", "/enviar a gemini",
            "muestra qué saldría del último mensaje y pide confirmación (una sola vez)",
            "/enviar a gemini", phrase="envia esto a gemini", aliases=("envía esto a Gemini",)),
    Command("confidencialidad", "/confirmar envío", "envía lo preparado con /enviar a gemini",
            "/confirmar envío", phrase="confirmar envio", aliases=("confirmar envío",)),
    Command("confidencialidad", "/cancelar envío", "descarta lo preparado",
            "/cancelar envío", phrase="cancelar envio", aliases=("cancelar envío",)),
    Command("confidencialidad", "/enviados", "resumen de los últimos envíos externos (sin el texto)",
            "/enviados", phrase="que has enviado afuera", aliases=("qué has enviado afuera",)),

    Command("cambios y ejecución", "/cambio pendiente", "muestra el cambio propuesto sin aplicarlo",
            "/cambio pendiente", phrase="muestra el cambio pendiente", aliases=("muestra el cambio pendiente",)),
    Command("cambios y ejecución", "/confirmar cambio", "aplica el cambio propuesto",
            "/confirmar cambio", phrase="confirmar cambio", aliases=("confirmar cambio",)),
    Command("cambios y ejecución", "/cancelar cambio", "descarta el cambio propuesto",
            "/cancelar cambio", phrase="cancelar cambio", aliases=("cancelar cambio",)),
    Command("cambios y ejecución", "/confirmar ejecución", "ejecuta en el sandbox el código preparado",
            "/confirmar ejecución", phrase="confirmar ejecucion", aliases=("confirmar ejecución",)),
    Command("cambios y ejecución", "/cancelar ejecución", "descarta la ejecución preparada",
            "/cancelar ejecución", phrase="cancelar ejecucion", aliases=("cancelar ejecución",)),

    Command("tiempos", "/tiempos",
            "después de cada respuesta, una línea con el IntentEngine, la carga del modelo, el "
            "prompt, los tokens, tokens por segundo, el total y el modelo (como --timing)",
            "/tiempos", phrase="muestra tiempos", aliases=("muestra tiempos",)),
    Command("tiempos", "/sin tiempos", "deja de mostrar los tiempos",
            "/sin tiempos", phrase="oculta tiempos", aliases=("oculta tiempos",)),

    Command("pendientes", "/pendiente <texto>", "anota un pendiente, guardado en local",
            "/pendiente revisar el PID del Bolitabot", action=("add_task", "text")),
    Command("pendientes", "/pendientes", "muestra los pendientes abiertos, numerados",
            "/pendientes", action=("list_tasks", "text")),
    Command("pendientes", "/hecho <n>", "cierra el pendiente con ese número",
            "/hecho 2", action=("close_task", "number")),

    Command("memoria", "/revisar memoria",
            "busca entradas duplicadas o contradictorias con reglas y propone cambios uno por uno; "
            "nada cambia sin tu confirmación",
            "/revisar memoria", special="revisar_memoria",
            aliases=("revisa la memoria", "revisar memoria")),
    Command("memoria", "/revisar memoria a fondo",
            "lo mismo, y además le pregunta al modelo local (más lento y menos fiable que las reglas)",
            "/revisar memoria a fondo", special="revisar_memoria_a_fondo",
            aliases=("revisa la memoria a fondo", "revisar memoria a fondo")),

    Command("biblioteca", "/buscar <pregunta>",
            "responde con tus fuentes y cita de dónde sale; \"en <fuente>\" busca solo en esa",
            "/buscar cómo funciona el PID en Bolitabot", action=("search_project_rag", "question")),
    Command("biblioteca", "/indexar <nombre> [ruta] [tipo] [url] [licencia]",
            "agrega o actualiza una fuente: proyecto, reporte, notas o documentacion (por defecto, la carpeta "
            "actual); la url es la de sus páginas, con {} en lugar de la ruta",
            "/indexar Bolitabot C:\\Robots\\bolitabot proyecto", action=("add_source", "spec")),
    Command("biblioteca", "/fuentes", "muestra las fuentes de la biblioteca",
            "/fuentes", action=("list_sources", "text")),
    Command("biblioteca", "/publica <fuente> sí|no",
            "marca la fuente como pública: una búsqueda solo en fuentes públicas puede salir a un proveedor externo "
            "en modo normal; si consulta también una privada, sigue siendo local",
            "/publica ros2 sí", action=("set_public", "spec")),
    Command("biblioteca", "/glosario <fuente>",
            "muestra las equivalencias de esa fuente (\"punto desplazado\" = x_front); el archivo lo mantienes tú",
            "/glosario Bolitabot", action=("show_glossary", "source")),

    Command("voz", "/voz",
            "Enter en una línea vacía escucha lo que dices; las respuestas se leen en voz alta "
            "(como --voz)",
            "/voz", phrase="activa la voz", aliases=("activa la voz",)),
    Command("voz", "/sin voz", "quita la voz y libera sus modelos",
            "/sin voz", phrase="desactiva la voz", aliases=("desactiva la voz",)),
    Command("voz", "/calibrar voz",
            "mide 3 s el ruido del cuarto (quédate en silencio) y ajusta el umbral de voz para la sesión",
            "/calibrar voz", special="calibrar", aliases=("calibra la voz", "calibrar voz")),
    Command("voz", "/escucha",
            "espera la palabra de activación (voice.wake_label) y luego escucha la frase; activa también la voz. "
            "En modo silencioso: Enter oye la reunión (el audio de la PC) y responde en texto",
            "/escucha", phrase="activa la escucha", aliases=("activa la escucha",)),
    Command("voz", "/sin escucha", "deja de esperar la palabra de activación (o de oír la reunión)",
            "/sin escucha", phrase="desactiva la escucha", aliases=("desactiva la escucha",)),

    Command("voz", "/silencio",
            "modo silencioso para reuniones: apaga la voz y la escucha, y responde en 1 o 2 frases "
            '(también diciendo "modo silencioso")',
            "/silencio", phrase="modo silencioso", aliases=("modo silencioso",)),
    Command("voz", "/sin silencio", "quita el modo silencioso y deja la voz y la escucha como estaban",
            "/sin silencio", phrase="quita el modo silencioso", aliases=("quita el modo silencioso",)),

    Command("voz", "/ventana",
            "en modo silencioso, abre una ventanita de Asia, siempre encima, que no sale al compartir "
            "pantalla ni en grabaciones; lo que escribes ahí no aparece en la terminal (solo Windows)",
            "/ventana", special="ventana"),
    Command("voz", "/sin ventana", "cierra la ventanita", "/sin ventana", special="sin_ventana"),

    Command("voz", "/ocultar <apps>",
            "sin apps, las lista; con números o nombres, guarda tu lista, y en /silencio pregunta si minimiza "
            "sus ventanas (solo Windows). Minimizar no oculta el icono de la barra de tareas, su globo, las "
            "miniaturas, Alt+Tab ni las notificaciones; una ventana nueva puede verse unos 2 s (y se minimiza "
            "aunque la abras tú); puede no poder con programas de administrador. Compartir una sola ventana "
            "sigue siendo más seguro",
            "/ocultar  ·  /ocultar whatsapp chrome", special="ocultar"),
    Command("voz", "/mostrar", "restaura las ventanas que Asia minimizó y deja de vigilar las nuevas",
            "/mostrar", special="mostrar"),
    Command("voz", "/sin ocultar", "lo mismo que /mostrar", "/sin ocultar", special="sin_ocultar"),

    Command("afecto", "/afecto on",
            "estima en local cómo te sientes y ajusta el tono (simulación; nunca sale); /afecto off lo apaga",
            "/afecto on", phrase="activa el afecto", aliases=("activa el afecto",)),
    Command("afecto", "/afecto off", "deja de estimar tu estado", "/afecto off", phrase="desactiva el afecto",
            aliases=("desactiva el afecto",)),
    Command("afecto", "/estado",
            "lo que Asia cree de tu estado (una hipótesis); corrígela con \"no, solo estoy concentrado\"",
            "/estado", phrase="muestra el estado", aliases=("muestra el estado",)),
    Command("afecto", "/afecto borrar", "borra la estimación guardada", "/afecto borrar", phrase="borra el estado",
            aliases=("borra el estado",)),

    Command("salir", "/opciones", "esta lista", "/opciones", special="opciones"),
    Command("salir", "/salir", "cierra Asia", "/salir", special="salir", aliases=("salir", "exit", "quit")),
]

GROUPS = list(dict.fromkeys(c.group for c in COMMANDS))

# Asia 2.0 (flag asia_2_0): no están en COMMANDS, así que sin el flag son un comando desconocido y /opciones no
# cambia. Nombre -> método de Brain (core/actions/comandos_2_0.py).
COMMANDS_2_0 = {
    "/permisos": "run_comandos2",
    "/deshacer": "run_comandos2",
    "/mcp": "run_comandos2",
    "/laboratorio": "run_comandos2",
    "/m": "run_comandos2",
    "/delegar": "run_comandos2",
    "/gastos": "run_gastos",
    "/wikipedia": "run_wikipedia",
    "/saber": "run_saber",
    "/arnes": "run_arnes",
    "/aprender": "run_aprender",
    "/aprendido": "run_aprender",
    "/programar": "run_programar",
    "/programados": "run_programar",
    "/desprogramar": "run_programar",
}
HELP_2_0 = [
    ("/permisos", "modo, reglas y permisos dados; /permisos log [hoy], /permisos revocar <n>|sesion"),
    ("/deshacer [n]", "revierte las n últimas acciones reversibles de la sesión"),
    ("/mcp", "servidores MCP permitidos; /mcp listar, /mcp leer y /mcp usar"),
    ("/laboratorio [repo]", "corre los analizadores instalados sobre un repo de tu lista"),
    ("/m plan|hacer|retomar|estado", "el agente M: planea, o hace la tarea en un sandbox y te propone el diff; "
                                     "pregunta antes de cada pytest"),
    ("/delegar <tarea>", "Claude Code hace la tarea en una rama aparte; sale a Anthropic, pregunta cada vez y "
                         "no fusiona"),
    ("/gastos", "lo gastado hoy y en el mes, y los topes"),
    ("/wikipedia sesion|no", "deja que Asia consulte Wikipedia (es, en) sin volver a preguntar hasta que cierres Asia, o lo quita"),
    ("/saber", "base de conocimiento local: /saber agregar|buscar|fuentes|quitar|reindexar"),
    ("/arnes", "ediciones verificadas y reversibles: /arnes verificar|aplicar|contexto"),
    ("/aprendido", "lo aprendido de la web (o \"qué aprendiste hoy\"): ver, aceptar, rechazar, borrar, exportar"),
    ("/aprender auto on|off", "modo autónomo del aprendizaje en esta sesión"),
    ("/programar <cuándo>: <texto>", "un recordatorio; /programados los lista y /desprogramar <id> quita uno"),
]


def name_2_0(text) -> str | None:
    """La primera palabra de text si es un comando de 2.0."""
    words = (text or "").strip().split(maxsplit=1)
    name = words[0].lower() if words else ""
    return name if name in COMMANDS_2_0 else None


@dataclass
class Resolved:
    command: Command | None = None
    arg: str = ""
    unknown: str | None = None

    @property
    def phrase(self):
        return self.command.phrase.format(arg=self.arg) if self.command and self.command.phrase else None


def head(command: Command) -> str:
    """"/modelo <dominio o nombre>" -> "/modelo"."""
    return command.slash.split(f" {ARG}")[0]


INVISIBLE = re.compile("[\u200b-\u200f\u2060\ufeff]")


def resolve(text: str):
    """Resolved si text es un comando "/", None si no lo es."""
    # Caracteres invisibles que llegan al pegar ("/silencio" + U+200B no se reconocía).
    stripped = INVISIBLE.sub("", text or "").strip()

    if not stripped.startswith("/") or "\n" in stripped:
        return None

    first = stripped.split()[0]

    # "/home/x/a.py" o "/c:\\..." es una ruta, no un comando.
    if "/" in first[1:] or "\\" in first or "." in first:
        return None

    normalized = command_text(stripped)
    commands = [c for c in COMMANDS if not c.syntax]

    for command in commands:
        if ARG not in command.slash and normalized == command_text(command.slash):
            return Resolved(command)

    for command in commands:
        if ARG in command.slash:
            prefix = command_text(head(command))

            # "/hecho" sin argumento: lo explica su acción ("/pegar", el launcher).
            if normalized == prefix and (command.action or command.special):
                return Resolved(command)

            if normalized.startswith(prefix + " "):
                # El argumento se toma del texto original (puede llevar mayúsculas).
                words = len(prefix.split())
                return Resolved(command, " ".join(stripped.split()[words:]))

    return Resolved(unknown=first)


def takes_no_argument(name: str) -> bool:
    """True si name es un comando que existe y va solo: "/silencio ahora" no lo cumple."""
    written = command_text(name)
    return any(not c.syntax and ARG not in c.slash and command_text(c.slash) == written for c in COMMANDS)


def unknown_message(name: str) -> str:
    if takes_no_argument(name):
        return f"{name.lower()} va solo, sin nada detrás: escríbelo así."

    return f"No conozco el comando {name}. Escribe /opciones para ver los comandos."


def launcher_argument(text: str, name: str):
    """Lo que va tras un comando del launcher con argumento ("/pegar qué dice"); None si no es ese comando."""
    resolved = resolve(text)
    return resolved.arg if resolved and resolved.command is not None and resolved.command.special == name else None


def is_launcher_command(text: str, name: str) -> bool:
    """True si text es "/salir" o uno de sus alias (lo mismo para "carpeta")."""
    command = next(c for c in COMMANDS if c.special == name)
    resolved = resolve(text)

    if resolved and resolved.command is command:
        return True

    return command_text(text) in {command_text(a) for a in command.aliases}


def looks_like_exit(text: str) -> bool:
    """"salior", "slir", "/salr": una sola palabra casi igual a salir (o a un alias), sin serlo."""
    import difflib

    word = command_text(text).lstrip("/")

    if not word or " " in word or is_launcher_command(text, "salir"):
        return False

    command = next(c for c in COMMANDS if c.special == "salir")
    names = {command_text(a) for a in command.aliases} | {command_text(command.slash).lstrip("/")}
    return any(difflib.SequenceMatcher(None, word, name).ratio() >= 0.75 for name in names)


def options_text(two=False) -> str:
    """La lista por grupos, con un ejemplo de cada comando. two (flag asia_2_0): también los de 2.0."""
    lines = [
        "Comandos de sesión (empiezan con /; las frases entre paréntesis también valen).",
        "Lo que cambian dura solo la sesión; no se escribe en settings.json.",
    ]

    for group in GROUPS:
        lines.append(f"\n{group}:")

        for command in (c for c in COMMANDS if c.group == group):
            aliases = f' (también: {", ".join(chr(34) + a + chr(34) for a in command.aliases)})' if command.aliases else ""
            lines.append(f"  {command.slash}  {command.description}{aliases}")
            lines.append(f"      ej.: {command.example}")

    if two:
        lines.append("\nAsia 2.0 (también \"deshaz eso\" y \"qué has hecho hoy\"):")
        lines += [f"  {slash}  {description}" for slash, description in HELP_2_0]

    return "\n".join(lines)
