"""«Crea un Excel con 3 frutas y sus precios» (2.x, flag asia_2_x): la charla escribe un XLSX, DOCX, CSV, Markdown o YAML con
los escritores de core/x2/escritores.py.

- El pedido se reconoce con reglas (un verbo de crear y un formato), sin modelo. Solo entonces el modelo local escribe
  el contenido, en JSON; lo que devuelve es dato: los escritores lo validan y tapan las fórmulas.
- **Pregunta siempre antes** («¿Creo un Excel con lo que pides…?»): crear dentro de tu carpeta de trabajo no preguntaría sola, y un
  archivo nuevo en tu disco es cosa tuya. Sin tu «sí» ni siquiera se llama al modelo.
- **Nunca pisa nada.** El archivo es siempre nuevo en `data/documentos/` (ignorada por git): si el nombre existe,
  `_2`, `_3`… Pasa por el motor de permisos como cualquier escritura (crear), y el modelo no elige la carpeta.
- Sin nadie que conteste lo que el motor preguntaría, se niega. Sin openpyxl o python-docx lo dice (no instala nada).
"""
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from core import flag_2x, paths
from core.secrets_filter import redact
from core.x2 import comun, escritores

CARPETA = paths.DATA_DIR / "documentos"
MAX_INTENTOS_NOMBRE = 99
MAX_PEDIDO = 600
TOKENS = 1500

VERBO = re.compile(r"\b(?:cr[eé]ame|cre[ao]r?|creas|crees|haz(?:me)?|haces|hacer|hagas|genera(?:me|r|s)?|gen[eé]rame|"
                   r"prepara(?:me|r|s)?|prep[aá]rame|arma(?:me|r|s)?|[aá]rmame|escr[ií]be(?:me)?|redacta(?:me|r|s)?|red[aá]ctame|"
                   r"elabora(?:me|r|s)?|elab[oó]rame)(?!\w)", re.IGNORECASE)
# «quiero un YAML», «necesito un archivo de Excel»: pide uno, pegado al formato («necesito ayuda con un Excel» no).
DESEO = (r"\b(?:quiero|quisiera|necesito)\s+(?:que\s+me\s+(?:hagas|crees|generes)\s+)?(?:un|una)\s+"
         r"(?:(?:archivo|fichero|documento|hoja)\s+)?(?:nuevo\s+)?(?:(?:de|en)\s+)?")
# «¿Puedes crear un Excel…?», «¿me haces un Word?»: es un pedido aunque lleve signos de pregunta.
CORTESIA = re.compile(r"^\W*(?:oye\s+|asia\W+)?(?:(?:me\s+)?(?:puedes|podr[ií]as)\b|me\s+(?:creas|haces|generas|preparas|armas)\b)",
                      re.IGNORECASE)
# «haz un resumen del Word», «corrige el Word»: se habla de un archivo que ya existe, no se pide uno nuevo.
BLOQUEA = re.compile(r"\b(?:resum\w*|del|desde|sobre|traduc\w*|corrig\w*|revis\w*|lee|abre|abrir|explic\w*|"
                     r"cuenta|dime|que|en\s+(?:el|la|mi|tu))\b", re.IGNORECASE)
# Preguntas («¿cómo creo un Excel?») y órdenes que no piden un archivo nuevo («haz que el Excel se abra»).
PREGUNTA = re.compile(r"[¿?]|\bc[oó]mo\b|\ben\s+(?:python|java\w*|c\+\+|vba)\b|\bmacros?\b", re.IGNORECASE)
FORMATOS = (
    ("xlsx", re.compile(r"\b(?:excel|xlsx|hoja\s+de\s+c[aá]lculo|hoja\s+de\s+excel)\b", re.IGNORECASE)),
    ("docx", re.compile(r"\b(?:word|docx|documento\s+de\s+word)\b", re.IGNORECASE)),
    ("csv", re.compile(r"\bcsv\b", re.IGNORECASE)),
    ("markdown", re.compile(r"\b(?:markdown|md)\b", re.IGNORECASE)),
    ("yaml", re.compile(r"\b(?:yaml|yml)\b", re.IGNORECASE)),
)
EXTENSION = {"xlsx": ".xlsx", "docx": ".docx", "csv": ".csv", "markdown": ".md", "yaml": ".yaml"}
NOMBRE_FORMATO = {"xlsx": "Excel", "docx": "Word", "csv": "CSV", "markdown": "Markdown", "yaml": "YAML"}

