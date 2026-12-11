"""Z4: ocultar ventanas ajenas en modo silencioso (docs/planes/Z4_PLAN.md).

Con una capa de Windows falsa (ventanas_falsas.py) y carpetas temporales:
ninguna prueba toca ventanas reales.
"""
import json
import sys
import threading
from types import SimpleNamespace

import pytest

import launcher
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


def test_administrador_y_colgada_se_dicen_y_la_colgada_ni_se_toca():
    api = desktop()
    api.windows[1].admin = True
    api.windows[2].hung = True

    done, failed = hw.minimize(api, listed(api, "whatsapp.exe", "chrome.exe"))

    assert [w.hwnd for w in done] == [3] and sorted(w.hwnd for w in failed) == [1, 2]
    assert sorted((r["hwnd"], r.get(hw.UNCONFIRMED, False)) for r in hw.load_state()) == [(1, True), (3, False)]
    assert 2 not in api.shown()
    # La de administrador nunca se minimizó: al restaurar ni se toca ni se cuenta.
    api.calls.clear()
    result = hw.restore(api)
    assert api.shown() == [3] and (result.restored, result.already_open, result.failed) == (1, 0, 0)
    assert hw.load_state() == []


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
    api.windows[3].nunca_maximiza = True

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


# ---------------------------------------------------------------- paso 2: permisos

from core.permissions import puente  # noqa: E402
from core.permissions.engine import PermissionEngine  # noqa: E402
from core.permissions.rules import EJECUTAR, PREGUNTAR, PROHIBIDO, Request, level_of  # noqa: E402


def hide_request(n=4):
    return Request("asia", "hide_windows", f"{n} {'ventana' if n == 1 else 'ventanas'} de tu lista")


def engine_for(tmp_path, **kwargs):
    return PermissionEngine(folders=[tmp_path], **kwargs)


def audit_lines():
    path = paths.PERMISSIONS_AUDIT_FILE
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_hide_windows_es_ejecutar_y_no_reversible():
    assert level_of("asia", "hide_windows") == EJECUTAR
    assert hide_request().level == EJECUTAR
    assert hide_request().reversible is False


@pytest.mark.parametrize("n, text", [(4, "¿Minimizo 4 ventanas de tu lista?"),
                                     (1, "¿Minimizo 1 ventana de tu lista?")])
def test_pregunta_exacta_sin_aviso_de_deshacer(tmp_path, n, text):
    decision = engine_for(tmp_path).check(hide_request(n))

    assert decision.efecto == PREGUNTAR
    assert decision.pregunta == text
    assert "deshacer" not in decision.pregunta
    assert decision.reversible is False


def test_si_vale_una_vez_y_siempre_no_guarda_permiso(tmp_path):
    engine = engine_for(tmp_path)

    engine.check(hide_request())
    assert engine.answer("sí", via="texto").permitido is True
    assert engine.check(hide_request()).efecto == PREGUNTAR

    result = engine.answer("sí, siempre", via="texto")
    assert result.permitido is True and result.alcance == "una vez"
    assert "una vez" in result.mensaje
    assert engine.permanent_grants() == [] and engine.grants == []
    assert not paths.PERMISSIONS_FILE.exists()
    assert engine.check(hide_request()).efecto == PREGUNTAR
    assert engine_for(tmp_path).check(hide_request()).efecto == PREGUNTAR


@pytest.mark.parametrize("reply", ["sí en esta sesión", "sí a todo"])
def test_sesion_o_todo_no_abren(tmp_path, reply):
    engine = engine_for(tmp_path)
    engine.check(hide_request())

    assert engine.answer(reply, via="texto").permitido is True
    assert engine.grants == []
    assert engine.check(hide_request()).efecto == PREGUNTAR


def test_no_y_otra_respuesta_niegan(tmp_path):
    engine = engine_for(tmp_path)

    engine.check(hide_request())
    assert engine.answer("no", via="texto").permitido is False
    engine.check(hide_request())
    assert engine.answer("qué hora es", via="texto").permitido is False
    engine.check(hide_request())
    assert engine.answer("sí", via="modelo").permitido is False

    decided = [e["decidio"] for e in audit_lines()]
    assert decided == ["usuario:texto", "sin-respuesta", "sin-respuesta"]


def test_desatendido_se_niega_sin_pregunta(tmp_path):
    engine = engine_for(tmp_path, attended=False)
    decision = engine.check(hide_request())

    assert decision.efecto == PROHIBIDO and decision.regla == "desatendido"
    assert engine.pending is None
    assert audit_lines()[-1]["decision"] == "negar"


def test_modo_local_no_la_prohibe(tmp_path):
    assert engine_for(tmp_path, mode="local").check(hide_request()).efecto == PREGUNTAR


