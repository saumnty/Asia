"""X1: las órdenes de Docker salen aisladas y con el backend simulado no se ejecuta nada."""
from types import SimpleNamespace

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.permissions import PermissionEngine
from core.x2 import cableado, escritorio_aislado as ea

SI = lambda *a: ("sí", "texto")


@pytest.fixture
def brain():
    s = SettingsManager()
    s.set("asia_2_0", True)
    s.set("asia_2_x", True)
    return SimpleNamespace(settings=s, backend_aislado=ea.BackendSimulado())


def correr(brain, resto, tmp_path, ask=SI):
    return ea.comando_aislado(brain, resto, PermissionEngine(folders=[tmp_path]), ask)


def test_ordenes_aisladas(tmp_path):
    ordenes = ea.ordenes_de_arranque(ea.IMAGEN_SIMULADA, ea.RELEVO_SIMULADO, 6080, tmp_path, "/run/x")
    red, escritorio, relevo, _ = ordenes
    assert "--internal" in red
    assert "--publish" not in escritorio and escritorio[escritorio.index("--network") + 1] == ea.RED
    assert relevo[relevo.index("--publish") + 1] == "127.0.0.1:6080:6080"
    for orden in (escritorio, relevo):
        assert orden[orden.index("--user") + 1] == "1000:1000" and orden[orden.index("--cap-drop") + 1] == "ALL"
    plano = " ".join(" ".join(o) for o in ordenes)
    assert "--privileged" not in plano and "docker.sock" not in plano and "--network host" not in plano
    montajes = [escritorio[i + 1] for i, a in enumerate(escritorio) if a == "--mount"]
    assert len(montajes) == 2 and montajes[0].endswith("readonly")


def test_arrancar_pide_si(brain, tmp_path):
    correr(brain, "arrancar", tmp_path, ask=None)
    assert brain.backend_aislado.ordenes == [] and "apagado" in correr(brain, "estado", tmp_path)
    assert correr(brain, "arrancar", tmp_path) == ea.SIMULADO
    assert len(brain.backend_aislado.ordenes) == 4 and "encendido" in correr(brain, "estado", tmp_path)
    correr(brain, "apagar", tmp_path)
    assert brain.backend_aislado.ordenes[-1] == ["docker", "network", "rm", ea.RED]


def test_si_falla_se_deshace(brain, tmp_path):
    ordenes = []
    brain.backend_aislado = SimpleNamespace(simulado=True, correr=lambda o: ordenes.append(o) or o[1] != "run")
    assert "deshice" in correr(brain, "arrancar", tmp_path)
    assert ordenes[-1][1:3] == ["network", "rm"]


def test_un_backend_real_exige_imagenes_fijadas(brain, tmp_path):
    brain.backend_aislado = SimpleNamespace(correr=lambda o: pytest.fail("ejecutó"))
    assert "sha256" in correr(brain, "arrancar", tmp_path)
    brain.settings.set("aislado_2x", {"imagen": "x:latest", "relevo": "y:latest"})
    assert "sha256" in correr(brain, "arrancar", tmp_path)


def test_cableado(brain):
    assert cableado.OTROS["/aislado"] is ea.comando_aislado
