"""Adaptadores del laboratorio: una herramienta = detectar, comando, normalizar.

Cada adaptador devuelve una lista de `Hallazgo` con la misma forma, sea cual sea la herramienta.
Nada se instala: lo que no está, se anota como "no instalada" en el reporte.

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

from core.secrets_filter import redact

ALTA, MEDIA, BAJA = "alta", "media", "baja"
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

    def como_instalar(self) -> str:
        return self.instalar or (f"pip install {self.modulo.replace('_', '-')}" if self.modulo else "")

    def instalada(self) -> bool:
        if self.solo_linux and not sys.platform.startswith("linux"):
            return False
        if self.ejecutable and shutil.which(self.ejecutable):
            return True
        return bool(self.modulo and _modulo(self.modulo))

    def aplica(self, repo: Path) -> bool:
        return self.requiere is None or any(Path(repo).glob(self.requiere))

    def correr(self, repo: Path, engine, ask=None, timeout=TIMEOUT):
        """(hallazgos, nota). nota explica por qué no corrió, o "" si corrió."""
        from tools.run_command import ejecutar

        if not self.instalada():
            como = self.como_instalar()
            return [], "no instalada" + (f" (para usarla: {como})" if como else "")
        if not self.aplica(repo):
            return [], f"no aplica (no hay {self.requiere})"
        if self.red and getattr(engine, "mode", "normal") == "local":
            return [], "consulta internet: no corre en modo local"
        resultado = ejecutar(self.comando, engine, repo, ask=ask, timeout=timeout, origen="laboratorio",
                             max_chars=MAX_SALIDA)
        if not resultado.permitido:
            return [], f"sin permiso: {resultado.motivo}"
        if resultado.codigo is None:
            return [], "se pasó del límite de tiempo"
        try:
            return self.normalizar(resultado.salida, Path(repo)), ""
        except Exception as error:                    # un formato inesperado no tumba el reporte
            return [], f"no pude leer su salida ({type(error).__name__})"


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
    Adaptador("ruff", "ruff check --output-format json .", _ruff, ejecutable="ruff", modulo="ruff"),
    Adaptador("bandit", "bandit -r . -f json -q", _bandit, ejecutable="bandit", modulo="bandit"),
    Adaptador("pip-audit", "pip-audit -f json", _pip_audit, ejecutable="pip-audit", modulo="pip_audit", red=True),
    Adaptador("mypy", "mypy . --no-error-summary", _mypy, ejecutable="mypy", modulo="mypy"),
    Adaptador("gitleaks", "gitleaks detect --no-git --redact --no-banner --report-format json --report-path -",
              _gitleaks, ejecutable="gitleaks",
              instalar="descarga el binario de https://github.com/gitleaks/gitleaks/releases y ponlo en el PATH"),
    Adaptador("detect-secrets", "detect-secrets scan", _detect_secrets, ejecutable="detect-secrets",
              modulo="detect_secrets"),
    Adaptador("hypothesis", "python -m pytest -q -p no:cacheprovider test/test_propiedades.py", _hypothesis,
              modulo="hypothesis", requiere="test/test_propiedades.py"),
    Adaptador("atheris", "python -c pass", _nada, modulo="atheris", solo_linux=True),   # TODO: arnés de fuzzing
    Adaptador("hadolint", "hadolint -f json Dockerfile", _hadolint, ejecutable="hadolint", requiere="Dockerfile",
              instalar="descarga el binario de https://github.com/hadolint/hadolint/releases y ponlo en el PATH"),
    Adaptador("yamllint", "yamllint -f parsable .", _yamllint, ejecutable="yamllint", modulo="yamllint"),
]


def disponibles() -> dict:
    """{herramienta: instalada}."""
    return {a.nombre: a.instalada() for a in ADAPTADORES}
