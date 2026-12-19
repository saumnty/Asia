"""2.x · registro de proveedores gratis: claves solo del entorno, jerarquía, simulado sin red."""
import pytest

from core.permissions import PermissionEngine
from core.x2 import cableado, providers_open as po

ON = {"asia_2_x": True}
CLAVE = "sk-secreta-1234567890abcdef"


class Ajustes(dict):
    pass


def test_apagado_es_simulado_y_local():
    e = po.elegir(Ajustes(), po.SENCILLO, (), {"OPENROUTER_API_KEY": CLAVE})
    assert e.simulado and e.proveedor.nivel == po.LOCAL


def test_facil_es_ollama_y_sencillo_sin_clave_es_simulado():
    assert po.elegir(Ajustes(ON), po.FACIL).proveedor.nombre == "ollama"
    e = po.elegir(Ajustes(ON), po.SENCILLO, (), {})
    assert e.simulado and e.proveedor.nivel == po.LOCAL


def test_sencillo_con_clave_va_a_la_nube_gratis_con_si():
    e = po.elegir(Ajustes(ON), po.SENCILLO, (), {"GROQ_API_KEY": CLAVE})
    assert e.proveedor.nombre == "groq" and not e.simulado and e.necesita_si


def test_lista_permitida_de_settings():
    ajustes = Ajustes({**ON, "proveedores_2x": {"gratis": ["gemini"]}})
    assert po.elegir(ajustes, po.SENCILLO, (), {"GROQ_API_KEY": CLAVE}).simulado
    assert po.elegir(ajustes, po.SENCILLO, (), {"GEMINI_API_KEY": CLAVE}).proveedor.nombre == "gemini"


@pytest.mark.parametrize("etiqueta", ["emocional", "secreto", "salud", "Reunion", "memoria"])
def test_lo_sensible_nunca_va_a_la_nube_gratis(etiqueta):
    e = po.elegir(Ajustes(ON), po.SENCILLO, (etiqueta,), {"GROQ_API_KEY": CLAVE, "OPENROUTER_API_KEY": CLAVE})
    assert e.proveedor.nivel == po.LOCAL and not e.necesita_si


def si(p, d):
    return "sí", "texto"


@pytest.fixture
def engine(tmp_path):
    return PermissionEngine(folders=[tmp_path])


def test_muy_dificil_es_claude_con_si_y_sin_cliente_no_envia(engine):
    e = po.elegir(Ajustes(ON), po.MUY_DIFICIL)
    assert e.proveedor.nombre == "claude_code" and e.necesita_si
    llamadas = []
    r = po.completar(Ajustes(ON), engine, [{"role": "user", "content": "x"}], po.MUY_DIFICIL, (), si, lambda *a: llamadas.append(a))
    assert r.simulado and not llamadas


def test_completar_sin_transporte_o_sin_clave_no_toca_la_red(engine):
    assert po.completar(Ajustes(ON), engine, [], po.SENCILLO, (), si, None, {"GROQ_API_KEY": CLAVE}).simulado
    llamadas = []
    assert po.completar(Ajustes(ON), engine, [], po.SENCILLO, (), si, lambda *a: llamadas.append(a), {}).simulado and not llamadas


def test_envio_a_la_nube_pide_si_filtra_secretos_y_el_error_no_lleva_la_clave(engine):
    entorno = {"GROQ_API_KEY": CLAVE}
    vistos = []

    def bueno(p, mensajes, clave):
        vistos.append((mensajes, clave))
        return "hola"

    msg = [{"role": "user", "content": f"mi clave {CLAVE}"}]
    assert po.completar(Ajustes(ON), engine, msg, po.SENCILLO, (), lambda p, d: ("no", "texto"), bueno, entorno).simulado
    assert not vistos                                                  # sin tu «sí» no sale
    assert po.completar(Ajustes(ON), engine, msg, po.SENCILLO, (), si, bueno, entorno).texto == "hola"
    assert CLAVE not in vistos[0][0][0]["content"] and vistos[0][1] == CLAVE

    def malo(p, mensajes, clave):
        raise ConnectionError("fallo con " + clave)

    with pytest.raises(RuntimeError) as error:
        po.completar(Ajustes(ON), engine, msg, po.SENCILLO, (), si, malo, entorno)
    assert CLAVE not in str(error.value)


def test_sin_nadie_que_conteste_no_sale_nada(engine):
    vistos = []
    po.completar(Ajustes(ON), engine, [], po.SENCILLO, (), None, lambda *a: vistos.append(a), {"GROQ_API_KEY": CLAVE})
    assert not vistos


def test_lo_sensible_no_sale_aunque_quien_llama_lo_pida(engine):
    vistos = []
    r = po.completar(Ajustes(ON), engine, [], po.SENCILLO, ("emocional",), si, lambda *a: vistos.append(a), {"GROQ_API_KEY": CLAVE})
    assert r.proveedor == "ollama" and all(v[0].nivel == po.LOCAL for v in vistos)


def test_modo_local_no_envia_nada_a_la_nube(engine, monkeypatch):
    monkeypatch.setattr(po, "modo", lambda settings: "local")
    e = po.elegir(Ajustes(ON), po.SENCILLO, (), {"GROQ_API_KEY": CLAVE})
    assert e.proveedor.nivel == po.LOCAL and not e.necesita_si


def test_la_variable_es_un_nombre_no_una_clave():
    with pytest.raises(ValueError):
        po.Proveedor("x", "https://x.test", "m", po.GRATIS, CLAVE)
    with pytest.raises(ValueError):
        po.Proveedor("x", "http://x.test", "m", po.GRATIS, "X_API_KEY")        # la nube va por https
    with pytest.raises(ValueError):
        po.Proveedor("x", "http://10.0.0.5:11434", "m", po.LOCAL)              # «local» es esta máquina


def test_ningun_registro_lleva_claves_en_el_codigo():
    for p in po.REGISTRO:
        assert not p.variable or p.variable.isupper()


def test_listar_muestra_si_hay_clave_pero_nunca_el_valor():
    texto = po.listar(Ajustes(ON), {"GROQ_API_KEY": CLAVE})
    assert "groq" in texto and "clave: sí (GROQ_API_KEY)" in texto and "clave: no (OPENROUTER_API_KEY)" in texto
    assert CLAVE not in texto and "Activo para tareas sencillas: groq" in texto


def test_el_comando_esta_cableado():
    assert cableado.OTROS["/proveedores"] is po.comando_proveedores
