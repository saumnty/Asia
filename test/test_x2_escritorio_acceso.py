"""Lote 21-dic · grupo 5: la pregunta de /escritorio es clara y otra pestaña u origen sin token no puede usar la API."""
import json

import pytest

from core.permissions import PermissionEngine
from core.x2 import escritorio as es, servidor as sv
from core.x2.emparejar import Emparejador

ON = {"asia_2_x": True}
HOST = "127.0.0.1:8765"
RUTAS = [("GET", "/estado"), ("GET", "/yo"), ("GET", "/eventos?desde=0"), ("POST", "/preguntar"), ("POST", "/forma")]


class Falso:
    def __init__(self, d, m):
        self.direccion = d


class Brain:
    def __init__(self, tmp, settings=ON):
        self.settings, self.dir_servidor_2x, self.fabrica_servidor_2x = settings, tmp, Falso
        self.abrir_navegador_2x = lambda url: True


@pytest.fixture(autouse=True)
def limpio():
    yield
    es._BUS = None


def test_la_pregunta_de_escritorio_es_clara_y_sin_el_aviso_de_codigo_ajeno(tmp_path):
    vistas = []
    es.comando_escritorio(Brain(tmp_path), "", PermissionEngine(folders=[tmp_path]), lambda p, d: vistas.append(p) or ("sí", "texto"))
    assert vistas == ["¿Abro la app de Asia en tu navegador (solo este equipo)?"]
    assert not any("deshacer" in p or "Corre el código" in p or "servidor" in p for p in vistas)


def test_con_red_local_la_primera_no_dice_solo_este_equipo_y_la_segunda_conserva_su_aviso(tmp_path):
    vistas = []
    ajustes = {**ON, "servidor_2x": {"red_local": True}}
    es.comando_escritorio(Brain(tmp_path, ajustes), "", PermissionEngine(folders=[tmp_path]), lambda p, d: vistas.append(p) or ("sí", "texto"))
    assert vistas[0] == "¿Abro la app de Asia en tu navegador?" and len(vistas) == 2 and "red local" in vistas[1]


def test_servidor_encender_tambien_dice_su_frase(tmp_path):
    vistas = []
    es.comando_servidor(Brain(tmp_path), "encender", PermissionEngine(folders=[tmp_path]), lambda p, d: vistas.append(p) or ("sí", "texto"))
    assert vistas == ["¿Enciendo el servicio de Asia en 127.0.0.1:8765?"]


@pytest.fixture
def servicio(tmp_path):
    emp = Emparejador(tmp_path / "d.json", log=tmp_path / "s.jsonl")
    s = sv.Servicio("k" * 40, preguntar=lambda t: "hola", emparejador=emp, bus=sv.Bus(), estatico=es.WEB, forma="orbe",
                    guardar_forma=lambda f: None)
    token = emp.canjear(emp.crear_codigo(), "navegador")[1]
    return s, emp, token


def pedir(s, metodo, ruta, token=None, origin=None, host=HOST):
    cab = {"Host": host}
    if token:
        cab["Authorization"] = f"Bearer {token}"
    if origin:
        cab["Origin"] = origin
    cuerpo = json.dumps({"texto": "hola", "forma": "boxer"}).encode() if metodo == "POST" else b""
    return s.atender(sv.Peticion(metodo, ruta, cab, cuerpo, "127.0.0.1"))


@pytest.mark.parametrize("metodo,ruta", RUTAS)
def test_otra_pestana_sin_token_no_usa_ninguna_ruta(servicio, metodo, ruta):
    s, _, _ = servicio
    assert pedir(s, metodo, ruta).codigo == 401                                           # sin token
    assert pedir(s, metodo, ruta, origin="https://evil.example").codigo == 403           # página de otro sitio, sin token
    assert pedir(s, metodo, ruta, origin="http://127.0.0.1:9999").codigo == 403          # otro puerto del mismo equipo
    assert pedir(s, metodo, ruta, token="malo" * 10).codigo == 401


@pytest.mark.parametrize("metodo,ruta", RUTAS)
def test_ni_con_token_robado_vale_desde_otro_origen_ni_host_ajeno(servicio, metodo, ruta):
    s, _, token = servicio
    assert pedir(s, metodo, ruta, token, origin="https://evil.example").codigo == 403
    assert pedir(s, metodo, ruta, token, origin="http://localhost:8765").codigo == 403   # ni siquiera otro nombre del mismo equipo
    assert pedir(s, metodo, ruta, token, host="evil.example:8765").codigo == 403         # DNS rebinding
    assert pedir(s, metodo, ruta, token, origin=f"http://{HOST}").codigo == 200          # la app misma sí


def test_emparejar_desde_otro_origen_ni_gasta_el_codigo(servicio):
    s, emp, _ = servicio
    codigo = emp.crear_codigo()
    cuerpo = json.dumps({"codigo": codigo, "nombre": "x"}).encode()
    malo = s.atender(sv.Peticion("POST", "/emparejar", {"Host": HOST, "Origin": "https://evil.example"}, cuerpo, "127.0.0.1"))
    assert malo.codigo == 403 and "token" not in json.dumps(malo.datos)
    bueno = s.atender(sv.Peticion("POST", "/emparejar", {"Host": HOST, "Origin": f"http://{HOST}"}, cuerpo, "127.0.0.1"))
    assert bueno.codigo == 200 and bueno.datos["token"]


def test_el_token_en_la_direccion_no_vale_y_no_hay_cors(servicio):
    s, _, token = servicio
    assert pedir(s, "GET", f"/estado?token={token}").codigo == 401
    r = pedir(s, "GET", "/estado", token)
    assert not any(k.lower().startswith("access-control") for k in r.extra)
    assert not hasattr(sv._manejador(s), "do_OPTIONS")                                    # sin preflight: el navegador no autoriza nada de fuera
