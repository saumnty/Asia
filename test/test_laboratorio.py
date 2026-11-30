"""Pruebas de core/laboratorio con salidas grabadas de cada herramienta; sin instalar ni ejecutar nada real."""
import json
import sys
from datetime import datetime

import pytest

from core import paths
from core.comandos2 import Comandos2
from core.laboratorio import adaptadores as A
from core.laboratorio import reporte as R
from core.permissions import PermissionEngine
from core.permissions.undo import UndoJournal
from tools import run_command
from tools.run_command import ResultadoComando

POR_NOMBRE = {a.nombre: a for a in A.ADAPTADORES}
SI = lambda pregunta, detalle: ("sí", "texto")

# Un secreto falso con forma de clave de AWS: no debe salir jamás en un reporte.
SECRETO = "AKIAIOSFODNN7EXAMPLE"

RUFF = json.dumps([
    {"code": "F401", "message": "`os` imported but unused", "filename": "C:\\r\\a.py", "location": {"row": 1, "column": 8}},
    {"code": "E501", "message": "Line too long", "filename": "C:\\r\\b.py", "location": {"row": 7, "column": 90}}])
BANDIT = ("[main]\tINFO\tprofile include tests: None\n" + json.dumps({
    "errors": [], "generated_at": "2026-01-01T00:00:00Z",
    "results": [{"filename": "./x.py", "issue_severity": "HIGH", "issue_text": "Use of exec detected.",
                 "line_number": 4, "test_id": "B102"},
                {"filename": "./y.py", "issue_severity": "LOW", "issue_text": "assert used", "line_number": 9,
                 "test_id": "B101"}]}))
PIP_AUDIT = json.dumps({"dependencies": [
    {"name": "requests", "version": "2.0.0", "vulns": [{"id": "PYSEC-2023-74", "fix_versions": ["2.31.0"]}]},
    {"name": "limpio", "version": "1.0", "vulns": []}], "fixes": []})
MYPY = ("a.py:3: error: Incompatible types in assignment (expression has type \"str\", variable has type \"int\")  [assignment]\n"
        "a.py:3: note: Esto es una nota\n"
        "b.py:10:5: warning: Algo dudoso  [misc]\n"
        "Success: no issues\n")
GITLEAKS = json.dumps([{"RuleID": "aws-access-token", "File": "config.py", "StartLine": 12,
                        "Secret": SECRETO, "Match": f"clave = '{SECRETO}'", "Description": "AWS"}])
DETECT_SECRETS = json.dumps({"version": "1.5.0", "plugins_used": [{"name": "AWSKeyDetector"}], "filters_used": [],
                             "results": {"config.py": [{"type": "AWS Access Key", "filename": "config.py",
                                                        "hashed_secret": "abc123", "line_number": 12}]}})
YAMLLINT = ("./ci.yml:3:1: [error] syntax error: expected <block end> (syntax)\n"
            "./ci.yml:8:81: [warning] line too long (82 > 80 characters) (line-length)\n")
HADOLINT = json.dumps([{"code": "DL3006", "column": 1, "file": "Dockerfile", "level": "warning", "line": 1,
                        "message": "Always tag the version of an image explicitly"},
                       {"code": "DL3059", "file": "Dockerfile", "level": "info", "line": 4, "message": "Multiple RUN"}])


# ----------------------------------------------------------------- normalizadores

def test_ruff():
    hs = POR_NOMBRE["ruff"].normalizar(RUFF, None)
    assert [(h.codigo, h.severidad, h.linea) for h in hs] == [("F401", "alta", 1), ("E501", "baja", 7)]
    assert hs[0].archivo == "C:/r/a.py"


def test_bandit_con_aviso_antes_del_json():
    hs = POR_NOMBRE["bandit"].normalizar(BANDIT, None)
    assert [(h.codigo, h.severidad, h.linea) for h in hs] == [("B102", "alta", 4), ("B101", "baja", 9)]


def test_pip_audit():
    hs = POR_NOMBRE["pip-audit"].normalizar(PIP_AUDIT, None)
    assert len(hs) == 1 and hs[0].severidad == "alta" and hs[0].codigo == "PYSEC-2023-74"
    assert "requests 2.0.0" in hs[0].mensaje and "2.31.0" in hs[0].mensaje