def test_bitacora_motor_solo_el_numero(tmp_path):
    engine = engine_for(tmp_path)
    engine.check(Request("asia", "hide_windows", "4 ventanas de tu lista: WhatsApp, Secreto.txt"))
    engine.answer("sí", via="voz")

    entry = audit_lines()[-1]
    assert entry["accion"] == "hide_windows" and entry["nivel"] == EJECUTAR
    assert entry["parametros"] == {"objetivo": "4 ventanas de tu lista"}
    assert entry["decision"] == "preguntar→si" and entry["decidio"] == "usuario:voz"
    assert entry["alcance"] == "una vez"
    assert "WhatsApp" not in json.dumps(audit_lines(), ensure_ascii=False)


def test_bitacora_puente_con_flag_apagado():
    assert puente.antes("hide_windows", "1 ventana de tu lista") is None
    puente.resuelto("hide_windows", "1 ventana de tu lista", True, via="texto")
    puente.resuelto("hide_windows", "1 ventana de tu lista", False, via=None)

    first, second = audit_lines()
    assert first["parametros"] == {"objetivo": "1 ventana de tu lista"} and first["nivel"] == EJECUTAR
    assert (first["decision"], first["decidio"]) == ("preguntar→si", "usuario:texto")
    assert (second["decision"], second["decidio"]) == ("preguntar→no", "sin-respuesta")


def test_flag_encendido_mismo_motor_entre_turnos():
    engine = puente.motor(None)
    decision = engine.check(hide_request(2))

    assert decision.pregunta == "¿Minimizo 2 ventanas de tu lista?"
    assert engine.answer("sí", via="texto").permitido is True
    assert puente.motor(None).answer("sí", via="texto") is None   # otro motor no tiene la pregunta


# ---------------------------------------------------------------- paso 3: comandos, pregunta y silencio

from config.settings_manager import SettingsManager  # noqa: E402
from core.actions.hide import HIDDEN_IN_TERMINAL, LEFT_ALONE, NOTHING_TO_SHOW, STALE, HideSession  # noqa: E402
from core.commands import options_text, resolve  # noqa: E402
from core.window_session import window_conversation  # noqa: E402
from test_confidencial import interactive, make_brain  # noqa: E402


def hide_brain(api=None, flag=False, **config):
    api = api or desktop()
    brain = make_brain()
    SettingsManager.overrides = {"asia_2_0": flag, "ocultar_ventanas": config}
    brain.hide_session = HideSession(lambda: api)
    return brain, api


def hide_outcomes():
    return [(e["decision"], e["parametros"]["objetivo"]) for e in audit_lines() if e["accion"] == "hide_windows"]


def saved(*apps):
    hw.save_list([hw.Entry(a) for a in apps])


def free_or_forbidden(effect, reason=""):
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text(json.dumps(
        {"reglas": [{"id": "ocultar", "efecto": effect, "accion": "hide_windows", "motivo": reason}]}),
        encoding="utf-8")


windows_flags = pytest.mark.parametrize("flag", [False, True], ids=["puente", "motor"])


@pytest.fixture
def on_windows(monkeypatch):
    monkeypatch.setattr(hw, "unsupported_reason", lambda platform=None: None)


@pytest.mark.parametrize("command", ["/ocultar", "/ocultar whatsapp", "/mostrar", "/sin ocultar"])
def test_comandos_en_la_tabla_y_ayuda_con_limites(command):
    assert resolve(command).command.special in ("ocultar", "mostrar", "sin_ocultar")
    assert "miniaturas, Alt+Tab" in options_text()


def test_ocultar_sin_apps_lista_numerada_marcando_las_tuyas(on_windows):
    brain, api = hide_brain()
    saved("whatsapp.exe", "slack.exe")

    answer = brain.process("/ocultar")

    assert "1 Google Chrome (2)" in answer and "3 WhatsApp · en tu lista" in answer
    assert "En tu lista y sin ventanas ahora: Slack." in answer
    assert PRIVATE not in answer and api.titles_read == [] and brain.last_action is None


def test_en_silencio_en_la_terminal_no_muestra_las_apps_abiertas(on_windows):
    brain, _ = hide_brain()
    saved("whatsapp.exe")
    brain.process("/silencio")

    answer = brain.process("/ocultar")

    assert HIDDEN_IN_TERMINAL in answer and "Whatsapp" in answer
    assert "Spotify" not in answer and "Chrome" not in answer


def test_en_la_ventanita_si_las_muestra(on_windows):
    brain, _ = hide_brain()
    brain.process("/silencio")

    with window_conversation(brain, {}):
        assert "Spotify" in brain.process("/ocultar")

    # Al volver a la terminal no quedan ni la marca de ventana ni su lista numerada.
    assert not hasattr(brain, "in_window") and getattr(brain, "hide_listing", None) is None


def test_ambiguo_en_la_terminal_en_silencio_no_dice_las_candidatas(on_windows):
    brain, _ = hide_brain()
    brain.process("/silencio")

    answer = brain.process("/ocultar o")

    assert "solo vale el nombre completo" in answer and "Spotify" not in answer and hw.load_list() == []


