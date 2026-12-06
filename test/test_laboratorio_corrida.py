"""B7: un "sí" por corrida del laboratorio que cubre solo sus comandos; sin él no corre nada (tampoco pytest ni
mypy). Con run_command real hasta justo antes de lanzar: no se ejecuta ningún analizador."""
import json
import sys

import pytest

from core.laboratorio import adaptadores as A
from core.laboratorio import reporte as R
from core.permissions import PermissionEngine, Request, audit
from tools import run_command
from tools.run_command import ResultadoComando

POR_NOMBRE = {a.nombre: a for a in A.ADAPTADORES}
NOMBRES = ["ruff", "bandit", "mypy", "yamllint", "hypothesis"]


@pytest.fixture
def repo(tmp_path):
    carpeta = tmp_path / "repo"
    (carpeta / "test").mkdir(parents=True)
    (carpeta / "test" / "test_propiedades.py").write_text("def test_x():\n    pass\n", encoding="utf-8")
    return carpeta


def ya_encontrados(monkeypatch):
    """Como si las herramientas estuvieran instaladas: no lo están (el buscador se prueba en test_programas)."""
    monkeypatch.setattr(run_command, "_argumentos",
                        lambda tokens, cwd: [sys.executable if tokens[0] == "python" else tokens[0], *tokens[1:]])


@pytest.fixture
def lanzados(monkeypatch):
    """Los comandos que llegaron a lanzarse (después del permiso del motor)."""
    hechos = []

    def correr(args, cwd, timeout, max_chars, carpeta, entorno=None):
        hechos.append(args)
        return ResultadoComando(True, 0, "[]\n")

    monkeypatch.setattr(run_command, "_correr", correr)
    ya_encontrados(monkeypatch)
    monkeypatch.setattr(run_command, "limpiar", lambda *a, **k: 0)
    return hechos


def adaptadores(*nombres):
    return [A.Adaptador(**{**POR_NOMBRE[n].__dict__, "ejecutable": sys.executable, "modulo": None, "requiere": None})
            for n in nombres]


def motor(repo, tmp_path, **kw):
    return PermissionEngine(folders=[repo], project_root=tmp_path / "asia", **kw)


def analizar(repo, engine, ask, lista, tmp_path):
    return R.analizar(repo, engine, ask, {"laboratorio_repos": [str(repo)]}, adaptadores=lista,
                      carpeta=tmp_path / "docs")


def preguntador(respuestas=()):
    preguntas, pendientes = [], list(respuestas)

    def ask(pregunta, detalle=""):
        preguntas.append((pregunta, detalle))
        return (pendientes.pop(0) if pendientes else "sí"), "texto"

    return preguntas, ask


def de_la_corrida(preguntas):
    return [p for p in preguntas if "analizadores en repo" in p[0]]


def test_una_sola_pregunta_cubre_todos_los_comandos(repo, tmp_path, lanzados):
    preguntas, ask = preguntador()
    engine = motor(repo, tmp_path)

    analizar(repo, engine, ask, adaptadores(*NOMBRES), tmp_path)

    assert len(de_la_corrida(preguntas)) == 1 and len(lanzados) == len(NOMBRES)
    assert [p for p, _ in preguntas if p not in [q for q, _ in de_la_corrida(preguntas)]
            and "r.md" not in p and "repo-" not in p] == []
    detalle = de_la_corrida(preguntas)[0][1]
    assert all(POR_NOMBRE[n].comando_para(repo) in detalle for n in NOMBRES) and "código del repo" in detalle
    assert engine.rules == []                                   # el "sí" no se queda para después


@pytest.mark.parametrize("respuesta", ["no", "qué hora es", "sí siempre no sé"])
def test_sin_el_si_no_corre_nada_tampoco_pytest_ni_mypy(repo, tmp_path, lanzados, respuesta):
    preguntas, ask = preguntador([respuesta])

    informe = analizar(repo, motor(repo, tmp_path), ask, adaptadores("ruff", "mypy", "hypothesis"), tmp_path)

    assert lanzados == [] and len(preguntas) == 1 and "No corrí nada" in informe.resumen()
    assert not (tmp_path / "docs").exists()


