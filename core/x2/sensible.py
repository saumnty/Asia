"""Lo que nunca debe salir de la PC ni guardarse como texto (2.x): lo emocional, lo de salud, secretos y lo que dices
que es confidencial. Reglas sin modelo, compartidas por los niveles de proveedores, el debate, el maestro y el afecto.

Las etiquetas de procedencia siguen mandando; esto mira además el texto, porque lo que tecleas llega como «usuario»
aunque cuente algo tuyo. Ante la duda se marca: un falso positivo solo deja la pregunta en local.
"""
import re
import unicodedata

from core.rag.tokens import without_accents
from core.secrets_filter import redact_messages
from core.x2 import cifrado_registro

EMOCIONAL = (
    r"\bme (siento|senti|sentia|quiero morir|quiero matar|da (miedo|ansiedad|verguenza|tristeza)|duele)\b",
    r"\b(estoy|ando|me ando|sigo|he estado|estaba) (muy |bien |medio |tan |super )?"
    r"(triste|ansios\w+|deprimid\w+|estresad\w+|agotad\w+|cansad\w+|hart\w+|sol[oa]|frustrad\w+|enojad\w+|"
    r"preocupad\w+|angustiad\w+|muert\w+|mal|fatal)\b",
    r"\b(ansiedad|depresion|angustia|insomnio|duelo|ataque de panico|terapia|psicolog\w+|psiquiatr\w+|suicid\w+|"
    r"autolesion\w*)\b",
    r"\b(llor\w+|te amo|te quiero|te extrano|rompi con|me dejo|mi ex|no puedo mas|no aguanto)\b",
    r"\b(estoy|ando|sigo|he estado|estaba|me puse|me pongo|me he puesto|me he sentido) "
    r"((muy|bien|medio|tan|super|algo|un poco|realmente|demasiado|re) )*"
    r"(triste|ansios\w+|deprimid\w+|estresad\w+|agotad\w+|hart\w+|frustrad\w+|preocupad\w+|angustiad\w+|de luto|fatal)\b",
    r"\btengo (mucho |mucha |tanto |tanta )?(miedo|ansiedad|verguenza)\b",
    r"\b(matarme|suicidarme|morirme|quitarme la vida|hacerme dano|cortarme las venas|no quiero vivir|me quiero morir|de luto)\b",
    r"\bme (golpea|maltrata|acosa|violaron|abusaron)\b",
    r"\bmi (pareja|novi[oa]|espos[oa]|marido|mujer|papa|mama|padre|madre|jefe) me (pega|grita|insulta|amenaza|controla)\b",
    r"\bi(['\u2019]m| am| feel| felt| have been) (so |very |really )*(sad|depressed|anxious|lonely|stressed|hopeless|suicidal)\b",
    r"\b(kill myself|hurt myself|want to die)\b",
)
SALUD = (r"\b(mi diagnostico|mis? medicament\w+|mi enfermedad|mi doctor\w*|embaraz\w+|mi salud)\b",
         r"\bmis? (terapeuta|pastillas|receta medica|tratamiento medico|sintomas)\b")
RESERVADO = (
    r"\b(confidencial|no se lo (digas|cuentes)|entre tu y yo|es (un )?secreto)\b",
    r"\b(contrasena|password|mi clave|mi nip|cvv|numero de (tarjeta|cuenta))\b",
    r"\bmis? (pin|token\w*|api ?key|passphrase|frase semilla)\b",
)
_REGLAS = (("emocional", EMOCIONAL), ("de salud", SALUD), ("reservado", RESERVADO))
_COMPILADAS = tuple((nombre, tuple(re.compile(p) for p in patrones)) for nombre, patrones in _REGLAS)


def plano(texto) -> str:
    # NFKC y sin caracteres invisibles (categoría Cf): un espacio de ancho cero no esconde una palabra.
    visible = "".join(c for c in unicodedata.normalize("NFKC", str(texto or "")) if unicodedata.category(c) != "Cf")
    return re.sub(r"\s+", " ", without_accents(visible).lower())


def es_emocional(texto) -> bool:
    """Solo las reglas emocionales, aparte de `motivo` (que antepone «un secreto»): lo emocional no sale ni con un secreto al lado."""
    llano = plano(texto)
    return any(p.search(llano) for nombre, patrones in _COMPILADAS if nombre == "emocional" for p in patrones)


def motivo(texto) -> str:
    """Por qué el texto es delicado ("cifrado", "emocional", "de salud", "reservado", "un secreto"), o "" si no lo parece.
    «cifrado» (un .asiacif o un archivo que cifraste o descifraste con Asia) nunca sale, y se mira antes que lo demás."""
    if cifrado_registro.menciona_confidencial(texto):
        return "cifrado"

    if redact_messages([{"role": "user", "content": str(texto or "")}])[1]:
        return "un secreto"

    llano = plano(texto)

    for nombre, patrones in _COMPILADAS:
        if any(p.search(llano) for p in patrones):
            return nombre

    return ""
