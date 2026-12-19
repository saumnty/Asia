"""2.x · capa tipo CLI-Anything (HKUDS, Apache-2.0) para ejecutar CLIs: auditar → lista blanca → tu «sí» → bitácora.
Solo con asia_2_x. SIMULADO: este módulo nunca lanza un proceso; si no hay un `runner` en sandbox sin red, devuelve lo que haría.

- Siempre se audita la orden ANTES de preguntar: si la auditoría la niega, ni se pregunta.
- Lista blanca de binarios (settings["cli_2x"]["binarios"], vacía por defecto = nada permitido), por nombre sin ruta. Lo que
  instala o descarga (cli-hub, npx, pip, git, curl…) o abre otro intérprete está vetado aunque lo pongas en la lista.
- `cli-hub install` automático: prohibido, en cualquier posición de la orden. Nada se instala ni se clona desde aquí.
- Una aprobación por acción (el id de la acción va en la pregunta); sin nadie que conteste, se niega.
- Bitácora JSONL (data/cli/bitacora.jsonl): hora, id, binario, decisión y huella; la orden va sin secretos y recortada.
"""
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core import flag_2x, paths
from core.permissions import EJECUTAR, Request
from core.secrets_filter import redact
from core.x2 import cli_anything
from core.x2.comun import FLAG_APAGADO, puerta, sha256
from core.x2.mcp_autorizar import INSTALADORES, SHELLS

BITACORA = paths.DATA_DIR / "cli" / "bitacora.jsonl"
VETADOS = frozenset({"cli-hub", "clihub", "cli_hub", "git", "ssh", "scp", "sftp", "ftp", "telnet", "nc", "ncat", "curl",
                     "wget", "invoke-webrequest", "iwr", "rm", "rmdir", "del", "erase", "rd", "format", "diskpart", "reg",
                     "regedit", "sudo", "runas", "schtasks", "sc", "net", "netsh", "taskkill", "shutdown", "powershell_ise",
                     "py", "pythonw", "node", "ruby", "perl", "php", "msiexec", "certutil", "bitsadmin", "rundll32",
                     "regsvr32", "wmic", "msbuild", "forfiles", "cmstp", "explorer", "mshta", "wscript", "cscript"}) | INSTALADORES | SHELLS
PATRON_VETADO = re.compile(r"^(?:python|pip|pipx|node|npm)[\d.]*$")
EXTENSIONES = (".exe", ".bat", ".cmd", ".com", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".pyw", ".py", ".msc", ".cpl", ".jar", ".lnk", ".scr")
META = re.compile(r"[&|;<>`\r\n]|\$\(|%[A-Za-z_]+%|\$\{|\$[A-Za-z_]")
URL = re.compile(r"\b[a-z][a-z0-9+.-]*://|(?:^|=)[\\/]{2}", re.I)
RUTA = re.compile(r"^(?:[A-Za-z]:|[\\/]|\.\.?(?:[\\/]|$))|[\\/]|(?:^|[\\/])\.\.(?:[\\/]|$)")
DESTRUCTIVO = re.compile(r"^(?:--?(?:force|f|recursive|r|rf|delete|purge|wipe|uninstall|remove)|-Recurse|-Force)$", re.I)
MAX_ARGS, MAX_ARG, MAX_TOTAL = 32, 500, 1500       # lo que se audita es lo que se muestra entero


@dataclass
class Auditoria:
    ok: bool
    binario: str = ""
    motivos: list = field(default_factory=list)       # por qué se niega
    avisos: list = field(default_factory=list)        # lo que la pregunta debe enseñar


@dataclass
class Accion:
    id: str
    argv: list
    estado: str = "asked"                # asked → decided
    aprobada: bool | None = None
    resultado: str = ""


def nombre_binario(argv0) -> str:
    """El programa sin ruta, extensión ni mayúsculas: C:\\x\\Git.EXE → git."""
    base = str(argv0).strip().strip("\"'").replace("\\", "/").rsplit("/", 1)[-1].lower()
    base = base.rstrip(". ")

    for ext in EXTENSIONES:
        if base.endswith(ext):
            return base[:-len(ext)].rstrip(". ")

    return base


def _lista_blanca(settings) -> set:
    config = settings.get("cli_2x") if hasattr(settings, "get") else None
    lista = config.get("binarios") if isinstance(config, dict) else None
    return {nombre_binario(b) for b in lista if isinstance(b, str)} if isinstance(lista, list) else set()


def _carpeta_trabajo(settings):
    config = settings.get("cli_2x") if hasattr(settings, "get") else None
    c = config.get("carpeta") if isinstance(config, dict) else None
    return Path(c).resolve() if isinstance(c, str) and c else None