def test_elegir_fuera_del_silencio_guarda_y_no_pregunta(on_windows):
    brain, api = hide_brain()
    brain.process("/ocultar")

    answer = brain.process("/ocultar 3 spotify")

    assert [e.app for e in hw.load_list()] == ["whatsapp.exe", "spotify.exe"]
    assert "al entrar en /silencio" in answer and api.calls == [] and brain.pending_hide is None


def test_nada_vacia_la_lista(on_windows):
    brain, _ = hide_brain()
    saved("whatsapp.exe")

    assert "vacía" in brain.process("/ocultar nada") and hw.load_list() == []


def test_silencio_sin_lista_responde_como_siempre_y_no_mira_ventanas():
    brain = make_brain()          # sin API falsa: usar la real haría fallar la prueba

    assert brain.process("/silencio").endswith('"/sin silencio" lo quita.')


@windows_flags
def test_silencio_pregunta_y_un_si_minimiza(on_windows, flag):
    brain, api = hide_brain(flag=flag)
    saved("whatsapp.exe", "chrome.exe")

    question = brain.process("/silencio")

    assert "¿Minimizo 3 ventanas de tu lista (Google Chrome, WhatsApp)?" in question
    assert "También las nuevas de esas apps mientras dure el silencio. (s/N)" in question
    assert "Meet" in question and "No molestar" in question
    assert "no se puede deshacer" not in question and api.calls == []

    answer = brain.process("sí")

    assert "Minimicé 3 de 3 ventanas." in answer and api.shown() == [1, 2, 3]
    assert hide_outcomes() == [("preguntar→si", "3 ventanas de tu lista")]
    assert brain.last_action is None


@windows_flags
@pytest.mark.parametrize("reply", ["no", "n"])
def test_un_no_no_minimiza(on_windows, flag, reply):
    brain, api = hide_brain(flag=flag)
    saved("whatsapp.exe")
    brain.process("/silencio")

    assert brain.process(reply) == LEFT_ALONE and api.calls == []
    assert hide_outcomes() == [("preguntar→no", "1 ventana de tu lista")]


@windows_flags
def test_otra_respuesta_olvida_la_pregunta_y_el_si_posterior_no_vale(on_windows, flag):
    brain, api = hide_brain(flag=flag)
    saved("whatsapp.exe")
    brain.process("/silencio")

    assert brain.process("hola") is None
    brain.process("sí")

    assert api.calls == [] and hide_outcomes() == [("preguntar→no", "1 ventana de tu lista")]


def test_regla_prohibida_no_pregunta(on_windows):
    brain, api = hide_brain(flag=True)
    saved("whatsapp.exe")
    free_or_forbidden("prohibido", "así lo pediste")

    assert "No minimizo nada: así lo pediste." in brain.process("/silencio")
    assert brain.pending_hide is None and api.calls == []


@windows_flags
def test_regla_prohibida_por_su_verbo_minimizar(on_windows, flag):
    """B1.3: con el flag, una regla PROHIBIDO para "minimizar" también la para; sin él, 1.0 pregunta igual."""
    brain, api = hide_brain(flag=flag)
    saved("whatsapp.exe")
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text(json.dumps(
        {"reglas": [{"id": "nada", "efecto": "prohibido", "herramienta": "asia", "accion": "minimizar"}]}),
        encoding="utf-8")

    answer = brain.process("/silencio")

    if flag:
        assert "No minimizo nada:" in answer and brain.pending_hide is None
        brain.process("sí")
        assert api.calls == [] and hide_outcomes() == [("negar", "1 ventana de tu lista")]
    else:
        assert "¿Minimizo 1 ventana de tu lista" in answer


def test_regla_libre_tuya_minimiza_sin_preguntar(on_windows):
    brain, api = hide_brain(flag=True)
    saved("whatsapp.exe")
    free_or_forbidden("libre")

    assert "Minimicé 1 de 1 ventana." in brain.process("/silencio") and api.shown() == [1]


def test_dice_las_que_no_pudo(on_windows):
    brain, api = hide_brain()
    api.windows[1].admin = True
    saved("whatsapp.exe", "spotify.exe")
    brain.process("/silencio")

    answer = brain.process("sí")

    assert "Minimicé 1 de 2 ventanas." in answer and "No pude con 1 de WhatsApp" in answer


@windows_flags
def test_sin_ninguna_abierta_pregunta_igual_y_tras_el_si_vigila(on_windows, flag):
    brain, api = hide_brain(flag=flag)
    saved("slack.exe")

    question = brain.process("/silencio")

    assert ("Ahora no hay ventanas de tu lista a la vista. ¿Minimizo las ventanas nuevas de tu lista (Slack) "
            "mientras dure el silencio? (s/N)") in question
    brain.hide_tick()
    assert api.calls == []

    answer = brain.process("sí")

    assert "Desde ahora minimizo las ventanas nuevas" in answer and "Minimicé" not in answer
    assert hide_outcomes() == [("preguntar→si", "0 ventanas de tu lista")]
    api.add(FakeWindow(9, 55, "slack.exe"), top=True)
    brain.hide_tick()
    assert api.shown() == [9]


