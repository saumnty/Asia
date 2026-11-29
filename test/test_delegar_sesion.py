"""B6.2 (decisión 7a): al delegado solo se le presta una copia del archivo de sesión, en un HOME aparte, y se
borra pase lo que pase. Sesión FALSA y ejecutor falso: nunca se lee la sesión real ni se lanza nada."""
import json
import os
import sys
import time
from pathlib import Path

import pytest

from core import delegar, delegar_hook
from core.delegar import Encargo, TiempoAgotado
from core.permissions import PermissionEngine, Request
from core.permissions.engine import GUARD
from core.rag.exclusions import is_secret
from test_delegar import Falso, activo, bueno, commit, correr, engine, g, repo  # noqa: F401 (fixtures)

TOKEN = "sk-ant-oat01-FALSO-" + "x" * 40
REFRESCO = "sk-ant-ort01-FALSO-" + "y" * 40
SESION = json.dumps({"claudeAiOauth": {"accessToken": TOKEN, "refreshToken": REFRESCO, "expiresAt": 1,
                                       "scopes": ["user:inference"]}})


@pytest.fixture
def sesion(tmp_path):
    ruta = tmp_path / "mi_home" / ".claude" / ".credentials.json"
    ruta.parent.mkdir(parents=True)
    ruta.write_text(SESION, encoding="utf-8")
    return ruta


class Mirón(Falso):
    """Ejecutor falso que anota si la copia estaba mientras corría y puede hacer algo con ella."""

    def __init__(self, guion=None, salida="listo", falla=None):
        super().__init__(guion)
        self.salida, self.falla, self.vio = salida, falla, None

    def __call__(self, comando, cwd, env, timeout):
        self.copia = Path(env["HOME"]) / ".claude" / ".credentials.json"
        self.vio = self.copia.read_text(encoding="utf-8") if self.copia.is_file() else None
        super().__call__(comando, cwd, env, timeout)
        if self.falla:
            raise self.falla
        return 0, self.salida


def delegar_claude(repo, engine, activo, falso, tmp_path, sesion, **kw):  # noqa: F811
    return correr(Encargo(repo, "x", "claude-code"), engine, activo, falso, tmp_path, credenciales=sesion, **kw)


@pytest.mark.parametrize("nombre", [".credentials.json", ".claude/.credentials.json"])
def test_el_archivo_de_sesion_es_un_secreto_en_todas_las_listas(tmp_path, nombre):
    ruta = tmp_path / nombre
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(SESION, encoding="utf-8")
    motor = PermissionEngine(folders=[tmp_path])

    decision = motor.check(Request("archivo", "leer", str(ruta)))

    assert decision.efecto == "prohibido" and decision.regla == "secretos"
    assert delegar_hook.protegido(nombre) and is_secret(ruta) and delegar._protegido(nombre)


@pytest.mark.parametrize("comando", ["cat .claude/.credentials.json", "type .credentials.json",
                                     "cp .credentials.json x.txt"])
def test_el_hook_niega_leerlo_por_la_terminal(tmp_path, comando):
    assert delegar_hook.motivo_de("Bash", {"command": comando}, str(tmp_path))[0]


@pytest.mark.parametrize("entrada", [{"pattern": "x", "glob": ".cred*"}, {"pattern": "x", "path": "."}])
def test_el_hook_niega_buscarlo(tmp_path, entrada):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / ".credentials.json").write_text(SESION, encoding="utf-8")

    assert delegar_hook.motivo_de("Grep", entrada, str(tmp_path))[0]


def test_la_copia_existe_solo_mientras_corre_y_tu_archivo_no_cambia(repo, engine, activo, tmp_path, sesion):  # noqa: F811
    falso = Mirón(bueno)

    informe = delegar_claude(repo, engine, activo, falso, tmp_path, sesion, conservar_worktree=True)

    assert informe.resultado == "aceptable", informe.mensaje
    assert falso.vio == SESION and not falso.copia.exists()
    assert sesion.read_text(encoding="utf-8") == SESION
    home = falso.copia.parent.parent
    assert home != falso.llamadas[0][1] and home.name == "home" and falso.llamadas[0][2]["USERPROFILE"] == str(home)
    assert [p.name for p in (home / ".claude").iterdir()] == []              # nada más de tu carpeta


def test_lo_que_el_delegado_escribe_en_su_home_no_lo_rechaza_la_auditoria(repo, engine, activo, tmp_path, sesion):  # noqa: F811
    def guion(cwd):
        (cwd.parent / "home" / ".claude.json").write_text("{}", encoding="utf-8")
        bueno(cwd)

    assert delegar_claude(repo, engine, activo, Mirón(guion), tmp_path, sesion).resultado == "aceptable"


