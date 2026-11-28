"""Z4: ocultar ventanas ajenas en modo silencioso (docs/planes/Z4_PLAN.md).

Con una capa de Windows falsa (ventanas_falsas.py) y carpetas temporales:
ninguna prueba toca ventanas reales.
"""
import json
import sys

import pytest

from core import hide_windows as hw
from core import paths
from ventanas_falsas import FakeApi, FakeWindow

PRIVATE = "Chat con Mamá"


def desktop():
    api = FakeApi(
        FakeWindow(1, 11, "WhatsApp.exe", title=PRIVATE),
        FakeWindow(2, 22, "chrome.exe", title="Banco - Personal - Google Chrome"),
        FakeWindow(3, 22, "chrome.exe", title="Junta - Trabajo - Google Chrome", maximized=True),
        FakeWindow(4, 33, "Spotify.exe", title="Una canción"),
    )
    api.descriptions = {"chrome.exe": "Google Chrome", "WhatsApp.exe": "WhatsApp"}
    return api


def groups_of(api):
    return hw.group_apps(api, hw.list_windows(api)[0])


def listed(api, *apps):
    return hw.targets(api, hw.list_windows(api)[0], [hw.Entry(a) for a in apps])


# ---------------------------------------------------------------- qué ventanas cuentan

def test_apps_por_nombre_y_numero_de_ventanas_sin_leer_titulos():
    api = desktop()

    assert [(g.name, g.count) for g in groups_of(api)] == [("Google Chrome", 2), ("Spotify", 1), ("WhatsApp", 1)]
    assert api.titles_read == []


@pytest.mark.parametrize("extra", [
    {"visible": False}, {"owner": True}, {"ex_style": hw.WS_EX_TOOLWINDOW}, {"cloaked": True},
])
def test_ventanas_que_no_cuentan(extra):
    api = FakeApi(FakeWindow(1, 11, "WhatsApp.exe", **extra))

    assert hw.list_windows(api) == ([], 0)


def test_los_excluidos_nunca_salen():
    api = FakeApi(*[FakeWindow(i, 100 + i, exe) for i, exe in enumerate(sorted(hw.ALWAYS_EXCLUDED), 1)])
    api.add(FakeWindow(50, 150, "otro.exe", cls="Progman"))
    api.add(FakeWindow(51, 151, "mio.exe"))

    assert hw.list_windows(api, ["MIO.exe"]) == ([], 0)


def test_la_configuracion_no_puede_quitar_los_excluidos():
    api = FakeApi(FakeWindow(1, 11, "WindowsTerminal.exe"))

    assert hw.list_windows(api, [])[0] == []


def test_proceso_que_no_se_deja_ver_cuenta_como_protegido():
    api = FakeApi(FakeWindow(1, 11, None))

    assert hw.list_windows(api) == ([], 1)


def frame_app(exe="WhatsApp.exe", family=None):
    api = FakeApi(FakeWindow(1, 11, "ApplicationFrameHost.exe", cls=hw.FRAME_CLASS, children=[2]))
    api.add(FakeWindow(2, 22, exe, cls=hw.CORE_CLASS), listed=False)

    if family:
        api.families[22] = family

    return api


def test_app_empaquetada_se_identifica_por_su_hija():
    windows, _ = hw.list_windows(frame_app())

    assert [(w.app, w.exe) for w in windows] == [("whatsapp.exe", "applicationframehost.exe")]


def test_app_empaquetada_sin_exe_va_por_su_familia():
    windows, _ = hw.list_windows(frame_app(None, "5319275A.WhatsAppDesktop_cv1g1gvanyjgm"))

    assert windows[0].app == "aumid:5319275a.whatsappdesktop_cv1g1gvanyjgm"
    assert hw.name_from_key(windows[0].app) == "Whatsappdesktop"


def test_app_empaquetada_sin_hija_no_se_ofrece():
    api = frame_app()
    api.windows[1].children = []

    assert hw.list_windows(api) == ([], 1)


def test_app_empaquetada_excluida():
    assert hw.list_windows(frame_app("ms-teams.exe")) == ([], 0)


# ---------------------------------------------------------------- elegir

def test_elegir_por_numero_de_la_lista_y_por_nombre():
    groups = groups_of(desktop())

    chosen, problems = hw.choose("1, 3", groups, listing=groups)
    assert [g.app for g, _ in chosen] == ["chrome.exe", "whatsapp.exe"] and not problems

    chosen, problems = hw.choose("whatsapp chrome", groups)
    assert [g.app for g, _ in chosen] == ["whatsapp.exe", "chrome.exe"] and not problems


def test_nombre_de_varias_palabras_es_una_app():
    chosen, problems = hw.choose("google chrome", groups_of(desktop()))

    assert [g.app for g, _ in chosen] == ["chrome.exe"] and not problems


