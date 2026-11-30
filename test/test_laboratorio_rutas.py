"""Lo que salió al correr el laboratorio con las herramientas reales: sin dejar fuera el .venv, bandit, gitleaks y
detect-secrets no terminan en el límite de tiempo; y el "sí" de la corrida cubre el comando que de verdad se lanza."""
import re
import shlex
import tomllib
from pathlib import Path

import pytest

from core.laboratorio import adaptadores as lab
from core.laboratorio.reporte import pedir_corrida
from core.permissions import LIBRE, PermissionEngine, Request

POR_NOMBRE = {a.nombre: a for a in lab.ADAPTADORES}


def escribir(raiz, relativa, contenido="x = 1\n"):
    archivo = raiz / relativa
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(contenido, encoding="utf-8")


@pytest.fixture
def repo(tmp_path):
    raiz = tmp_path / "proyecto"
    for relativa in ("core/a.py", "core/__pycache__/a.pyc", ".venv/Lib/dependencia.py", ".claude/settings.json",
                     ".claude/worktrees/copia/core/a.py", ".git/config", "datos/pequeno.txt", "con espacio/b.py",
                     "ci.yml", "LEEME.md", ".env", ".venv/pyvenv.cfg"):
        escribir(raiz, relativa)
    with open(raiz / "datos" / "enorme.bin", "wb") as f:
        f.truncate(lab.MAX_MB * 1024 * 1024 + 1)
    return raiz


def test_las_rutas_dejan_fuera_dependencias_copias_y_lo_enorme(repo):
    rutas, grandes = lab.rutas_del_proyecto(repo, lab.MAX_MB * 1024 * 1024)

    assert sorted(rutas) == sorted(["./.claude/settings.json", "./.env", "./ci.yml", "./con espacio",
                                    "./core/a.py", "./datos/pequeno.txt", "./LEEME.md"])
    assert grandes == 1


def test_sin_tope_de_tamano_la_carpeta_va_entera(repo):
    assert "./datos" in lab.rutas_del_proyecto(repo)[0]


def test_detect_secrets_no_recorre_el_venv_y_dice_que_no_reviso(repo):
    plan = POR_NOMBRE["detect-secrets"].planear(repo)
    argumentos = shlex.split(plan.comando)

    assert argumentos[:3] == ["detect-secrets", "scan", "--all-files"]
    assert "./con espacio" in argumentos and "./.env" in argumentos
    assert not any(".venv" in a or "worktrees" in a or "enorme" in a or a == "." for a in argumentos)
    assert ".venv" in plan.alcance and "1 archivo(s) de más de 10 MB" in plan.alcance


def test_yamllint_solo_recibe_carpetas_y_yaml(repo):
    argumentos = shlex.split(POR_NOMBRE["yamllint"].planear(repo).comando)

    assert "./ci.yml" in argumentos and "./datos" in argumentos
    assert "./LEEME.md" not in argumentos and "./.env" not in argumentos


def test_sin_nada_que_revisar_no_corre(tmp_path):
    escribir(tmp_path, ".venv/x.py")
    escribir(tmp_path, ".venv/pyvenv.cfg")

    assert isinstance(POR_NOMBRE["detect-secrets"].planear(tmp_path), str)
    assert isinstance(POR_NOMBRE["yamllint"].planear(tmp_path), str)
    assert not POR_NOMBRE["detect-secrets"].entra_en_la_corrida(tmp_path)


def test_demasiadas_rutas_no_se_lanza_a_medias(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "MAX_ORDEN", 60)
    for i in range(10):
        escribir(tmp_path, f"modulo_{i}.py")

    assert "demasiadas" in lab.planear_detect_secrets(tmp_path)


