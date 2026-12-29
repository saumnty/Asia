"""Arreglos 2.1: «[Usé: Claude Code]» solo cuando de verdad se le envió algo."""
import pytest

from core.x2 import modo_codigo as mc


@pytest.mark.parametrize("estado, etiqueta", [("", ""), ("usado", "[Usé: Claude Code"), ("fallo", "[Intenté con Claude Code")])
def test_la_etiqueta_depende_de_lo_que_paso(tmp_path, monkeypatch, estado, etiqueta):
    sesion = mc.ModoCodigo.__new__(mc.ModoCodigo)
    e = mc.Estado(activa=True, proyecto=str(tmp_path))
    monkeypatch.setattr(sesion, "_estado", lambda: e, raising=False)
    monkeypatch.setattr(sesion, "_solo_local", lambda e: False, raising=False)
    monkeypatch.setattr(sesion, "_cambio_de_modulo", lambda e, t: None, raising=False)

    def con_claude(e, texto):
        sesion._claude_llamado = estado
        return "No se envió nada."

    monkeypatch.setattr(sesion, "_con_claude", con_claude, raising=False)
    salida = sesion.pedido("ordena la lista", forzar="claude")
    assert salida.startswith(etiqueta) and ("Claude Code" in salida) == bool(etiqueta)
