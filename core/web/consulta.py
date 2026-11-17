"""Barrera de salida de la consulta web (docs/DISENO_APRENDIZAJE.md, sección 3): qué sale.

    salida = preparar_consulta(duda, fragmentos, modelo, datos_personales, motores=["Wikipedia", "Brave"])
    if salida.ok:
        print(salida.mensaje)                # "Buscaría: «…» en Wikipedia y Brave. ¿Lo investigo?"
        buscador.buscar(salida.consulta)     # lleva su texto y sus etiquetas

1. Solo sale si todo el texto de origen es del usuario o público, y la duda está hecha de
   palabras de ese texto. Con cualquier otra procedencia (o sin registro), nada.
2. Por código se quitan correos, teléfonos, rutas, URLs, números largos, lo que
   secrets_filter.redact cambie y los datos personales conocidos. Una duda sobre el propio
   usuario, o que se queda vacía, no sale y se dice por qué.
3. El modelo local puede proponer una consulta más corta: solo puede quitar y reordenar. Si
   añade una sola palabra con contenido que no estaba, su propuesta se descarta.
4. Tope de 200 caracteres. El usuario ve la consulta exacta antes del sí.

El modelo propone; este código decide.
"""
import hashlib
import re
from dataclasses import dataclass

from core import provenance
from core.rag.tokens import STOPWORDS, without_accents
from core.secrets_filter import redact

TOPE = 200
SALEN = frozenset({provenance.USUARIO, provenance.PUBLICA})
MIN_DIGITOS_TELEFONO = 7
MIN_DIGITOS_NUMERO = 6
MIN_LETRAS_DATO = 3

PALABRA = re.compile(r"\w+")
MARCA_SECRETO = re.compile(r"\[SECRETO REDACTADO: [^\]]*\]")
URL = re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://\S+|\bwww\.\S+")
CORREO = re.compile(r"\S+@\S+")
BS = chr(92)
RUTA = re.compile(
    rf"[A-Za-z]:[{BS}{BS}/]\S*"                # C:\Users\…  C:/Users/…
    rf"|\S*{BS}{BS}\S*"                         # cualquier cosa con una barra invertida
    rf"|(?<!\w)~\S*"                            # ~/notas
    rf"|(?<!\w)\.{{1,2}}/\S*"                   # ./x  ../x
    rf"|(?<![\w/])/\w\S*"                       # /etc/passwd
    rf"|\S+/\S+/\S*"                            # a/b/c
)
TELEFONO = re.compile(r"(?<!\w)\+?\d[\d\s().-]{5,}\d")
NUMERO_LARGO = re.compile(rf"\d{{{MIN_DIGITOS_NUMERO},}}")
SIGNOS = re.compile(r"[¿?¡!«»\"“”]+")
SUELTOS = re.compile(r"(?<!\S)[^\w\s]+(?!\S)")
# Preguntas sobre el propio usuario: su respuesta no está en la web y la pregunta ya dice algo de él.
PERSONALES = frozenset({
    "yo", "mi", "mis", "mio", "mia", "mios", "mias", "conmigo", "nuestro", "nuestra", "nuestros", "nuestras",
    "gano", "cobro", "debo", "soy",
})
# Palabras sin contenido que el modelo sí puede añadir al reordenar.
VACIAS = frozenset(STOPWORDS) | {"e", "u", "ni", "le", "les", "sobre", "entre", "desde", "hasta", "segun", "ha",
                                 "han", "fue", "son", "era", "ser", "for", "on", "a", "an", "what", "how"}


@dataclass(frozen=True)
class Consulta:
    """Lo único que puede salir: texto ya validado, con su procedencia y su hash (para la bitácora)."""
    texto: str
    etiquetas: frozenset
    sha256: str
    reescrita: bool = False      # la propuso el modelo y pasó la validación


@dataclass(frozen=True)
class Salida:
    ok: bool
    consulta: Consulta | None = None
    motivo: str = ""             # "", "procedencia", "personal", "vacia"
    mensaje: str = ""            # para el usuario: la consulta exacta que saldría, o por qué no sale
    quitado: tuple = ()          # tipos de lo que se quitó ("correo", "teléfono"…), nunca el contenido
    modelo: str = "sin modelo"   # "sin modelo", "aceptada", "rechazada", "falló"


def normal(texto: str) -> str:
    return without_accents(str(texto or "").lower())


def palabras(texto: str) -> list:
    return PALABRA.findall(normal(texto))


def con_contenido(texto: str) -> list:
    return [p for p in palabras(texto) if p not in VACIAS]


def datos_de(valores) -> frozenset:
    """Las palabras sueltas de los datos personales (nombres y valores de la memoria), normalizadas."""
    return frozenset(p for valor in (valores or ()) for p in palabras(str(valor))
                     if p not in VACIAS and (p.isdigit() and len(p) > 1 or len(p) >= MIN_LETRAS_DATO))


