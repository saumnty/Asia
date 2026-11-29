"""R3: la auditoría de lo que git sigue. Revisa el disco y cada commit pendiente de origin/main..main (no solo
el resultado final); si no puede saber qué falta por subir, esa parte es "desconocido". Repos temporales, sin
red: "origin/main" es una referencia puesta a mano."""
import os
import subprocess
from pathlib import Path

import pytest

from core.laboratorio import adaptadores as A
from core.laboratorio import exposicion as E
from core.laboratorio import reporte as R
from core.permissions import PermissionEngine
from core.permissions.rules import PROHIBIDO, Rule

CLAVE = "AIza" + "X" * 35            # forma de clave de Google, falsa
OTRA = "AIza" + "Y" * 35


def git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                           "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def escribir(repo, archivos):
    for nombre, contenido in archivos.items():
        ruta = repo / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(contenido) if isinstance(contenido, bytes) else ruta.write_text(contenido, encoding="utf-8")


def commit(repo, archivos, mensaje="cambio"):
    escribir(repo, archivos)
    git(repo, "add", "-A", "-f")
    git(repo, "commit", "-q", "--allow-empty", "-m", mensaje)


def subido(repo):
    """Da por subido lo que hay en main."""
    git(repo, "update-ref", "refs/remotes/origin/main", "refs/heads/main")


@pytest.fixture
def repo(tmp_path):
    carpeta = tmp_path / "repo"
    carpeta.mkdir()
    git(carpeta, "init", "-q", "-b", "main")
    commit(carpeta, {"main.py": "print('hola')\n", ".env.example": "API_KEY=\n"})
    subido(carpeta)
    return carpeta


def codigos(hallazgos):
    return sorted({(h.codigo.removeprefix("exposicion."), h.archivo) for h in hallazgos})


def test_limpio_solo_con_las_dos_partes_completas(repo):
    hallazgos, nota, alcance = E.auditar(repo)

    assert (hallazgos, nota) == ([], "") and A.estado_de(hallazgos, nota) == A.LIMPIO
    assert "2 archivo(s)" in alcance and "0 commit(s) pendiente(s)" in alcance
    assert "No revisé: el historial anterior a origin/main" in alcance


def test_un_secreto_anadido_y_borrado_antes_de_subir_se_ve(repo):
    commit(repo, {"config.py": f"KEY = '{CLAVE}'\n"})
    sha = git(repo, "rev-parse", "HEAD").strip()
    commit(repo, {"config.py": "KEY = None\n"})

    hallazgos, nota, alcance = E.auditar(repo)

    (secreto,) = hallazgos
    assert nota == "" and (secreto.codigo, secreto.archivo, secreto.linea) == ("exposicion.secreto", "config.py", 1)
    assert f"commit {sha[:8]}, pendiente de subir" in secreto.mensaje and CLAVE not in secreto.mensaje
    assert "2 commit(s) pendiente(s)" in alcance


def test_un_env_y_una_llave_borrados_antes_de_subir_tambien(repo):
    commit(repo, {".env": "A=1\n", "certs/server.pem": "x\n", "memory/memory.json": "{}\n"})
    for nombre in (".env", "certs/server.pem", "memory/memory.json"):
        (repo / nombre).unlink()
    commit(repo, {})

    hallazgos, nota, _ = E.auditar(repo)

    assert nota == "" and codigos(hallazgos) == [("datos_personales", "memory/memory.json"), ("env", ".env"),
                                                 ("llave", "certs/server.pem")]


def test_el_mensaje_del_commit_tambien_viaja(repo):
    commit(repo, {}, f"quito la clave {CLAVE}")

    (hallazgo,), nota, _ = E.auditar(repo)

    assert nota == "" and hallazgo.archivo == "(mensaje del commit)" and CLAVE not in hallazgo.mensaje


def test_lo_que_entra_por_una_fusion(repo):
    git(repo, "checkout", "-q", "-b", "rama")
    commit(repo, {"r.py": f"k = '{CLAVE}'\n"})
    (repo / "r.py").unlink()
    commit(repo, {})
    git(repo, "checkout", "-q", "main")
    commit(repo, {"m.py": "x = 1\n"})
    git(repo, "merge", "-q", "--no-ff", "-m", "fusion", "rama")

    hallazgos, nota, _ = E.auditar(repo)

    assert nota == "" and codigos(hallazgos) == [("secreto", "r.py")]


