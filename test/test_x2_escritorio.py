"""La casa de Asia: /escritorio, /servidor, /forma, la app estática y sus ganchos. Sin red ni navegador reales."""
import json
import re
from pathlib import Path

import pytest

from core.permissions import PermissionEngine
from core.x2 import cableado, escritorio as es, servidor as sv

ON = {"asia_2_x": True}
si = lambda p, d: ("sí", "texto")


class Falso:
    def __init__(self, d, m):
        self.direccion = d


class Brain:
    def __init__(self, tmp, settings=ON):
        self.settings = settings
        self.dir_servidor_2x = tmp
        self.fabrica_servidor_2x = Falso
        self.abierto = []
        self.abrir_navegador_2x = lambda url: self.abierto.append(url) or True


@pytest.fixture(autouse=True)
def limpio():
    yield
    es._BUS = None


def motor(tmp):
    return PermissionEngine(folders=[tmp])


def test_escritorio_enciende_abre_el_navegador_con_el_codigo_en_el_fragmento(tmp_path):
    b = Brain(tmp_path)
    texto = es.comando_escritorio(b, "", motor(tmp_path), si)
    assert "Abrí la app" in texto and len(b.abierto) == 1
    url = b.abierto[0]
    assert url.startswith("http://127.0.0.1:8765/#codigo=") and "?" not in url
    codigo = url.split("=")[1]
    assert codigo in texto
    token = b.servidor_activo_2x.emparejador.canjear(codigo, "navegador")
    assert token is not None


def test_sin_si_no_se_abre_nada(tmp_path):
    b = Brain(tmp_path)
    assert "No abro" in es.comando_escritorio(b, "", motor(tmp_path), None) and not b.abierto


def test_modo_local_lo_impide(tmp_path):
    b = Brain(tmp_path)
    assert "local" in es.comando_escritorio(b, "", PermissionEngine(folders=[tmp_path], mode="local"), si).lower()


def test_servidor_codigo_dispositivos_revocar_solo_en_la_terminal(tmp_path):
    b, e = Brain(tmp_path), motor(tmp_path)
    assert "apagado" in es.comando_servidor(b, "dispositivos", e, si)
    es.comando_servidor(b, "encender", e, si)
    codigo = re.search(r": (\w{8}) ", es.comando_servidor(b, "codigo", e, si)).group(1)
    ident, tok = b.servidor_activo_2x.emparejador.canjear(codigo, "tel\x1b[31m", "127.0.0.1")
    lista = es.comando_servidor(b, "dispositivos", e, si)
    assert ident in lista and "\x1b" not in lista
    assert es.comando_servidor(b, f"revocar {ident}", e, si) == "Revocado."
    assert "REVOCADO" in es.comando_servidor(b, "dispositivos", e, si)
    assert "Uso" in es.comando_servidor(b, "borrar todo", e, si)
    assert "apagado" in es.comando_servidor(b, "apagar", e, si)


def test_forma_se_guarda_y_llega_a_la_app(tmp_path):
    b, e = Brain(tmp_path), motor(tmp_path)
    assert "Uso" in es.comando_forma(b, "perro", e, si)
    assert "boxer" in es.comando_forma(b, "boxer", e, si)
    assert es.leer_forma(tmp_path / "forma.json") == "boxer"
    es.comando_servidor(b, "encender", e, si)
    assert b.servidor_activo_2x.servidor.servicio.forma == "boxer"
    es.comando_forma(b, "orbe", e, si)
    ev = b.servidor_activo_2x.bus.desde(0)["eventos"]
    assert ev[-1]["datos"] == {"forma": "orbe"}


def test_show_state_y_avisos_llegan_al_bus_solo_si_hay_servicio(tmp_path):
    es.publicar_estado("escuchando", [1, 2])           # apagado: nada ni error
    b, e = Brain(tmp_path), motor(tmp_path)
    es.comando_servidor(b, "encender", e, si)
    es.publicar_estado("escuchando", [0.4] * 5)
    es.publicar_avisos(["Hay un resultado nuevo"])
    ev = b.servidor_activo_2x.bus.desde(0)["eventos"]
    assert [x["tipo"] for x in ev] == ["estado", "aviso"] and ev[0]["datos"] == {"estado": "escuchando"}


def test_launcher_show_state_llama_al_escritorio(tmp_path):
    import launcher
    b, e = Brain(tmp_path), motor(tmp_path)
    es.comando_servidor(b, "encender", e, si)
    launcher.show_state(object(), "pensando", [0.1])
    assert b.servidor_activo_2x.bus.desde(0)["eventos"][0]["datos"] == {"estado": "pensando"}


def test_los_comandos_estan_en_el_cableado():
    assert {"/escritorio", "/servidor", "/forma"} <= set(cableado.OTROS)


def test_la_app_no_usa_cdn_ni_html_de_fuera():
    for archivo in (a for a in es.WEB.iterdir() if a.is_file()):        # vendor/ es three.js, se revisa aparte
        texto = archivo.read_text(encoding="utf-8")
        assert not re.search(r"https?://(?!127\.0\.0\.1)", texto), archivo.name
        assert "innerHTML" not in texto and "eval(" not in texto, archivo.name
    html = (es.WEB / "index.html").read_text(encoding="utf-8")
    assert "<script>" not in html and "style=" not in html          # la CSP no deja nada en línea


def test_el_servicio_entrega_la_app_con_sus_tipos(tmp_path):
    s = sv.Servicio("k" * 40, estatico=es.WEB)
    for ruta, tipo in (("/", "text/html"), ("/static/app.js", "text/javascript"), ("/static/orbe.js", "text/javascript"),
                       ("/static/boxer.js", "text/javascript"), ("/static/app.css", "text/css")):
        r = s.atender(sv.Peticion("GET", ruta, {"Host": "127.0.0.1:8765"}))
        assert r.codigo == 200 and r.tipo.startswith(tipo), ruta
    assert s.atender(sv.Peticion("GET", "/static/LEEME.txt", {"Host": "127.0.0.1:8765"})).codigo != 200


def test_ventana_sin_pywebview_dice_que_falta_y_con_el_modulo_solo_abre_la_direccion_local():
    from core.x2 import escritorio_ventana as ev

    class W:
        llamadas = []
        create_window = staticmethod(lambda *a, **k: W.llamadas.append(a))
        start = staticmethod(lambda: None)

    assert ev.abrir(modulo=W) == "" and W.llamadas[0][1] == "http://127.0.0.1:8765/"
    import builtins, sys
    real = builtins.__import__
    sys.modules.pop("webview", None)
    builtins.__import__ = lambda n, *a, **k: (_ for _ in ()).throw(ImportError()) if n == "webview" else real(n, *a, **k)
    try:
        assert "Falta pywebview" in ev.abrir()
    finally:
        builtins.__import__ = real


def test_el_texto_del_marcador_del_boxer_no_queda_bajo_los_botones_ni_el_estado():
    """Lote 21-dic: los botones (.forma, bottom 10px, ~36 px) y el estado (bottom 48px, ~20 px) ocupan los últimos ~70 px del lienzo."""
    js = (es.WEB / "boxer.js").read_text(encoding="utf-8")
    css = (es.WEB / "app.css").read_text(encoding="utf-8")
    ys = [int(n) for n in re.findall(r"fillText\([^;]*?, ?h - (\d+)\)", js)]
    assert ys and min(ys) >= 76, ys
    assert "Marcador del bóxer: falta el modelo" in js and "(ver LEEME.txt)" in js
    assert int(re.search(r"\.estado \{[^}]*bottom:(\d+)px", css)[1]) + 22 < min(ys)
