"""Leer de una copia de archivo la URL de su remoto, su rama y su commit SIN correr git en ella: solo se abren
`config`, `HEAD`, `packed-refs` y el archivo de la rama. Nada se escribe, no se siguen `include` y no se ejecuta nada.
"""
import re
from pathlib import Path

MAX = 1 << 20


def _leer(ruta: Path) -> str:
    try:
        if ruta.is_symlink() or not ruta.is_file() or ruta.stat().st_size > MAX:
            return ""
        return ruta.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _git_dir(ruta) -> Path:
    ruta = Path(ruta)
    return ruta / ".git" if (ruta / ".git").is_dir() else ruta


def url(ruta) -> str:
    """La url de [remote "origin"], o "" si no la hay."""
    seccion = ""

    for linea in _leer(_git_dir(ruta) / "config").splitlines():
        linea = linea.strip()

        if linea.startswith("["):
            seccion = linea
        elif seccion == '[remote "origin"]' and (partes := re.fullmatch(r"url\s*=\s*(\S+)", linea)):
            return partes.group(1)

    return ""


def rama(ruta) -> str:
    """La rama de HEAD ("main" si no se sabe)."""
    partes = re.fullmatch(r"ref: refs/heads/([A-Za-z0-9._/-]{1,100})", _leer(_git_dir(ruta) / "HEAD").strip())
    nombre = partes.group(1) if partes else "main"

    # Un nombre que empiece por "/" o lleve "//" sería una ruta absoluta o de red (\\\\servidor), no una rama.
    return "main" if nombre.startswith("/") or "//" in nombre or ".." in nombre else nombre


def commit(ruta) -> str:
    """El commit de esa rama, o ""."""
    carpeta, nombre = _git_dir(ruta), rama(ruta)
    suelto = _leer(carpeta / "refs" / "heads" / Path(nombre)).strip()

    if suelto:
        return suelto

    for linea in _leer(carpeta / "packed-refs").splitlines():
        valor, _, ref = linea.partition(" ")

        if ref == f"refs/heads/{nombre}":
            return valor

    return ""