@pytest.mark.parametrize("text, kind", [("7", "numero"), ("1", "numero"), ("signal", "ninguna"), ("o", "varias"),
                                        ("exe", "ninguna")])
def test_lo_dudoso_no_se_adivina(text, kind):
    groups = groups_of(desktop())
    chosen, problems = hw.choose(text, groups, listing=() if text == "1" else groups)

    assert not chosen and problems[0][0] == kind


@pytest.mark.parametrize("text, title", [('chrome:personal', "personal"), ('chrome:"mi perfil"', "mi perfil")])
def test_filtro_de_titulo(text, title):
    chosen, _ = hw.choose(text, groups_of(desktop()))

    assert [(g.app, t) for g, t in chosen] == [("chrome.exe", title)]


def test_el_filtro_de_titulo_elige_ventanas_y_solo_lee_los_de_esa_app():
    api = desktop()
    entries = [hw.Entry("chrome.exe", "PERSONAL"), hw.Entry("whatsapp.exe")]

    assert [w.hwnd for w in hw.targets(api, hw.list_windows(api)[0], entries)] == [1, 2]
    assert api.titles_read == [2, 3]


# ---------------------------------------------------------------- guardar

def test_lista_guarda_solo_apps_y_filtros():
    hw.save_list([hw.Entry("whatsapp.exe"), hw.Entry("chrome.exe", "personal")])

    assert json.loads(paths.HIDE_LIST_FILE.read_text(encoding="utf-8")) == {
        "apps": [{"app": "whatsapp.exe"}, {"app": "chrome.exe", "titulo": "personal"}]}
    assert hw.load_list() == [hw.Entry("whatsapp.exe"), hw.Entry("chrome.exe", "personal")]


@pytest.mark.parametrize("content", ["{", "[1]", '{"apps": [{}]}'])
def test_lista_o_estado_rotos_se_dicen(content):
    paths.HIDE_LIST_FILE.parent.mkdir(parents=True)
    paths.HIDE_LIST_FILE.write_text(content, encoding="utf-8")
    paths.HIDE_STATE_FILE.write_text(content, encoding="utf-8")

    with pytest.raises(hw.HideError):
        hw.load_list()

    with pytest.raises(hw.HideError):
        hw.load_state()


# ---------------------------------------------------------------- minimizar y restaurar

def test_minimiza_sin_activar_y_anota_antes_sin_titulos():
    api = desktop()
    seen_on_disk = []
    real_show = api.show_async
    api.show_async = lambda hwnd, cmd: (seen_on_disk.append(len(hw.load_state())), real_show(hwnd, cmd))

    done, failed = hw.minimize(api, listed(api, "whatsapp.exe", "chrome.exe"))

    assert [w.hwnd for w in done] == [1, 2, 3] and failed == []
    assert api.shown() == api.shown(hw.SW_SHOWMINNOACTIVE) == [1, 2, 3]
    assert seen_on_disk == [3, 3, 3]
    assert api.slept == pytest.approx(0.3)
    assert PRIVATE not in paths.HIDE_STATE_FILE.read_text(encoding="utf-8") and api.titles_read == []


def test_si_no_se_puede_anotar_no_se_minimiza(monkeypatch, tmp_path):
    api = desktop()
    (tmp_path / "archivo").write_text("x", encoding="utf-8")
    monkeypatch.setattr(paths, "HIDE_STATE_FILE", tmp_path / "archivo" / "minimizadas.json")

    with pytest.raises(hw.HideError):
        hw.minimize(api, listed(api, "chrome.exe"))

    assert api.calls == []


def test_administrador_y_colgada_se_dicen_y_no_quedan_anotadas():
    api = desktop()
    api.windows[1].admin = True
    api.windows[2].hung = True

    done, failed = hw.minimize(api, listed(api, "whatsapp.exe", "chrome.exe"))

    assert [w.hwnd for w in done] == [3] and sorted(w.hwnd for w in failed) == [1, 2]
    assert [r["hwnd"] for r in hw.load_state()] == [3]
    assert 2 not in api.shown()


def test_restaura_en_orden_inverso_conservando_maximizado_y_sin_activar():
    api = desktop()
    hw.minimize(api, listed(api, "whatsapp.exe", "chrome.exe"))
    api.calls.clear()

    result = hw.restore(api)

    assert api.shown() == api.shown(hw.SW_SHOWNOACTIVATE) == [3, 2, 1]
    assert (result.restored, result.failed, result.unmaximized) == (3, 0, 0)
    assert api.windows[3].maximized and not api.windows[1].maximized
    [(_, hwnd, placement)] = [c for c in api.calls if c[0] == "placement"]
    assert hwnd == 3 and placement["show"] == hw.SW_SHOWMINNOACTIVE
    assert placement["flags"] == hw.WPF_RESTORETOMAXIMIZED | hw.WPF_ASYNCWINDOWPLACEMENT
    assert placement["normal"] == [10, 20, 300, 400]
    assert not paths.HIDE_STATE_FILE.exists()


