"""Arreglos de la revisión Opus del lote 2.1: la conversación seguida no es «usuario» para envíos externos."""
import pytest

from core import confidential
from core.confidential import OutgoingRequest, check, exportable_en_sesion
from core.permissions import puente
from core.provenance import USUARIO, Fragment


class Settings:
    def __init__(self, **values):
        self.values = {"ollama_host": "http://localhost:11434", **values}

    def get(self, key, default=None):
        return self.values.get(key, default)


@pytest.fixture(autouse=True)
def limpio():
    yield
    puente.entrada("texto")
    exportable_en_sesion(False)


def pedido():
    return OutgoingRequest([{"role": "user", "content": "x"}], [Fragment(USUARIO, "hola")])


@pytest.mark.parametrize("ajustes,sesion", [({}, True), ({"confidential_mode": "abierto"}, False), ({"confidential_mode": "abierto"}, True)])
def test_lo_oido_en_la_seguida_pide_tu_si_aunque_haya_permiso_de_sesion_o_modo_abierto(ajustes, sesion):
    exportable_en_sesion(sesion)
    ajustes = Settings(**ajustes)
    puente.entrada("voz")
    if sesion or ajustes.get("confidential_mode") == "abierto":
        assert check(pedido(), ajustes).allowed            # por voz o texto dirigidos a Asia, sigue igual
    puente.entrada(puente.SEGUIDA)

    decision = check(pedido(), ajustes)

    assert not decision.allowed and "conversación seguida" in decision.reason
    assert check(pedido(), ajustes, authorized=True).allowed     # con tu sí por envío, sí sale


def test_modo_local_sigue_mandando_en_la_seguida():
    puente.entrada(puente.SEGUIDA)
    assert "modo local" in check(pedido(), Settings(confidential_mode="local"), authorized=True).reason
