"""2.x (asia_2_x): «¿Quisiste decir…?» y «/ayuda <comando>». Sin modelo, sin red."""
import pytest

from config.settings_manager import SettingsManager
from core import ayuda_2x as ay
from core import commands as c
from test_confidencial import make_brain


def brain(**ajustes):
    # asia_2_0 apagado salvo que la prueba lo pida (con --asia-2-0 viene encendido).
    for clave, valor in {"asia_2_0": False, **ajustes}.items():
        SettingsManager().set(clave, valor)

    return make_brain()


# --- sin el flag: igual que siempre ------------------------------------------------

def test_sin_el_flag_un_comando_raro_dice_lo_de_siempre_y_ayuda_no_existe(flag_apagado):
    b = brain()

    assert b.process("/opcions") == c.unknown_message("/opcions")
    assert b.process("/ayuda /silencio") == c.unknown_message("/ayuda")


# --- con el flag --------------------------------------------------------------------

def test_sugiere_el_comando_parecido():
    b = brain(asia_2_x=True)

    texto = b.process("/opcions")

    assert texto.startswith("No conozco el comando /opcions. ¿Quisiste decir /opciones?")
    assert "/opciones" in ay.sugerencias("opcions") and ay.sugerencias("/silensio")[0] == "/silencio"


def test_sin_parecido_dice_lo_de_siempre():
    assert brain(asia_2_x=True).process("/zzzzqqqq") == c.unknown_message("/zzzzqqqq")


def test_los_comandos_de_2_0_solo_se_sugieren_con_el_flag_de_2_0():
    assert "/permisos" not in ay.sugerencias("/permiso", dos=False)
    assert ay.sugerencias("/permiso", dos=True)[0] == "/permisos"
    assert "/permisos" not in brain(asia_2_x=True).process("/permiso")
    assert "¿Quisiste decir /permisos?" in brain(asia_2_x=True, asia_2_0=True).process("/permiso")


def test_ayuda_de_un_comando_da_su_descripcion_y_ejemplo():
    b = brain(asia_2_x=True)

    texto = b.process("/ayuda /silencio")

    assert texto.startswith("/silencio  modo silencioso para reuniones") and "ej.: /silencio" in texto
    assert b.process("/ayuda silencio") == texto and b.process("/AYUDA  /Silencio") == texto


def test_ayuda_de_un_comando_con_argumento_usa_su_cabeza():
    assert "/modelo" in brain(asia_2_x=True).process("/ayuda modelo") or "modelo" in brain(asia_2_x=True).process("/ayuda /modelo")


def test_ayuda_sin_comando_explica_como_usarla():
    assert "Escribe /ayuda <comando>" in brain(asia_2_x=True).process("/ayuda")


def test_ayuda_de_algo_que_no_existe_sugiere_o_manda_a_opciones():
    b = brain(asia_2_x=True)

    assert "¿Quisiste decir /silencio" in b.process("/ayuda /silensio")
    assert b.process("/ayuda zzzzqqqq") == "No conozco el comando /zzzzqqqq. (/opciones los lista todos)"


@pytest.mark.parametrize("texto", ["/ayuda " + "x" * 80, "/ayuda ../../etc/passwd", "/ayuda $(rm -rf)", "/ayuda a;b"])
def test_ayuda_rechaza_nombres_que_no_son_un_comando(texto):
    assert brain(asia_2_x=True).process(texto) == "No entiendo ese comando. Escribe /opciones para ver los que hay."


def test_ayuda_de_2_0_solo_con_su_flag():
    assert brain(asia_2_x=True).process("/ayuda /permisos").startswith("No conozco el comando /permisos")
    assert brain(asia_2_x=True, asia_2_0=True).process("/ayuda /permisos").startswith("/permisos  modo, reglas")


def test_ayuda_no_es_un_comando_de_la_tabla_de_1_0():
    assert "/ayuda" not in c.options_text() and "/ayuda" not in c.options_text(two=True)


@pytest.mark.parametrize("escrito", ["/silencio ahora", "/salir ya", "/Voz on"])
def test_un_comando_que_existe_no_se_sugiere_a_si_mismo(escrito):
    nombre = c.resolve(escrito).unknown
    for mensaje in (ay.desconocido(nombre), c.unknown_message(nombre)):
        assert mensaje == f"{nombre.lower()} va solo, sin nada detrás: escríbelo así."


def test_los_caracteres_invisibles_no_esconden_un_comando():
    assert c.resolve("/silencio" + chr(0x200B)).command.slash == "/silencio"
