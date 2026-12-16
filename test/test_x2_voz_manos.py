"""2.x simulado: pulsar-y-hablar y conversación seguida con una sesión de voz falsa."""
from types import SimpleNamespace

import pytest

from core.x2 import voz_manos


NADA = lambda: False             # sin confirmaciones pendientes


class Sesion:
    def __init__(self, *frases):
        self.config = {"silence_ms": 800, "start_timeout_s": 5}
        self.frases, self.vistas, self.paradas = list(frases), [], []

    def listen(self, stop_requested=lambda: False):
        self.vistas.append(dict(self.config))
        self.paradas.append(stop_requested())
        return SimpleNamespace(text=self.frases.pop(0) if self.frases else "")

    def wait_reading(self):
        pass


def test_sin_la_tecla_no_abre_el_microfono():
    sesion = Sesion("hola")

    assert voz_manos.pulsar_y_hablar(sesion, lambda: False, espera=0.01) is None and not sesion.vistas


def test_con_la_tecla_una_pausa_no_corta_y_al_soltar_para():
    sesion, estados = Sesion("abre chrome"), iter([True] * 40 + [False])

    class Larga(Sesion):
        def listen(self, stop_requested=lambda: False):
            self.vistas.append(dict(self.config))
            self.paradas = [stop_requested() for _ in range(60)]
            return SimpleNamespace(text=self.frases.pop(0))

    sesion = Larga("abre chrome")
    oido = voz_manos.pulsar_y_hablar(sesion, lambda: next(estados, False))

    assert oido.text == "abre chrome"
    assert not any(sesion.paradas[:40]) and sesion.paradas[-1]        # no corta con la tecla; corta al soltarla
    assert sesion.vistas[0]["silence_ms"] == voz_manos.SIN_FIN_MS and sesion.config["silence_ms"] == 800


def test_una_tecla_que_parpadea_al_empezar_no_deja_la_escucha_vacia():
    # El vigía vio la pulsación, pero el primer sondeo cae en un hueco: antes devolvía None sin grabar nada.
    pasos = iter([False, False, True, False, True] + [True] * 30)
    sesion = Sesion("abre chrome")

    oido = voz_manos.pulsar_y_hablar(sesion, lambda: next(pasos, False), espera=1.0, dormir=lambda s: None)

    assert oido.text == "abre chrome" and len(sesion.vistas) == 1


def test_un_parpadeo_en_mitad_no_corta_pero_soltarla_si():
    pasos = iter([True] * 20 + [False] + [True] * 5 + [False] * 5)
    parar = voz_manos.soltada(lambda: next(pasos, False))
    cortes = [parar() for _ in range(31)]

    assert not any(cortes[:25]) and cortes[-1]                         # el hueco de un sondeo no corta


def test_vaciar_teclado_tira_la_repeticion_acumulada(monkeypatch):
    import sys
    from types import ModuleType

    teclas = list("\x00\x00\x00 ")
    falso = ModuleType("msvcrt")
    falso.kbhit, falso.getwch = lambda: bool(teclas), lambda: teclas.pop(0)
    monkeypatch.setitem(sys.modules, "msvcrt", falso)

    assert voz_manos.vaciar_teclado() == 4 and not teclas


def test_sigue_hasta_el_silencio():
    sesion, dichas = Sesion("qué hora es", "y mañana"), []

    assert voz_manos.conversacion_seguida(sesion, dichas.append, NADA) == 2 and dichas == ["qué hora es", "y mañana"]
    assert sesion.vistas[0]["start_timeout_s"] == voz_manos.ESPERA_S and sesion.config["start_timeout_s"] == 5


def test_una_despedida_termina():
    dichas = []

    assert voz_manos.conversacion_seguida(Sesion("Gracias.", "más"), dichas.append, NADA) == 0 and not dichas


def test_con_una_confirmacion_pendiente_no_escucha():
    sesion, pendiente = Sesion("borra eso", "sí"), []

    voz_manos.conversacion_seguida(sesion, pendiente.append, hay_pendiente=lambda: bool(pendiente))

    assert pendiente == ["borra eso"] and len(sesion.vistas) == 1


def test_tiene_tope():
    assert voz_manos.conversacion_seguida(Sesion(*["otra"] * 50), lambda t: None, NADA) == voz_manos.MAX_TURNOS


class Motor:
    def __init__(self, si):
        self.si, self.pedidos = si, []

    def authorize(self, request, ask):
        self.pedidos.append(request)
        return SimpleNamespace(permitido=self.si, mensaje="")


@pytest.mark.parametrize("ajustes, si, esperado, pregunta", [
    ({}, True, False, 0), ({"asia_2_x": True}, False, False, 1), ({"asia_2_x": True}, True, True, 1)])
def test_activar_pide_flag_y_motor(ajustes, si, esperado, pregunta):
    motor = Motor(si)

    assert bool(voz_manos.activar("pulsar-y-hablar", ajustes, motor)) is esperado and len(motor.pedidos) == pregunta


def test_si_la_pregunta_sale_mientras_escucha_lo_oido_no_la_contesta():
    sesion, estados, dichas = Sesion("sí"), iter([False, True]), []

    assert voz_manos.conversacion_seguida(sesion, dichas.append, lambda: next(estados)) == 0 and not dichas
