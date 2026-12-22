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


# --- /pulsar prueba: el diagnóstico (simulado, sin micrófono ni teclado)

class SesionMedida:
    """listen() como el real: llama a on_level con cada tramo y a stop_requested() en cada vuelta."""

    def __init__(self, tramos, motivo="enter", texto="hola"):
        self.config, self.tramos, self.motivo, self.texto = {"silence_ms": 800}, tramos, motivo, texto
        self.silencio = None

    def listen(self, stop_requested=lambda: False, on_level=None):
        self.silencio = self.config["silence_ms"]

        for tramo in self.tramos:
            on_level(tramo)

            if stop_requested():
                break

        return SimpleNamespace(text=self.texto, reason=self.motivo)


def test_la_prueba_mide_tramos_nivel_y_sondeos():
    import numpy as np

    tramos = [np.full(512, 0.0, dtype=np.float32)] * 5 + [np.full(512, 0.25, dtype=np.float32)] * 30
    estados = iter([True] * 40 + [False] * 10)
    sesion = SesionMedida(tramos)
    datos = voz_manos.prueba_pulsar(sesion, lambda: next(estados, False), bajada=lambda: True, foco=lambda: True)

    assert datos.vista and datos.tramos == 35 and datos.sondeos == 35 and datos.sondeos_pulsada == 35
    assert datos.pico == pytest.approx(0.25) and datos.rms_max == pytest.approx(0.25)
    assert sesion.silencio == voz_manos.SIN_FIN_MS and sesion.config["silence_ms"] == 800     # restaura la config
    informe = voz_manos.informe_prueba(datos, ["Dispositivo de entrada: [1] Micro"])
    assert "1120 ms (35 tramos" in informe and "0.2500" in informe and "-12 dBFS" in informe
    assert "Dispositivo de entrada: [1] Micro" in informe and "Asia delante: sí" in informe


def test_la_prueba_distingue_tecla_sin_ver_de_audio_mudo():
    import numpy as np

    # Tecla bajada pero Asia no está delante: es la ventana, no el micrófono.
    sin_ver = voz_manos.prueba_pulsar(SesionMedida([]), lambda: False, bajada=lambda: True, foco=lambda: False, espera=0.01)
    informe = voz_manos.informe_prueba(sin_ver)
    assert not sin_ver.vista and "NO vista" in informe and "tecla bajada (sin mirar la ventana): sí" in informe \
        and "Asia delante: no" in informe

    # Tecla vista, pero el micrófono manda silencio absoluto y la tecla se da por soltada pronto.
    mudo = [np.zeros(512, dtype=np.float32)] * 40
    estados = iter([True] * 14 + [False] * 30)
    datos = voz_manos.prueba_pulsar(SesionMedida(mudo, motivo="enter", texto=""), lambda: next(estados, False))
    informe = voz_manos.informe_prueba(datos)

    assert datos.vista and datos.pico == 0 and datos.primer_suelta == 16 and datos.tramos == 16
    assert "silencio absoluto" in informe and "soltada en el sondeo 16" in informe


def test_la_prueba_no_revienta_si_el_micro_falla():
    class Roto(SesionMedida):
        def listen(self, **kw):
            raise OSError("sin micro")

    datos = voz_manos.prueba_pulsar(Roto([]), lambda: True)

    assert datos.error.startswith("OSError") and "Error al escuchar" in voz_manos.informe_prueba(datos)


def test_info_entrada_dice_dispositivo_y_frecuencia_y_nunca_lanza():
    class Sd:
        def query_devices(self, kind=None):
            return {"index": 3, "name": "Micrófono (Realtek)", "max_input_channels": 2, "default_samplerate": 48000.0}

        def check_input_settings(self, **kw):
            assert kw["samplerate"] == 16000

    texto = "\n".join(voz_manos.info_entrada(Sd()))
    assert "[3] Micrófono (Realtek)" in texto and "48000 Hz" in texto and "16000 Hz mono: sí" in texto

    class Rechaza(Sd):
        def check_input_settings(self, **kw):
            raise ValueError("Invalid sample rate")

    assert "NO (ValueError" in "\n".join(voz_manos.info_entrada(Rechaza()))

    class SinMicro:
        def query_devices(self, kind=None):
            raise RuntimeError("no hay")

    assert voz_manos.info_entrada(SinMicro())[0].startswith("No pude consultar el micrófono")
