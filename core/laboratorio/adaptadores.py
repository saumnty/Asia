"""Adaptadores del laboratorio: una herramienta = detectar, comando, normalizar.

Cada adaptador devuelve una lista de `Hallazgo` con la misma forma, sea cual sea la herramienta.
Nada se instala: lo que no está, se anota como "no instalada" en el reporte.

Estados de cada herramienta (idea de los parches de rea, docs/parches/rea/): "limpio" solo si corrió, terminó con
un código suyo y su salida es un informe completo sin hallazgos. Si se cayó, se cortó o no se entiende, es
"desconocido", nunca limpio; si no corrió, "no evaluado".

pip-audit (decisión R4) audita sin instalar nada, y siempre de una sola forma: una lista `nombre==versión` que
escribe Asia, con --no-deps --disable-pip. La lista junta lo instalado en el .venv del repo (solo si tiene
pyvenv.cfg), que Asia lee ella misma de cada *.dist-info/METADATA, y las versiones exactas de requirements.txt.
`pip-audit --path` no se lanza nunca: hace que pip lea el site-packages, y un *.egg-link (un archivo de texto
que se sube con git) lo llevaba a leer cualquier ruta, también fuera del repo. Lo que no se puede leer o validar
no se sigue y el resultado no es "limpio"; la lista sola tampoco presenta el proyecto como limpio. Si no hay ni
lo uno ni lo otro, "no evaluado". Si falla, no se vuelve a `pip-audit -r requirements.txt`, que resuelve y puede
ejecutar código de instalación. Un modo solo se usa si está en MODOS_PIP_AUDIT, que sigue VACÍO: añadir uno lo
decide el usuario (la comprobación sin red está en test/test_pip_audit_sin_codigo_del_repo.py).

TODO(opus): [sin probar] validar el formato real de salida de cada herramienta con una muestra
grabada (test/fixtures) y pruebas pytest de cada `normalizar`; pip-audit consulta PyPI (es nivel
red: hoy se salta en modo local y pregunta en los demás por no estar en la lista de comandos
libres); atheris solo se detecta (Linux), falta el arnés de fuzzing; hypothesis corre
test/test_propiedades.py.
"""
import hashlib
import importlib.util
import json
import os
import re
import shlex
import stat
import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

from core import programas
from core.permissions.rules import RED
from core.secrets_filter import redact

ALTA, MEDIA, BAJA = "alta", "media", "baja"
EXPUESTO, LIMPIO, DESCONOCIDO, NO_EVALUADO = "expuesto", "limpio", "desconocido", "no evaluado"
ORDEN = {ALTA: 0, MEDIA: 1, BAJA: 2}
MAX_SALIDA = 400_000
TIMEOUT = 300

# Dependencias, cachés y copias del propio repo: no son su código, y recorrerlas no termina en el límite de tiempo
# (el .venv de Asia: 58 000 archivos).
FUERA = (".git", ".venv", "venv", "node_modules", "__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache",
         ".claude/worktrees")
# Estas dos solo si de verdad son un entorno (llevan pyvenv.cfg): sin él pueden ser código del repo.
ENTORNOS = ("venv", ".venv")
FIJAS = tuple(f for f in FUERA if f not in ENTORNOS)
MAX_MB = 10               # lo que pesa más no lo revisan los buscadores de secretos
MAX_ORDEN = 30_000        # caracteres: Windows no admite una orden de más de 32 767
SIN_DEPENDENCIAS = (f"No revisé dependencias, cachés ni copias del repo ({', '.join(FIJAS)}, y las carpetas "
                    f"{' y '.join(ENTORNOS)} que tengan pyvenv.cfg).")
GITLEAKS_CONFIG = Path(__file__).with_name("gitleaks.toml")
# El repo auditado no decide qué secretos se le perdonan: gitleaks y detect-secrets no hacen caso de sus
# comentarios ("gitleaks:allow", "pragma: allowlist secret", "whitelist", "nextline"). Comprobado con gitleaks
# 8.30.1 y detect-secrets 1.5.0; su .gitleaks.toml ya lo tapa --config y .secrets.baseline solo se lee con --baseline.
SIN_PERMITIDOS_GITLEAKS = "--ignore-gitleaks-allow"
SIN_PERMITIDOS_DETECT_SECRETS = "--disable-filter detect_secrets.filters.allowlist.is_line_allowlisted"

# Los modos de pip-audit confirmados: "venv" (lo instalado en el .venv, leído por Asia) y/o "lista" (las
# versiones exactas de requirements.txt). Los dos van por la misma orden. Vacío hasta comprobar con el pip-audit
# instalado que no instala ni ejecuta paquetes (R4). Añadir uno es una decisión del usuario, con su prueba.
MODOS_PIP_AUDIT: frozenset = frozenset()
# El pip-audit del intérprete de Asia ("python" es sys.executable), nunca el primero del PATH. -I: ni la carpeta
# actual (la del repo) ni PYTHONPATH entran en su sys.path. -I no se hereda: el "python -m pip" que pip-audit
# lanza desde el repo lo protege PYTHONSAFEPATH (en el entorno del adaptador).
ALCANCE_RUFF = ("ruff se salta por su cuenta venv, .venv, node_modules, site-packages y otras carpetas por su nombre, "
                "también sin pyvenv.cfg.")
ALCANCE_MYPY = ("mypy se salta por su cuenta las carpetas que empiezan por «.» (también una .venv sin pyvenv.cfg), "
                "las site-packages, node_modules y __pycache__, estén donde estén.")
ORDEN_PIP_AUDIT = "python -I -m pip_audit -f json --no-deps --disable-pip -r {ruta}"
MAX_REQUISITOS = 1024 * 1024
MAX_ENTRADAS_SITIO = 20_000     # entradas de site-packages que se miran
MAX_PAQUETES = 3_000            # *.dist-info que se leen
MAX_METADATA = 64 * 1024        # bytes de METADATA que se leen (Name y Version van en la cabecera)
EXACTA = re.compile(r"^(?P<nombre>[A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[A-Za-z0-9._,\s-]*\])?\s*==\s*"
                    r"(?P<version>[A-Za-z0-9][A-Za-z0-9.+!_-]*)$")


@dataclass
class Hallazgo:
    herramienta: str
    severidad: str
    archivo: str
    linea: int
    codigo: str
    mensaje: str          # sin secretos: pasa por redact; de los detectores de secretos, solo el tipo


