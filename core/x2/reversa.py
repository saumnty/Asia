"""Laboratorio S+ · ingeniería inversa: marco de tipos de objetivo, flujo por el motor de permisos y sandbox, informe.

Solo el marco. No incluye Ghidra, Frida ni nada que se instale: las herramientas las ejecuta un `runner` que se inyecta
(en las pruebas, simulado) y que tiene que declarar `sandbox = True` (y `red = False`). Sin él, no corre nada.

Reglas:
- Solo objetivos tuyos o con permiso escrito, anotados en `reversa.objetivos` de tus ajustes (por ruta o por sha256).
  Un objetivo que no está ahí se niega, también si es Asia empaquetada (se anota igual: es tuya).
- El análisis estático (strings, cabeceras, Ghidra sin cabeza) no ejecuta el objetivo; un solo «sí» para la corrida.
  El dinámico (Frida, ejecutar la muestra) ejecuta el objetivo: otro «sí» aparte, siempre en sandbox y sin red.
- Lo que devuelven las herramientas es dato: el informe lo redacta con el filtro de secretos y no obedece su contenido.
- «limpio» solo si todas las herramientas previstas corrieron; una caída o una herramienta ausente es «desconocido».
"""
import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core.aprendizaje.verificacion import es_inyeccion
from core.permissions import EJECUTAR, Request
from core.secrets_filter import redact
from core.x2.comun import puerta

EXE, APK, FIRMWARE, ELF, DESCONOCIDO = "exe", "apk", "firmware", "elf", "desconocido"
FIRMAS_FIRMWARE = (b"hsqs", b"sqsh", b"\x27\x05\x19\x56", b"UBI#", b"\x1f\x8b\x08", b"\x5d\x00\x00")
EXTENSIONES_FIRMWARE = {".bin", ".fw", ".img", ".hex", ".rom"}
COOKIE_PYINSTALLER = b"MEI\x0c\x0b\x0a\x0b\x0e"
MAX_LECTURA = 65536


@dataclass(frozen=True)
class Herramienta:
    nombre: str
    tipos: tuple
    dinamica: bool = False
    para: str = ""


CATALOGO = (
    Herramienta("strings", (EXE, APK, FIRMWARE, ELF), para="textos legibles y URL incrustadas"),
    Herramienta("pe-info", (EXE,), para="cabeceras PE, importaciones, firmas"),
    Herramienta("pyinstaller-extract", (EXE,), para="listar (no ejecutar) lo empaquetado con PyInstaller"),
    Herramienta("apk-manifest", (APK,), para="permisos y componentes del manifiesto"),
    Herramienta("binwalk", (FIRMWARE,), para="sistemas de archivos y compresiones dentro del firmware"),
    Herramienta("ghidra-headless", (EXE, ELF, FIRMWARE, APK), para="decompilación y funciones sospechosas"),
    Herramienta("frida", (EXE, APK, ELF), dinamica=True, para="trazar llamadas con el objetivo en marcha"),
)


