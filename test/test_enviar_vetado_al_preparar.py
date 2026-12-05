"""Con el flag, un envío prohibido no llega a ofrecer "confirmar envío"."""
import pytest

from core.actions.confidential import ConfidentialActions
from core.permissions import puente


class Router:
    def __init__(self):
        self.pending_authorization = None

    def prepare_authorization(self):
        self.pending_authorization = ((type("Peticion", (), {"turn": []})(), {}), "gemini")
        return 'Escribe "confirmar envío"'


def preparar(settings, monkeypatch, motivo="No lo hago: lo prohíbe tu regla."):
    vistos = []
    monkeypatch.setattr(puente, "antes", lambda *a, **kw: vistos.append(a) or motivo)
    actions, router = ConfidentialActions(), Router()
    actions.settings, actions.provider_router = settings, router
    return actions.handle_confidential_command("authorize"), router, vistos


def test_con_el_flag_se_niega_al_preparar(monkeypatch):
    respuesta, router, vistos = preparar({"asia_2_0": True}, monkeypatch)

    assert respuesta.startswith("No lo hago") and router.pending_authorization is None
    assert vistos[0][:2] == ("enviar", "gemini")


@pytest.mark.parametrize("settings,motivo", [({}, "No lo hago: x."), ({"asia_2_0": True}, None)])
def test_si_no_queda_pendiente_como_siempre(settings, motivo, monkeypatch):
    respuesta, router, _ = preparar(settings, monkeypatch, motivo)

    assert respuesta == 'Escribe "confirmar envío"' and router.pending_authorization
