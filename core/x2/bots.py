"""2.x · esqueleto de bots personalizados (solo con asia_2_x). TOTALMENTE SIMULADO: sin credenciales reales ni red.

Un bot es una definición, no un proceso:
- nombre y propósito (texto, dato);
- credenciales: solo el NOMBRE de una variable de entorno por cada una (nunca el valor); no se leen en este esqueleto;
- permisos mínimos: una lista corta de un vocabulario cerrado; «*», «admin» o «todo» no existen;
- acciones permitidas: cada una declara el permiso que necesita (debe estar entre los del bot) y lleva SIEMPRE aprobación por acción.
Lo que no está en la lista de acciones no se hace. Sin aprobación (o sin nadie que conteste) no se hace nada. El ejecutor lo pone
quien llama; sin él, la acción se simula y queda en la bitácora. Aquí nadie sale a la red ni abre una credencial.
"""
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core import flag_2x, paths
from core.permissions import EJECUTAR, Request
from core.secrets_filter import redact
from core.x2.comun import FLAG_APAGADO, puerta, sha256

BITACORA = paths.DATA_DIR / "bots" / "bitacora.jsonl"
NOMBRE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
VARIABLE = re.compile(r"^[A-Z][A-Z0-9_]{2,63}$")
PERMISOS_VALIDOS = frozenset({"leer_mensajes", "redactar", "enviar_mensaje", "leer_archivo_propio", "escribir_archivo_propio",
                              "crear_recordatorio"})
MAX_PERMISOS, MAX_ACCIONES, MAX_PARAMETROS = 4, 8, 2000


class ErrorBot(Exception):
    pass


@dataclass(frozen=True)
class AccionBot:
    nombre: str
    permiso: str                    # el que necesita; debe estar en los permisos del bot
    descripcion: str = ""


@dataclass(frozen=True)
class Bot:
    nombre: str
    proposito: str
    credenciales: dict = field(default_factory=dict, repr=False)      # {nombre lógico: NOMBRE de variable de entorno}
    permisos: frozenset = frozenset()
    acciones: tuple = ()
    rol: str = ""                   # para qué sirve en una conversación (texto, dato)
    instrucciones: str = ""         # cómo debe hablar y qué debe cuidar (texto tuyo, acotado)
    nube: bool = False              # puede hablar por OpenRouter :free en temas no sensibles (con tu «sí»); si no, tu modelo local

    def __post_init__(self):
        if not NOMBRE.match(str(self.nombre)):
            raise ErrorBot("el nombre va en minúsculas, números y guiones (hasta 40)")

        if not isinstance(self.credenciales, dict) or not all(
                isinstance(k, str) and isinstance(v, str) and VARIABLE.match(v) for k, v in self.credenciales.items()):
            raise ErrorBot("«credenciales» son nombres de variables de entorno (MAYÚSCULAS), nunca los valores")

        permisos = frozenset(self.permisos)

        if not permisos <= PERMISOS_VALIDOS or len(permisos) > MAX_PERMISOS:
            raise ErrorBot(f"permisos: solo de {sorted(PERMISOS_VALIDOS)} y hasta {MAX_PERMISOS}")

        if not self.acciones or len(self.acciones) > MAX_ACCIONES:
            raise ErrorBot(f"entre 1 y {MAX_ACCIONES} acciones")

        for a in self.acciones:
            if not isinstance(a, AccionBot) or not NOMBRE.match(a.nombre.replace("_", "-")) or a.permiso not in permisos:
                raise ErrorBot("cada acción necesita un nombre válido y un permiso que el bot tenga")

        if len({a.nombre for a in self.acciones}) != len(self.acciones):
            raise ErrorBot("acciones repetidas")

        object.__setattr__(self, "permisos", permisos)
        object.__setattr__(self, "proposito", " ".join(str(self.proposito).split())[:300])
        object.__setattr__(self, "rol", " ".join(str(self.rol).split())[:120])
        object.__setattr__(self, "instrucciones", " ".join("".join(c for c in str(self.instrucciones) if c.isprintable()).split())[:600])

    def accion(self, nombre) -> AccionBot | None:
        return next((a for a in self.acciones if a.nombre == nombre), None)


def credencial(bot: Bot, nombre: str, entorno) -> str:
    """El valor de una credencial del bot, solo del entorno. Nada de este módulo la usa; existe para el ejecutor real."""
    variable = bot.credenciales.get(nombre)

    if not variable:
        raise ErrorBot("el bot no declara esa credencial")

    valor = (entorno.get(variable) or "").strip()

    if not valor:
        raise ErrorBot(f"falta la variable de entorno {variable}")

    return valor


@dataclass
class Resultado:
    bot: str
    accion: str
    id: str
    aprobada: bool = False
    ejecutada: bool = False
    simulado: bool = True
    texto: str = ""


