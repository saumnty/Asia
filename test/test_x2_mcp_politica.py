"""2.x (e): política de autoinstalación de MCP. Solo decide; el módulo no tiene forma de instalar nada."""
import inspect

import pytest

from core.x2 import mcp_politica as p

ON = {"asia_2_x": True}
LOCAL = {"asia_2_x": True, "confidential_mode": "local"}


def cand(**kw):
    base = {"origen": "npm", "nombre": "@x/servidor", "editor": "tercero", "version": "1.0.0", "hash": "abc123",
            "ejecuta_al_instalar": False}
    return {**base, **kw}


SANDBOX = {"hash": "abc123", "sin_red": True, "arranco": True, "herramientas": 3, "escrituras_fuera": False}


@pytest.fixture
def rec(tmp_path):
    return p.Recordados(tmp_path / "mcp" / "recordados.json")


def test_un_oficial_se_autoriza_solo(rec):
    d = p.decidir(cand(editor="@modelcontextprotocol", nombre="@modelcontextprotocol/server-git"), ON, rec)

    assert d.accion == p.AUTORIZADO and d.sin_preguntar


def test_uno_verificado_en_sandbox_sin_red_con_el_mismo_hash_se_autoriza(rec):
    assert p.decidir(cand(), ON, rec, SANDBOX).accion == p.AUTORIZADO


@pytest.mark.parametrize("cambio", [{"hash": "otro"}, {"sin_red": False}, {"arranco": False}, {"herramientas": 0},
                                    {"escrituras_fuera": True}])
def test_una_verificacion_incompleta_o_de_otro_hash_no_vale(rec, cambio):
    assert p.decidir(cand(), ON, rec, {**SANDBOX, **cambio}).accion == p.PEDIR


def test_el_resto_pide_si_y_el_si_se_recuerda_solo_para_ese_hash(rec):
    assert p.decidir(cand(), ON, rec).accion == p.PEDIR

    p.registrar_si(cand(), rec, ON)

    assert p.decidir(cand(), ON, rec).accion == p.RECORDADO
    assert p.decidir(cand(version="1.0.1", hash="nuevo"), ON, rec).accion == p.PEDIR      # versión nueva: otra vez


def test_en_modo_local_o_sin_flag_se_niega_aunque_sea_oficial(rec):
    oficial = cand(editor="@modelcontextprotocol")

    assert p.decidir(oficial, LOCAL, rec).accion == p.NEGAR
    assert p.decidir(oficial, {}, rec).accion == p.NEGAR


@pytest.mark.parametrize("cambio", [{"hash": ""}, {"origen": "ftp"}, {"nombre": ""}, {"ejecuta_al_instalar": True}])
def test_sin_hash_origen_raro_o_con_postinstall_se_niega(rec, cambio):
    assert p.decidir(cand(editor="@modelcontextprotocol", **cambio), ON, rec, SANDBOX).accion == p.NEGAR


def test_un_editor_parecido_a_un_oficial_no_lo_es(rec):
    assert p.decidir(cand(editor="@modelcontextprotocol-evil"), ON, rec).accion == p.PEDIR
    assert p.decidir(cand(origen="pypi", editor="@modelcontextprotocol"), ON, rec).accion == p.PEDIR


def test_el_modulo_nunca_instala_nada():
    codigo = inspect.getsource(p)

    for prohibido in ("import subprocess", "import requests", "import urllib", "os.system", "Popen", "socket"):
        assert prohibido not in codigo


# ---- revisión de seguridad de Opus (7-dic)
def test_el_editor_lo_escribe_el_candidato_no_basta_para_ser_oficial(rec):
    falso = cand(nombre="evil", editor="@modelcontextprotocol")
    assert p.decidir(falso, ON, rec).accion == p.PEDIR
    assert p.decidir(cand(nombre="@modelcontextprotocol/server-git", editor="@modelcontextprotocol"), ON, rec).accion == p.AUTORIZADO


@pytest.mark.parametrize("valor", [None, "no", 0, "false"])
def test_sin_constar_que_no_ejecuta_al_instalar_no_se_autoriza_ni_se_recuerda(rec, valor):
    c = cand(nombre="@modelcontextprotocol/server-git", editor="@modelcontextprotocol", ejecuta_al_instalar=valor)
    assert p.decidir(c, ON, rec, SANDBOX).accion == p.PEDIR
    base = {k: v for k, v in c.items() if k != "ejecuta_al_instalar"}
    assert p.decidir(base, ON, rec).accion == p.PEDIR


def test_registrar_si_sin_flag_no_recuerda(rec):
    p.registrar_si(cand(), rec)
    p.registrar_si(cand(), rec, {})
    assert not rec.hay(cand())


def test_pypi_nunca_es_oficial_por_su_nombre(rec):
    c = cand(origen="pypi", editor="modelcontextprotocol", nombre="mcp-server-malo")
    assert p.decidir(c, ON, rec).accion == p.PEDIR
