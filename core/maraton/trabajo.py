"""Los archivos de tu carpeta que M puede ver (/m plan) y copiar a su sandbox (/m hacer).

Valen las exclusiones de la biblioteca (core/rag/exclusions.py): data/, memory/, logs/ y config/ de Asia,
secretos (.env, claves), lo que diga el .gitignore, binarios, archivos de más de 1 MB y las carpetas de
`ignored_dirs`. Además: nada oculto, nada que salga de la carpeta por un enlace y cada lectura pasa por el
motor de permisos de la sesión (una regla "prohibido leer" también vale aquí).

La copia tiene tope: una carpeta más grande se rechaza entera, porque una copia a medias haría fallar las
pruebas sin que se note por qué.
"""
from pathlib import Path

from core.permissions.rules import Request
from core.rag.exclusions import SourceFilter

MAX_ARCHIVOS = 300
MAX_BYTES = 3_000_000
IGNORADAS = (".git", ".venv", "venv", "env", "node_modules", "__pycache__", ".pytest_cache")


class CarpetaNoValida(ValueError):
    """La carpeta no sirve para M (demasiado grande, la raíz de un disco o tu carpeta personal)."""


def comprobar_carpeta(carpeta) -> Path:
    carpeta = Path(carpeta).resolve()

    if not carpeta.is_dir():
        raise CarpetaNoValida(f"{carpeta.name} no es una carpeta")

    if carpeta == Path(carpeta.anchor) or carpeta == Path.home().resolve():
        raise CarpetaNoValida("no trabajo sobre la raíz de un disco ni sobre tu carpeta personal: "
                              "llama a Asia desde la carpeta del proyecto")

    return carpeta


def filtro(carpeta, settings=None, extensiones=None) -> SourceFilter:
    getter = getattr(settings, "get", None) or (lambda key, default=None: default)

    if extensiones is None:
        extensiones = [*(getter("code_extensions") or [".py"]), *(getter("text_extensions") or [".md", ".txt"])]

    ignoradas = {*IGNORADAS, *(getter("ignored_dirs") or ())}

    # Sin entrar en enlaces ni uniones: por ellos se saltaría el .gitignore (o se recorrería un disco entero).
    return SourceFilter(carpeta, {e.lower() for e in extensiones}, {d.lower() for d in ignoradas},
                        follow_links=False)


def rutas(carpeta, settings=None, extensiones=None):
    """Las rutas permitidas, en el orden en que las da el disco."""
    carpeta = Path(carpeta).resolve()

    for ruta in filtro(carpeta, settings, extensiones).files():
        if any(parte.startswith(".") for parte in ruta.relative_to(carpeta).parts):
            continue

        # Un enlace que apunta fuera no entra, aunque su nombre esté dentro.
        if not ruta.resolve().is_relative_to(carpeta):
            continue

        yield ruta


def leer(engine, ruta: Path, ask=None) -> str | None:
    """El texto del archivo si el motor deja leerlo; None si no, o si no es texto UTF-8."""
    if not engine.authorize(Request("archivo", "leer", str(ruta), origen="M"), ask).permitido:
        return None

    try:
        return ruta.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def copiar(engine, carpeta, settings=None, ask=None, reservados=(), max_archivos=MAX_ARCHIVOS,
           max_bytes=MAX_BYTES) -> tuple[dict, int]:
    """({ruta relativa: contenido}, cuántos quedaron fuera por permiso, formato o nombre reservado).
    Pasarse de un tope lanza CarpetaNoValida en cuanto se pasa, sin seguir leyendo."""
    carpeta = comprobar_carpeta(carpeta)
    archivos, fuera, total, vistos = {}, 0, 0, 0

    for ruta in rutas(carpeta, settings):
        vistos += 1

        if vistos > max_archivos:
            raise CarpetaNoValida(f"la carpeta tiene más de {max_archivos} archivos de texto: "
                                  "llama a Asia desde una subcarpeta más chica")

        if ruta.name.casefold() in reservados:
            fuera += 1
            continue

        texto = leer(engine, ruta, ask)

        if texto is None:
            fuera += 1
            continue

        total += len(texto.encode("utf-8"))

        if total > max_bytes:
            raise CarpetaNoValida(f"la carpeta pasa de {max_bytes // 1_000_000} MB de texto: "
                                  "llama a Asia desde una subcarpeta más chica")

        archivos[ruta.relative_to(carpeta).as_posix()] = texto

    return archivos, fuera