def limpiar(texto: str, datos=frozenset()) -> tuple:
    """(texto sin nada de lo que no debe salir, tipos de lo quitado)."""
    quitado = []

    def quita(patron, tipo, texto, condicion=None):
        def cambio(hallado):
            if condicion and not condicion(hallado.group(0)):
                return hallado.group(0)
            quitado.append(tipo)
            return " "

        return patron.sub(cambio, texto)

    texto, secretos = redact(str(texto or ""))
    if secretos:
        quitado.append("secreto")
    texto = MARCA_SECRETO.sub(" ", texto)

    texto = quita(URL, "url", texto)
    texto = quita(CORREO, "correo", texto)
    texto = quita(RUTA, "ruta", texto)
    texto = quita(TELEFONO, "teléfono", texto, lambda t: sum(c.isdigit() for c in t) >= MIN_DIGITOS_TELEFONO)
    texto = quita(NUMERO_LARGO, "número largo", texto)
    texto = quita(PALABRA, "dato personal", texto, lambda p: normal(p) in datos)

    texto = SUELTOS.sub(" ", SIGNOS.sub(" ", texto))
    return " ".join(texto.split()).strip(" ,;:.-"), tuple(dict.fromkeys(quitado))


def recortar(texto: str, tope: int = TOPE) -> str:
    """Hasta tope caracteres, sin partir una palabra."""
    if len(texto) <= tope:
        return texto

    corto = texto[:tope + 1]
    return (corto[:corto.rfind(" ")] if " " in corto else texto[:tope]).rstrip(" ,;:.-")


def solo_quita(propuesta: str, original: str) -> bool:
    """Cada palabra con contenido de propuesta estaba en original: solo se quitó o se reordenó."""
    permitidas = set(palabras(original))
    contenido = con_contenido(propuesta)
    return bool(contenido) and all(p in permitidas for p in contenido)


def _propuesta(modelo, limpia: str) -> tuple:
    """(texto que propone el modelo o "", estado). El modelo solo ve la duda ya limpia."""
    if modelo is None:
        return "", "sin modelo"

    try:
        respuesta = str(modelo(limpia) or "")
    except Exception:
        return "", "falló"

    lineas = [linea.strip() for linea in respuesta.splitlines() if linea.strip()]
    return (lineas[0] if lineas else ""), "rechazada"


def mensaje_consulta(consulta, motores=()) -> str:
    """"Buscaría: «…» en Wikipedia y Brave. ¿Lo investigo?", con la consulta exacta."""
    texto = getattr(consulta, "texto", consulta)
    nombres = [str(m) for m in motores if m]
    donde = ""

    if nombres:
        donde = " en " + (", ".join(nombres[:-1]) + " y " + nombres[-1] if len(nombres) > 1 else nombres[0])

    return f"Buscaría: «{texto}»{donde}. ¿Lo investigo?"


def _no(motivo, mensaje, quitado=(), modelo="sin modelo") -> Salida:
    return Salida(False, None, motivo, mensaje, tuple(quitado), modelo)


def preparar_consulta(duda: str, fragmentos=None, modelo=None, datos_personales=(), motores=()) -> Salida:
    """La consulta que saldría por la duda del usuario, o por qué no sale nada.

    fragmentos: los de procedencia de la petición (provenance.Fragment); None usa el registro en
    curso, y sin registro todo cuenta como desconocido (no sale). modelo: función(duda limpia) ->
    consulta propuesta; opcional. datos_personales: nombres y valores de la memoria, para quitarlos.
    motores: nombres para el mensaje ("Wikipedia", "Brave").
    """
    if fragmentos is None:
        fragmentos = provenance.current_fragments()

    fragmentos = list(fragmentos or [])
    etiquetas = {str(f.label).strip().lower() for f in fragmentos} or {provenance.DESCONOCIDO}
    fuera = sorted(etiquetas - SALEN)

    if fuera:
        return _no("procedencia", "No lo busco en la web: en esta pregunta hay contenido que no sale de aquí ("
                   + ", ".join(fuera) + ").")

    origen = set(palabras(" ".join(str(f.text) for f in fragmentos)))

    if not all(p in origen for p in con_contenido(duda)):
        return _no("procedencia", "No lo busco en la web: la duda trae texto que no escribiste tú.")

    if PERSONALES.intersection(palabras(duda)):
        return _no("personal", "No lo busco en la web: es una pregunta sobre ti y eso no sale de aquí.")

    limpia, quitado = limpiar(duda, datos_de(datos_personales))
    limpia = recortar(limpia)

    if not con_contenido(limpia):
        return _no("vacia", "No lo busco en la web: al quitar lo que no debe salir, la consulta queda vacía.", quitado)

    texto, reescrita = limpia, False
    propuesta, estado = _propuesta(modelo, limpia)

    if propuesta:
        # Lo que propone el modelo pasa por el mismo filtro y además no puede traer nada nuevo.
        candidata = recortar(limpiar(propuesta, datos_de(datos_personales))[0])

        if solo_quita(propuesta, limpia) and solo_quita(candidata, limpia):
            texto, reescrita, estado = candidata, candidata != limpia, "aceptada"

    # Invariante: lo que sale está hecho de palabras de la duda ya limpia.
    if not solo_quita(texto, limpia) or len(texto) > TOPE:
        return _no("vacia", "No lo busco en la web: no pude armar una consulta segura.", quitado, estado)

    consulta = Consulta(texto, frozenset(etiquetas), hashlib.sha256(texto.encode("utf-8")).hexdigest(), reescrita)
    return Salida(True, consulta, "", mensaje_consulta(consulta, motores), quitado, estado)
