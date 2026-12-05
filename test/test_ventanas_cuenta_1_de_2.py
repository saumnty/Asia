"""El «1 de 2» de la prueba manual de Z4: causas que se intentaron reproducir (docs/planes/Z4_PLAN.md).

Con ventanas falsas. Ninguna de estas da una cuenta mal hecha."""
from core import hide_windows as hw
from test_ocultar_ventanas import desktop, frame_app, listed
from ventanas_falsas import FakeWindow


def test_una_empaquetada_que_suelta_a_su_hija_sigue_contando(tmp_path):
    api = frame_app()
    api.add(FakeWindow(5, 55, "chrome.exe"))
    estado = tmp_path / "estado.json"
    hechas, _ = hw.minimize(api, listed(api, "whatsapp.exe", "chrome.exe"), estado)

    api.windows[1].children = []

    assert len(hechas) == 2 and hw.pending_restore(api, estado) == 2


def test_repetir_la_ronda_no_duplica_ni_pierde(tmp_path):
    api = desktop()
    estado = tmp_path / "estado.json"
    hw.minimize(api, listed(api, "chrome.exe"), estado)
    hw.minimize(api, [w for w in listed(api, "chrome.exe") if not w.minimized], estado)

    assert len(hw.load_state(estado)) == 2 and hw.pending_restore(api, estado) == 2
