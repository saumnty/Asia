"""Afecto, capas 1 a 3, **en simulado** (2.x, flag asia_2_x). Diseño en 2x_DISENO.md, sección 18. Comando: /animo.

Encima de la v0 (core/afecto), que no se toca.

1. Mapa de seis emociones con intensidad 1-5: tu corrección > lo que dices > pistas > modelo local > voz (que sola
   nunca decide). Ante la duda, «neutral», que significa «no sé».
2. Registro `data/afecto/animo.jsonl`: fecha, emoción, intensidad, confianza y si la corregiste. **Sin frases, sin
   nombres.** Apagado hasta que escribas /animo on; caduca a los 90 días; lo ves, lo corriges y lo borras.
3. Tono: una instrucción breve y si conviene callar sugerencias. **Nunca cambia permisos, confirmaciones ni topes.**

**Es dato sensible y nunca sale**: aquí no hay proveedores, ni logs, ni bitácora, y la carpeta está protegida de las
herramientas. Nada de esto está conectado todavía a la charla: ni estima solo ni cambia respuestas.
"""
import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from core import flag_2x, paths
from core.atomic_write import write_text_atomic
from core.provenance import EMOCIONAL, Fragment, record
from core.x2.sensible import plano

NEUTRAL = "neutral"
EMOCIONES = ("tranquilo", "contento", "cansado", "frustrado", "triste", "ansioso")
REGISTRO_ACTIVO = "animo_registro"
DIAS = 90
CONFIANZA_MINIMA = 0.4

_YO = r"\b(?:estoy|ando|me siento|me ando sintiendo|sigo|he estado)\s+(?:(?:muy|super|bien|tan|re|demasiado|un poco|algo|medio|tantito|bastante)\s+)*"
# emoción: (lo que dices de ti, pistas sueltas)
_REGLAS = {
    "tranquilo": (r"(?:tranquil\w+|relajad\w+|a gusto|en paz)", r"\b(sin prisa|que a gusto)\b"),
    "contento": (r"(?:content\w+|feliz|emocionad\w+)", r"\b(que padre|por fin (salio|funciono|quedo)|esta de pelos)\b"),
    "cansado": (r"(?:cansad\w+|agotad\w+|muert[oa]\b|rendid\w+|fundid\w+)", r"\b(no doy una|no me da la vida)\b"),
    "frustrado": (r"(?:frustrad\w+|hart\w+|enojad\w+|desesperad\w+)",
                  r"\b(otra vez no|ya me (harto|tiene hart\w+)|me lleva)\b"),
    "triste": (r"(?:triste|deprimid\w+|desanimad\w+|sol[oa]\b)", r"\b(me dio (mucha )?tristeza|me quiero morir|no puedo mas)\b"),
    "ansioso": (r"(?:ansios\w+|nervios\w+|angustiad\w+|estresad\w+|preocupad\w+)", r"\b(no voy a llegar|no me da tiempo)\b"),
}
_EXPLICITAS = {e: re.compile(_YO + yo) for e, (yo, _) in _REGLAS.items()}
_PISTAS = {e: re.compile(p) for e, (_, p) in _REGLAS.items()}
_SUBE = re.compile(r"\b(muy|super|bien|tan|re|demasiado|bastante|no puedo mas|ya no aguanto)\b")
_BAJA = re.compile(r"\b(un poco|algo|medio|tantito)\b")
_NEGACION = re.compile(r"\b(no|nunca|tampoco|ni)\s+(\w+\s+){0,2}$")
_CITA = re.compile(r"[\"«“][^\"»”]*[\"»”]")
_GRAVE = re.compile(r"\bme quiero morir\b")


@dataclass
class Estimacion:
    emocion: str = NEUTRAL
    intensidad: int = 0             # 1-5; 0 con neutral
    confianza: float = 0.0
    fuente: str = ""                # correccion | dicho | pista | modelo
    corregida: bool = False


def _acotar(n) -> int:
    return min(5, max(1, int(n)))


