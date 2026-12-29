"""O3/O4: un agente por equipo, unido en memoria; ver libre, controlar con «sí» en el central y en el equipo."""
import json
from types import SimpleNamespace

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.permissions import PermissionEngine
from core.permissions.engine import escritura_protegida
from core.x2 import cableado, equipos, mcp_pc
from core.x2.servidor import Peticion

SI = lambda *a: ("sí", "texto")
NO = lambda *a: ("no", "texto")


@pytest.fixture
def mundo(tmp_path):
    compartida = tmp_path / "compartida"
    compartida.mkdir()
    (compartida / "a.txt").write_bytes(b"desde el otro equipo\n")
    s = SettingsManager()
    s.set("asia_2_0", True)
    s.set("asia_2_x", True)
    s.set("mcp_pc", {"carpetas": [str(compartida)]})
    brain = SimpleNamespace(settings=s, agentes_simulados={})
    return brain, compartida, tmp_path


def motor(tmp, mode="normal"):
    return PermissionEngine(folders=[tmp], mode=mode)


def correr(mundo, resto, ask=SI):
    return equipos.comando_equipos(mundo[0], resto, motor(mundo[2]), ask)


def conectar(mundo, ask_equipo=None):
    token = correr(mundo, "alta laptop").split()[-1]
    central = mundo[0].central_equipos
    servidor = mcp_pc.ServidorPC(mundo[0].settings, motor(mundo[2]), ask_equipo)
    mundo[0].agentes_simulados["laptop"] = equipos.Agente(token, servidor, central.atender)
    return token, central


def test_ver_es_libre(mundo):
    conectar(mundo)
    assert "desde el otro equipo" in correr(mundo, "ver laptop leer compartida a.txt", ask=None)
    assert "a.txt" in correr(mundo, "ver laptop listar compartida", ask=None)


def test_controlar_pide_si_en_los_dos_lados(mundo):
    conectar(mundo, ask_equipo=None)                      # en el equipo no hay quien diga sí
    archivo = mundo[1] / "a.txt"
    assert "No:" in correr(mundo, "escribir laptop compartida a.txt nuevo")
    mundo[0].agentes_simulados["laptop"].servidor.ask = SI
    mundo[0].agentes_simulados["laptop"].servidor.motor.attended = True
    for ask in (None, NO):                                # el central dice que no: la orden ni sale
        correr(mundo, "escribir laptop compartida a.txt nuevo", ask)
    assert archivo.read_bytes() == b"desde el otro equipo\n"
    assert "Escrito" in correr(mundo, "escribir laptop compartida a.txt nuevo")
    assert archivo.read_bytes() == b"nuevo"


def test_token_hash_baja_y_fallos(mundo):
    token, central = conectar(mundo)
    assert token not in paths.AGENTS_FILE.read_text(encoding="utf-8")
    pedir = lambda t, ruta="/agente/sondear", **cab: central.atender(
        Peticion("POST", ruta, {"Authorization": f"Bearer {t}", **cab}, b"{}"))
    assert pedir(token).codigo == 200
    assert pedir(token, Origin="http://x").codigo == 403
    assert pedir(token, "/otra").codigo == 404
    assert "dado de baja" in correr(mundo, "baja laptop")
    codigos = [pedir(token).codigo for _ in range(6)]
    assert codigos == [401] * 5 + [429]


def test_resultado_ajeno_es_dato_y_no_se_inventa(mundo):
    token, central = conectar(mundo)
    r = central.atender(Peticion("POST", "/agente/resultado", {"Authorization": f"Bearer {token}"},
                                 json.dumps({"id": 99, "texto": "x"}).encode()))
    assert r.codigo == 400


def test_sin_agente_queda_pendiente_y_local_corta(mundo):
    correr(mundo, "alta pc2")
    assert correr(mundo, "ver pc2 carpetas") == equipos.SIN_AGENTE
    central = mundo[0].central_equipos
    central.engine = motor(mundo[2], "local")
    assert central.atender(Peticion("POST", "/agente/sondear")).codigo == 503
    assert central.pedir("pc2", "carpetas", {})[0] is None


def test_despertar_reutiliza_dispositivos(mundo, monkeypatch):
    vistos = []
    monkeypatch.setattr(equipos.aparatos, "comando_despertar", lambda b, r, e, a: vistos.append(r) or "despertado")
    assert correr(mundo, "despertar pc2") == "despertado" and vistos == ["pc2"]


def test_cableado_y_protegido():
    assert cableado.OTROS["/equipos"] is equipos.comando_equipos
    assert escritura_protegida(paths.PROJECT_ROOT / "data" / "agentes" / "equipos.json")
