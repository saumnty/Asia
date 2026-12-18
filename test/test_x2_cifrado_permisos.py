"""2.x: cifrar y descifrar por el motor de permisos: solo el usuario, siempre pregunta, nunca «siempre»."""
import json

import pytest

from core.permissions import ESCRIBIR, PermissionEngine, Request


def pide(accion="cifrar", ruta="a.txt", origen="asia"):
    return Request("archivo", accion, ruta, nivel=ESCRIBIR, origen=origen)


def motor(tmp_path, **extra):
    return PermissionEngine(folders=[tmp_path], **extra)


def preguntas(respuesta):
    hechas = []

    def ask(pregunta, detalle):
        hechas.append(pregunta)
        return respuesta, "texto"

    return ask, hechas


@pytest.mark.parametrize("accion", ["cifrar", "descifrar"])
def test_el_usuario_con_su_si_puede(tmp_path, accion):
    ask, hechas = preguntas("sí")
    assert motor(tmp_path).authorize(pide(accion, str(tmp_path / "a.txt")), ask).permitido and len(hechas) == 1


@pytest.mark.parametrize("accion", ["cifrar", "descifrar"])
def test_sin_nadie_que_conteste_se_niega(tmp_path, accion):
    assert not motor(tmp_path).authorize(pide(accion, str(tmp_path / "a.txt")), None).permitido


def test_un_no_es_un_no(tmp_path):
    ask, _ = preguntas("no")
    assert not motor(tmp_path).authorize(pide(ruta=str(tmp_path / "a.txt")), ask).permitido


@pytest.mark.parametrize("origen", ["M", "m", "delegado", "claude-code", "opencode", "mcp", "bot:telegram", "laboratorio", "voz_manos", ""])
@pytest.mark.parametrize("accion", ["cifrar", "descifrar"])
def test_ningun_otro_origen_puede_ni_con_si(tmp_path, accion, origen):
    ask, hechas = preguntas("sí")
    resultado = motor(tmp_path).authorize(pide(accion, str(tmp_path / "a.txt"), origen=origen), ask)
    assert not resultado.permitido and not hechas        # ni siquiera pregunta: es una regla fija


def test_si_el_motor_es_de_otro_origen_tambien_se_niega(tmp_path):
    ask, hechas = preguntas("sí")
    assert not motor(tmp_path, origin="M").authorize(pide(ruta=str(tmp_path / "a.txt")), ask).permitido and not hechas


def test_nunca_hay_siempre_si(tmp_path):
    engine = motor(tmp_path)
    ask, hechas = preguntas("sí, siempre")
    assert engine.authorize(pide(ruta=str(tmp_path / "a.txt")), ask).permitido
    assert engine.authorize(pide(ruta=str(tmp_path / "a.txt")), ask).permitido and len(hechas) == 2   # volvió a preguntar
    ask2, hechas2 = preguntas("sí a todo en esta carpeta")
    engine.authorize(pide(ruta=str(tmp_path / "b.txt")), ask2)
    engine.authorize(pide(ruta=str(tmp_path / "c.txt")), ask2)
    assert len(hechas2) == 2 and not engine.always and not engine.grants


def test_un_permiso_dado_a_escribir_no_abre_el_cifrado(tmp_path):
    engine = motor(tmp_path)
    ask, _ = preguntas("sí, siempre")
    assert engine.authorize(Request("archivo", "escribir", str(tmp_path / "a.txt"), origen="asia"), ask).permitido
    nunca, hechas = preguntas("no")
    assert not engine.authorize(pide(ruta=str(tmp_path / "a.txt")), nunca).permitido and len(hechas) == 1


def test_una_regla_libre_tampoco_lo_abre(tmp_path):
    config = tmp_path / "permisos.json"
    config.write_text(json.dumps({"reglas": [{"id": "todo", "efecto": "libre", "herramienta": "archivo",
                                             "accion": "*", "objetivo": "*"}]}), encoding="utf-8")
    engine = motor(tmp_path, config_path=config)
    ask, hechas = preguntas("sí")
    assert engine.authorize(pide(ruta=str(tmp_path / "a.txt")), ask).permitido and len(hechas) == 1


def test_una_regla_prohibida_manda(tmp_path):
    config = tmp_path / "permisos.json"
    config.write_text(json.dumps({"reglas": [{"id": "no", "efecto": "prohibido", "herramienta": "archivo",
                                             "accion": "cifrar", "objetivo": "*"}]}), encoding="utf-8")
    ask, hechas = preguntas("sí")
    assert not motor(tmp_path, config_path=config).authorize(pide(ruta=str(tmp_path / "a.txt")), ask).permitido and not hechas


def test_cifrar_un_env_si_se_puede_con_si_pero_descifrar_no_escribe_claves(tmp_path):
    ask, _ = preguntas("sí")
    assert motor(tmp_path).authorize(pide("cifrar", str(tmp_path / ".env")), ask).permitido
    assert not motor(tmp_path).authorize(pide("descifrar", str(tmp_path / ".env")), ask).permitido