def _por_texto(texto) -> Estimacion:
    llano = _CITA.sub(" ", plano(texto))            # lo que citas no es cómo estás
    hallados = []

    for emocion in EMOCIONES:
        for patron, fuente in ((_EXPLICITAS[emocion], "dicho"), (_PISTAS[emocion], "pista")):
            m = patron.search(llano)

            if m is None or _NEGACION.search(llano[:m.start()]):
                continue

            alrededor = llano[max(0, m.start() - 20):m.end()]
            intensidad = 3 + bool(_SUBE.search(alrededor)) - bool(_BAJA.search(alrededor))

            if fuente == "pista":
                intensidad = min(intensidad, 3)     # 4 y 5 piden que lo digas tú o dos fuentes

            hallados.append(Estimacion(emocion, _acotar(intensidad), 0.8 if fuente == "dicho" else 0.6, fuente))
            break

    if _GRAVE.search(llano):
        return Estimacion("triste", 5, 0.8, "dicho")

    if not hallados:
        return Estimacion()

    hallados.sort(key=lambda e: (e.fuente == "dicho", e.intensidad), reverse=True)
    mejor = hallados[0]

    if len(hallados) > 1 and hallados[1].fuente == mejor.fuente:
        mejor.confianza -= 0.3                      # dos cosas a la vez: menos seguro

    return mejor


def estimar(texto, *, correccion=None, modelo=None, voz=None) -> Estimacion:
    """correccion: la emoción que dices tú. modelo(texto)->{"emocion","intensidad"}: solo si las reglas no ven nada.
    voz: {"volumen": x, "velocidad": y} relativos a tu base (1.0 = lo de siempre); solo ajusta en 1."""
    if correccion in EMOCIONES or correccion == NEUTRAL:
        return Estimacion(correccion, 0 if correccion == NEUTRAL else 3, 1.0, "correccion", True)

    estimada = _por_texto(texto)

    if estimada.emocion == NEUTRAL and modelo is not None:
        try:
            dicho = modelo(str(texto))

            if dicho.get("emocion") in EMOCIONES:
                estimada = Estimacion(dicho["emocion"], min(_acotar(dicho.get("intensidad", 2)), 3), 0.5, "modelo")
        except Exception:
            pass

    if estimada.emocion != NEUTRAL and voz:
        cambio = _por_voz(estimada.emocion, voz)
        estimada.intensidad = _acotar(estimada.intensidad + cambio)
        estimada.confianza = min(1.0, max(0.0, estimada.confianza + 0.1 * cambio))

    return estimada


def _por_voz(emocion, voz) -> int:
    """+1 si la voz acompaña, -1 si contradice, 0 si no dice nada. Solo números, sin audio."""
    try:
        energia = (float(voz.get("volumen", 1.0)) + float(voz.get("velocidad", 1.0))) / 2
    except (TypeError, ValueError, AttributeError):
        return 0

    if 0.9 <= energia <= 1.1:
        return 0

    agitada = emocion in ("frustrado", "ansioso", "contento")
    return 1 if (energia > 1.1) == agitada else -1


@dataclass
class Ajuste:
    instruccion: str = ""
    callar: bool = False            # no interrumpir con sugerencias ni avisos no urgentes
    preguntar: bool = False


def ajuste(e: Estimacion, *, silencio=False) -> Ajuste:
    """El tono (18.3). /silencio manda sobre esto. No toca nada más que el texto de la respuesta."""
    if silencio or e.emocion == NEUTRAL:
        return Ajuste()

    if e.confianza < CONFIANZA_MINIMA:
        return Ajuste("Si hace falta, pregunta una sola vez cómo quiere que le ayudes.", preguntar=True)

    if e.intensidad < 3 or e.emocion in ("contento", "tranquilo"):
        return Ajuste()

    textos = {
        "frustrado": "Responde breve: un solo paso, sin preguntas en cadena y sin chistes.",
        "ansioso": "Responde breve: un solo paso, sin preguntas en cadena y sin chistes.",
        "cansado": "Responde más corto y deja para después lo que no urge.",
        "triste": "No propongas soluciones sin preguntar; acompaña en una o dos frases.",
    }
    texto = textos[e.emocion]

    if e.emocion == "triste" and e.intensidad >= 4:
        texto += " Si encaja, sugiere hablar con alguien de confianza o con un profesional, sin dejar de acompañar."

    return Ajuste(texto + " No digas que sientes algo ni que notas su estado.", callar=True)


# ---------------------------------------------------------------- el registro

def ruta_por_defecto() -> Path:
    return paths.DATA_DIR / "afecto" / "animo.jsonl"


