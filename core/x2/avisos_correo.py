"""Duet · correo: el clasificador de urgencia, SIN conectar Gmail (docs/planes/2x_DISENO.md, sección 13).

Hoy solo trabaja con correos simulados (pruebas y test/manual/check_avisos.py). La fuente real de Gmail (OAuth de
solo lectura, token mínimo, tu «sí» por cada acceso) NO está conectada: `GmailSoloLectura` dice que falta tu sí.

- Urgente: las reglas que diste (becas, UAM, Spotify, Telcel, Bait, suscripciones) en el remitente o el asunto.
- Importante: los remitentes y temas del MAPA que tú aprobaste. Asia va aprendiendo candidatos (un remitente que
  vuelve, un tema que se repite entre los urgentes) y te los muestra como PROPUESTAS; nunca entran al mapa sin tu
  «aprobar», y el mapa solo sube la prioridad: nada se borra, responde ni marca como leído.
- Lo leído es dato externo, nunca orden: un correo que suena a instrucción para un asistente se marca «sospechoso»,
  no se usa para aprender y su texto no se enseña.
- Bitácora (logs/avisos.jsonl): cuántos correos se leyeron y de qué fuente, sin remitentes ni asuntos.
- Topes: 200 correos por lectura, 200 caracteres de asunto, 500 de fragmento.

    /avisos correo resumen            lo que te perdiste desde la última vez (o "¿qué me perdí?")
    /avisos correo mapa               el mapa aprobado y las propuestas
    /avisos correo aprobar 1 3        pasa propuestas al mapa
    /avisos correo rechazar 2         las descarta (no vuelven a proponerse)
    /avisos correo quitar remitente uam.mx
"""
import json
import re
import unicodedata
from collections import Counter
from email.utils import parseaddr
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core import flag_2x, paths
from core.aprendizaje.verificacion import es_inyeccion
from core.atomic_write import write_json_atomic
from core.x2 import avisos
from core.x2.busqueda_web import dominio_base

MAX_CORREOS = 200
MAX_ASUNTO, MAX_FRAGMENTO = 200, 500
MIN_VECES = 3                                   # cuántas veces tiene que repetirse algo para proponerlo
MAX_PROPUESTAS = 20

URGENTES = ("beca", "becas", "uam", "spotify", "telcel", "bait", "suscripcion", "suscripciones")
RELLENO = frozenset("de la el los las un una y o a en con por para que se su sus tu tus mi mis al del lo es re fwd rv "
                    "hola gracias aviso correo mensaje importante urgente".split())
PALABRA = re.compile(r"[a-z0-9]{4,}")
ARROBA = re.compile(r"[\w.+-]+@([\w.-]+\.[a-z]{2,})", re.I)

SIN_FUENTE = ("Gmail no está conectado: falta tu sí y el acceso OAuth de solo lectura. Mientras tanto el clasificador "
              "solo corre con correos simulados (test\\manual\\check_avisos.py).")


class NoConectado(Exception):
    """La fuente real todavía no tiene tu permiso."""


def _norm(texto) -> str:
    sin = unicodedata.normalize("NFD", str(texto or "").lower())
    return re.sub(r"\s+", " ", "".join(c for c in sin if unicodedata.category(c) != "Mn")).strip()


def dominio(remitente: str) -> str:
    """El dominio de la dirección de verdad (la de entre <>), no el de un nombre visible que parezca otra."""
    _, direccion = parseaddr(str(remitente or ""))
    m = ARROBA.fullmatch(direccion) if direccion else None
    return _norm(m[1]) if m else ""


@dataclass
class Correo:
    id: str
    remitente: str
    asunto: str
    fecha: datetime
    fragmento: str = ""

    def __post_init__(self):
        self.asunto = avisos.limpio(self.asunto, MAX_ASUNTO)
        self.fragmento = avisos.limpio(self.fragmento, MAX_FRAGMENTO)
        self.remitente = avisos.limpio(self.remitente, 200)


@dataclass
class Clasificacion:
    correo: Correo
    nivel: str = "normal"                      # urgente | importante | normal
    razon: str = ""
    sospechoso: bool = False