def test_los_archivos_protegidos_no_se_tocan_aunque_digas_si(tmp_path):
    (tmp_path / "config").mkdir()
    ask, _ = preguntas("sí")
    engine = PermissionEngine(folders=[tmp_path], project_root=tmp_path)
    assert not engine.authorize(pide("cifrar", str(tmp_path / "config" / "settings.json")), ask).permitido


def test_rutas_de_red_y_de_dispositivo_no(tmp_path):
    ask, _ = preguntas("sí")
    assert not motor(tmp_path).authorize(pide("cifrar", r"\\servidor\carpeta\a.txt"), ask).permitido
    assert not motor(tmp_path).authorize(pide("cifrar", r"\\?\GLOBALROOT\Device\x"), ask).permitido


def test_cifrar_no_cambia_lo_de_siempre(tmp_path):
    ask, hechas = preguntas("sí, siempre")
    engine = motor(tmp_path)
    assert engine.authorize(Request("archivo", "escribir", str(tmp_path / "a.txt")), ask).permitido
    assert engine.authorize(Request("archivo", "escribir", str(tmp_path / "a.txt")), ask).permitido and len(hechas) == 1


def test_el_llavero_pregunta_cada_vez_y_solo_para_el_usuario(tmp_path):
    engine = motor(tmp_path)
    ask, hechas = preguntas("sí, siempre")
    pedido = Request("x2-llavero", "abrir", "llavero", nivel=ESCRIBIR, origen="asia")
    assert engine.authorize(pedido, ask).permitido and engine.authorize(pedido, ask).permitido and len(hechas) == 2
    assert not engine.always and not engine.grants
    ajeno = Request("x2-llavero", "abrir", "llavero", nivel=ESCRIBIR, origen="claude-code")
    assert not engine.authorize(ajeno, ask).permitido and len(hechas) == 2


def test_nadie_escribe_el_llavero_ni_las_huellas_por_otro_camino(tmp_path):
    from core import paths

    ask, hechas = preguntas("sí")

    for ruta in (paths.LLAVERO_FILE, paths.CONFIDENCIALES_FILE):
        resultado = motor(tmp_path).authorize(Request("archivo", "escribir", str(ruta), origen="asia"), ask)
        assert not resultado.permitido

    assert not hechas


def test_borrar_el_original_tras_cifrar_es_de_esa_vez_y_solo_del_usuario(tmp_path):
    engine = motor(tmp_path)
    ask, hechas = preguntas("sí, siempre")
    pedido = Request("x2-cifrado-borrar", "borrar", str(tmp_path / "a.txt"), origen="asia", existe=True)
    assert engine.authorize(pedido, ask).permitido and engine.authorize(pedido, ask).permitido and len(hechas) == 2
    assert not engine.always and not engine.grants
    ajeno = Request("x2-cifrado-borrar", "borrar", str(tmp_path / "a.txt"), origen="M", existe=True)
    assert not engine.authorize(ajeno, ask).permitido and len(hechas) == 2


def test_borrar_el_original_de_un_env_se_pregunta_pero_no_borra_lo_protegido(tmp_path):
    ask, hechas = preguntas("sí")
    assert motor(tmp_path).authorize(Request("x2-cifrado-borrar", "borrar", str(tmp_path / ".env"), origen="asia"), ask).permitido
    (tmp_path / "config").mkdir()
    engine = PermissionEngine(folders=[tmp_path], project_root=tmp_path)
    protegido = Request("x2-cifrado-borrar", "borrar", str(tmp_path / "config" / "settings.json"), origen="asia")
    assert not engine.authorize(protegido, ask).permitido


def _pregunta(accion, herramienta="archivo", tmp=None):
    ask, hechas = preguntas("sí")
    PermissionEngine(folders=[tmp]).authorize(Request(herramienta, accion, str(tmp / "a.txt") if herramienta == "archivo" else "llavero",
                                                       nivel=ESCRIBIR, origen="asia"), ask)
    return hechas[0]


@pytest.mark.parametrize("accion", ["cifrar", "descifrar"])
def test_cifrar_y_descifrar_se_pueden_deshacer(tmp_path, accion):
    assert "no se puede deshacer" not in _pregunta(accion, tmp=tmp_path)


@pytest.mark.parametrize("accion", ["crear", "abrir", "agregar"])
def test_abrir_o_agregar_al_llavero_no_avisa_de_irreversible(tmp_path, accion):
    assert "no se puede deshacer" not in _pregunta(accion, "x2-llavero", tmp_path)


def test_olvidar_del_llavero_si_avisa(tmp_path):
    assert _pregunta("olvidar", "x2-llavero", tmp_path).startswith("Esto no se puede deshacer.")
