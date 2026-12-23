"""Modo código · cableado: /codigo en cableado.comando, lenguaje normal con la sesión abierta, ayuda y /deshacer sobre el proyecto."""
from types import SimpleNamespace

import pytest

from core import ayuda_2x, paths
from core.comandos2 import Comandos2
from core.permissions import PermissionEngine
from core.permissions.undo import UndoJournal
from core.x2 import cableado, modo_codigo as mc

ON = {"asia_2_0": True, "asia_2_x": True}


@pytest.fixture(autouse=True)
def estado_en_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "CODE_STATE_DIR", tmp_path / "estado")
    monkeypatch.setattr(paths, "CODE_LOG_FILE", tmp_path / "codigo.jsonl")
    monkeypatch.chdir(tmp_path)


def cerebro(tmp_path, flag=True):
    engine = PermissionEngine(folders=[tmp_path])
    return SimpleNamespace(settings={"asia_2_x": flag}, sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                           correr_con_permisos=lambda nombre, fn: fn(None))


def abrir_estado(tmp_path, **kw):
    mc.guardar(mc.Estado(id="x", proyecto=str(tmp_path / "p"), nombre="p", activa=True, **kw))


def test_codigo_es_un_comando_de_2x_y_sin_flag_no_existe(tmp_path):
    assert "/codigo" in cableado.OTROS
    assert "No hay una sesión de código" in cableado.comando(cerebro(tmp_path), "/codigo estado")
    assert cableado.comando(cerebro(tmp_path, flag=False), "/codigo estado") is None


def test_codigo_sin_argumentos_dice_el_uso(tmp_path):
    assert "/codigo iniciar" in cableado.comando(cerebro(tmp_path), "/codigo")


def test_con_la_sesion_abierta_lo_que_escribes_es_un_pedido(tmp_path, monkeypatch):
    recibidos = []
    monkeypatch.setattr(mc, "pedido_en_modo", lambda brain, texto, engine, ask: recibidos.append(texto) or "RESPUESTA")
    abrir_estado(tmp_path)
    assert cableado.codigo(cerebro(tmp_path), "explica qué hace app.py") == "RESPUESTA" and recibidos == ["explica qué hace app.py"]
    assert cableado.codigo(cerebro(tmp_path), "/codigo estado") is None                 # los «/» siguen su camino
    assert cableado.codigo(cerebro(tmp_path, flag=False), "explica") is None


def test_sin_sesion_o_pausada_lo_que_escribes_no_es_un_pedido(tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "pedido_en_modo", lambda *a: pytest.fail("no debía entrar"))
    assert cableado.codigo(cerebro(tmp_path), "hola, ¿qué tal?") is None
    abrir_estado(tmp_path, pausada=True)
    assert cableado.codigo(cerebro(tmp_path), "hola, ¿qué tal?") is None


def test_la_ayuda_conoce_codigo():
    assert any(nombre == "/codigo" for nombre, _, _ in ayuda_2x.DE_2X)


def test_deshacer_alcanza_al_proyecto_de_la_sesion_aunque_no_este_en_las_carpetas_del_motor(tmp_path):
    proyecto, otra = tmp_path / "p", tmp_path / "otra"
    proyecto.mkdir()
    otra.mkdir()
    archivo = proyecto / "a.txt"
    archivo.write_text("antes")
    diario = UndoJournal(folder=tmp_path / "undo", session="s")
    id_ = diario.new_id()
    diario.snapshot(id_, archivo)
    archivo.write_text("despues")
    diario.record_write(id_, archivo, True)
    motor = PermissionEngine(folders=[otra])
    si = lambda p, d: ("sí", "texto")

    sin_sesion = Comandos2(motor, journal=diario, settings=ON, ask=si).handle("/deshacer")
    assert "fuera de la carpeta de trabajo" in sin_sesion and archivo.read_text() == "despues"
    abrir_estado(tmp_path)
    con_sesion = Comandos2(motor, journal=diario, settings=ON, ask=si).handle("/deshacer")
    assert "Deshecho" in con_sesion and archivo.read_text() == "antes"
