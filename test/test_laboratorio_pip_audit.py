"""R4: pip-audit audita sin instalar nada. El .venv del repo si existe; si no, solo las versiones exactas de
requirements.txt sin resolver dependencias; si no, "no evaluado". Nunca vuelve a `pip-audit -r
requirements.txt`. Un modo sin confirmar está desactivado. No se ejecuta ningún pip-audit."""
import shlex
import sys
from pathlib import Path

import pytest

from core.laboratorio import adaptadores as A
from core.laboratorio import reporte as R
from core.permissions import PermissionEngine
from test_laboratorio_corrida import ya_encontrados
from tools import run_command
from tools.run_command import ResultadoComando

PIP = next(a for a in A.ADAPTADORES if a.nombre == "pip-audit")
LIMPIA = '{"dependencies": [{"name": "requests", "version": "2.32.0", "vulns": []}], "fixes": []}'
CON_FALLO = ('{"dependencies": [{"name": "requests", "version": "2.0.0", "vulns": [{"id": "PYSEC-1", '
             '"fix_versions": ["2.32.0"]}]}], "fixes": []}')
REQUISITOS = """# comentario
requests==2.32.0
rich [jupyter] == 13.7.1   # con extras
flask>=3.0
numpy==2.*
pandas==2.2.0 ; python_version > "3.10"
-r otros.txt
-e .
--index-url https://malo.example/simple
https://malo.example/paquete.tar.gz
paquete @ git+https://malo.example/repo.git
certifi==2024.2.2 \\
    --hash=sha256:abc
"""
EXACTAS = ["requests==2.32.0", "rich==13.7.1", "certifi==2024.2.2"]


@pytest.fixture
def repo(tmp_path):
    carpeta = tmp_path / "repo"
    carpeta.mkdir()
    return carpeta


def con_venv(repo):
    (repo / ".venv" / "Lib" / "site-packages").mkdir(parents=True)


def con_requisitos(repo, texto=REQUISITOS):
    (repo / "requirements.txt").write_text(texto, encoding="utf-8")


@pytest.fixture
def confirmados(monkeypatch):
    monkeypatch.setattr(A, "MODOS_PIP_AUDIT", frozenset({"venv", "lista"}))


@pytest.fixture
def lanzados(monkeypatch):
    """Lo que llegó a lanzarse, con el contenido del archivo temporal en ese momento."""
    hechos, respuesta = [], {"codigo": 0, "salida": LIMPIA}

    def correr(args, cwd, timeout, max_chars, carpeta, entorno=None):
        archivo = Path(args[args.index("-r") + 1]) if "-r" in args else None
        hechos.append({"args": args, "archivo": archivo,
                       "lineas": archivo.read_text(encoding="utf-8").split() if archivo else None})
        return ResultadoComando(True, respuesta["codigo"], respuesta["salida"])

    monkeypatch.setattr(run_command, "_correr", correr)
    ya_encontrados(monkeypatch)
    monkeypatch.setattr(run_command, "limpiar", lambda *a, **k: 0)
    return hechos, respuesta


def correr(repo, tmp_path, ask=None, **motor):
    adaptador = A.Adaptador(**{**PIP.__dict__, "ejecutable": sys.executable, "modulo": None})
    engine = PermissionEngine(folders=[repo], project_root=tmp_path / "asia", **motor)
    preguntas, alcances = [], {}

    def si(pregunta, detalle=""):
        preguntas.append((pregunta, detalle))
        return (ask or "sí"), "texto"

    hallazgos, nota = adaptador.correr(repo, engine, si, alcances=alcances)
    return hallazgos, nota, alcances.get("pip-audit", ""), preguntas


def test_de_fabrica_ningun_modo_esta_confirmado(repo, tmp_path, lanzados):
    assert A.MODOS_PIP_AUDIT == frozenset()
    con_requisitos(repo)

    for preparar in (lambda: None, lambda: con_venv(repo)):
        preparar()
        hallazgos, nota, _, preguntas = correr(repo, tmp_path)
        assert hallazgos == [] and "desactivado" in nota and A.estado_de(hallazgos, nota) == A.NO_EVALUADO
        assert preguntas == []

    assert lanzados[0] == []


def test_versiones_exactas_deja_fuera_todo_lo_demas(repo):
    con_requisitos(repo)

    exactas, fuera = A.versiones_exactas(repo / "requirements.txt")

    assert exactas == EXACTAS and fuera == 8


def test_con_venv_audita_sus_paquetes_y_no_toca_la_lista(repo, tmp_path, lanzados, confirmados):
    con_venv(repo)
    con_requisitos(repo)

    hallazgos, nota, alcance, preguntas = correr(repo, tmp_path)

    (lanzado,) = lanzados[0]
    assert lanzado["args"][1:] == ["-f", "json", "--path", ".venv/Lib/site-packages"]
    assert (hallazgos, nota) == ([], "") and "paquetes instalados en .venv" in alcance
    assert "consulta internet" in preguntas[0][1] and alcance in preguntas[0][1]


