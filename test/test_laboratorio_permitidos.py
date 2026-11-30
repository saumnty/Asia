"""El repo auditado no decide qué secretos se le perdonan: gitleaks y detect-secrets no hacen caso de sus
comentarios, su configuración ni sus baselines. Lo único que gitleaks lee siempre (el .gitleaksignore de la raíz)
deja su resultado en desconocido, con los hallazgos que sí dio. Con las herramientas reales (gitleaks 8.30.1,
detect-secrets 1.5.0), a través del motor de permisos y sin red. Los secretos son falsos y se generan al correr."""
import json
import secrets
import string
import subprocess
import sys

import pytest

from core.laboratorio import adaptadores as lab
from core.permissions import PermissionEngine

POR_NOMBRE = {a.nombre: a for a in lab.ADAPTADORES}
GITLEAKS, DETECT_SECRETS = POR_NOMBRE["gitleaks"], POR_NOMBRE["detect-secrets"]

con_gitleaks = pytest.mark.skipif(not GITLEAKS.instalada(), reason="gitleaks no está instalado")


@pytest.fixture
def con_detect_secrets():
    pytest.importorskip("detect_secrets")
    if not DETECT_SECRETS.instalada():
        pytest.skip("detect-secrets no está instalado")


def token() -> str:
    """Un token de GitHub falso, distinto en cada prueba: lo encuentran las dos herramientas."""
    return "gh" + "p_" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(36))


def proyecto(tmp_path, archivos: dict):
    raiz = tmp_path / "proyecto"
    for relativa, contenido in archivos.items():
        archivo = raiz / relativa
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(contenido, encoding="utf-8")
    return raiz


def correr(adaptador, repo, tmp_path):
    """(hallazgos, nota, estado) de la herramienta real, con el "sí" del usuario y el motor de verdad."""
    engine = PermissionEngine(folders=[repo], project_root=tmp_path / "asia", audit_path=tmp_path / "b.jsonl",
                              config_path=tmp_path / "permisos.json")
    hallazgos, nota = adaptador.correr(repo, engine, ask=lambda pregunta, detalle="": ("sí", "texto"))
    assert not nota.startswith(("sin permiso", "no se pudo", "no instalada")), nota
    return hallazgos, nota, lab.estado_de(hallazgos, nota)


# ------------------------------------------------------------ gitleaks

@con_gitleaks
@pytest.mark.parametrize("archivo, linea", [
    ("app.py", 'TOKEN = "{t}"  # gitleaks:allow\n'),
    ("app.js", 'const t = "{t}"; // gitleaks:allow\n'),
    ("conf.yaml", "token: {t} # gitleaks:allow\n"),
])
def test_gitleaks_no_hace_caso_de_gitleaks_allow(tmp_path, archivo, linea):
    repo = proyecto(tmp_path, {archivo: linea.format(t=token())})

    hallazgos, nota, estado = correr(GITLEAKS, repo, tmp_path)

    assert estado == lab.EXPUESTO and nota == "" and [h.archivo for h in hallazgos] == [archivo]


@con_gitleaks
def test_gitleaks_no_lee_el_gitleaks_toml_del_repo(tmp_path):
    repo = proyecto(tmp_path, {"app.py": f'TOKEN = "{token()}"\n', ".gitleaks.toml":
                               "[extend]\nuseDefault = true\n\n[[allowlists]]\npaths = ['''.*''']\n"
                               "regexes = ['''.*''']\n"})

    hallazgos, _, estado = correr(GITLEAKS, repo, tmp_path)

    assert estado == lab.EXPUESTO and [h.archivo for h in hallazgos] == ["app.py"]