def test_mypy_ignora_notas_y_lineas_sueltas():
    hs = POR_NOMBRE["mypy"].normalizar(MYPY, None)
    assert [(h.archivo, h.linea, h.severidad, h.codigo) for h in hs] == [
        ("a.py", 3, "media", "assignment"), ("b.py", 10, "baja", "misc")]


def test_gitleaks_nunca_trae_el_valor():
    hs = POR_NOMBRE["gitleaks"].normalizar(GITLEAKS, None)
    assert len(hs) == 1 and hs[0].severidad == "alta" and (hs[0].archivo, hs[0].linea) == ("config.py", 12)
    assert SECRETO not in repr(hs) and "aws-access-token" in hs[0].mensaje


def test_detect_secrets_nunca_trae_el_valor_ni_el_hash():
    hs = POR_NOMBRE["detect-secrets"].normalizar(DETECT_SECRETS, None)
    assert [(h.archivo, h.linea, h.codigo) for h in hs] == [("config.py", 12, "AWS Access Key")]
    assert "abc123" not in repr(hs)


def test_yamllint():
    hs = POR_NOMBRE["yamllint"].normalizar(YAMLLINT, None)
    assert [(h.linea, h.severidad, h.codigo) for h in hs] == [(3, "media", "syntax"), (8, "baja", "line-length")]


def test_hadolint():
    hs = POR_NOMBRE["hadolint"].normalizar(HADOLINT, None)
    assert [(h.codigo, h.severidad) for h in hs] == [("DL3006", "media"), ("DL3059", "baja")]


def test_hypothesis_lee_los_fallos_de_pytest():
    hs = POR_NOMBRE["hypothesis"].normalizar(
        "FAILED test/test_propiedades.py::test_x - AssertionError: falsifying\n1 failed in 1s\n", None)
    assert [(h.archivo, h.codigo, h.severidad) for h in hs] == [("test/test_propiedades.py", "test_x", "alta")]


def test_salida_vacia_o_basura_no_rompe():
    for a in A.ADAPTADORES:
        assert a.normalizar("", None) == [] and a.normalizar("basura sin formato", None) == []


def test_un_secreto_en_un_mensaje_se_redacta():
    h = A.hallazgo("ruff", "alta", "a.py", 1, "X", f"clave {SECRETO} en el texto")
    assert SECRETO not in h.mensaje


def test_severidad_desconocida_es_media_y_linea_invalida_cero():
    h = A.hallazgo("x", "rara", "a\\b.py", "no", "C", "m")
    assert (h.severidad, h.linea, h.archivo) == ("media", 0, "a/b.py")


# ----------------------------------------------------------------- correr

@pytest.fixture
def repo(tmp_path):
    carpeta = tmp_path / "repo"
    carpeta.mkdir()
    return carpeta


def engine_de(repo, tmp_path, **kw):
    return PermissionEngine(folders=[repo, tmp_path / "docs"], config_path=tmp_path / "p.json",
                            audit_path=tmp_path / "p.jsonl", project_root=tmp_path / "raiz", **kw)


def falso(salida="", codigo=0, permitido=True, motivo="", llamadas=None):
    def ejecutar(comando, engine, cwd, ask=None, timeout=0, origen="", max_chars=0, carpeta=None):
        if llamadas is not None:
            llamadas.append((comando, origen))
        return ResultadoComando(permitido, codigo if permitido else None, salida, motivo=motivo)

    return ejecutar