FORMA_FILAS = ('Responde SOLO un objeto JSON con esta forma: {"filas": [["Fruta", "Precio"], ["Manzana", 25]]}. '
               "Ese ejemplo es solo de forma: escribe lo que pide el usuario. La primera fila son los encabezados; los "
               "números van como números, sin signo de moneda.")
FORMA_BLOQUES = ('Responde SOLO un objeto JSON con esta forma: {"bloques": [["parrafo", "Texto."], ["lista", ["uno", "dos"]], '
                 '["tabla", [["Fruta", "Precio"], ["Manzana", "25"]]]]}. Ese ejemplo es solo de forma: escribe lo que pide '
                 "el usuario, nada más (si pide un párrafo, un solo bloque «parrafo»; sin listas ni tablas que no pida). "
                 "Tipos de bloque: titulo (así: [\"titulo\", 1, \"texto\"], nivel 1 a 3), parrafo, lista y tabla. Pon un título "
                 "solo si el usuario lo pide o el documento es largo, y nunca un encabezado genérico como «Título».")
FORMA_DATOS = ('Responde SOLO un objeto JSON con esta forma: {"datos": {"nombre": "Asia", "version": 2}}. Ese ejemplo es solo de forma: '
               "escribe las claves y valores que pide el usuario (las claves que nombre, y solo esas). Sin listas ni textos fuera del JSON.")
ESQUEMA = {"xlsx": FORMA_FILAS, "csv": FORMA_FILAS, "docx": FORMA_BLOQUES, "markdown": FORMA_BLOQUES, "yaml": FORMA_DATOS}
# Encabezados de plantilla que un modelo pequeño deja tal cual (se quitan; no son contenido).
TITULOS_GENERICOS = frozenset({"titulo", "titulo del documento", "titulo aqui", "encabezado", "title", "heading", "subtitulo"})
SIN_MODELO = "No pude escribir el contenido con el modelo local ({motivo}). No creé nada."
CONTENIDO_MALO = "El modelo local no devolvió algo que pueda guardar como {formato}. No creé nada; prueba de nuevo."


# «no hagas un Word», «no me crees…»: se pide justo lo contrario.
NEGADO = re.compile(r"\bno\s+(?:(?:me|lo|la|te)\s+)?$", re.IGNORECASE)


@dataclass
class Pedido:
    formato: str
    texto: str
    nombre: str = ""          # sacado del pedido, no del modelo (un modelo pequeño copia el nombre del ejemplo)


# «crea un archivo config.yaml»: el formato va en el nombre (sin carpetas: una ruta la atiende la herramienta de archivos).
ARCHIVO = re.compile(r"(?<![\w\\/.])([\w-]{1,40})?\.(xlsx|docx|csv|md|markdown|yaml|yml)(?![\w.])", re.IGNORECASE)
POR_EXTENSION = {"xlsx": "xlsx", "docx": "docx", "csv": "csv", "md": "markdown", "markdown": "markdown", "yaml": "yaml", "yml": "yaml"}