def test_una_normal_que_antes_estuvo_maximizada_vuelve_normal():
    api = desktop()
    # Así la describe Windows: normal, con el indicador de "restaurar maximizada" todavía puesto.
    api.windows[1].placement["flags"] = hw.WPF_RESTORETOMAXIMIZED

    hw.minimize(api, listed(api, "whatsapp.exe"))
    hw.restore(api)

    assert not api.windows[1].maximized and [c for c in api.calls if c[0] == "placement"] == []


def test_las_de_lotes_posteriores_se_restauran_despues():
    api = desktop()
    hw.minimize(api, listed(api, "chrome.exe"))
    hw.minimize(api, listed(api, "whatsapp.exe"))
    api.calls.clear()

    hw.restore(api)

    assert api.shown() == [3, 2, 1]


def test_restaurada_a_mano_cerrada_y_hwnd_reutilizado_no_se_tocan():
    api = desktop()
    hw.minimize(api, listed(api, "whatsapp.exe", "chrome.exe"))
    api.windows[1].iconic = False                 # restaurada a mano
    api.close(2)                                  # cerrada
    api.starts[22] += 1                           # el pid de la 3 ahora es de otro proceso
    api.calls.clear()

    result = hw.restore(api)

    assert api.calls == []
    assert (result.restored, result.already_open, result.closed) == (0, 1, 2)
    assert hw.load_state() == []


@pytest.mark.parametrize("change", [{"exe_path": "C:\\Apps\\otra.exe"}, {"cls": "Otra"}, {"pid": 99}])
def test_identidad_distinta_no_se_toca(change):
    api = desktop()
    hw.minimize(api, listed(api, "whatsapp.exe"))
    api.calls.clear()

    if "exe_path" in change:
        api.paths[11] = change["exe_path"]
    else:
        for name, value in change.items():
            setattr(api.windows[1], name, value)

        api.starts.setdefault(99, 1099)
        api.paths.setdefault(99, "C:\\Apps\\WhatsApp.exe")

    assert hw.restore(api).closed == 1 and api.calls == []


def test_la_que_no_se_pudo_restaurar_sigue_anotada():
    api = desktop()
    hw.minimize(api, listed(api, "whatsapp.exe"))
    api.windows[1].admin = True

    assert hw.restore(api).failed == 1
    assert [r["hwnd"] for r in hw.load_state()] == [1]


def test_avisa_si_una_maximizada_no_vuelve_maximizada():
    api = desktop()
    hw.minimize(api, listed(api, "chrome.exe"))
    api.set_placement = lambda hwnd, placement: False
    api.windows[3].restore_maximized = False

    assert hw.restore(api).unmaximized == 1


def test_pendientes_de_restaurar_al_arrancar():
    api = desktop()
    hw.minimize(api, listed(api, "whatsapp.exe", "chrome.exe"))

    assert hw.pending_restore(api) == 3

    for window in api.windows.values():
        window.iconic = False

    assert hw.pending_restore(api) == 0 and not paths.HIDE_STATE_FILE.exists()


# ---------------------------------------------------------------- ventanas nuevas

def test_vigilancia_solo_minimiza_las_nuevas():
    api = desktop()
    watch = hw.Watch(listed(api, "chrome.exe"))
    assert watch.new_windows(api, listed(api, "chrome.exe")) == []

    api.add(FakeWindow(9, 22, "chrome.exe"), top=True)
    assert [w.hwnd for w in watch.new_windows(api, listed(api, "chrome.exe"))] == [9]
    assert watch.new_windows(api, listed(api, "chrome.exe")) == []


def test_vigilancia_olvida_la_escondida_no_la_de_otro_escritorio():
    api = desktop()
    watch = hw.Watch(listed(api, "chrome.exe"))

    api.windows[2].cloaked = True
    api.windows[3].visible = False
    watch.new_windows(api, listed(api, "chrome.exe"))
    api.windows[2].cloaked = False
    api.windows[3].visible = True

    assert [w.hwnd for w in watch.new_windows(api, listed(api, "chrome.exe"))] == [3]


# ---------------------------------------------------------------- plataforma

@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_fuera_de_windows_avisa(platform):
    assert hw.unsupported_reason(platform) == hw.UNSUPPORTED
    assert hw.unsupported_reason("win32") is None


@pytest.mark.skipif(sys.platform != "win32", reason="user32 es de Windows")
def test_las_firmas_de_ctypes_cargan_sin_tocar_ventanas():
    api = hw.Win32Api()

    assert api.user32.ShowWindowAsync.argtypes and api.version.VerQueryValueW.argtypes