def venv_confirmado(carpeta, monkeypatch):
    """pip-audit sobre un .venv falso, con su modo dado por confirmado SOLO en esta prueba (R4)."""
    info = carpeta / ".venv" / "Lib" / "site-packages" / "requests-2.32.0.dist-info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "METADATA").write_text("Name: requests\nVersion: 2.32.0\n", encoding="utf-8")
    (carpeta / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    monkeypatch.setattr(A, "MODOS_PIP_AUDIT", frozenset({"venv"}))


def adaptador(nombre="ruff", **kw):
    base = POR_NOMBRE[nombre]
    datos = {**base.__dict__, "ejecutable": sys.executable, "modulo": None, "requiere": None, **kw}
    return A.Adaptador(**datos)


def test_herramienta_ausente_se_salta_y_dice_como_instalarla(repo, tmp_path, monkeypatch):
    monkeypatch.setattr(A.programas, "buscar", lambda nombre, **kw: None)
    monkeypatch.setattr(A, "_modulo", lambda nombre: False)
    hs, nota = POR_NOMBRE["ruff"].correr(repo, engine_de(repo, tmp_path))
    assert hs == [] and nota.startswith("no instalada") and "pip install ruff" in nota
    gl = POR_NOMBRE["gitleaks"]
    assert "github.com/gitleaks" in gl.como_instalar()


def test_herramienta_ausente_no_ejecuta_nada(repo, tmp_path, monkeypatch):
    llamadas = []
    monkeypatch.setattr(run_command, "ejecutar", falso(llamadas=llamadas))
    adaptador(ejecutable="no-existe-xyz-123").correr(repo, engine_de(repo, tmp_path))
    assert llamadas == []


def test_correr_normaliza_y_marca_origen_laboratorio(repo, tmp_path, monkeypatch):
    llamadas = []
    monkeypatch.setattr(run_command, "ejecutar", falso(RUFF, llamadas=llamadas))
    hs, nota = adaptador().correr(repo, engine_de(repo, tmp_path))
    assert nota == "" and len(hs) == 2 and llamadas == [(POR_NOMBRE["ruff"].comando, "laboratorio")]


def test_no_aplica_sin_dockerfile(repo, tmp_path):
    hs, nota = adaptador("hadolint", requiere="Dockerfile").correr(repo, engine_de(repo, tmp_path))
    assert hs == [] and "no aplica" in nota
    (repo / "Dockerfile").write_text("FROM x\n", encoding="utf-8")
    assert adaptador("hadolint", requiere="Dockerfile").aplica(repo)


def test_pip_audit_no_corre_en_modo_local(repo, tmp_path, monkeypatch):
    venv_confirmado(repo, monkeypatch)
    llamadas = []
    monkeypatch.setattr(run_command, "ejecutar", falso(PIP_AUDIT, llamadas=llamadas))
    hs, nota = adaptador("pip-audit").correr(repo, engine_de(repo, tmp_path, mode="local"))
    assert hs == [] and "modo local" in nota and llamadas == []


def test_sin_permiso_tiempo_agotado_y_salida_rota(repo, tmp_path, monkeypatch):
    engine = engine_de(repo, tmp_path)
    monkeypatch.setattr(run_command, "ejecutar", falso(permitido=False, motivo="no permitido"))
    assert adaptador().correr(repo, engine) == ([], "sin permiso: no permitido")
    monkeypatch.setattr(run_command, "ejecutar", falso(codigo=None))
    assert adaptador().correr(repo, engine)[1] == "desconocido: se pasó del límite de tiempo"

    def roto(salida, repo):
        raise KeyError("x")

    monkeypatch.setattr(run_command, "ejecutar", falso("{}"))
    assert "no pude leer su salida" in adaptador(normalizar=roto).correr(repo, engine)[1]


def test_atheris_solo_linux(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    assert not POR_NOMBRE["atheris"].instalada()


# ----------------------------------------------------------------- reporte y repos

def test_repo_fuera_de_la_lista_se_niega(repo, tmp_path):
    otro = tmp_path / "otro"
    otro.mkdir()
    ajustes = {"laboratorio_repos": [str(repo)]}
    assert R.repo_permitido(repo, ajustes) == repo.resolve()
    assert R.repo_permitido(otro, ajustes) is None
    assert R.repo_permitido(repo / "sub", ajustes) is None            # ni subcarpetas
    assert R.repo_permitido(tmp_path, ajustes) is None                # ni el padre
    informe = R.analizar(otro, engine_de(repo, tmp_path), SI, ajustes, adaptadores=[], carpeta=tmp_path / "docs")
    assert informe.ruta is None and "no está en la lista" in informe.resumen()
    assert not (tmp_path / "docs").exists()


def test_reporte_priorizado_y_sin_valor_de_secretos(repo, tmp_path, monkeypatch):
    salidas = {"ruff": RUFF, "bandit": BANDIT, "pip-audit": PIP_AUDIT, "mypy": MYPY, "gitleaks": GITLEAKS,
               "detect-secrets": DETECT_SECRETS, "yamllint": YAMLLINT}
    actual = []

    def ejecutar(comando, engine, cwd, ask=None, **kw):
        return ResultadoComando(True, 0, salidas[actual[0]])

    monkeypatch.setattr(run_command, "ejecutar", ejecutar)

    class Orden(A.Adaptador):
        def correr(self, repo, engine, ask=None, timeout=A.TIMEOUT, alcances=None):
            actual[:] = [self.nombre]
            return super().correr(repo, engine, ask, timeout, alcances)

    venv_confirmado(repo, monkeypatch)
    (repo / "app.py").write_text("x = 1", encoding="utf-8")      # detect-secrets: algo que revisar

    adaptadores = [Orden(**adaptador(n).__dict__) for n in salidas] + [
        adaptador("hadolint", ejecutable="no-existe-xyz", requiere=None)]
    ahora = datetime(2026, 5, 4, 10, 30)
    informe = R.analizar(repo, engine_de(repo, tmp_path), SI, {"laboratorio_repos": [str(repo)]},
                         adaptadores=adaptadores, carpeta=tmp_path / "docs", ahora=ahora)
    assert informe.ruta == tmp_path / "docs" / "repo-2026-05-04.md" and informe.ruta.exists()
    texto = informe.ruta.read_text(encoding="utf-8")
    assert SECRETO not in texto and "abc123" not in texto
    assert "aws-access-token" in texto and "AWS Access Key" in texto

    alta = texto.split("## Prioridad alta")[1].split("## Prioridad media")[0]
    lineas = [l for l in alta.splitlines() if l.startswith("- [")]
    herramientas = [l[3:l.index("]")] for l in lineas]
    assert set(herramientas[:2]) == {"gitleaks", "detect-secrets"}          # secretos primero
    assert herramientas[2] == "pip-audit"                                   # luego CVE
    assert herramientas.index("pip-audit") < herramientas.index("bandit") < len(herramientas)
    assert "no instalada" in texto and "hadolint" in texto
    assert texto.index("Prioridad alta") < texto.index("Prioridad media") < texto.index("Prioridad baja")
    assert str(informe.ruta) in informe.resumen() and "ruff" in informe.resumen()


def test_reporte_redacta_un_secreto_que_llegue_en_un_mensaje(repo, tmp_path):
    informe = R.Informe(repo, [A.Hallazgo("ruff", "alta", "a.py", 1, "X", f"clave {SECRETO}")], {"ruff": ""})
    assert SECRETO not in R.texto_reporte(informe, datetime(2026, 1, 1))


def test_sin_permiso_para_escribir_no_hay_reporte(repo, tmp_path):
    engine = engine_de(repo, tmp_path, attended=False)
    informe = R.analizar(repo, engine, None, {"laboratorio_repos": [str(repo)]}, adaptadores=[],
                         carpeta=repo / "docs" / "laboratorio")
    assert informe.ruta is None and "sin permiso" in informe.motivo
    assert not (repo / "docs").exists()


# ----------------------------------------------------------------- /laboratorio

def comandos(repo, tmp_path, monkeypatch, **ajustes):
    monkeypatch.setattr(paths, "PROJECT_ROOT", repo)
    monkeypatch.setattr(R, "ADAPTADORES", [adaptador("ruff")])
    monkeypatch.setattr(run_command, "ejecutar", falso(RUFF))
    engine = engine_de(repo, tmp_path)
    return Comandos2(engine, journal=UndoJournal(folder=tmp_path / "undo", session=engine.session), ask=SI,
                     settings={"asia_2_0": True, "laboratorio_repos": [str(repo)], **ajustes})


def test_comando_laboratorio_analiza_el_repo_permitido(repo, tmp_path, monkeypatch):
    c = comandos(repo, tmp_path, monkeypatch)
    respuesta = c.handle("/laboratorio")
    assert "2 hallazgos" in respuesta and list((repo / "docs" / "laboratorio").glob("repo-*.md"))
    assert "2 hallazgos" in c.handle(f"/laboratorio {repo}")


def test_comando_laboratorio_niega_repos_fuera_de_la_lista(repo, tmp_path, monkeypatch):
    c = comandos(repo, tmp_path, monkeypatch)
    otro = tmp_path / "otro"
    otro.mkdir()
    respuesta = c.handle(f"/laboratorio {otro}")
    assert "no está en la lista" in respuesta and not (repo / "docs").exists()


def test_comando_laboratorio_apagado_sin_flag(repo, tmp_path, monkeypatch):
    c = comandos(repo, tmp_path, monkeypatch, asia_2_0=False)
    assert c.handle("/laboratorio") is None
