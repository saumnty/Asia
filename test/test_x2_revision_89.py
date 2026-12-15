"""Arreglos de la revisión de los escritores y de la voz sin manos. Sin micrófono ni teclado."""
import pytest

import launcher
from config.settings_manager import SettingsManager
from core.actions.voice import VOICE_SETTING
from core.brain import Brain, SOLO_LLAMANDO
from core.permissions import PermissionEngine, puente
from core.x2 import escritores as es
from core.x2 import voz_manos
from test_launcher import FakeBrain

ON = {"asia_2_x": True}


@pytest.fixture(autouse=True)
def limpio(monkeypatch):
    monkeypatch.setattr(SettingsManager, "overrides", {})
    yield
    puente.entrada("texto")


def motor(tmp_path):
    return PermissionEngine(folders=[tmp_path])


def test_un_protegido_no_se_lee_ni_se_da_su_huella(tmp_path, monkeypatch):
    from pathlib import Path

    from core import paths

    leidos = []
    original = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: leidos.append(self) or original(self))
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "settings.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(paths, "PROJECT_ROOT", tmp_path)

    r = es.escribir(ON, motor(tmp_path), tmp_path / "config" / "settings.json", "json", {"a": 1})

    assert not r.ok and r.sha256 == "" and leidos == []


def test_fuera_de_tus_carpetas_no_da_la_huella_sin_tu_si(tmp_path):
    dentro, fuera = tmp_path / "dentro", tmp_path / "fuera"
    dentro.mkdir(), fuera.mkdir()
    (fuera / "a.json").write_text("{}", encoding="utf-8")

    r = es.escribir(ON, motor(dentro), fuera / "a.json", "json", {"a": 1})

    assert not r.ok and r.sha256 == ""


@pytest.mark.parametrize("nombre", ["NUL.txt", "con.txt", "COM1.txt", "lpt9 .txt"])
def test_nombres_de_dispositivo(tmp_path, nombre):
    assert "reservado" in es.escribir(ON, motor(tmp_path), tmp_path / nombre, "texto", "x").mensaje


def test_en_markdown_no_quedan_enlaces_ni_imagenes():
    md = es.a_markdown([("parrafo", "![p](http://x.invalid/a.png) y \\[z](javascript:1)")]).decode()

    assert "![p]" not in md and "\\[p\\]" in md and "\\\\\\[z" in md


@pytest.mark.parametrize("action", ["remember", "forget", "create_file", "append_file", "run_sandbox",
                                    "generate_code", "index_project_rag"])
def test_en_la_seguida_no_se_hacen_cambios(action):
    brain = Brain.__new__(Brain)
    puente.entrada(puente.SEGUIDA)
    assert brain.solo_llamando(action) == SOLO_LLAMANDO
    puente.entrada("voz")
    assert brain.solo_llamando(action) is None


def test_en_la_seguida_se_lee_y_se_abre_y_no_cambia_el_modo():
    brain = Brain.__new__(Brain)
    puente.entrada(puente.SEGUIDA)

    assert all(brain.solo_llamando(a) is None for a in ("chat", "read_file", "open_app", "recall"))
    assert brain.process_labeled("modo abierto") == SOLO_LLAMANDO
    assert puente.via_actual() not in ("texto", "voz")


def test_con_algo_pendiente_la_tecla_no_escucha():
    brain = FakeBrain("x", **{**ON, VOICE_SETTING: True, voz_manos.PULSAR: True})
    brain.tecla_2x = lambda: True
    brain.pending_file = ("x",)
    lector = type("L", (), {"interrupt": lambda self, linea: None})()

    assert launcher.start_talk_key(object(), lector, brain) is None


def test_la_tecla_solo_cuenta_con_asia_delante(monkeypatch):
    """Se compara el PID de la ventana activa con el de Asia y su terminal, no solo el handle."""
    monkeypatch.setattr(voz_manos, "_propios", lambda: frozenset({100, 200}))
    duenos = {11: 100, 12: 200, 13: 300}                      # ventana -> pid
    monkeypatch.setattr(voz_manos, "_pid_de", lambda ventana: duenos.get(ventana, 0))
    monkeypatch.setattr(voz_manos, "_consola", lambda: 10)

    # (ventana activa, la de /pulsar on, esperado). Sin PID conocido (20) solo vale el handle anotado.
    for activa, anotada, esperado in ((11, 99, True), (12, 99, True), (13, 13, True), (13, 99, False), (0, 0, False),
                                      (10, 10, True), (20, 20, True), (20, 99, False)):
        monkeypatch.setattr(voz_manos, "_primer_plano", lambda activa=activa: activa)
        assert voz_manos.en_foco(anotada) is esperado, (activa, anotada)


def test_la_cadena_de_asia_llega_a_la_terminal_y_para_en_el_explorador():
    #            pid: (padre, ejecutable, creado)
    tabla = {1: (0, "explorer.exe", 1), 2: (1, "windowsterminal.exe", 2), 3: (2, "openconsole.exe", 3),
             4: (3, "pwsh.exe", 4), 5: (4, "python.exe", 5), 6: (1, "notepad.exe", 6)}

    assert voz_manos.pids_de_asia(tabla, 5) == {2, 3, 4, 5}        # Windows Terminal sí; el Explorador y el Bloc, no
    assert voz_manos.pids_de_asia(tabla, 5, consola=77) == {2, 3, 4, 5, 77}
    assert voz_manos.pids_de_asia({}, 5) == {5}                      # sin tabla (otro sistema): solo ella


def test_un_padre_reutilizado_o_un_ciclo_no_amplian_la_cadena():
    reutilizado = {9: (8, "pwsh.exe", 50), 8: (0, "cmd.exe", 99)}   # el «padre» nació después: ese pid es de otro
    assert voz_manos.pids_de_asia(reutilizado, 9) == {9}
    ciclo = {1: (2, "cmd.exe", 1), 2: (1, "cmd.exe", 1)}
    assert voz_manos.pids_de_asia(ciclo, 1) == {1, 2}
    assert voz_manos.pids_de_asia({1: (1, "cmd.exe", 1)}, 1) == {1}


def test_un_programa_con_muchas_ventanas_corta_la_cadena_y_sin_hora_de_creacion_no_se_fia():
    vscode = {1: (0, "code.exe", 1), 2: (1, "pwsh.exe", 2), 3: (2, "python.exe", 3)}
    assert voz_manos.pids_de_asia(vscode, 3) == {2, 3}            # VS Code (Ctrl+Espacio es su IntelliSense) no cuenta
    sin_hora = {1: (0, "pwsh.exe", 0), 2: (1, "python.exe", 5)}
    assert voz_manos.pids_de_asia(sin_hora, 2) == {2}


def test_pulsar_on_calcula_la_cadena_de_procesos_al_encender(monkeypatch):
    monkeypatch.setattr(voz_manos, "_PROPIOS", None)
    monkeypatch.setattr(voz_manos, "_procesos", lambda: {5: (0, "python.exe", 1)})
    monkeypatch.setattr(voz_manos.os, "getpid", lambda: 5)
    monkeypatch.setattr(voz_manos, "_consola", lambda: 0)
    assert voz_manos._propios() == {5} and voz_manos._PROPIOS == {5}
    monkeypatch.setattr(voz_manos, "_PROPIOS", None)
