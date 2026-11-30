"""B7, revisión de permisos de Opus. No se ejecuta ningún analizador."""
import sys

import pytest

from core.laboratorio import adaptadores as A
from core.permissions import PermissionEngine, Request, Rule
from tools import run_command
from tools.run_command import ResultadoComando

POR_NOMBRE = {a.nombre: a for a in A.ADAPTADORES}


def test_pip_audit_nunca_resuelve_requirements_y_sin_nada_que_auditar_no_corre(tmp_path, monkeypatch):
    pip = POR_NOMBRE["pip-audit"]
    monkeypatch.setattr(A.Adaptador, "instalada", lambda self, repo=None: True)
    monkeypatch.setattr(run_command, "ejecutar", lambda *a, **k: pytest.fail("no debía correr"))

    hallazgos, nota = pip.correr(tmp_path, PermissionEngine(folders=[tmp_path]))

    assert "--no-deps --disable-pip -r " in A.ORDEN_PIP_AUDIT and "--path" not in A.ORDEN_PIP_AUDIT
    assert A.estado_de(hallazgos, nota) == A.NO_EVALUADO and "requirements.txt" in nota


def test_detect_secrets_tambien_mira_lo_que_git_no_sigue():
    assert "--all-files" in POR_NOMBRE["detect-secrets"].comando


def venv_confirmado(carpeta, monkeypatch):
    """pip-audit sobre un .venv falso, con su modo dado por confirmado SOLO en esta prueba (R4)."""
    info = carpeta / ".venv" / "Lib" / "site-packages" / "requests-2.32.0.dist-info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "METADATA").write_text("Name: requests\nVersion: 2.32.0\n", encoding="utf-8")
    (carpeta / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    monkeypatch.setattr(A, "MODOS_PIP_AUDIT", frozenset({"venv"}))


def motor(tmp_path, **kw):
    return PermissionEngine(folders=[tmp_path], project_root=tmp_path / "asia", **kw)


def preparar_pip(tmp_path, monkeypatch):
    venv_confirmado(tmp_path, monkeypatch)
    monkeypatch.setattr(A.Adaptador, "instalada", lambda self, repo=None: True)
    lanzados = []
    monkeypatch.setattr(run_command, "_correr",
                        lambda *a: lanzados.append(a) or ResultadoComando(True, 0, "[]"))
    monkeypatch.setattr(run_command, "limpiar", lambda *a, **k: 0)
    return lanzados


def test_la_pregunta_de_pip_audit_dice_que_usa_internet_y_es_de_red(tmp_path, monkeypatch):
    preparar_pip(tmp_path, monkeypatch)
    vistas = []
    engine = motor(tmp_path)

    def ask(pregunta, detalle=""):
        vistas.append((pregunta, detalle, engine.pending.nivel))
        return "no", "texto"

    POR_NOMBRE["pip-audit"].correr(tmp_path, engine, ask)

    assert len(vistas) == 1 and "consulta internet" in vistas[0][1] and vistas[0][2] == "red"


def test_en_modo_local_el_motor_tambien_niega_pip_audit(tmp_path, monkeypatch):
    lanzados = preparar_pip(tmp_path, monkeypatch)

    resultado = run_command.ejecutar(POR_NOMBRE["pip-audit"].comando, motor(tmp_path, mode="local"), tmp_path,
                                     ask=lambda p, d="": ("sí", "texto"), origen="laboratorio", nivel="red")

    assert not resultado.permitido and lanzados == []


@pytest.mark.parametrize("otro", ["C:/tmp/evil/ruff check --output-format json .",
                                  f"{sys.executable} -X x/ruff check --output-format json .",
                                  "RUFF check --output-format json . --fix"])
def test_una_regla_exacta_no_abre_otro_comando(tmp_path, otro):
    comando = "ruff check --output-format json ."
    engine = motor(tmp_path)
    engine.rules.append(Rule("corrida", "libre", "comando", "ejecutar", comando, exacto=True))

    assert engine.check(Request("comando", "ejecutar", comando, origen="laboratorio")).regla == "corrida"
    assert engine.check(Request("comando", "ejecutar", otro, origen="laboratorio")).regla != "corrida"


def test_el_archivo_de_reglas_no_admite_exacto():
    with pytest.raises(ValueError):
        Rule.from_dict({"id": "x", "efecto": "libre", "exacto": True})
