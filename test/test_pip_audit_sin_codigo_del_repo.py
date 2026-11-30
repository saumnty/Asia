"""R4: ninguno de los dos modos de pip-audit ejecuta código del repo auditado. Con el pip-audit real y SIN red: el
proxy apunta a un puerto cerrado, así que la consulta a PyPI falla sin salir de esta máquina; reunir las
dependencias, que es donde se lanzan programas, ocurre antes. Los testigos solo crean un archivo vacío en tmp_path."""
from dataclasses import replace

import pytest

from core.laboratorio import adaptadores as lab
from core.permissions import PermissionEngine

pytest.importorskip("pip_audit")

PIP_AUDIT = next(a for a in lab.ADAPTADORES if a.nombre == "pip-audit")
SIN_RED = (("HTTPS_PROXY", "http://127.0.0.1:9"), ("HTTP_PROXY", "http://127.0.0.1:9"))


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
    escribir("requirements.txt", "requests==2.0.0\n")
    sitio = ".venv/Lib/site-packages/"
    escribir(sitio + "x.pth", f"import builtins; builtins.open(r'{marcas / 'pth'}', 'w').close()\n")
    escribir(sitio + "sitecustomize.py", testigo("sitecustomize"))
    escribir(sitio + "paquete/__init__.py", testigo("paquete"))
    escribir(sitio + "paquete-1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: paquete\nVersion: 1.0\n")
    escribir(sitio + "paquete-1.0.dist-info/entry_points.txt", "[pip_audit]\nx = paquete\n")
    return raiz / "repo", marcas


def correr(tmp_path, repo, modo, entorno, monkeypatch):
    monkeypatch.setattr(lab, "MODOS_PIP_AUDIT", frozenset({modo}))      # solo en esta prueba
    if modo == "lista":
        import shutil
        shutil.rmtree(repo / ".venv")
    engine = PermissionEngine(folders=[repo], project_root=tmp_path / "asia", audit_path=tmp_path / "b.jsonl",
                              config_path=tmp_path / "p.json")
    adaptador = replace(PIP_AUDIT, entorno=entorno)
    return adaptador.correr(repo, engine, lambda pregunta, detalle="": ("sí", "texto"), timeout=150)


@pytest.mark.parametrize("modo", ["venv", "lista"])
def test_ningun_modo_ejecuta_codigo_del_repo(tmp_path, monkeypatch, modo):
    repo, marcas = montar(tmp_path / "x")

    hallazgos, nota = correr(tmp_path, repo, modo, PIP_AUDIT.entorno + SIN_RED, monkeypatch)

    assert sorted(p.name for p in marcas.iterdir()) == []
    assert hallazgos == [] and nota.startswith(lab.DESCONOCIDO)      # sin PyPI nunca es "limpio"


def test_control_sin_pythonsafepath_el_pip_del_repo_se_ejecutaba(tmp_path, monkeypatch):
    repo, marcas = montar(tmp_path / "x")

    correr(tmp_path, repo, "lista", SIN_RED, monkeypatch)

    assert (marcas / "pip_main_del_repo").exists()


def test_los_dos_modos_siguen_desactivados():
    assert lab.MODOS_PIP_AUDIT == frozenset()
    assert dict(PIP_AUDIT.entorno) == {"PYTHONSAFEPATH": "1"}
