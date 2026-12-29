"""El chat de la app de principio a fin: /escritorio enciende el servicio real en 127.0.0.1 (puerto efímero), con un
modelo doble; y app.js de verdad (con node, si está) le manda mensajes y enseña las respuestas. Sin Ollama ni navegador."""
import json
import shutil
import subprocess
import urllib.request
from pathlib import Path

import pytest

from core.maraton import modelo
from core.permissions import PermissionEngine
from core.x2 import escritorio as es, servidor as sv

si = lambda p, d: ("sí", "texto")


class _Efimero(sv._Local):
    def __setattr__(self, nombre, valor):
        if nombre == "servicio":                                # el Host se comprueba contra el puerto que tocó
            valor.puerto = self.server_address[1]
        super().__setattr__(nombre, valor)


class Brain:
    def __init__(self, tmp, settings=None):
        self.settings = {"asia_2_x": True, **(settings or {})}
        self.dir_servidor_2x = tmp
        self.abierto = []
        self.abrir_navegador_2x = lambda url: self.abierto.append(url) or True

    def fabrica_servidor_2x(self, direccion, manejador):
        return _Efimero((direccion[0], 0), manejador)          # puerto libre cualquiera


@pytest.fixture
def encendida(tmp_path):
    brain = Brain(tmp_path)
    brain.chat_local_2x = lambda texto: f"eco: {texto}"
    es.comando_escritorio(brain, "", PermissionEngine(folders=[tmp_path], audit_path=tmp_path / "p.jsonl"), si)
    url = brain.abierto[0]
    yield brain, url.split("/#")[0], url.split("=")[1]
    es.apagar(brain)


def _post(base, ruta, datos, token=None):
    cabeceras = {"Content-Type": "application/json", "Origin": base}
    if token:
        cabeceras["Authorization"] = "Bearer " + token
    pedido = urllib.request.Request(base + ruta, data=json.dumps(datos).encode(), headers=cabeceras)
    abrir = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with abrir.open(pedido, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def test_el_chat_contesta_por_http(encendida):
    _, base, codigo = encendida
    token = _post(base, "/emparejar", {"codigo": codigo, "nombre": "prueba"})["token"]
    assert _post(base, "/preguntar", {"texto": "hola"}, token) == {"respuesta": "eco: hola"}


@pytest.mark.skipif(shutil.which("node") is None, reason="sin node no se puede correr app.js")
def test_app_js_manda_y_ensena_la_respuesta(encendida, tmp_path):
    _, base, codigo = encendida
    web = tmp_path / "app"
    web.mkdir()

    for archivo in es.WEB.glob("*.js"):
        texto = archivo.read_text(encoding="utf-8").replace('from "/static/', 'from "./')
        (web / archivo.name).write_text(texto, encoding="utf-8")

    (web / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    arnes = Path(__file__).with_name("app_falsa.mjs")
    r = subprocess.run([shutil.which("node"), str(arnes), str(web), base, codigo, "hola", "otra"],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout.strip().splitlines()[-1]) == [
        ["msg yo", "hola"], ["msg asia", "eco: hola"], ["msg yo", "otra"], ["msg asia", "eco: otra"]]


class _Falso:
    creados = []

    def __init__(self, settings, modelo=None, max_tokens=None):
        _Falso.creados.append((modelo, max_tokens))

    def __call__(self, texto):
        return "  hola  "


def test_usa_el_modelo_del_chat_segun_el_tema_no_el_de_codigo(tmp_path, monkeypatch):
    _Falso.creados = []
    monkeypatch.setattr(modelo, "ChatLocal", _Falso)
    brain = Brain(tmp_path, {"ollama_model": "de-codigo", "models_by_domain": {"code": "de-codigo", "general": "de-chat"}})
    assert es.responder_app(brain, "hola, ¿qué tal?") == "hola"
    es.responder_app(brain, "¿por qué falla este script de python?")
    assert _Falso.creados == [("de-chat", es.TOPE_CHAT), ("de-codigo", es.TOPE_CHAT)]


def test_si_el_modelo_falla_la_app_lo_dice_sin_contenido(tmp_path):
    brain = Brain(tmp_path)

    def roto(texto):
        raise ConnectionError("detalle privado")

    brain.chat_local_2x = roto
    texto = es.responder_app(brain, "hola")
    assert "no pudo contestar (ConnectionError)" in texto and "privado" not in texto
