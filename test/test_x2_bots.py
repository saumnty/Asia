"""2.x · esqueleto de bots simulado: credenciales por nombre, permisos mínimos, una aprobación por acción."""
import json

import pytest

from core.permissions import PermissionEngine
from core.x2 import bots as b

TOKEN = "tok-secreto-1234567890abcdef"
ON = {"asia_2_x": True}


class Ajustes(dict):
    pass


@pytest.fixture
def engine(tmp_path):
    return PermissionEngine(folders=[tmp_path])


def si_contando():
    cuenta = []

    def f(p, d):
        cuenta.append((p, d))
        return "sí", "texto"

    f.cuenta = cuenta
    return f


def log(tmp_path):
    ruta = tmp_path / "b.jsonl"
    return [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines()] if ruta.exists() else []


def test_credenciales_solo_como_nombre_de_variable():
    with pytest.raises(b.ErrorBot):
        b.Bot("x", "p", {"token": TOKEN}, frozenset({"redactar"}), (b.AccionBot("a", "redactar"),))
    with pytest.raises(b.ErrorBot):
        b.Bot("x", "p", {"token": "minusculas"}, frozenset({"redactar"}), (b.AccionBot("a", "redactar"),))
    assert b.bot_ejemplo().credenciales == {"token": "BOT_EJEMPLO_TOKEN"}


def test_el_repr_no_enseña_las_credenciales():
    assert "BOT_EJEMPLO_TOKEN" not in repr(b.bot_ejemplo())


@pytest.mark.parametrize("permisos", [{"*"}, {"admin"}, {"todo"}, {"leer_mensajes", "redactar", "enviar_mensaje",
                                                                    "leer_archivo_propio", "escribir_archivo_propio"}])
def test_permisos_minimos_y_de_vocabulario_cerrado(permisos):
    with pytest.raises(b.ErrorBot):
        b.Bot("x", "p", {}, frozenset(permisos), (b.AccionBot("a", "redactar"),))


def test_una_accion_necesita_un_permiso_que_el_bot_tenga():
    with pytest.raises(b.ErrorBot):
        b.Bot("x", "p", {}, frozenset({"redactar"}), (b.AccionBot("a", "enviar_mensaje"),))
    with pytest.raises(b.ErrorBot):
        b.Bot("x", "p", {}, frozenset({"redactar"}), ())
    with pytest.raises(b.ErrorBot):
        b.Bot("../x", "p", {}, frozenset({"redactar"}), (b.AccionBot("a", "redactar"),))


def test_sin_flag_no_hace_nada(engine, tmp_path):
    r = b.ejecutar(Ajustes(), engine, b.bot_ejemplo(), "redactar_borrador", {}, si_contando(), Buzon := b.Buzon(), tmp_path / "b.jsonl")
    assert not r.aprobada and not r.ejecutada and not Buzon.enviados and not log(tmp_path)


def test_accion_fuera_de_la_lista_no_pregunta_ni_corre(engine, tmp_path):
    ask, buzon = si_contando(), b.Buzon()
    r = b.ejecutar(Ajustes(ON), engine, b.bot_ejemplo(), "borrar_todo", {}, ask, buzon, tmp_path / "b.jsonl")
    assert not r.aprobada and not ask.cuenta and "no está entre" in r.texto and not r.ejecutada


def test_sin_aprobacion_no_hace_nada(engine, tmp_path):
    buzon = b.Buzon()
    for ask in (lambda p, d: ("no", "texto"), None):
        r = b.ejecutar(Ajustes(ON), engine, b.bot_ejemplo(), "enviar_mensaje", {"texto": "hola"}, ask, buzon, tmp_path / "b.jsonl")
        assert not r.aprobada and not r.ejecutada and not buzon.enviados


def test_sin_ejecutor_es_simulado_aunque_digas_si(engine, tmp_path):
    ask = si_contando()
    r = b.ejecutar(Ajustes(ON), engine, b.bot_ejemplo(), "enviar_mensaje", {"texto": "hola"}, ask, None, tmp_path / "b.jsonl")
    assert r.aprobada and not r.ejecutada and r.simulado and "[simulado]" in r.texto and r.id in ask.cuenta[0][0]
    assert log(tmp_path)[0]["simulado"] is True


def test_una_aprobacion_por_accion_con_el_ejemplo_de_mentira(engine, tmp_path):
    ask, buzon = si_contando(), b.Buzon()
    for _ in range(2):
        r = b.ejecutar(Ajustes(ON), engine, b.bot_ejemplo(), "enviar_mensaje", {"texto": "hola"}, ask, buzon, tmp_path / "b.jsonl")
    assert len(ask.cuenta) == 2 and buzon.enviados == ["hola", "hola"] and r.ejecutada and not r.simulado
    assert "nadie lo recibió" in r.texto


def test_la_pregunta_y_la_bitacora_no_llevan_secretos(engine, tmp_path):
    ask = si_contando()
    b.ejecutar(Ajustes(ON), engine, b.bot_ejemplo(), "enviar_mensaje", {"texto": "mi clave sk-secreta-1234567890abcdef"}, ask,
               b.Buzon(), tmp_path / "b.jsonl")
    assert "sk-secreta-1234567890abcdef" not in str(ask.cuenta) and "sk-secreta" not in (tmp_path / "b.jsonl").read_text(encoding="utf-8")


def test_un_ejecutor_que_falla_no_filtra_su_mensaje(engine, tmp_path):
    def malo(accion, parametros):
        raise RuntimeError("con " + TOKEN)

    r = b.ejecutar(Ajustes(ON), engine, b.bot_ejemplo(), "redactar_borrador", {}, si_contando(), malo, tmp_path / "b.jsonl")
    assert TOKEN not in r.texto and not r.ejecutada


def test_credencial_solo_del_entorno():
    bot = b.bot_ejemplo()
    assert b.credencial(bot, "token", {"BOT_EJEMPLO_TOKEN": TOKEN}) == TOKEN
    with pytest.raises(b.ErrorBot) as e:
        b.credencial(bot, "token", {})
    assert TOKEN not in str(e.value)
    with pytest.raises(b.ErrorBot):
        b.credencial(bot, "otra", {"BOT_EJEMPLO_TOKEN": TOKEN})


def test_desde_settings_salta_las_definiciones_malas():
    bueno = {"nombre": "mio", "permisos": ["redactar"], "acciones": [{"nombre": "a", "permiso": "redactar"}]}
    malo = {"nombre": "malo", "credenciales": {"t": TOKEN}, "permisos": ["redactar"], "acciones": [{"nombre": "a", "permiso": "redactar"}]}
    assert [x.nombre for x in b.desde_settings(Ajustes({"bots_2x": [malo, bueno, 5, {}]}))] == ["mio"]
    assert b.desde_settings(Ajustes()) == []


def test_parametros_que_no_caben_en_la_pregunta_no_se_aprueban(engine, tmp_path):
    ask, buzon = si_contando(), b.Buzon()
    r = b.ejecutar(Ajustes(ON), engine, b.bot_ejemplo(), "enviar_mensaje", {"texto": "x" * 3000}, ask, buzon, tmp_path / "b.jsonl")
    assert not r.aprobada and not ask.cuenta and not buzon.enviados