@pytest.mark.parametrize("reply", ["no", "hola"])
def test_sin_ninguna_abierta_y_sin_un_si_no_vigila(on_windows, reply):
    brain, api = hide_brain()
    saved("slack.exe")
    brain.process("/silencio")
    brain.process(reply)
    api.add(FakeWindow(9, 55, "slack.exe"), top=True)

    brain.hide_tick()

    assert api.calls == [] and brain.hide_session.watch is None


def test_con_todas_ya_minimizadas_pregunta_y_la_que_abras_a_mano_se_queda(on_windows):
    brain, api = hide_brain()
    api.windows[1].iconic = True
    saved("whatsapp.exe")

    assert "las ventanas nuevas de tu lista (Whatsapp)" in brain.process("/silencio")
    brain.process("sí")
    api.windows[1].iconic = False
    brain.hide_tick()

    assert api.calls == []


def test_sin_ninguna_abierta_y_sin_vigilancia_no_hay_que_preguntar(on_windows):
    brain, _ = hide_brain(vigilar_nuevas=False)
    saved("slack.exe")

    assert "no hay nada que preguntar" in brain.process("/silencio") and brain.pending_hide is None


@pytest.mark.parametrize("command", ["/mostrar", "/sin ocultar"])
def test_mostrar_sin_nada_minimizado_dice_que_deja_de_vigilar(on_windows, command):
    brain, _ = hide_brain()
    saved("slack.exe")
    brain.process("/silencio")
    brain.process("sí")

    assert brain.process(command) == NOTHING_TO_SHOW + " Dejo de vigilar las ventanas nuevas."
    assert brain.hide_session.watch is None


def test_la_pregunta_nombra_las_cerradas_que_tambien_vigilara(on_windows):
    brain, _ = hide_brain()
    saved("whatsapp.exe", "slack.exe")

    assert "las nuevas de las apps de tu lista (Whatsapp, Slack)" in brain.process("/silencio")


def test_sin_vigilancia_la_pregunta_no_la_menciona_ni_vigila(on_windows):
    brain, _ = hide_brain(vigilar_nuevas=False)
    saved("whatsapp.exe")

    assert "nuevas" not in brain.process("/silencio")
    brain.process("sí")
    assert brain.hide_session.watch is None


@pytest.mark.parametrize("command", ["/sin silencio", "/mostrar", "/sin ocultar"])
def test_restaurar(on_windows, command):
    brain, api = hide_brain()
    saved("whatsapp.exe", "chrome.exe")
    brain.process("/silencio")
    brain.process("sí")
    api.windows[1].iconic = False           # esta la abriste tú

    answer = brain.process(command)

    assert "Restauré 2 ventanas. Ya abiertas por ti: 1." in answer
    assert brain.hide_session.watch is None and not paths.HIDE_STATE_FILE.exists()


def test_mostrar_sin_nada_minimizado():
    assert make_brain().process("/mostrar") == NOTHING_TO_SHOW


def test_cambiar_la_lista_en_silencio_vuelve_a_preguntar(on_windows):
    brain, _ = hide_brain()
    saved("whatsapp.exe")
    brain.process("/silencio")
    brain.process("sí")

    with window_conversation(brain, {}):
        answer = brain.process("/ocultar spotify")

    assert brain.hide_session.watch is None and "¿Minimizo 1 ventana de tu lista (Spotify)?" in answer


@windows_flags
def test_el_si_de_la_terminal_no_contesta_la_pregunta_de_la_ventana(on_windows, flag):
    brain, api = hide_brain(flag=flag)
    saved("whatsapp.exe")
    brain.process("modo silencioso")
    brain.process("hola")                   # la de la terminal queda sin pregunta
    state = {}

    with window_conversation(brain, state):
        assert "¿Minimizo" in brain.process("/silencio")

    brain.process("sí")
    assert api.calls == []

    with window_conversation(brain, state):
        assert "Minimicé 1 de 1 ventana." in brain.process("sí")


def test_el_si_de_la_ventana_no_contesta_la_pregunta_de_la_terminal(on_windows):
    brain, api = hide_brain()
    saved("whatsapp.exe")
    brain.process("/silencio")

    with window_conversation(brain, {}):
        brain.process("sí")

    assert api.calls == []


@windows_flags
def test_una_pregunta_de_un_silencio_anterior_no_vale(on_windows, flag):
    brain, api = hide_brain(flag=flag)
    saved("whatsapp.exe")
    brain.process("/silencio")

    with window_conversation(brain, {}):
        brain.process("/sin silencio")
        brain.process("/silencio")

    assert brain.process("sí") == STALE and api.calls == []


