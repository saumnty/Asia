"""El título de la pestaña de la terminal se guarda antes del delegado y se restaura al terminar, también si falla."""
import pytest

from core import delegar


def _titulos(inicial):
    estado = {"titulo": inicial, "puestos": []}

    def poner(t):
        estado["titulo"] = t
        estado["puestos"].append(t)

    return estado, (lambda: estado["titulo"]), poner


def test_restaura_el_titulo_que_cambio_el_delegado():
    estado, leer, poner = _titulos("Asia")

    with delegar.titulo_terminal(leer, poner):
        estado["titulo"] = "claude"             # lo que hace Claude Code

    assert estado["titulo"] == "Asia"


def test_restaura_tambien_si_falla():
    estado, leer, poner = _titulos("Asia")

    with pytest.raises(RuntimeError):
        with delegar.titulo_terminal(leer, poner):
            estado["titulo"] = "claude"
            raise RuntimeError("falló")

    assert estado["titulo"] == "Asia"


def test_sin_consola_no_toca_nada():
    estado, leer, poner = _titulos(None)

    with delegar.titulo_terminal(leer, poner):
        pass

    assert estado["puestos"] == []


def test_el_ejecutor_real_usa_la_proteccion(tmp_path, monkeypatch):
    import sys

    llamadas = []
    monkeypatch.setattr(delegar, "_titulo_leer", lambda: "Asia")
    monkeypatch.setattr(delegar, "_titulo_poner", lambda t: llamadas.append(t))
    codigo, _ = delegar.ejecutor_real([sys.executable, "-c", "print(1)"], tmp_path, __import__("os").environ.copy(), 60)

    assert codigo == 0 and llamadas == ["Asia"]