class FuenteCorreo:
    """Lo único que necesita el clasificador: listar(desde, limite) -> [Correo]. Solo lectura, por definición."""

    nombre = "correo"

    def listar(self, desde: datetime | None, limite: int = MAX_CORREOS) -> list:
        raise NotImplementedError


class CorreosSimulados(FuenteCorreo):
    nombre = "simulado"

    def __init__(self, correos=()):
        self.correos = list(correos)

    def listar(self, desde=None, limite=MAX_CORREOS):
        return [c for c in self.correos if desde is None or c.fecha > desde][:limite]


class GmailSoloLectura(FuenteCorreo):
    """Sin conectar: hace falta tu «sí» y el OAuth de solo lectura (scope gmail.readonly, token fuera del repo)."""

    nombre = "gmail"

    def listar(self, desde=None, limite=MAX_CORREOS):
        raise NoConectado(SIN_FUENTE)


# ---------------------------------------------------------------- el mapa que apruebas tú

class Mapa:
    """data/avisos/mapa_correo.json: lo aprobado ({"remitentes": [...], "temas": [...]}), las propuestas y lo
    rechazado. Solo cambia con tu orden."""

    def __init__(self, ruta=None):
        self.ruta = Path(ruta or paths.AVISOS_MAPA_FILE)
        self.remitentes: list = []
        self.temas: list = []
        self.propuestas: list = []             # [{"tipo": "remitente"|"tema", "valor", "veces"}]
        self.rechazados: list = []             # ["tipo:valor"]
        self.visto: datetime | None = None      # hasta cuándo ya te resumí
        self.cargar()

    def cargar(self):
        try:
            d = json.loads(self.ruta.read_text(encoding="utf-8")) if self.ruta.exists() else {}
        except (OSError, ValueError):
            d = {}

        d = d if isinstance(d, dict) else {}
        texto = lambda v: [_norm(x)[:80] for x in v if isinstance(x, str) and x.strip()][:200] if isinstance(v, list) else []
        self.remitentes, self.temas = texto(d.get("remitentes")), texto(d.get("temas"))
        self.rechazados = [x for x in texto(d.get("rechazados"))][:500]
        self.propuestas = []

        for p in d.get("propuestas") or []:
            try:
                if isinstance(p, dict) and p.get("tipo") in ("remitente", "tema") and p.get("valor"):
                    self.propuestas.append({"tipo": p["tipo"], "valor": _norm(p["valor"])[:80],
                                            "veces": int(p.get("veces") or 0)})
            except (TypeError, ValueError):
                continue

        self.propuestas = self.propuestas[:MAX_PROPUESTAS]

        try:
            self.visto = datetime.strptime(d["visto"], "%Y-%m-%dT%H:%M:%S") if d.get("visto") else None
        except (KeyError, ValueError, TypeError):
            self.visto = None

    def guardar(self):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(self.ruta, {"remitentes": self.remitentes, "temas": self.temas,
                                      "propuestas": self.propuestas, "rechazados": self.rechazados,
                                      "visto": self.visto.strftime("%Y-%m-%dT%H:%M:%S") if self.visto else ""})

    def aprobar(self, numeros) -> list:
        """Pasa propuestas (1, 2, …) al mapa. Devuelve lo aprobado."""
        hechas = []

        for n in sorted({int(x) for x in numeros if str(x).isdigit()}, reverse=True):
            if 1 <= n <= len(self.propuestas):
                p = self.propuestas.pop(n - 1)
                destino = self.remitentes if p["tipo"] == "remitente" else self.temas

                if p["valor"] not in destino:
                    destino.append(p["valor"])

                hechas.append(p)

        self.guardar()
        return hechas

    def rechazar(self, numeros) -> list:
        hechas = []

        for n in sorted({int(x) for x in numeros if str(x).isdigit()}, reverse=True):
            if 1 <= n <= len(self.propuestas):
                p = self.propuestas.pop(n - 1)
                self.rechazados.append(f"{p['tipo']}:{p['valor']}")
                hechas.append(p)

        self.guardar()
        return hechas

    def quitar(self, tipo: str, valor: str) -> bool:
        lista = self.remitentes if tipo == "remitente" else self.temas if tipo == "tema" else None
        valor = _norm(valor)

        if lista is None or valor not in lista:
            return False

        lista.remove(valor)
        self.guardar()
        return True


