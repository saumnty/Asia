"""El script de la prueba real, ensayado de punta a punta con Claude y modelo local simulados (--simulado): sin MAL y sin repo\\repo."""
from test_x2_modo_codigo_sin_brain import _script


def test_el_ensayo_simulado_recorre_todo_sin_mal(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    modulo = _script()
    codigo = modulo.main(["--simulado"])
    salida = capsys.readouterr().out
    assert codigo == 0, salida
    assert "MAL" not in salida
    # el pedido local sale ANTES y no cuenta como «primera llamada»; las revisiones de Claude van tras el pedido que sí va a Claude
    assert salida.index("el pedido fácil lo resolvió el modelo local") < salida.index("campos de uso del JSON")
    for paso in ("la primera llamada creó la sesión", "se midió el contexto", "la segunda llamada retomó la misma sesión",
                 "/deshacer revierte lo que escribió Asia"):
        assert "OK  " + paso in salida
    assert not (tmp_path / "data").exists()                          # el ensayo no escribe el estado real


def test_los_pedidos_de_claude_van_forzados_a_claude():
    modulo = _script()
    fuente = open(modulo.__file__, encoding="utf-8").read()
    assert 'm.pedido(PEDIDO_1, forzar="claude")' in fuente and 'm.pedido(PEDIDO_2, forzar="claude")' in fuente
