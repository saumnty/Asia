"""2.x: la capa de proveedores enganchada a Brain. Proveedores falsos; sin red ni modelos."""
from types import SimpleNamespace

import pytest

from providers.capa import Proveedor, RegistroGastos

from core.gastos.libro import LibroGastos
from core.permissions import PermissionEngine
from core.x2 import cableado

PEDIDO = {"asia_2_x": True, "proveedores_2x": {"externos": ["gemini"]}}


def si(p, d):
    return "sí", "texto"


class Externo(Proveedor):
    nombre, local = "gemini", False

    def __init__(self):
        self.llamadas = []

    def completar(self, mensajes, **opciones):
        self.llamadas.append(mensajes)
        return "externo"


def montar(tmp_path, settings, local=lambda prompt: "local", ask=si, modo="normal"):
    brain, externo = SimpleNamespace(settings=settings), Externo()
    engine = PermissionEngine(folders=[tmp_path], mode=modo)
    puesto = cableado.proveedores(brain, engine, ask, externos=[externo], chat_local=local,
                                  registro=RegistroGastos(libro=LibroGastos(tmp_path / "g.jsonl")))
    return brain, externo, puesto


def roto(prompt):
    raise RuntimeError("sin Ollama")


def test_sin_flag_o_sin_pedirlo_no_cambia_nada(tmp_path):
    for settings in ({}, {"asia_2_x": True}, {"proveedores_2x": {"externos": ["gemini"]}},
                     {"asia_2_x": True, "proveedores_2x": {"externos": ["otro"]}}):
        brain, _, puesto = montar(tmp_path, settings)
        assert not puesto and not hasattr(brain, "extraction_chat_factory")


def test_el_local_va_primero_y_nada_sale(tmp_path):
    brain, externo, puesto = montar(tmp_path, dict(PEDIDO))
    assert puesto and brain.extraction_chat_factory()("pregunta") == "local" and not externo.llamadas
    assert brain.completador_2x.capa.libro.limites["usd_mes"] == 5.0
    assert not hasattr(brain, "m_chat_factory")                      # /m no se toca


def test_si_el_local_falla_el_externo_pregunta(tmp_path):
    preguntas = []
    brain, externo, _ = montar(tmp_path, dict(PEDIDO), local=roto, ask=lambda p, d: preguntas.append(p) or si(p, d))
    assert brain.extraction_chat_factory()("p") == "externo" and len(externo.llamadas) == 1 and len(preguntas) == 1


def test_el_tope_mensual_cuenta_y_corta(tmp_path):
    brain, externo, _ = montar(tmp_path, dict(PEDIDO), local=roto)
    chat = brain.extraction_chat_factory()
    chat("x" * 400_000)
    assert brain.completador_2x.gastado_mes() > 0
    brain.completador_2x.capa.libro.limites["usd_mes"] = brain.completador_2x.gastado_mes()
    assert chat("x" * 400_000) == "" and len(externo.llamadas) == 1


def test_sin_si_o_en_modo_local_no_sale(tmp_path):
    for ask, modo in ((None, "normal"), (si, "local")):
        brain, externo, _ = montar(tmp_path, dict(PEDIDO), local=roto, ask=ask, modo=modo)
        assert brain.extraction_chat_factory()("p") == "" and not externo.llamadas


def test_al_quitar_la_clave_se_desengancha(tmp_path):
    brain, _, _ = montar(tmp_path, dict(PEDIDO))
    brain.settings = {"asia_2_x": True}
    assert cableado.proveedores(brain, None, si) is False and brain.extraction_chat_factory is None


def test_aprender_pasa_por_el_cableado_solo_con_el_flag(tmp_path, monkeypatch):
    from core.actions.comandos_2_0 import Comandos2Actions

    llamadas = []
    monkeypatch.setattr(cableado, "proveedores", lambda *args: llamadas.append(args))

    for settings, veces in (({}, 0), ({"asia_2_x": True}, 1)):
        brain = Comandos2Actions()
        brain.settings, brain.extraction_chat_factory = settings, lambda: None
        brain.sesion_permisos = lambda: SimpleNamespace(ask=si)
        brain.new_learner(PermissionEngine(folders=[tmp_path]))
        assert len(llamadas) == veces


def test_el_aprendiz_se_rehace_al_quitar_la_clave():
    from core.actions.comandos_2_0 import Comandos2Actions

    brain, motor, hechos = Comandos2Actions(), object(), []
    brain.new_learner = lambda engine: hechos.append(1) or SimpleNamespace(engine=engine)
    brain.settings = dict(PEDIDO)
    brain.learner(motor)
    brain.learner(motor)
    brain.settings = {}
    brain.learner(motor)
    assert len(hechos) == 2


# ------------------------------------------------------------ al arrancar

