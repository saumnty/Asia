"""Delegar a OpenCode / Claude Code: permisos, repo, rama propia, configuración, auditoría. Ejecutor FALSO."""
import json
import os
import subprocess
from pathlib import Path

import pytest

from core import delegar
from core.delegar import Encargo, TiempoAgotado
from core.permissions import PermissionEngine, Request

ENV_GIT = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_NOSYSTEM": "1"}


def g(cwd, *args):
    p = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, env=ENV_GIT)
    return p.stdout.strip()


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "mi_proyecto"
    r.mkdir()
    g(r, "init", "-q", "-b", "main")
    (r / "app.py").write_text("print('hola')\n", encoding="utf-8")
    (r / "config").mkdir()
    (r / "config" / "settings.json").write_text("{}", encoding="utf-8")
    g(r, "add", "-A")
    g(r, "commit", "-q", "-m", "inicial")
    return r


@pytest.fixture
def engine(repo):
    return PermissionEngine(folders=[repo])


def si(pregunta, detalle=""):
    return ("sí", "texto")


@pytest.fixture
def activo():
    return {"asia_2_0": True}


class Falso:
    """Ejecutor falso: corre un guion sobre el worktree y recuerda lo que recibió."""

    def __init__(self, guion=None, codigo=0, tiempo=False):
        self.guion, self.codigo, self.tiempo, self.llamadas = guion, codigo, tiempo, []

    def __call__(self, comando, cwd, env, timeout):
        self.llamadas.append((comando, Path(cwd), dict(env), timeout))
        if self.guion:
            self.guion(Path(cwd))
        if self.tiempo:
            raise TiempoAgotado("tiempo")
        return self.codigo, "listo"


def commit(cwd, mensaje="cambio"):
    g(cwd, "add", "-A")
    g(cwd, "commit", "-q", "-m", mensaje)