def test_un_enlace_que_sale_del_repo_no_se_sigue(repo, tmp_path):
    fuera = tmp_path / "fuera"
    escribir(fuera, "secreto.txt")
    try:
        (repo / "enlace").symlink_to(fuera, target_is_directory=True)
    except OSError:
        _winapi = pytest.importorskip("_winapi")
        _winapi.CreateJunction(str(fuera), str(repo / "enlace"))

    assert not any("enlace" in r for r in lab.rutas_del_proyecto(repo)[0])


def test_el_si_de_la_corrida_cubre_el_comando_planeado_y_se_ensena(repo, tmp_path, monkeypatch):
    adaptador = POR_NOMBRE["detect-secrets"]
    planeado = adaptador.comando_para(repo)
    engine = PermissionEngine(folders=[repo], project_root=tmp_path / "asia", audit_path=tmp_path / "b.jsonl",
                              config_path=tmp_path / "permisos.json")
    detalles = []

    def ask(pregunta, detalle=""):
        detalles.append(detalle)
        return "sí", "texto"

    reglas = pedir_corrida(repo, [adaptador], engine, ask)
    engine.rules.extend(reglas)

    assert planeado != adaptador.comando and planeado in detalles[0]
    assert engine.check(Request("comando", "ejecutar", planeado, origen="laboratorio")).efecto == LIBRE
    assert engine.check(Request("comando", "ejecutar", planeado + " ../otro", origen="laboratorio")).efecto != LIBRE


def test_las_ordenes_dejan_fuera_el_venv(repo):
    bandit = shlex.split(POR_NOMBRE["bandit"].comando_para(repo))
    gitleaks = shlex.split(POR_NOMBRE["gitleaks"].comando)

    assert not [r for r in bandit[bandit.index("-r") + 1:] if r == "." or r.startswith("./.venv")]
    assert Path(gitleaks[gitleaks.index("--config") + 1]).is_file() and "--redact" in gitleaks
    assert gitleaks[gitleaks.index("--max-target-megabytes") + 1] == str(lab.MAX_MB)
    assert "--explicit-package-bases" in POR_NOMBRE["mypy"].comando
    assert ".claude/worktrees" in POR_NOMBRE["ruff"].comando
    assert ".venv" in POR_NOMBRE["bandit"].alcance and "10 MB" in POR_NOMBRE["gitleaks"].alcance


@pytest.mark.parametrize("ruta, fuera", [
    (".venv/Lib/x.py", False), ("a\\node_modules\\b.js", True), (".claude\\worktrees\\copia\\a.py", True),
    (".claude/worktrees/a.py", True), ("core/venvs.py", False), (".claude/settings.json", False),
    ("docs/.env", False), ("mi.venv.md", False),
])
def test_la_configuracion_de_gitleaks_solo_perdona_dependencias_y_copias(ruta, fuera):
    datos = tomllib.loads(lab.GITLEAKS_CONFIG.read_text(encoding="utf-8"))

    assert datos["extend"]["useDefault"] is True
    patrones = [p for lista in datos["allowlists"] for p in lista["paths"]]
    assert any(re.search(p, ruta) for p in patrones) is fuera


def test_un_archivo_nuevo_durante_la_corrida_no_cambia_lo_aprobado(repo):
    """Pasó con las herramientas reales: se volvía a planear al lanzar y el "sí" ya no cubría la orden."""
    fijado = POR_NOMBRE["detect-secrets"].fijado(repo)
    aprobado = fijado.comando_para(repo)
    escribir(repo, "nuevo.py")

    assert fijado.comando_para(repo) == aprobado == fijado.planear(repo).comando
    assert POR_NOMBRE["detect-secrets"].comando_para(repo) != aprobado


def test_pip_audit_no_se_planea_de_antemano():
    assert POR_NOMBRE["pip-audit"].fijado(Path(".")) is POR_NOMBRE["pip-audit"]


def test_gitleaks_no_mezcla_sus_avisos_con_el_informe():
    argumentos = shlex.split(POR_NOMBRE["gitleaks"].comando)

    assert "--no-color" in argumentos and argumentos[argumentos.index("--log-level") + 1] == "error"
