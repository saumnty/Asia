"""2.x (asia_2_x): al abrir una app, Asia mira si apareció su ventana. Ventanas falsas, sin lanzar nada."""
import pytest

from core import apps_verificadas as av
from core import hide_windows as hw
from tools import app_tool
from tools.app_tool import AppTool
from ventanas_falsas import FakeApi, FakeWindow


class Ajustes:
    def __init__(self, valor=True):
        self.valor = valor

    def get(self, clave, defecto=None):
        return self.valor if clave == "asia_2_x" else defecto


class Escritorio(FakeApi):
    """Una ventana nueva aparece después de `tras` esperas (None: nunca)."""

    def __init__(self, *windows, nueva=None, tras=2):
        super().__init__(*windows)
        self.nueva, self.tras, self.esperas = nueva, tras, 0

    def sleep(self, seconds):
        super().sleep(seconds)
        self.esperas += 1

        if self.nueva is not None and self.esperas == self.tras and self.nueva.hwnd not in self.windows:
            self.add(self.nueva, top=True)


def chrome(hwnd=1, pid=11):
    return FakeWindow(hwnd, pid, "chrome.exe", title="x")


def herramienta(tmp_path, api, flag=True, lanzado=None, monkeypatch=None):
    tool = AppTool(config_file=tmp_path / "apps.json")
    tool.settings = Ajustes(flag)
    tool.api_ventanas = api
    monkeypatch.setattr(app_tool, "launch", lambda comando: (lanzado if lanzado is not None else []).append(comando))
    monkeypatch.setattr(app_tool, "target_of", lambda c: {"chrome": r"C:\Apps\chrome.exe", "calc": r"C:\Windows\calc.exe",
                                                          "spotify:": "spotify:"}.get(c))
    return tool


def test_con_el_flag_y_una_ventana_nueva_dice_que_la_vio(tmp_path, monkeypatch):
    api = Escritorio(nueva=chrome())

    assert herramienta(tmp_path, api, monkeypatch=monkeypatch).start("Chrome", "chrome") == \
        "Abrí Chrome: apareció su ventana."
    assert api.esperas == 2                                  # no esperó los 6 s: paró al verla


def test_si_ya_estaba_abierta_y_no_sale_ventana_nueva_no_afirma_que_abrio(tmp_path, monkeypatch):
    api = Escritorio(chrome())

    texto = herramienta(tmp_path, api, monkeypatch=monkeypatch).start("Chrome", "chrome")

    assert texto.startswith("Lancé Chrome; ya tenía ventanas abiertas") and "Abrí" not in texto


def test_si_no_aparece_nada_lo_dice_con_el_tiempo(tmp_path, monkeypatch):
    api = Escritorio()

    texto = herramienta(tmp_path, api, monkeypatch=monkeypatch).start("Chrome", "chrome")

    assert texto == "Lancé Chrome, pero no vi su ventana en 6 s. Puede tardar; si no aparece, dímelo."
    assert api.slept == pytest.approx(av.ESPERA_S, abs=av.PASO_S)


def test_sin_el_flag_es_el_mensaje_de_siempre_y_ni_mira_ventanas(tmp_path, monkeypatch):
    api = Escritorio(nueva=chrome())
    tool = herramienta(tmp_path, api, flag=False, monkeypatch=monkeypatch)

    assert tool.start("Chrome", "chrome") == "Abriendo Chrome." and api.esperas == 0


@pytest.mark.parametrize("comando", ["spotify:", "desconocida"])
def test_lo_que_no_se_sabe_identificar_no_afirma_nada(tmp_path, monkeypatch, comando):
    api = Escritorio()

    assert herramienta(tmp_path, api, monkeypatch=monkeypatch).start("X", comando) == "Abriendo X, pero no puedo comprobar si apareció su ventana." and api.esperas == 0


def test_una_app_de_la_tienda_se_reconoce_por_su_paquete(tmp_path, monkeypatch):
    nueva = FakeWindow(5, 55, "Spotify.exe", title="x")
    api = Escritorio(nueva=nueva)
    api.paths[55] = r"C:\Program Files\WindowsApps\SpotifyAB.SpotifyMusic_1.2.3_x64__zpdnekdrzrea0\Spotify.exe"
    comando = r"explorer.exe shell:AppsFolder\SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"

    assert herramienta(tmp_path, api, monkeypatch=monkeypatch).start("Spotify", comando) == \
        "Abrí Spotify: apareció su ventana."