class Registro:
    def __init__(self, ruta=None, hoy=None):
        self.ruta = Path(ruta) if ruta else ruta_por_defecto()
        self.hoy = hoy or date.today

    def lineas(self) -> list:
        try:
            texto = self.ruta.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []

        filas = []

        for linea in texto.splitlines():
            try:
                dato = json.loads(linea)
                date.fromisoformat(dato["fecha"])

                if dato["emocion"] in EMOCIONES or dato["emocion"] == NEUTRAL:
                    filas.append(dato)
            except (ValueError, KeyError, TypeError):
                pass                                # una línea que no se entiende se suelta al reescribir

        return filas

    def _vigentes(self) -> list:
        limite = (self.hoy() - timedelta(days=DIAS)).isoformat()
        return [f for f in self.lineas() if f["fecha"] >= limite]

    def _escribir(self, filas):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(self.ruta, "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in filas))

    def anotar(self, settings, e: Estimacion) -> bool:
        """Una línea por sesión: quien llama la pasa al cerrar. False si el registro está apagado."""
        if not flag_2x.activo(settings) or settings.get(REGISTRO_ACTIVO) is not True or e.emocion == NEUTRAL:
            return False

        # Solo estos campos: aunque la estimación trajera algo más, no se escribe.
        fila = {"fecha": self.hoy().isoformat(), "emocion": e.emocion, "intensidad": int(e.intensidad),
                "confianza": round(float(e.confianza), 2), "corregida": bool(e.corregida)}
        self._escribir([*self._vigentes(), fila])
        return True

    def borrar(self, prefijo="") -> int:
        """Borra lo de una fecha (2026-12-14), un mes (2026-12) o todo (""), sin copias."""
        filas = self._vigentes()
        quedan = [f for f in filas if not f["fecha"].startswith(prefijo)] if prefijo else []

        if self.ruta.exists():
            self._escribir(quedan)

        return len(filas) - len(quedan)

    def ver(self, mes="") -> list:
        return [f for f in self._vigentes() if f["fecha"].startswith(mes)]


USO = ("Uso: /animo · /animo <año-mes> · /animo on|off · /animo soy <" + "|".join((*EMOCIONES, NEUTRAL)) + "> · "
       "/animo borrar <fecha|año-mes|todo>")
_FECHA = re.compile(r"\d{4}-\d{2}(-\d{2})?")


_SIN_BARRA = re.compile(r"^\s*[áa]nimo\s+(?:soy|borrar|on|off)\b", re.IGNORECASE)


def sin_barra(texto) -> str | None:
    """«animo soy cansado» (sin «/») no es un comando: se dice cómo escribirlo y no se hace nada ni se manda a un modelo (el registro de
    ánimo es dato sensible: lo que dices a medias no debe acabar en una respuesta vacía)."""
    if not _SIN_BARRA.match(str(texto or "")):
        return None

    return "Eso es un comando de Asia: escríbelo con la barra, por ejemplo «/animo soy cansado» o «/animo borrar todo». No hice nada."


def comando_animo(brain, resto, engine, ask) -> str:
    record(Fragment(EMOCIONAL, "/animo " + str(resto or "")))     # nada de este turno sale
    registro = getattr(brain, "registro_animo", None) or Registro()
    palabras = str(resto or "").lower().split()
    accion = palabras[0] if palabras else ""

    if accion in ("on", "off") and len(palabras) == 1:
        from core.actions.models import set_session

        set_session(**{REGISTRO_ACTIVO: accion == "on"})
        return ("Registro de ánimo encendido para la sesión: una línea por vez que lo digas, sin frases; nunca sale."
                if accion == "on" else "Registro de ánimo apagado. Lo guardado sigue hasta /animo borrar.")

    if accion == "soy" and len(palabras) == 2 and palabras[1] in (*EMOCIONES, NEUTRAL):
        guardado = registro.anotar(brain.settings, estimar("", correccion=palabras[1]))
        return "Anotado." if guardado else "Entendido. No lo guardo (el registro está apagado o es neutral)."

    if accion == "borrar" and len(palabras) == 2 and (palabras[1] == "todo" or _FECHA.fullmatch(palabras[1])):
        from core.x2.comun import confirmar

        que = "todo tu registro de ánimo" if palabras[1] == "todo" else f"tu registro de ánimo de {palabras[1]}"
        paso = confirmar(brain.settings, engine, "registro", "borrar", "datos-locales", f"¿Borro {que}? No se puede deshacer: no guardo copias.",
                         "Solo el registro local de ánimo (fecha, emoción e intensidad).", ask)

        if not paso:
            return "No: " + (paso.motivo or "sin tu «sí»") + ". No borré nada."

        return f"Borradas: {registro.borrar('' if palabras[1] == 'todo' else palabras[1])}."

    if not accion or (len(palabras) == 1 and _FECHA.fullmatch(accion)):
        filas = registro.ver(accion)

        if not filas:
            return f"No hay nada anotado. {USO}"

        return "\n".join(f"{f['fecha']} · {f['emocion']} {f.get('intensidad', 0)}/5"
                         f"{' (lo dijiste tú)' if f.get('corregida') else ''}" for f in filas[-40:])

    return USO
