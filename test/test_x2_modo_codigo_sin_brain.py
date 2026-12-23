"""El modo código sin brain nunca da traceback, y el script de la prueba real siempre le pasa uno."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

from core.permissions import PermissionEngine
from core.x2 import debate, modo_codigo as mc

RAIZ = Path(__file__).resolve().parents[1]


def _script():
    sys.path.insert(0, str(RAIZ))
    spec = importlib.util.spec_from_file_location("probar_modo_codigo_real", RAIZ / "test" / "manual" / "probar_modo_codigo_real.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_completador_local_sin_brain_da_motivo_claro():
    for brain in (None, SimpleNamespace()):
        completador, motivo = debate.completador_local(brain, None)
        assert completador is None and "brain" in motivo


def test_comandos_sin_brain_no_truenan():
    motor = PermissionEngine(folders=[])
    for brain in (None, SimpleNamespace()):
        for salida in (mc.comando_codigo(brain, "estado", motor, lambda *a: ("no", "texto")),
                       mc.pedido_en_modo(brain, "explica README.md", motor, lambda *a: ("no", "texto"))):
            assert "brain" in salida and "Traceback" not in salida


def test_pedido_facil_sin_modelo_local_ni_brain_responde_con_mensaje(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    m = mc.ModoCodigo({"asia_2_x": True}, PermissionEngine(folders=[tmp_path]), lambda *a: ("no", "texto"), None, estado_dir=tmp_path / "e")
    try:
        m._modelo_local()
    except mc.ErrorModoCodigo as error:
        assert "brain" in str(error)
    else:
        raise AssertionError("debía fallar con ErrorModoCodigo")


def test_el_script_real_construye_el_modo_con_un_brain(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    script = _script()
    falso = SimpleNamespace(get=lambda *a, **k: None)
    m = script.crear_modo({"asia_2_x": True}, PermissionEngine(folders=[tmp_path]), lambda *a: ("no", "texto"), None, brain=script.crear_brain(falso))
    assert m.brain is not None and m.brain.settings is falso
