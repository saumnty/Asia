"""Lo de core/x2 conectado a Brain, solo con asia_2_x.

Proveedores: al aprender de la web, el modelo local de siempre sigue primero; Gemini entra de respaldo SOLO si lo
pides en tu settings.json ("proveedores_2x": {"externos": ["gemini"]}), con el tope de 5 USD/mes y preguntando cada
envío. Sin esa clave no cambia nada. /m no se engancha: el código no sale de esta máquina (core/maraton/modelo.py).
"""
from pathlib import Path

from providers.capa import GeminiAdaptador, Proveedor, RegistroGastos

from core import flag_2x
from core.gastos.libro import LibroGastos
from core.permissions import puente
from core.session import Session
from core.provenance import current_fragments
from core.x2 import animo
from core.x2 import aparatos
from core.x2 import auditoria_cli
from core.x2 import avisos
from core.x2 import bolsa
from core.x2 import bots_reunion
from core.x2 import escritorio
from core.x2 import cifrado_cmd
from core.x2 import cli_anything
from core.x2 import providers_open
from core.x2 import comandos
from core.x2 import comun
from core.x2 import debate
from core.x2 import dispositivos
from core.x2 import equipos
from core.x2 import escritorio_aislado
from core.x2 import imagen
from core.x2 import modo_codigo
from core.x2.lab import comando as laboratorio_estatico
from core.x2 import maestro
from core.x2 import mcp_catalogo
from core.x2 import mcp_pc
from core.x2 import modelos
from core.x2 import niveles
from core.x2 import pantalla_compartida as pantalla
from core.x2 import proveedores as pv
from core.x2 import tareas
from core.x2 import voz_fondo
from core.x2 import voz_manos

CLAVE = "proveedores_2x"
EXTERNOS = {"gemini": GeminiAdaptador}
TOKENS_EXTRACCION = 1024
# USD por millón de tokens (estimados): sin tarifa la capa apunta 0 USD y el tope no cortaría nunca. Sin verificar contra
# el precio actual: el recuento es una estimación, no la factura.
TARIFAS = {"gemini": {"entrada": 0.30, "salida": 2.50}}
SEGUNDOS = 600          # un 7B en frío puede tardar: que la lentitud local no mande fuera


class LocalExtraccion(Proveedor):
    """El modelo de código en tu Ollama, el mismo que sin la capa."""
    nombre, local = "ollama", True

    def __init__(self, chat):
        self.chat = chat

    def completar(self, mensajes, **opciones) -> str:
        return self.chat(mensajes[-1]["content"])


def externos_pedidos(settings) -> list:
    config = settings.get(CLAVE) if flag_2x.activo(settings) else None
    pedidos = config.get("externos") if isinstance(config, dict) else None
    return [n for n in pedidos if n in EXTERNOS] if isinstance(pedidos, list) else []


def proveedores(brain, engine, ask, externos=None, chat_local=None, registro=None) -> bool:
    """Engancha (o desengancha) la capa para la extracción de afirmaciones. True si quedó puesta.
    `externos`, `chat_local` y `registro` se inyectan en las pruebas."""
    if getattr(brain, "completador_2x", None) is not None:           # lo puesto antes, con otro motor o ajustes
        brain.extraction_chat_factory = None
        brain.completador_2x = None

    nombres = externos_pedidos(brain.settings)
    if not nombres or getattr(brain, "extraction_chat_factory", None) is not None:
        return False

    if chat_local is None:
        from core.maraton.modelo import ChatLocal, ModeloNoLocal

        try:
            chat_local = ChatLocal(brain.settings, max_tokens=TOKENS_EXTRACCION)
        except ModeloNoLocal:
            return False                                    # como sin la capa: no se aprende de las páginas

    quien = lambda: pv.nombres_del_usuario(brain)                  # tu nombre no sale a ningún externo
    externos = externos if externos is not None else [pv.SinNombre(EXTERNOS[n](), quien) for n in nombres]
    registro = registro or RegistroGastos(libro=LibroGastos.desde_config({"gastos": brain.settings.get("gastos")}))
    config = {"cadenas": {"general": ["ollama", *nombres]}, "timeout": SEGUNDOS, "tarifas": TARIFAS}
    completador = pv.crear(brain.settings, engine, [LocalExtraccion(chat_local), *externos], config, registro)

    return pv.enganchar(brain, completador, ask)