def sin_repetidos(hallazgos) -> list:
    """Sin los idénticos (herramienta, severidad, archivo, línea, código y mensaje), en su orden. Pasa, p. ej.,
    cuando pip-audit da el mismo aviso dos veces o en dos tandas."""
    unicos = {(h.herramienta, h.severidad, h.archivo, h.linea, h.codigo, h.mensaje): h for h in hallazgos}
    return list(unicos.values())


def hallazgo(herramienta, severidad, archivo, linea, codigo, mensaje) -> Hallazgo:
    try:
        linea = int(linea or 0)
    except (TypeError, ValueError):
        linea = 0
    texto = " ".join(redact(str(mensaje or ""))[0].split())[:300]
    return Hallazgo(herramienta, severidad if severidad in ORDEN else MEDIA, str(archivo or "").replace("\\", "/"),
                    linea, str(codigo or ""), texto)


def _json(salida):
    """El primer JSON de la salida (las herramientas a veces escriben avisos antes). Se prueba cada
    apertura en orden de aparición: la más temprana es el documento entero, no una lista de dentro
    (bandit y detect-secrets abren con "{" y su primera "[" es la de "errors" o "plugins_used")."""
    for intento, abre in enumerate(re.finditer(r"[\[{]", salida)):
        if intento >= 50:
            break
        try:
            return json.JSONDecoder().raw_decode(salida[abre.start():])[0]
        except ValueError:
            continue
    return None


def _modulo(nombre) -> bool:
    try:
        return importlib.util.find_spec(nombre) is not None
    except (ImportError, ValueError):
        return False


@dataclass(frozen=True)
class Plan:
    """Cómo correr una herramienta en un repo concreto."""
    comando: str                  # con {ruta} si lineas no es None
    alcance: str                  # qué se revisa (va al informe)
    lineas: tuple | None = None   # un archivo temporal que Asia escribe y borra
    parcial: str = ""             # sin hallazgos no es "limpio": por qué
    archivos: tuple = ()          # ((ruta, texto), ...) de Asia que hay que escribir antes de lanzar


def versiones_exactas(requisitos: Path) -> tuple:
    """(["nombre==versión"], cuántas líneas quedaron fuera). Solo `nombre==versión` literal: nada de rangos,
    comodines, URLs, marcadores, -r, -e ni otras opciones, que no se siguen."""
    exactas, fuera = [], 0

    for linea in Path(requisitos).read_text(encoding="utf-8-sig", errors="replace").splitlines():
        linea = re.split(r"(?:^|\s)#", linea, maxsplit=1)[0]
        linea = linea.split(" --hash")[0].rstrip().removesuffix("\\").strip()

        if not linea or linea.startswith("--hash"):
            continue

        hallada = EXACTA.match(linea)

        if hallada:
            exactas.append(f"{hallada['nombre']}=={hallada['version']}")
        else:
            fuera += 1

    return exactas, fuera


def _enlace(ruta) -> bool:
    """Un enlace simbólico, una unión o cualquier punto de reanálisis de Windows (o algo que no se deja mirar):
    no se sigue."""
    try:
        estado = os.lstat(ruta)
    except OSError:
        return True
    return _es_enlace(estado)


