"""Z4: al restaurar, cada ventana vuelve a su sitio en la pila (justo debajo de la que tenía encima) y no al fondo.
Solo con ventanas falsas: en Windows real, sin medir."""
import pytest

from core import hide_windows as hw
from ventanas_falsas import FakeApi, FakeWindow


def escritorio():
    # De arriba abajo: la terminal (9), WhatsApp (1), Spotify (4), Chrome (2) y Chrome (3).
    api = FakeApi(
        FakeWindow(9, 99, "terminal.exe", title="Asia"),
        FakeWindow(1, 11, "WhatsApp.exe"),
        FakeWindow(4, 33, "Spotify.exe"),
        FakeWindow(2, 22, "chrome.exe"),
        FakeWindow(3, 22, "chrome.exe"),
    )
    api.focus = 9
    return api


def a_ocultar(api, *apps):
    return hw.targets(api, hw.list_windows(api)[0], [hw.Entry(a) for a in apps])


def test_el_estado_guarda_quien_estaba_encima():
    api = escritorio()
    hw.minimize(api, a_ocultar(api, "whatsapp.exe", "chrome.exe"))
    encima = {r["hwnd"]: r["encima"] for r in hw.load_state()}
    assert encima == {1: 9, 2: 4, 3: 2}


def test_la_pila_vuelve_a_ser_la_de_antes():
    api = escritorio()
    antes = list(api.order)
    hw.minimize(api, a_ocultar(api, "whatsapp.exe", "chrome.exe"))
    assert api.order != antes                       # la minimizadas bajaron al fondo

    result = hw.restore(api)

    assert result.restored == 3 and api.order == antes
    assert not [c for c in api.calls if c[0] == "foco"]      # colocar no activa ni roba el foco


def test_si_la_de_encima_ya_no_esta_baja_debajo_de_la_anterior_colocada():
    api = escritorio()
    hw.minimize(api, a_ocultar(api, "whatsapp.exe", "chrome.exe"))
    api.close(4)                                    # Spotify se cerró mientras tanto

    hw.restore(api)

    # 2 estaba debajo de Spotify; sin ella, va debajo de la anterior colocada (1); 3 sigue a 2
    assert api.order == [9, 1, 2, 3]


def test_sin_ancla_valida_no_se_mueve_nada():
    api = escritorio()
    hw.minimize(api, a_ocultar(api, "whatsapp.exe"))
    api.focus = None
    api.windows[9].iconic = True                    # la de encima y el foco ya no sirven

    result = hw.restore(api)

    assert result.restored == 1 and not [c for c in api.calls if c[0] == "debajo"]


def test_una_capa_sin_place_below_o_que_falla_no_rompe_la_restauracion(monkeypatch):
    api = escritorio()
    hw.minimize(api, a_ocultar(api, "whatsapp.exe"))
    monkeypatch.setattr(FakeApi, "place_below", lambda *a: (_ for _ in ()).throw(OSError("no")))
    assert hw.restore(api).restored == 1 and hw.load_state() == []

    api = escritorio()
    hw.minimize(api, a_ocultar(api, "whatsapp.exe"))
    monkeypatch.delattr(FakeApi, "place_below")
    assert hw.restore(api).restored == 1 and hw.load_state() == []


def test_una_anotacion_vieja_sin_encima_se_restaura(monkeypatch):
    api = escritorio()
    hw.minimize(api, a_ocultar(api, "whatsapp.exe"))
    registros = hw.load_state()
    for r in registros:
        r.pop("encima")
    hw.save_state(registros)

    # sin "encima": debajo de la ventana con el foco (la terminal)
    assert hw.restore(api).restored == 1 and api.order[:2] == [9, 1]


def test_una_ventana_siempre_encima_no_se_recoloca_ni_sirve_de_ancla():
    api = escritorio()
    api.windows[1].ex_style = hw.WS_EX_TOPMOST            # WhatsApp, fijada encima
    hw.minimize(api, a_ocultar(api, "whatsapp.exe", "chrome.exe"))
    llamadas = []
    original = api.place_below
    api.place_below = lambda hwnd, ancla: (llamadas.append((hwnd, ancla)), original(hwnd, ancla))[1]

    hw.restore(api)

    assert all(h != 1 and a != 1 for h, a in llamadas) and llamadas


def test_una_que_hubo_que_maximizar_otra_vez_tambien_vuelve_a_su_sitio():
    api = escritorio()
    api.windows[2].maximized, api.windows[2].ignora_la_bandera = True, True    # el segundo intento la activa y sube
    antes = list(api.order)
    hw.minimize(api, a_ocultar(api, "whatsapp.exe", "chrome.exe"))

    result = hw.restore(api)

    assert result.unmaximized == 0 and api.windows[2].maximized
    assert api.order == antes and api.focus == 9
