"""B7, primer paso: una herramienta que se cae no puede salir "limpio". Con salidas grabadas; no se instala ni se
ejecuta nada."""
from datetime import datetime

import pytest

from core.laboratorio import adaptadores as A
from core.laboratorio import reporte as R
from core.permissions import PermissionEngine
from tools import run_command
from tools.run_command import ResultadoComando

POR_NOMBRE = {a.nombre: a for a in A.ADAPTADORES}
SI = lambda pregunta, detalle: ("sí", "texto")
CORREN = ["ruff", "bandit", "pip-audit", "mypy", "gitleaks", "detect-secrets", "hypothesis", "hadolint", "yamllint"]
TRAZA = 'Traceback (most recent call last):\n  File "x.py", line 1, in <module>\nOSError: [Errno 2] no such file: {}\n'
CAIDAS = [(2, ""), (1, ""), (0, TRAZA), (1, TRAZA), (3, "[]"), (1, "[]"), (0, "[1, 2"), (127, "")]
LIMPIAS = {
    "ruff": "[]\n", "gitleaks": "[]\n", "hadolint": "[]\n",
    "bandit": '[main]\tINFO\tprofile\n{"errors": [], "results": []}',
    "detect-secrets": '{"version": "1.5.0", "results": {}}',
    "pip-audit": '{"dependencies": [{"name": "requests", "version": "2.32.0", "vulns": []}], "fixes": []}',
    "mypy": "", "yamllint": "", "hypothesis": "...\n3 passed in 0.10s\n",
}


def venv_confirmado(carpeta, monkeypatch):
    """pip-audit sobre un .venv falso, con su modo dado por confirmado SOLO en esta prueba (R4)."""
    info = carpeta / ".venv" / "Lib" / "site-packages" / "requests-2.32.0.dist-info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "METADATA").write_text("Name: requests\nVersion: 2.32.0\n", encoding="utf-8")
    (carpeta / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    monkeypatch.setattr(A, "MODOS_PIP_AUDIT", frozenset({"venv"}))


@pytest.fixture
def corre(tmp_path, monkeypatch):
    """correr(nombre, codigo, salida, **extra) -> (hallazgos, nota, estado) sin ejecutar nada."""
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "test_propiedades.py").write_text("", encoding="utf-8")
    (tmp_path / "Dockerfile").write_text("FROM x\n", encoding="utf-8")
    venv_confirmado(tmp_path, monkeypatch)
    monkeypatch.setattr(A.Adaptador, "instalada", lambda self, repo=None: True)

    def correr(nombre, codigo, salida, **extra):
        resultado = ResultadoComando(True, codigo, salida, **extra)
        monkeypatch.setattr(run_command, "ejecutar", lambda *a, **k: resultado)
        hallazgos, nota = POR_NOMBRE[nombre].correr(tmp_path, PermissionEngine(folders=[tmp_path]), SI)
        return hallazgos, nota, A.estado_de(hallazgos, nota)

    return correr


@pytest.mark.parametrize("nombre", CORREN)
@pytest.mark.parametrize("codigo, salida", CAIDAS)
def test_una_herramienta_caida_es_desconocida_nunca_limpia(corre, nombre, codigo, salida):
    _, nota, estado = corre(nombre, codigo, salida)

    assert estado == A.DESCONOCIDO and nota.startswith("desconocido: "), (nombre, codigo, salida, nota)


@pytest.mark.parametrize("nombre", CORREN)
def test_un_informe_completo_y_sin_hallazgos_es_limpio(corre, nombre):
    hallazgos, nota, estado = corre(nombre, 0, LIMPIAS[nombre])

    assert (hallazgos, nota, estado) == ([], "", A.LIMPIO)


@pytest.mark.parametrize("nombre", ["ruff", "bandit", "detect-secrets", "gitleaks", "pip-audit", "hadolint",
                                    "hypothesis"])
def test_con_codigo_0_y_sin_salida_no_es_limpio_si_debia_dar_un_informe(corre, nombre):
    assert corre(nombre, 0, "")[2] == A.DESCONOCIDO


def test_bandit_con_archivos_que_no_pudo_leer_no_es_limpio(corre):
    salida = '{"errors": [{"filename": "a.py", "reason": "syntax error"}], "results": []}'

    assert corre("bandit", 0, salida)[2] == A.DESCONOCIDO


def test_pip_audit_sin_dependencias_no_es_limpio(corre):
    assert corre("pip-audit", 0, '{"dependencies": [], "fixes": []}')[2] == A.DESCONOCIDO


def test_con_hallazgos_es_expuesto_y_con_codigo_raro_sigue_desconocido(corre):
    salida = "a.py:3: error: Algo  [misc]\n"

    assert corre("mypy", 1, salida)[2] == A.EXPUESTO
    hallazgos, _, estado = corre("mypy", 2, salida)
    assert estado == A.DESCONOCIDO and len(hallazgos) == 1            # lo leído se muestra igual


def test_tiempo_agotado_es_desconocido(corre):
    assert corre("ruff", None, "", motivo="se detuvo al pasar el límite de 300 s")[2] == A.DESCONOCIDO


def test_una_salida_recortada_se_lee_entera_del_archivo(corre, tmp_path):
    completa = tmp_path / "completa.txt"
    completa.write_text("[]\n", encoding="utf-8")

    assert corre("ruff", 0, "[", recortada=True, ruta_completa=str(completa))[2] == A.LIMPIO


def test_atheris_no_analiza_nada_asi_que_nunca_es_limpio(corre):
    hallazgos, nota, estado = corre("atheris", 0, "")

    assert estado == A.NO_EVALUADO and "arnés" in nota and hallazgos == []


def test_el_reporte_y_el_resumen_separan_lo_desconocido(tmp_path):
    informe = R.Informe(tmp_path, notas={"ruff": "", "bandit": "desconocido: terminó con código 2",
                                         "mypy": "no instalada"})
    informe.ruta = tmp_path / "r.md"

    texto = R.texto_reporte(informe, datetime(2026, 11, 29))

    assert "- ruff: limpio (0 hallazgos)" in texto
    assert "- bandit: desconocido — terminó con código 2" in texto
    assert "- mypy: no evaluado — no instalada" in texto and "sin saber: bandit" in texto
    resumen = informe.resumen()
    assert "con ruff." in resumen and "desconocido" in resumen and "bandit" in resumen and "Sin evaluar: 1" in resumen


def test_si_todo_se_cae_el_resumen_no_nombra_ninguna_como_corrida(tmp_path):
    informe = R.Informe(tmp_path, notas={n: "desconocido: x" for n in CORREN})

    assert "con ninguna herramienta." in informe.resumen()
