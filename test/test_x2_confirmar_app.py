"""El «sí» desde la app en dos pasos: nada cambia al pedir, un boleto de un solo uso, y el motor siempre pregunta."""
import json
import threading

import pytest

from core.permissions import PermissionEngine, Request
from core.x2 import confirmar_app as ca, panel as pn, panel_real, servidor as sv
from core.x2.emparejar import Emparejador
from test_x2_escritorio import Brain

CLAVE = "k" * 40
HOST = "127.0.0.1:8765"


class Armado:
    def __init__(self, tmp, **motor):
        self.tmp, self.ahora, self.ajustes = tmp, [1000.0], {"asia_2_x": True}
        self.motor = PermissionEngine(folders=[tmp], audit_path=tmp / "permisos.jsonl", config_path=tmp / "permisos.json", **motor)
        self.emp = Emparejador(tmp / "dispositivos.json", log=tmp / "servidor.jsonl")
        self.yo, self.token = self.emparejar("esta ventana")
        self.otro, self.token_otro = self.emparejar("teléfono")
        brain = Brain(tmp, self.ajustes)
        brain.autorizados_dispositivos = panel_real.dv.Autorizados(tmp / "autorizados.json")
        confirmador = ca.Confirmador(self.ajustes, self.motor, reloj=lambda: self.ahora[0], log=tmp / "servidor.jsonl")
        self.servicio = sv.Servicio(CLAVE, emparejador=self.emp, red_local=True,
                                    panel=pn.Panel(panel_real.fuentes(brain, self.emp), confirmador))

    def emparejar(self, nombre):
        return self.emp.canjear(self.emp.crear_codigo(), nombre)

    def post(self, ident=None, confirmar=None, accion="revocar", token=None, valor=None, cliente="127.0.0.1", host=HOST):
        cuerpo = {"accion": accion, "id": ident or f"emp:{self.otro}", "valor": valor}

        if confirmar is not None:
            cuerpo["confirmar"] = confirmar

        return self.servicio.atender(sv.Peticion("POST", "/panel/dispositivos", {
            "Host": host, "Authorization": f"Bearer {token or self.token}"}, json.dumps(cuerpo).encode(), cliente))

    def boleto(self):
        r = self.post()
        assert r.codigo == 202, r.datos
        return r.datos["confirmar"]["id"]

    def activo(self):
        return self.emp.verificar(self.token_otro) is not None


@pytest.fixture
def a(tmp_path):
    return Armado(tmp_path)


def test_pedir_no_cambia_nada_y_muestra_la_pregunta(a):
    def guardado():
        datos = json.loads(a.emp.archivo.read_text(encoding="utf-8"))["dispositivos"]
        return [{k: v for k, v in d.items() if k != "ultimo_uso"} for d in datos]

    antes = guardado()
    r = a.post()
    assert r.codigo == 202 and r.datos["confirmar"]["detalle"]
    assert r.datos["confirmar"]["pregunta"] == f"Esto no se puede deshacer. ¿Quito el acceso a «teléfono» (id {a.otro[:4]})?"
    assert guardado() == antes and a.activo()


def test_confirmar_lo_hace_una_sola_vez(a):
    boleto = a.boleto()
    assert a.post(confirmar=boleto).codigo == 200 and not a.activo()
    assert a.post(confirmar=boleto).codigo == 409


@pytest.mark.parametrize("cambio", [{"confirmar": "otro"}, {"confirmar": 5}, {"accion": "olvidar"}, {"valor": True},
                                    {"ident": "emp:yo"}])
def test_un_intento_que_no_coincide_no_vale_y_gasta_el_boleto(a, cambio):
    boleto = a.boleto()
    r = a.post(**{"confirmar": boleto, **cambio})
    assert r.codigo == 409 and a.activo()
    assert a.post(confirmar=boleto).codigo == 409 and a.activo()


def test_caducado_o_desde_otro_dispositivo_no_vale(a):
    boleto = a.boleto()
    assert a.post(confirmar=boleto, token=a.token_otro).codigo == 409 and a.activo()
    boleto = a.boleto()
    a.ahora[0] += ca.CADUCA_S + 1
    assert a.post(confirmar=boleto).codigo == 409 and a.activo()


def test_si_cambio_lo_mostrado_no_se_hace(a):
    boleto = a.boleto()
    datos = json.loads(a.emp.archivo.read_text(encoding="utf-8"))
    next(d for d in datos["dispositivos"] if d["id"] == a.otro)["nombre"] = "otro nombre"
    a.emp.archivo.write_text(json.dumps(datos), encoding="utf-8")
    r = a.post(confirmar=boleto)
    assert r.codigo == 409 and r.datos["error"] == ca.CAMBIO and a.activo()