def _es_enlace(estado) -> bool:
    return stat.S_ISLNK(estado.st_mode) or bool(getattr(estado, "st_file_attributes", 0)
                                                & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _archivo(ruta) -> bool:
    """Un archivo normal, mirado sin seguir enlaces (os.path.isfile seguiría uno a \\\\host\\share)."""
    try:
        estado = os.lstat(ruta)
    except OSError:
        return False
    return stat.S_ISREG(estado.st_mode) and not _es_enlace(estado)


def _tramos(repo: Path, *partes) -> str:
    """"" si cada tramo de repo/partes existe y ninguno es un enlace o una unión; "falta" si alguno no existe;
    "enlace" si alguno lo es o no se deja mirar. Solo lstat: nada que siga un enlace antes de saberlo."""
    for n in range(1, len(partes) + 1):
        try:
            estado = os.lstat(repo.joinpath(*partes[:n]))
        except FileNotFoundError:
            return "falta"
        except OSError:
            return "enlace"
        if _es_enlace(estado):
            return "enlace"
    return ""


def _site_packages(repo: Path) -> Path | None:
    # Ningún tramo puede ser un enlace ni una unión: auditaría otro entorno (p. ej. el de Asia) o leería fuera.
    candidatas = [(".venv", "Lib", "site-packages")]
    if _tramos(repo, ".venv", "lib") == "":
        try:
            with os.scandir(repo / ".venv" / "lib") as entradas:
                versiones = sorted(e.name for e in entradas if e.name.lower().startswith("python"))
        except OSError:
            versiones = []
        candidatas += [(".venv", "lib", version, "site-packages") for version in versiones]
    for partes in candidatas:
        if _tramos(repo, *partes) == "" and stat.S_ISDIR(os.lstat(repo.joinpath(*partes)).st_mode):
            return repo.joinpath(*partes)
    return None


def _canonico(nombre: str) -> str:
    return re.sub(r"[-_.]+", "-", nombre).lower()


def _cabecera(metadata: Path) -> tuple:
    """(Name, Version) de la cabecera de un METADATA, o None si no es un archivo normal o no se puede leer."""
    if _enlace(metadata) or not metadata.is_file():
        return None
    try:
        with open(metadata, "rb") as archivo:
            texto = archivo.read(MAX_METADATA).decode("utf-8", errors="replace")
    except OSError:
        return None
    campos = {}
    for linea in texto.splitlines():
        if not linea.strip():
            break                                   # fin de la cabecera
        clave, dos_puntos, valor = linea.partition(":")
        if dos_puntos and clave.strip().lower() in ("name", "version"):
            campos.setdefault(clave.strip().lower(), valor.strip())
    return campos.get("name"), campos.get("version")


def instalados(paquetes: Path) -> tuple:
    """(["nombre==versión"], cuántas entradas quedaron fuera, si pasó de un tope y no miré todas). Lee Name y
    Version de cada *.dist-info/METADATA sin seguir enlaces ni uniones, con la misma validación estricta que
    requirements.txt. No se sigue: un *.dist-info sin METADATA legible o con un nombre o versión raros, un
    *.egg-info, *.egg-link o *.egg (pip list los seguía, también a una ruta de fuera), ni lo que pase de los topes.
    Las versiones son las que declaran esos archivos, que controla el repo."""
    lineas, fuera, leidos, tope = [], 0, 0, False

    try:
        with os.scandir(paquetes) as entradas:
            for numero, entrada in enumerate(entradas):
                if numero >= MAX_ENTRADAS_SITIO:
                    tope = True
                    break
                nombre = entrada.name.lower()
                if nombre.endswith((".egg-info", ".egg-link", ".egg")):
                    fuera += 1
                    continue
                if not nombre.endswith(".dist-info"):
                    continue
                leidos += 1
                cabecera = None
                if leidos <= MAX_PAQUETES and not _enlace(entrada.path) and entrada.is_dir(follow_symlinks=False):
                    cabecera = _cabecera(Path(entrada.path) / "METADATA")
                hallada = cabecera and all(cabecera) and EXACTA.match(f"{cabecera[0]}=={cabecera[1]}")
                if hallada and (hallada["nombre"], hallada["version"]) == cabecera:
                    lineas.append(f"{cabecera[0]}=={cabecera[1]}")
                else:
                    fuera += 1
    except OSError:
        tope = True

    return list(dict.fromkeys(lineas)), fuera, tope


def _sin_confirmar(modo: str, que: str) -> str:
    return (f"el modo {que} está desactivado: no se ha comprobado que sus opciones no instalen ni ejecuten "
            "paquetes (R4)") if modo not in MODOS_PIP_AUDIT else ""


def _tandas(lineas) -> list:
    """pip-audit rechaza entera una lista con dos versiones del mismo paquete: cada versión va en una tanda en la
    que su paquete no se repite. Ninguna se descarta."""
    tandas = []
    for linea in lineas:
        nombre = _canonico(linea.partition("==")[0])
        tanda = next((t for t in tandas if nombre not in t), None)
        if tanda is None:
            tanda = {}
            tandas.append(tanda)
        tanda[nombre] = linea
    return [tuple(t.values()) for t in tandas]


def planear_pip_audit(repo: Path):
    """Un Plan, o por qué no se puede auditar sin instalar nada. Audita la unión de lo instalado en el .venv y las
    versiones exactas de requirements.txt; lo que no cuadre entre ellos o no se pudo leer lo hace parcial."""
    repo = Path(repo).resolve()
    requisitos = repo / "requirements.txt"
    # Antes de mirar nada que siga enlaces: un .venv o un requirements.txt que sea (o pase por) un enlace no se
    # sigue (uno a \\host\share contactaría ese servidor) ni se calla: no se evalúa.
    venv, en_requisitos = _tramos(repo, ".venv", "pyvenv.cfg"), _tramos(repo, "requirements.txt")
    for que, estado in ((".venv", venv), ("requirements.txt", en_requisitos)):
        if estado == "enlace":
            return f"{que} (o algo de su camino) es un enlace o una unión, o no se deja mirar: no lo sigo"
    # Como en ENTORNOS: sin pyvenv.cfg, .venv es una carpeta más del repo.
    hay_venv = venv == "" and _archivo(repo / ".venv" / "pyvenv.cfg")
    hay_requisitos = en_requisitos == "" and _archivo(requisitos)

    if not hay_venv and not hay_requisitos:
        return "no hay .venv (con pyvenv.cfg) ni requirements.txt"

    lineas, revisado, parcial = [], [], []

    if hay_venv:
        if desactivado := _sin_confirmar("venv", "del .venv"):
            return desactivado

        paquetes = _site_packages(repo)

        if paquetes is None:
            return "hay un .venv pero no encuentro sus paquetes dentro del repo (no paso a la lista)"

        relativa = paquetes.relative_to(repo).as_posix()
        lineas, fuera, tope = instalados(paquetes)
        revisado.append(f"{len(lineas)} paquete(s) instalados en {relativa}, con la versión que declaran sus "
                        "metadatos (*.dist-info/METADATA, archivos que controla el repo: no se comprueba que sea la "
                        "que de verdad hay instalada)")
        if fuera or tope:
            parcial.append(f"{fuera} entrada(s) de {relativa} no se pudieron leer o validar y quedaron fuera"
                           + (f" (y no miré todas: pasa de los topes de {MAX_ENTRADAS_SITIO} entradas o "
                              f"{MAX_PAQUETES} paquetes)" if tope else ""))

    if hay_requisitos:
        if os.lstat(requisitos).st_size > MAX_REQUISITOS:
            if not hay_venv:
                return "requirements.txt pasa de 1 MB"
            parcial.append("requirements.txt pasa de 1 MB y no lo revisé")
        else:
            exactas, sin_exacta = versiones_exactas(requisitos)

            if not exactas and not hay_venv:
                return f"requirements.txt no tiene ninguna versión exacta ({sin_exacta} línea(s) sin ==)"
            if exactas and (desactivado := _sin_confirmar("lista", "de la lista")):
                return desactivado

            versiones = {}
            for linea in lineas:
                nombre, _, version = linea.partition("==")
                versiones.setdefault(_canonico(nombre), set()).add(version)

            faltan = distintas = 0
            for exacta in exactas:
                nombre, _, version = exacta.partition("==")
                instaladas = versiones.get(_canonico(nombre))
                if instaladas is None:
                    faltan += 1
                elif version not in instaladas:
                    distintas += 1
                if version not in (instaladas or ()):
                    lineas.append(exacta)
            lineas = list(dict.fromkeys(lineas))
            revisado.append(f"{len(exactas)} versión(es) exacta(s) de requirements.txt, sin sus dependencias")

            if sin_exacta:
                parcial.append(f"{sin_exacta} línea(s) de requirements.txt sin versión exacta quedaron fuera")
            if not hay_venv:
                parcial.append("la lista sola no revisa el proyecto entero")
            elif faltan or distintas:
                parcial.append(f"{faltan} versión(es) de requirements.txt no están en el .venv y {distintas} no "
                               "coinciden con la instalada (se auditan las dos)")

    if not lineas:
        return "no encontré ningún paquete que auditar" + (f": {'; '.join(parcial)}" if parcial else "")

    tandas = len(_tandas(lineas))
    alcance = ("; ".join(revisado) + (f"; en {tandas} tandas (pip-audit no admite dos versiones del mismo paquete "
                                      "en una)" if tandas > 1 else "")
               + (f"; {'; '.join(parcial)}" if parcial else ""))
    return Plan(ORDEN_PIP_AUDIT, alcance, tuple(lineas), "; ".join(parcial))


def vedadas_de(repo) -> tuple:
    """Subcarpetas de un repo del laboratorio que no se leen como código (p. ej. data/ de ARTEX). Sin asia_2_x o fuera del registro, ()."""
    try:
        from core.x2.lab import arrancador

        return tuple(v.lower() for v in arrancador.vedadas_del_repo(repo))
    except Exception:
        return ("data",)            # falla cerrado: ante un error, data/ no se lee


def _fuera(camino, nombre: str, relativa: str, es_carpeta: bool, vedadas=()) -> bool:
    """Si esa entrada se deja fuera. relativa: desde la raíz del repo, con "/"."""
    corto = nombre.lower()

    if es_carpeta and relativa.lower() in vedadas:
        return True

    if corto in ENTORNOS:
        # Un enlace con ese nombre se deja fuera sin mirar dentro (seguirlo podría contactar \\host\share).
        return _enlace(camino) or es_carpeta and _archivo(os.path.join(camino, "pyvenv.cfg"))

    return relativa.lower() in FUERA or (es_carpeta and corto in FUERA)


def rutas_del_proyecto(repo: Path, max_bytes: int | None = None, enlaces: list | None = None) -> tuple:
    """(["./ruta"], cuántos archivos quedaron fuera por tamaño). Las carpetas enteras que se puedan; la que
    contenga algo de FUERA (o un archivo mayor que max_bytes) se abre y se listan sus partes. Los enlaces no se
    siguen; si se pasa enlaces, recibe sus nombres."""
    grandes = 0
    vedadas = vedadas_de(repo)

    def recorrer(carpeta: Path, relativa: str):
        """(rutas que cubren la carpeta, True si va entera)."""
        nonlocal grandes
        partes, entera = [], True

        for entrada in sorted(os.scandir(carpeta), key=lambda e: e.name.lower()):
            nombre = f"{relativa}{entrada.name}"
            es_carpeta = entrada.is_dir(follow_symlinks=False)
            camino = Path(entrada.path)

            if _fuera(entrada.path, entrada.name, nombre, es_carpeta, vedadas):
                entera = False
            # Un enlace o una unión: su destino puede estar fuera del repo (lstat antes que resolve, que lo sigue).
            elif _enlace(entrada.path) or os.path.normcase(str(camino.resolve())) != os.path.normcase(
                    str(camino.absolute())):
                entera = False
                if enlaces is not None:
                    enlaces.append(nombre)
            elif es_carpeta:
                dentro, completa = recorrer(camino, nombre + "/")
                partes.extend([f"./{nombre}"] if completa else dentro)
                entera = entera and completa
            elif max_bytes is not None and entrada.stat().st_size > max_bytes:
                grandes, entera = grandes + 1, False
            else:
                partes.append(f"./{nombre}")

        return partes, entera

    return recorrer(Path(repo).resolve(), "")[0], grandes


def _sin_seguir(enlaces: list, tope: int = 10) -> str:
    """Lo que el informe dice de los enlaces y uniones que no van en la orden."""
    if not enlaces:
        return ""
    resto = f" y {len(enlaces) - tope} más" if len(enlaces) > tope else ""
    return f" No sigo enlaces ni uniones: {', '.join(enlaces[:tope])}{resto}."


def _excluidas_en(repo: Path):
    """Las carpetas del repo que se dejan fuera, estén a la profundidad que estén (sin entrar en ellas)."""
    vedadas = vedadas_de(repo)

    for actual, subcarpetas, _ in os.walk(repo):
        relativa = Path(actual).relative_to(repo).as_posix()
        quedan = []

        for sub in sorted(subcarpetas):
            nombre = sub if relativa == "." else f"{relativa}/{sub}"

            if _fuera(os.path.join(actual, sub), sub, nombre, True, vedadas):
                yield nombre
            elif not _enlace(os.path.join(actual, sub)):     # os.walk de 3.11 entra en una unión: no se sigue
                quedan.append(sub)

        subcarpetas[:] = quedan


def carpetas_excluidas(repo: Path, tope: int = 40) -> list:
    """Las que de verdad existen en el repo, para el informe: una "node_modules" honda podría ser código suyo, y
    hay que decir que no se miró."""
    halladas = []

    for nombre in _excluidas_en(Path(repo).resolve()):
        if nombre.rsplit("/", 1)[-1] != "__pycache__":
            halladas.append(nombre)
        if len(halladas) >= tope:
            return [*halladas, "y más"]

    return halladas


def entornos(repo: Path) -> list:
    """Todas las carpetas venv o .venv del repo que son un entorno (con pyvenv.cfg)."""
    return [n for n in _excluidas_en(Path(repo).resolve()) if n.rsplit("/", 1)[-1].lower() in ENTORNOS]


# bandit parte -x por comas y lee cada trozo como un comodín: ahí no entra ningún nombre del repo (una carpeta ","
# con un entorno dentro dejaba la auditoría sin revisar nada, y "limpio"). Lo que se revisa va escrito ruta a ruta,
# lo que además impide que siga una unión hacia fuera. El -x fijo está para quitar sus exclusiones de serie, que se
# llevan todo lo que contenga ".git" (también .github/). Como cada trozo se compara además como parte de la ruta,
# "<>" es algo que ningún nombre de Windows puede llevar (con "__pycache__" se callaba "x__pycache__y.py").
ORDEN_BANDIT = "bandit -f json -q -x '<>' -r"


MAX_BANDIT_INI = 16 * 1024
BANDIT_RUTA = re.compile(r"[\w][\w .-]*(?:/[\w][\w .-]*)*")
BANDIT_PRUEBA = re.compile(r"B\d{3}")


def config_bandit(repo: Path):
    """(rutas excluidas, pruebas que se saltan, entradas que no valen) del `.bandit` de la raíz del repo, o ([], [], 0)
    si no hay. Solo `exclude` (rutas relativas al repo, sin comodines ni «..») y `skips` (B101…): el archivo es del
    repo auditado, así que no se copia nada de él que no sea una ruta sencilla o un código de prueba. Un `.bandit`
    ilegible no se usa (se revisa más, no menos). Lo demás de bandit (`tests`, `targets`…) se ignora."""
    import configparser

    archivo = Path(repo) / ".bandit"

    try:
        if archivo.is_symlink() or not archivo.is_file() or archivo.stat().st_size > MAX_BANDIT_INI:
            return [], [], 0

        lector = configparser.ConfigParser(interpolation=None, strict=False)
        lector.read_string(archivo.read_text(encoding="utf-8-sig"))
        seccion = lector["bandit"] if lector.has_section("bandit") else {}
    except (OSError, UnicodeError, configparser.Error):
        return [], [], 0

    excluidas, saltadas, malas = [], [], 0

    for crudo in str(seccion.get("exclude", "")).split(","):
        ruta = crudo.strip().replace("\\", "/").removeprefix("./").strip("/")

        if not ruta:
            continue
        if BANDIT_RUTA.fullmatch(ruta) and ".." not in ruta.split("/"):
            excluidas.append(ruta) if ruta not in excluidas else None
        else:
            malas += 1

    for crudo in str(seccion.get("skips", "")).split(","):
        codigo = crudo.strip().upper()

        if not codigo:
            continue
        if BANDIT_PRUEBA.fullmatch(codigo):
            saltadas.append(codigo) if codigo not in saltadas else None
        else:
            malas += 1

    return excluidas, saltadas, malas


def _cubierta(ruta: str, excluidas: list) -> bool:
    """La ruta de la orden ("./a/b") es una de las excluidas o está dentro de una."""
    ruta = ruta.removeprefix("./").lower()
    return any(ruta == e.lower() or ruta.startswith(e.lower() + "/") for e in excluidas)


def planear_bandit(repo: Path):
    repo, enlaces = Path(repo).resolve(), []
    excluidas, saltadas, malas = config_bandit(repo)
    rutas = [r for r in rutas_del_proyecto(repo, enlaces=enlaces)[0]
             if (repo / r).is_dir() or r.lower().endswith((".py", ".pyw"))]
    sin_excluidas = [r for r in rutas if not _cubierta(r, excluidas)]

    if not sin_excluidas:
        return ("no hay código Python que revisar" if not rutas
                else f"todo el código Python está en lo que excluye el .bandit del repo ({', '.join(excluidas)})")

    # Ningún nombre del repo va a -x: bandit lo busca como subcadena de cualquier ruta ("t" saltaría ./tools). Una
    # excluida dentro de una carpeta que va entera ("./scripts" con "scripts/b8") se quita sustituyendo la carpeta por
    # sus hijos. Y --ini apunta a un archivo propio vacío: así bandit no aplica un .bandit anidado del repo auditado.
    sin_excluidas = _sin_lo_excluido(repo, sin_excluidas, excluidas)

    if not sin_excluidas:
        return f"todo el código Python está en lo que excluye el .bandit del repo ({', '.join(excluidas)})"

    vacio = Path(tempfile.gettempdir()) / "asia_lab" / "bandit-vacio.ini"
    orden = f"bandit -f json -q -x '<>' --ini {shlex.quote(vacio.as_posix())}"
    orden += f" -s {','.join(saltadas)}" if saltadas else ""
    orden += " -r"
    alcance = SIN_DEPENDENCIAS + _sin_seguir(enlaces)

    if excluidas or saltadas:
        alcance += " Respeté el .bandit del repo:"
        alcance += f" sin revisar {', '.join('./' + e for e in excluidas)}." if excluidas else ""
        alcance += f" sin las pruebas {', '.join(saltadas)}." if saltadas else ""
    if malas:
        alcance += f" Ignoré {malas} entradas del .bandit que no son una ruta sencilla ni un código B###."

    plan = _con_rutas(orden, sin_excluidas, alcance)
    return replace(plan, archivos=((str(vacio), "[bandit]" + chr(10)),)) if isinstance(plan, Plan) else plan


def _sin_lo_excluido(repo: Path, rutas: list, excluidas: list) -> list:
    """Las rutas de la orden sin lo excluido: una carpeta que contiene una excluida se cambia por sus hijos."""
    salida = []

    for ruta in rutas:
        limpia = ruta.removeprefix("./")
        dentro = any(e.lower().startswith(limpia.lower() + "/") for e in excluidas)

        if not dentro:
            salida.append(ruta)
            continue
        try:
            hijos = sorted(os.scandir(repo / limpia), key=lambda x: x.name)
        except OSError:
            continue
        for hijo in hijos:
            nombre = f"{ruta}/{hijo.name}"

            if hijo.is_symlink() or hijo.name == "__pycache__" or _cubierta(nombre, excluidas):
                continue
            if hijo.is_dir() or hijo.name.lower().endswith((".py", ".pyw")):
                salida.extend(_sin_lo_excluido(repo, [nombre], excluidas))

    return salida


def _literal(ruta: str) -> str:
    """Una ruta como expresión regular de Go (que no admite todos los escapes de re.escape), con las dos barras."""
    return r"[\\/]".join(re.sub(r"([\\.^$*+?()\[\]{}|])", r"\\\1", parte) for parte in ruta.split("/"))


def _orden_gitleaks(config: Path) -> str:
    return ("gitleaks detect --no-git --redact --no-banner --no-color --log-level error "
            "--report-format json --report-path - "
            f"--max-target-megabytes {MAX_MB} --config {shlex.quote(config.as_posix())} {SIN_PERMITIDOS_GITLEAKS}")


def planear_gitleaks(repo: Path):
    """La configuración de gitleaks no sabe mirar si hay un pyvenv.cfg: con entornos en el repo se escribe una que
    los nombra uno a uno. Su nombre sale de su contenido, así la orden que apruebas dice cuál es."""
    alcance = f"{SIN_DEPENDENCIAS} Tampoco los archivos de más de {MAX_MB} MB."
    hay = entornos(repo)

    if not hay:
        return Plan(_orden_gitleaks(GITLEAKS_CONFIG), alcance)
    if any("'''" in e for e in hay):
        return "una carpeta del repo tiene un nombre que no puedo escribir en la configuración de gitleaks"

    lista = ",\n         ".join(f"'''^{_literal(e)}[\\\\/]'''" for e in hay)
    texto = (GITLEAKS_CONFIG.read_text(encoding="utf-8")
             + f'\n[[allowlists]]\ndescription = "entornos con pyvenv.cfg"\npaths = [{lista}]\n')
    config = Path(tempfile.gettempdir()) / "asia_lab" / f"gitleaks-{hashlib.sha256(texto.encode()).hexdigest()[:16]}.toml"
    return Plan(_orden_gitleaks(config), alcance, archivos=((str(config), texto),))


def _con_rutas(orden: str, rutas: list, alcance: str):
    comando = f"{orden} {' '.join(shlex.quote(r) for r in rutas)}"
    return "son demasiadas rutas para una sola orden" if len(comando) > MAX_ORDEN else Plan(comando, alcance)


def planear_detect_secrets(repo: Path):
    """Las rutas del proyecto escritas una a una: con "." recorre también el .venv, y lee entero cualquier
    archivo, por grande que sea."""
    enlaces = []
    rutas, grandes = rutas_del_proyecto(repo, MAX_MB * 1024 * 1024, enlaces)

    if not rutas:
        return "no hay archivos que revisar"

    extra = f" Tampoco {grandes} archivo(s) de más de {MAX_MB} MB." if grandes else ""
    return _con_rutas(f"detect-secrets scan --all-files {SIN_PERMITIDOS_DETECT_SECRETS}", rutas,
                      SIN_DEPENDENCIAS + extra + _sin_seguir(enlaces))


def gitleaksignore(repo: Path) -> str:
    """Por qué gitleaks pudo callar hallazgos que no se pueden ignorar, o "". Lee siempre el .gitleaksignore de la
    carpeta que revisa (sin distinguir mayúsculas en Windows), aunque se le dé otro con --gitleaks-ignore-path, y no
    tiene opción para no leerlo (comprobado con gitleaks 8.30.1). Los de las subcarpetas no los lee."""
    try:
        hay = any(entrada.name.lower() == ".gitleaksignore" for entrada in os.scandir(repo))
    except OSError:
        return "no pude comprobar si el repo tiene un .gitleaksignore, que gitleaks lee siempre"
    return ("el repo tiene un .gitleaksignore, que gitleaks lee siempre y no se puede desactivar: "
            "pudo callar hallazgos") if hay else ""


def planear_yamllint(repo: Path):
    """Solo carpetas y YAML: un archivo escrito en la orden se revisa como YAML, sea lo que sea."""
    repo, enlaces = Path(repo).resolve(), []
    rutas = [r for r in rutas_del_proyecto(repo, enlaces=enlaces)[0]
             if (repo / r).is_dir() or r.lower().endswith((".yml", ".yaml", "/.yamllint"))]

    if not rutas:
        return "no hay archivos YAML"

    return _con_rutas("yamllint -f parsable", rutas, SIN_DEPENDENCIAS + _sin_seguir(enlaces))


@dataclass
class Adaptador:
    nombre: str
    comando: str                       # relativo a la raíz del repo
    normalizar: object                 # (salida, repo) -> [Hallazgo]
    ejecutable: str | None = None      # binario en el PATH
    modulo: str | None = None          # o módulo de Python importable
    red: bool = False                  # consulta internet: no corre en modo local
    solo_linux: bool = False
    requiere: str | None = None        # archivo que debe existir en el repo (p. ej. Dockerfile)
    instalar: str = ""                 # cómo instalarla; por defecto "pip install <módulo>"
    # Para poder decir "limpio": con qué códigos termina bien, con cuál dice "sin hallazgos" o "con hallazgos",
    # y cómo se reconoce un informe completo cuando no hay ninguno.
    codigos: tuple = (0, 1)
    con_hallazgos: tuple = (1,)        # con estos códigos tiene que haber al menos un hallazgo
    informe_vacio: object = None       # (salida) -> bool: un informe entero y sin hallazgos
    pendiente: str = ""                # aún no analiza nada: no se corre
    aviso: str = ""                    # lo que hay que saber antes de decir que sí (va en la pregunta)
    planear: object = None             # (repo) -> Plan, o por qué no corre; manda sobre `comando`
    alcance: str = ""                  # qué deja sin revisar `comando` (va al informe)
    entorno: tuple = ()                # ((variable, valor), ...) que se suman al entorno mínimo
    callado: object = None             # (repo) -> str: por qué el repo pudo callar hallazgos sin remedio, o ""

    def comando_para(self, repo: Path) -> str:
        """El comando que de verdad se lanzará en el repo (el que se enseña y cubre el "sí" de la corrida)."""
        plan = self.planear(Path(repo)) if self.planear else None
        return plan.comando if isinstance(plan, Plan) and plan.lineas is None else self.comando

    def fijado(self, repo: Path) -> "Adaptador":
        """El mismo adaptador con su plan ya hecho: lo que se enseña al preguntar es lo que se lanza, aunque
        aparezca un archivo mientras corren las herramientas anteriores."""
        if self.planear is None or self.red:      # pip-audit se pregunta aparte, cuando le toca
            return self
        plan = self.planear(Path(repo))
        return replace(self, planear=lambda _repo: plan)

    def como_instalar(self) -> str:
        return self.instalar or (f"pip install {self.modulo.replace('_', '-')}" if self.modulo else "")

    def _entendida(self, codigo, salida, hallazgos) -> str:
        """"" si el resultado vale; si no, por qué no se puede dar por bueno."""
        if codigo not in self.codigos:
            return f"terminó con código {codigo}"
        if hallazgos:
            return ""
        if codigo in self.con_hallazgos:
            return f"terminó con código {codigo} y no pude leer ningún hallazgo (¿se cayó?)"
        if self.informe_vacio is None or not self.informe_vacio(salida):
            return "su salida no es un informe completo"
        return ""

    def instalada(self, repo=None) -> bool:
        if self.solo_linux and not sys.platform.startswith("linux"):
            return False
        # Con repo, la misma búsqueda con la que se lanzará: uno de dentro del repo no cuenta.
        evitar = programas.raiz_del_proyecto(repo) if repo else None
        if self.ejecutable and programas.buscar(self.ejecutable, evitar=evitar):
            return True
        return bool(self.modulo and _modulo(self.modulo))

    def aplica(self, repo: Path) -> bool:
        return self.requiere is None or any(Path(repo).glob(self.requiere))

    def entra_en_la_corrida(self, repo: Path) -> bool:
        """Lo que cubre el "sí" de una corrida: lo que de verdad se va a ejecutar y no consulta internet."""
        if self.pendiente or self.red or not self.instalada(repo) or not self.aplica(repo):
            return False
        return self.planear is None or isinstance(self.planear(Path(repo)), Plan)

    def correr(self, repo: Path, engine, ask=None, timeout=TIMEOUT, alcances=None):
        """Lo de _correr, sin hallazgos repetidos."""
        hallazgos, nota = self._correr(repo, engine, ask, timeout, alcances)
        return sin_repetidos(hallazgos), nota

    def _correr(self, repo: Path, engine, ask, timeout, alcances):
        """(hallazgos, nota). nota: "" si corrió y su resultado vale; "desconocido: …" si corrió pero no se
        puede dar por bueno (con lo que se haya podido leer); si no, por qué no corrió. alcances: si se pasa,
        recibe {nombre: qué se revisó}."""
        if self.pendiente:
            return [], self.pendiente

        plan = self.planear(Path(repo)) if self.planear else Plan(self.comando, self.alcance)

        if isinstance(plan, str):
            return [], plan
        if not self.instalada(repo):
            como = self.como_instalar()
            return [], "no instalada" + (f" (para usarla: {como})" if como else "")
        if not self.aplica(repo):
            return [], f"no aplica (no hay {self.requiere})"
        if self.red and getattr(engine, "mode", "normal") == "local":
            return [], "consulta internet: no corre en modo local"

        try:
            for destino, texto in plan.archivos:      # se reescriben siempre: lo que hubiera ahí no cuenta
                Path(destino).parent.mkdir(parents=True, exist_ok=True)
                Path(destino).write_text(texto, encoding="utf-8")
        except OSError as error:
            return [], f"no pude preparar su configuración ({type(error).__name__})"

        if plan.lineas is None:
            hallazgos, nota = self._lanzar(plan, plan.comando, repo, engine, ask, timeout, alcances)
        else:
            hallazgos, nota, tandas = [], "", _tandas(plan.lineas)
            for numero, tanda in enumerate(tandas, 1):      # cada una se pregunta con la orden que se lanza
                with tempfile.TemporaryDirectory(prefix="asia_lab_") as temporal:
                    archivo = Path(temporal) / "requisitos.txt"
                    archivo.write_text("\n".join(tanda) + "\n", encoding="utf-8")
                    comando = plan.comando.format(ruta=shlex.quote(archivo.as_posix()))
                    suyos, nota = self._lanzar(plan, comando, repo, engine, ask, timeout, alcances)
                hallazgos += suyos
                if nota:
                    if numero > 1 and not nota.startswith(DESCONOCIDO):     # media auditoría no es "no evaluado"
                        nota = f"{DESCONOCIDO}: la tanda {numero} de {len(tandas)} no corrió ({nota})"
                    break

        if nota:
            return hallazgos, nota
        if plan.parcial and not hallazgos:
            return [], f"sin vulnerabilidades conocidas en lo revisado, pero {plan.parcial}: no cuenta como limpio"
        return hallazgos, ""

    def _lanzar(self, plan, comando, repo, engine, ask, timeout, alcances):
        from tools.run_command import ejecutar

        extra = {"entorno": dict(self.entorno)} if self.entorno else {}

        if self.red:
            revisa = f" Revisa {plan.alcance}." if plan.alcance else ""
            # La orden entera, la que se lanza ("python" es el intérprete de Asia): la pregunta solo enseña el
            # principio.
            lanza = f" Lanza: {comando} (python = {sys.executable})."
            extra.update(nivel=RED, detalle=f"{self.nombre}: {self.aviso or 'consulta internet'}.{revisa}{lanza}")

        # Antes y después: lo que estuvo mientras corría cuenta aunque ya no esté.
        callado = self.callado(Path(repo)) if self.callado else ""
        resultado = ejecutar(comando, engine, repo, ask=ask, timeout=timeout, origen="laboratorio",
                             max_chars=MAX_SALIDA, **extra)
        if not resultado.permitido:
            return [], f"sin permiso: {resultado.motivo}"
        if alcances is not None and plan.alcance:
            alcances[self.nombre] = plan.alcance
        if resultado.codigo is None:
            return [], f"{DESCONOCIDO}: {resultado.motivo or 'se pasó del límite de tiempo'}"
        try:
            salida = resultado.salida
            if resultado.recortada and resultado.ruta_completa:   # un informe a medias no se lee como entero
                salida = Path(resultado.ruta_completa).read_text(encoding="utf-8")
            hallazgos = self.normalizar(salida, Path(repo))
            motivo = self._entendida(resultado.codigo, salida, hallazgos)
            if not motivo and self.callado:
                motivo = callado or self.callado(Path(repo))
        except Exception as error:                    # un formato inesperado no tumba el reporte
            return [], f"{DESCONOCIDO}: no pude leer su salida ({type(error).__name__})"
        if motivo:
            return hallazgos, f"{DESCONOCIDO}: {motivo}"
        return hallazgos, ""


def estado_de(hallazgos, nota: str) -> str:
    if nota.startswith(DESCONOCIDO):
        return DESCONOCIDO
    if nota:
        return NO_EVALUADO
    return EXPUESTO if hallazgos else LIMPIO


# ------------------------------------------------------------ informes completos sin hallazgos

def _lista_vacia(salida) -> bool:
    return _json(salida) == [] and salida.rstrip().endswith("]")


def _sin_resultados(vacio):
    """El informe es un objeto con "results" vacío (bandit: lista; detect-secrets: objeto)."""
    def comprobar(salida) -> bool:
        data = _json(salida)
        return isinstance(data, dict) and data.get("results") == vacio and not data.get("errors")

    return comprobar


def _pip_audit_completo(salida) -> bool:
    data = _json(salida)
    deps = data.get("dependencies") if isinstance(data, dict) else data
    return isinstance(deps, list) and bool(deps) and all(
        isinstance(d, dict) and "name" in d and "skip_reason" not in d for d in deps)


def _sin_texto(salida) -> bool:
    return not salida.strip()


def _pytest_en_verde(salida) -> bool:
    lineas = [linea for linea in salida.splitlines() if linea.strip()]
    return bool(lineas) and bool(re.search(r"\b\d+ passed\b", lineas[-1]))


# ------------------------------------------------------------ normalizadores

def _ruff(salida, repo):
    return [hallazgo("ruff", ALTA if str(i.get("code", "")).startswith(("F", "E9")) else BAJA, i.get("filename"),
                     (i.get("location") or {}).get("row"), i.get("code"), i.get("message"))
            for i in _json(salida) or []]


def _bandit(salida, repo):
    niveles = {"HIGH": ALTA, "MEDIUM": MEDIA, "LOW": BAJA}
    return [hallazgo("bandit", niveles.get(i.get("issue_severity"), MEDIA),
                     re.sub(r"^(?:\./)+", "./", str(i.get("filename") or "").replace("\\", "/")),
                     i.get("line_number"), i.get("test_id"), i.get("issue_text"))
            for i in (_json(salida) or {}).get("results", [])]


def _pip_audit(salida, repo):
    data = _json(salida) or {}
    deps = data.get("dependencies", data) if isinstance(data, dict) else data
    return [hallazgo("pip-audit", ALTA, "requirements", 0, v.get("id"),
                     f"{d.get('name')} {d.get('version')}: {v.get('id')} (arreglado en {', '.join(v.get('fix_versions') or []) or '?'})")
            for d in deps or [] if isinstance(d, dict) for v in d.get("vulns", [])]


MYPY = re.compile(r"^(?P<archivo>[^:\n]+):(?P<linea>\d+)(?::\d+)?: (?P<nivel>error|warning|note): (?P<msg>.*?)(?:  \[(?P<codigo>[\w-]+)\])?$")


def _mypy(salida, repo):
    return [hallazgo("mypy", MEDIA if m["nivel"] == "error" else BAJA, m["archivo"], m["linea"], m["codigo"], m["msg"])
            for m in (MYPY.match(line.strip()) for line in salida.splitlines()) if m and m["nivel"] != "note"]


def _gitleaks(salida, repo):
    # Nunca el valor: ni "Secret" ni "Match". Solo la regla, el archivo y la línea.
    return [hallazgo("gitleaks", ALTA, i.get("File"), i.get("StartLine"), i.get("RuleID"),
                     f"posible secreto ({i.get('RuleID') or 'regla desconocida'})")
            for i in _json(salida) or []]


def _detect_secrets(salida, repo):
    resultados = (_json(salida) or {}).get("results", {})
    return [hallazgo("detect-secrets", ALTA, archivo, i.get("line_number"), i.get("type"),
                     f"posible secreto ({i.get('type') or 'tipo desconocido'})")
            for archivo, items in resultados.items() for i in items]


def _hadolint(salida, repo):
    niveles = {"error": ALTA, "warning": MEDIA}
    return [hallazgo("hadolint", niveles.get(i.get("level"), BAJA), i.get("file"), i.get("line"), i.get("code"),
                     i.get("message"))
            for i in _json(salida) or []]


YAMLLINT = re.compile(r"^(?P<archivo>.+?):(?P<linea>\d+):\d+: \[(?P<nivel>\w+)\] (?P<msg>.*?)(?: \((?P<codigo>[\w-]+)\))?$")


def _yamllint(salida, repo):
    return [hallazgo("yamllint", MEDIA if m["nivel"] == "error" else BAJA, m["archivo"], m["linea"], m["codigo"], m["msg"])
            for m in (YAMLLINT.match(line.strip()) for line in salida.splitlines()) if m]


PYTEST_FALLO = re.compile(r"^FAILED (?P<archivo>[^:\s]+)::(?P<prueba>\S+)(?: - (?P<msg>.*))?$")


def _hypothesis(salida, repo):
    return [hallazgo("hypothesis", ALTA, m["archivo"], 0, m["prueba"], m["msg"] or "una propiedad no se cumple")
            for m in (PYTEST_FALLO.match(line.strip()) for line in salida.splitlines()) if m]


def _nada(salida, repo):
    return []


ADAPTADORES = [
    Adaptador("ruff", "ruff check --output-format json --extend-exclude .claude/worktrees .", _ruff,
              ejecutable="ruff", modulo="ruff", informe_vacio=_lista_vacia, alcance=ALCANCE_RUFF),
    Adaptador("bandit", f"{ORDEN_BANDIT} .", _bandit, ejecutable="bandit", modulo="bandit",
              informe_vacio=_sin_resultados([]), alcance=SIN_DEPENDENCIAS, planear=planear_bandit),
    # Nunca sin -r: auditaría el entorno donde está instalado pip-audit (el de Asia). Nunca --path (ver arriba).
    # Instalada = importable desde el intérprete de Asia, el mismo que la lanza (ORDEN_PIP_AUDIT).
    # PYTHONSAFEPATH: pip-audit lanza "python -m pip" (sin -I) desde la carpeta del repo, y sin esto una carpeta
    # "pip/" suya se ejecutaba (comprobado con pip-audit 2.10.1).
    Adaptador("pip-audit", "python -I -m pip_audit", _pip_audit, modulo="pip_audit", red=True,
              entorno=(("PYTHONSAFEPATH", "1"),),
              informe_vacio=_pip_audit_completo, planear=planear_pip_audit,
              aviso="consulta internet (PyPI y su base de vulnerabilidades); no instala nada"),
    # Con --config, además, el repo auditado no decide con su .gitleaks.toml qué se le perdona.
    # Sin sus avisos: van mezclados con el informe, y con sus códigos de color delante no se encontraba el JSON.
    Adaptador("gitleaks", _orden_gitleaks(GITLEAKS_CONFIG), _gitleaks, ejecutable="gitleaks",
              informe_vacio=_lista_vacia, callado=gitleaksignore, planear=planear_gitleaks,
              alcance=f"{SIN_DEPENDENCIAS} Tampoco los archivos de más de {MAX_MB} MB.",
              instalar="descarga el binario de https://github.com/gitleaks/gitleaks/releases y ponlo en el PATH"),
    Adaptador("detect-secrets", f"detect-secrets scan --all-files {SIN_PERMITIDOS_DETECT_SECRETS}", _detect_secrets,
              ejecutable="detect-secrets", modulo="detect_secrets", codigos=(0,), con_hallazgos=(),
              informe_vacio=_sin_resultados({}), planear=planear_detect_secrets),
    Adaptador("atheris", "python -c pass", _nada, modulo="atheris", solo_linux=True,    # TODO: arnés de fuzzing
              pendiente="todavía no hay un arnés de fuzzing: no analiza nada"),
    Adaptador("hadolint", "hadolint -f json Dockerfile", _hadolint, ejecutable="hadolint", requiere="Dockerfile",
              informe_vacio=_lista_vacia,
              instalar="descarga el binario de https://github.com/hadolint/hadolint/releases y ponlo en el PATH"),
    Adaptador("yamllint", "yamllint -f parsable .", _yamllint, ejecutable="yamllint", modulo="yamllint",
              informe_vacio=_sin_texto, planear=planear_yamllint),
    # Al final: estas dos ejecutan código del repo (plugins de mypy, pruebas), que podría quitar de en medio un
    # secreto mientras las demás miran. Nada que audite corre después.
    # --explicit-package-bases: sin él, mypy para si un módulo se puede importar con dos nombres (pasa en Asia).
    Adaptador("mypy", "mypy . --no-error-summary --explicit-package-bases", _mypy, ejecutable="mypy", modulo="mypy",
              informe_vacio=_sin_texto, alcance=ALCANCE_MYPY),
    Adaptador("hypothesis", "python -m pytest -q -p no:cacheprovider test/test_propiedades.py", _hypothesis,
              modulo="hypothesis", requiere="test/test_propiedades.py", informe_vacio=_pytest_en_verde),
]


def disponibles() -> dict:
    """{herramienta: instalada}."""
    return {a.nombre: a.instalada() for a in ADAPTADORES}


# R3: la auditoría de lo que git sigue. Se importa al final porque su módulo usa lo de arriba.
from core.laboratorio.exposicion import ADAPTADOR as _EXPOSICION  # noqa: E402

ADAPTADORES.insert(0, _EXPOSICION)
