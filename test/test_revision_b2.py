"""Los hallazgos de la revisión de permisos y privacidad de B2. Todo en tmp_path."""
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

import launcher
from config.settings_manager import SettingsManager
from core import paths
from core.actions.memory import MemoryActions
from core.permissions import Request, puente
from core.permissions.sesion import PreguntaCancelada, SesionPermisos
from core.permissions.undo import write_file
from core.programacion import Almacen
from test_comandos_2_0_brain import brain, work  # noqa: F401 (fixtures)
from test_sesion_permisos import encender, sesion, sin_hilos  # noqa: F401 (sesion es un fixture)


def reglas(*rules):
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text(json.dumps({"reglas": [
        {"id": f"r{i}", "efecto": "prohibido", **r} for i, r in enumerate(rules)]}), encoding="utf-8")


# 1. La oferta de investigar y el borrado de lo aprendido no dejan permiso de sesión.
@pytest.mark.parametrize("accion,nivel", [("consultar", "red"), ("borrar", "escribir")])
def test_un_si_en_esta_sesion_a_lo_aprendido_vale_una_vez(brain, accion, nivel):  # noqa: F811
    engine = brain.sesion_permisos().motor()
    request = Request("aprendizaje", accion, "web", nivel=nivel, etiquetas=frozenset({"publica"}))

    def pedir():
        return brain.correr_con_permisos("x", lambda ask: str(engine.authorize(request, ask).permitido))

    assert "s/N" in pedir()
    assert brain.process("sí en esta sesión") == "True"
    assert engine.grants == [] and "s/N" in pedir()


# 2. "prohibido leer carpeta" para el resumen del proyecto antes de leerla.
@pytest.mark.parametrize("flag", [False, True])
def test_prohibido_leer_la_carpeta_para_el_resumen(tmp_path, monkeypatch, flag):
    encender() if flag else SettingsManager.set_overrides({"asia_2_0": False})
    (tmp_path / "secreto").mkdir()
    monkeypatch.chdir(tmp_path)
    reglas({"herramienta": "archivo", "accion": "leer", "objetivo": "**/secreto"})
    usado = []
    actions = MemoryActions()
    actions.settings = SettingsManager()
    actions.project_memory = SimpleNamespace(projects_dir=tmp_path / "proyectos",
                                             save_project_summary=lambda *a: usado.append("guardar"))
    actions.tool_registry = SimpleNamespace(execute=lambda tool, **kw: usado.append(tool) or "contenido")
    actions.provider_router = SimpleNamespace(ask=lambda prompt: usado.append("modelo") or "resumen")
    actions.active_project = lambda: "asia"
    actions.limit = lambda name: {}

    answer = actions.handle_summarize_and_save_project("", {"folder_path": "secreto"})

    if flag:
        assert answer.startswith("No lo hago:") and usado == []
    else:
        assert usado == ["read_folder_context", "modelo", "guardar"]


def test_sin_regla_el_modo_local_deja_resumir(tmp_path, monkeypatch):
    encender(confidential_mode="local")
    monkeypatch.chdir(tmp_path)

    assert puente.vetado_leer_carpeta(".") is None


# 3. Un comando de 2.0 olvida "¿Lo busco en Wikipedia?".
def test_un_comando_de_2_0_olvida_la_oferta_de_wikipedia(brain):  # noqa: F811
    brain.offered_search = "algo reciente"

    brain.process("/permisos")

    assert brain.offered_search is None


# 4. Una corrida cancelada no vuelve a pasar por el motor.
def test_una_corrida_cancelada_no_decide_nada_mas(sesion):  # noqa: F811
    hechos = []

    def fn(ask):
        sesion.corrida.cancelada = True                     # como Ctrl+C mientras trabaja
        sesion.motor().check(Request("archivo", "leer", "a.txt"))
        hechos.append("siguió")
        return "mal"

    turno = sesion.correr(fn, "prueba")

    assert hechos == [] and turno.pendiente is None and sin_hilos()


def test_cancelar_justo_antes_de_esperar_no_deja_el_hilo_colgado(sesion):  # noqa: F811
    def fn(ask):
        corrida = sesion.corrida
        clear = corrida._entrada.clear

        def cancel_then_clear():
            corrida.cancelada = True
            corrida._entrada.set()
            clear()

        corrida._entrada.clear = cancel_then_clear

        try:
            sesion.motor().authorize(Request("archivo", "escribir", "a.txt"), ask)
        except PreguntaCancelada:
            raise

        return "mal"

    turno = sesion.correr(fn, "prueba")
    sesion.corrida.thread.join(timeout=5)

    assert turno.pendiente is None and sin_hilos()


def test_arnes_revierte_aunque_la_corrida_este_cancelada(sesion, work):  # noqa: F811
    from core import arnes

    target = work / "a.py"
    target.write_text("X = 1\n", encoding="utf-8")

    def fn(ask):
        engine, journal = sesion.motor(), puente.diario()
        result = write_file(engine, journal, target, "X = 2\n", ask=lambda *a: ("sí", "texto"))
        sesion.corrida.cancelada = True
        lote = arnes.Resultado(True, archivos=[str(target)], escrito=True,
                               _ctx=(engine, journal, ask, [result.decision.request.deshacer]))
        return arnes.revertir(lote)

    assert "Revertí" in sesion.correr(fn, "prueba").texto
    assert target.read_text(encoding="utf-8") == "X = 1\n"


# 5. El tick no crea la sesión y avisa una sola vez de un programado apartado.
def test_el_tick_no_crea_la_sesion_y_no_repite_el_aviso(brain):  # noqa: F811
    almacen = Almacen()
    almacen.ruta.parent.mkdir(parents=True, exist_ok=True)
    almacen.ruta.write_text(json.dumps({"programados": [{"id": "9", "tipo": "recordatorio", "texto": "x", "cuando": "mal"}]}), encoding="utf-8")
    later = datetime.now() + timedelta(minutes=1)

    primero, segundo = brain.reminder_tick(later), brain.reminder_tick(later)

    assert len(primero) == 1 and segundo == [] and getattr(brain, "permisos", None) is None


# 6. Sin el flag no hay hilo de recordatorios.
def test_sin_el_flag_no_arranca_el_hilo(flag_apagado):
    SettingsManager.set_overrides({"asia_2_0": False})
    brain = SimpleNamespace(reminder_tick=lambda: [], settings=SettingsManager())

    assert launcher.start_reminder_watcher(brain) is None


def test_la_sesion_sigue_sin_ser_interactiva_por_defecto():
    assert SesionPermisos(SettingsManager()).interactiva is False
