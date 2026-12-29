"""Mensajes y ayuda de 2.x (flag asia_2_x): «¿Quisiste decir /opciones?» y «/ayuda <comando>».

Todo sale de las tablas de core/commands.py: no llama a ningún modelo ni a la red, no lee nada del usuario y no
cambia ningún permiso. Los comandos de 2.0 solo se mencionan con el flag asia_2_0 encendido (sin él son «desconocidos»).
"""
import difflib
import re

from core import commands as c

PARECIDO = 0.6
MAX_SUGERENCIAS = 3
NOMBRE = re.compile(r"/?[\w .-]{1,40}")


# Los de core/x2/cableado.py: todo este módulo solo se usa con asia_2_x.
DE_2X = (("/reunion", "mira si hay una reunión abierta y propone /silencio (no lo activa)", "/reunion"),
         ("/auditar", "auditoría estática de un CLI o repo; solo lee", "/auditar C:\\ruta\\del\\repo"),
         ("/skills", "lista, audita y aprueba skills (SKILL.md); sus scripts solo corren en un sandbox",
          "/skills auditar planos"),
         ("/cli", "aprueba y llama CLIs de apps sin MCP (CLI-Anything); sin sandbox no corre nada, nunca instala",
          "/cli aprobar C:\\ruta\\del\\cli"),
         ("/proveedores", "lista los proveedores gratis y cuál está activo; claves solo del entorno, simulado sin ellas",
          "/proveedores"),
         ("/bots", "bots con nombre, rol y herramientas limitadas que conversan con tu modelo local; lo que se dicen es dato, no orden",
          "/bots reunion rondas=2 ¿conviene cifrar mis apuntes?"),
         ("/codigo", "sesión persistente de Claude Code sobre un repo tuyo: lo fácil lo hace tu modelo local, lo difícil Claude (con tu sí); ves el diff antes de escribir",
          "/codigo iniciar C:\\ruta\\del\\repo"),
         ("/vigia", "revisa tus repos de archivo y resume lo nuevo; nunca aplica", "/vigia resumen"),
         ("/avisos", "vigías que buscan solos y avisan solo si hay algo nuevo; también clasifica tu correo (simulado)",
          "/avisos crear busca cada día batallas de freestyle cerca de mí y avísame si hay nueva"),
         ("/imagen", "aclara, da contraste, recorta, endereza, quita ruido o amplía una foto (solo Pillow); nunca toca el original",
          "/imagen C:\\fotos\\a.jpg aclarar"),
         ("/dispositivos", "lista tus aparatos de la red y cuáles autorizaste (SOLO DATOS SIMULADOS; no descubre nada real)",
          "/dispositivos listar"),
         ("/cifra", "cifra un archivo o carpeta con tu contraseña (AES-256 + Argon2id); te la pido oculta y el original se queda",
          "/cifra C:\\docs\\factura.pdf"),
         ("/descifra", "abre un .asiacif con tu contraseña y deja el archivo al lado; --recordar prueba hasta 20 que tú escribas",
          "/descifra C:\\docs\\factura.pdf.asiacif"),
         ("/llavero", "tus contraseñas de archivos cifrados bajo una maestra que no se guarda; listar, agregar, olvidar, cerrar",
          "/llavero listar"),
         ("/preguntar", "responde en local y, si falla, propone subir de nivel (siempre con tu sí; nivel 2 en simulado)",
          "/preguntar qué es un espacio de Hilbert"),
         ("/subir", "pides tú subir de nivel; enseña lo que se enviaría y pregunta", "/subir codigo ordena una lista"),
         ("/debate", "tres o cuatro papeles de tu modelo local discuten un problema y un juez elige; decides tú",
          "/debate ¿dónde guardo las copias de mi tesis?"),
         ("/maestro", "correcciones (error → corrección) en tu PC; solo se usan las que apruebes", "/maestro"),
         ("/transmitir", "manda una dirección https de imagen o video a tu TV autorizada (en simulado)",
          "/transmitir tv-sala https://ejemplo.org/foto.jpg"),
         ("/tv", "volumen, pausa e inicio en tu TV autorizada (en simulado)", "/tv tv-sala pausa"),
         ("/despertar", "Wake-on-LAN a una PC anotada, con tu sí (en simulado)", "/despertar pc2"),
         ("/animo", "tu registro de ánimo local (apagado hasta /animo on); sin frases y nunca sale", "/animo 2026-12"),
         ("/conversacion", "tras responder por voz, sigue escuchando unos segundos (sin probar con micrófono)",
          "/conversacion on"),
         ("/pulsar", "pulsar-y-hablar con Ctrl+Espacio (o la tecla que pongas en tecla_hablar_2x); solo con Asia delante; «/pulsar prueba» mide la pulsación y el micrófono", "/pulsar on"),
         ("/buscar --web", "busca en la web y dice si lo respaldan 2 sitios distintos", "/buscar --web quién fue Hermite"),
         ("/reversa", "ingeniería inversa de algo tuyo o con permiso escrito (sin sandbox, solo dice qué correría)",
          "/reversa C:\\ruta\\mi.exe"),
         ("/laboratorio binario", "análisis ESTÁTICO de un .exe/.dll/ELF (también «apk» y «firmware»); nunca lo ejecuta; deja un informe en docs/laboratorio/",
          "/laboratorio binario C:\\ruta\\mi.exe"),
         ("/laboratorio dinamico", "PREPARA un paquete para analizar con Frida dentro de una VM sin red (no ejecuta nada); solo lo tuyo",
          "/laboratorio dinamico C:\\ruta\\mi.exe"),
         ("/pc", "tus carpetas elegidas por MCP: leer es libre; escribir y correr programas de tu lista piden sí (sin pantalla)",
          "/pc listar proyecto"),
         ("/bolsa", "cotizaciones SIMULADAS y cifras de un símbolo; solo asesora, nunca compra ni vende; no es consejo financiero",
          "/bolsa comparar AAPL MSFT"),
         ("/catalogo", "servidores MCP oficiales o verificados (instalación SIMULADA en sandbox, con sí); los demás, con auditoría y sí",
          "/catalogo listar"),
         ("/aislado", "escritorio Linux aislado en contenedor (SIMULADO: no hay Docker ni se ejecuta nada)", "/aislado estado"),
         ("/equipos", "tus otros equipos por un agente (SIMULADO): ver lo que ellos exponen; pedirles algo, siempre con sí",
          "/equipos listar"),
         ("/fondo", "voz en segundo plano con «oye Asia» (SIMULADA: sin micrófono); de fondo nunca se contesta un sí", "/fondo estado"),
         ("/modelos recomendar", "qué modelos locales caben en tu equipo; no descarga nada", "/modelos recomendar code"))


