"""/laboratorio binario|apk|firmware <ruta> (S+, detrás de asia_2_x): análisis estático, informe en docs/laboratorio/.

Nada se ejecuta. Flujo: el motor de permisos autoriza la LECTURA del archivo (fuera de las carpetas permitidas pide «sí») y la
ESCRITURA del informe; el lector parsea bytes con topes; el informe lo redacta el código. No interviene ningún modelo: lo leído
es dato, nunca orden. `/laboratorio` a secas sigue siendo el de repos de 2.0 (core/comandos2.py).
"""
import struct
import zipfile
import zlib
from pathlib import Path

from core import paths
from core.permissions import LEER, Request
from core.session import Session
from core.x2.comun import puerta
from core.x2.lab import apk, elf, firmware, informe, pe

SUBCOMANDOS = ("binario", "apk", "firmware", "comparar", "adaptador", "adaptadores", "explicar", "dinamico", "fuente", "artex", "revisar")
MAX_TAMANO = 128 * 1024 * 1024          # igual que el tope del motor para el Laboratorio
USO = ("Uso: /laboratorio binario <ruta> (PE/.exe/.dll o ELF) · /laboratorio apk <ruta> · /laboratorio firmware <ruta> · "
       "/laboratorio comparar <a> <b> · /laboratorio explicar <informe> · /laboratorio adaptador <ghidra|frida|artex> <objetivo> · /laboratorio dinamico <ruta> (solo PREPARA un paquete para una VM) · /laboratorio fuente <carpeta> [--delegar] (revisa código Dart/Kotlin/Java/Python como texto) · /laboratorio revisar <carpeta_codigo> [--objetivo URL] (revisión a fondo: código + ARTEX + segunda opinión, un veredicto; con --nueva lanza antes una corrida nueva de ARTEX) · /laboratorio artex <preparar|apagar|guia|aprobar|auditar> (laboratorio ARTEX + Camelot, según docs/laboratorio/ARTEX_RUNBOOK.md). "
       "Nunca ejecuto lo que analizo.")
LECTORES = {"binario": None, "apk": apk, "firmware": firmware}


def es_subcomando(texto) -> bool:
    palabras = str(texto or "").split(maxsplit=1)
    return bool(palabras) and palabras[0].lower() in SUBCOMANDOS


def detectar(ruta: Path) -> str:
    """pe | elf | apk | desconocido, por el contenido (no por la extensión)."""
    with open(ruta, "rb") as f:
        cabeza = f.read(4096)
    if cabeza[:2] == b"MZ":
        return "pe"
    if cabeza[:4] == b"\x7fELF":
        return "elf"
    if cabeza[:4] == b"PK\x03\x04":
        return "zip"
    return "desconocido"


def resolver(texto) -> Path:
    ruta = Path(str(texto).strip().strip('"')).expanduser()
    return ruta if ruta.is_absolute() else Session.get_user_cwd() / ruta


def carpeta_informes(brain) -> Path:
    return Path(getattr(brain, "carpeta_laboratorio", None) or paths.PROJECT_ROOT / "docs" / "laboratorio")


def validar(ruta: Path):
    """Motivo de rechazo o None. No sigue enlaces ni abre carpetas o dispositivos."""
    try:
        if ruta.is_symlink():
            return "Es un enlace: no lo sigo (podría apuntar a otro sitio)."
        if not ruta.is_file():
            return "No es un archivo."
        if ruta.stat().st_size > MAX_TAMANO:
            return "Pesa más de 128 MB: no lo leo."
        if ruta.stat().st_size == 0:
            return "Está vacío."
    except OSError as error:
        return f"No pude mirarlo ({type(error).__name__})."
    return None


def _huella(ruta: Path):
    """(dispositivo, inodo, tamaño, mtime) para notar que lo leído no es otro archivo puesto en medio (hueco TOCTOU)."""
    try:
        e = ruta.stat()
        return (e.st_dev, e.st_ino, e.st_size, e.st_mtime_ns)
    except OSError:
        return None


def autorizar_lectura(brain, engine, ask, ruta: Path):
    return puerta(brain.settings, engine, Request("laboratorio", "leer", str(ruta), nivel=LEER, origen="laboratorio",
                                                  detalle="Lo leo para analizarlo en estático: no lo ejecuto."), ask)


def guardar(brain, engine, ask, analisis, ahora=None):
    """Escribe el informe (por el motor) y devuelve su ruta, o None si no se pudo o no dijiste que sí."""
    from datetime import datetime

    ahora = ahora or datetime.now()
    nombre = "".join(c if c.isalnum() or c in "-_" else "_" for c in Path(analisis.ruta).stem.lower())[:40] or "archivo"
    destino = carpeta_informes(brain) / f"estatico-{analisis.tipo}-{nombre}-{analisis.sha256[:8]}-{ahora:%Y-%m-%d}.md"
    existe = destino.exists()
    paso = puerta(brain.settings, engine, Request("archivo", "escribir" if existe else "crear", str(destino), origen="laboratorio",
                                                  existe=existe), ask)
    if not paso:
        return None
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(informe.texto_informe(analisis, ahora), encoding="utf-8")
    except (OSError, KeyError, ValueError, TypeError, IndexError):
        return None
    return destino


