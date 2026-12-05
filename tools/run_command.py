"""Ejecutar comandos del proyecto con permiso del motor (fase F2).

Todo pasa por engine.authorize(Request("comando", "ejecutar", ...)): lo de la lista permitida dentro de
las carpetas de trabajo (pytest, ruff check, py_compile, mypy) corre sin preguntar; el resto pregunta.
`pip install` (también `python -m pip install` y `uv pip install`) lleva además su propia pregunta, que
nombra el paquete (riesgo de slopsquatting: un nombre casi igual al de un paquete conocido, publicado
por un tercero) y nunca se recuerda.

Qué hace: sin shell (lista de argumentos, shell=False), entorno mínimo sin claves (minimal_env de
tools/sandbox.py), sin stdin, límite de tiempo con muerte del árbol de procesos, y salida recortada con
la completa en data/comandos/<id>.txt (se borra lo de más de 7 días).

Qué NO hace: en Windows NO aísla archivos ni red. El comando corre con los permisos del usuario y puede
leer, escribir o usar la red; lo único que lo limita es que el motor lo permita o el usuario lo apruebe.
"""
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from core import paths, programas
from core.permissions.answers import parse_answer
from core.permissions.engine import BS, INTERPRETERS
from core.permissions.rules import Request
from core.secrets_filter import redact
from tools.sandbox import kill_tree, minimal_env

MAX_CHARS = 4000
TIMEOUT = 120
DIAS = 7


@dataclass
class ResultadoComando:
    permitido: bool
    codigo: int | None = None          # None: no corrió o se mató por el límite de tiempo
    salida: str = ""
    recortada: bool = False
    ruta_completa: str | None = None
    motivo: str = ""


def carpeta_por_defecto() -> Path:
    return paths.DATA_DIR / "comandos"


def limpiar(dias: int = DIAS, carpeta=None, ahora: float | None = None) -> int:
    """Borra de la carpeta de salidas lo de más de `dias` días. Devuelve cuántos archivos borró."""
    folder = Path(carpeta) if carpeta else carpeta_por_defecto()
    limite = (time.time() if ahora is None else ahora) - dias * 86400
    borrados = 0

    if not folder.is_dir():
        return 0

    for file in folder.glob("*.txt"):
        try:
            if file.stat().st_mtime < limite:
                file.unlink()
                borrados += 1
        except OSError:
            continue

    return borrados


def _tokens(command: str) -> list[str] | None:
    try:
        return shlex.split((command or "").replace(BS, "/"), posix=True)
    except ValueError:
        return None


def _modulo_de_python(args: list[str]) -> tuple[str, list[str]] | None:
    """(módulo, lo que va detrás) de `python [opciones] -m módulo …`, con las opciones del intérprete antes de -m
    (-I, -X utf8, -Wignore, -Im pip, -mpip…); None si no corre un módulo (-c, un script, la entrada)."""
    i = 0
    while i < len(args):
        a = args[i]
        if not a.startswith("-") or a in ("-", "--"):
            return None
        if a.startswith("--"):
            i += 2 if a == "--check-hash-based-pycs" else 1
            continue
        for j, letra in enumerate(a[1:], 2):
            if letra == "c":
                return None
            if letra in "mXW":
                valor, resto = (a[j:], args[i + 1:]) if a[j:] else (args[i + 1] if i + 1 < len(args) else "",
                                                                    args[i + 2:])
                if letra == "m":
                    return valor, resto
                i += 0 if a[j:] else 1      # -X y -W llevan valor, pegado o en el siguiente
                break
        i += 1
    return None


# También con versión o .exe: pip3.11, pip3.exe, python3.11, pythonw (los hay en .venv/Scripts).
NOMBRE_PIP = re.compile(r"pip(\d+(\.\d+)*)?(\.exe)?")
NOMBRE_PYTHON = re.compile(r"(python|pythonw|py)(\d+(\.\d+)*)?(\.exe)?")


def paquetes_a_instalar(tokens: list[str]) -> list[str] | None:
    """Los paquetes de un `pip install` (o `python -m pip install`, `uv pip install`, `pipx install`,
    `uv tool install`); None si no lo es. Ante la duda, cuenta como install: lo peor es una pregunta de más."""
    rest = list(tokens)

    head = Path(rest[0]).name.lower() if rest else ""
    es_python = head in INTERPRETERS or bool(NOMBRE_PYTHON.fullmatch(head))

    if es_python or NOMBRE_PIP.fullmatch(head) or head in ("uv", "uv.exe", "pipx", "pipx.exe"):
        rest = rest[1:]
        if es_python:
            modulo = _modulo_de_python(rest)
            if modulo is None or modulo[0] not in ("pip", "pip.__main__", "pipx"):
                return None
            rest = modulo[1]
        elif head in ("uv", "uv.exe"):
            # Con opciones generales delante o no: "uv pip …" o "uv tool …".
            grupo = next((i for i, a in enumerate(rest) if a in ("pip", "tool")), None)
            if grupo is None:
                return None
            rest = rest[grupo + 1:]
    else:
        return None

    # Las opciones generales de pip pueden ir antes (pip --proxy x install y): basta con que diga install.
    if "install" not in rest:
        return None
    rest = rest[rest.index("install"):]

    return [a for a in rest[1:] if not a.startswith("-")] or ["(ninguno indicado)"]


