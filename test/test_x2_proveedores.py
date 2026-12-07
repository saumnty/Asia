"""2.x (g): la capa de proveedores conectada a aprendizaje y M. Proveedores falsos; sin red."""
from providers.capa import Proveedor, RegistroGastos
from core.gastos.libro import LibroGastos
from core.permissions import PermissionEngine

from core.x2 import proveedores as pv

ON = {"asia_2_x": True}
CLAVE = "sk-secreta-1234567890abcdef"


def si(p, d):
    return "sí", "texto"


class Falso(Proveedor):
    def __init__(self, nombre, local, texto="respuesta"):
        self.nombre, self.local, self.texto, self.llamadas = nombre, local, texto, []

    def completar(self, mensajes, **opciones):
        self.llamadas.append(mensajes)
        return self.texto


def montar(tmp_path, settings=None, modo="normal", config=None, externos_con_tarifa=True):
    local, ext = Falso("ollama", True, "local"), Falso("gemini", False, "externo")
    cfg = {"cadenas": {"general": ["gemini", "ollama"], "codigo": ["gemini", "ollama"]},
           "tarifas": {"gemini": {"entrada": 1000.0, "salida": 1000.0}} if externos_con_tarifa else {}}
    cfg.update(config or {})
    engine = PermissionEngine(folders=[tmp_path], mode=modo)
    registro = RegistroGastos(libro=LibroGastos(tmp_path / "gastos.jsonl"))
    comp = pv.crear(settings if settings is not None else dict(ON), engine, [local, ext], cfg, registro)
    return comp, local, ext, engine


def test_flag_apagado_no_crea_nada(tmp_path):
    engine = PermissionEngine(folders=[tmp_path])
    assert pv.crear({}, engine, [Falso("ollama", True)]) is None
    assert pv.crear({"asia_2_x": "true"}, engine, [Falso("ollama", True)]) is None
    class B: pass
    assert pv.enganchar(B(), None) is False


def test_tope_recortado_a_5(tmp_path):
    for valor in (50, None, -1, "x", float("nan")):
        assert pv.config_segura({"presupuesto": {"mes": valor}})["presupuesto"]["mes"] == 5.0
    assert pv.config_segura({"presupuesto": {"mes": 2}})["presupuesto"]["mes"] == 2.0
    assert pv.config_segura(None)["presupuesto"]["mes"] == 5.0
    comp, *_ = montar(tmp_path, config={"presupuesto": {"mes": 99}})
    assert comp.capa.config["presupuesto"]["mes"] == 5.0


def test_externo_pregunta_y_responde_con_si(tmp_path):
    comp, local, ext, _ = montar(tmp_path)
    r = comp.completar([{"role": "user", "content": "hola"}], ask=si)
    assert r.proveedor == "gemini" and ext.llamadas


def test_sin_ask_el_externo_se_niega_y_cae_al_local(tmp_path):
    comp, local, ext, _ = montar(tmp_path)
    r = comp.completar([{"role": "user", "content": "hola"}], ask=None)
    assert r.proveedor == "ollama" and not ext.llamadas


def test_tope_de_5_usd_corta_el_externo(tmp_path):
    comp, local, ext, _ = montar(tmp_path, config={"tarifas": {"gemini": {"entrada": 1e9, "salida": 1e9}}})
    r = comp.completar([{"role": "user", "content": "hola"}], ask=si)
    assert r.proveedor == "ollama" and not ext.llamadas
    assert any(i["motivo"] == "presupuesto agotado" for i in r.intentos)


def test_gasto_acumulado_agota_el_mes(tmp_path):
    comp, local, ext, _ = montar(tmp_path, config={"tarifas": {"gemini": {"entrada": 1e6, "salida": 1e6}}})
    comp.registro.registrar("gemini", 10, 10, 4.99, "h", comp.reloj(), externo=True)
    assert comp.gastado_mes() > 4.9
    r = comp.completar([{"role": "user", "content": "a" * 400}], ask=si)
    assert r.proveedor == "ollama"


def test_modo_local_en_settings_corta_todo_externo(tmp_path):
    comp, local, ext, engine = montar(tmp_path, settings={"asia_2_x": True, "confidential_mode": "local"})
    assert engine.mode == "normal"
    r = comp.completar([{"role": "user", "content": "hola"}], ask=si)
    assert r.proveedor == "ollama" and not ext.llamadas
    assert engine.mode == "normal"        # el modo de Asia no cambia por una llamada