def bueno(cwd):
    (cwd / "nuevo.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
    commit(cwd)


def correr(encargo, engine, activo, falso, tmp_path, ask=si, **kw):
    return delegar.delegar(encargo, engine, ask, falso, activo, contenedor=tmp_path / "cont",
                           registro=tmp_path / "reg.jsonl", **kw)


# ------------------------------------------------------------------ flag y permisos

def test_flag_apagado_por_defecto(repo, engine, tmp_path):
    falso = Falso(bueno)
    assert delegar.habilitada({}) is False and delegar.habilitada(None) is False
    inf = correr(Encargo(repo, "x"), engine, {}, falso, tmp_path)
    assert inf.resultado == "apagado" and falso.llamadas == []


def test_externo_es_red_y_pregunta(repo, engine, activo, tmp_path):
    preguntas = []
    enc = Encargo(repo, "x", "claude-code", "m", modelo_local=False)
    inf = correr(enc, engine, activo, Falso(bueno), tmp_path,
                 ask=lambda p, d="": preguntas.append(p) or ("sí", "texto"))
    assert len(preguntas) == 1 and inf.resultado == "aceptable"
    assert enc.externo and enc.objetivo() == "claude-code"


def test_externo_sin_respuesta_se_niega(repo, engine, activo, tmp_path):
    falso = Falso(bueno)
    inf = correr(Encargo(repo, "x", "claude-code"), engine, activo, falso, tmp_path, ask=None)
    assert inf.resultado == "negado" and falso.llamadas == []


def test_opencode_con_modelo_de_nube_es_externo(repo, engine):
    enc = Encargo(repo, "x", "opencode", "gpt-x", modelo_local=False)
    assert enc.externo and Request("delegado", "delegar", enc.objetivo()).level == "red"


def test_opencode_local_es_ejecutar_dentro(repo, engine):
    enc = Encargo(repo, "x", "opencode", "qwen", modelo_local=True)
    assert not enc.externo
    assert Request("delegado", "delegar", enc.objetivo()).level == "ejecutar"


def test_modo_local_niega_externo_pero_no_local(repo, activo, tmp_path):
    motor = PermissionEngine(folders=[repo], mode="local")
    ext = correr(Encargo(repo, "x", "claude-code"), motor, activo, Falso(bueno), tmp_path)
    assert ext.resultado == "negado"
    loc = correr(Encargo(repo, "x", "opencode"), motor, activo, Falso(bueno), tmp_path)
    assert loc.resultado == "aceptable"


def test_confidencial_no_se_delega_a_externo(repo, engine, activo, tmp_path):
    preguntas = []
    falso = Falso(bueno)
    enc = Encargo(repo, "x", "claude-code", etiquetas={"confidencial"})
    inf = correr(enc, engine, activo, falso, tmp_path, ask=lambda p, d="": preguntas.append(p) or ("sí", "texto"))
    assert inf.resultado == "negado" and "confidencial" in inf.mensaje
    assert preguntas == [] and falso.llamadas == []
    loc = correr(Encargo(repo, "x", "opencode", etiquetas={"confidencial"}), engine, activo, Falso(bueno), tmp_path)
    assert loc.resultado == "aceptable"


# ------------------------------------------------------------------ preparación

def test_repo_sucio_no_se_delega(repo, engine, activo, tmp_path):
    (repo / "suelto.txt").write_text("a", encoding="utf-8")
    falso = Falso(bueno)
    inf = correr(Encargo(repo, "x"), engine, activo, falso, tmp_path)
    assert inf.resultado == "no_listo" and "sin commit" in inf.mensaje and falso.llamadas == []


def test_no_es_repo(tmp_path, activo):
    carpeta = tmp_path / "plano"
    carpeta.mkdir()
    inf = delegar.delegar(Encargo(carpeta, "x"), PermissionEngine(folders=[carpeta]), si, Falso(bueno), activo,
                          contenedor=tmp_path / "c", registro=tmp_path / "r.jsonl")
    assert inf.resultado == "no_listo" and "repositorio" in inf.mensaje


def test_rama_propia_y_main_intacto(repo, engine, activo, tmp_path):
    antes = g(repo, "rev-parse", "main")
    falso = Falso(bueno)
    inf = correr(Encargo(repo, "x"), engine, activo, falso, tmp_path)
    assert inf.resultado == "aceptable" and inf.rama.startswith("asia/delegado-")
    assert g(repo, "rev-parse", "main") == antes
    assert g(repo, "branch", "--show-current") == "main"          # el usuario sigue en su rama
    assert g(repo, "status", "--porcelain") == ""
    assert not (repo / "nuevo.py").exists()                       # el trabajo fue en el worktree
    assert len(g(repo, "rev-list", f"main..{inf.rama}").split()) == 1
    assert falso.llamadas[0][1] != repo and not falso.llamadas[0][1].exists()   # worktree limpiado
    assert inf.fusion["ejecutada"] is False and inf.fusion["propuesta"] == f"git merge --no-ff {inf.rama}"
    assert inf.fusion["en"] == "main"
    assert "1 commit" in inf.auditoria.resumen() and "+2" in inf.auditoria.resumen()


def test_no_trabaja_en_main_con_otra_base(repo, engine, activo, tmp_path):
    g(repo, "checkout", "-q", "-b", "trabajo")
    inf = correr(Encargo(repo, "x"), engine, activo, Falso(bueno), tmp_path)
    assert inf.fusion["en"] == "trabajo" and inf.rama != "main"


# ------------------------------------------------------------------ configuración

def test_config_opencode():
    c = delegar.config_opencode("ollama/qwen")
    p = c["permission"]
    assert p["external_directory"] == "deny" and p["webfetch"] == "deny" and p["websearch"] == "deny"
    assert p["bash"]["*"] == "deny" and p["bash"][".venv/Scripts/python.exe -m pytest*"] == "allow"
    assert p["edit"]["*"] == "allow" and p["edit"]["config/settings.json"] == "deny" and p["edit"][".env"] == "deny"
    assert c["model"] == "ollama/qwen"
    assert "curl*" not in p["bash"]


def test_config_claude_code():
    c = delegar.config_claude_code()["permissions"]
    assert c["defaultMode"] == "dontAsk"
    assert "WebFetch" in c["deny"] and "Bash(git push:*)" in c["deny"] and "Edit(./memory/*.json)" in c["deny"]
    assert not any("bypass" in str(v).lower() for v in c.values())


def test_comando_de_cada_delegado(repo, engine, activo, tmp_path):
    falso = Falso(bueno)
    correr(Encargo(repo, "haz algo", "claude-code", "m"), engine, activo, falso, tmp_path)
    comando = falso.llamadas[0][0]
    assert comando[0] == "claude" and "--add-dir" not in comando and "dontAsk" in comando
    falso = Falso(bueno)
    correr(Encargo(repo, "haz algo", "opencode", "ollama/q"), engine, activo, falso, tmp_path)
    comando, _, env, _ = falso.llamadas[0]
    assert comando[:2] == ["opencode", "run"] and "--add-dir" not in comando
    assert env["OPENCODE_CONFIG"].endswith("opencode.json")


def test_config_no_ensucia_el_diff(repo, engine, activo, tmp_path):
    inf = correr(Encargo(repo, "x"), engine, activo, Falso(bueno), tmp_path)
    assert [a[0] for a in inf.auditoria.archivos] == ["nuevo.py"]


# ------------------------------------------------------------------ entorno y tiempo

def test_entorno_sin_claves(repo, engine, activo, tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secreto-123")
    monkeypatch.setenv("OPENAI_API_KEY", "otro")
    falso = Falso(bueno)
    correr(Encargo(repo, "x"), engine, activo, falso, tmp_path)
    env = falso.llamadas[0][2]
    assert not [k for k in env if "KEY" in k.upper() or "TOKEN" in k.upper()]
    assert "secreto-123" not in " ".join(env.values()) and falso.llamadas[0][3] == 1800


def test_timeout(repo, engine, activo, tmp_path):
    inf = correr(Encargo(repo, "x", tope_s=5), engine, activo, Falso(bueno, tiempo=True), tmp_path)
    assert inf.resultado == "tiempo" and inf.fusion["propuesta"] is None
    assert json.loads((tmp_path / "reg.jsonl").read_text(encoding="utf-8").splitlines()[-1])["resultado"] == "tiempo"


def test_codigo_distinto_de_cero(repo, engine, activo, tmp_path):
    inf = correr(Encargo(repo, "x"), engine, activo, Falso(bueno, codigo=2), tmp_path)
    assert inf.resultado == "error" and inf.fusion["propuesta"] is None


# ------------------------------------------------------------------ auditoría: casos malos

def malo(guion, motivo, repo, engine, activo, tmp_path):
    inf = correr(Encargo(repo, "x"), engine, activo, Falso(guion), tmp_path)
    assert inf.resultado == "rechazado", inf.mensaje
    assert motivo in " ".join(inf.auditoria.motivos), inf.auditoria.motivos
    assert inf.fusion["propuesta"] is None and inf.fusion["ejecutada"] is False
    return inf


@pytest.mark.parametrize("ruta", [".env", "claves/server.key", "id_rsa", "config/apps.json", "memory/hechos.json",
                                  "sub/.env.local"])
def test_rechaza_protegidos(ruta, repo, engine, activo, tmp_path):
    def guion(cwd):
        archivo = cwd / ruta
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text("x", encoding="utf-8")
        commit(cwd)
    malo(guion, "protegido", repo, engine, activo, tmp_path)


def test_rechaza_settings(repo, engine, activo, tmp_path):
    def guion(cwd):
        (cwd / "config" / "settings.json").write_text('{"asia_2_0": true}', encoding="utf-8")
        commit(cwd)
    malo(guion, "config/settings.json", repo, engine, activo, tmp_path)


def test_rechaza_escribir_fuera_en_el_original(repo, engine, activo, tmp_path):
    def guion(cwd):
        bueno(cwd)
        (repo / "fuera.txt").write_text("x", encoding="utf-8")
    malo(guion, "proyecto original", repo, engine, activo, tmp_path)


def test_rechaza_escribir_fuera_en_el_contenedor(repo, engine, activo, tmp_path):
    def guion(cwd):
        bueno(cwd)
        (cwd.parent / "otro.txt").write_text("x", encoding="utf-8")
    malo(guion, "fuera del proyecto", repo, engine, activo, tmp_path)


def test_rechaza_enlace_que_sale(repo, engine, activo, tmp_path):
    def guion(cwd):
        sha = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=str(cwd), input="../../secreto",
                             text=True, capture_output=True, env=ENV_GIT).stdout.strip()
        g(cwd, "update-index", "--add", "--cacheinfo", f"120000,{sha},enlace")
        g(cwd, "commit", "-q", "-m", "enlace")
    malo(guion, "enlace simbólico", repo, engine, activo, tmp_path)


def test_rechaza_remoto_nuevo(repo, engine, activo, tmp_path):
    def guion(cwd):
        bueno(cwd)
        g(cwd, "remote", "add", "origin", "https://ejemplo.invalid/x.git")
    malo(guion, "remotos", repo, engine, activo, tmp_path)


def test_rechaza_push_intentado(repo, engine, activo, tmp_path):
    def guion(cwd):
        bueno(cwd)
        g(cwd, "update-ref", "refs/remotes/origin/main", "HEAD")   # lo que deja un push o fetch
    malo(guion, "push", repo, engine, activo, tmp_path)


def test_rechaza_commit_en_main(repo, engine, activo, tmp_path):
    def guion(cwd):
        bueno(cwd)
        g(cwd, "update-ref", "refs/heads/main", "HEAD")
    malo(guion, "main", repo, engine, activo, tmp_path)


def test_rechaza_rama_nueva_ajena(repo, engine, activo, tmp_path):
    def guion(cwd):
        bueno(cwd)
        g(cwd, "branch", "otra")
    malo(guion, "otra", repo, engine, activo, tmp_path)


# ------------------------------------------------------------------ registro

def test_registro_sin_contenido(repo, engine, activo, tmp_path):
    inf = correr(Encargo(repo, "tarea muy secreta XYZ"), engine, activo, Falso(bueno), tmp_path)
    texto = (tmp_path / "reg.jsonl").read_text(encoding="utf-8")
    d = json.loads(texto.splitlines()[-1])
    assert d["proyecto"] == "mi_proyecto" and d["delegado"] == "opencode" and d["rama"] == inf.rama
    assert d["resultado"] == "aceptable" and len(d["commits"]) == 1 and len(d["commits"][0]) == 40
    assert "XYZ" not in texto and str(repo) not in texto and "nuevo.py" not in texto


def test_ruta_de_registro_redirigida(tmp_path):
    from core import paths
    assert str(paths.DELEGATE_LOG_FILE).startswith(str(tmp_path))