def test_sin_venv_solo_las_versiones_exactas_sin_resolver_y_no_es_limpio(repo, tmp_path, lanzados, confirmados):
    con_requisitos(repo)

    hallazgos, nota, alcance, _ = correr(repo, tmp_path)

    (lanzado,) = lanzados[0]
    assert lanzado["args"][1:-1] == ["-f", "json", "--no-deps", "--disable-pip", "-r"]
    assert lanzado["lineas"] == EXACTAS and not lanzado["archivo"].exists()          # temporal y borrado
    assert not lanzado["archivo"].is_relative_to(repo)
    assert hallazgos == [] and A.estado_de(hallazgos, nota) == A.NO_EVALUADO and "no cuenta como limpio" in nota
    assert "3 versión(es) exacta(s)" in alcance and "8 línea(s)" in alcance and "sin sus dependencias" in alcance


def test_la_lista_con_una_vulnerabilidad_sale_expuesta(repo, tmp_path, lanzados, confirmados):
    con_requisitos(repo)
    lanzados[1].update(codigo=1, salida=CON_FALLO)

    hallazgos, nota, _, _ = correr(repo, tmp_path)

    assert nota == "" and [h.codigo for h in hallazgos] == ["PYSEC-1"]
    assert A.estado_de(hallazgos, nota) == A.EXPUESTO


@pytest.mark.parametrize("codigo, salida", [
    (2, "error: --disable-pip no existe"), (1, ""), (0, "Traceback"),
    (0, '{"dependencies": [{"name": "x", "skip_reason": "no está en PyPI"}]}'),
])
def test_si_falla_no_vuelve_al_metodo_anterior(repo, tmp_path, lanzados, confirmados, codigo, salida):
    con_requisitos(repo)
    lanzados[1].update(codigo=codigo, salida=salida)

    hallazgos, nota, _, _ = correr(repo, tmp_path)

    assert len(lanzados[0]) == 1 and A.estado_de(hallazgos, nota) == A.DESCONOCIDO
    assert all("--disable-pip" in h["args"] for h in lanzados[0])


@pytest.mark.parametrize("texto, motivo", [
    (None, "no hay .venv ni requirements.txt"), ("flask>=3\n-r x.txt\n", "ninguna versión exacta"),
    ("", "ninguna versión exacta"),
])
def test_sin_nada_que_auditar_no_se_evalua_ni_se_pregunta(repo, tmp_path, lanzados, confirmados, texto, motivo):
    if texto is not None:
        con_requisitos(repo, texto)

    _, nota, _, preguntas = correr(repo, tmp_path)

    assert motivo in nota and preguntas == [] and lanzados[0] == []


def test_un_venv_sin_paquetes_no_pasa_a_la_lista(repo, tmp_path, lanzados, confirmados):
    (repo / ".venv").mkdir()
    con_requisitos(repo)

    _, nota, _, _ = correr(repo, tmp_path)

    assert "no paso a la lista" in nota and lanzados[0] == []


def test_solo_un_modo_confirmado_no_activa_el_otro(repo, tmp_path, lanzados, monkeypatch):
    monkeypatch.setattr(A, "MODOS_PIP_AUDIT", frozenset({"lista"}))
    con_venv(repo)
    con_requisitos(repo)

    _, nota, _, _ = correr(repo, tmp_path)

    assert "del .venv está desactivado" in nota and lanzados[0] == []


def test_con_un_no_y_en_modo_local_no_corre(repo, tmp_path, lanzados, confirmados):
    con_requisitos(repo)

    assert "sin permiso" in correr(repo, tmp_path, ask="no")[1]
    assert "modo local" in correr(repo, tmp_path, mode="local")[1]
    assert lanzados[0] == []


def test_el_informe_dice_que_reviso(repo, tmp_path, lanzados, confirmados):
    con_requisitos(repo)
    adaptador = A.Adaptador(**{**PIP.__dict__, "ejecutable": sys.executable, "modulo": None})
    engine = PermissionEngine(folders=[repo, tmp_path], project_root=tmp_path / "asia")

    informe = R.analizar(repo, engine, lambda p, d="": ("sí", "texto"), {"laboratorio_repos": [str(repo)]},
                         adaptadores=[adaptador], carpeta=tmp_path / "docs")

    texto = informe.ruta.read_text(encoding="utf-8")
    assert "pip-audit: no evaluado" in texto and "solo 3 versión(es) exacta(s)" in texto


def test_la_ruta_del_temporal_sobrevive_a_los_espacios(tmp_path):
    ruta = (tmp_path / "con espacios" / "requisitos.txt").as_posix()

    assert shlex.split(A.ORDEN_PIP_AUDIT["lista"].format(ruta=shlex.quote(ruta)))[-1] == ruta
