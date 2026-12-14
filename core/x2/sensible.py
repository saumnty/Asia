"""Lo que nunca debe salir de la PC ni guardarse como texto (2.x): lo emocional, lo de salud, secretos y lo que dices
que es confidencial. Reglas sin modelo, compartidas por los niveles de proveedores, el debate, el maestro y el afecto.

Las etiquetas de procedencia siguen mandando; esto mira además el texto, porque lo que tecleas llega como «usuario»
aunque cuente algo tuyo. Ante la duda se marca: un falso positivo solo deja la pregunta en local.
"""
import re

from core.rag.tokens import without_accents
from core.secrets_filter import redact_messages

EMOCIONAL = (
    r"\bme (siento|senti|sentia|quiero morir|quiero matar|da (miedo|ansiedad|verguenza|tristeza)|duele)\b",
    r"\b(estoy|ando|me ando|sigo|he estado|estaba) (muy |bien |medio |tan |super )?"
    r"(triste|ansios\w+|deprimid\w+|estresad\w+|agotad\w+|cansad\w+|hart\w+|sol[oa]|frustrad\w+|enojad\w+|"
    r"preocupad\w+|angustiad\w+|muert\w+|mal|fatal)\b",
    r"\b(ansiedad|depresion|angustia|insomnio|duelo|ataque de panico|terapia|psicolog\w+|psiquiatr\w+|suicid\w+|"
    r"autolesion\w*)\b",
    r"\b(llor\w+|te amo|te quiero|te extrano|rompi con|me dejo|mi ex|no puedo mas|no aguanto)\b",
)
SALUD = (r"\b(mi diagnostico|mis? medicament\w+|mi enfermedad|mi doctor\w*|embaraz\w+|mi salud)\b",)
RESERVADO = (
    r"\b(confidencial|no se lo (digas|cuentes)|entre tu y yo|es (un )?secreto)\b",
    r"\b(contrasena|password|mi clave|mi nip|cvv|numero de (tarjeta|cuenta))\b",
)
_REGLAS = (("emocional", EMOCIONAL), ("de salud", SALUD), ("reservado", RESERVADO))
_COMPILADAS = tuple((nombre, tuple(re.compile(p) for p in patrones)) for nombre, patrones in _REGLAS)


def plano(texto) -> str:
    return without_accents(str(texto or "")).lower()


def motivo(texto) -> str:
    """Por qué el texto es delicado ("emocional", "de salud", "reservado", "un secreto"), o "" si no lo parece."""
    if redact_messages([{"role": "user", "content": str(texto or "")}])[1]:
        return "un secreto"

    llano = plano(texto)

    for nombre, patrones in _COMPILADAS:
        if any(p.search(llano) for p in patrones):
            return nombre

    return ""
