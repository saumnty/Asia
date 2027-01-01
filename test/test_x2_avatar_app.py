"""La ventana de la boxer: la boca sigue a la voz, los estados llegan a la app y el .exe solo sirve sus archivos."""
import sys
import threading
import urllib.error
import urllib.request
from types import SimpleNamespace

import numpy as np
import pytest

import launcher
from core.voice.audio import Speaker
from core.x2 import avatar_app as app
from core.x2 import escritorio as es
from core.x2 import servidor as sv


@pytest.fixture
def bus(monkeypatch):
    nuevo = sv.Bus()
    monkeypatch.setattr(es, "_BUS", nuevo)
    return nuevo


def eventos(bus, tipo):
    return [e["datos"] for e in bus.desde(0)["eventos"] if e["tipo"] == tipo]


def test_el_volumen_por_tramos_sigue_al_audio():
    rate = 1000
    audio = np.concatenate([np.zeros(80), np.full(80, 0.5), np.full(80, 0.25)]).astype("float32")

    assert es.volumen_por_tramos(audio, rate, paso_ms=80) == [0, 100, 53]              # 100 es el percentil 95
    assert es.volumen_por_tramos(np.zeros(100), rate) == [0, 0, 0]
    assert es.volumen_por_tramos(np.array([]), rate) == []


def test_el_altavoz_avisa_a_la_app_al_sonar_y_al_cortar(bus, monkeypatch):
    monkeypatch.setitem(sys.modules, "sounddevice",
                        SimpleNamespace(play=lambda *a: None, wait=lambda: None, stop=lambda: None))
    Speaker().play(np.full(2205, 0.3, dtype="float32"), 22050)
    Speaker().stop()
    primero, corte = eventos(bus, "voz")

    assert primero["niveles"] and primero["paso"] == es.PASO_VOZ_MS and primero["t"] > 0
    assert set(primero) == {"t", "paso", "niveles"}                  # ni texto ni sonido
    assert corte["niveles"] == []


def test_sin_servicio_no_se_calcula_nada(monkeypatch):
    monkeypatch.setattr(es, "_BUS", None)
    monkeypatch.setattr(es, "volumen_por_tramos", lambda *a: pytest.fail("no debía calcularse"))

    es.publicar_voz(np.zeros(10), 100)


def test_escuchar_y_responder_en_la_terminal_se_ven_en_la_app(bus):
    oido = SimpleNamespace(reason="fin", text="hola", recorded_seconds=1.0)
    launcher.listen(SimpleNamespace(listen=lambda parar: oido), {})

    assert [d["estado"] for d in eventos(bus, "estado")] == ["escuchando", "libre"]


def test_el_estado_vuelve_a_libre_aunque_falle(bus):
    @launcher.publica_estado("pensando")
    def falla():
        raise RuntimeError("x")

    with pytest.raises(RuntimeError):
        falla()

    assert [d["estado"] for d in eventos(bus, "estado")] == ["pensando", "libre"]
    assert launcher.respond.__wrapped__.__name__ == "respond"


def test_el_servicio_entrega_three_y_el_modelo():
    servicio = sv.Servicio("k" * 40, estatico=es.WEB)

    for ruta, tipo in (("/static/vendor/three.module.js", "text/javascript"), ("/static/vendor/GLTFLoader.js", "text/javascript"),
                       ("/static/modelo/boxer.glb", "model/gltf-binary"), ("/static/avatar.html", "text/html")):
        r = servicio.atender(sv.Peticion("GET", ruta, {"Host": "127.0.0.1:8765"}))
        assert r.codigo == 200 and r.tipo.startswith(tipo), ruta


def test_three_no_importa_nada_de_fuera():
    for archivo in (es.WEB / "vendor").glob("*.js"):
        texto = archivo.read_text(encoding="utf-8")
        lineas = [linea for linea in texto.splitlines() if linea.startswith(("import ", "export ", "} from"))]
        assert all("from './" in linea for linea in lineas if " from " in linea), archivo.name


@pytest.mark.parametrize("ruta", ["/static/../avatar_app.py", "/static/..\\x.js", "/static//etc/x.js", "/static/LEEME.txt",
                                  "/static/C:/x.js", "/etc/passwd", "/static/"])
def test_la_ventana_no_sirve_nada_fuera_de_su_carpeta(ruta):
    assert app.archivo(ruta, es.WEB) is None


def test_la_ventana_sirve_su_pagina_solo_a_su_direccion():
    servidor = app.servir(es.WEB)
    puerto = servidor.server_address[1]
    abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open

    try:
        with abrir(f"http://127.0.0.1:{puerto}/", timeout=5) as r:
            assert b"/static/avatar.js" in r.read() and "script-src 'self'" in r.headers["Content-Security-Policy"]

        with pytest.raises(urllib.error.HTTPError):
            abrir(urllib.request.Request(f"http://127.0.0.1:{puerto}/", headers={"Host": "otra.example"}), timeout=5)
    finally:
        servidor.shutdown()
        servidor.server_close()


def test_reconoce_a_asia_solo_si_contesta_su_app():
    class R:
        def __init__(self, cuerpo):
            self.cuerpo = cuerpo

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self, n):
            return self.cuerpo

    def apagada(*a, **k):
        raise OSError("nadie")

    assert app.asia_encendida(lambda *a, **k: R(b"export class Boxer {"))
    assert not app.asia_encendida(lambda *a, **k: R(b"otra cosa"))
    assert not app.asia_encendida(apagada)


def test_cambia_a_asia_cuando_aparece_y_vuelve_cuando_se_apaga():
    respuestas = iter([False, True, True, False, True, False, False])
    cargadas = []
    cerrada = threading.Event()

    def encendida():
        valor = next(respuestas, None)

        if valor is None:
            cerrada.set()

        return bool(valor)

    app.vigilar(SimpleNamespace(load_url=cargadas.append), cerrada, "http://local/", encendida=encendida, cada=0)

    assert cargadas == [f"{app.ASIA}/#forma=boxer", "http://local/"]      # un fallo suelto no cambia de página


def test_el_exe_no_arrastra_el_resto_de_asia():
    fuente = (es.WEB.parent / "avatar_app.py").read_text(encoding="utf-8")

    assert "from core" not in fuente and "import core" not in fuente