@pytest.mark.parametrize("between", ["/ventana", "", "/calibrar voz"])
def test_lo_que_no_llega_a_brain_olvida_la_pregunta(on_windows, capsys, between):
    brain, api = hide_brain()
    saved("whatsapp.exe")

    interactive(brain, ["/silencio", between, "sí", "/salir"], capsys)

    assert api.calls == []


def test_en_el_modo_interactivo_el_si_siguiente_minimiza(on_windows, capsys):
    brain, api = hide_brain()
    saved("whatsapp.exe")

    out = interactive(brain, ["/silencio", "s"], capsys)

    assert "Minimicé 1 de 1 ventana." in out and api.shown() == [1]


def test_fuera_de_windows_los_comandos_avisan(monkeypatch):
    monkeypatch.setattr(hw, "unsupported_reason", lambda platform=None: hw.UNSUPPORTED)
    brain = make_brain()

    assert brain.process("/ocultar") == hw.UNSUPPORTED
    saved("whatsapp.exe")
    assert hw.UNSUPPORTED in brain.process("/silencio")


def test_la_lista_rota_no_rompe_el_silencio(on_windows):
    paths.HIDE_LIST_FILE.parent.mkdir(parents=True)
    paths.HIDE_LIST_FILE.write_text("{", encoding="utf-8")

    answer = make_brain().process("/silencio")

    assert "Modo silencioso" in answer and "No puedo ocultar ventanas" in answer


def test_el_titulo_privado_no_aparece_en_ningun_lado(on_windows):
    brain, api = hide_brain(flag=True)
    outputs = [brain.process(t) for t in ("/ocultar", "/ocultar whatsapp:chat", "/silencio", "sí")]

    assert api.shown() == [1]
    files = [p.read_text(encoding="utf-8") for p in (paths.HIDE_STATE_FILE, paths.HIDE_LIST_FILE,
                                                     paths.PERMISSIONS_AUDIT_FILE)]
    assert all(PRIVATE not in text and "Mamá" not in text for text in [*outputs, *files])
    assert "whatsapp" not in files[2].lower()
    assert brain.provider_router.history == []


# ---------------------------------------------------------------- paso 4: arranque, salida y vigilancia

def left_minimized(api, *apps):
    """Como queda tras salir en silencio o tras una caída."""
    hw.minimize(api, listed(api, *apps))
    api.calls.clear()


def test_al_arrancar_pregunta_y_un_si_restaura(on_windows, capsys):
    brain, api = hide_brain()
    left_minimized(api, "whatsapp.exe", "chrome.exe")

    out = interactive(brain, ["s", "/salir"], capsys)

    assert "dejé 3 ventanas sin restaurar. ¿Restauro? (s/N)" in out
    assert "Restauré 3 ventanas." in out and api.shown(hw.SW_SHOWNOACTIVATE) == [3, 2, 1]
    assert hide_outcomes() == []          # restaurar no pasa por permisos


@pytest.mark.parametrize("lines", [["n"], ["hola", "s"], ["", "s"], []])
def test_al_arrancar_sin_un_si_inmediato_no_restaura(on_windows, capsys, lines):
    brain, api = hide_brain()
    left_minimized(api, "whatsapp.exe")

    interactive(brain, [*lines, "/salir"], capsys)

    assert api.calls == [] and len(hw.load_state()) == 1


def test_al_arrancar_sin_nada_que_restaurar_no_pregunta_ni_mira_ventanas(capsys):
    assert "¿Restauro?" not in interactive(make_brain(), ["/salir"], capsys)


@pytest.mark.parametrize("ending", [["/salir"], [], ["salir"]], ids=["salir", "fin-de-entrada", "alias"])
def test_salir_en_silencio_no_restaura_y_avisa(on_windows, capsys, ending):
    brain, api = hide_brain()
    saved("whatsapp.exe")

    out = interactive(brain, ["/silencio", "s", *ending], capsys)

    assert "dejo 1 ventana sin restaurar" in out
    assert api.shown(hw.SW_SHOWNOACTIVATE) == [] and api.windows[1].iconic


def test_ctrl_c_en_silencio_no_restaura_y_avisa(on_windows, capsys):
    brain, api = hide_brain()
    saved("whatsapp.exe")
    lines = iter(["/silencio", "s"])

    def read(prompt):
        try:
            return next(lines)
        except StopIteration:
            raise KeyboardInterrupt

    launcher.interactive_mode(brain, read=read)

    assert "sin restaurar" in capsys.readouterr().out and api.windows[1].iconic


def test_sin_silencio_antes_de_salir_no_avisa(on_windows, capsys):
    brain, api = hide_brain()
    saved("whatsapp.exe")

    out = interactive(brain, ["/silencio", "s", "/sin silencio", "/salir"], capsys)

    assert "sin restaurar" not in out and not api.windows[1].iconic