def entender(texto) -> Pedido | None:
    """El formato pedido si el mensaje es «crea/haz/genera… un Excel/Word/CSV/Markdown …»; si no, None. «Abre el
    Excel» o «¿qué es un CSV?» no cuentan: hace falta el verbo de crear."""
    plano = " ".join(str(texto or "").split())

    if not plano or len(plano) > MAX_PEDIDO or plano.startswith("/"):
        return None

    if CORTESIA.search(plano):
        limpio = plano.strip("¿? ")
    else:
        limpio = plano

    if PREGUNTA.search(limpio) or not (VERBO.search(limpio) or re.search(DESEO, limpio, re.IGNORECASE)):
        return None

    for formato, patron in FORMATOS:
        # El verbo y el formato, con a lo sumo cuatro palabras entre ellos («crea un archivo nuevo de Excel»).
        for union in (re.search(VERBO.pattern + r"((?:\s+[\wáéíóúñü]+){0,4}?)\s+(?:\.)?" + patron.pattern, limpio, re.IGNORECASE),
                      re.search(DESEO + "()" + patron.pattern, limpio, re.IGNORECASE)):
            if union and not BLOQUEA.search(union[1]) and not NEGADO.search(limpio[:union.start()]):
                return Pedido(formato, plano, nombre_del_pedido(limpio[union.end():]))

    union = re.search(r"(?:" + VERBO.pattern + "|" + DESEO + r")((?:\s+[\wáéíóúñü]+){0,4}?)\s*" + ARCHIVO.pattern, limpio, re.IGNORECASE)

    if union and not BLOQUEA.search(union[1]) and not NEGADO.search(limpio[:union.start()]) \
            and not re.search(r"\b(?:en|para|commit|cambios?)\b", union[1], re.IGNORECASE):
        return Pedido(POR_EXTENSION[union[3].lower()], plano, nombre_seguro(union[2], ""))

    return None


PALABRAS_VACIAS = frozenset({"un", "una", "unos", "unas", "el", "la", "los", "las", "con", "que", "tenga", "diga", "me"})


def nombre_del_pedido(resto: str) -> str:
    """Un nombre de archivo con lo que sigue al formato («un párrafo sobre Asia» → parrafo_sobre_asia); "" si no queda nada."""
    palabras = [w for w in re.findall(r"[\wáéíóúñü]+", resto.lower()) if w not in PALABRAS_VACIAS]
    return nombre_seguro("_".join(palabras[:6]), "")


def _sin_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def nombre_seguro(nombre, defecto: str) -> str:
    """Un nombre de archivo corriente: letras ASCII, números y guiones bajos, hasta 40. El modelo no escribe rutas."""
    limpio = re.sub(r"[^a-z0-9]+", "_", _sin_acentos(str(nombre or "")).lower()).strip("_")[:40].strip("_")
    return defecto if limpio.upper() in escritores.RESERVADOS else limpio or defecto


def ruta_libre(carpeta: Path, base: str, extension: str) -> Path | None:
    """`base.ext`, o `base_2.ext`, `base_3.ext`… el primero que no existe. None si pasan de MAX_INTENTOS_NOMBRE."""
    for n in range(1, MAX_INTENTOS_NOMBRE + 1):
        ruta = carpeta / (f"{base}{extension}" if n == 1 else f"{base}_{n}{extension}")

        if not ruta.exists() and not ruta.is_symlink():
            return ruta

    return None


def _json(texto):
    texto = str(texto or "")
    inicio, fin = texto.find("{"), texto.rfind("}")

    try:
        dato = json.loads(texto[inicio:fin + 1]) if 0 <= inicio < fin else None
    except (ValueError, RecursionError):
        return None

    return dato if isinstance(dato, dict) else None


def _titulo_generico(bloque) -> bool:
    """Un bloque «titulo» cuyo texto es un rótulo de plantilla («Título»): no se escribe."""
    if not isinstance(bloque, (list, tuple)) or len(bloque) != 3 or bloque[0] != "titulo" or not isinstance(bloque[2], str):
        return False

    return _sin_acentos(" ".join(bloque[2].split()).strip(" :*#.").lower()) in TITULOS_GENERICOS


def contenido_de(formato: str, dato):
    """El contenido para el escritor, de lo que contestó el modelo; lanza ErrorEscritor si no sirve.
    La validez la dicen los propios escritores (los mismos que usaría cualquier otra parte)."""
    if not isinstance(dato, dict):
        raise escritores.ErrorEscritor("No es un objeto.")

    clave = "filas" if formato in ("xlsx", "csv") else "datos" if formato == "yaml" else "bloques"
    contenido = dato.get(clave)

    if not isinstance(contenido, dict if formato == "yaml" else list) or not contenido:        # Markdown aceptaría un texto suelto: el del modelo no entra sin bloques
        raise escritores.ErrorEscritor("Falta la lista." if formato != "yaml" else "Faltan los datos.")

    if clave == "bloques":
        contenido = [b for b in contenido if not _titulo_generico(b)]

    escritores.ESCRITORES[formato](contenido)              # valida (y comprueba que la librería esté instalada)
    return contenido