ORDEN_NIVEL_2 = ("openrouter", "gemini-cli", "gemini")        # primero lo gratis sin cuenta tuya, luego tu plan, luego la API gratis


def pide(settings, nombre) -> bool:
    """El nombre está en settings["proveedores_2x"]["externos"] (con asia_2_x encendido)."""
    config = settings.get(CLAVE) if flag_2x.activo(settings) else None
    pedidos = config.get("externos") if isinstance(config, dict) else None
    return isinstance(pedidos, list) and nombre in pedidos


def niveles_2(brain, externos=None, openrouter=None, gemini_cli=None) -> bool:
    """El cliente del nivel 2 de /preguntar y /subir, en este orden y solo los que pediste en settings: OpenRouter :free → Gemini CLI
    → Gemini API gratis. Cada uno con tu nombre tapado y pidiendo su propio «sí». Gemini CLI está cerrado (gc.ABIERTO): si lo pediste,
    en su lugar va la API de AI Studio. Sin ninguno (o sin su clave o sesión) el nivel 2 queda sin cliente y no sale nada. `externos`, `openrouter` y `gemini_cli`
    se inyectan en las pruebas. Con uno solo, el cliente es ese; con varios, una lista en orden."""
    from core.x2 import gemini_cli as gc
    from core.x2 import openrouter_real

    pedidos = externos if externos is not None else [EXTERNOS[n]() for n in externos_pedidos(brain.settings)]
    nombres = lambda: pv.nombres_del_usuario(brain)
    cadena = {}

    if pide(brain.settings, "openrouter") or openrouter is not None:
        cadena["openrouter"] = openrouter or openrouter_real.ProveedorOpenRouter(brain.settings, nombres=nombres)

    if gemini_cli is not None or (gc.ABIERTO and pide(brain.settings, "gemini-cli")):
        cadena["gemini-cli"] = gemini_cli or gc.GeminiCli(brain.settings, nombres)

    gemini = next((p for p in pedidos if p.nombre == "gemini"), None)

    if gemini is None and not gc.ABIERTO and pide(brain.settings, "gemini-cli"):
        gemini = EXTERNOS["gemini"]()                   # el respaldo de Gemini CLI: AI Studio con GEMINI_API_KEY, con tu «sí»

    if gemini is not None:
        cadena["gemini"] = gemini

    lista = [pv.SinNombre(cadena[n], nombres) for n in ORDEN_NIVEL_2 if n in cadena]

    if not lista:
        return False

    brain.cliente_nivel2 = lista[0] if len(lista) == 1 else lista
    return True


def pide_claude(settings) -> bool:
    """«claude» en settings["proveedores_2x"]["externos"]: tu plan de Claude Code, en modo solo respuesta (no la API)."""
    config = settings.get(CLAVE) if flag_2x.activo(settings) else None
    pedidos = config.get("externos") if isinstance(config, dict) else None
    return isinstance(pedidos, list) and "claude" in pedidos


def niveles_3(brain, cliente=None) -> bool:
    """El cliente de Claude (nivel 3 y lo sensible y difícil): tu plan por el runner de /delegar, sin herramientas ni repo
    (core/x2/claude_delegado.py). Solo si lo pediste con «claude» en proveedores_2x.externos. `cliente` se inyecta en las pruebas."""
    if not pide_claude(brain.settings):
        return False

    from core.x2.claude_delegado import ClaudeSoloRespuesta

    brain.cliente_nivel3 = cliente or ClaudeSoloRespuesta(brain.settings, lambda: pv.nombres_del_usuario(brain))
    return True


