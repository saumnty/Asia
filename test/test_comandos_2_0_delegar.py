"""B6.4: /delegar desde Brain con un delegado falso: pregunta en cada delegación, nunca fusiona y no existe sin el
flag. Sin Claude Code ni red."""
import json

import pytest

from core.commands import unknown_message
from core.permissions import PermissionEngine, Request
from core.session import Session
from test_comandos_2_0_brain import brain, work  # noqa: F401 (fixtures)
from test_confidencial import make_brain
from test_delegar import Falso, bueno, commit, g, repo  # noqa: F401 (fixtures)
from test_sesion_permisos import encender, sin_hilos


@pytest.fixture
def proyecto(repo, brain, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(Session, "user_cwd", repo)
    falso = Falso(bueno)
    brain.delegate_options = {"ejecutor": falso, "contenedor": tmp_path / "cont",
                              "registro": tmp_path / "reg.jsonl"}
    brain.falso = falso
    return brain


@pytest.mark.usefixtures("flag_apagado")
def test_sin_el_flag_no_existe(work):  # noqa: F811
    assert make_brain().process("/delegar haz algo") == unknown_message("/delegar")


def test_pregunta_antes_de_salir_y_con_el_si_solo_propone_la_fusion(proyecto, repo):  # noqa: F811
    antes = g(repo, "rev-parse", "main")

    pregunta = proyecto.process("/delegar crea nuevo.py")

    assert "claude-code" in pregunta and "s/N" in pregunta and proyecto.falso.llamadas == []

    respuesta = proyecto.process("sí")

    assert "No fusiono nada" in respuesta and "git merge --no-ff asia/delegado-" in respuesta
    assert g(repo, "rev-parse", "main") == antes and not (repo / "nuevo.py").exists()
    assert "asia/delegado-" in g(repo, "branch", "--list") and sin_hilos()
    assert proyecto.provider_router.history == [] and proyecto.last_action is None


@pytest.mark.parametrize("respuesta", ["no", "qué hora es"])
def test_sin_un_si_no_sale_nada(proyecto, respuesta):
    proyecto.process("/delegar crea nuevo.py")
    proyecto.process(respuesta)

    assert proyecto.falso.llamadas == [] and proyecto.pending_permiso is None and sin_hilos()


def test_cada_delegacion_vuelve_a_preguntar_aunque_digas_en_esta_sesion(proyecto, tmp_path):
    proyecto.process("/delegar uno")
    proyecto.process("sí en esta sesión")
    proyecto.delegate_options["contenedor"] = tmp_path / "cont2"
    proyecto.falso.guion = lambda cwd: None

    assert "s/N" in proyecto.process("/delegar dos")


def test_en_modo_local_se_niega_sin_preguntar(proyecto):
    encender(confidential_mode="local")

    respuesta = proyecto.process("/delegar crea nuevo.py")

    assert proyecto.falso.llamadas == [] and proyecto.pending_permiso is None and "s/N" not in respuesta


def test_un_repo_con_cambios_no_se_delega(proyecto, repo):  # noqa: F811
    (repo / "sin_commit.txt").write_text("x", encoding="utf-8")

    proyecto.process("/delegar crea nuevo.py")
    respuesta = proyecto.process("sí")

    assert "cambios sin commit" in respuesta and proyecto.falso.llamadas == []


def test_uso(proyecto):
    assert proyecto.process("/delegar").startswith("Uso: /delegar")


@pytest.mark.parametrize("modo", ["normal", "abierto"])
def test_una_regla_libre_no_abre_la_delegacion_externa(tmp_path, modo):
    reglas = tmp_path / "permisos.json"
    reglas.write_text(json.dumps({"reglas": [{"id": "libre", "efecto": "libre", "herramienta": "*", "accion": "*",
                                              "objetivo": "*"}]}), encoding="utf-8")
    motor = PermissionEngine(folders=[tmp_path], config_path=reglas, mode=modo)
    pedido = Request("delegado", "delegar", "claude-code", etiquetas=frozenset({"proyecto"}))

    decision = motor.check(pedido)

    assert decision.efecto == "preguntar"
    assert motor.answer("sí en esta sesión").permitido and motor.grants == []