def resumen(analisis, destino) -> str:
    L = [f"Análisis estático de {informe.seguro(Path(analisis.ruta).name, 60)} ({analisis.tipo}, {analisis.tamano} bytes)",
         f"sha256: {analisis.sha256 or '—'}", f"Riesgo estimado por las señales: {informe.riesgo(analisis)}"]
    L += [f"No se pudo leer: {informe.seguro(e)}" for e in analisis.errores]
    if analisis.tipo == "apk" and "librerias_nativas" in analisis.datos:      # se ve aquí, no solo en el informe
        d = analisis.datos
        nativas = [informe.seguro(n.rsplit("/", 1)[-1], 60) for n in d["librerias_nativas"]]
        nombres = list(dict.fromkeys(nativas))
        L.append(("Flutter: sí · " if d.get("flutter") else "Flutter: no lo veo · ") + f"Librerías nativas (.so): {len(nativas)}"
                 + (f" ({', '.join(d['abis'])}): {', '.join(nombres[:6])}{'…' if len(nombres) > 6 else ''}" if nativas else ""))
    for h in analisis.ordenados()[:8]:
        L.append(f"  · [{h.nivel}] {informe.seguro(h.texto, 200)}")
    if len(analisis.hallazgos) > 8:
        L.append(f"  … y {len(analisis.hallazgos) - 8} señales más en el informe")
    L.append(f"Informe: {destino}" if destino else "(No guardé el informe.)")
    L.append("No ejecuté nada. No ver señales no prueba que sea seguro; lo que no pude ver está en el informe.")
    return "\n".join(L)


def analizar(sub, ruta: Path):
    """(analisis, motivo_de_rechazo): el lector que toca según el subcomando y el contenido real."""
    tipo = detectar(ruta)
    if sub == "binario":
        if tipo == "pe":
            return pe.analizar_archivo(ruta), None
        if tipo == "elf":
            return elf.analizar_archivo(ruta), None
        return None, "No es un PE ni un ELF (por su contenido). Para un .apk usa /laboratorio apk; para otros, /laboratorio firmware."
    if sub == "apk":
        if tipo != "zip":
            return None, "No es un zip: un APK lo es."
        return apk.analizar_archivo(ruta), None
    return firmware.analizar_archivo(ruta), None


def manejar(brain, resto, engine, ask) -> str:
    palabras = str(resto or "").strip().split(maxsplit=1)
    sub = palabras[0].lower() if palabras else ""
    argumento = palabras[1].strip() if len(palabras) > 1 else ""

    if sub == "dinamico":
        from core.x2.lab import dinamico
        return dinamico.preparar(brain, argumento, engine, ask)

    if sub == "artex":
        from core.x2.lab import banco_pruebas
        return banco_pruebas.manejar(brain, argumento, engine, ask)

    if sub == "revisar":
        from core.x2.lab import revisar
        return revisar.manejar(brain, argumento, engine, ask)

    if sub == "fuente":
        from core.x2.lab import fuente_cmd
        return fuente_cmd.manejar(brain, argumento, engine, ask)

    if sub == "explicar":
        from core.x2.lab import redactor
        return redactor.explicar(brain, argumento, engine, ask)

    if sub in ("comparar", "adaptador", "adaptadores"):
        from core.x2.lab import extras
        return extras.manejar(brain, sub, argumento, engine, ask)

    if sub not in LECTORES or not argumento:
        return USO

    ruta = resolver(argumento)
    paso = autorizar_lectura(brain, engine, ask, ruta)
    if not paso:
        return paso.motivo or "Sin permiso para leer ese archivo."
    motivo = validar(ruta)
    if motivo:
        return motivo
    huella = _huella(ruta)
    try:
        analisis, motivo = analizar(sub, ruta)
        if huella is None or _huella(ruta) != huella:
            return "El archivo cambió mientras lo leía (o no pude verificarlo): no confío en este análisis."
    except (OSError, ValueError, OverflowError, MemoryError, IndexError, KeyError, struct.error, zipfile.BadZipFile, RuntimeError,
            NotImplementedError, EOFError, zlib.error, RecursionError, UnicodeError) as error:
        return f"El lector falló con este archivo ({type(error).__name__}): no puedo decir nada de él."
    if motivo:
        return motivo
    return resumen(analisis, guardar(brain, engine, ask, analisis))
