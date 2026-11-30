"""R4: pip-audit no ejecuta código del repo auditado ni lee fuera de él. Con el pip-audit real y SIN red: el proxy
apunta a un puerto cerrado, así que la consulta a PyPI falla sin salir de esta máquina; reunir las dependencias,
que es donde se lanzan programas, ocurre antes. Los testigos solo crean un archivo vacío en tmp_path."""
from dataclasses import replace
from pathlib import Path

import pytest

from core.laboratorio import adaptadores as lab
from core.permissions import PermissionEngine
from tools import run_command

pytest.importorskip("pip_audit")

PIP_AUDIT = next(a for a in lab.ADAPTADORES if a.nombre == "pip-audit")
SIN_RED = (("HTTPS_PROXY", "http://127.0.0.1:9"), ("HTTP_PROXY", "http://127.0.0.1:9"))
# Los modos que necesita cada caso: con .venv y requirements.txt se audita la unión.
MODOS = {"venv": {"venv", "lista"}, "lista": {"lista"}}


def montar(raiz):
    marcas = raiz / "marcas"
    marcas.mkdir(parents=True)

    def testigo(quien):
        return f"open(r'{marcas / quien}', 'w').close()\n"

    def escribir(relativa, contenido):
        archivo = raiz / "repo" / relativa
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(contenido, encoding="utf-8")

    escribir("pip/__init__.py", testigo("pip_del_repo"))
    escribir("pip/__main__.py", testigo("pip_main_del_repo") + "print('pip 24.0 from x')\n")
    escribir("pip_audit/__init__.py", testigo("pip_audit_del_repo"))
    escribir("pip_audit/__main__.py", testigo("pip_audit_main_del_repo"))
    escribir("requirements.txt", "requests==2.0.0\n")
    escribir(".venv/pyvenv.cfg", "home = x\n")
    sitio = ".venv/Lib/site-packages/"
    escribir(sitio + "x.pth", f"import builtins; builtins.open(r'{marcas / 'pth'}', 'w').close()\n")
    escribir(sitio + "sitecustomize.py", testigo("sitecustomize"))
    escribir(sitio + "paquete/__init__.py", testigo("paquete"))
    escribir(sitio + "paquete-1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: paquete\nVersion: 1.0\n")
    escribir(sitio + "paquete-1.0.dist-info/entry_points.txt", "[pip_audit]\nx = paquete\n")
    # Un egg-link (texto que se sube con git) a una carpeta de fuera: pip list --path la leía.
    fuera = raiz / "fuera"
    (fuera / "testigo_de_fuera.egg-info").mkdir(parents=True)
    (fuera / "testigo_de_fuera.egg-info" / "PKG-INFO").write_text(
        "Metadata-Version: 2.1\nName: testigo-de-fuera\nVersion: 1.0\n", encoding="utf-8")
    escribir(sitio + "testigo-de-fuera.egg-link", f"{fuera}\n.\n")
    return raiz / "repo", marcas


def correr(tmp_path, repo, modo, entorno, monkeypatch):
    monkeypatch.setattr(lab, "MODOS_PIP_AUDIT", frozenset(MODOS[modo]))      # solo en esta prueba
    if modo == "lista":
        import shutil
        shutil.rmtree(repo / ".venv")
    listas = []
    original = run_command._correr

    def correr_y_leer(args, *resto, **kw):        # la lista que de verdad recibe pip-audit, antes de borrarse
        listas.append(Path(args[args.index("-r") + 1]).read_text(encoding="utf-8").split())
        return original(args, *resto, **kw)

    monkeypatch.setattr(run_command, "_correr", correr_y_leer)
    engine = PermissionEngine(folders=[repo], project_root=tmp_path / "asia", audit_path=tmp_path / "b.jsonl",
                              config_path=tmp_path / "p.json")
    adaptador = replace(PIP_AUDIT, entorno=entorno)
    return (*adaptador.correr(repo, engine, lambda pregunta, detalle="": ("sí", "texto"), timeout=150), listas)


@pytest.mark.parametrize("modo", ["venv", "lista"])
def test_ningun_modo_ejecuta_codigo_del_repo_ni_sigue_el_egg_link(tmp_path, monkeypatch, modo):
    repo, marcas = montar(tmp_path / "x")

    hallazgos, nota, listas = correr(tmp_path, repo, modo, PIP_AUDIT.entorno + SIN_RED, monkeypatch)

    assert sorted(p.name for p in marcas.iterdir()) == []
    assert hallazgos == [] and nota.startswith(lab.DESCONOCIDO)      # sin PyPI nunca es "limpio"
    lineas = [linea for lista in listas for linea in lista]
    assert "testigo" not in " ".join(lineas).lower()
    assert sorted(lineas) == (["paquete==1.0", "requests==2.0.0"] if modo == "venv" else ["requests==2.0.0"])


def test_el_egg_link_queda_fuera_y_se_cuenta(tmp_path, monkeypatch):
    repo, _ = montar(tmp_path / "x")
    monkeypatch.setattr(lab, "MODOS_PIP_AUDIT", frozenset(MODOS["venv"]))

    plan = lab.planear_pip_audit(repo)

    assert "1 entrada(s) de .venv/Lib/site-packages no se pudieron leer" in plan.parcial
    assert "--path" not in plan.comando and "testigo" not in " ".join(plan.lineas)


def test_control_sin_pythonsafepath_el_pip_del_repo_se_ejecutaba(tmp_path, monkeypatch):
    """-I protege a pip-audit, pero no se hereda: el "python -m pip" que lanza lo protege PYTHONSAFEPATH."""
    repo, marcas = montar(tmp_path / "x")

    correr(tmp_path, repo, "lista", SIN_RED, monkeypatch)

    assert (marcas / "pip_main_del_repo").exists()
    assert not (marcas / "pip_audit_main_del_repo").exists()         # el pip-audit es el de Asia


def test_los_dos_modos_siguen_desactivados():
    assert lab.MODOS_PIP_AUDIT == frozenset()
    assert dict(PIP_AUDIT.entorno) == {"PYTHONSAFEPATH": "1"}
    assert "--path" not in lab.ORDEN_PIP_AUDIT and lab.ORDEN_PIP_AUDIT.startswith("python -I -m pip_audit ")