def arrancar(brain) -> str | None:
    """Lo llama el launcher al arrancar el modo interactivo (con asia_2_x). Sin proveedores pedidos no crea nada, ni
    siquiera el motor. Devuelve un aviso si no pudo; si todo va bien, None."""
    if not externos_pedidos(brain.settings) and not pide_claude(brain.settings) \
            and not any(pide(brain.settings, n) for n in ("openrouter", "gemini-cli")):
        return None

    try:
        sesion = brain.sesion_permisos()
        proveedores(brain, sesion.motor(), sesion.ask)
        niveles_2(brain)
        niveles_3(brain)
    except (ValueError, KeyError, TypeError, OSError) as error:
        return f"No enganché los proveedores de 2.x ({type(error).__name__}): sigue el modelo local."

    return None


# ------------------------------------------------------------ comandos

USO_AUDITAR = "Uso: /auditar <carpeta de un CLI o repo>. Solo lee; no ejecuta ni instala nada."
SIN_REUNION = "No veo ninguna reunión abierta (Zoom, Teams o Meet)."


# "/nombre resto" -> fn(brain, resto, engine, ask); /reunion y /auditar van aparte.
OTROS = {"/skills": comandos.comando_skills, "/vigia": comandos.comando_vigia, "/reversa": comandos.comando_reversa,
         "/modelos": modelos.comando_modelos, "/cli": cli_anything.comando_cli, "/proveedores": providers_open.comando_proveedores, "/bots": bots_reunion.comando_bots, "/codigo": modo_codigo.comando_codigo, "/escritorio": escritorio.comando_escritorio,
         "/servidor": escritorio.comando_servidor, "/forma": escritorio.comando_forma, "/avisos": avisos.comando_avisos,
         "/imagen": imagen.comando_imagen, "/dispositivos": dispositivos.comando_dispositivos,
         "/preguntar": niveles.comando_preguntar, "/subir": niveles.comando_subir, "/debate": debate.comando_debate,
         "/maestro": maestro.comando_maestro, "/transmitir": aparatos.comando_transmitir,
         "/tv": aparatos.comando_tv, "/despertar": aparatos.comando_despertar, "/animo": animo.comando_animo,
         "/conversacion": voz_manos.comando_conversacion, "/pulsar": voz_manos.comando_pulsar,
         "/cifra": cifrado_cmd.comando_cifra, "/descifra": cifrado_cmd.comando_descifra, "/llavero": cifrado_cmd.comando_llavero,
         "/pc": mcp_pc.comando_pc, "/bolsa": bolsa.comando_bolsa,
         "/catalogo": mcp_catalogo.comando_catalogo,
         "/aislado": escritorio_aislado.comando_aislado,
         "/equipos": equipos.comando_equipos,
         "/fondo": voz_fondo.comando_fondo}
# "/buscar --web …" es de 2.x; "/buscar …" sigue siendo la biblioteca (core/commands.py).
BUSCAR_WEB = "--web"


# ------------------------------------------------------------ el nivel por tipo de tarea, desde los manejadores de Brain

def etiquetas_de_accion(accion, params) -> tuple:
    """De dónde viene lo que trabaja un manejador (las etiquetas que mira la jerarquía): lo tecleado es «usuario»; lo que toca
    archivos o el proyecto suma «archivo»; la memoria es «memoria» (no sale nunca). Solo `generate_code` es código sin archivos."""
    tipo = tareas.tipo_de(accion)

    if tipo == "memoria":
        return ("memoria",)

    ajenas = tareas.etiquetas_de(current_fragments()) - {"usuario"}         # lo pegado, un correo o una web no son «usuario»

    toca_archivos = tipo in ("archivos", "resumen_propio") or (tipo == "codigo" and accion != "generate_code") \
        or any(isinstance(params, dict) and params.get(k) for k in ("file_path", "folder", "path"))
    return ("usuario", *(["archivo"] if toca_archivos else []), *sorted(ajenas))


