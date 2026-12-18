"""2.x: el llavero local (core/x2/llavero.py): contraseña maestra, etiquetas, cierre a los 10 minutos, nada de contraseñas en disco."""
import pytest

from core.x2 import cifrado, llavero
from core.x2.cifrado import ErrorCifrado
from core.x2.llavero import ErrorLlavero, Llavero

MAESTRA = "maestra de prueba"


class Reloj:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def ll(tmp_path):
    reloj = Reloj()
    l = Llavero(tmp_path / "llavero.asiacif", perfil=cifrado.RAPIDO, reloj=reloj)
    l.reloj_falso = reloj
    return l


def test_crear_guardar_cerrar_y_volver_a_abrir(ll):
    ll.crear(MAESTRA)
    ll.guardar("facturas", "clave de las facturas", "q3.pdf")
    ll.cerrar()
    assert not ll.abierto
    ll.abrir(MAESTRA)
    assert ll.obtener("facturas") == "clave de las facturas"
    assert ll.etiquetas() == [("facturas", ["q3.pdf"])]


def test_listar_nunca_trae_contrasenas(ll):
    ll.crear(MAESTRA)
    ll.guardar("a", "secreto-muy-largo-1")
    assert "secreto-muy-largo-1" not in repr(ll.etiquetas())


def test_la_maestra_y_las_claves_no_estan_en_disco_en_claro(ll, tmp_path):
    ll.crear(MAESTRA)
    ll.guardar("banco", "UnaClaveDelBanco99", "extracto.pdf")
    todo = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert b"UnaClaveDelBanco99" not in todo and MAESTRA.encode() not in todo and b"extracto.pdf" not in todo


def test_maestra_mala_no_abre_y_deja_cerrado(ll):
    ll.crear(MAESTRA)
    ll.cerrar()

    with pytest.raises(ErrorCifrado):
        ll.abrir("otra maestra distinta")

    assert not ll.abierto


def test_sin_abrir_no_se_toca(ll):
    with pytest.raises(ErrorLlavero, match="cerrado"):
        ll.etiquetas()

    with pytest.raises(ErrorLlavero):
        ll.guardar("a", "contrasena larga")


def test_se_cierra_solo_a_los_diez_minutos(ll):
    ll.crear(MAESTRA)
    ll.reloj_falso.t += 9 * 60 + 59
    assert ll.abierto
    ll.reloj_falso.t += 2
    assert not ll.abierto and ll._datos is None and ll._maestra is None

    with pytest.raises(ErrorLlavero):
        ll.etiquetas()


def test_cerrar_olvida_la_maestra_de_la_memoria(ll):
    ll.crear(MAESTRA)
    ll.guardar("a", "contrasena larga")
    ll.cerrar()
    assert ll._maestra is None and ll._datos is None


def test_no_cambia_una_contrasena_sin_olvidarla(ll):
    ll.crear(MAESTRA)
    ll.guardar("a", "contrasena uno")

    with pytest.raises(ErrorLlavero, match="otra contraseña"):
        ll.guardar("a", "contrasena dos")

    assert ll.obtener("a") == "contrasena uno"
    ll.guardar("a", "contrasena uno", "otro.txt")           # la misma: solo suma el archivo
    assert ll.etiquetas() == [("a", ["otro.txt"])]


def test_olvidar(ll):
    ll.crear(MAESTRA)
    ll.guardar("a", "contrasena larga")
    assert ll.olvidar("a") and not ll.olvidar("a") and ll.etiquetas() == []
    ll.cerrar()
    ll.abrir(MAESTRA)
    assert ll.etiquetas() == []


def test_crear_no_pisa_un_llavero_que_existe(ll):
    ll.crear(MAESTRA)
    ll.cerrar()

    with pytest.raises(ErrorLlavero, match="Ya hay un llavero"):
        ll.crear("otra maestra larga")

    ll.abrir(MAESTRA)


def test_guarda_copia_del_anterior(ll, tmp_path):
    ll.crear(MAESTRA)
    ll.guardar("a", "contrasena larga")
    assert (tmp_path / "llavero.asiacif.bak").exists()


def test_archivo_alterado_no_abre(ll):
    ll.crear(MAESTRA)
    ll.cerrar()
    bruto = bytearray(ll.archivo.read_bytes())
    bruto[-5] ^= 1
    ll.archivo.write_bytes(bytes(bruto))

    with pytest.raises(ErrorCifrado):
        ll.abrir(MAESTRA)


@pytest.mark.parametrize("etiqueta", ["", "   ", "x" * 41, "con\x00nulo"])
def test_etiquetas_no_validas(ll, etiqueta):
    ll.crear(MAESTRA)

    with pytest.raises(ErrorLlavero):
        ll.guardar(etiqueta, "contrasena larga")


def test_contrasena_corta_no_se_guarda(ll):
    ll.crear(MAESTRA)

    with pytest.raises(ErrorLlavero):
        ll.guardar("a", "corta")


def test_guarda_solo_el_nombre_base_del_archivo(ll):
    ll.crear(MAESTRA)
    ll.guardar("a", "contrasena larga", r"C:\Users\yo\Documentos\privado.pdf")
    assert ll.etiquetas() == [("a", ["privado.pdf"])]


def test_si_no_se_puede_guardar_queda_lo_anterior(ll, monkeypatch):
    ll.crear(MAESTRA)
    ll.guardar("a", "contrasena larga")
    monkeypatch.setattr(llavero, "write_bytes_atomic", lambda *a, **k: (_ for _ in ()).throw(OSError("disco lleno")))

    with pytest.raises(OSError):
        ll.guardar("b", "otra contrasena larga")

    assert [e for e, _ in ll.etiquetas()] == ["a"]


def test_cerrar_todo_cierra_el_de_la_sesion(tmp_path, monkeypatch):
    uno = Llavero(tmp_path / "l.asiacif", perfil=cifrado.RAPIDO)
    monkeypatch.setitem(llavero._sesion, "llavero", uno)
    uno.crear(MAESTRA)
    llavero.cerrar_todo()
    assert not uno.abierto


def test_la_sesion_se_cierra_al_salir(tmp_path, monkeypatch):
    import atexit

    registradas = []
    monkeypatch.setattr(atexit, "register", lambda f, *a, **k: registradas.append(f))
    monkeypatch.setitem(llavero._sesion, "llavero", None)
    uno = llavero.sesion()
    assert llavero.sesion() is uno and registradas == [llavero.cerrar_todo]


def test_olvidar_quita_tambien_la_copia_anterior(ll, tmp_path):
    ll.crear(MAESTRA)
    ll.guardar("a", "contrasena larga")
    ll.guardar("b", "otra contrasena larga")
    copia = tmp_path / "llavero.asiacif.bak"
    assert copia.exists()
    assert ll.olvidar("a") is True
    assert not copia.exists()                                  # la copia todavía tenía «a»
    assert b"contrasena larga" not in (tmp_path / "llavero.asiacif").read_bytes()
    ll.cerrar()
    ll.abrir(MAESTRA)
    assert [e for e, _ in ll.etiquetas()] == ["b"]
