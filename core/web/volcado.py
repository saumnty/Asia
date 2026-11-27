"""¿Hay un volcado de la Wikipedia en español más nuevo que el instalado?

    c = comprobar_volcado(engine, transporte, instalado="wikipedia_es_all_maxi_2026-08.zim", ask=pregunta)
    c.hay_nuevo, c.mensaje     # True, "Hay un volcado nuevo…: 2026-10, 45G (instalado: 2026-08). …"

Mirar el índice es una consulta de nivel red (Request("web", "consultar",
"download.kiwix.org")): en modo local o sin permiso, no se mira. Descargar es otra
pregunta (Request("web", "descargar", …)) y hoy solo existe en simulación:
descargar_volcado exige el sí y un transporte inyectado, y se niega con el
transporte real (un volcado pesa decenas de GB y necesita otra forma de bajarse).
"""
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

from core.permissions.rules import Request
from core.provenance import PUBLICA
from core.web.transporte import ErrorTransporte, servidor_de

INDICE = "https://download.kiwix.org/zim/wikipedia/"
DOMINIO = "download.kiwix.org"
VARIANTE = "maxi"
MAX_INDICE = 4_000_000
MAX_SIMULADO = 64 * 1024 * 1024
NOMBRE = re.compile(r"wikipedia_es_all(?:_(?P<variante>[a-z]+))?_(?P<fecha>\d{4}-\d{2})\.zim")
FILA = re.compile(
    r'href="(?P<nombre>wikipedia_es_all[\w.-]*\.zim)"[^>]*>.*?</a>'
    r"(?:\s*(?:</td>\s*<td[^>]*>)?\s*(?P<dia>\d{4}-\d{2}-\d{2})(?:\s+\d{2}:\d{2}(?::\d{2})?)?)?"
    r"(?:\s*(?:</td>\s*<td[^>]*>)?\s*(?P<tamano>\d[\d.,]*\s?[KMGT]?(?:i?B)?)(?![\w-]))?",
    re.IGNORECASE)


@dataclass(frozen=True)
class Volcado:
    nombre: str
    url: str
    fecha: str          # "2026-10": la edición
    tamano: str         # como lo da el índice: "45G"; "" si no lo dice
    variante: str       # maxi, nopic, mini…


@dataclass(frozen=True)
class Comprobacion:
    ok: bool                         # se pudo mirar
    hay_nuevo: bool = False
    instalado: str = ""              # edición instalada ("" si ninguna)
    disponible: Volcado | None = None
    mensaje: str = ""
    motivo: str = ""                 # si no ok: "sin permiso", "modo local…", "fallo de red…"


@dataclass(frozen=True)
class DescargaVolcado:
    ok: bool
    motivo: str = ""
    ruta: str = ""
    bytes: int = 0


def edicion_de(nombre_o_ruta) -> str:
    """"2026-10" del nombre de un .zim de la Wikipedia en español, de una fecha suelta, o ""."""
    texto = Path(str(nombre_o_ruta or "")).name
    hallado = NOMBRE.search(texto) or re.fullmatch(r"(?P<fecha>\d{4}-\d{2})(?:-\d{2})?", texto)
    return hallado.group("fecha") if hallado else ""


def variante_de(nombre_o_ruta) -> str:
    hallado = NOMBRE.search(Path(str(nombre_o_ruta or "")).name)
    return (hallado.group("variante") or "") if hallado else ""


def volcados_en(html: str, indice: str = INDICE) -> list:
    """Los volcados de la Wikipedia en español que lista el índice (HTML de un listado de archivos)."""
    volcados = {}

    for fila in FILA.finditer(html or ""):
        nombre = NOMBRE.fullmatch(fila.group("nombre"))

        if nombre:
            volcados[fila.group("nombre")] = Volcado(
                fila.group("nombre"), urljoin(indice, fila.group("nombre")), nombre.group("fecha"),
                (fila.group("tamano") or "").strip(), nombre.group("variante") or "")

    return sorted(volcados.values(), key=lambda v: (v.fecha, v.nombre))


def _negado(permiso) -> str:
    regla = permiso.decision.regla if permiso.decision else ""
    return {"modo-local": "modo local: no sale nada",
            "desatendido": "sin nadie presente: negado y registrado"}.get(regla, "sin permiso")


