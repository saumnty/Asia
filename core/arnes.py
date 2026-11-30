"""Arnés de programación (2.0, bloque 7): ediciones pequeñas, verificadas y reversibles.

El punto de entrada es `manejar(texto, ...)` (Brain: /arnes, core/actions/comandos_2_0.py), que devuelve
None mientras el flag `asia_2_0` esté apagado (por defecto). No llama a ningún modelo ni a la red.

Formato de edición (buscar/reemplazar). La ruta va en la línea justo antes del bloque:

    core/modulo.py
    <<<<<<< BUSCAR
    texto que ya está en el archivo (debe aparecer UNA sola vez)
    =======
    texto nuevo
    >>>>>>> REEMPLAZAR

- BUSCAR vacío crea un archivo nuevo (solo si no existe). REEMPLAZAR vacío borra el texto buscado.
- Se toleran CRLF, espacios finales en las marcas y una ruta con comillas/backticks/"ruta:".
- Si el archivo usa CRLF se edita y se vuelve a guardar con CRLF.

Ciclo de `aplicar`:
1. Valida TODAS las ediciones en memoria (0 o más de 1 coincidencia, rutas fuera del proyecto,
   archivos protegidos, creación sobre algo que existe). Si una falla no se escribe ninguna.
2. Escribe con `write_file` del motor de permisos (permiso + copia para deshacer). Si una escritura
   falla a mitad, revierte las ya hechas con el diario.
3. Verifica: py_compile, `ruff check` (si ruff está instalado), mypy (solo aviso, si está) y pytest
   (las pruebas test_<modulo>.py de lo tocado; si no hay ninguna, la suite del proyecto) con timeout.
   Cada comando se autoriza con el motor, sin shell y con entorno mínimo. mypy y pytest ejecutan código del
   proyecto (plugins, pruebas, conftest): antes de los dos va UNA pregunta (con código nuevo, la del lote; con
   /arnes verificar, "¿Ejecuto código del proyecto?"). Sin un sí no corre ninguno y no se da por correcto.
4. Por defecto, CONSERVADOR: si la verificación falla, revierte y lo explica (`revertir_si_falla=True`).
   Con False se deja lo escrito y `revertir(resultado)` lo deshace cuando se decida. Que el motor niegue
   un comando de verificación cuenta como "no verificado" y también falla.

    /arnes verificar <ruta>        solo verificación de ese archivo
    /arnes aplicar                 con los bloques en el mismo mensaje (líneas siguientes)
    /arnes contexto <ruta> <pregunta>   fragmento con números de línea
"""
import ast
import difflib
import fnmatch
import importlib.util
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from core import programas
from core.permissions import Request
from core.permissions.engine import GUARD, PROTECTED_WRITE, SECRET_NAMES
from core.permissions.undo import write_file
from tools.sandbox import kill_tree, minimal_env

FLAG = "asia_2_0"
MAX_BYTES = 1_000_000          # un archivo mayor no se edita
MAX_SALIDA = 1500              # caracteres que se guardan de la salida de cada paso (la cola)
MAX_DIFF = 80                  # líneas del diff resumido
TIMEOUT = 300                  # segundos por paso de verificación
CARPETAS_IGNORADAS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".mypy_cache", ".ruff_cache"}

MARCA_BUSCAR = re.compile(r"^<{7}[ \t]*BUSCAR[ \t]*$")
MARCA_SEP = re.compile(r"^={7}[ \t]*$")
MARCA_FIN = re.compile(r"^>{7}[ \t]*REEMPLAZAR[ \t]*$")


def habilitada(settings) -> bool:
    getter = getattr(settings, "get", None)
    return bool(getter(FLAG, False)) if getter else False


# ---------------------------------------------------------------- formato


@dataclass
class Edicion:
    ruta: str
    buscar: str
    reemplazar: str
    bloque: int = 1


@dataclass
class Paso:
    nombre: str
    ok: bool
    salida: str = ""
    omitido: bool = False          # no se corrió (herramienta ausente, etc.); no cuenta como fallo
    aviso: bool = False            # si falla, solo avisa (mypy)