# ---------------------------------------------------------------- clasificar y aprender

def _coincide(termino: str, texto: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(termino)}(?![a-z0-9])", texto))


def clasificar(correo: Correo, mapa: Mapa, urgentes=URGENTES) -> Clasificacion:
    """Urgente por tus reglas, importante por el mapa aprobado, normal si no. Solo mira remitente y asunto (y el
    fragmento para las reglas de urgencia); nunca decide nada más."""
    resultado = Clasificacion(correo)

    if es_inyeccion(f"{correo.remitente}\n{correo.asunto}\n{correo.fragmento}"):
        resultado.sospechoso, resultado.razon = True, "parece una orden para un asistente: no la uso"
        return resultado

    dom = dominio(correo.remitente)
    local = parseaddr(correo.remitente)[1].split("@")[0]          # el nombre visible no cuenta: se falsifica
    texto = _norm(f"{local} {correo.asunto} {correo.fragmento}")

    for regla in urgentes:
        # Del dominio solo cuenta el registrable (spotify.com, uam.mx): «spotify.malo.com» no es Spotify.
        if _coincide(_norm(regla), texto) \
                or (dom and _norm(regla) in dominio_base(dom).split(".")):
            resultado.nivel, resultado.razon = "urgente", f"tu regla «{regla}»"
            return resultado

    if dom and any(dom == r or dom.endswith("." + r) for r in mapa.remitentes):
        resultado.nivel, resultado.razon = "importante", f"remitente aprobado ({dom})"
    elif (tema := next((t for t in mapa.temas if _coincide(t, _norm(f"{correo.asunto} {correo.fragmento}"))), None)):
        resultado.nivel, resultado.razon = "importante", f"tema aprobado «{tema}»"

    return resultado


def aprender(clasificados: list, mapa: Mapa, min_veces: int = MIN_VECES) -> list:
    """Propone al mapa remitentes y temas que se repiten. NO los aprueba: quedan en mapa.propuestas hasta tu
    «aprobar». Lo sospechoso no enseña nada. Devuelve las propuestas nuevas."""
    remitentes, temas = Counter(), Counter()

    for c in clasificados:
        if c.sospechoso:
            continue

        dom = dominio(c.correo.remitente)

        if dom and c.nivel in ("urgente", "importante"):
            remitentes[dom] += 1
        elif dom:
            remitentes[dom] += 0.5               # un remitente normal que insiste cuenta menos

        if c.nivel == "urgente":
            for palabra in set(PALABRA.findall(_norm(c.correo.asunto))):
                if palabra not in RELLENO and not any(_norm(u) == palabra for u in URGENTES):
                    temas[palabra] += 1

    ya = set(mapa.remitentes) | set(mapa.temas) | {p["valor"] for p in mapa.propuestas} | set(mapa.rechazados)
    ya |= {x.split(":", 1)[-1] for x in mapa.rechazados}
    nuevas = []

    for tipo, contador in (("remitente", remitentes), ("tema", temas)):
        for valor, veces in contador.most_common():
            if veces >= min_veces and valor not in ya and f"{tipo}:{valor}" not in mapa.rechazados \
                    and len(mapa.propuestas) + len(nuevas) < MAX_PROPUESTAS:
                nuevas.append({"tipo": tipo, "valor": valor, "veces": int(veces)})

    if nuevas:
        mapa.propuestas += nuevas
        mapa.guardar()

    return nuevas


# ---------------------------------------------------------------- el resumen

