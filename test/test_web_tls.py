"""El transporte real verifica TLS con las raíces de certifi y se identifica con User-Agent. Sin red."""
import ssl
import urllib.request

import certifi
import pytest

from core.web import transporte


def test_el_contexto_verifica_y_usa_certifi(monkeypatch):
    pedidos = []
    real = ssl.create_default_context
    monkeypatch.setattr(ssl, "create_default_context",
                        lambda *a, **k: pedidos.append(k) or real(*a, **k))

    contexto = transporte.contexto_tls()

    assert pedidos == [{"cafile": certifi.where()}]
    assert contexto.verify_mode == ssl.CERT_REQUIRED and contexto.check_hostname


def test_get_manda_user_agent_y_el_contexto(monkeypatch):
    visto = {}

    class Abridor:
        def open(self, peticion, timeout):
            visto["agente"] = peticion.get_header("User-agent")
            raise RuntimeError("sin red")

    monkeypatch.setattr(urllib.request, "build_opener",
                        lambda *manejadores: visto.update(manejadores=manejadores) or Abridor())

    with pytest.raises(transporte.ErrorTransporte):
        transporte.Transporte().get("https://ejemplo.test/")

    assert visto["agente"] == transporte.AGENTE
    https = [m for m in visto["manejadores"] if isinstance(m, urllib.request.HTTPSHandler)]
    assert https and https[0]._context.verify_mode == ssl.CERT_REQUIRED
