"""Dónde está un programa, sin mirar nunca la carpeta actual.

En Windows, tanto shutil.which (en Python 3.11, aunque se le pase path=) como lanzar un nombre suelto con
subprocess miran la carpeta actual antes que el PATH: un ruff.bat o un git.exe en la raíz de un proyecto
ganaba al verdadero. Aquí solo se miran las carpetas ABSOLUTAS del PATH. Quien lanza usa la ruta completa que
sale de aquí y, si no sale nada, no lanza el nombre suelto.
"""
import os
import sys
from pathlib import Path

from core import plataforma

EXTENSIONES = ".COM;.EXE;.BAT;.CMD"


def _carpetas() -> list:
    carpetas = []

    for carpeta in os.environ.get("PATH", "").split(os.pathsep):
        carpeta = carpeta.strip().strip('"')

        # En Windows, "\herramientas" depende de la unidad actual: tampoco vale.
        if os.path.isabs(carpeta) and (os.name != "nt" or os.path.splitdrive(carpeta)[0]):
            carpetas.append(Path(carpeta))

    return carpetas


def _nombres(nombre: str) -> list:
    if os.name != "nt":
        return [nombre]

    extensiones = [e for e in os.environ.get("PATHEXT", EXTENSIONES).split(";") if e]

    if Path(nombre).suffix.lower() in {e.lower() for e in extensiones}:
        return [nombre]

    return [nombre + extension.lower() for extension in extensiones]


def _dentro(candidato: Path, carpeta: Path) -> bool:
    # Tal cual y resuelto: ni un enlace puesto dentro ni uno de fuera que apunte dentro.
    return any(c.is_relative_to(carpeta) for c in (candidato.absolute(), candidato.resolve()))


def _vale(candidato: Path, evitar: list) -> bool:
    if not candidato.is_file() or (os.name != "nt" and not os.access(candidato, os.X_OK)):
        return False

    # El .venv de la propia Asia es suyo aunque una carpeta evitada lo contenga (al auditar Asia misma).
    return not any(_dentro(candidato, c) for c in evitar) or candidato.absolute().is_relative_to(Path(sys.prefix))


def git(evitar=None) -> str | None:
    """git por el PATH. En Windows solo git.exe: un git.cmd o git.bat lo correría cmd.exe."""
    return buscar("git.exe" if os.name == "nt" else "git", evitar=evitar)


def powershell() -> str | None:
    """Windows PowerShell por su sitio fijo dentro de Windows: ni siquiera por el PATH."""
    if not plataforma.es_windows():
        return None

    raiz = os.environ.get("SYSTEMROOT") or "C:/Windows"
    programa = Path(raiz) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(programa) if os.path.isabs(raiz) and programa.is_file() else None


def explorador() -> str | None:
    """explorer.exe, que está en la carpeta de Windows."""
    if not plataforma.es_windows():
        return None

    raiz = os.environ.get("SYSTEMROOT") or "C:/Windows"
    programa = Path(raiz) / "explorer.exe"
    return str(programa) if os.path.isabs(raiz) and programa.is_file() else None


# Lo que cmd.exe interpreta dentro de los argumentos de un .cmd o .bat, aunque se lance sin shell.
DE_CMD = set('"%&|<>^!\r\n')


def argumentos_para_cmd(orden) -> bool:
    """True si la orden es un .cmd o .bat y algún argumento lleva algo que cmd.exe interpretaría: podría
    ejecutar otra cosa o expandir una variable."""
    if os.name != "nt" or not str(orden[0]).rstrip(". ").lower().endswith((".cmd", ".bat")):
        return False

    return any(DE_CMD & set(str(argumento)) for argumento in orden[1:])


def raiz_del_proyecto(carpeta) -> Path:
    """La carpeta con .git que contiene a `carpeta` (sin llegar a tu carpeta personal); si no hay, ella."""
    carpeta = Path(carpeta).resolve()
    casa = Path.home().resolve()

    for candidata in (carpeta, *carpeta.parents):
        if candidata == casa or candidata == candidata.parent:
            break

        if (candidata / ".git").exists():
            return candidata

    return carpeta


def proyectos_de(carpetas) -> list:
    """Las raíces de proyecto de esas carpetas, para no tomar programas de ellas. Tu carpeta personal, las que la
    contienen y la raíz de una unidad no cuentan: ahí están los programas que instalaste tú."""
    casa = Path.home().resolve()
    raices = (raiz_del_proyecto(carpeta) for carpeta in carpetas)
    return list(dict.fromkeys(r for r in raices if r != casa and r not in casa.parents and r != r.parent))


def sin_carpeta_actual(env) -> dict:
    """El entorno dado para algo que se lanza: que tampoco busque programas en su carpeta actual (Windows)."""
    return {**env, "NoDefaultCurrentDirectoryInExePath": "1"}


def buscar(nombre: str, evitar=None, extra=(), antes=()) -> str | None:
    """La ruta completa de `nombre`, o None.

    evitar: una carpeta (el proyecto sobre el que se va a correr), o varias, de las que no se acepta nada,
    aunque estén en el PATH. extra: carpetas de confianza que se miran después del PATH. antes: carpetas que el usuario
    escribió para esto (el path_extra de un servidor MCP): van primero, valen aunque estén dentro de la
    evitada y, como las demás, solo si son absolutas.
    Una ruta absoluta se devuelve si existe. Una relativa ("./x", "a/b", "C:x") no se busca.
    """
    if not nombre:
        return None

    if os.path.isabs(nombre):
        return str(nombre) if Path(nombre).is_file() else None

    if any(separador in nombre for separador in "/\\:"):
        return None

    if evitar is None:
        evitar = []
    elif isinstance(evitar, (str, os.PathLike)):
        evitar = [evitar]

    evitar = [Path(carpeta).resolve() for carpeta in evitar]

    suyas = [(Path(carpeta), []) for carpeta in antes if os.path.isabs(carpeta)]

    for carpeta, vetada in [*suyas, *((c, evitar) for c in [*_carpetas(), *map(Path, extra)])]:
        for con_extension in _nombres(nombre):
            candidato = carpeta / con_extension

            try:
                if _vale(candidato, vetada):
                    return str(candidato)
            except OSError:
                continue

    return None
