"""`/cifra sugerir` (2.x): revisa el proyecto y recomienda qué cifrar, **sin cifrar nada** y sin mostrar jamás un secreto.

Lee solo archivos de texto pequeños (sin .git, binarios ni archivos grandes) y le pasa a core/secrets_filter.py lo que encuentra; de ahí
solo sale el *tipo* de secreto («clave de Gemini»), nunca su valor. La lista de «no cifrar» (settings.json, permisos.json, apps.json,
memory/*.json, código y .git: Asia los lee al arrancar) no se sugiere nunca: para esos, el camino es sacar el secreto del archivo.
"""
import os
from pathlib import Path

from core import paths
from core.permissions import LEER, Request
from core.rag import exclusions
from core.secrets_filter import describe, redact_messages
from core.x2 import cifrado, cifrado_registro as registro
from core.x2.comun import puerta

SALTAR = frozenset({".git", ".venv", "venv", "__pycache__", "node_modules", "build", ".pytest_cache", ".mypy_cache", ".ruff_cache"})
MAX_ARCHIVOS = 5000
MAX_TEXTO = 256 * 1024
MAX_LISTA = 40
# (carpeta relativa a la raíz, motivo): copias y archivos de Asia que ya no se usan en caliente.
ARCHIVADOS = (("data/config_buena", "copia buena de la configuración (puede traer claves)"),
              ("memory/backups", "copia de la memoria (lleva lo que has contado)"))


def _relativa(ruta: Path, raiz: Path) -> str:
    try:
        return ruta.relative_to(raiz).as_posix()
    except ValueError:
        return ruta.name


def sugerir(raiz=None) -> list:
    """[(ruta relativa, motivo, "cifrar" | "sacar")] en orden. «sacar» = hay un secreto dentro de un archivo que Asia necesita:
    se saca del archivo en vez de cifrarlo."""
    raiz = Path(raiz or paths.PROJECT_ROOT).resolve()
    lista, vistos, cuenta = [], set(), 0

    def anotar(ruta, motivo, tipo):
        clave = _relativa(ruta, raiz)

        if clave not in vistos:
            vistos.add(clave)
            lista.append((clave, motivo, tipo))

    for carpeta, motivo in ARCHIVADOS:
        destino = raiz / carpeta

        if destino.is_dir() and not destino.is_symlink() and any(destino.iterdir()):
            anotar(destino, motivo, "cifrar")

    for actual, carpetas, archivos in os.walk(raiz, followlinks=False):
        carpetas[:] = sorted(d for d in carpetas if d not in SALTAR and not (Path(actual) / d).is_symlink())

        for nombre in sorted(archivos):
            ruta = Path(actual) / nombre
            cuenta += 1

            if cuenta > MAX_ARCHIVOS:
                return lista

            if ruta.is_symlink() or not ruta.is_file() or nombre.lower().endswith(cifrado.EXTENSION):
                continue

            protegido = bool(cifrado.no_cifrar(ruta, raiz))

            if exclusions.is_secret(ruta) and not protegido:
                anotar(ruta, "archivo de claves suelto (.env, .key, .pem…)", "cifrar")
                continue

            try:
                if ruta.stat().st_size > MAX_TEXTO or exclusions.is_binary(ruta):
                    continue

                texto = ruta.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            _, encontrados = redact_messages([{"role": "user", "content": texto}])

            if not encontrados:
                continue

            if protegido:
                anotar(ruta, f"tiene {describe(encontrados)} en texto plano, pero Asia lo lee al arrancar: no lo cifres, "
                             "saca la clave del archivo (variable de entorno o Windows)", "sacar")
            else:
                anotar(ruta, f"tiene {describe(encontrados)} en texto plano: mueve la clave al llavero o a Windows; si el "
                             "archivo es solo eso, cífralo", "cifrar")

    return lista


def comando(brain, engine, ask) -> str:
    raiz = Path(getattr(brain, "raiz_proyecto", None) or paths.PROJECT_ROOT)
    paso = puerta(brain.settings, engine, Request("archivo", "leer", str(raiz), nivel=LEER, origen="asia"), ask)

    if not paso:
        return paso.motivo or "No reviso el proyecto."

    lista = sugerir(raiz)
    registro.anotar("sugerir", tamano=len(lista), ok=True)

    if not lista:
        return "No encontré nada que valga la pena cifrar ni claves sueltas en texto plano. No cifré nada."

    lineas = [f"- {ruta}: {motivo}" for ruta, motivo, _ in lista[:MAX_LISTA]]
    resto = f"\n(y {len(lista) - MAX_LISTA} más)" if len(lista) > MAX_LISTA else ""
    return ("Esto te recomiendo mirar (solo sugiero; no cifré nada y no muestro ningún secreto). Para cifrar uno: /cifra <ruta>.\n"
            + "\n".join(lineas) + resto)
