"""2.x (i): propone /silencio al ver una reunión; nunca lo activa. Ventanas simuladas."""
import inspect

from core.permissions import PermissionEngine
from core.x2 import pantalla_compartida as pc
from core.x2.pantalla_compartida import Ventana

ON = {"asia_2_x": True}
SECRETO = "contrato-confidencial-1234"


def SI(p, d):
    return "sí", "texto"


def V(programa, titulo):
    return Ventana(programa, titulo)


ZOOM = [V("C:\\Users\\x\\AppData\\Roaming\\Zoom\\bin\\Zoom.exe", "Zoom Meeting"),
        V("notepad.exe", SECRETO)]
ZOOM_COMPARTE = ZOOM + [V("zoom.exe", "Zoom share toolbar")]
MEET = [V("chrome.exe", "Meet - abc-defg-hij - Google Chrome")]
TEAMS = [V("ms-teams.exe", "Reunión semanal | Microsoft Teams")]
NADA = [V("chrome.exe", "Receta de pan - Google Chrome"), V("notepad.exe", "notas")]


def motor(tmp_path, modo="normal"):
    return PermissionEngine(folders=[tmp_path], mode=modo)


def test_detecta_las_tres_apps_y_el_compartir():
    assert [d.app for d in pc.detectar(ZOOM)] == ["Zoom"] and not pc.detectar(ZOOM)[0].compartiendo
    assert pc.detectar(ZOOM_COMPARTE)[0].compartiendo
    assert [d.app for d in pc.detectar(MEET)] == ["Google Meet"]
    assert [d.app for d in pc.detectar(TEAMS)] == ["Teams"]
    assert pc.detectar(NADA) == [] and pc.detectar(None) == []


def test_compartir_suelto_en_el_navegador_no_prueba_nada():
    assert pc.detectar([V("chrome.exe", "Compartiendo fotos - Chrome")]) == []
    assert pc.detectar([V("notepad.exe", "Zoom Meeting")]) == []     # el programa tiene que ser el conocido


def test_sin_respuesta_no_mira_las_ventanas(tmp_path):
    llamadas = []
    v = pc.Vigilante(ON, motor(tmp_path), lambda: llamadas.append(1) or ZOOM)
    assert v.propuestas(None) == [] and llamadas == []


def test_sin_flag_no_mira_ni_propone(tmp_path):
    llamadas = []
    v = pc.Vigilante({}, motor(tmp_path), lambda: llamadas.append(1) or ZOOM)
    assert v.propuestas(SI) == [] and llamadas == [] and "asia_2_x" in v.motivo


def test_propone_con_pregunta_y_sin_activar_nada(tmp_path):
    v = pc.Vigilante(ON, motor(tmp_path), lambda: ZOOM_COMPARTE)
    p = v.propuestas(SI)
    assert len(p) == 1 and "compartiendo pantalla" in p[0].pregunta and "/silencio" in p[0].pregunta
    src = inspect.getsource(pc)
    assert "silencio_on" not in src and "activar" not in inspect.getsource(pc.Vigilante)


def test_un_si_devuelve_true_y_un_no_no_se_repite_hasta_que_termine(tmp_path):
    estado = {"v": ZOOM}
    v = pc.Vigilante(ON, motor(tmp_path), lambda: estado["v"])
    p = v.propuestas(SI)[0]
    assert v.preguntar(p, lambda q, d: ("no", "texto")) is False
    assert v.propuestas(SI) == []                                    # sigue en la reunión: no insiste
    estado["v"] = NADA
    assert v.propuestas(SI) == []                                    # la reunión terminó
    estado["v"] = ZOOM
    assert len(v.propuestas(SI)) == 1                                # reunión nueva: puede volver a preguntar
    assert v.preguntar(v.propuestas(SI)[0], lambda q, d: ("sí", "texto")) is True


def test_sin_quien_conteste_es_no(tmp_path):
    v = pc.Vigilante(ON, motor(tmp_path), lambda: ZOOM)
    assert v.preguntar(v.propuestas(SI)[0], None) is False
    assert v.preguntar(v.propuestas(SI)[0] if v.propuestas(SI) else pc.Propuesta("Zoom", False, "q"),
                       lambda q, d: None) is False


def test_si_ya_esta_en_silencio_no_pregunta(tmp_path):
    v = pc.Vigilante(ON, motor(tmp_path), lambda: ZOOM, silencio_activo=lambda: True)
    assert v.propuestas(SI) == [] and v.motivo == pc.NO_SILENCIO_YA


def test_modo_local_puede_mirar_porque_no_sale_nada(tmp_path):
    v = pc.Vigilante(ON, motor(tmp_path, "local"), lambda: ZOOM)
    assert len(v.propuestas(SI)) == 1


def test_no_filtra_titulos_ni_contenido(tmp_path):
    v = pc.Vigilante(ON, motor(tmp_path), lambda: ZOOM)
    p = v.propuestas(SI)[0]
    assert SECRETO not in repr(p) and SECRETO not in p.pregunta


def test_un_fallo_del_lector_no_lleva_titulos(tmp_path):
    def roto():
        raise RuntimeError(SECRETO)

    v = pc.Vigilante(ON, motor(tmp_path), roto)
    assert v.propuestas(SI) == [] and SECRETO not in v.motivo and "RuntimeError" in v.motivo


def test_lector_real_con_api_falsa_solo_toma_programa_y_titulo():
    class Api:
        def enum_windows(self):
            return [1, 2]

        def is_visible(self, h):
            return h == 1

        def title(self, h):
            return "Zoom Meeting"

        def window_pid(self, h):
            return 77

        def exe_path(self, pid):
            return "C:\\Zoom\\Zoom.exe"

    assert pc.lector_real(Api())() == [Ventana("zoom.exe", "Zoom Meeting")]


def test_preguntar_sin_flag_no_pregunta(tmp_path):
    preguntas = []
    v = pc.Vigilante({}, motor(tmp_path), lambda: ZOOM)
    assert v.preguntar(pc.Propuesta("Zoom", False, "q"), lambda q, d: preguntas.append(q) or ("sí", "t")) is False
    assert preguntas == []