def _anotar(bitacora, r: Resultado, parametros, ahora=datetime.now):
    ruta = Path(bitacora or BITACORA)
    ruta.parent.mkdir(parents=True, exist_ok=True)

    with open(ruta, "a", encoding="utf-8") as f:
        f.write(json.dumps({"hora": ahora().isoformat(timespec="seconds"), "bot": r.bot, "accion": r.accion, "id": r.id,
                            "aprobada": r.aprobada, "ejecutada": r.ejecutada, "simulado": r.simulado,
                            "huella": sha256(json.dumps(parametros, sort_keys=True, default=str))[:16]},
                           ensure_ascii=False) + "\n")


def ejecutar(settings, engine, bot: Bot, accion: str, parametros, ask, ejecutor=None, bitacora=None) -> Resultado:
    """Una acción del bot: en la lista → con permiso → con tu «sí» (uno por acción) → ejecutor o simulado."""
    parametros = parametros if isinstance(parametros, dict) else {}
    ident = sha256(json.dumps([bot.nombre, accion, parametros], sort_keys=True, default=str))[:16]
    r = Resultado(bot.nombre, str(accion)[:40], ident)

    if not flag_2x.activo(settings):
        r.texto = FLAG_APAGADO
        return r

    definida = bot.accion(accion)

    if definida is None:
        r.texto = f"«{str(accion)[:40]}» no está entre las acciones permitidas del bot."
        _anotar(bitacora, r, parametros)
        return r

    visible = redact(json.dumps(parametros, ensure_ascii=False, default=str))[0]

    if len(visible) > MAX_PARAMETROS:         # lo que apruebas se ve entero o no se hace
        r.texto = f"Los parámetros pasan de {MAX_PARAMETROS} caracteres: no caben en la pregunta, no se hizo nada."
        _anotar(bitacora, r, parametros)
        return r

    paso = puerta(settings, engine, Request(
        "bot:" + bot.nombre, "ejecutar", f"{ident}:{definida.nombre}", nivel=EJECUTAR, origen="bot:" + bot.nombre,
        pregunta=f"¿El bot «{bot.nombre}» hace «{definida.nombre}»? (acción {ident}, una sola vez)",
        detalle=f"Permiso: {definida.permiso}. {definida.descripcion}\n{visible}"), ask)
    r.aprobada = bool(paso)

    if not paso:
        r.texto = "No aprobada: el bot no hizo nada."
    elif ejecutor is None:
        r.texto = f"[simulado] aprobada; «{definida.nombre}» no se ejecutó (sin ejecutor, sin red, sin credenciales)."
    else:
        r.simulado = False

        try:
            r.texto = str(ejecutor(definida, parametros))[:20000]
            r.ejecutada = True
        except Exception as error:
            r.texto = f"La acción falló ({type(error).__name__})."

    _anotar(bitacora, r, parametros)
    return r


# ------------------------------------------------------------ un bot de ejemplo, todo de mentira

class Buzon:
    """El «mundo» del bot de ejemplo: una lista en memoria. No hay cuenta, ni servidor, ni credencial."""

    def __init__(self):
        self.enviados = []

    def __call__(self, accion: AccionBot, parametros: dict) -> str:
        if accion.nombre == "redactar_borrador":
            return f"Borrador: «{str(parametros.get('tema', ''))[:100]}»"

        if accion.nombre == "enviar_mensaje":
            self.enviados.append(str(parametros.get("texto", ""))[:500])
            return f"Mensaje de mentira n.º {len(self.enviados)} (nadie lo recibió)."

        raise ErrorBot("acción sin implementar")


def bot_ejemplo() -> Bot:
    return Bot("bot-ejemplo", "Redacta borradores y los «envía» a un buzón de mentira.",
               {"token": "BOT_EJEMPLO_TOKEN"}, frozenset({"redactar", "enviar_mensaje"}),
               (AccionBot("redactar_borrador", "redactar", "Escribe un texto; no lo envía."),
                AccionBot("enviar_mensaje", "enviar_mensaje", "Lo manda al buzón simulado.")))


def desde_settings(settings) -> list:
    """Los bots de settings["bots_2x"] (lista de definiciones). Una mala no tumba a las demás: se salta."""
    lista = settings.get("bots_2x") if hasattr(settings, "get") else None
    bots = []

    for d in lista if isinstance(lista, list) else []:
        try:
            bots.append(Bot(d["nombre"], d.get("proposito", ""), d.get("credenciales") or {}, frozenset(d.get("permisos") or ()),
                            tuple(AccionBot(a["nombre"], a["permiso"], a.get("descripcion", "")) for a in d["acciones"]),
                            d.get("rol", ""), d.get("instrucciones", "")))
        except (ErrorBot, KeyError, TypeError, AttributeError):
            continue

    return bots