def test_lo_ya_subido_no_se_revisa_y_el_informe_lo_dice(repo):
    commit(repo, {"viejo.py": f"k = '{CLAVE}'\n"})
    commit(repo, {"viejo.py": "k = None\n"})
    subido(repo)

    hallazgos, nota, alcance = E.auditar(repo)

    assert (hallazgos, nota) == ([], "") and "historial anterior a origin/main" in alcance


def test_el_disco_ve_lo_que_git_sigue_y_no_los_demas(repo):
    escribir(repo, {"suelto.py": f"k = '{OTRA}'\n"})
    commit(repo, {})
    git(repo, "rm", "-q", "--cached", "suelto.py")
    git(repo, "commit", "-q", "-m", "fuera")
    subido(repo)
    escribir(repo, {"main.py": f"k = '{CLAVE}'\n"})              # sin commit: está en disco

    hallazgos, nota, _ = E.auditar(repo)

    assert nota == "" and codigos(hallazgos) == [("secreto", "main.py")]


def test_ignorado_seguido_binarios_y_grandes(repo):
    commit(repo, {"build/out.txt": "x", "modelo.bin": b"\0\1\2" * 10, "grande.txt": "a" * (1024 * 1024 + 1),
                  ".gitignore": "build/\n"})
    subido(repo)

    hallazgos, nota, _ = E.auditar(repo)

    assert nota == "" and codigos(hallazgos) == [("binario_grande", "grande.txt"),
                                                 ("binario_grande", "modelo.bin"),
                                                 ("ignorado_seguido", "build/out.txt")]


def test_lo_secreto_por_su_nombre_no_se_abre(repo, monkeypatch):
    commit(repo, {".env": f"GEMINI_API_KEY={CLAVE}\n"})
    abiertos, original = [], Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: abiertos.append(self.name) or original(self))

    hallazgos, _, _ = E.auditar(repo)

    assert ".env" not in abiertos and {h.codigo for h in hallazgos} == {"exposicion.env"}


def test_las_lineas_permitidas_se_cuentan_en_lo_no_revisado(repo):
    commit(repo, {"t.py": f"k = '{CLAVE}'  # lab: permitido\n"})
    subido(repo)

    hallazgos, _, alcance = E.auditar(repo)

    assert hallazgos == [] and "1 coincidencia(s) en líneas marcadas" in alcance


@pytest.mark.parametrize("romper, motivo", [
    (lambda r: git(r, "update-ref", "-d", "refs/remotes/origin/main"), "no existe origin/main"),
    (lambda r: git(r, "branch", "-q", "-m", "main", "otra"), "no existe main"),
])
def test_si_no_se_sabe_que_falta_por_subir_es_desconocido_y_no_limpio(repo, romper, motivo):
    romper(repo)

    hallazgos, nota, alcance = E.auditar(repo)

    assert A.estado_de(hallazgos, nota) == A.DESCONOCIDO and f"lo pendiente de subir: {motivo}" in nota
    assert "como están en disco" in alcance                      # el disco sí se revisó


def test_lo_hallado_en_disco_se_muestra_aunque_lo_pendiente_sea_desconocido(repo):
    commit(repo, {"a.py": f"k = '{CLAVE}'\n"})
    git(repo, "update-ref", "-d", "refs/remotes/origin/main")

    hallazgos, nota, _ = E.auditar(repo)

    assert codigos(hallazgos) == [("secreto", "a.py")] and nota.startswith(A.DESCONOCIDO)


def test_un_repo_superficial_es_desconocido(repo, tmp_path):
    commit(repo, {"b.py": "1\n"})
    corto = tmp_path / "corto"
    subprocess.run(["git", "clone", "-q", "--depth", "1", repo.as_uri(), str(corto)], check=True,
                   capture_output=True)

    _, nota, _ = E.auditar(corto)

    assert "superficial" in nota and nota.startswith(A.DESCONOCIDO)