def por_niveles(brain, accion, texto, params, ejecutar):
    """Lo que Brain llama en CADA manejador (Brain.llamar_manejador). Con asia_2_x: elige el tipo y el techo con core/x2/tareas.py
    (queda en `brain.plan_2x`) y corre el manejador de siempre en tu modelo local, que es el nivel 1. Solo si el manejador
    devuelve una cadena VACÍA (la señal medible de fallo; `None` es «charla» y no sube) y la tarea puede salir, se pasa por
    el Escalador de core/x2/niveles.py: Gemini/Claude con tu «sí», o Claude con tu «sí» (también si es sensible y difícil). Nunca sale
    contenido de archivos ni del proyecto por aquí (el manejador solo manda lo que tecleaste). Sin asia_2_x: `ejecutar()` tal cual."""
    settings = getattr(brain, "settings", None)

    if not flag_2x.activo(settings):
        return ejecutar()

    etiquetas = etiquetas_de_accion(accion, params)
    modo = "local" if comun.modo(settings) == "local" else "normal"
    brain.plan_2x = tareas.planear(accion, etiquetas=etiquetas, texto=texto, modo=modo)
    resultado = ejecutar()

    if not isinstance(resultado, str) or resultado.strip() or set(etiquetas) != {"usuario"} \
            or getattr(brain, "silent", False):                     # en silencio (reunión) no sube nada
        return resultado

    plan = tareas.planear(accion, etiquetas=etiquetas, texto=texto, modo=modo, local_fallo=True)
    brain.plan_2x = plan

    if len(plan.niveles) == 1 and not plan.claude_directo:
        return resultado

    if getattr(brain, "cliente_nivel2", None) is None and getattr(brain, "cliente_nivel3", None) is None:
        return resultado                                    # nadie a quien subir: como sin la jerarquía

    def subir(engine, ask):
        escalador = niveles.Escalador(settings, engine, lambda _: "", getattr(brain, "cliente_nivel2", None),
                                      getattr(brain, "cliente_nivel3", None), getattr(brain, "registro_2x", None),
                                      nombres=lambda: pv.nombres_del_usuario(brain), ejemplos=niveles._ejemplos(brain))
        dado = escalador.responder(plan.tipo, texto, etiquetas=etiquetas, ask=ask)
        brain.ultimo_nivel_2x = dado.nivel
        if dado.nivel == 3 and "con tu sí" in dado.motivo:
            return f"{dado.texto}\n(Esto lo respondió Claude con tu sí, por ser sensible y difícil; quedó en la bitácora.)"

        return dado.texto if dado.nivel else (dado.motivo or resultado)

    return _con_motor(brain, "nivel", subir)


def avisos_tick(brain) -> list:
    """Duet: lo que toque de los vigías de búsqueda (core/x2/avisos.py); [] sin asia_2_x. Desde el hilo del
    launcher: su propio motor, sin nadie presente."""
    if not flag_2x.activo(getattr(brain, "settings", None)):
        return []

    duet = getattr(brain, "duet", None)

    if duet is None:
        engine = puente.motor(brain.settings)
        engine.attended = False
        duet = brain.duet = avisos.crear_duet(brain, engine)

    avisos_nuevos = duet.tick()
    escritorio.publicar_avisos(avisos_nuevos if isinstance(avisos_nuevos, list) else [])
    return avisos_nuevos


def _es_orden_de_asia(brain, texto) -> bool:
    """Frases fijas de Asia («modo local», «confirmar cambio», «deshaz eso»…): nunca se las queda un bot."""
    from core.actions.confidential import confidential_command
    from core.actions.models import model_command
    from core.actions.sandbox import RUN_CANCEL_PHRASES, RUN_CONFIRM_PHRASES, normalized_command
    from core.actions.voice import voice_command
    from core.brain import SHORTCUT_ACTIONS

    frase = normalized_command(texto)

    return bool(frase in SHORTCUT_ACTIONS or frase in RUN_CONFIRM_PHRASES or frase in RUN_CANCEL_PHRASES
                or confidential_command(texto) or voice_command(texto) or model_command(texto)
                or puente.pide_deshacer(texto, getattr(brain, "settings", None)))