def _cerebro_arranque(tmp_path, settings):
    pedidos = []

    def sesion():
        pedidos.append(1)
        return SimpleNamespace(motor=lambda: PermissionEngine(folders=[tmp_path]), ask=si)

    return SimpleNamespace(settings=settings, sesion_permisos=sesion), pedidos


def test_al_arrancar_sin_pedir_proveedores_ni_se_crea_el_motor(tmp_path):
    for settings in ({}, {"asia_2_x": True}, {"proveedores_2x": {"externos": ["gemini"]}}):
        brain, pedidos = _cerebro_arranque(tmp_path, settings)
        assert cableado.arrancar(brain) is None and not pedidos and not hasattr(brain, "completador_2x")


def test_al_arrancar_con_proveedores_pedidos_queda_enganchado(tmp_path, monkeypatch):
    monkeypatch.setitem(cableado.EXTERNOS, "gemini", Externo)
    brain, _ = _cerebro_arranque(tmp_path, dict(PEDIDO))
    assert cableado.arrancar(brain) is None and brain.completador_2x is not None
    assert not hasattr(brain, "m_chat_factory")


def test_al_arrancar_unas_reglas_rotas_avisan_y_no_enganchan(tmp_path):
    def sesion():
        raise ValueError("permisos.json roto")

    brain = SimpleNamespace(settings=dict(PEDIDO), sesion_permisos=sesion)
    assert "sigue el modelo local" in cableado.arrancar(brain) and not hasattr(brain, "completador_2x")


@pytest.mark.parametrize("encendido, esperado", [(False, 0), (True, 1)])
def test_el_launcher_arranca_los_proveedores_solo_con_el_flag(monkeypatch, encendido, esperado):
    import launcher
    from config.settings_manager import SettingsManager
    from test_confidencial import make_brain

    SettingsManager().set("asia_2_x", encendido)
    llamadas = []
    monkeypatch.setattr(cableado, "arrancar", lambda brain: llamadas.append(brain))
    launcher.interactive_mode(make_brain(), read=lambda prompt="": "salir")
    assert len(llamadas) == esperado


def test_el_hash_de_la_bitacora_es_el_de_lo_ya_tapado(tmp_path, monkeypatch):
    """El chat general: SinNombre tapa dentro de la capa, y el hash de external_audit.jsonl y del motor es de lo que
    sale (con «el usuario»), el mismo que da /preguntar."""
    import json

    from core import paths
    from core.audit import prompt_hash
    from core.x2 import proveedores as pv

    monkeypatch.setattr(paths, "EXTERNAL_AUDIT_FILE", tmp_path / "logs" / "external_audit.jsonl")
    externo = Externo()
    envuelto = pv.SinNombre(externo, lambda: ["Santiago"])
    engine = PermissionEngine(folders=[tmp_path], mode="normal")
    completador = pv.crear({"asia_2_x": True}, engine, [envuelto], {"cadenas": {"general": ["gemini"]}},
                           RegistroGastos(libro=LibroGastos(tmp_path / "g.jsonl")))
    completador.completar([{"role": "user", "content": "Hola, soy Santiago"}], dominio="general", ask=si)

    tapado = [{"role": "user", "content": "Hola, soy el usuario"}]
    assert externo.llamadas == [tapado]
    entradas = [json.loads(linea) for linea in paths.EXTERNAL_AUDIT_FILE.read_text(encoding="utf-8").splitlines()]
    assert [e["sha256"] for e in entradas] == [prompt_hash(tapado)]
    assert prompt_hash([{"role": "user", "content": "Hola, soy Santiago"}]) not in json.dumps(entradas)


def test_el_hash_de_un_externo_que_tapa_secretos_es_el_de_lo_que_sale(tmp_path, monkeypatch):
    import json

    from core import paths
    from core.audit import prompt_hash
    from core.x2 import proveedores as pv
    from providers.capa import GeminiAdaptador

    monkeypatch.setattr(paths, "EXTERNAL_AUDIT_FILE", tmp_path / "logs" / "external_audit.jsonl")
    vistos = []
    gemini = GeminiAdaptador(fabrica=lambda: type("G", (), {"complete": lambda self, m, **o: vistos.append(m) or "ok"})())
    completador = pv.crear({"asia_2_x": True}, PermissionEngine(folders=[tmp_path], mode="normal"),
                           [pv.SinNombre(gemini, lambda: ["Santiago"])], {"cadenas": {"general": ["gemini"]}},
                           RegistroGastos(libro=LibroGastos(tmp_path / "g.jsonl")))
    completador.completar([{"role": "user", "content": "Soy Santiago, PIN: 4821"}], dominio="general", ask=si)

    salio = vistos[0]
    assert "4821" not in str(salio) and "Santiago" not in str(salio)
    entradas = [json.loads(linea) for linea in paths.EXTERNAL_AUDIT_FILE.read_text(encoding="utf-8").splitlines()]
    assert [e["sha256"] for e in entradas] == [prompt_hash(salio)]