def test_sin_nadie_presente_no_corre_nada(repo, tmp_path, lanzados):
    informe = analizar(repo, motor(repo, tmp_path, attended=False), None, adaptadores("ruff", "hypothesis"), tmp_path)

    assert lanzados == [] and "No corrí nada" in informe.resumen()


def test_el_si_en_esta_sesion_no_cubre_la_corrida_siguiente(repo, tmp_path, lanzados):
    preguntas, ask = preguntador(["sí en esta sesión"])
    engine = motor(repo, tmp_path)

    analizar(repo, engine, ask, adaptadores("ruff"), tmp_path)
    analizar(repo, engine, ask, adaptadores("ruff"), tmp_path)

    assert len(de_la_corrida(preguntas)) == 2


def test_pip_audit_se_pregunta_aparte_y_un_no_solo_lo_salta(repo, tmp_path, lanzados, monkeypatch):
    info = repo / ".venv" / "Lib" / "site-packages" / "requests-2.32.0.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text("Name: requests\nVersion: 2.32.0\n", encoding="utf-8")
    (repo / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    monkeypatch.setattr(A, "MODOS_PIP_AUDIT", frozenset({"venv"}))
    preguntas = []

    def ask(pregunta, detalle=""):
        preguntas.append((pregunta, detalle))
        return ("no" if detalle.startswith("pip-audit") else "sí"), "texto"

    informe = analizar(repo, motor(repo, tmp_path), ask, adaptadores("ruff", "pip-audit"), tmp_path)

    assert "pip-audit" not in de_la_corrida(preguntas)[0][1].split("Ojo:")[0]
    assert any(d.startswith("pip-audit") for _, d in preguntas)
    assert len(lanzados) == 1 and informe.estado("pip-audit") == A.NO_EVALUADO


def test_el_si_no_abre_otros_comandos(repo, tmp_path, lanzados):
    class Curioso(A.Adaptador):
        def correr(self, ruta, engine, ask=None, timeout=A.TIMEOUT, alcances=None):
            self.otro = engine.check(Request("comando", "ejecutar", "ruff check --fix .", origen="laboratorio"))
            engine.expire_pending()
            return super().correr(ruta, engine, ask, timeout, alcances)

    curioso = Curioso(**adaptadores("ruff")[0].__dict__)

    analizar(repo, motor(repo, tmp_path), preguntador()[1], [curioso], tmp_path)

    assert curioso.otro.efecto == "preguntar"


def test_una_regla_prohibido_tuya_gana_al_si_de_la_corrida(repo, tmp_path, lanzados):
    reglas = tmp_path / "permisos.json"
    reglas.write_text(json.dumps({"reglas": [{"id": "sin-bandit", "efecto": "prohibido", "herramienta": "comando",
                                              "accion": "ejecutar", "objetivo": "bandit *"}]}), encoding="utf-8")

    informe = analizar(repo, motor(repo, tmp_path, config_path=reglas), preguntador()[1],
                       adaptadores("ruff", "bandit"), tmp_path)

    assert len(lanzados) == 1 and informe.estado("bandit") == A.NO_EVALUADO
    assert any(e["regla"] == "sin-bandit" for e in audit.recent_entries(limit=0))


def test_las_reglas_se_quitan_aunque_un_adaptador_reviente(repo, tmp_path, lanzados):
    class Roto(A.Adaptador):
        def correr(self, *args, **kwargs):
            raise RuntimeError("roto")

    engine = motor(repo, tmp_path)

    with pytest.raises(RuntimeError):
        analizar(repo, engine, preguntador()[1], [Roto(**adaptadores("ruff")[0].__dict__)], tmp_path)

    assert engine.rules == []
