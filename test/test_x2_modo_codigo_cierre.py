"""Tras /deshacer, el estado y el cierre cuentan los archivos que de verdad siguen sin commit."""
from core.permissions import PermissionEngine
from test_x2_modo_codigo import banco, repo, casa, modo, abrir, estado, Preguntas  # noqa: F401


def test_tras_deshacer_el_cierre_dice_cero_archivos_sin_commit(banco):
    banco.local = lambda mensajes: "=== ARCHIVO: saludo.py ===\ndef saludo(n):\n    return n\n=== FIN ==="
    m = abrir(banco)
    r = m.pedido("crea saludo.py con una función saludo")
    assert "Apliqué 1 archivo" in r and (banco.repo / "saludo.py").is_file()
    assert "1" in m.estado().split("escribió Asia:")[1].splitlines()[0]
    banco.diario.undo(PermissionEngine(folders=[banco.repo]), 1, lambda p, d: ("sí", "texto"))
    assert not (banco.repo / "saludo.py").exists()
    assert m.estado().split("escribió Asia:")[1].splitlines()[0].strip() == "0"
    assert "(0 archivo(s) sin commit" in m.cerrar()


def test_sin_deshacer_el_cierre_sigue_contando_lo_aplicado(banco):
    banco.local = lambda mensajes: "=== ARCHIVO: app/otro.py ===\nX = 2\n=== FIN ==="
    m = abrir(banco)
    m.pedido("cambia el valor de X a 2 en app/otro.py")
    assert "(1 archivo(s) sin commit" in m.cerrar()