def test_demasiados_commits_pendientes_es_desconocido(repo, monkeypatch):
    monkeypatch.setattr(E, "MAX_COMMITS", 1)
    commit(repo, {"a": "1"})
    commit(repo, {"a": "2"})

    _, nota, _ = E.auditar(repo)

    assert "2 commits pendientes" in nota and nota.startswith(A.DESCONOCIDO)


def test_un_objeto_de_reemplazo_no_esconde_lo_que_se_va_a_subir(repo):
    commit(repo, {"a.py": f"k = '{CLAVE}'\n"})
    con_clave = git(repo, "rev-parse", "HEAD:a.py").strip()
    escribir(repo, {"limpio.txt": "nada\n"})
    limpio = git(repo, "hash-object", "-w", "limpio.txt").strip()
    (repo / "limpio.txt").unlink()
    git(repo, "replace", con_clave, limpio)
    (repo / "a.py").write_text("nada\n", encoding="utf-8")

    hallazgos, _, _ = E.auditar(repo)

    assert codigos(hallazgos) == [("secreto", "a.py")]


@pytest.mark.parametrize("carpeta", ["no_repo", "repo/sub"])
def test_lo_que_no_es_la_raiz_de_un_repo_no_se_evalua(repo, tmp_path, carpeta):
    destino = tmp_path / carpeta
    destino.mkdir(exist_ok=True)

    hallazgos, nota, _ = E.auditar(destino)

    assert hallazgos == [] and A.estado_de(hallazgos, nota) == A.NO_EVALUADO