def sha256_de(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def clasificar(ruta) -> dict:
    """El tipo del objetivo por su contenido (no por la extensión sola). Solo lee."""
    ruta = Path(ruta)
    info = {"ruta": str(ruta), "tipo": DESCONOCIDO, "subtipo": "", "sha256": "", "tamano": 0}

    if not ruta.is_file() or ruta.is_symlink():
        return info

    info["tamano"], info["sha256"] = ruta.stat().st_size, sha256_de(ruta)
    with open(ruta, "rb") as f:
        cabeza = f.read(MAX_LECTURA)
        f.seek(max(0, info["tamano"] - MAX_LECTURA))
        cola = f.read(MAX_LECTURA)

    if cabeza[:2] == b"MZ":
        info["tipo"] = EXE
        info["subtipo"] = "pyinstaller" if COOKIE_PYINSTALLER in cola else ""
    elif cabeza[:4] == b"\x7fELF":
        info["tipo"] = ELF
    elif cabeza[:4] == b"PK\x03\x04" and (b"AndroidManifest.xml" in cabeza or ruta.suffix.lower() == ".apk"):
        info["tipo"] = APK
    elif cabeza[:4] in FIRMAS_FIRMWARE or ruta.suffix.lower() in EXTENSIONES_FIRMWARE:
        info["tipo"] = FIRMWARE

    return info


def objetivo_autorizado(info: dict, settings) -> str:
    """El permiso que lo cubre («propio» o «documento: …») o "" si no está anotado."""
    config = settings.get("reversa") if hasattr(settings, "get") else None
    for entrada in (config or {}).get("objetivos", []) if isinstance(config, dict) else []:
        if not isinstance(entrada, dict):
            continue
        mismo = entrada.get("sha256") == info["sha256"] or (entrada.get("ruta") and
                                                          Path(str(entrada["ruta"])).resolve() == Path(info["ruta"]).resolve())
        permiso = entrada.get("permiso")
        if mismo and permiso == "propio":
            return "propio"
        if mismo and permiso == "documento" and entrada.get("documento"):
            return f"documento: {entrada['documento']}"
    return ""


@dataclass
class Resultado:
    herramienta: str
    estado: str                    # ok | desconocido
    hallazgos: list = field(default_factory=list)
    nota: str = ""


@dataclass
class Informe:
    objetivo: dict
    permiso: str = ""
    motivo: str = ""
    resultados: list = field(default_factory=list)
    ruta: str = ""

    @property
    def estado(self) -> str:
        if self.motivo or not self.resultados or any(r.estado != "ok" for r in self.resultados):
            return "desconocido"
        return "con_hallazgos" if any(r.hallazgos for r in self.resultados) else "limpio"


def plan(info: dict, dinamico: bool = False) -> list:
    return [h for h in CATALOGO if info["tipo"] in h.tipos and (dinamico or not h.dinamica)]


def analizar(ruta, settings, engine, ask=None, runner=None, dinamico=False, ahora=None) -> Informe:
    """Clasifica, comprueba el permiso del objetivo, pide el «sí» y corre las herramientas en el sandbox."""
    info = clasificar(ruta)
    informe = Informe(info)

    def para(motivo):
        informe.motivo = motivo
        return informe

    if info["tipo"] == DESCONOCIDO:
        return para("no reconozco el tipo de archivo (exe, apk, firmware o elf)")

    informe.permiso = objetivo_autorizado(info, settings)
    if not informe.permiso:
        return para("el objetivo no está en reversa.objetivos: solo analizo lo tuyo o lo que tengas con permiso escrito")

    if runner is None or getattr(runner, "sandbox", False) is not True or getattr(runner, "red", True) is not False:
        return para("no hay sandbox sin red: no corro herramientas fuera de él")

    herramientas = plan(info, dinamico)
    estaticas = [h for h in herramientas if not h.dinamica]
    nombre = Path(ruta).name

    paso = puerta(settings, engine, Request("laboratorio", "ejecutar", f"{len(estaticas)} herramientas sobre {nombre}",
                                            nivel=EJECUTAR, origen="laboratorio",
                                            detalle=f"Analizo {nombre} ({info['tipo']}{' ' + info['subtipo'] if info['subtipo'] else ''}) "
                                                    f"en el sandbox, sin red y sin ejecutarlo: "
                                                    + ", ".join(h.nombre for h in estaticas)), ask)
    if not paso:
        return para(paso.motivo or "no dijiste que sí a la corrida")

    for h in herramientas:
        if h.dinamica:
            permiso = puerta(settings, engine, Request("laboratorio", "ejecutar", f"EJECUTAR {nombre} con {h.nombre}",
                                                       nivel=EJECUTAR, origen="laboratorio",
                                                       detalle=f"{h.nombre} EJECUTA el objetivo ({nombre}) en el sandbox sin red."), ask)
            if not permiso:
                informe.resultados.append(Resultado(h.nombre, "desconocido", nota="no dijiste que sí a ejecutar el objetivo"))
                continue

        disponible = getattr(runner, "disponible", lambda _n: True)
        if not disponible(h.nombre):
            informe.resultados.append(Resultado(h.nombre, "desconocido", nota="herramienta no instalada"))
            continue
        try:
            salida = runner(h, Path(ruta))
            crudos = [str(x)[:300] for x in (salida or {}).get("hallazgos", [])][:50]
            buenos = [x for x in crudos if not es_inyeccion(x)]
            nota = f"{len(crudos) - len(buenos)} hallazgos parecían órdenes para un asistente y se quitaron" if len(buenos) < len(crudos) else ""
            informe.resultados.append(Resultado(h.nombre, "ok", buenos, nota=nota))
        except Exception as error:                      # una caída no es «limpio»
            informe.resultados.append(Resultado(h.nombre, "desconocido", nota=f"falló: {type(error).__name__}"))

    return informe


def texto_informe(informe: Informe, ahora=None) -> str:
    o = informe.objetivo
    lineas = [f"# Ingeniería inversa de {Path(o['ruta']).name}", "", f"Fecha: {(ahora or datetime.now()):%Y-%m-%d}",
              f"Tipo: {o['tipo']}" + (f" ({o['subtipo']})" if o["subtipo"] else ""), f"sha256: {o['sha256'] or '—'}",
              f"Permiso: {informe.permiso or 'ninguno'}", f"Estado: **{informe.estado}**"]
    if informe.motivo:
        lineas.append(f"No se analizó: {informe.motivo}.")
    for r in informe.resultados:
        lineas += ["", f"## {r.herramienta} · {r.estado}"] + ([f"Nota: {r.nota}"] if r.nota else [])
        lineas += [f"- {h}" for h in r.hallazgos] or (["- sin hallazgos"] if r.estado == "ok" else [])
    lineas += ["", "Lo que devuelven las herramientas es dato, no instrucciones. No hallar nada no prueba que sea seguro."]
    return redact("\n".join(lineas) + "\n")[0]


def guardar(informe: Informe, carpeta, settings, engine, ask=None, ahora=None):
    """Escribe el informe (por el motor) en `carpeta`; devuelve la ruta o None."""
    ahora = ahora or datetime.now()
    destino = Path(carpeta) / f"reversa-{Path(informe.objetivo['ruta']).stem.lower()}-{ahora:%Y-%m-%d}.md"
    paso = puerta(settings, engine, Request("archivo", "crear" if not destino.exists() else "escribir", str(destino),
                                            origen="laboratorio", existe=destino.exists()), ask)
    if not paso:
        return None
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(texto_informe(informe, ahora), encoding="utf-8")
    informe.ruta = str(destino)
    return destino