@dataclass
class Resultado:
    ok: bool
    pasos: list = field(default_factory=list)
    archivos: list = field(default_factory=list)
    diff: str = ""
    errores: list = field(default_factory=list)
    escrito: bool = False          # hay cambios en disco
    revertido: bool = False
    mensaje: str = ""
    _ctx: tuple | None = field(default=None, repr=False)       # (engine, journal, ask, ids de deshacer de las escrituras)


def _limpiar_ruta(linea: str) -> str:
    ruta = linea.strip().strip("`*'\"").strip()
    ruta = re.sub(r"^(ruta|archivo|file|path)\s*:\s*", "", ruta, flags=re.I).strip().strip("`*'\"").strip()
    return ruta


def parsear(texto: str) -> tuple[list[Edicion], list[str]]:
    """Lee los bloques de edición del texto. Devuelve (ediciones, errores); con errores no hay que aplicar nada."""
    lineas = (texto or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ediciones: list[Edicion] = []
    errores: list[str] = []
    i, n = 0, len(lineas)
    while i < n:
        if not MARCA_BUSCAR.match(lineas[i].rstrip()):
            if SEP_SUELTO(lineas[i]):
                errores.append(f"línea {i + 1}: '=======' o '>>>>>>> REEMPLAZAR' sin un '<<<<<<< BUSCAR' antes")
            i += 1
            continue
        numero = len(ediciones) + len(errores) + 1
        # La ruta: la última línea no vacía (que no sea una valla ```) antes de la marca.
        j = i - 1
        while j >= 0 and (not lineas[j].strip() or lineas[j].strip().startswith("```")):
            j -= 1
        ruta = _limpiar_ruta(lineas[j]) if j >= 0 else ""
        if j >= 0 and (MARCA_FIN.match(lineas[j].rstrip()) or not ruta):
            ruta = ""
        inicio = i
        i += 1
        buscar: list[str] = []
        while i < n and not MARCA_SEP.match(lineas[i].rstrip()):
            if MARCA_BUSCAR.match(lineas[i].rstrip()) or MARCA_FIN.match(lineas[i].rstrip()):
                break
            buscar.append(lineas[i])
            i += 1
        if i >= n or not MARCA_SEP.match(lineas[i].rstrip()):
            errores.append(f"bloque {numero} (línea {inicio + 1}): falta '=======' después de BUSCAR")
            continue
        i += 1
        reemplazar: list[str] = []
        while i < n and not MARCA_FIN.match(lineas[i].rstrip()):
            if MARCA_BUSCAR.match(lineas[i].rstrip()):
                break
            reemplazar.append(lineas[i])
            i += 1
        if i >= n or not MARCA_FIN.match(lineas[i].rstrip()):
            errores.append(f"bloque {numero} (línea {inicio + 1}): falta '>>>>>>> REEMPLAZAR' al final")
            continue
        i += 1
        if not ruta:
            errores.append(f"bloque {numero} (línea {inicio + 1}): falta la ruta del archivo en la línea de arriba")
            continue
        ediciones.append(Edicion(ruta, "\n".join(buscar), "\n".join(reemplazar), numero))
    if not ediciones and not errores:
        errores.append("no encontré ningún bloque '<<<<<<< BUSCAR / ======= / >>>>>>> REEMPLAZAR'")
    return ediciones, errores


def SEP_SUELTO(linea: str) -> bool:
    return bool(MARCA_FIN.match(linea.rstrip()))


# ---------------------------------------------------------------- validación y aplicación en memoria


def _protegida(rel: str) -> bool:
    rel = rel.replace("\\", "/").removeprefix("./").lower()
    nombre = rel.rsplit("/", 1)[-1]
    if any(fnmatch.fnmatch(nombre, p.lower()) for p in SECRET_NAMES):
        return True
    if any(rel == p.lower() or rel.endswith("/" + p.lower()) for p in PROTECTED_WRITE):
        return True
    if re.fullmatch(r"(.*/)?memory/[^/]*\.json", rel):
        return True
    return ".git" in rel.split("/")


def _resolver(proyecto: Path, ruta: str) -> tuple[Path | None, str]:
    """(ruta absoluta dentro del proyecto, error)."""
    if not ruta or "\0" in ruta:
        return None, "ruta vacía o inválida"
    p = Path(ruta)
    absoluta = (p if p.is_absolute() else proyecto / p).resolve()
    raiz = proyecto.resolve()
    if absoluta != raiz and raiz not in absoluta.parents:
        return None, f"{ruta}: fuera del proyecto"
    return absoluta, ""


def _lineas_candidatas(contenido: str, buscar: str) -> list[int]:
    primera = next((ln.strip() for ln in buscar.split("\n") if ln.strip()), "")
    if not primera:
        return []
    lineas = contenido.split("\n")
    parecidas = set(difflib.get_close_matches(primera, [ln.strip() for ln in lineas], n=5, cutoff=0.6))
    return [k + 1 for k, ln in enumerate(lineas) if primera in ln or (ln.strip() and ln.strip() in parecidas)]


def _encontrar(contenido: str, buscar: str) -> list[tuple[int, int]]:
    """Posiciones (inicio, fin) de las coincidencias exactas; si no hay, por líneas ignorando espacios finales."""
    inicio, hallados = 0, []
    while (k := contenido.find(buscar, inicio)) != -1:
        hallados.append((k, k + len(buscar)))
        inicio = k + max(len(buscar), 1)
    if hallados:
        return hallados
    lineas = contenido.split("\n")
    objetivo = [ln.rstrip() for ln in buscar.split("\n")]
    if not any(objetivo):
        return []
    desplazamientos, total = [], 0
    for ln in lineas:
        desplazamientos.append(total)
        total += len(ln) + 1
    largo = len(objetivo)
    for k in range(len(lineas) - largo + 1):
        if [ln.rstrip() for ln in lineas[k:k + largo]] == objetivo:
            fin = desplazamientos[k + largo - 1] + len(lineas[k + largo - 1])
            hallados.append((desplazamientos[k], fin))
    return hallados


def _describir_lineas(numeros: list[int], tope: int = 8) -> str:
    return ", ".join(map(str, numeros[:tope])) + ("…" if len(numeros) > tope else "")


def preparar(ediciones: list[Edicion], proyecto) -> tuple[dict, list[str]]:
    """Valida todo en memoria. Devuelve ({ruta: (antes|None, despues)}, errores). Nada toca el disco."""
    proyecto = Path(proyecto)
    estado: dict[Path, dict] = {}
    errores: list[str] = []
    for ed in ediciones:
        etiqueta = f"bloque {ed.bloque} ({ed.ruta})"
        ruta, error = _resolver(proyecto, ed.ruta)
        if error:
            errores.append(f"{etiqueta}: {error}")
            continue
        rel = ruta.relative_to(proyecto.resolve()).as_posix()
        if _protegida(rel):
            errores.append(f"{etiqueta}: archivo protegido (claves, .env, configuración o memoria): no se edita")
            continue
        if ruta not in estado:
            if ruta.is_dir():
                errores.append(f"{etiqueta}: es una carpeta")
                continue
            if ruta.exists():
                if ruta.stat().st_size > MAX_BYTES:
                    errores.append(f"{etiqueta}: pasa de 1 MB, no lo edito")
                    continue
                try:
                    crudo = ruta.read_bytes().decode("utf-8")
                except UnicodeDecodeError:
                    errores.append(f"{etiqueta}: no es texto UTF-8")
                    continue
                crlf = crudo.count("\r\n") > crudo.count("\n") - crudo.count("\r\n")
                estado[ruta] = {"antes": crudo, "texto": crudo.replace("\r\n", "\n"), "crlf": crlf, "nuevo": False}
            else:
                estado[ruta] = {"antes": None, "texto": None, "crlf": False, "nuevo": True}
        st = estado[ruta]
        if not ed.buscar.strip():
            if not st["nuevo"] or st["texto"] is not None:
                errores.append(f"{etiqueta}: BUSCAR vacío solo crea archivos nuevos y ese ya existe")
                continue
            st["texto"] = ed.reemplazar
            continue
        if st["texto"] is None:
            errores.append(f"{etiqueta}: el archivo no existe (para crearlo deja BUSCAR vacío)")
            continue
        hallados = _encontrar(st["texto"], ed.buscar)
        if not hallados:
            cand = _lineas_candidatas(st["texto"], ed.buscar)
            pista = f"; líneas parecidas: {_describir_lineas(cand)}" if cand else "; no hay líneas parecidas"
            errores.append(f"{etiqueta}: el texto a buscar no aparece{pista}")
            continue
        if len(hallados) > 1:
            lineas = [st["texto"].count("\n", 0, a) + 1 for a, _ in hallados]
            errores.append(f"{etiqueta}: el texto a buscar aparece {len(hallados)} veces (líneas {_describir_lineas(lineas)}); "
                           "agrega líneas de contexto para que sea único")
            continue
        a, b = hallados[0]
        st["texto"] = st["texto"][:a] + ed.reemplazar + st["texto"][b:]
    salida = {}
    for ruta, st in estado.items():
        if st["texto"] is None:
            continue
        despues = st["texto"].replace("\n", "\r\n") if st["crlf"] else st["texto"]
        salida[ruta] = (st["antes"], despues)
    return salida, errores


def _diff(cambios: dict, proyecto: Path) -> str:
    lineas: list[str] = []
    raiz = proyecto.resolve()
    for ruta, (antes, despues) in cambios.items():
        nombre = ruta.relative_to(raiz).as_posix()
        a = (antes or "").replace("\r\n", "\n").splitlines()
        b = despues.replace("\r\n", "\n").splitlines()
        lineas += list(difflib.unified_diff(a, b, f"{nombre} (antes)", f"{nombre} (después)", lineterm="", n=1))
    if len(lineas) > MAX_DIFF:
        lineas = lineas[:MAX_DIFF] + [f"… ({len(lineas) - MAX_DIFF} líneas más)"]
    return "\n".join(lineas)


# ---------------------------------------------------------------- verificación


def _recortar(texto: str) -> str:
    texto = (texto or "").strip()
    return texto if len(texto) <= MAX_SALIDA else "…" + texto[-MAX_SALIDA:]


def _ejecutable(nombre: str, proyecto: Path) -> str | None:
    """ruff instalado junto al intérprete o en el PATH; None si no está. Nunca uno del proyecto que se está
    verificando ni de la carpeta actual."""
    base = Path(sys.executable).parent
    for carpeta in (base, base / "Scripts"):
        for sufijo in (".exe", ""):
            candidato = carpeta / (nombre + sufijo)
            if candidato.is_file():
                return str(candidato)
    return programas.buscar(nombre, evitar=proyecto)


def _hay_modulo(nombre: str) -> bool:
    try:
        return importlib.util.find_spec(nombre) is not None
    except (ImportError, ValueError):
        return False


def _correr(nombre: str, argumentos: list[str], proyecto: Path, engine, ask, timeout: float, real: list[str] | None = None,
            aviso: bool = False) -> Paso:
    """Autoriza el comando (en texto, con "/" en las rutas) y lo corre sin shell, con entorno mínimo y timeout.
    `real` sustituye a `argumentos` al ejecutar (p. ej. la ruta completa de ruff)."""
    texto = " ".join(a.replace("\\", "/") for a in argumentos)
    if any(re.search(r"\s", a) for a in argumentos):
        # Lo que no se pudo verificar no es correcto: falla (conservador), aunque el paso fuera solo un aviso.
        return Paso(nombre, False, "no verificado: hay una ruta con espacios y el motor no admite comillas")
    if engine is None:
        return Paso(nombre, False, "sin motor de permisos no se ejecuta nada", aviso=aviso)
    permiso = engine.authorize(Request("comando", "ejecutar", texto), ask)
    if not permiso.permitido:
        return Paso(nombre, False, f"no permitido: {permiso.mensaje or 'el motor no dejó ejecutarlo'}", aviso=aviso)
    with tempfile.TemporaryDirectory(prefix="asia_arnes_") as trabajo:
        env = minimal_env(Path(trabajo))
        env["PYTHONPATH"] = str(proyecto) + (";" if sys.platform == "win32" else ":") + str(proyecto / "src")
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        opciones = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" \
            else {"start_new_session": True}
        if programas.argumentos_para_cmd(real or argumentos):
            return Paso(nombre, False, "no verificado: cmd.exe interpretaría un nombre de archivo", aviso=aviso)
        try:
            proceso = subprocess.Popen(real or argumentos, cwd=proyecto, env=env, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **opciones)
        except OSError as e:
            return Paso(nombre, False, f"no se pudo ejecutar: {e}", aviso=aviso)
        try:
            salida, _ = proceso.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_tree(proceso)
            salida, _ = proceso.communicate()
            return Paso(nombre, False, f"tiempo agotado ({timeout:g} s)\n" + _recortar(salida.decode("utf-8", "replace")),
                        aviso=aviso)
    cuerpo = _recortar(salida.decode("utf-8", "replace"))
    if proceso.returncode == 0:
        return Paso(nombre, True, cuerpo)
    if nombre == "pytest" and proceso.returncode == 5:
        return Paso(nombre, True, "pytest no encontró pruebas: " + cuerpo, aviso=True)
    return Paso(nombre, False, f"código de salida {proceso.returncode}\n{cuerpo}", aviso=aviso)


def _pruebas_relacionadas(archivos: list[Path], proyecto: Path) -> list[Path]:
    """test_<modulo>.py para cada .py tocado (o el propio archivo si ya es una prueba)."""
    raiz = proyecto.resolve()
    hallados: list[Path] = []
    for archivo in archivos:
        if archivo.suffix != ".py":
            continue
        if archivo.name.startswith("test_") or archivo.name.endswith("_test.py"):
            hallados.append(archivo)
            continue
        for candidato in sorted(raiz.rglob(f"test_{archivo.stem}.py")):
            if not CARPETAS_IGNORADAS & set(candidato.relative_to(raiz).parts):
                hallados.append(candidato)
    unicos: list[Path] = []
    for h in hallados:
        if h not in unicos:
            unicos.append(h)
    return unicos


def _autorizar_codigo(archivos: list[Path], proyecto: Path, engine, ask, detalle: str,
                      que: str = "codigo nuevo de /arnes:") -> str:
    """mypy y pytest ejecutan código (lo recién escrito, o el del proyecto: pruebas, conftest y plugins de mypy):
    no es libre, una sola pregunta para los dos. Es "ejecutar", así que el sí vale una vez (nunca queda como
    permiso); a un agente el motor le pregunta cada vez, y las reglas del usuario sobre los comandos de mypy o
    pytest se siguen aplicando al correrlos. Devuelve "" si se permite, o el motivo (sin motor, sin respuesta, no)."""
    if engine is None:
        return "sin motor de permisos no se ejecuta nada"
    nombres = ", ".join(a.relative_to(proyecto).as_posix() if proyecto in a.parents else a.name for a in archivos)
    permiso = engine.authorize(Request("comando", "ejecutar", f"{que} {nombres}", detalle=detalle), ask)
    return "" if permiso.permitido else (permiso.mensaje or "el motor no dejó ejecutarlo")


def verificar_archivos(archivos: list[Path], proyecto, engine, ask=None, timeout: float = TIMEOUT,
                       codigo_nuevo: str | None = None) -> list[Paso]:
    """py_compile, ruff, mypy (aviso) y pytest sobre esos archivos. mypy y pytest ejecutan código, así que antes
    de ellos va un sí explícito: con `codigo_nuevo` (el diff del lote) a ejecutar lo recién escrito; sin él, a
    ejecutar código del proyecto. Sin ese sí no corre ninguno de los dos y el resultado falla (no verificado)."""
    proyecto = Path(proyecto).resolve()
    python = sys.executable
    pasos: list[Paso] = []
    py = [a for a in archivos if a.suffix == ".py" and a.exists()]

    if py:
        pasos.append(_correr("py_compile", [python, "-I", "-m", "py_compile", *map(str, py)], proyecto, engine, ask, timeout))
        if not pasos[-1].ok:
            return pasos        # con un error de sintaxis lo demás no dice nada nuevo
        ruff = _ejecutable("ruff", proyecto)
        if ruff:
            args = ["ruff", "check", "--no-cache", *map(str, py)]
            pasos.append(_correr("ruff", args, proyecto, engine, ask, timeout, real=[ruff, *args[1:]]))
        else:
            pasos.append(Paso("ruff", True, "ruff no está instalado: se salta", omitido=True))
        pruebas = _pruebas_relacionadas(py, proyecto)
        objetivo = list(map(str, pruebas)) if pruebas else []
        nombre = "pytest" + (" (relacionadas)" if pruebas else " (suite del proyecto)")
        # El sí va antes de mypy, que carga los plugins que diga la configuración del proyecto.
        if codigo_nuevo is not None:
            motivo = _autorizar_codigo(py, proyecto, engine, ask, codigo_nuevo)
            if motivo:
                pasos.append(Paso(nombre, False, f"no autorizado: ejecutar código nuevo necesita un sí ({motivo})"))
                return pasos
        else:
            detalle = (f"pytest importa las pruebas y el conftest de {proyecto.name}, y mypy carga los plugins que diga "
                       "su configuración (mypy.ini, pyproject.toml o setup.cfg): es código del proyecto y corre con "
                       "tus permisos. Si dices que no, solo reviso con py_compile y ruff y no lo doy por correcto.")
            motivo = _autorizar_codigo(py, proyecto, engine, ask, detalle, que="código del proyecto en")
            if motivo:
                pasos.append(Paso("mypy y " + nombre, False,
                                  f"no verificado: sin un sí a ejecutar código del proyecto no corren ({motivo})"))
                return pasos
        if not _hay_modulo("mypy"):
            pasos.append(Paso("mypy", True, "mypy no está instalado: se salta", omitido=True, aviso=True))
        else:
            pasos.append(_correr("mypy", [python, "-I", "-m", "mypy", *map(str, py)], proyecto, engine, ask, timeout,
                                 aviso=True))
        paso = _correr("pytest", [python, "-m", "pytest", "-q", "-x", "--tb=short", "--no-header",
                                  "-p", "no:cacheprovider", *objetivo], proyecto, engine, ask, timeout)
        paso.nombre = nombre
        pasos.append(paso)
    else:
        pasos.append(Paso("verificación", True, "no hay archivos .py que verificar", omitido=True))
    return pasos


def _veredicto(pasos: list[Paso]) -> bool:
    return all(p.ok or p.omitido or p.aviso for p in pasos)


# ---------------------------------------------------------------- aplicar y revertir


def aplicar(ediciones: list[Edicion], proyecto, engine, journal, ask=None, verificar: bool = True,
            revertir_si_falla: bool = True, timeout: float = TIMEOUT) -> Resultado:
    """Todo o nada: valida, escribe con permiso y deshacer, verifica y, si falla, revierte (por defecto)."""
    proyecto = Path(proyecto)
    cambios, errores = preparar(ediciones, proyecto)
    if errores or not cambios:
        return Resultado(False, errores=errores or ["no hay nada que aplicar"],
                         mensaje="No apliqué nada:\n- " + "\n- ".join(errores or ["no hay nada que aplicar"]))

    ids: list[str] = []
    for ruta, (antes, despues) in cambios.items():
        try:
            # La respuesta sobre un archivo anterior pudo llegar un turno después: "despues" sale de "antes".
            if _contenido(ruta) != antes:
                permitido, motivo = False, "cambió mientras esperaba tu respuesta"
            else:
                resultado = write_file(engine, journal, ruta, despues, ask)
                permitido, motivo = resultado.permitido, resultado.mensaje
        except (OSError, ValueError) as e:
            permitido, motivo = False, str(e)
        except BaseException:      # la pregunta se olvidó (o Ctrl+C): no queda un lote a medias
            _deshacer_lote(cambios, ids, engine, journal, ask)
            raise
        if not permitido:
            r = Resultado(False, archivos=[str(p) for p in cambios], escrito=bool(ids),
                          errores=[f"{ruta.name}: {motivo or 'el motor no permitió escribir'}"],
                          _ctx=(engine, journal, ask, list(ids)))
            r.mensaje = f"No pude escribir {ruta.name}: {motivo or 'permiso negado'}."
            if ids:
                r.mensaje += " " + revertir(r)
            return r
        ids.append(resultado.decision.request.deshacer)

    r = Resultado(True, archivos=[str(p) for p in cambios], diff=_diff(cambios, proyecto), escrito=True,
                  _ctx=(engine, journal, ask, list(ids)))
    if verificar:
        try:
            r.pasos = verificar_archivos(list(cambios), proyecto, engine, ask, timeout, codigo_nuevo=r.diff or "(sin diff)")
        except BaseException:      # sin respuesta a "¿ejecuto pytest?" no queda código sin verificar
            if revertir_si_falla:
                revertir(r)
            raise
        r.ok = _veredicto(r.pasos)
    if r.ok:
        r.mensaje = _resumen(r, f"Apliqué {len(cambios)} archivo(s).")
    elif revertir_si_falla:
        falla = next(p for p in r.pasos if not (p.ok or p.omitido or p.aviso))
        informe = _resumen(r, f"La verificación falló en {falla.nombre}.")
        r.mensaje = informe + "\n" + revertir(r)
    else:
        r.mensaje = _resumen(r, "La verificación falló; dejé los cambios escritos. 'revertir' los deshace.")
    return r


def _contenido(ruta: Path) -> str | None:
    return ruta.read_bytes().decode("utf-8") if ruta.exists() else None


def _deshacer_lote(cambios, ids, engine, journal, ask):
    if ids:
        revertir(Resultado(False, archivos=[str(p) for p in cambios], escrito=True,
                           _ctx=(engine, journal, ask, list(ids))))


def revertir(resultado: Resultado) -> str:
    """Deshace con el diario las escrituras de ese resultado, por id y en orden inverso. El permiso con que se
    escribió cubre su reversión: no vuelve a preguntar (un PROHIBIDO del motor sigue valiendo)."""
    if resultado.revertido:
        return "Ya estaba revertido."
    if resultado._ctx is None or not resultado.escrito:
        return "No hay nada que revertir."
    engine, journal, ask, ids = resultado._ctx
    cuantas = len(ids)
    # Revertir lo propio se hace aunque la corrida se haya cancelado (lo cubre el permiso con que se escribió).
    token = GUARD.set(None)
    try:
        resultados = journal.undo_ids(engine, ids, ask, covered=True)
    finally:
        GUARD.reset(token)
    hechos = sum(1 for o in resultados if o.hecho)
    if hechos == cuantas:
        resultado.revertido = True
        resultado.escrito = False
        return f"Revertí los cambios ({hechos} archivo(s) como estaban)."
    parcial = next((o.mensaje for o in resultados if not o.hecho), "no se pudo deshacer")
    resultado.escrito = hechos < cuantas
    return f"Revertí {hechos} de {cuantas}; el resto queda ({parcial}). Usa /deshacer para terminarlo."


def _resumen(r: Resultado, titulo: str) -> str:
    partes = [titulo]
    for p in r.pasos:
        marca = "omitido" if p.omitido else ("ok" if p.ok else ("aviso" if p.aviso else "FALLÓ"))
        partes.append(f"- {p.nombre}: {marca}" + (f"\n    {p.salida.replace(chr(10), chr(10) + '    ')}"
                                                   if p.salida and (not p.ok or p.omitido) else ""))
    if r.diff:
        partes.append(r.diff)
    return "\n".join(partes)


def verificar(rutas, proyecto, engine, ask=None, timeout: float = TIMEOUT) -> Resultado:
    """Solo verificación (no escribe nada) de archivos que ya existen."""
    proyecto = Path(proyecto)
    archivos, errores = [], []
    for ruta in rutas:
        absoluta, error = _resolver(proyecto, ruta)
        if error:
            errores.append(error)
        elif not absoluta.is_file():
            errores.append(f"{ruta}: no existe")
        else:
            archivos.append(absoluta)
    if errores:
        return Resultado(False, errores=errores, mensaje="No verifiqué:\n- " + "\n- ".join(errores))
    pasos = verificar_archivos(archivos, proyecto, engine, ask, timeout)
    r = Resultado(_veredicto(pasos), pasos=pasos, archivos=list(map(str, archivos)))
    r.mensaje = _resumen(r, "Verificación " + ("correcta." if r.ok else "con fallos."))
    return r


# ---------------------------------------------------------------- contexto para el modelo


def contexto(ruta, pregunta: str, proyecto, engine=None, ask=None, max_lineas: int = 60, margen: int = 2) -> str:
    """Fragmento del archivo con números de línea, alrededor de las funciones/clases que la pregunta nombra.
    No llama a ningún modelo. Sin coincidencias: el principio del archivo."""
    proyecto = Path(proyecto)
    absoluta, error = _resolver(proyecto, str(ruta))
    if error:
        return error
    rel = absoluta.relative_to(proyecto.resolve()).as_posix()
    if _protegida(rel):
        return f"{rel}: archivo protegido, no lo leo."
    if not absoluta.is_file() or absoluta.stat().st_size > MAX_BYTES:
        return f"{rel}: no existe o pasa de 1 MB."
    if engine is None:
        return f"{rel}: sin motor de permisos no leo nada."
    permiso = engine.authorize(Request("archivo", "leer", str(absoluta)), ask)
    if not permiso.permitido:
        return permiso.mensaje or f"No leo {rel}."
    try:
        lineas = absoluta.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        return f"{rel}: no es texto UTF-8."

    palabras = {w.lower() for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", pregunta or "")}
    rangos: list[tuple[int, int, str]] = []        # (inicio, fin, nombre), 1-based inclusivos
    for inicio, fin, nombre in _definiciones(absoluta, "\n".join(lineas)):
        partes = {p for p in nombre.lower().split("_") if len(p) > 2}
        if nombre.lower() in palabras or (partes and partes <= palabras):
            rangos.append((inicio, fin, nombre))

    total = len(lineas)
    bloques: list[tuple[int, int]] = []
    restante = max_lineas
    for inicio, fin, _ in rangos:
        if restante <= 0:
            break
        a, b = max(1, inicio - margen), min(total, fin + margen)
        b = min(b, a + restante - 1)
        bloques.append((a, b))
        restante -= b - a + 1
    nota = ""
    if not bloques:
        bloques, nota = [(1, min(total, max_lineas))], "(sin coincidencias con funciones o clases: principio del archivo)\n"
    ancho = len(str(total))
    salida = [f"{rel} ({total} líneas)", nota.rstrip()] if nota else [f"{rel} ({total} líneas)"]
    ultimo = 0
    for a, b in sorted(bloques):
        a = max(a, ultimo + 1)
        if a > b:
            continue
        if ultimo and a > ultimo + 1:
            salida.append("   ...")
        salida += [f"{k:>{ancho}} | {lineas[k - 1]}" for k in range(a, b + 1)]
        ultimo = b
    if ultimo < total and not nota:
        salida.append("   ...")
    elif ultimo < total:
        salida.append(f"   ... ({total - ultimo} líneas más)")
    return "\n".join(salida)


def _definiciones(ruta: Path, fuente: str) -> list[tuple[int, int, str]]:
    if ruta.suffix == ".py":
        try:
            arbol = ast.parse(fuente)
        except SyntaxError:
            arbol = None
        if arbol is not None:
            return [(n.lineno, n.end_lineno or n.lineno, n.name) for n in ast.walk(arbol)
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    # Otros lenguajes (o .py que no compila): definiciones por expresión regular, hasta la siguiente.
    patron = re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:def|class|function|fn|func)\s+([A-Za-z_]\w*)")
    lineas = fuente.splitlines()
    encontrados = [(k + 1, m.group(1)) for k, ln in enumerate(lineas) if (m := patron.match(ln))]
    return [(ini, (encontrados[k + 1][0] - 1 if k + 1 < len(encontrados) else len(lineas)), nombre)
            for k, (ini, nombre) in enumerate(encontrados)]


# ---------------------------------------------------------------- comandos de texto


def manejar(texto: str, proyecto, engine, journal, settings=None, ask=None) -> str | None:
    """None si el flag está apagado o el texto no es de /arnes."""
    if not habilitada(settings):
        return None
    cuerpo = (texto or "").strip()
    primera, _, resto = cuerpo.partition("\n")
    partes = primera.split(None, 2)
    if not partes or partes[0].lower() != "/arnes":
        return None
    sub = partes[1].lower() if len(partes) > 1 else ""
    argumento = partes[2].strip() if len(partes) > 2 else ""

    if sub == "verificar":
        if not argumento:
            return "Uso: /arnes verificar <ruta>"
        return verificar([argumento.strip("`\"'")], proyecto, engine, ask).mensaje

    if sub == "aplicar":
        ediciones, errores = parsear((argumento + "\n" if argumento else "") + resto)
        if errores:
            return "No apliqué nada:\n- " + "\n- ".join(errores)
        return aplicar(ediciones, proyecto, engine, journal, ask).mensaje

    if sub == "contexto":
        ruta, _, pregunta = argumento.partition(" ")
        if not ruta:
            return "Uso: /arnes contexto <ruta> <pregunta>"
        return contexto(ruta.strip("`\"'"), pregunta, proyecto, engine, ask)

    return ("Uso:\n/arnes verificar <ruta>\n/arnes aplicar   (con los bloques BUSCAR/REEMPLAZAR en las líneas siguientes)\n"
            "/arnes contexto <ruta> <pregunta>")