def watching(on_silence="s", **config):
    brain, api = hide_brain(**config)
    saved("chrome.exe")
    brain.process("/silencio")
    brain.process(on_silence)
    api.calls.clear()
    return brain, api


def test_la_vigilancia_minimiza_las_nuevas_de_la_lista(on_windows):
    brain, api = watching()
    api.add(FakeWindow(9, 22, "chrome.exe"), top=True)
    api.add(FakeWindow(10, 44, "notas.exe"), top=True)

    brain.hide_tick()
    brain.hide_tick()

    assert api.shown() == [9] and 9 in [r["hwnd"] for r in hw.load_state()]


def test_la_vigilancia_no_vuelve_a_minimizar_la_restaurada_a_mano(on_windows):
    brain, api = watching()
    api.windows[2].iconic = False

    brain.hide_tick()

    assert api.calls == []


@pytest.mark.parametrize("stop", ["no", "/mostrar", "/sin silencio", "/ocultar nada"])
def test_sin_si_o_al_quitarlo_no_se_vigila(on_windows, stop):
    brain, api = watching("no" if stop == "no" else "s")

    if stop != "no":
        brain.process(stop)

    api.calls.clear()
    api.add(FakeWindow(9, 22, "chrome.exe"), top=True)
    brain.hide_tick()

    assert api.calls == []


def test_antes_del_si_no_se_vigila(on_windows):
    brain, api = hide_brain()
    saved("chrome.exe")
    brain.process("/silencio")
    api.add(FakeWindow(9, 22, "chrome.exe"), top=True)

    brain.hide_tick()

    assert api.calls == []


def test_si_la_vigilancia_falla_se_apaga_y_lo_dice_sin_nombres(on_windows):
    brain, api = watching()
    api.enum_windows = lambda: (_ for _ in ()).throw(OSError("chrome.exe"))

    brain.hide_tick()
    notice = brain.take_hide_notice()

    assert brain.hide_session.watch is None and "Dejé de vigilar" in notice and "chrome" not in notice
    assert brain.take_hide_notice() is None


def test_el_hilo_da_vueltas_y_se_para():
    turns = threading.Event()
    brain = SimpleNamespace(settings={"ocultar_ventanas": {"intervalo_s": 0}}, hide_tick=turns.set)

    watcher = launcher.start_hide_watcher(brain)
    watcher.interval = 0.01

    assert turns.wait(3)
    watcher.stop()
    assert not watcher.thread.is_alive()


def test_la_vigilancia_se_puede_apagar():
    brain = SimpleNamespace(settings={"ocultar_ventanas": {"vigilar_nuevas": False}}, hide_tick=lambda: None)

    assert launcher.start_hide_watcher(brain) is None


# ---------------------------------------------------------------- hallazgos de la revisión

@windows_flags
@pytest.mark.parametrize("meanwhile", ["/ocultar whatsapp", "/mostrar", "/ocultar nada"])
def test_si_desde_la_ventana_cambia_algo_el_si_de_la_terminal_no_vale(on_windows, flag, meanwhile):
    brain, api = hide_brain(flag=flag)
    saved("spotify.exe")
    brain.process("/silencio")

    with window_conversation(brain, {}):
        brain.process(meanwhile)

    assert brain.process("sí") == STALE
    assert api.calls == [] and brain.hide_session.watch is None
    assert all(outcome != "preguntar→si" for outcome, _ in hide_outcomes())


def test_el_si_no_minimiza_una_app_que_la_pregunta_no_nombraba(on_windows):
    brain, api = hide_brain()
    saved("spotify.exe")
    brain.process("/silencio")
    saved("spotify.exe", "whatsapp.exe")          # la lista cambia en disco sin pasar por /ocultar

    brain.process("sí")

    assert api.shown() == [4]


def test_la_que_se_minimiza_tarde_se_puede_restaurar():
    api = desktop()
    late = []
    real_show = api.show_async
    api.show_async = lambda hwnd, cmd: late.append(hwnd) if cmd == hw.SW_SHOWMINNOACTIVE else real_show(hwnd, cmd)

    done, failed = hw.minimize(api, listed(api, "whatsapp.exe"))
    assert done == [] and [w.hwnd for w in failed] == [1]
    api.windows[1].iconic = True                  # al final obedeció

    assert hw.pending_restore(api) == 1
    assert hw.restore(api).restored == 1 and not api.windows[1].iconic


def test_con_filtro_la_que_ya_estaba_abierta_no_se_minimiza_al_cambiar_de_pestana(on_windows):
    brain, api = hide_brain()
    hw.save_list([hw.Entry("chrome.exe", "personal")])
    brain.process("/silencio")
    brain.process("sí")
    api.calls.clear()
    api.windows[3].title = "Cuenta personal - Google Chrome"      # la que estás presentando

    brain.hide_tick()

    assert api.calls == []


