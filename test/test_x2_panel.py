"""Las pantallas de la app de Asia (GET/POST /panel/<pantalla>): datos de ejemplo, solo en memoria y solo desde este equipo."""
import json

import pytest

from core.permissions import PermissionEngine
from core.x2 import escritorio as es, panel as pn, servidor as sv
from test_x2_escritorio import Brain, si

CLAVE = "k" * 40
PANTALLAS = ("agenda", "permisos", "codigo", "memoria", "modelos", "dispositivos", "ajustes")


def servicio(**kw):
    kw.setdefault("panel", pn.Panel())
    return sv.Servicio(CLAVE, **kw)


def pedir(s, metodo, ruta, cuerpo=None, token=CLAVE, cliente="127.0.0.1", host="127.0.0.1:8765"):
    cabeceras = {"Host": host, **({"Authorization": f"Bearer {token}"} if token else {})}
    return s.atender(sv.Peticion(metodo, ruta, cabeceras, json.dumps(cuerpo).encode() if cuerpo is not None else b"", cliente))


def hacer(s, pantalla, accion, ident="", valor=None):
    return pedir(s, "POST", f"/panel/{pantalla}", {"accion": accion, "id": ident, "valor": valor})


@pytest.fixture(autouse=True)
def limpio():
    yield
    es._BUS = None


def test_cada_pantalla_dice_que_son_datos_de_ejemplo():
    s = servicio()

    for pantalla in PANTALLAS:
        r = pedir(s, "GET", f"/panel/{pantalla}")
        assert r.codigo == 200 and r.datos["ejemplo"] is True and r.datos["datos"], pantalla

    assert pedir(s, "GET", "/panel/otra").codigo == 404
    assert pedir(s, "GET", "/panel/../yo").codigo == 404


def test_sin_token_o_desde_la_red_no_se_ven():
    s = servicio(red_local=True)
    assert pedir(s, "GET", "/panel/memoria", token="").codigo == 401
    r = pedir(s, "GET", "/panel/memoria", cliente="192.168.1.20", host="192.168.1.5:8765", token="")
    assert r.codigo == 401

    class Emparejado:
        def verificar(self, dado):
            return {"id": "tel", "nombre": "teléfono"}

    s = servicio(red_local=True, emparejador=Emparejado())
    r = pedir(s, "GET", "/panel/memoria", cliente="192.168.1.20", host="192.168.1.5:8765", token="t" * 40)
    assert r.codigo == 403 and "este equipo" in r.datos["error"]


def test_sin_panel_la_ruta_no_existe_y_el_veto_la_corta():
    assert pedir(servicio(panel=None), "GET", "/panel/agenda").codigo == 404
    vetado = servicio(autorizar=lambda accion, disp: "Esto es de 2.x: enciende asia_2_x en tu settings.json.")
    assert pedir(vetado, "GET", "/panel/agenda").codigo == 403
    assert hacer(vetado, "agenda", "agregar", valor="x").codigo == 403


def test_las_acciones_cambian_la_copia_y_no_los_ejemplos():
    s = servicio()
    r = hacer(s, "agenda", "agregar", valor="  Llamar\n al banco ")
    assert r.codigo == 200 and r.datos["datos"]["pendientes"][-1]["texto"] == "Llamar al banco"
    nuevo = r.datos["datos"]["pendientes"][-1]["id"]
    assert hacer(s, "agenda", "marcar", nuevo, True).datos["datos"]["pendientes"][-1]["hecho"] is True
    assert len(hacer(s, "agenda", "descartar", "a1").datos["datos"]["avisos"]) == 1
    assert len(hacer(s, "memoria", "olvidar", "m1").datos["datos"]["recuerdos"]) == 2
    activos = [m["id"] for m in hacer(s, "modelos", "usar", "o2").datos["datos"]["modelos"] if m["activo"]]
    assert activos == ["o2"]
    assert hacer(s, "modelos", "tope", valor=12).datos["datos"]["tope"] == 12.0
    assert hacer(s, "ajustes", "cambiar", "voz", False).datos["datos"]["opciones"][0]["valor"] is False
    assert len(pn.EJEMPLOS["memoria"]["recuerdos"]) == 3 and len(pn.Panel().leer("agenda")["datos"]["avisos"]) == 2


def test_lo_peligroso_no_queda_en_permitir_y_esta_computadora_no_se_quita():
    s = servicio()
    r = hacer(s, "permisos", "decidir", "r5", "permitir")
    assert r.codigo == 400 and "preguntar" in r.datos["error"]
    assert hacer(s, "permisos", "decidir", "r5", "negar").codigo == 200
    assert hacer(s, "permisos", "decidir", "r2", "permitir").codigo == 200
    assert hacer(s, "dispositivos", "revocar", "d1").codigo == 400
    assert len(hacer(s, "dispositivos", "revocar", "d2").datos["datos"]["dispositivos"]) == 2


def test_el_modo_codigo_de_ejemplo_no_resuelve_dos_veces():
    s = servicio()
    r = hacer(s, "codigo", "aprobar", "c1")
    assert "No escribí ningún archivo" in r.datos["datos"]["bitacora"][-1]["texto"]
    assert hacer(s, "codigo", "rechazar", "c1").codigo == 400
    assert hacer(s, "codigo", "instruccion", valor="otra cosa").datos["datos"]["bitacora"][-2]["texto"] == "otra cosa"