def charla_bot(brain, text) -> str | None:
    """Con una charla abierta por «/bots hablar», lo que escribes sin «/» le llega a ese bot; None si no aplica. Cualquier
    otro comando «/» (o «fin») la cierra."""
    texto = str(text or "").strip()

    if not texto or not flag_2x.activo(getattr(brain, "settings", None)) or bots_reunion.charla_abierta(brain) is None:
        return None

    if texto.startswith("/"):
        if texto.split()[0].lower() != "/bots":
            brain.charla_bot_2x = None

        return None

    if bots_reunion.SALIR_CHARLA.match(texto):
        return bots_reunion.cerrar_charla(brain)

    if _es_orden_de_asia(brain, texto):
        brain.charla_bot_2x = None
        return None

    return _con_motor(brain, "bots", lambda engine, ask: bots_reunion.seguir(brain, texto, engine, ask))


def documento(brain, text) -> str | None:
    """«Crea un Excel con…»: un archivo nuevo en data/documentos/ con los escritores de 2.x (core/x2/documentos.py).
    None si el mensaje no lo pide o el flag está apagado."""
    from core.x2 import documentos

    pedido = documentos.entender(text) if flag_2x.activo(getattr(brain, "settings", None)) else None

    if pedido is None:
        return None

    return _con_motor(brain, "documento", lambda engine, ask: documentos.crear(brain, pedido, engine, ask))


def crear_preguntando(brain, params) -> str | None:
    """create_file pedido en la charla: «¿Creo el archivo…?» antes de escribir. None si no toca preguntar aquí (la ruta ya
    existe o sale de tu carpeta: la herramienta lo deja como cambio pendiente de «confirmar cambio», que ya pregunta)."""
    dicho = params.get("file_path") if isinstance(params, dict) else None

    if not isinstance(dicho, str) or not dicho.strip():
        return None

    base = Session.get_user_cwd()
    ruta = Path(dicho) if Path(dicho).is_absolute() else base / dicho

    if ruta.exists() or not ruta.resolve().is_relative_to(Path(base).resolve()):
        return None

    def preguntar(engine, ask):
        paso = comun.confirmar(brain.settings, engine, "documento", "crear", str(dicho),
                               f"¿Creo el archivo {dicho}?", "Un archivo nuevo en tu carpeta: no pisa ninguno.", ask)

        if not paso:
            return "No: " + (paso.motivo or "sin tu «sí»") + ". No creé ningún archivo."

        return brain.tool_registry.execute("create_file", **params)

    return _con_motor(brain, "documento", preguntar)


def codigo(brain, text) -> str | None:
    """Con una sesión de /codigo abierta (y sin pausar), lo que escribes sin «/» es un pedido de código; None si no aplica."""
    texto = str(text or "").strip()

    if not texto or texto.startswith("/") or not modo_codigo.activo(getattr(brain, "settings", None)):
        return None

    return _con_motor(brain, "codigo", lambda engine, ask: modo_codigo.pedido_en_modo(brain, texto, engine, ask))


