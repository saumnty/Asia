"""Adaptadores del laboratorio: una herramienta = detectar, comando, normalizar.

Cada adaptador devuelve una lista de `Hallazgo` con la misma forma, sea cual sea la herramienta.
Nada se instala: lo que no está, se anota como "no instalada" en el reporte.

Estados de cada herramienta (idea de los parches de rea, docs/parches/rea/): "limpio" solo si corrió, terminó con
un código suyo y su salida es un informe completo sin hallazgos. Si se cayó, se cortó o no se entiende, es
"desconocido", nunca limpio; si no corrió, "no evaluado".

TODO(opus): [sin probar] validar el formato real de salida de cada herramienta con una muestra
grabada (test/fixtures) y pruebas pytest de cada `normalizar`; pip-audit consulta PyPI (es nivel
red: hoy se salta en modo local y pregunta en los demás por no estar en la lista de comandos
libres); atheris solo se detecta (Linux), falta el arnés de fuzzing; hypothesis corre
test/test_propiedades.py.
"""
import importlib.util
import json
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from core.permissions.rules import RED
from core.secrets_filter import redact

ALTA, MEDIA, BAJA = "alta", "media", "baja"
EXPUESTO, LIMPIO, DESCONOCIDO, NO_EVALUADO = "expuesto", "limpio", "desconocido", "no evaluado"
ORDEN = {ALTA: 0, MEDIA: 1, BAJA: 2}
MAX_SALIDA = 400_000
TIMEOUT = 300


@dataclass
class Hallazgo:
    herramienta: str
    severidad: str
    archivo: str
    linea: int
    codigo: str
    mensaje: str          # sin secretos: pasa por redact; de los detectores de secretos, solo el tipo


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

    def instalada(self) -> bool:
        if self.solo_linux and not sys.platform.startswith("linux"):
            return False
        if self.ejecutable and shutil.which(self.ejecutable):
            return True
        return bool(self.modulo and _modulo(self.modulo))

    def aplica(self, repo: Path) -> bool:
        return self.requiere is None or any(Path(repo).glob(self.requiere))

    def entra_en_la_corrida(self, repo: Path) -> bool:
        """Lo que cubre el "sí" de una corrida: lo que de verdad se va a ejecutar y no consulta internet."""
        return not self.pendiente and not self.red and self.instalada() and self.aplica(repo)

    def correr(self, repo: Path, engine, ask=None, timeout=TIMEOUT):
        """(hallazgos, nota). nota: "" si corrió y su resultado vale; "desconocido: …" si corrió pero no se
        puede dar por bueno (con lo que se haya podido leer); si no, por qué no corrió."""
        from tools.run_command import ejecutar

        if self.pendiente:
            return [], self.pendiente
        if not self.instalada():
            como = self.como_instalar()
            return [], "no instalada" + (f" (para usarla: {como})" if como else "")
        if not self.aplica(repo):
            return [], f"no aplica (no hay {self.requiere})"
        if self.red and getattr(engine, "mode", "normal") == "local":
            return [], "consulta internet: no corre en modo local"
        extra = {"nivel": RED, "detalle": f"{self.nombre}: {self.aviso or 'consulta internet'}"} if self.red else {}
        resultado = ejecutar(self.comando, engine, repo, ask=ask, timeout=timeout, origen="laboratorio",
                             max_chars=MAX_SALIDA, **extra)
        if not resultado.permitido:
            return [], f"sin permiso: {resultado.motivo}"
        if resultado.codigo is None:
            return [], f"{DESCONOCIDO}: {resultado.motivo or 'se pasó del límite de tiempo'}"
        try:
            salida = resultado.salida
            if resultado.recortada and resultado.ruta_completa:   # un informe a medias no se lee como entero
                salida = Path(resultado.ruta_completa).read_text(encoding="utf-8")
            hallazgos = self.normalizar(salida, Path(repo))
            motivo = self._entendida(resultado.codigo, salida, hallazgos)
        except Exception as error:                    # un formato inesperado no tumba el reporte
            return [], f"{DESCONOCIDO}: no pude leer su salida ({type(error).__name__})"
        return hallazgos, f"{DESCONOCIDO}: {motivo}" if motivo else ""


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
    return isinstance(deps, list) and bool(deps) and all(isinstance(d, dict) and "name" in d for d in deps)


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
    return [hallazgo("bandit", niveles.get(i.get("issue_severity"), MEDIA), i.get("filename"), i.get("line_number"),
                     i.get("test_id"), i.get("issue_text"))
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
    Adaptador("ruff", "ruff check --output-format json .", _ruff, ejecutable="ruff", modulo="ruff",
              informe_vacio=_lista_vacia),
    Adaptador("bandit", "bandit -r . -f json -q", _bandit, ejecutable="bandit", modulo="bandit",
              informe_vacio=_sin_resultados([])),
    # Con -r: sin él audita el entorno donde está instalado pip-audit (el de Asia), no las dependencias del repo.
    Adaptador("pip-audit", "pip-audit -f json -r requirements.txt", _pip_audit, ejecutable="pip-audit",
              modulo="pip_audit", red=True, requiere="requirements.txt", informe_vacio=_pip_audit_completo,
              aviso="consulta internet (PyPI y su base de vulnerabilidades) y, para resolver requirements.txt, puede "
                    "descargar paquetes y ejecutar su código de instalación"),
    Adaptador("mypy", "mypy . --no-error-summary", _mypy, ejecutable="mypy", modulo="mypy",
              informe_vacio=_sin_texto),
    Adaptador("gitleaks", "gitleaks detect --no-git --redact --no-banner --report-format json --report-path -",
              _gitleaks, ejecutable="gitleaks", informe_vacio=_lista_vacia,
              instalar="descarga el binario de https://github.com/gitleaks/gitleaks/releases y ponlo en el PATH"),
    Adaptador("detect-secrets", "detect-secrets scan --all-files --exclude-files .venv", _detect_secrets,
              ejecutable="detect-secrets",
              modulo="detect_secrets", codigos=(0,), con_hallazgos=(), informe_vacio=_sin_resultados({})),
    Adaptador("hypothesis", "python -m pytest -q -p no:cacheprovider test/test_propiedades.py", _hypothesis,
              modulo="hypothesis", requiere="test/test_propiedades.py", informe_vacio=_pytest_en_verde),
    Adaptador("atheris", "python -c pass", _nada, modulo="atheris", solo_linux=True,    # TODO: arnés de fuzzing
              pendiente="todavía no hay un arnés de fuzzing: no analiza nada"),
    Adaptador("hadolint", "hadolint -f json Dockerfile", _hadolint, ejecutable="hadolint", requiere="Dockerfile",
              informe_vacio=_lista_vacia,
              instalar="descarga el binario de https://github.com/hadolint/hadolint/releases y ponlo en el PATH"),
    Adaptador("yamllint", "yamllint -f parsable .", _yamllint, ejecutable="yamllint", modulo="yamllint",
              informe_vacio=_sin_texto),
]


def disponibles() -> dict:
    """{herramienta: instalada}."""
    return {a.nombre: a.instalada() for a in ADAPTADORES}
