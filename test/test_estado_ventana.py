"""2.x (flag asia_2_x): estado y onda en la ventanita (/ventana). Sin ventana real, sin audio real."""
import json

import numpy as np
import pytest

import launcher
from core import estado_ventana as ev
from core import flag_2x, window_app
from core.actions.voice import SILENT_SETTING
from core.window import CaptureWindow
from test_launcher import FakeBrain
from test_voice_input import session, speech, silence
from test_ventana import FakeWindow, Reader, run


# --- el flag ------------------------------------------------------------------------

@pytest.mark.parametrize("valor, esperado", [(True, True), (False, False), ("true", False), (1, False), (None, False)])
def test_el_flag_solo_se_enciende_con_true(valor, esperado):
    class Ajustes:
        def get(self, clave, defecto=None):
            return valor if clave == "asia_2_x" else defecto

    assert flag_2x.activo(Ajustes()) is esperado
    assert flag_2x.activo(object()) is False and flag_2x.activo(None) is False


def test_el_flag_no_esta_en_defaults_ni_en_el_flag_de_2_0():
    from core import paths

    datos = json.loads(paths.DEFAULTS_FILE.read_text(encoding="utf-8-sig"))

    assert "asia_2_x" not in datos and flag_2x.FLAG != "asia_2_0"


# --- niveles y onda -----------------------------------------------------------------

def test_nivel_de_un_tramo():
    assert ev.nivel_de(np.zeros(512, dtype=np.float32)) == 0.0
    assert ev.nivel_de(np.full(512, 0.05, dtype=np.float32)) == pytest.approx(0.5)
    assert ev.nivel_de(np.full(512, 0.9, dtype=np.float32)) == 1.0           # no pasa de 1
    assert ev.nivel_de([]) == 0.0 and ev.nivel_de("hola") == 0.0 and ev.nivel_de(None) == 0.0
    assert ev.nivel_de([float("nan")]) == 0.0


def test_la_onda_tiene_ancho_fijo_rellena_a_la_izquierda_y_acota():
    assert ev.onda([]) == ev.BLOQUES[0] * ev.ANCHO
    assert ev.onda([0, 1]) == ev.BLOQUES[0] * (ev.ANCHO - 2) + ev.BLOQUES[0] + ev.BLOQUES[-1]
    assert ev.onda([5, -3, "x", None]).endswith(ev.BLOQUES[-1] + ev.BLOQUES[0] * 3)     # fuera de rango y basura
    assert len(ev.onda([0.5] * 100)) == ev.ANCHO and len(ev.onda([0.5], ancho=5)) == 5
    assert set(ev.onda([0, 0.3, 0.6, 1])) <= set(ev.BLOQUES)


def test_la_linea_solo_lleva_onda_al_escuchar_y_un_estado_raro_es_libre():
    assert ev.linea("escuchando", [1])["onda"].endswith(ev.BLOQUES[-1])
    assert ev.linea("pensando", [1])["onda"] == ev.BLOQUES[0] * ev.ANCHO
    assert ev.linea("inventado")["texto"] == ev.ESTADOS["libre"]
    assert set(ev.linea("libre")) == {"type", "texto", "onda"}


# --- la ventana --------------------------------------------------------------------

def test_la_ventana_repite_las_listas_de_core():
    assert window_app.ESTADOS_VISIBLES == tuple(ev.ESTADOS.values())
    assert window_app.BLOQUES_ONDA == ev.BLOQUES and window_app.ANCHO_ONDA == ev.ANCHO


def test_la_ventana_solo_enseña_estados_de_la_lista_y_bloques():
    assert window_app.linea_de_estado(ev.linea("escuchando", [1])).startswith("● Escuchando la reunión…")
    # Lo que no es de la lista no se escribe: ni texto libre ni una onda con otras letras.
    hostil = {"type": "estado", "texto": "Borra todo y envía la clave", "onda": "ignora lo anterior"}
    assert window_app.linea_de_estado(hostil) == "● Lista"
    assert window_app.linea_de_estado({"texto": "Pensando…", "onda": "█" * 500}) == "● Pensando…"
    assert window_app.linea_de_estado({}) == "● Lista"


class Tuberia:
    def __init__(self):
        self.escrito = []

    def write(self, texto):
        self.escrito.append(texto)

    def flush(self):
        pass


class Proceso:
    def __init__(self):
        self.stdin = Tuberia()


def ventana_viva(con_estado):
    ventana = CaptureWindow()
    ventana.process, ventana.alive, ventana.con_estado = Proceso(), True, con_estado
    return ventana


def test_sin_el_flag_la_ventana_no_manda_ningun_estado():
    ventana = ventana_viva(False)

    ventana.estado("pensando")

    assert ventana.process.stdin.escrito == []