def test_usar_el_aparato_entre_los_dos_pasos_no_lo_invalida(a):
    boleto = a.boleto()
    a.emp.reloj = lambda: 4_000_000_000.0
    assert a.activo()                                           # actualiza «último uso»
    assert a.post(confirmar=boleto).codigo == 200


def test_sin_boleto_nunca_se_hace(a):
    for _ in range(3):
        assert a.post().codigo == 202

    assert a.activo()


def test_ni_regla_libre_ni_permisos_dados_ni_modo_abierto_lo_saltan(tmp_path):
    (tmp_path / "permisos.json").write_text(json.dumps({
        "reglas": [{"id": "todo", "herramienta": "x2-app", "efecto": "libre"}]}), encoding="utf-8")
    a = Armado(tmp_path, mode="abierto")
    a.motor.reload_config()
    r = a.post()
    assert r.codigo == 202 and a.activo()
    peticion = ca.peticion("revocar", "emparejado-1", "¿?", "d")
    assert a.motor._once_only(peticion, "escribir")
    assert a.motor.authorize(peticion, None).permitido is False


def test_tu_regla_que_lo_prohibe_manda(tmp_path):
    (tmp_path / "permisos.json").write_text(json.dumps({
        "reglas": [{"id": "no", "herramienta": "x2-app", "efecto": "prohibido"}]}), encoding="utf-8")
    a = Armado(tmp_path)
    assert a.post().codigo == 400 and a.activo()


def test_permisos_json_roto_se_niega(a):
    (a.tmp / "permisos.json").write_text("{roto", encoding="utf-8")
    assert a.post().codigo == 400 and a.activo()


def test_no_toca_la_pregunta_pendiente_de_la_terminal(a):
    a.motor.check(Request("asia", "ejecutar", "algo", nivel="ejecutar"))
    pendiente = a.motor.pending
    assert pendiente is not None
    assert a.post(confirmar=a.boleto()).codigo == 200
    assert a.motor.pending is pendiente and "sin-respuesta" not in (a.tmp / "permisos.jsonl").read_text(encoding="utf-8")


@pytest.mark.parametrize("cambio", ["flag", "local"])
def test_flag_apagado_o_modo_local_entre_los_dos_pasos_lo_corta(a, cambio):
    boleto = a.boleto()

    if cambio == "flag":
        a.ajustes["asia_2_x"] = False
    else:
        a.motor.mode = "local"

    assert a.post(confirmar=boleto).codigo == 409 and a.activo()


def test_el_token_maestro_y_la_red_local_no_cambian_nada(a):
    assert a.post(token=CLAVE).codigo == 400
    r = a.post(cliente="192.168.1.20", host="192.168.1.5:8765")
    assert r.codigo == 403 and a.activo()


def test_dos_confirmaciones_a_la_vez_solo_una_vale(a):
    boleto, codigos = a.boleto(), []
    hilos = [threading.Thread(target=lambda: codigos.append(a.post(confirmar=boleto).codigo)) for _ in range(2)]

    for hilo in hilos:
        hilo.start()

    for hilo in hilos:
        hilo.join()

    assert sorted(codigos) == [200, 409]


def test_bitacora_con_origen_app_y_sin_boleto(a):
    boleto = a.boleto()
    a.post(confirmar=boleto)
    permisos = (a.tmp / "permisos.jsonl").read_text(encoding="utf-8")
    servidor = (a.tmp / "servidor.jsonl").read_text(encoding="utf-8")
    assert '"app"' in permisos and "app_hecha" in servidor and boleto not in servidor + permisos


def test_dos_aparatos_con_el_mismo_nombre_se_distinguen(a):
    gemelo, _ = a.emparejar("teléfono")
    preguntas = {a.post(f"emp:{i}").datos["confirmar"]["pregunta"] for i in (a.otro, gemelo)}
    assert len(preguntas) == 2


def test_si_no_se_puede_leer_no_se_guarda_encima(a, monkeypatch):
    antes = a.emp.archivo.read_bytes()
    original = type(a.emp.archivo).read_text

    def falla(ruta, *args, **kw):
        if ruta == a.emp.archivo:
            raise PermissionError("ocupado")
        return original(ruta, *args, **kw)

    monkeypatch.setattr(type(a.emp.archivo), "read_text", falla)
    assert a.emp.canjear(a.emp.crear_codigo(), "nuevo") is None and not a.emp.revocar(a.otro)
    monkeypatch.undo()
    assert a.emp.archivo.read_bytes() == antes


def test_el_motor_vigente_manda_aunque_el_de_encender_no_diga_nada(tmp_path):
    a = Armado(tmp_path)
    otro = PermissionEngine(folders=[tmp_path], mode="local", audit_path=tmp_path / "p2.jsonl",
                            config_path=tmp_path / "permisos.json")
    boleto = a.boleto()
    a.servicio.panel.confirmador.engine = lambda: otro
    assert a.post(confirmar=boleto).codigo == 409 and a.activo()
