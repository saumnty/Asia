"""Segunda revisión de Opus (arreglos de R1/R2, R3, R7 y R8). Cada prueba reproduce un hallazgo. Carpetas
temporales, sin red y sin Claude Code."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from core import delegar, formatos, paths
from core.laboratorio import adaptadores as A
from core.laboratorio import exposicion as E
from core.permissions import PermissionEngine, Request
from core.permissions.rules import LIBRE, Rule
from test_delegar_sesion import casa, intacta, sesion, union  # noqa: F401 (fixtures)
from test_formatos import hacer_pdf
from test_laboratorio_exposicion import commit, git, repo, subido  # noqa: F401 (fixtures)

solo_windows = pytest.mark.skipif(os.name != "nt", reason="el caso es de Windows")
SI = lambda pregunta, detalle="": ("sí", "texto")
TODO_LIBRE = [Rule("todo", LIBRE, "*", "*", "*", "regla del usuario")]


def motor(raiz):
    return PermissionEngine(folders=[raiz], project_root=raiz, rules=list(TODO_LIBRE))


# ------------------------------------------------------------ 1: "escribir" sobre la carpeta que los contiene


@pytest.mark.parametrize("carpeta", ["logs", "data", "data/programacion", "."])
@pytest.mark.parametrize("herramienta, accion", [("mcp:fs", "escribir"), ("archivo", "escribir"),
                                                 ("archivo", "anexar"), ("mcp:fs", "mover")])
def test_escribir_la_carpeta_contenedora_tampoco(tmp_path, carpeta, herramienta, accion):
    resultado = motor(tmp_path).authorize(Request(herramienta, accion, str(tmp_path / carpeta)), SI)

    assert not resultado.permitido and resultado.decision.regla == "protegido"


@pytest.mark.parametrize("accion", ["summarize_and_save_project", "update_project_memory", "index_project_rag",
                                    "add_source"])
def test_las_acciones_de_1_0_sobre_la_carpeta_del_proyecto_siguen_igual(tmp_path, accion):
    assert motor(tmp_path).check(Request("asia", accion, str(tmp_path))).regla != "protegido"


def test_crear_una_carpeta_y_escribir_otras_siguen_igual(tmp_path):
    for accion, ruta in (("crear", "logs"), ("escribir", "docs"), ("escribir", "logs/otro.log")):
        assert motor(tmp_path).check(Request("archivo", accion, str(tmp_path / ruta))).regla != "protegido"


# ------------------------------------------------------------ 4: la carpeta que contiene la sesión del delegado


@pytest.mark.parametrize("accion", ["borrar", "mover", "escribir"])
@pytest.mark.parametrize("subir", [1, 2])
def test_ni_mover_ni_borrar_lo_que_contiene_la_sesion(tmp_path, monkeypatch, accion, subir):
    suya = tmp_path / "local" / "Asia" / "delegado" / "claude-code"
    suya.mkdir(parents=True)
    monkeypatch.setattr(paths, "DELEGATE_SESSION_DIR", suya)
    motor_ = PermissionEngine(folders=[tmp_path], project_root=tmp_path / "asia", rules=list(TODO_LIBRE))

    resultado = motor_.authorize(Request("archivo", accion, str(suya.parents[subir - 1])), SI)

    assert not resultado.permitido and resultado.decision.regla == "protegido"


# ------------------------------------------------------------ 5: enlaces duros a lo protegido


@pytest.mark.parametrize("protegido", ["logs/gastos.jsonl", "data/programacion/programados.json",
                                       "config/settings.json"])
def test_un_enlace_duro_a_un_protegido_no_se_escribe(tmp_path, protegido):
    original = tmp_path / protegido
    original.parent.mkdir(parents=True)
    original.write_text("{}", encoding="utf-8")
    os.link(original, tmp_path / "otro.txt")

    for accion in ("escribir", "anexar", "borrar"):
        decision = motor(tmp_path).check(Request("archivo", accion, "otro.txt"))
        assert decision.regla == "protegido", accion


def test_un_enlace_duro_entre_archivos_normales_no_importa(tmp_path):
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    os.link(tmp_path / "a.txt", tmp_path / "b.txt")

    assert motor(tmp_path).check(Request("archivo", "escribir", "b.txt")).regla != "protegido"


# ------------------------------------------------------------ 2: la configuración de git de la auditoría


@pytest.fixture
def vigia(monkeypatch):
    """Anota cada git lanzado: (orden, entorno)."""
    vistas, original = [], subprocess.run

    def espiar(orden, **kw):
        vistas.append((orden, kw.get("env")))
        return original(orden, **kw)

    monkeypatch.setattr(E.subprocess, "run", espiar)
    return vistas


def abre_el_repo(orden, env):
    return "GIT_DIR" in env


def con_config(repo, texto):
    with open(repo / ".git" / "config", "a", encoding="utf-8", newline="\n") as f:
        f.write(texto)


@pytest.mark.parametrize("texto", [
    "[core]\n\texcludesfile = /\\\\servidor\\\\recurso\\\\x\n",     # /\servidor\recurso\x
    "[core]\n\texcludesfile = \\\\/servidor/x\n",                   # \/servidor/x
    '[core]\n\texcludesfile = "/"/servidor/x\n',                    # comillas en medio
    "[core]\n\texcludesfile = \\\n//servidor/x\n",                  # línea partida
    "[mailmap]\n\tfile = //servidor/x\n",
    "[diff]\n\torderfile = //servidor/x\n",
    "[core]\n\thookspath = :(optional)//servidor/x\n",
])
def test_una_ruta_de_red_escrita_como_sea_no_abre_el_repo(repo, vigia, texto):
    con_config(repo, texto)
    vigia.clear()

    hallazgos, nota, _ = E.auditar(repo)

    assert hallazgos == [] and "ruta de red" in nota and A.estado_de(hallazgos, nota) == A.NO_EVALUADO
    assert vigia and not any(abre_el_repo(*v) for v in vigia)
    assert all("--no-includes" in orden and "--file" in orden for orden, _ in vigia)


def test_una_url_remota_normal_no_estorba(repo):
    con_config(repo, '[remote "origin"]\n\turl = https://ejemplo.invalid/x.git\n')

    assert E.auditar(repo)[1] == ""


def test_una_configuracion_que_git_no_entiende_no_se_audita(repo, vigia):
    con_config(repo, "[esto no es\n")
    vigia.clear()

    assert "no pude leer su configuración" in E.auditar(repo)[1]
    assert not any(abre_el_repo(*v) for v in vigia)


@pytest.mark.parametrize("destino", ["/\\servidor\\x", "\\/servidor/x", "//servidor/x"])
def test_un_gitdir_o_commondir_de_red_con_barras_mezcladas(repo, tmp_path, destino):
    (repo / ".git" / "commondir").write_text(destino + "\n", encoding="utf-8")
    assert "ruta de red" in E.configuracion_peligrosa(repo)

    enlazado = tmp_path / "enlazado"
    enlazado.mkdir()
    (enlazado / ".git").write_text(f"gitdir: {destino}\n", encoding="utf-8")
    assert "ruta de red" in E.configuracion_peligrosa(enlazado)


def test_una_subcarpeta_no_abre_el_repo_de_arriba(repo, monkeypatch):
    hija = repo / "hija"
    hija.mkdir()
    con_config(repo, "[include]\n\tpath = otra\n")
    monkeypatch.setattr(E.subprocess, "run", lambda *a, **k: pytest.fail("no debía lanzar git"))

    assert "no es la raíz" in E.auditar(hija)[1]


def test_git_solo_abre_el_repo_auditado(repo, vigia):
    vigia.clear()

    E.auditar(repo)

    abiertas = [env for orden, env in vigia if abre_el_repo(orden, env)]
    assert abiertas and all(Path(e["GIT_DIR"]) == repo.resolve() / ".git" for e in abiertas)
    assert all(Path(e["GIT_CEILING_DIRECTORIES"]) == repo.resolve().parent for e in abiertas)


def test_un_arbol_de_trabajo_enlazado_se_sigue_auditando(repo, tmp_path):
    otro = tmp_path / "arbol"
    git(repo, "worktree", "add", "-q", "-b", "otra", str(otro))

    hallazgos, nota, _ = E.auditar(otro)

    assert (hallazgos, nota) == ([], "")


# ------------------------------------------------------------ 3, 6, 7 y 9: la sesión del delegado


@pytest.mark.parametrize("cual", [".", ".claude"])
def test_limpiar_no_borra_nada_si_su_carpeta_es_un_enlace(tmp_path, casa, cual):
    (casa / ".claude" / "settings.json").write_text("tuyo", encoding="utf-8")
    home = tmp_path.resolve() / "suya"
    union(home if cual == "." else home / ".claude", casa if cual == "." else casa / ".claude")

    with pytest.raises(delegar.DelegacionError, match="enlace"):
        delegar.limpiar_sesion(home)

    assert intacta(casa) and (casa / ".claude" / "settings.json").read_text(encoding="utf-8") == "tuyo"


def test_si_cambia_por_un_enlace_antes_de_empezar_no_se_toca_nada(tmp_path, casa, sesion):
    (casa / ".claude" / "settings.json").write_text("tuyo", encoding="utf-8")
    home = delegar.carpeta_de_sesion(sesion)          # comprobada antes de preguntar
    shutil.rmtree(home / ".claude")
    union(home / ".claude", casa / ".claude")         # cambiada mientras esperaba el "sí"

    with pytest.raises(delegar.DelegacionError, match="enlace"):
        with delegar.sesion_propia(home):
            pytest.fail("no debía entrar")

    assert intacta(casa) and (casa / ".claude" / "settings.json").is_file()


def test_claude_json_se_reescribe_con_un_archivo_nuevo_no_encima(sesion):
    estado = sesion / ".claude" / ".claude.json"
    estado.write_text(json.dumps({"mcpServers": {"x": {}}, "otra": 1}), encoding="utf-8")
    antes = estado.stat().st_ino

    delegar.limpiar_sesion(delegar.carpeta_de_sesion(sesion))

    assert json.loads(estado.read_text(encoding="utf-8")) == {"otra": 1} and estado.stat().st_ino != antes


def test_iniciar_sesion_limpia_los_restos_antes_de_abrir(monkeypatch):
    from test_check_delegar import check_delegar

    monkeypatch.setattr(check_delegar.delegar, "ejecutable_de", lambda *args: "C:/x/claude.exe")
    config = paths.DELEGATE_SESSION_DIR / ".claude"
    config.mkdir(parents=True)
    for nombre in ("settings.json", "CLAUDE.md", ".credentials.json"):
        (config / nombre).write_text("{}", encoding="utf-8")
    vistos = []

    def lanzar(comando, cwd, env, check):
        vistos.extend(sorted(p.name for p in config.iterdir()))

    assert check_delegar.iniciar_sesion({}, lanzar) == 0
    assert vistos == [".credentials.json"]


@solo_windows
def test_las_rutas_negadas_van_tambien_en_la_forma_posix(tmp_path):
    negadas = delegar.config_claude_code(tmp_path)["permissions"]["deny"]

    for carpeta in (tmp_path, paths.DELEGATE_SESSION_DIR):
        ruta = Path(carpeta).resolve().as_posix()
        for raiz in (f"//{ruta}", f"//{ruta[0].lower()}{ruta[2:]}"):
            assert {f"{h}({raiz}/**)" for h in ("Read", "Edit", "Write")} <= set(negadas)


# ------------------------------------------------------------ 8: memoria del lector de PDF

GLOTON = """x = bytearray(600 * 1024 * 1024)
print('{"cifrado": false, "paginas": ["ASIGNADO"], "total": 1, "titulo": ""}')
"""


@solo_windows
def test_el_lector_de_pdf_tiene_tope_de_memoria(tmp_path, monkeypatch):
    lector = tmp_path / "lector_gloton.py"
    lector.write_text(GLOTON, encoding="utf-8")
    monkeypatch.setattr(formatos, "LECTOR_PDF", lector)
    monkeypatch.setattr(formatos, "pdf_disponible", lambda: "pypdf")
    monkeypatch.setattr(formatos, "PDF_MEMORIA_MB", 200)

    doc = formatos.leer_documento(hacer_pdf(tmp_path / "a.pdf"))

    assert "ASIGNADO" not in doc.texto and any("lector de PDF terminó" in a or "no se pudo" in a for a in doc.avisos)


def test_el_tope_de_memoria_de_fabrica():
    assert formatos.PDF_MEMORIA_MB == 512