def test_no_cambia_el_repo_ni_ejecuta_sus_hooks_ni_fsmonitor(repo, tmp_path):
    marca = tmp_path / "se_ejecuto"
    trampa = tmp_path / "trampa.sh"
    trampa.write_text(f"#!/bin/sh\ntouch '{marca.as_posix()}'\n", encoding="utf-8", newline="\n")
    trampa.chmod(0o755)
    ganchos = tmp_path / "ganchos"
    ganchos.mkdir()
    for nombre in ("post-index-change", "reference-transaction"):
        (ganchos / nombre).write_text(trampa.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        (ganchos / nombre).chmod(0o755)
    commit(repo, {"c.py": "x\n"})
    for clave, valor in (("core.fsmonitor", trampa.as_posix()), ("core.hooksPath", ganchos.as_posix()),
                         ("diff.external", trampa.as_posix())):
        git(repo, "config", clave, valor)
    antes = (repo / ".git" / "index").read_bytes()
    marca.unlink(missing_ok=True)                  # lo que dispararan las órdenes de preparar

    E.auditar(repo)

    assert not marca.exists() and (repo / ".git" / "index").read_bytes() == antes


def test_git_corre_sin_hooks_fsmonitor_reemplazos_ni_red(repo, monkeypatch):
    vistas, original = [], subprocess.run

    def espiar(orden, **kw):
        vistas.append((orden, kw["env"]))
        return original(orden, **kw)

    monkeypatch.setenv("GEMINI_API_KEY", CLAVE)
    monkeypatch.setattr(E.subprocess, "run", espiar)
    commit_hecho = len(vistas)

    E.auditar(repo)

    for orden, env in vistas[commit_hecho:]:
        assert "core.fsmonitor=false" in orden and any(a.startswith("core.hooksPath=") for a in orden)
        assert "protocol.allow=never" in orden and "--no-replace-objects" in orden
        assert env["GIT_NO_LAZY_FETCH"] == "1" and env["GIT_OPTIONAL_LOCKS"] == "0"
        assert "GEMINI_API_KEY" not in env
        assert not {"fetch", "pull", "push", "ls-remote", "clone", "status"} & set(orden)


def test_un_git_plantado_en_la_carpeta_actual_no_se_usa(repo, monkeypatch):
    for nombre in ("git.bat", "git.exe", "git.cmd"):
        (repo / nombre).write_text("@echo off\n", encoding="utf-8")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("PATH", os.pathsep.join([".", str(repo), os.environ["PATH"]]))

    programa = E.programa_git(repo)

    assert programa and Path(programa).is_absolute() and not Path(programa).resolve().is_relative_to(repo.resolve())


def test_un_protocolo_permitido_por_el_repo_no_gana(repo, monkeypatch):
    vistas, original = [], subprocess.run
    git(repo, "config", "protocol.ext.allow", "always")
    monkeypatch.setattr(E.subprocess, "run", lambda orden, **kw: vistas.append(orden) or original(orden, **kw))

    E.auditar(repo)

    lanzadas = [o for o in vistas if "--no-replace-objects" in o]
    assert lanzadas and all("protocol.ext.allow=never" in o and "protocol.ssh.allow=never" in o for o in lanzadas)


@pytest.mark.parametrize("seccion", [
    "[include]\n\tpath = otra\n", "[includeIf \"gitdir:x\"]\n\tpath = otra\n",
    "[core]\n\texcludesfile = //servidor/recurso/x\n",
    "[core]\n\tattributesFile = \"\\\\\\\\servidor\\\\x\"\n",
])
def test_con_includes_o_rutas_de_red_en_su_config_no_se_lanza_git(repo, monkeypatch, seccion):
    with open(repo / ".git" / "config", "a", encoding="utf-8") as f:
        f.write(seccion)
    original = subprocess.run
    monkeypatch.setattr(E.subprocess, "run", lambda orden, **kw: pytest.fail("no debía abrir el repo")
                        if "GIT_DIR" in kw["env"] else original(orden, **kw))

    hallazgos, nota, _ = E.auditar(repo)

    assert hallazgos == [] and A.estado_de(hallazgos, nota) == A.NO_EVALUADO and "no lanzo git" in nota


def test_con_alternates_no_se_lanza_git(repo, monkeypatch):
    (repo / ".git" / "objects" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "objects" / "info" / "alternates").write_text("//servidor/objetos\n", encoding="utf-8")
    monkeypatch.setattr(E.subprocess, "run", lambda *a, **k: pytest.fail("no debía lanzar git"))

    assert "alternates" in E.auditar(repo)[1]


def test_un_git_viejo_no_evalua(repo, monkeypatch):
    original = E.git
    monkeypatch.setattr(E, "git", lambda r, *a: b"git version 2.43.0" if a == ("version",) else original(r, *a))

    assert "hace falta git 2.44" in E.auditar(repo)[1]


# ------------------------------------------------------------ por el motor, como un adaptador más

def motor(repo, tmp_path, **kw):
    return PermissionEngine(folders=[repo, tmp_path], project_root=tmp_path / "asia", **kw)


def analizar(repo, engine, ask, tmp_path):
    return R.analizar(repo, engine, ask, {"laboratorio_repos": [str(repo)]}, adaptadores=[E.ADAPTADOR],
                      carpeta=tmp_path / "docs")


def test_esta_en_los_adaptadores_y_su_orden_no_parece_un_push(repo, tmp_path):
    assert E.ADAPTADOR in A.ADAPTADORES and not motor(repo, tmp_path)._is_git_push(E.COMANDO)


def test_el_si_de_la_corrida_la_cubre_y_el_informe_dice_lo_que_no_reviso(repo, tmp_path):
    preguntas = []

    informe = analizar(repo, motor(repo, tmp_path), lambda p, d="": preguntas.append((p, d)) or ("sí", "texto"),
                       tmp_path)

    assert informe.estado("exposicion") == A.LIMPIO
    assert len([p for p, _ in preguntas if "analizadores en repo" in p]) == 1
    assert E.COMANDO in preguntas[0][1]
    assert not any(E.COMANDO.split()[0] + " en" in p for p, _ in preguntas[1:])
    assert "No revisé: el historial anterior" in informe.ruta.read_text(encoding="utf-8")


def test_sin_el_si_no_lanza_git(repo, tmp_path, monkeypatch):
    monkeypatch.setattr(E, "auditar", lambda repo: pytest.fail("no debía auditar"))

    informe = analizar(repo, motor(repo, tmp_path), lambda p, d="": ("no", "texto"), tmp_path)

    assert "No corrí nada" in informe.resumen()


def test_una_regla_prohibido_tuya_la_para(repo, tmp_path, monkeypatch):
    monkeypatch.setattr(E, "auditar", lambda repo: pytest.fail("no debía auditar"))
    engine = motor(repo, tmp_path, rules=[Rule("sin-git", PROHIBIDO, "comando", "ejecutar", "git*")])

    informe = analizar(repo, engine, lambda p, d="": ("sí", "texto"), tmp_path)

    assert informe.estado("exposicion") == A.NO_EVALUADO