def comando(brain, text) -> str | None:
    """Los "/" de 2.x, solo con asia_2_x; None si el texto no es de aquí."""
    # «encripta C:\\a.txt», «descifra …»: frases fijas, sin modelo; solo con el flag (como los "/").
    if flag_2x.activo(getattr(brain, "settings", None)) and (frase := cifrado_cmd.entender(text)) is not None:
        text = frase

    if flag_2x.activo(getattr(brain, "settings", None)) and (sin_barra := animo.sin_barra(text)) is not None:
        return sin_barra

    palabras = str(text or "").strip().split(maxsplit=1)
    nombre = palabras[0].lower() if palabras else ""

    if nombre not in ("/reunion", "/auditar", "/buscar", "/laboratorio", *OTROS) \
            or not flag_2x.activo(getattr(brain, "settings", None)):
        return None

    if nombre == "/laboratorio":            # solo binario|apk|firmware|…; lo demás es el /laboratorio de repos de 2.0
        resto = palabras[1].strip() if len(palabras) > 1 else ""

        if not laboratorio_estatico.es_subcomando(resto):
            return None

        return _con_motor(brain, "laboratorio", lambda engine, ask: laboratorio_estatico.manejar(brain, resto, engine, ask))

    if nombre == "/buscar":
        resto = palabras[1].split(maxsplit=1) if len(palabras) > 1 else []

        if not resto or resto[0].lower() != BUSCAR_WEB:
            return None                     # la biblioteca, como siempre

        pregunta = resto[1].strip() if len(resto) > 1 else ""
        return _con_motor(brain, "buscar", lambda engine, ask: comandos.comando_buscar_web(brain, pregunta, engine, ask))

    if nombre in OTROS:
        resto = palabras[1].strip() if len(palabras) > 1 else ""
        return _con_motor(brain, nombre[1:], lambda engine, ask: OTROS[nombre](brain, resto, engine, ask))

    if nombre == "/auditar":
        carpeta = palabras[1].strip().strip('"') if len(palabras) > 1 else ""

        if not carpeta:
            return USO_AUDITAR

        return _con_motor(brain, "auditar", lambda engine, ask: auditar(brain, carpeta, engine, ask))

    return _con_motor(brain, "reunion", lambda engine, ask: reunion(brain, engine, ask))


def _con_motor(brain, nombre, fn) -> str:
    try:
        engine = brain.sesion_permisos().motor()
    except (ValueError, KeyError, TypeError) as error:
        return puente.CONFIG_ROTA.format(error=type(error).__name__)

    try:
        return brain.correr_con_permisos(nombre, lambda ask: fn(engine, ask))
    except OSError as error:                        # solo el tipo: el mensaje trae rutas
        return ARCHIVO_FALLA.format(nombre=nombre, error=type(error).__name__)


ARCHIVO_FALLA = ("/{nombre}: no pude leer o escribir un archivo ({error}). Puede que otro programa lo tenga abierto o "
                 "que falten permisos o espacio; revisa con /{nombre} qué quedó guardado.")


def reunion(brain, engine, ask) -> str:
    """Mira las ventanas y PROPONE /silencio. Aquí no se activa nada: lo escribes tú."""
    lector = getattr(brain, "lector_ventanas", None) or pantalla.lector_real()
    vigilante = pantalla.Vigilante(brain.settings, engine, lector, silencio_activo=brain.silent)
    propuestas = vigilante.propuestas(ask)

    if not propuestas:
        return vigilante.motivo or SIN_REUNION

    vistas = " ".join(f"Parece que estás {'compartiendo pantalla' if p.compartiendo else 'en una reunión'} ({p.app})."
                      for p in propuestas)
    return f"{vistas} Si quieres, escribe /silencio (yo no lo activo)."


def auditar(brain, carpeta, engine, ask) -> str:
    """La auditoría estática, en pantalla. No va al historial ni a ningún modelo: los nombres son ajenos."""
    ruta = Path(carpeta).expanduser()
    ruta = ruta if ruta.is_absolute() else Session.get_user_cwd() / ruta
    mcp = brain.settings.get("mcp_servers")
    informe = auditoria_cli.auditar(ruta, brain.settings, engine, ask,
                                    mcp_existentes=list(mcp) if isinstance(mcp, dict) else [])
    texto = auditoria_cli.texto_informe(informe)
    # Sin controles de terminal que vengan en un nombre o en una dependencia.
    return "".join(c for c in texto if c in chr(10) or c.isprintable())