def test_con_filtro_la_nueva_se_minimiza_cuando_carga_su_titulo(on_windows):
    brain, api = hide_brain()
    hw.save_list([hw.Entry("chrome.exe", "personal")])
    brain.process("/silencio")
    brain.process("sí")
    api.calls.clear()
    api.add(FakeWindow(9, 22, "chrome.exe", title="Nueva pestaña"), top=True)
    brain.hide_tick()
    assert api.calls == []

    api.windows[9].title = "Banco personal"
    brain.hide_tick()

    assert api.shown() == [9]


@pytest.mark.parametrize("text", ["/ocultar what", "/ocultar o", "/ocultar 3"])
def test_en_la_terminal_en_silencio_ni_partes_ni_numeros(on_windows, text):
    brain, api = hide_brain()
    brain.process("/ocultar")                     # la lista numerada de antes de compartir
    brain.process("/silencio")

    answer = brain.process(text)

    assert "solo vale el nombre completo" in answer and "WhatsApp" not in answer
    assert hw.load_list() == [] and api.calls == []


def test_en_la_terminal_en_silencio_el_nombre_completo_si_vale(on_windows):
    brain, _ = hide_brain()
    brain.process("/silencio")

    assert "¿Minimizo 1 ventana de tu lista (WhatsApp)?" in brain.process("/ocultar whatsapp")


# ---------------------------------------------------------------- paso 5: valores por defecto

def test_defaults_tiene_la_clave():
    config = json.loads(paths.DEFAULTS_FILE.read_text(encoding="utf-8"))["ocultar_ventanas"]

    assert set(config["excluir"]) == hw.ALWAYS_EXCLUDED
    assert config["vigilar_nuevas"] is True and config["intervalo_s"] == 2


def test_al_salir_dice_si_una_minimizada_ya_no_figura_minimizada(on_windows, capsys):
    brain, api = hide_brain()
    saved("whatsapp.exe")
    interactive(brain, ["/silencio", "s", "/salir"], capsys)
    records = hw.load_state()
    # Una segunda ventana que Asia minimizó y que ya no está: su app la cerró o la escondió.
    hw.save_state(records + [{**records[0], "hwnd": 999999}])

    warning = brain.hidden_warning()

    assert "dejo 1 ventana sin restaurar" in warning
    assert "Minimicé 2: 1 ya no figura minimizada" in warning


# ---------------------------------------------------------------- lote de la semana de pruebas (punto 2)

def test_la_maximizada_que_windows_devuelve_normal_vuelve_maximizada_y_el_foco_no_se_pierde(on_windows):
    api = desktop()
    api.windows[3].ignora_la_bandera = True        # lo que vio el 5-dic: el log decía "restauré" y salía normal
    api.focus = 1
    hw.minimize(api, listed(api, "chrome.exe"))
    api.calls.clear()

    result = hw.restore(api)

    assert api.windows[3].maximized and not api.windows[2].maximized and not api.windows[3].iconic
    assert (result.restored, result.unmaximized) == (2, 0)
    assert api.shown(hw.SW_SHOWMAXIMIZED) == [3] and api.focus == 1 and ("foco", 1) in api.calls


def test_si_nada_la_maximiza_se_dice_y_no_se_cuenta_como_bien(on_windows):
    api = desktop()
    api.windows[3].ignora_la_bandera = api.windows[3].nunca_maximiza = True
    hw.minimize(api, listed(api, "chrome.exe"))

    result = hw.restore(api)

    assert result.restored == 2 and result.unmaximized == 1


def test_sin_sin_silencio_y_con_la_normal_no_hay_segundo_intento(on_windows):
    api = desktop()
    hw.minimize(api, listed(api, "chrome.exe"))
    api.calls.clear()

    hw.restore(api)

    assert api.shown(hw.SW_SHOWMAXIMIZED) == []


def test_sin_silencio_con_la_ventana_que_ignora_la_bandera_la_deja_maximizada(on_windows, capsys):
    brain, api = hide_brain()
    api.windows[3].ignora_la_bandera = True
    saved("chrome.exe")

    out = interactive(brain, ["/silencio", "s", "/sin silencio", "/salir"], capsys)

    assert api.windows[3].maximized and "Que no volvieron maximizadas" not in out


def test_salir_avisa_no_restauro_aunque_el_silencio_ya_no_figure(on_windows, capsys):
    from core.actions.voice import SILENT_SETTING
    from core.actions.models import set_session

    brain, api = hide_brain()
    saved("whatsapp.exe")
    interactive(brain, ["/silencio", "s"], capsys)
    set_session(**{SILENT_SETTING: None})

    warning = brain.hidden_warning()

    assert "No restauro" in warning and api.windows[1].iconic and len(hw.load_state()) == 1