def _argumentos(tokens: list[str], cwd: Path) -> list[str] | None:
    """Lista de argumentos sin shell: "python" es el intérprete de la sesión; pytest y ruff, el del PATH (o el
    que esté junto al intérprete). None si no está: nunca se lanza el nombre suelto, porque Windows lo
    buscaría en la carpeta actual."""
    head = tokens[0]

    if "/" in head:
        return list(tokens)                   # una ruta escrita: es la que se autorizó

    if head.lower() in INTERPRETERS:
        return [sys.executable, *tokens[1:]]

    # Nada de dentro del proyecto, tampoco si se corre desde una subcarpeta.
    found = programas.buscar(head, evitar=programas.raiz_del_proyecto(cwd), extra=[Path(sys.executable).parent])

    return [found, *tokens[1:]] if found else None


def _dentro(cwd: Path, engine) -> bool:
    folders = [Path(f).resolve() for f in engine.folders]
    return any(cwd == f or f in cwd.parents for f in folders)


def _pregunta_pip(paquetes: list[str]) -> tuple[str, str]:
    nombres = ", ".join(paquetes)
    return (f"¿Instalo {nombres} con pip?",
            f"Va a instalar: {nombres}. Confirma que el nombre es exactamente el del paquete que quieres: un "
            "nombre casi igual al de uno conocido puede ser un paquete malicioso (slopsquatting). "
            "Esta respuesta no se recuerda.")


def ejecutar(comando: str, engine, cwd, ask=None, timeout: float = TIMEOUT, origen: str = "asia",
             max_chars: int = MAX_CHARS, carpeta=None, nivel: str | None = None,
             detalle: str = "", entorno: dict | None = None) -> ResultadoComando:
    """nivel: para subirlo (lo que se sabe que usa la red); detalle: lo que acompaña a la pregunta;
    entorno: variables que se suman al entorno mínimo (las pone Asia, nunca el comando)."""
    limpiar(DIAS, carpeta)
    work = Path(cwd).resolve()
    tokens = _tokens(comando)

    if not tokens:
        return ResultadoComando(False, motivo="comando vacío o mal formado")

    if not _dentro(work, engine):
        return ResultadoComando(False, motivo="la carpeta de trabajo está fuera de las carpetas permitidas")

    paquetes = paquetes_a_instalar(tokens)
    preguntas = []

    def vigilada(pregunta, detalle):
        if paquetes is not None:
            pregunta, detalle = _pregunta_pip(paquetes)     # la pregunta propia reemplaza a la del motor
        preguntas.append(pregunta)
        return ask(pregunta, detalle) if ask else None

    result = engine.authorize(Request("comando", "ejecutar", comando, origen=origen, nivel=nivel, detalle=detalle),
                              ask=vigilada)

    if not result.permitido:
        return ResultadoComando(False, motivo=result.mensaje or "no permitido")

    if paquetes is not None and not preguntas:
        # El motor dijo que sí sin preguntar (regla libre): pip install pregunta igual, y no se recuerda.
        reply = ask(*_pregunta_pip(paquetes)) if ask else None
        parsed = parse_answer(reply[0]) if reply else None

        if not (parsed and parsed.si):
            return ResultadoComando(False, motivo="no se instala: sin confirmación del paquete")

    argumentos = _argumentos(tokens, work)

    if argumentos is None:
        return ResultadoComando(True, motivo=f"no se pudo lanzar: no encuentro «{tokens[0]}» en el PATH "
                                             "(en la carpeta actual no se busca)")

    if programas.argumentos_para_cmd(argumentos):
        return ResultadoComando(True, motivo=f"no se pudo lanzar: «{tokens[0]}» es un .cmd o .bat y sus argumentos "
                                             "llevan caracteres que cmd.exe interpretaría como otra orden")

    return _correr(argumentos, work, timeout, max_chars, carpeta, entorno)


def _correr(args: list[str], cwd: Path, timeout: float, max_chars: int, carpeta,
            entorno: dict | None = None) -> ResultadoComando:
    options = {}

    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True

    temporal = Path(tempfile.mkdtemp(prefix="asia_cmd_"))

    try:
        # Vacías, como el resto de esta carpeta personal: sin ellas, un programa que pregunte a Windows por
        # AppData se cae (hadolint).
        for sub in ("Roaming", "Local"):
            (temporal / "AppData" / sub).mkdir(parents=True)

        try:
            process = subprocess.Popen(
                args, cwd=cwd, env={**minimal_env(temporal), **(entorno or {})}, shell=False,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **options)
        except OSError as error:
            return ResultadoComando(True, motivo=f"no se pudo lanzar: {type(error).__name__}")

        try:
            data, _ = process.communicate(timeout=timeout)
            codigo, motivo = process.returncode, ""
        except subprocess.TimeoutExpired:
            kill_tree(process)
            data, _ = process.communicate()
            codigo, motivo = None, f"se detuvo al pasar el límite de {timeout:g} s"
    finally:
        shutil.rmtree(temporal, ignore_errors=True)

    # Lo que imprime un comando puede traer una clave (un .env volcado, un token en un error): ni se muestra ni se guarda.
    text, _ = redact(data.decode("utf-8", errors="replace").replace("\r\n", "\n"))
    shown, clipped, route = text, False, None

    if len(text) > max_chars:
        folder = Path(carpeta) if carpeta else carpeta_por_defecto()
        folder.mkdir(parents=True, exist_ok=True)
        file = folder / f"{uuid.uuid4().hex[:12]}.txt"
        file.write_text(text, encoding="utf-8")
        shown, clipped, route = text[:max_chars], True, str(file)

    return ResultadoComando(True, codigo, shown, clipped, route, motivo)