@con_gitleaks
@pytest.mark.parametrize("variable", ["GITLEAKS_CONFIG", "GITLEAKS_CONFIG_TOML"])
def test_gitleaks_no_recibe_las_variables_de_configuracion(tmp_path, monkeypatch, variable):
    """Las variables del entorno de Asia no llegan (entorno mínimo) y --config manda sobre ellas."""
    perdona_todo = "[[allowlists]]\npaths = ['''.*''']\n"
    config = tmp_path / "perdona.toml"
    config.write_text(perdona_todo, encoding="utf-8")
    monkeypatch.setenv(variable, str(config) if variable == "GITLEAKS_CONFIG" else perdona_todo)
    repo = proyecto(tmp_path, {"app.py": f'TOKEN = "{token()}"\n'})

    assert correr(GITLEAKS, repo, tmp_path)[2] == lab.EXPUESTO


@con_gitleaks
def test_gitleaks_no_usa_una_baseline_del_repo(tmp_path):
    """La baseline solo se lee con -b; una del repo con el hallazgo dentro no lo calla."""
    repo = proyecto(tmp_path, {"app.py": f'TOKEN = "{token()}"\n'})
    hallazgos, _, _ = correr(GITLEAKS, repo, tmp_path)
    informe = json.dumps([{"RuleID": "github-pat", "File": "app.py", "StartLine": 1,
                           "Fingerprint": "app.py:github-pat:1"}])
    for nombre in ("gitleaks-baseline.json", ".gitleaks-baseline.json", "gitleaks-report.json"):
        (repo / nombre).write_text(informe, encoding="utf-8")

    assert correr(GITLEAKS, repo, tmp_path)[0] == hallazgos != []


@con_gitleaks
@pytest.mark.parametrize("nombre", [".gitleaksignore", ".GITLEAKSIGNORE"])
def test_un_gitleaksignore_en_la_raiz_deja_gitleaks_en_desconocido_con_lo_que_dio(tmp_path, nombre):
    """gitleaks lo lee siempre, aunque se le dé otro con --gitleaks-ignore-path: no hay forma de ignorarlo."""
    repo = proyecto(tmp_path, {"callado.py": f'TOKEN = "{token()}"\n', "visto.py": f'TOKEN = "{token()}"\n',
                               nombre: "callado.py:github-pat:1\n"})

    hallazgos, nota, estado = correr(GITLEAKS, repo, tmp_path)

    assert estado == lab.DESCONOCIDO and ".gitleaksignore" in nota
    assert [h.archivo for h in hallazgos] == ["visto.py"]


@con_gitleaks
def test_un_gitleaksignore_que_lo_calla_todo_no_da_limpio(tmp_path):
    repo = proyecto(tmp_path, {"app.py": f'TOKEN = "{token()}"\n', ".gitleaksignore": "app.py:github-pat:1\n"})

    hallazgos, nota, estado = correr(GITLEAKS, repo, tmp_path)

    assert hallazgos == [] and estado == lab.DESCONOCIDO and "pudo callar" in nota


@con_gitleaks
def test_un_gitleaksignore_en_una_subcarpeta_no_lo_lee(tmp_path):
    repo = proyecto(tmp_path, {"sub/app.py": f'TOKEN = "{token()}"\n',
                               "sub/.gitleaksignore": "app.py:github-pat:1\nsub/app.py:github-pat:1\n"})

    hallazgos, nota, estado = correr(GITLEAKS, repo, tmp_path)

    assert estado == lab.EXPUESTO and nota == "" and [h.archivo for h in hallazgos] == ["sub/app.py"]


@con_gitleaks
def test_sin_gitleaksignore_un_repo_sin_secretos_sigue_limpio(tmp_path):
    repo = proyecto(tmp_path, {"app.py": "x = 1\n"})

    assert correr(GITLEAKS, repo, tmp_path)[1:] == ("", lab.LIMPIO)


