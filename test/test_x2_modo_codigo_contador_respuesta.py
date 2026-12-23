"""El tope de 8 solo cuenta las llamadas en las que Claude respondió."""
import subprocess

from core import delegar
from core.x2 import contador_claude
from test_x2_modo_codigo import banco, repo, casa, modo, abrir, estado, Preguntas  # noqa: F401


def _hoy(b):
    return contador_claude.conteo(b.contador)["por_tipo_dia"].get("codigo", 0)


def test_si_claude_responde_cuenta_una(banco):
    m = abrir(banco)
    m.pedido("implementa una función nueva", forzar="claude")
    assert _hoy(banco) == 1 and estado(banco).llamadas == 1


def test_si_el_tiempo_se_agota_sin_respuesta_no_cuenta(banco):
    def agotado(*a, **k):
        raise delegar.TiempoAgotado("tiempo")

    m = abrir(banco, ejecutor=agotado)
    m.pedido("implementa una función nueva", forzar="claude")
    assert _hoy(banco) == 0 and estado(banco).llamadas == 0


def test_si_la_limpieza_de_la_casa_falla_antes_de_llamar_no_cuenta(banco, monkeypatch):
    m = abrir(banco)

    def falla(*a, **k):
        raise delegar.DelegacionError("no pude limpiar")

    monkeypatch.setattr(delegar, "limpiar_sesion", falla)
    r = m.pedido("implementa una función nueva", forzar="claude")
    assert "no pude limpiar" in r
    assert _hoy(banco) == 0 and not banco.falso.llamadas


def test_devolver_nunca_baja_de_cero(tmp_path):
    ruta = tmp_path / "c.json"
    contador_claude.devolver("codigo", ruta)
    assert contador_claude.conteo(ruta)["por_tipo_dia"].get("codigo", 0) == 0