def opciones_2x() -> str:
    """El bloque de /opciones con los comandos de 2.x (los de DE_2X): /debate, /bots, /animo, /maestro, /proveedores… Solo con asia_2_x."""
    lineas = ["\nAsia 2.x (flag asia_2_x; /ayuda <comando> explica uno):"]

    for slash, descripcion, ejemplo in DE_2X:
        lineas += [f"  {slash}  {descripcion}", f"      ej.: {ejemplo}"]

    return "\n".join(lineas)


def _cabezas(dos: bool) -> dict:
    """{«/silencio»: [descripción, ejemplo]} de cada comando visible (los de sintaxis, como @ruta, no)."""
    cabezas = {}

    for comando in c.COMMANDS:
        if not comando.syntax:
            cabezas.setdefault(c.head(comando), (comando.description, comando.example))

    for slash, descripcion, ejemplo in DE_2X:
        cabezas.setdefault(slash, (descripcion, ejemplo))

    if dos:
        for slash, descripcion in c.HELP_2_0:
            cabezas.setdefault(slash.split(" ")[0].split("[")[0], (descripcion, ""))

    return cabezas


def sugerencias(nombre: str, dos: bool = False) -> list:
    """Hasta 3 comandos que se parecen a lo escrito (con la barra)."""
    escrito = str(nombre or "").strip().lower()
    escrito = escrito if escrito.startswith("/") else "/" + escrito

    return difflib.get_close_matches(escrito, list(_cabezas(dos)), n=MAX_SUGERENCIAS, cutoff=PARECIDO)


def desconocido(nombre: str, dos: bool = False) -> str:
    """El mensaje de un comando que no existe, con «¿Quisiste decir…?» si algo se le parece."""
    base = c.unknown_message(nombre)
    parecidos = sugerencias(nombre, dos)

    # Un comando que existe no se sugiere a sí mismo: lo que sobraba era lo de detrás.
    if not parecidos or c.takes_no_argument(nombre):
        return base

    return f"No conozco el comando {nombre}. ¿Quisiste decir {' o '.join(parecidos)}? (/opciones los lista todos)"


def ayuda(texto: str, dos: bool = False) -> str | None:
    """La respuesta de «/ayuda» y «/ayuda <comando>»; None si el texto no es de /ayuda."""
    partes = str(texto or "").strip().split(maxsplit=1)

    if not partes or partes[0].lower() != "/ayuda":
        return None

    pedido = partes[1].strip() if len(partes) > 1 else ""

    if not pedido:
        return "Escribe /ayuda <comando> (por ejemplo /ayuda /silencio) o /opciones para ver todos."

    if not NOMBRE.fullmatch(pedido):
        return "No entiendo ese comando. Escribe /opciones para ver los que hay."

    clave = " ".join(pedido.lower().split())
    clave = clave if clave.startswith("/") else "/" + clave
    cabezas = _cabezas(dos)
    exacto = next((slash for slash in cabezas if slash.lower() == clave), None)

    if exacto is None:
        # «/ayuda sin voz» también vale cuando el comando lleva argumentos: se busca por el principio.
        exacto = next((slash for slash in cabezas if slash.lower().startswith(clave + " ")), None)

    if exacto is None:
        parecidos = sugerencias(clave, dos)
        extra = f" ¿Quisiste decir {' o '.join(parecidos)}?" if parecidos else ""
        return f"No conozco el comando {clave}.{extra} (/opciones los lista todos)"

    descripcion, ejemplo = cabezas[exacto]
    lineas = [f"{exacto}  {descripcion}"]
    lineas += [f"  ej.: {ejemplo}"] if ejemplo else []

    return "\n".join(lineas)
