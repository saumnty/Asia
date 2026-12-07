"""Autoinstalación de servidores MCP: SOLO LA POLÍTICA. Este módulo nunca instala, descarga ni lanza nada.

Decide qué hay que hacer con un servidor candidato antes de que otra capa (que no existe todavía) lo instale:
- AUTORIZADO: es oficial (editor de una lista corta y fija) O se verificó en un sandbox sin red (arrancó, listó sus
  herramientas y no tocó nada fuera) con el MISMO hash que se va a instalar. Aun así, instalar se anota en la bitácora.
- RECORDADO: ya dijiste que sí a ese mismo paquete, versión y hash.
- PEDIR: todo lo demás necesita tu «sí», y ese «sí» se recuerda para ese hash exacto (una versión nueva vuelve a preguntar).
- NEGAR: instalar es salir a la red, así que en modo local se niega sin preguntar; también un candidato sin hash,
  de origen desconocido, o que pide ejecutarse al instalarse.
"""
import json
from dataclasses import dataclass
from pathlib import Path

from core.x2.comun import modo
from core.flag_2x import activo

AUTORIZADO, RECORDADO, PEDIR, NEGAR = "autorizado", "recordado", "pedir", "negar"
ORIGENES = ("npm", "pypi", "github", "docker")
# (origen, editor) de los servidores oficiales. Una lista corta y fija: no se amplía por ajustes.
# PyPI no tiene espacios de nombre (cualquiera publica «mcp-server-x»): nunca es oficial por su nombre; va por sandbox o por tu «sí».
OFICIALES = frozenset({("npm", "@modelcontextprotocol"), ("github", "modelcontextprotocol")})


@dataclass(frozen=True)
class Decision:
    accion: str
    motivo: str

    @property
    def sin_preguntar(self) -> bool:
        return self.accion in (AUTORIZADO, RECORDADO)


def clave(candidato: dict) -> str:
    return "|".join(str(candidato.get(k, "")) for k in ("origen", "nombre", "version", "hash"))


# El nombre tiene que estar DENTRO del espacio del editor oficial: el campo «editor» lo escribe el candidato, el nombre es lo que se instala.
PREFIJOS_OFICIALES = {"npm": "@modelcontextprotocol/", "github": "modelcontextprotocol/"}


def es_oficial(candidato: dict) -> bool:
    origen, nombre = candidato.get("origen"), str(candidato.get("nombre", "")).lower()
    if (origen, str(candidato.get("editor", "")).lower()) not in OFICIALES:
        return False
    return nombre.startswith(PREFIJOS_OFICIALES.get(origen, "\0"))


def verificado(candidato: dict, sandbox) -> bool:
    """El resultado del sandbox cubre ESTE hash, sin red, y el servidor arrancó y listó herramientas."""
    return (isinstance(sandbox, dict) and sandbox.get("hash") == candidato.get("hash") and sandbox.get("sin_red") is True
            and sandbox.get("arranco") is True and int(sandbox.get("herramientas", 0) or 0) > 0
            and sandbox.get("escrituras_fuera", True) is False)


class Recordados:
    """Los «sí» ya dados, por clave (origen, nombre, versión, hash). JSON en `ruta`."""

    def __init__(self, ruta):
        self.ruta = Path(ruta)

    def _leer(self) -> list:
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
            return datos if isinstance(datos, list) else []
        except (OSError, ValueError):
            return []

    def hay(self, candidato) -> bool:
        return clave(candidato) in self._leer()

    def recordar(self, candidato):
        datos = self._leer()
        if clave(candidato) not in datos:
            datos.append(clave(candidato))
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            self.ruta.write_text(json.dumps(datos, indent=1), encoding="utf-8")


def decidir(candidato: dict, settings, recordados: Recordados, sandbox=None) -> Decision:
    if not activo(settings):
        return Decision(NEGAR, "esto es de 2.x: enciende asia_2_x")
    if modo(settings) == "local":
        return Decision(NEGAR, "instalar sale a la red y el modo es local")
    if candidato.get("origen") not in ORIGENES or not candidato.get("nombre") or not candidato.get("hash"):
        return Decision(NEGAR, "falta el origen, el nombre o el hash exacto de lo que se instalaría")
    if candidato.get("ejecuta_al_instalar") is True:
        return Decision(NEGAR, "ejecuta código al instalarse (postinstall, setup.py): no se autoriza solo")
    if candidato.get("ejecuta_al_instalar") is not False:
        return Decision(PEDIR, "no consta que NO ejecute código al instalarse: necesita tu «sí»")
    if es_oficial(candidato):
        return Decision(AUTORIZADO, "servidor oficial")
    if verificado(candidato, sandbox):
        return Decision(AUTORIZADO, "verificado en un sandbox sin red con este mismo hash")
    if recordados.hay(candidato):
        return Decision(RECORDADO, "ya dijiste que sí a este paquete, versión y hash")
    return Decision(PEDIR, "no es oficial ni está verificado: necesita tu «sí»")


def registrar_si(candidato: dict, recordados: Recordados, settings=None):
    """Tras tu «sí» a un candidato que pedía permiso: se recuerda para ese hash (solo con asia_2_x encendido)."""
    if settings is None or not activo(settings):
        return
    recordados.recordar(candidato)