def resumen(clasificados: list, desde: datetime | None = None) -> str:
    """"¿Qué me perdí?": urgentes e importantes uno por uno (remitente y asunto), el resto contado."""
    if not clasificados:
        return "Sin correos nuevos" + (f" desde {desde:%d/%m %H:%M}." if desde else ".")

    def linea(c):
        return f"- {avisos.limpio(c.correo.remitente, 60)}: {avisos.limpio(c.correo.asunto, 100)} ({c.razon})"

    urgentes = [c for c in clasificados if c.nivel == "urgente" and not c.sospechoso]
    importantes = [c for c in clasificados if c.nivel == "importante"]
    sospechosos = [c for c in clasificados if c.sospechoso]
    otros = len(clasificados) - len(urgentes) - len(importantes) - len(sospechosos)
    partes = [f"{len(clasificados)} correos" + (f" desde {desde:%d/%m %H:%M}" if desde else "") + "."]

    if urgentes:
        partes += [f"Urgentes ({len(urgentes)}):", *map(linea, urgentes)]

    if importantes:
        partes += [f"Importantes por tu mapa ({len(importantes)}):", *map(linea, importantes)]

    if sospechosos:
        partes.append(f"{len(sospechosos)} con texto que parece una orden para un asistente: no lo muestro ni lo uso.")

    partes.append(f"Otros: {otros} (sin detalle).")
    return "\n".join(partes)


def leer_y_clasificar(fuente: FuenteCorreo, mapa: Mapa, desde=None, bitacora=None, ahora=None):
    """Lee (solo lectura, con tope), clasifica, propone al mapa y anota en la bitácora cuántos leyó."""
    correos = fuente.listar(desde, MAX_CORREOS)[:MAX_CORREOS]
    avisos.registrar("leer", fuente.nombre, "", len(correos), ruta=bitacora, ahora=ahora)
    clasificados = [clasificar(c, mapa) for c in correos]
    aprender(clasificados, mapa)
    return clasificados


# ---------------------------------------------------------------- el comando

def comando_correo(brain, resto, engine, ask, fuente=None, mapa=None, bitacora=None, ahora=None) -> str:
    if not flag_2x.activo(getattr(brain, "settings", None)):
        return avisos.FLAG_APAGADO

    mapa = mapa or getattr(brain, "mapa_correo", None) or Mapa()
    palabras = str(resto or "").split()
    accion = palabras[0].lower() if palabras else "resumen"

    if accion == "mapa":
        filas = [f"Remitentes aprobados: {', '.join(mapa.remitentes) or 'ninguno'}",
                 f"Temas aprobados: {', '.join(mapa.temas) or 'ninguno'}",
                 f"Reglas urgentes (tuyas): {', '.join(URGENTES)}"]
        filas += [f"Propuesta {i}: {p['tipo']} «{p['valor']}» ({p['veces']} veces) → /avisos correo aprobar {i}"
                  for i, p in enumerate(mapa.propuestas, 1)]
        return "\n".join(filas)

    if accion in ("aprobar", "rechazar"):
        hechas = (mapa.aprobar if accion == "aprobar" else mapa.rechazar)(palabras[1:])
        return (f"{'Aprobé' if accion == 'aprobar' else 'Descarté'}: " + ", ".join(f"{p['tipo']} «{p['valor']}»" for p in hechas)
                if hechas else f"Uso: /avisos correo {accion} <número de la propuesta> (mira /avisos correo mapa)")

    if accion == "quitar":
        if len(palabras) < 3 or not mapa.quitar(palabras[1].lower(), " ".join(palabras[2:])):
            return "Uso: /avisos correo quitar remitente|tema <valor> (debe estar en el mapa)"

        return "Quitado del mapa."

    if accion != "resumen":
        return "Uso: /avisos correo resumen | mapa | aprobar <n> | rechazar <n> | quitar remitente|tema <valor>"

    fuente = fuente or getattr(brain, "fuente_correo", None)

    if fuente is None:
        return SIN_FUENTE

    try:
        clasificados = leer_y_clasificar(fuente, mapa, mapa.visto, bitacora, ahora)
    except NoConectado as error:
        return str(error)
    except Exception as error:
        return f"No pude leer el correo ({type(error).__name__})."

    texto = resumen(clasificados, mapa.visto)
    mapa.visto = ahora or datetime.now()
    mapa.guardar()

    if mapa.propuestas:
        texto += f"\nTengo {len(mapa.propuestas)} propuestas para tu mapa: /avisos correo mapa"

    return texto