def test_si_no_se_pudo_lanzar_sigue_diciendo_el_error_y_no_espera(tmp_path, monkeypatch):
    api = Escritorio()
    tool = herramienta(tmp_path, api, monkeypatch=monkeypatch)
    monkeypatch.setattr(app_tool, "launch", lambda comando: (_ for _ in ()).throw(FileNotFoundError("no está")))

    assert tool.start("Chrome", "chrome") == "No pude abrir Chrome. Error: no está" and api.esperas == 0


def test_un_fallo_al_mirar_las_ventanas_no_cambia_que_se_abrio(tmp_path, monkeypatch):
    class Rota(Escritorio):
        def enum_windows(self):
            raise OSError("user32")

    assert herramienta(tmp_path, Rota(), monkeypatch=monkeypatch).start("Chrome", "chrome") == "Abriendo Chrome, pero no puedo comprobar si apareció su ventana."


def test_identidad():
    buscar = lambda c: {"chrome": r"C:\x\Chrome.EXE", "run.bat": r"C:\x\run.bat", "wt": r"C:\x\wt.exe"}.get(c)

    assert av.identidad("chrome", buscar) == ("exe", "chrome.exe")
    assert av.identidad(r"explorer.exe shell:AppsFolder\A.B_c!App", buscar) == ("paquete", "a.b")
    assert av.identidad("run.bat", buscar) is None and av.identidad("wt", buscar) is None
    assert av.identidad("", buscar) is None and av.identidad(None, buscar) is None


def test_no_afirma_con_ventanas_de_otra_app(tmp_path, monkeypatch):
    api = Escritorio(nueva=FakeWindow(7, 77, "firefox.exe", title="x"))

    texto = herramienta(tmp_path, api, monkeypatch=monkeypatch).start("Chrome", "chrome")

    assert texto.startswith("Lancé Chrome, pero no vi su ventana")


def test_sin_ajustes_puestos_por_brain_lee_los_de_asia(tmp_path, monkeypatch, flag_apagado):
    from config.settings_manager import SettingsManager

    api = Escritorio(nueva=chrome())
    tool = herramienta(tmp_path, api, monkeypatch=monkeypatch)
    tool.settings = None

    assert tool.start("Chrome", "chrome") == "Abriendo Chrome."             # sin la clave en settings: apagado

    SettingsManager().set("asia_2_x", True)

    assert tool.start("Chrome", "chrome") == "Abrí Chrome: apareció su ventana."


def test_la_calculadora_se_verifica_aunque_calc_exe_se_haga_a_un_lado(tmp_path, monkeypatch):
    nueva = FakeWindow(7, 77, "CalculatorApp.exe", title="Calculadora")
    api = Escritorio(nueva=nueva)

    assert herramienta(tmp_path, api, monkeypatch=monkeypatch).start("la calculadora", "calc") == \
        "Abrí la calculadora: apareció su ventana."


def test_si_la_calculadora_no_aparece_lo_dice_en_vez_de_afirmar_que_se_abrio(tmp_path, monkeypatch):
    texto = herramienta(tmp_path, Escritorio(), monkeypatch=monkeypatch).start("la calculadora", "calc")
    assert texto == "Lancé la calculadora, pero no vi su ventana en 6 s. Puede tardar; si no aparece, dímelo."


def test_identidad_de_calc_es_la_de_todos_sus_nombres():
    quien = av.identidad("calc", lambda c: r"C:\Windows\System32\calc.exe")
    assert quien[0] == "alguno" and {"calculatorapp.exe", "calc.exe"} <= set(quien[1])


def test_si_no_se_pueden_mirar_las_ventanas_lo_dice(tmp_path, monkeypatch):
    lanzado = []
    tool = herramienta(tmp_path, Escritorio(), lanzado=lanzado, monkeypatch=monkeypatch)
    tool.api_ventanas = lambda: (_ for _ in ()).throw(OSError("sin api"))

    assert tool.start("Chrome", "chrome") == "Abriendo Chrome, pero no puedo comprobar si apareció su ventana."
    assert lanzado == ["chrome"]