@pytest.mark.parametrize("pantalla, accion, ident, valor", [
    ("agenda", "agregar", "", "   "), ("agenda", "marcar", "p1", "sí"), ("agenda", "descartar", "zz", None),
    ("modelos", "tope", "", True), ("modelos", "tope", "", -1), ("modelos", "tope", "", "5"), ("modelos", "usar", "zz", None),
    ("ajustes", "cambiar", "voz", 1), ("memoria", "borrar_todo", "", None), ("memoria", ["olvidar"], "m1", None),
])
def test_lo_que_no_vale_da_400_y_no_cambia_nada(pantalla, accion, ident, valor):
    s = servicio()
    antes = pedir(s, "GET", f"/panel/{pantalla}").datos
    assert hacer(s, pantalla, accion, ident, valor).codigo == 400
    assert pedir(s, "GET", f"/panel/{pantalla}").datos == antes


def test_un_cuerpo_roto_o_un_tope_infinito_no_pasan():
    s = servicio()
    cabeceras = {"Host": "127.0.0.1:8765", "Authorization": f"Bearer {CLAVE}"}

    for cuerpo in (b"", b"[]", b"no json", b'{"id": "x"}', b"[" * 5000):
        assert s.atender(sv.Peticion("POST", "/panel/agenda", cabeceras, cuerpo)).codigo == 400, cuerpo[:20]

    for numero in (b"NaN", b"Infinity"):
        cuerpo = b'{"accion": "tope", "valor": ' + numero + b"}"
        assert s.atender(sv.Peticion("POST", "/panel/modelos", cabeceras, cuerpo)).codigo == 400


def test_el_escritorio_enciende_con_las_pantallas_y_el_flag_apagado_las_corta(tmp_path):
    b = Brain(tmp_path, {"asia_2_x": True})
    es.comando_servidor(b, "encender", PermissionEngine(folders=[tmp_path]), si)
    s = b.servidor_activo_2x.servidor.servicio
    token = (tmp_path / "token.key").read_text(encoding="ascii")
    assert pedir(s, "GET", "/panel/agenda", token=token).codigo == 200
    b.settings["asia_2_x"] = False
    assert pedir(s, "GET", "/panel/agenda", token=token).codigo == 403


def test_la_app_tiene_las_ocho_pantallas_y_cada_boton_llama_a_una_accion_que_existe():
    import re

    html = (es.WEB / "index.html").read_text(encoding="utf-8")
    js = (es.WEB / "pantallas.js").read_text(encoding="utf-8")
    assert set(re.findall(r'href="#(\w+)"', html)) == {"conversacion", *PANTALLAS}
    assert "Datos de ejemplo" in html

    for pantalla in PANTALLAS:
        assert re.search(rf"^  {pantalla}\(d, app\)", js, re.M), pantalla

    usadas = set()

    for pantalla in PANTALLAS:
        bloque = re.split(r"^  (?=\w+\(d, app\))", js, flags=re.M)
        cuerpo = next(b for b in bloque if b.startswith(pantalla + "("))
        usadas |= {(pantalla, a) for a in re.findall(rf'(?:hacer\(|actuar\("{pantalla}", )"(\w+)"', cuerpo)}

    assert usadas == set(pn.ACCIONES)


def test_el_servicio_entrega_las_pantallas():
    r = servicio(estatico=es.WEB).atender(sv.Peticion("GET", "/static/pantallas.js", {"Host": "127.0.0.1:8765"}))
    assert r.codigo == 200 and r.tipo.startswith("text/javascript")


def test_un_sustituto_suelto_no_rompe_la_pantalla():
    s = servicio()
    r = hacer(s, "agenda", "agregar", valor="hola \ud83d mundo")
    assert r.codigo == 200 and r.datos["datos"]["pendientes"][-1]["texto"] == "hola mundo"
    json.dumps(pedir(s, "GET", "/panel/agenda").datos, ensure_ascii=False).encode("utf-8")
    assert hacer(s, "codigo", "instruccion", valor="\udc00").codigo == 400


def test_la_etiqueta_solo_se_quita_con_fuente_real_y_entonces_no_se_cambia_el_ejemplo(monkeypatch):
    monkeypatch.setitem(pn.REALES, "memoria", lambda: {"recuerdos": []})
    s = servicio()
    r = pedir(s, "GET", "/panel/memoria")
    assert r.datos["ejemplo"] is False and r.datos["datos"] == {"recuerdos": []}
    assert hacer(s, "memoria", "olvidar", "m1").codigo == 400


def test_la_app_no_gasta_intentos_sin_token_ni_lugares_con_un_token_bueno():
    js = (es.WEB / "app.js").read_text(encoding="utf-8")
    assert 'if (token()) cabeceras.Authorization' in js                      # sin token no hay cabecera que cuente como fallo
    assert "localStorage.removeItem(CLAVE); clearInterval(sondeo)" in js     # tras un 401 deja de insistir
    assert "if (m) entrar(); else arrancar();" in js                         # el código solo se canjea si el token no sirve
    assert 'if (!token()) { $("nota")' in js