def comprobar_volcado(engine, transporte, instalado="", ask=None, variante: str = "", indice: str = INDICE) -> Comprobacion:
    """Mira (con permiso de red) si hay un volcado más nuevo que el instalado, y lo dice con fecha y tamaño.

    instalado: el nombre o la ruta del .zim instalado, o su edición ("2026-08"); vacío si no hay.
    variante: maxi, nopic, mini…; por defecto la del instalado y, si no se sabe, maxi.
    """
    edicion = edicion_de(instalado)
    variante = variante or variante_de(instalado) or VARIANTE
    dominio = servidor_de(indice)
    permiso = engine.authorize(
        Request("web", "consultar", dominio, etiquetas=frozenset({PUBLICA}),
                detalle="Miraría si hay un volcado nuevo de la Wikipedia en español."), ask=ask)

    if not permiso.permitido:
        return Comprobacion(False, instalado=edicion, motivo=_negado(permiso))

    try:
        respuesta = transporte.get(indice, max_bytes=MAX_INDICE)
    except ErrorTransporte as error:
        return Comprobacion(False, instalado=edicion, motivo=f"fallo de red ({error})")

    if not respuesta.ok:
        return Comprobacion(False, instalado=edicion, motivo=f"HTTP {respuesta.status}")

    candidatos = [v for v in volcados_en(respuesta.texto(), indice) if v.variante == variante]

    if not candidatos:
        return Comprobacion(False, instalado=edicion, motivo=f"el índice no lista volcados «{variante}» en español")

    ultimo = candidatos[-1]
    tamano = f", {ultimo.tamano}" if ultimo.tamano else ", tamaño sin indicar"

    if edicion and ultimo.fecha <= edicion:
        return Comprobacion(True, False, edicion, ultimo,
                            f"La Wikipedia instalada ({edicion}) está al día: el último volcado es de {ultimo.fecha}.")

    tengo = f"instalado: {edicion}" if edicion else "no hay ninguno instalado"
    return Comprobacion(True, True, edicion, ultimo,
                        f"Hay un volcado nuevo de la Wikipedia en español: {ultimo.fecha}{tamano} ({tengo}). "
                        f"Descargarlo es otra pregunta.")


def descargar_volcado(volcado: Volcado, destino, engine, transporte, ask=None) -> DescargaVolcado:
    """Descarga simulada de un volcado: exige el sí (nivel red, se pregunta cada vez) y un transporte
    inyectado. Con el transporte real se niega sin preguntar: la descarga de verdad no está hecha."""
    if transporte is None or getattr(transporte, "real", True):
        return DescargaVolcado(False, "la descarga real del volcado todavía no está implementada")

    if servidor_de(volcado.url) != DOMINIO or not volcado.url.lower().startswith("https://") \
            or not NOMBRE.fullmatch(volcado.nombre):
        return DescargaVolcado(False, "ese volcado no es de download.kiwix.org")

    destino = Path(destino)

    if destino.suffix.lower() != ".zim" or destino.exists():
        return DescargaVolcado(False, "el destino tiene que ser un .zim que no exista")

    permiso = engine.authorize(
        Request("web", "descargar", DOMINIO, etiquetas=frozenset({PUBLICA}),
                detalle=f"{volcado.nombre} ({volcado.tamano or 'tamaño sin indicar'}) → {destino.name}"), ask=ask)

    if not permiso.permitido:
        return DescargaVolcado(False, _negado(permiso))

    try:
        respuesta = transporte.get(volcado.url, max_bytes=MAX_SIMULADO)
    except ErrorTransporte as error:
        return DescargaVolcado(False, f"fallo de red ({error})")

    if not respuesta.ok or respuesta.truncada or not respuesta.cuerpo:
        return DescargaVolcado(False, f"HTTP {respuesta.status}" if not respuesta.ok else "descarga incompleta")

    parcial = destino.with_name(destino.name + ".parcial")
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial.write_bytes(respuesta.cuerpo)
    os.replace(parcial, destino)
    return DescargaVolcado(True, "", str(destino), len(respuesta.cuerpo))