def auditar_orden(settings, argv) -> Auditoria:
    """Mira la orden sin ejecutarla. `argv` es una lista (un texto suelto no vale: no hay shell que lo parta)."""
    if not isinstance(argv, (list, tuple)) or not argv or not all(isinstance(a, str) for a in argv):
        return Auditoria(False, "", ["la orden debe ser una lista de textos (programa y argumentos)"])

    informe = Auditoria(True, nombre_binario(argv[0]))

    if len(argv) > MAX_ARGS or any(len(a) > MAX_ARG for a in argv) or sum(len(a) + 1 for a in argv) > MAX_TOTAL:
        informe.motivos.append(f"pasa de {MAX_ARGS} argumentos, de {MAX_ARG} caracteres en uno o de {MAX_TOTAL} en total")

    if any(re.search(r"cli[-_ ]?hub", a, re.I) for a in argv):
        informe.motivos.append("cli-hub (instalar o buscar CLIs por su cuenta) está prohibido")

    if informe.binario in VETADOS or PATRON_VETADO.match(informe.binario):
        informe.motivos.append(f"«{informe.binario}» instala, descarga, borra o abre otro intérprete: vetado")
    elif informe.binario not in _lista_blanca(settings):
        informe.motivos.append(f"«{informe.binario}» no está en tu lista blanca (settings cli_2x.binarios)")

    if re.search(r"[\\/]", str(argv[0])):
        informe.avisos.append("el programa viene con ruta: se compara solo el nombre, pero revisa que sea el tuyo")

    trabajo = _carpeta_trabajo(settings)

    for a in argv[1:]:
        if META.search(a):
            informe.motivos.append("un argumento trae operadores de shell (& | ; < > ` $ %): no se acepta")
        if URL.search(a):
            informe.motivos.append("un argumento es una URL o ruta de red: el CLI no sale a la red desde aquí")
        if DESTRUCTIVO.match(a):
            informe.avisos.append(f"argumento destructivo: {a}")
        for trozo in (a, a.split("=", 1)[1] if "=" in a else ""):
            if not trozo or not RUTA.search(trozo):
                continue

            if trabajo is None:
                informe.motivos.append("un argumento parece una ruta y no hay carpeta de trabajo (cli_2x.carpeta)")
                continue

            try:
                (trabajo / trozo).resolve().relative_to(trabajo)         # una ruta absoluta sustituye a la base
            except (ValueError, OSError):
                informe.motivos.append("una ruta se sale de tu carpeta de trabajo (cli_2x.carpeta)")
        if redact(a)[0] != a:
            informe.avisos.append("un argumento parece llevar un secreto: no se mostrará ni se guardará")

    informe.motivos = list(dict.fromkeys(informe.motivos))
    informe.ok = not informe.motivos
    return informe


def proponer(settings, argv) -> tuple:
    """(Accion, Auditoria). La auditoría va primero; el id es la huella de la orden."""
    if not flag_2x.activo(settings):
        return None, Auditoria(False, "", [FLAG_APAGADO])

    auditoria = auditar_orden(settings, argv)
    ident = sha256(json.dumps(list(argv) if isinstance(argv, (list, tuple)) else str(argv), ensure_ascii=False))[:16]
    return Accion(ident, list(argv) if isinstance(argv, (list, tuple)) else []), auditoria


def _orden_visible(argv) -> str:
    return redact(" ".join(str(a) for a in argv))[0][:200]


def _anotar(bitacora, accion: Accion, auditoria: Auditoria, decision: str, ahora=datetime.now):
    ruta = Path(bitacora or BITACORA)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    linea = {"hora": ahora().isoformat(timespec="seconds"), "id": accion.id, "binario": auditoria.binario,
             "decision": decision, "orden": _orden_visible(accion.argv), "huella": sha256(json.dumps(accion.argv))[:16]}

    with open(ruta, "a", encoding="utf-8") as f:
        f.write(json.dumps(linea, ensure_ascii=False) + "\n")


def ejecutar(settings, engine, argv, ask, runner=None, bitacora=None) -> Accion:
    """auditar → (si pasa) preguntar → bitácora → correr solo en un runner con sandbox y sin red; si no, simulado."""
    accion, auditoria = proponer(settings, argv)

    if accion is None:
        return Accion("-", [], "decided", False, auditoria.motivos[0])

    if not auditoria.ok:
        accion.estado, accion.aprobada = "decided", False
        accion.resultado = "Vetada por la auditoría: " + "; ".join(auditoria.motivos) + "."
        _anotar(bitacora, accion, auditoria, "vetada")
        return accion

    detalle = redact(" ".join(argv))[0] + ("\nAvisos: " + "; ".join(auditoria.avisos) if auditoria.avisos else "")
    paso = puerta(settings, engine, Request(
        "cli:" + auditoria.binario, "ejecutar", f"{accion.id}:{auditoria.binario}", nivel=EJECUTAR, origen="cli",
        pregunta=f"¿Ejecuto la acción {accion.id} con «{auditoria.binario}»? (una sola vez)", detalle=detalle), ask)
    accion.estado, accion.aprobada = "decided", bool(paso)

    if not paso:
        accion.resultado = "No aprobada: no se ejecutó nada."
        _anotar(bitacora, accion, auditoria, "negada")
        return accion

    if runner is None or getattr(runner, "sandbox", False) is not True or getattr(runner, "red", True) is not False:
        accion.resultado = f"[simulado] aprobada pero no se ejecutó: {cli_anything.SIN_SANDBOX}."
        _anotar(bitacora, accion, auditoria, "aprobada-simulado")
        return accion

    try:
        accion.resultado = str(runner(auditoria.binario, list(argv[1:])))[:20000]
        _anotar(bitacora, accion, auditoria, "ejecutada")
    except Exception as error:
        accion.resultado = f"El CLI falló en el sandbox ({type(error).__name__})."
        _anotar(bitacora, accion, auditoria, "fallo")

    return accion