def test_una_lectura_mala_al_salir_no_borra_lo_que_hay_que_restaurar(on_windows, capsys):
    brain, api = hide_brain()
    saved("whatsapp.exe")
    interactive(brain, ["/silencio", "s"], capsys)
    api.windows[1].iconic = False          # al salir no se ve minimizada (lectura equivocada o ya la abriste)

    assert brain.hidden_warning() == "" and len(hw.load_state()) == 1

    api.windows[1].iconic = True            # al volver a abrir sí lo está: pregunta y restaura
    out = interactive(brain, ["s", "/salir"], capsys)

    assert "¿Restauro? (s/N)" in out and "Restauré 1 ventana." in out


def test_el_foco_vuelve_adonde_estaba_antes_de_restaurar_y_una_reminimizada_no_se_toca(on_windows):
    api = desktop()
    api.windows[3].ignora_la_bandera = True
    hw.minimize(api, listed(api, "chrome.exe"))
    api.focus = 1

    hw.restore(api)

    assert api.focus == 1


# ---------------------------------------------------------------- la pila con el SetWindowPos de verdad

class WindowsDeVerdad(FakeApi):
    """Pasa por Win32Api.place_below con un SetWindowPos que se porta como el medido el 11-dic con ventanas propias
    desde un proceso sin el foco: HWND_TOP devuelve 1 y no mueve nada; HWND_TOPMOST la sube arriba del todo y la
    fija; HWND_NOTOPMOST la deja arriba de las normales (si no estaba fija, nada); debajo de otra, sí."""

    def place_below(self, hwnd, above):
        return hw.Win32Api.place_below(SimpleNamespace(user32=self), hwnd, above)

    def SetWindowPos(self, hwnd, above, *_):
        window = self.windows[hwnd]

        if above == hw.HWND_TOP:
            return 1

        if above == hw.HWND_NOTOPMOST and not window.ex_style & hw.WS_EX_TOPMOST:
            return 1

        self.order.remove(hwnd)

        if above == hw.HWND_TOPMOST:
            window.ex_style |= hw.WS_EX_TOPMOST
            self.order.insert(0, hwnd)
        elif above == hw.HWND_NOTOPMOST:
            window.ex_style &= ~hw.WS_EX_TOPMOST
            fijas = [i for i, h in enumerate(self.order) if self.windows[h].ex_style & hw.WS_EX_TOPMOST]
            self.order.insert(max(fijas) + 1 if fijas else 0, hwnd)
        else:
            self.order.insert(self.order.index(above) + 1, hwnd)

        return 1


def test_con_la_ventanita_siempre_encima_las_restauradas_no_se_quedan_al_fondo():
    # Lo que se vio en tu PC: la de más arriba (debajo solo de la ventanita) pedía HWND_TOP, Windows lo ignoraba y
    # se quedaba al fondo; la de debajo se colocaba bajo ella, así que también.
    api = WindowsDeVerdad(
        FakeWindow(9, 99, "terminal.exe", title="Asia", ex_style=hw.WS_EX_TOPMOST),
        FakeWindow(1, 11, "WhatsApp.exe"),
        FakeWindow(2, 22, "chrome.exe"),
        FakeWindow(4, 33, "Spotify.exe"),
    )
    api.focus = 9
    antes = list(api.order)
    hw.minimize(api, listed(api, "whatsapp.exe", "chrome.exe"))

    assert hw.restore(api).restored == 2
    assert api.order == antes
    assert not any(w.ex_style & hw.WS_EX_TOPMOST for h, w in api.windows.items() if h != 9)


def test_no_toca_una_ventana_cuya_duena_o_cuya_paleta_es_siempre_encima():
    # Revisión del 11-dic: "ya no siempre encima" también se lo quita a su dueña y a sus ventanas propias.
    llamadas = []

    class User32:
        owners = {10: 0, 20: 10}                                  # 20 es una paleta de 10

        def GetWindow(self, hwnd, kind):
            return self.owners.get(hwnd, 0)

        def SetWindowPos(self, hwnd, above, *_):
            llamadas.append((hwnd, above))
            return 1

    estilos = {10: 0, 20: hw.WS_EX_TOPMOST}
    yo = SimpleNamespace(user32=User32(), ex_style=lambda h: estilos.get(h, 0), enum_windows=lambda: [20, 10])
    yo.asociada_fija = lambda h: hw.Win32Api.asociada_fija(yo, h)

    assert hw.Win32Api.asociada_fija(yo, 10) is True
    assert hw.Win32Api.place_below(yo, 10, hw.HWND_TOP) is False
    assert llamadas == []

    estilos[20] = 0

    assert hw.Win32Api.asociada_fija(yo, 10) is False
    assert hw.Win32Api.place_below(yo, 10, hw.HWND_TOP) is True
    assert [a for _, a in llamadas] == [hw.HWND_TOPMOST, hw.HWND_NOTOPMOST]