def test_modo_local_nunca_se_afloja(tmp_path):
    comp, local, ext, engine = montar(tmp_path, modo="local")
    comp.completar([{"role": "user", "content": "hola"}], ask=si)
    assert engine.mode == "local" and not ext.llamadas


def test_emocional_y_secreto_nunca_salen_aunque_digas_si(tmp_path):
    comp, local, ext, _ = montar(tmp_path)
    for etiqueta in ("emocional", "Secreto"):
        r = comp.completar([{"role": "user", "content": "algo"}], etiquetas=(etiqueta,), ask=si)
        assert r.proveedor == "ollama"
    assert not ext.llamadas


def test_si_solo_hay_externos_y_modo_local_falla_sin_contenido(tmp_path):
    engine = PermissionEngine(folders=[tmp_path], mode="local")
    ext = Falso("gemini", False)
    comp = pv.crear(dict(ON), engine, [ext], {"cadenas": {"general": ["gemini"]}},
                    RegistroGastos(libro=LibroGastos(tmp_path / "g.jsonl")))
    chat = pv.como_chat(comp, "general", ("publica",), si)
    assert chat("texto privado " + CLAVE) == ""
    assert not ext.llamadas


def test_como_chat_devuelve_texto_y_manda_las_etiquetas(tmp_path):
    comp, local, ext, _ = montar(tmp_path)
    chat = pv.como_chat(comp, "codigo", ("archivo",), si)
    assert chat("escribe algo") == "externo"
    assert ext.llamadas[0][0]["content"] == "escribe algo"


def test_enganchar_pone_fabricas_y_no_toca_el_modelo_por_defecto(tmp_path):
    comp, local, ext, _ = montar(tmp_path)

    class Brain:
        extraction_chat_factory = None
    b = Brain()
    assert pv.enganchar(b, comp, si) is True and not hasattr(b, "m_chat_factory")      # M no, salvo que se pida
    assert pv.enganchar(b, comp, si, para_m=True) is True
    assert callable(b.extraction_chat_factory()) and callable(b.m_chat_factory())
    assert b.completador_2x is comp
    assert not hasattr(b, "provider_router")


def test_flag_apagado_despues_de_crear_corta(tmp_path):
    settings = dict(ON)
    comp, local, ext, _ = montar(tmp_path, settings=settings)
    settings["asia_2_x"] = False
    chat = pv.como_chat(comp, ask=si)
    assert chat("hola") == ""
    assert not ext.llamadas and not local.llamadas


def test_la_clave_no_aparece_en_el_libro_ni_en_el_error(tmp_path):
    comp, local, ext, _ = montar(tmp_path)
    comp.completar([{"role": "user", "content": "usa " + CLAVE}], ask=si)
    texto = (tmp_path / "gastos.jsonl").read_text(encoding="utf-8")
    assert CLAVE not in texto
    engine = PermissionEngine(folders=[tmp_path], mode="local")
    comp2 = pv.crear(dict(ON), engine, [Falso("gemini", False)], {"cadenas": {"general": ["gemini"]}},
                     RegistroGastos(libro=LibroGastos(tmp_path / "g2.jsonl")))
    try:
        comp2.completar([{"role": "user", "content": CLAVE}], ask=si)
    except Exception as exc:
        assert CLAVE not in str(exc)


# ---- revisión de seguridad de Opus (7-dic)
def test_un_libro_con_limites_propios_tampoco_pasa_de_5(tmp_path):
    for limites in ({"usd_mes": 50}, {"usd_dia": 100}, {"usd_mes": "x"}, {"usd_mes": -3}):
        libro = LibroGastos(tmp_path / "l.jsonl", limites)
        comp = pv.crear(dict(ON), PermissionEngine(folders=[tmp_path]), [Falso("ollama", True)],
                        {"cadenas": {"general": ["ollama"]}}, RegistroGastos(libro=libro))
        assert comp.capa.libro.limites["usd_mes"] <= 5.0, limites
    libro = LibroGastos(tmp_path / "l2.jsonl", {"usd_mes": 2})
    comp = pv.crear(dict(ON), PermissionEngine(folders=[tmp_path]), [Falso("ollama", True)], None, RegistroGastos(libro=libro))
    assert comp.capa.libro.limites["usd_mes"] == 2.0