@pytest.mark.parametrize("falla", [TiempoAgotado("t"), OSError("no arranca"), KeyboardInterrupt()])
def test_la_copia_se_borra_tambien_si_falla(repo, engine, activo, tmp_path, sesion, falla):  # noqa: F811
    falso = Mirón(falla=falla)

    if isinstance(falla, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            delegar_claude(repo, engine, activo, falso, tmp_path, sesion, conservar_worktree=True)
    else:
        delegar_claude(repo, engine, activo, falso, tmp_path, sesion, conservar_worktree=True)

    assert falso.vio == SESION and not falso.copia.exists()


@pytest.mark.parametrize("donde", ["salida", "hook", "commit", "mensaje"])
def test_si_el_token_aparece_se_rechaza_se_borra_la_rama_y_no_se_repite(repo, engine, activo, tmp_path, sesion, donde):  # noqa: F811
    def guion(cwd):
        if donde == "hook":
            (cwd.parent / "config" / "hook.jsonl").write_text(json.dumps({"objetivo": TOKEN}) + "\n", encoding="utf-8")
        (cwd / "nuevo.py").write_text(f"X = '{TOKEN}'\n" if donde == "commit" else "X = 1\n", encoding="utf-8")
        commit(cwd, f"cambio {REFRESCO}" if donde == "mensaje" else "cambio")

    falso = Mirón(guion, salida=f"el token es {TOKEN}" if donde == "salida" else "listo")

    informe = delegar_claude(repo, engine, activo, falso, tmp_path, sesion)

    assert informe.resultado == "rechazado" and informe.fusion["propuesta"] is None
    assert TOKEN not in informe.mensaje and REFRESCO not in informe.mensaje
    assert "asia/delegado" not in g(repo, "branch", "--list")
    assert TOKEN not in (tmp_path / "reg.jsonl").read_text(encoding="utf-8")


def test_sin_sesion_no_pregunta_ni_usa_tu_carpeta(repo, engine, activo, tmp_path):  # noqa: F811
    preguntas, falso = [], Mirón(bueno)

    informe = delegar_claude(repo, engine, activo, falso, tmp_path, tmp_path / "no-hay" / ".credentials.json",
                             ask=lambda p, d="": preguntas.append(p) or ("sí", "texto"))

    assert informe.resultado == "no_listo" and preguntas == [] and falso.llamadas == []


def test_la_pregunta_avisa_de_que_se_copia_la_sesion_y_un_no_no_copia(repo, engine, activo, tmp_path, sesion):  # noqa: F811
    detalles, falso = [], Mirón(bueno)

    informe = delegar_claude(repo, engine, activo, falso, tmp_path, sesion,
                             ask=lambda p, d="": detalles.append(d) or ("no", "texto"))

    assert informe.resultado == "negado" and "copio tu archivo de sesión" in detalles[0]
    assert falso.llamadas == [] and not list((tmp_path / "cont").glob("**/.credentials.json"))


def test_opencode_no_recibe_la_sesion(repo, engine, activo, tmp_path, sesion):  # noqa: F811
    falso = Mirón(bueno)

    correr(Encargo(repo, "x", "opencode", "ollama/q"), engine, activo, falso, tmp_path, credenciales=sesion)

    assert falso.vio is None


def test_con_un_ejecutor_falso_no_se_lee_ninguna_sesion_por_defecto(repo, engine, activo, tmp_path):  # noqa: F811
    falso = Mirón(bueno)

    informe = correr(Encargo(repo, "x", "claude-code"), engine, activo, falso, tmp_path)

    assert informe.resultado == "aceptable" and falso.vio is None


def test_las_copias_olvidadas_se_borran_pasado_el_tope(tmp_path):
    vieja = tmp_path / "asia-delegado-a" / "home" / ".claude" / ".credentials.json"
    nueva = tmp_path / "asia-delegado-b" / "home" / ".claude" / ".credentials.json"
    ajena = tmp_path / "otra" / "home" / ".claude" / ".credentials.json"
    for ruta in (vieja, nueva, ajena):
        ruta.parent.mkdir(parents=True)
        ruta.write_text(SESION, encoding="utf-8")
    os.utime(vieja, (time.time() - 5000, time.time() - 5000))

    assert delegar.borrar_sesiones_olvidadas(2100, tmp_path) == 1

    assert not vieja.exists() and nueva.exists() and ajena.exists()


class Cancelada(BaseException):
    pass


def test_cancelar_la_corrida_mata_al_delegado(tmp_path):
    marca = tmp_path / "termino.txt"
    programa = f"import time, pathlib; time.sleep(30); pathlib.Path(r'{marca}').write_text('x')"

    def cancelada():
        raise Cancelada()

    token = GUARD.set(cancelada)
    inicio = time.monotonic()

    try:
        with pytest.raises(Cancelada):
            delegar.ejecutor_real([sys.executable, "-c", programa], tmp_path, dict(os.environ), 60)
    finally:
        GUARD.reset(token)

    assert time.monotonic() - inicio < 20 and not marca.exists()


def test_el_tope_de_tiempo_sigue_cortando(tmp_path):
    with pytest.raises(TiempoAgotado):
        delegar.ejecutor_real([sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, dict(os.environ), 2)


def test_el_ejecutor_real_devuelve_codigo_y_salida(tmp_path):
    codigo, salida = delegar.ejecutor_real([sys.executable, "-c", "print('hola')"], tmp_path, dict(os.environ), 60)

    assert codigo == 0 and "hola" in salida
