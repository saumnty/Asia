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


# --- (2) la guarda de la conversación seguida cubre las frases fijas que cambian algo ---

@pytest.mark.parametrize("frase", ["confirmar cambio", "Confirma el cambio.", "aplicar cambio", "cancelar cambio",
                                   "confirmar ejecución", "cancelar ejecución", "/ayuda", "/buscar algo",
                                   "/conversacion off", "cifra C:\\docs\\a.pdf", "descifra C:\\docs\\a.pdf.asiacif"])
def test_en_la_seguida_no_se_confirma_ni_se_cifra_ni_valen_los_slash(frase):
    from core.brain import Brain, SOLO_LLAMANDO

    brain = Brain.__new__(Brain)
    brain.settings = Settings()
    puente.entrada(puente.SEGUIDA)

    assert brain.process_labeled(frase) == SOLO_LLAMANDO


def test_la_misma_frase_no_se_bloquea_hablandole_a_asia():
    from core.brain import Brain

    assert Brain.cambio_fijo_en_seguida("confirmar cambio") and not Brain.cambio_fijo_en_seguida("qué hora es")


# --- (3) tras un 429 de OpenRouter, se pregunta ANTES de pedir la lista de modelos a la red ---

def _relevo(tmp_path, monkeypatch, respuestas):
    import json

    from core.permissions import PermissionEngine
    from core.x2 import openrouter_real as orr

    pedidos, preguntas = [], []

    def lista_de_red(entorno=None, transporte=None, timeout=30.0):
        pedidos.append(1)
        return ["a/uno:free", "b/dos:free"], "prueba"

    def transporte(url, cabeceras, cuerpo, timeout):
        return 429, b"rate limited"

    def ask(pregunta, detalle):
        preguntas.append(pregunta)
        return next(respuestas), "texto"

    monkeypatch.setattr(orr, "modelos_gratis", lista_de_red)
    ajustes = Settings(asia_2_x=True, proveedores_2x={"openrouter": {"modelo": "a/uno:free"}})
    monkeypatch.setattr(orr, "_modelo_elegido", lambda s: "a/uno:free")
    return orr, pedidos, preguntas, lambda: orr.responder_con_relevo(
        ajustes, PermissionEngine(folders=[tmp_path]), [{"role": "user", "content": "x"}], (), ask,
        {orr.VARIABLE: "clave-de-prueba"}, transporte, orr.Tope(tmp_path / "e.json"))


def test_sin_tu_si_no_se_pide_la_lista_de_modelos_a_la_red(tmp_path, monkeypatch):
    orr, pedidos, preguntas, correr = _relevo(tmp_path, monkeypatch, iter(["sí", "no"]))

    with pytest.raises(orr.Limite429):
        correr()

    assert pedidos == [] and len(preguntas) == 2 and "openrouter" in preguntas[1].lower() and "Envío esto" not in preguntas[1]


def test_con_tu_si_se_pide_la_lista_y_luego_se_pregunta_el_relevo(tmp_path, monkeypatch):
    orr, pedidos, preguntas, correr = _relevo(tmp_path, monkeypatch, iter(["sí", "sí", "no"]))

    r = correr()

    assert pedidos == [1] and len(preguntas) == 3 and not r.enviado
