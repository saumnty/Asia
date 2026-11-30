"""Decisión 8: requirements-lab.txt fija las versiones con las que se probaron las herramientas del laboratorio."""
from importlib import metadata

import pytest

from core import paths

HERRAMIENTAS = {"mcp-server-git", "pip-audit", "ruff", "bandit", "mypy", "detect-secrets", "yamllint"}


def fijadas() -> dict:
    lineas = (paths.PROJECT_ROOT / "requirements-lab.txt").read_text(encoding="utf-8").splitlines()
    pares = [linea.split("==") for linea in lineas if linea.strip() and not linea.startswith("#")]
    assert all(len(par) == 2 for par in pares)      # solo versiones exactas
    return dict(pares)


def test_estan_las_herramientas_con_version_exacta():
    assert set(fijadas()) == HERRAMIENTAS


def test_los_requisitos_de_asia_no_cargan_con_las_del_laboratorio():
    for archivo in ("requirements.txt", "requirements-dev.txt", "requirements-voice.txt"):
        assert "requirements-lab" not in (paths.PROJECT_ROOT / archivo).read_text(encoding="utf-8")


@pytest.mark.parametrize("nombre", sorted(HERRAMIENTAS))
def test_lo_instalado_es_lo_fijado(nombre):
    try:
        instalada = metadata.version(nombre)
    except metadata.PackageNotFoundError:
        pytest.skip(f"{nombre} no está instalado")

    assert instalada == fijadas()[nombre]
