"""Z4: restaurar tampoco deja al fondo la que estaba arriba del todo, ni cuando Windows ignora el primer intento.
Solo con ventanas falsas: en Windows real, sin medir."""
from core import hide_windows as hw
from test_z4_pila import a_ocultar, escritorio
from ventanas_falsas import FakeApi


def test_la_de_mas_arriba_vuelve_arriba_aunque_el_foco_este_en_otra():
    api = escritorio()
    api.order = [1, 9, 4, 2, 3]                     # WhatsApp encima de todo
    antes = list(api.order)
    hw.minimize(api, a_ocultar(api, "whatsapp.exe"))

    hw.restore(api)

    assert api.order == antes


def test_con_el_foco_en_la_ventanita_siempre_encima_no_se_queda_al_fondo():
    api = escritorio()
    api.windows[9].ex_style = hw.WS_EX_TOPMOST      # la ventanita de Asia: arriba del todo y con el foco
    antes = list(api.order)
    hw.minimize(api, a_ocultar(api, "whatsapp.exe", "chrome.exe"))

    hw.restore(api)

    assert api.order == antes
    assert 9 not in [c[2] for c in api.calls if c[0] == "debajo" and c[1] == 1]


def test_si_la_de_encima_se_cerro_y_el_foco_es_siempre_encima_sube():
    api = escritorio()
    api.windows[9].ex_style = hw.WS_EX_TOPMOST
    hw.minimize(api, a_ocultar(api, "chrome.exe"))  # encima de la 2 estaba Spotify (4)
    api.close(4)

    hw.restore(api)

    assert api.order.index(2) < api.order.index(1)


def test_si_windows_ignora_el_primer_intento_se_repite():
    api = escritorio()
    antes = list(api.order)
    hw.minimize(api, a_ocultar(api, "whatsapp.exe", "chrome.exe"))
    original, ignoradas = FakeApi.place_below, set()

    def perezosa(hwnd, ancla):
        if hwnd not in ignoradas:                   # la restauración asíncrona aún no había terminado
            ignoradas.add(hwnd)
            return True
        return original(api, hwnd, ancla)

    api.place_below = perezosa

    hw.restore(api)

    assert api.order == antes


def test_el_segundo_intento_es_solo_uno():
    api = escritorio()
    hw.minimize(api, a_ocultar(api, "whatsapp.exe"))
    llamadas = []
    api.place_below = lambda hwnd, ancla: llamadas.append(hwnd) or True

    assert hw.restore(api).restored == 1 and llamadas == [1, 1]


def test_si_pasa_a_siempre_encima_antes_del_repaso_no_se_vuelve_a_mover():
    api = escritorio()
    hw.minimize(api, a_ocultar(api, "whatsapp.exe"))
    llamadas = []

    def se_fija(hwnd, ancla):
        llamadas.append(hwnd)
        api.windows[hwnd].ex_style = hw.WS_EX_TOPMOST
        return True

    api.place_below = se_fija
    hw.restore(api)

    assert llamadas == [1]
