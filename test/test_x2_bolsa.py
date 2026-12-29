"""Q: /bolsa solo asesora, con proveedor simulado, tope diario y aviso."""
from datetime import date
from types import SimpleNamespace

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.permissions import PermissionEngine
from core.x2 import bolsa, cableado

SI = lambda *a: ("sí", "texto")


@pytest.fixture
def brain():
    s = SettingsManager()
    s.set("asia_2_0", True)
    s.set("asia_2_x", True)
    return SimpleNamespace(settings=s)


def correr(brain, resto, tmp_path, ask=SI, mode="normal"):
    return bolsa.comando_bolsa(brain, resto, PermissionEngine(folders=[tmp_path], mode=mode), ask)


def test_cotizacion_simulada_con_aviso(brain, tmp_path):
    texto = correr(brain, "aapl", tmp_path, ask=None)          # el simulado no sale a la red: no pregunta
    assert "AAPL" in texto and "SIMULADO" in texto and bolsa.AVISO in texto
    assert correr(brain, "aapl", tmp_path) == texto            # determinista
    assert "MSFT" in correr(brain, "comparar aapl msft", tmp_path)


@pytest.mark.parametrize("orden", ["comprar AAPL", "vende AAPL", "buy AAPL 10", "AAPL sell"])
def test_nunca_compra_ni_vende(brain, tmp_path, orden):
    assert bolsa.NO_OPERA in correr(brain, orden, tmp_path)
    assert not paths.BOLSA_COUNTER_FILE.exists()


@pytest.mark.parametrize("malo", ["../x", "a b c", "comparar AAPL", "AAPL;rm", "http://x.com"])
def test_simbolo_malo(brain, tmp_path, malo):
    assert "Uso:" in correr(brain, malo, tmp_path)


def test_tope_diario_y_contador_roto(brain, tmp_path):
    brain.settings.set("bolsa_2x", {"consultas_dia": 2})
    correr(brain, "AAPL", tmp_path)
    assert "no consulto más" in correr(brain, "comparar AAPL MSFT", tmp_path)     # no caben dos
    correr(brain, "AAPL", tmp_path)
    assert "no consulto más" in correr(brain, "AAPL", tmp_path)
    paths.BOLSA_COUNTER_FILE.write_text("roto", encoding="utf-8")
    assert "no consulto más" in correr(brain, "AAPL", tmp_path)


class Real:
    nombre, red = "falso de red", True

    def __init__(self, precio=10.0):
        self.pedidos, self.precio = [], precio

    def cotizacion(self, simbolo):
        self.pedidos.append(simbolo)
        return bolsa.Cotizacion(simbolo, self.precio, "USD", date.today().isoformat(), (9.0, self.precio), self.nombre)


def test_un_proveedor_de_red_pregunta_y_local_lo_corta(brain, tmp_path):
    brain.proveedor_bolsa = Real()
    correr(brain, "AAPL", tmp_path, ask=None)
    correr(brain, "AAPL", tmp_path, mode="local")
    assert brain.proveedor_bolsa.pedidos == []
    assert "falso de red" in correr(brain, "AAPL", tmp_path)
    assert brain.proveedor_bolsa.pedidos == ["AAPL"]


def test_datos_raros_del_proveedor(brain, tmp_path):
    brain.proveedor_bolsa = Real(precio=float("nan"))
    assert "no cuadran" in correr(brain, "AAPL", tmp_path)


def test_cableado_y_flag(brain):
    assert cableado.OTROS["/bolsa"] is bolsa.comando_bolsa
    brain.settings.set("asia_2_x", False)
    assert cableado.comando(brain, "/bolsa AAPL") is None
