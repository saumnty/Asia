"""21-dic · /bots: el envío a la nube cabe en el tope (resumen corto) y el investigador de la ronda 2 no solo coincide ni se calla de más."""
from types import SimpleNamespace

import pytest

from core.permissions import PermissionEngine
from core.x2 import bots_reunion as br, niveles

ON = {"asia_2_x": True}


class Modelo:
    def __init__(self, respuestas=None):
        self.respuestas, self.recibidos = list(respuestas or []), []

    def completar(self, mensajes, **kw):
        self.recibidos.append(mensajes)
        return SimpleNamespace(texto=self.respuestas.pop(0) if self.respuestas else f"Algo útil y distinto, punto {len(self.recibidos)}.")


def si(p, d):
    return "sí", "texto"


@pytest.fixture(autouse=True)
def carpetas(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "CARPETA", tmp_path / "bots")


def test_el_envio_a_la_nube_cabe_en_el_tope_aunque_el_debate_sea_largo():
    largo = "Esto es una frase larga sobre el arranque del programa y sus riesgos. " * 30
    bot = br.ejemplos()[0]
    previos = [("tema (tú)", "t" * 900), ("critico", largo), ("investigador", largo), ("critico", largo)]
    mensajes = br._mensajes_nube(bot, "t" * 900, previos, 2, 2)
    texto = "\n\n".join(m["content"] for m in mensajes)
    assert len(texto) <= niveles.TOPE_PREVIA
    assert "Tema:" in texto and "critico" in texto            # tema + último turno del otro bot
    assert len(niveles.para_enviar(texto)) <= niveles.TOPE_PREVIA
    # el prompt normal del mismo debate no cabría: es la causa del «pasa de 1500»
    normal = "\n\n".join(m["content"] for m in br._mensajes(bot, "t" * 600, previos, 2, 2))
    assert len(normal) > niveles.TOPE_PREVIA


def test_un_bot_en_nube_manda_el_resumen_corto_y_con_dos_bots_tambien():
    vistos = []

    class Escalador:
        nivel2 = None

        def responder(self, tipo, texto, **kw):
            vistos.append(texto)
            return SimpleNamespace(nivel=2, texto="Respuesta con un argumento nuevo y propio de la nube.", motivo="")

    local = Modelo()
    enr = br.Enrutador(local, Escalador(), lambda l: None)
    bots = [SimpleNamespace(nombre="investigador", rol="investigador", instrucciones="x" * 800, nube=True),
            SimpleNamespace(nombre="critico", rol="crítico", instrucciones="y" * 800, nube=True)]
    previos = [("tema (tú)", "tema " * 100)]

    for ronda in (1, 2):
        for b in bots:
            br._turno(enr, b, "tema " * 100, previos, si, ronda, 2)
            previos.append((b.nombre, "Dicho largo con muchas ideas distintas. " * 40))

    assert vistos and all(len(v) <= niveles.TOPE_PREVIA for v in vistos) and not local.recibidos


def test_responder_al_riesgo_con_un_argumento_nuevo_no_se_calla():
    critica = "El riesgo es que el arranque falle si el disco está lleno y nadie lo note a tiempo, porque no hay ningún aviso."
    cita = "Coincido con el crítico en que el arranque falla si el disco está lleno, pero se arregla con un aviso previo que mida el espacio libre."
    modelo = Modelo(["Dato inicial del investigador sobre el tema.", critica, cita, "Cierre."])
    dichos = br.reunion(ON, modelo, br.ejemplos(), "tema", 2, si, lambda l: None)
    assert ("investigador", cita) in dichos


def test_si_solo_coincide_se_le_pide_un_argumento_nuevo_una_vez():
    modelo = Modelo(["Dato inicial.", "El riesgo es que el disco se llene y el arranque falle sin avisar a nadie nunca.",
                     "Coincido con el crítico.", "Propongo medir el espacio libre al iniciar y avisar si queda menos de 1 GB.", "Cierre."])
    dichos = br.reunion(ON, modelo, br.ejemplos(), "tema", 2, si, lambda l: None)
    assert ("investigador", "Propongo medir el espacio libre al iniciar y avisar si queda menos de 1 GB.") in dichos
    assert "argumento NUEVO" in modelo.recibidos[3][1]["content"]


def test_si_insiste_en_coincidir_se_queda_lo_que_dijo_no_se_calla():
    modelo = Modelo(["Dato inicial.", "El riesgo es que el disco se llene y el arranque falle sin avisar a nadie nunca.",
                     "Coincido con el crítico.", "Estoy de acuerdo con el crítico.", "Cierre."])
    dichos = br.reunion(ON, modelo, br.ejemplos(), "tema", 2, si, lambda l: None)
    assert ("investigador", "Coincido con el crítico.") in dichos


def test_la_copia_literal_sigue_detectandose_y_la_cita_con_aporte_no():
    bot = br.ejemplos()[0]
    otro = "Hay que medir el arranque con calma y con datos reales antes de tocar nada del programa."
    assert br.copia_de(otro, [("critico", otro)], bot) == "critico"
    assert br.copia_de(otro + " Además propongo guardar las medidas en un archivo y compararlas cada semana.", [("critico", otro)], bot) == ""
