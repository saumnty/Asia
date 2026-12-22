"""Lote 21-dic · grupo 1: /bots nube dice exactamente qué falta y, si no, elige un :free (red grabada) y pide el «sí»."""
import json
from types import SimpleNamespace

import pytest

from core.permissions import PermissionEngine
from core import paths
from core.x2 import bots_reunion as br, openrouter_real as orr
from providers.capa import LibroGastos, RegistroGastos

CLAVE = "sk-or-secreta-1234567890abcdef"
PEDIDO = {"asia_2_x": True, "proveedores_2x": {"externos": ["openrouter"]}}


class Ajustes(dict):
    pass


def lista_grabada(estado=200):
    datos = {"data": [{"id": "chico/a:free", "context_length": 8000, "pricing": {"prompt": "0", "completion": "0"}},
                      {"id": "grande/b:free", "context_length": 128000, "pricing": {"prompt": "0", "completion": "0"}},
                      {"id": "de/pago", "context_length": 999999, "pricing": {"prompt": "0.1", "completion": "0.2"}}]}
    return lambda url, cab, t: (estado, json.dumps(datos).encode())


class Post:
    def __init__(self):
        self.cuerpos = []

    def __call__(self, url, cab, cuerpo, t):
        self.cuerpos.append(json.loads(cuerpo))
        return 200, json.dumps({"model": self.cuerpos[-1]["model"], "choices": [{"message": {"content": "Respuesta de la nube."}}],
                                "usage": {"cost": 0}}).encode()


@pytest.fixture(autouse=True)
def aislado(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "EXTERNAL_AUDIT_FILE", tmp_path / "externos.jsonl")
    monkeypatch.setattr(orr, "ARCHIVO", tmp_path / "or" / "estado.json")


def brain(settings, tmp_path):
    return SimpleNamespace(settings=Ajustes(settings), registro_2x=RegistroGastos(libro=LibroGastos(tmp_path / "g.jsonl")), memoria=None)


def test_sin_pedir_openrouter_dice_exactamente_que_poner(tmp_path):
    esc, motivo = br.openrouter_para_bots(brain({"asia_2_x": True}, tmp_path), None, entorno={})
    assert esc is None and '"externos": ["openrouter"]' in motivo and "settings.json" in motivo


def test_sin_clave_dice_la_variable(tmp_path):
    esc, motivo = br.openrouter_para_bots(brain(PEDIDO, tmp_path), None, entorno={})
    assert esc is None and "OPENROUTER_API_KEY" in motivo and "settings" in motivo


class Lista:
    def __init__(self, estado=200):
        self.llamadas, self.base = 0, lista_grabada(estado)

    def __call__(self, url, cab, t):
        self.llamadas += 1
        return self.base(url, cab, t)


def test_sin_lista_ni_modelo_dice_que_poner_pero_solo_tras_el_si(tmp_path):
    lista = Lista(500)
    esc, motivo = br.openrouter_para_bots(brain(PEDIDO, tmp_path), PermissionEngine(folders=[tmp_path]), entorno={"OPENROUTER_API_KEY": CLAVE},
                                          transporte_modelos=lista, transporte=Post())
    assert esc is not None and lista.llamadas == 0
    r = esc.responder("conocimiento", "hola", ask=lambda p, d: ("sí", "texto"), lo_pido=True)
    assert r.nivel != 2 and lista.llamadas >= 1
    avisos = []
    local = SimpleNamespace(completar=lambda m, **k: SimpleNamespace(texto="Local."))
    nube = br.Enrutador(local, esc, avisos.append).para(SimpleNamespace(nube=True, nombre="critico"))
    assert nube.completar([{"role": "user", "content": "¿Qué es un bucle?"}], ask=lambda p, d: ("sí", "texto")).texto == "Local."
    assert 'openrouter_2x' in avisos[0] and "settings.json" in avisos[0] and CLAVE not in avisos[0]


def test_la_lista_de_modelos_no_se_pide_sin_el_si(tmp_path):
    lista, post = Lista(), Post()
    esc, _ = br.openrouter_para_bots(brain(PEDIDO, tmp_path), PermissionEngine(folders=[tmp_path]), entorno={"OPENROUTER_API_KEY": CLAVE},
                                     transporte_modelos=lista, transporte=post)
    esc.responder("conocimiento", "hola", ask=lambda p, d: ("no", "texto"), lo_pido=True)
    assert lista.llamadas == 0 and not post.cuerpos


def test_sin_modelo_elige_un_free_pide_el_si_y_no_toca_settings(tmp_path):
    ajustes = Ajustes(PEDIDO)
    b = brain(ajustes, tmp_path)
    antes = json.dumps(ajustes, sort_keys=True)
    post, preguntas, lista = Post(), [], Lista()
    esc, motivo = br.openrouter_para_bots(b, PermissionEngine(folders=[tmp_path]), entorno={"OPENROUTER_API_KEY": CLAVE},
                                          transporte_modelos=lista, transporte=post)
    assert motivo == "" and esc is not None

    def ask(p, d):
        assert lista.llamadas == 0                                  # la lista no se pidió antes del «sí»
        preguntas.append(p)
        return "sí", "texto"

    r = esc.responder("conocimiento", "¿Qué es un bucle?", ask=ask, lo_pido=True)
    assert r.nivel == 2 and r.texto == "Respuesta de la nube."
    assert post.cuerpos[0]["model"] == "grande/b:free" and preguntas and any("openrouter" in p.lower() for p in preguntas)
    assert json.dumps(ajustes, sort_keys=True) == antes            # nada escrito en settings


def test_sin_el_si_no_sale_nada(tmp_path):
    post = Post()
    esc, _ = br.openrouter_para_bots(brain(PEDIDO, tmp_path), PermissionEngine(folders=[tmp_path]), entorno={"OPENROUTER_API_KEY": CLAVE},
                                     transporte_modelos=lista_grabada(), transporte=post)
    r = esc.responder("conocimiento", "hola", ask=lambda p, d: ("no", "texto"), lo_pido=True)
    assert r.nivel != 2 and not post.cuerpos


def test_el_aviso_del_enrutador_lleva_el_motivo_exacto():
    avisos = []
    local = SimpleNamespace(completar=lambda m, **k: SimpleNamespace(texto="Local."))
    enr = br.Enrutador(local, None, avisos.append, "falta OPENROUTER_API_KEY")
    nube = enr.para(SimpleNamespace(nube=True, nombre="critico"))
    assert nube.completar([{"role": "user", "content": "hola"}]).texto == "Local."
    assert "falta OPENROUTER_API_KEY" in avisos[0] and "no está pedido o conectado" not in avisos[0]


def test_cableado_sin_modelo_tambien_elige_un_free(tmp_path):
    sin_modelo = SimpleNamespace(nombre="openrouter", disponible=lambda: False)
    b = brain(PEDIDO, tmp_path)
    b.cliente_nivel2 = [sin_modelo]
    esc, motivo = br.openrouter_para_bots(b, PermissionEngine(folders=[tmp_path]), entorno={"OPENROUTER_API_KEY": CLAVE},
                                          transporte_modelos=lista_grabada(), transporte=Post())
    assert esc is not None
    esc.responder("conocimiento", "hola", ask=lambda p, d: ("sí", "texto"), lo_pido=True)
    assert esc.nivel2[0].interior.modelo() == "grande/b:free"