def pedir_contenido(chat, pedido: Pedido):
    """Lo que escribe el modelo, ya validado: (nombre, contenido). Un reintento si no sirvió. Lanza ErrorEscritor si
    falta una librería, y ValueError con el motivo si el modelo no dio nada útil."""
    instruccion = (f"Eres Asia, la asistente del usuario. {comun.CONTEXTO_ASIA} Te pide un archivo "
                   f"{NOMBRE_FORMATO[pedido.formato]}. {ESQUEMA[pedido.formato]} Nada de texto fuera del JSON. Usa datos "
                   f"plausibles y breves si el usuario no da los suyos.\n\nPedido del usuario:\n{pedido.texto}")
    aviso = ""

    for _ in range(2):
        dato = _json(chat(instruccion + aviso))

        try:
            contenido = contenido_de(pedido.formato, dato)
            return pedido.nombre or nombre_seguro((dato or {}).get("nombre"), "documento"), contenido
        except escritores.ErrorEscritor as error:
            if "instalar" in str(error):                    # falta openpyxl o python-docx: reintentar no lo arregla
                raise

            aviso = f"\n\nTu respuesta anterior no sirvió ({error}). Responde otra vez SOLO el JSON del formato indicado."

    raise ValueError("respuesta sin formato")


def _chat_local(brain):
    chat = getattr(brain, "chat_local_2x", None)

    if chat is not None:
        return chat

    from core.maraton.modelo import ChatLocal
    from core.model_selection import model_for

    return ChatLocal(brain.settings, modelo=model_for(brain.settings, "general"), max_tokens=TOKENS)


def crear(brain, pedido: Pedido, engine, ask=None, carpeta: Path | None = None) -> str:
    """Escribe el archivo y devuelve lo que se le dice al usuario."""
    if not flag_2x.activo(getattr(brain, "settings", None)):
        return escritores.comun.FLAG_APAGADO

    from core.maraton.modelo import ModeloNoLocal

    carpeta_destino = Path(carpeta) if carpeta else CARPETA
    pregunta = (f"¿Creo un archivo {NOMBRE_FORMATO[pedido.formato]} nuevo con «{redact(pedido.texto)[0][:80]}»? "
                f"Queda en {carpeta_destino}; no toco ningún otro archivo.")
    paso = comun.confirmar(brain.settings, engine, "documento", "crear", pedido.nombre or pedido.formato, pregunta,
                           "Un archivo nuevo: nunca pisa uno que ya exista.", ask)

    if not paso:
        return "No: " + (paso.motivo or "sin tu «sí»") + f". No creé ningún {NOMBRE_FORMATO[pedido.formato]}."

    try:
        chat = _chat_local(brain)
        nombre, contenido = pedir_contenido(chat, pedido)
    except ModeloNoLocal as error:
        return str(error)
    except escritores.ErrorEscritor as error:
        return str(error)
    except ValueError:
        return CONTENIDO_MALO.format(formato=NOMBRE_FORMATO[pedido.formato])
    except Exception as error:                              # Ollama caído, tiempo agotado…: solo el tipo
        return SIN_MODELO.format(motivo=type(error).__name__)

    carpeta = Path(carpeta) if carpeta else CARPETA
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = ruta_libre(carpeta, nombre, EXTENSION[pedido.formato])

    if ruta is None:
        return f"Ya hay demasiados «{nombre}» en {carpeta}: dime otro nombre o limpia la carpeta."

    try:
        resultado = escritores.escribir(brain.settings, engine, ruta, pedido.formato, contenido, ask)
    except OSError as error:                                # solo el tipo: el mensaje trae rutas
        return f"No creé el archivo ({type(error).__name__}): revisa que haya espacio y que {carpeta} se pueda escribir."

    if not resultado.ok:
        return f"No creé el archivo: {resultado.mensaje}"

    return (f"Lista: creé {resultado.ruta.name} en {resultado.ruta.parent}. No toqué ningún otro archivo; "
            "ábrelo cuando quieras.")