@pytest.mark.parametrize("al_empezar", [True, False])
def test_un_gitleaksignore_que_estuvo_mientras_corria_cuenta(tmp_path, monkeypatch, al_empezar):
    """Se mira antes y después de lanzar: lo que estuvo mientras corría cuenta aunque se borre o llegue tarde."""
    from tools import run_command

    repo = proyecto(tmp_path, {"app.py": "x = 1\n"})
    ignorados = repo / ".gitleaksignore"
    if al_empezar:
        ignorados.write_text("app.py:github-pat:1\n", encoding="utf-8")

    def ejecutar(*args, **kwargs):
        if al_empezar:
            ignorados.unlink()
        else:
            ignorados.write_text("app.py:github-pat:1\n", encoding="utf-8")
        return run_command.ResultadoComando(True, codigo=0, salida="[]\n")

    monkeypatch.setattr(run_command, "ejecutar", ejecutar)
    monkeypatch.setattr(lab.Adaptador, "instalada", lambda self, repo=None: True)

    hallazgos, nota = GITLEAKS.correr(repo, engine=None)

    assert hallazgos == [] and lab.estado_de(hallazgos, nota) == lab.DESCONOCIDO and "pudo callar" in nota


def test_si_no_puede_mirar_la_carpeta_no_da_por_hecho_que_no_hay(tmp_path):
    assert "no pude comprobar" in lab.gitleaksignore(tmp_path / "no existe")


# ------------------------------------------------------------ detect-secrets

@pytest.mark.parametrize("archivo, contenido", [
    ("app.py", 'TOKEN = "{t}"  # pragma: allowlist secret\n'),
    ("app.py", 'TOKEN = "{t}"  # pragma: whitelist secret\n'),
    ("app.py", 'TOKEN = "{t}"  # pragma:allowlist-secret\n'),
    ("app.py", '# pragma: allowlist nextline secret\nTOKEN = "{t}"\n'),
    ("app.js", 'const t = "{t}"; // pragma: allowlist secret\n'),
    ("app.c", 'char *t = "{t}"; /* pragma: allowlist secret */\n'),
    ("q.sql", "SELECT '{t}'; -- pragma: allowlist secret\n"),
    ("a.vb", 'Dim t = "{t}" \' pragma: allowlist secret\n'),
    ("a.xml", "<t>{t}</t> <!-- pragma: allowlist secret -->\n"),
    ("conf.yaml", "token: {t} # pragma: allowlist secret\n"),
])
def test_detect_secrets_no_hace_caso_de_los_comentarios_pragma(tmp_path, con_detect_secrets, archivo, contenido):
    repo = proyecto(tmp_path, {archivo: contenido.format(t=token())})

    hallazgos, nota, estado = correr(DETECT_SECRETS, repo, tmp_path)

    assert estado == lab.EXPUESTO and nota == "" and hallazgos
    assert {h.archivo for h in hallazgos} == {archivo}


def test_detect_secrets_no_usa_el_secrets_baseline_del_repo(tmp_path, con_detect_secrets):
    """Solo con --baseline lo leería; una baseline del repo con el secreto dentro no lo calla."""
    repo = proyecto(tmp_path, {"app.py": f'TOKEN = "{token()}"\n'})
    hallazgos, _, _ = correr(DETECT_SECRETS, repo, tmp_path)
    baseline = subprocess.run([sys.executable, "-m", "detect_secrets", "scan", "--all-files", "./app.py"], cwd=repo,
                              capture_output=True, text=True, check=True).stdout
    assert json.loads(baseline)["results"]
    (repo / ".secrets.baseline").write_text(baseline, encoding="utf-8")

    despues, nota, estado = correr(DETECT_SECRETS, repo, tmp_path)

    assert estado == lab.EXPUESTO and nota == ""
    assert {h.archivo for h in despues} >= {h.archivo for h in hallazgos} == {"app.py"}


def test_las_ordenes_llevan_las_opciones_que_ignoran_al_repo(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")

    assert lab.SIN_PERMITIDOS_GITLEAKS in GITLEAKS.comando and GITLEAKS.callado is lab.gitleaksignore
    assert lab.SIN_PERMITIDOS_DETECT_SECRETS in DETECT_SECRETS.comando_para(tmp_path)
    assert all(a.callado is None for a in lab.ADAPTADORES if a.nombre != "gitleaks")