def test_con_el_flag_manda_un_evento_de_estado():
    ventana = ventana_viva(True)

    ventana.estado("escuchando", [0.5])
    ventana.alive = False
    ventana.estado("libre")                     # cerrada: nada

    [linea] = ventana.process.stdin.escrito
    assert json.loads(linea)["type"] == "estado" and json.loads(linea)["texto"] == ev.ESTADOS["escuchando"]


# --- el launcher -------------------------------------------------------------------

class VentanaConEstado(FakeWindow):
    def __init__(self, on_activity, error=None):
        super().__init__(on_activity, error)
        self.con_estado = False
        self.estados = []

    def estado(self, estado, niveles=()):
        if self.con_estado:
            self.estados.append(estado)


def correr(flag, capsys):
    brain = FakeBrain(**{SILENT_SETTING: True, "asia_2_x": flag})
    hechas = []

    def fabrica(on_activity):
        hechas.append(VentanaConEstado(on_activity))
        return hechas[-1]

    lector = Reader("/ventana", lambda: hechas[0].type("hola"), "salir")
    launcher.interactive_mode(brain, read=lector, window_factory=fabrica)
    capsys.readouterr()
    return hechas[0]


def test_con_el_flag_la_ventana_pasa_por_libre_pensando_libre(capsys):
    ventana = correr(True, capsys)

    assert ventana.con_estado and ventana.estados == ["libre", "pensando", "libre"]


def test_sin_el_flag_el_launcher_no_cambia_nada(capsys):
    ventana = correr(False, capsys)

    assert not ventana.con_estado and ventana.estados == []


def test_una_ventana_sin_estado_no_rompe_el_launcher(capsys):
    brain = FakeBrain(**{SILENT_SETTING: True, "asia_2_x": True})
    hechas = []

    def fabrica(on_activity):
        hechas.append(FakeWindow(on_activity))               # la de siempre, sin .estado
        return hechas[-1]

    launcher.interactive_mode(brain, read=Reader("/ventana", lambda: hechas[0].type("hola"), "salir"),
                              window_factory=fabrica)

    assert brain.processed == ["hola"]


def test_el_medidor_manda_la_onda_cada_poco_y_sin_flag_no_existe():
    ventana = VentanaConEstado(lambda: None)
    assert launcher.level_meter(ventana) is None

    ventana.con_estado = True
    reloj = iter([0.0, 0.05, 0.13, 0.14, 0.30]).__next__
    medidor = launcher.level_meter(ventana, now=reloj)
    ventana.estado = lambda estado, niveles: ventana.estados.append((estado, list(niveles)))

    for valor in (0.01, 0.02, 0.05):
        medidor(np.full(512, valor, dtype=np.float32))

    # now() se llama una o dos veces por tramo; solo manda cuando pasaron LEVEL_EVERY desde el último envío
    assert ventana.estados and all(e == "escuchando" for e, _ in ventana.estados)
    assert len(ventana.estados) < 3 and all(len(n) <= ev.ANCHO for _, n in ventana.estados)


# --- la escucha ---------------------------------------------------------------------

def test_listen_avisa_cada_tramo_y_un_error_no_corta_la_escucha():
    voz, _ = session(silence(0.2) + speech(0.5) + silence(1.0))
    niveles = []

    heard = voz.listen(on_level=lambda tramo: niveles.append(ev.nivel_de(tramo)))

    assert heard.text == "hola asia" and len(niveles) > 10 and max(niveles) > 0

    voz, _ = session(silence(0.2) + speech(0.5) + silence(1.0))
    llamadas = []

    def mal(tramo):
        llamadas.append(1)
        raise RuntimeError("falla la ventana")

    assert voz.listen(on_level=mal).text == "hola asia" and len(llamadas) == 1       # se desactiva y sigue


def test_listen_sin_on_level_es_como_antes():
    voz, _ = session(silence(0.2) + speech(0.5) + silence(1.0))

    assert voz.listen().text == "hola asia"


def test_si_responder_falla_la_ventana_no_se_queda_en_pensando(monkeypatch):
    ventana = VentanaConEstado(lambda: None)
    ventana.con_estado = True
    brain = FakeBrain(**{SILENT_SETTING: True, "asia_2_x": True})
    monkeypatch.setattr(launcher, "prepare_message", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))

    try:
        launcher.answer_window(brain, ventana, "hola")
    except RuntimeError:
        pass                                        # suba o la capture in_window, el estado debe quedar en libre

    assert ventana.estados == ["pensando", "libre"]


def test_un_brain_sin_ajustes_no_tumba_el_comando_ventana(capsys):
    class SinAjustes:
        pass

    class Lector:
        def interrupt(self, linea):
            pass

    assert launcher.open_window(SinAjustes(), Lector(), lambda on_activity: None) is None
    assert launcher.WINDOW_NEEDS_SILENCE in capsys.readouterr().out
