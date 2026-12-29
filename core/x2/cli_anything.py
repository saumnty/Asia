"""CLI-Anything (HKUDS): llamar CLIs de apps sin MCP, desde una carpeta que ya tienes (solo con asia_2_x).

- /cli aprobar <carpeta>: auditoría estática (core/x2/auditoria_cli) y tu «sí»; guarda el hash de todo el contenido.
- /cli correr <carpeta> [argumentos]: solo lo aprobado y sin cambios, en el sandbox que se inyecte (sandbox=True y
  red=False) y preguntando cada vez. **En Asia no hay ninguno todavía: no se ejecuta nada.**
Aquí no se genera, descarga ni instala ningún CLI (nunca `cli-hub install`).
"""
import os
import shlex
from dataclasses import dataclass
from pathlib import Path

from core import paths
from core.permissions import EJECUTAR, LEER, Request
from core.provenance import HERRAMIENTA, como_dato
from core.rag.exclusions import is_link
from core.session import Session
from core.x2 import auditoria_cli, skills
from core.x2.comun import puerta

USO = ("Uso: /cli · /cli aprobar <carpeta> · /cli correr <carpeta> [argumentos]. Sin sandbox no corre nada y nunca "
       "instala.\nUso: /cli generar <spec.json> | informe <app> | registrar <app> | ejecutar <app> <comando> "
       "[clave=valor ...]")
SIN_SANDBOX = "no hay sandbox sin red: un CLI ajeno no corre fuera de él"
MAX_ARCHIVOS = auditoria_cli.MAX_ARCHIVOS
MAX_BYTES = 20_000_000


@dataclass
class Cli:
    nombre: str         # la ruta real de su carpeta: es la clave de lo aprobado
    carpeta: Path
    hash: str


def _limpio(texto) -> str:
    return "".join(c for c in str(texto) if c == chr(10) or c.isprintable())


def _demasiado_grande(carpeta: Path) -> bool:
    """Antes de leerlo entero para el hash: una carpeta como C:\\ no se recorre."""
    archivos = total = 0

    for raiz, carpetas, nombres in os.walk(carpeta):
        # rglob y os.walk entran en las junctions (Python 3.11): se podan; tiene_enlaces las rechaza después.
        carpetas[:] = [n for n in carpetas if not is_link(os.path.join(raiz, n))]

        for nombre in nombres:
            ruta = os.path.join(raiz, nombre)

            if is_link(ruta):
                continue

            archivos += 1
            total += os.path.getsize(ruta)

            if archivos > MAX_ARCHIVOS or total > MAX_BYTES:
                return True

    return False


def _leer(carpeta: Path) -> Cli:
    if not carpeta.is_dir():
        raise skills.ErrorSkill("no es una carpeta")

    if _demasiado_grande(carpeta):
        raise skills.ErrorSkill(f"pasa de {MAX_ARCHIVOS} archivos o de {MAX_BYTES // 1_000_000} MB")

    if skills.tiene_enlaces(carpeta):
        raise skills.ErrorSkill("tiene enlaces simbólicos o junctions: no se acepta")

    real = carpeta.resolve()
    return Cli(str(real), real, skills.hash_de(real))


def comando_cli(brain, resto, engine, ask) -> str:
    aprobados = skills.Aprobadas(getattr(brain, "cli_aprobados", None) or paths.CLI_APPROVED_FILE)

    try:
        partes = [p.strip('"') for p in shlex.split(resto, posix=False)]
    except ValueError:
        return USO

    if not partes:
        nombres = sorted(aprobados.nombres())
        return "\n".join(["CLIs aprobados:", *(f"- {_limpio(n)}" for n in nombres)]) if nombres else \
            "No has aprobado ningún CLI. /cli aprobar <carpeta>"

    accion = partes[0].lower()

    from core.x2 import cli_generar           # aquí: cli_generar usa cli_capa, que importa este módulo

    if accion in cli_generar.ACCIONES:          # los CLIs que genera Asia con su plantilla
        return cli_generar.comando(brain, partes, engine, ask)

    if accion not in ("aprobar", "correr") or len(partes) < 2 or (accion == "aprobar" and len(partes) != 2):
        return USO

    carpeta = Path(partes[1]).expanduser()
    carpeta = carpeta if carpeta.is_absolute() else Session.get_user_cwd() / carpeta
    paso = puerta(brain.settings, engine, Request("cli", "leer", str(carpeta), nivel=LEER, origen="cli"), ask)

    if not paso:
        return paso.motivo or "Sin permiso para leer esa carpeta."

    try:
        cli = _leer(carpeta)
    except (skills.ErrorSkill, OSError) as error:
        return f"No vale: {_limpio(error)}."

    if accion == "aprobar":
        return aprobar(brain, cli, aprobados, engine, ask)

    return correr(brain, cli, partes[2:], aprobados, engine, ask)


def aprobar(brain, cli: Cli, aprobados, engine, ask) -> str:
    mcp = brain.settings.get("mcp_servers")
    informe = auditoria_cli.auditar(cli.carpeta, brain.settings, engine, ask,
                                    mcp_existentes=list(mcp) if isinstance(mcp, dict) else [])
    nombre = _limpio(cli.carpeta.name)

    if informe.motivo:
        return f"No aprobé «{nombre}»: {_limpio(informe.motivo)}."

    detalle = _limpio(auditoria_cli.texto_informe(informe))
    paso = puerta(brain.settings, engine, Request(
        "cli:" + nombre, "aprobar", f"{nombre}@{cli.hash[:16]}", nivel=EJECUTAR, origen="cli",
        pregunta=f"¿Apruebo el CLI «{nombre}» con el contenido que tiene ahora?", detalle=detalle[:1500]), ask)

    if not paso:
        return f"No aprobé «{nombre}».\n{detalle}"

    if skills.hash_de(cli.carpeta) != cli.hash:
        return f"No aprobé «{nombre}»: cambió mientras lo revisaba."

    aprobados.aprobar(cli)
    return f"Aprobado «{nombre}». No instalé nada. Cada corrida seguirá pidiendo tu «sí».\n{detalle}"


def correr(brain, cli: Cli, args: list, aprobados, engine, ask) -> str:
    nombre = _limpio(cli.carpeta.name)

    if not aprobados.vigente(cli):
        return f"No lo corrí: «{nombre}» no está aprobado con este contenido (/cli aprobar)."

    runner = getattr(brain, "runner_cli", None)

    if runner is None or getattr(runner, "sandbox", False) is not True or getattr(runner, "red", True) is not False:
        return f"No lo corrí: {SIN_SANDBOX}."

    orden = " ".join([nombre, *args])
    paso = puerta(brain.settings, engine, Request(
        "cli:" + nombre, "ejecutar", f"{orden} @{cli.hash[:16]}", nivel=EJECUTAR, origen="cli",
        pregunta=f"¿Ejecuto el CLI «{nombre}» en el sandbox?", detalle=_limpio(orden)), ask)

    if not paso:
        return paso.motivo or "No lo corrí."

    if not aprobados.vigente(cli):
        return "No lo corrí: cambió mientras preguntaba."

    try:
        with skills.copia_aprobada(cli.carpeta, cli.hash) as copia:
            salida = runner(copia, list(args))
    except skills.ErrorSkill as error:
        return f"No lo corrí: {error}."
    except Exception as error:
        return f"El CLI falló en el sandbox ({type(error).__name__})."

    return _limpio(como_dato(str(salida)[:20000], HERRAMIENTA, fuente=f"cli:{nombre}"))
