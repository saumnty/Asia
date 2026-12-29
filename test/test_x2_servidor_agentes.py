"""Las rutas /agente/… del servicio (GET no; POST con el token del equipo) y la Central que comparten con /equipos."""
import json

import pytest

from core.permissions import PermissionEngine
from core.x2 import equipos, escritorio as es, servidor as sv
from test_x2_escritorio import Brain, si

CLAVE = "k" * 40
HOST = "127.0.0.1:8765"


@pytest.fixture(autouse=True)
def limpio():
    yield
    es._BUS = None


@pytest.fixture
def armado(tmp_path):
    motor = PermissionEngine(folders=[tmp_path], audit_path=tmp_path / "permisos.jsonl", config_path=tmp_path / "permisos.json")
    ajustes = {"asia_2_x": True}
    central = equipos.Central(ajustes, motor, archivo=tmp_path / "equipos.json", bitacora=tmp_path / "bitacora.jsonl")
    token, motivo = central.alta("laptop", si)
    assert token, motivo
    servicio = sv.Servicio(CLAVE, agentes=central.atender)
    return servicio, central, token, ajustes


def pedir(servicio, ruta, cuerpo=None, token="", metodo="POST", cliente="127.0.0.1", host=HOST, **extra):
    cabeceras = {"Host": host, **({"Authorization": f"Bearer {token}"} if token else {}), **extra}
    return servicio.atender(sv.Peticion(metodo, ruta, cabeceras, json.dumps(cuerpo or {}).encode(), cliente))


def test_ciclo_completo_por_el_servicio(armado):
    servicio, central, token, _ = armado
    ident, _ = central.pedir("laptop", "carpetas", {})
    ordenes = pedir(servicio, "/agente/sondear", token=token).datos["ordenes"]
    assert [o["id"] for o in ordenes] == [ident]
    assert pedir(servicio, "/agente/resultado", {"id": ident, "texto": "docs"}, token).codigo == 200
    assert "docs" in central.tomar("laptop", ident)


def test_resultado_de_orden_no_entregada_o_repetido_da_400(armado):
    servicio, central, token, _ = armado
    ident, _ = central.pedir("laptop", "carpetas", {})
    cuerpo = {"id": ident, "texto": "x"}
    assert pedir(servicio, "/agente/resultado", cuerpo, token).codigo == 400         # aún no la recogió
    pedir(servicio, "/agente/sondear", token=token)
    assert pedir(servicio, "/agente/resultado", cuerpo, token).codigo == 200
    assert pedir(servicio, "/agente/resultado", cuerpo, token).codigo == 400


def test_token_de_equipo_no_abre_la_app_ni_al_reves(armado):
    servicio, _, token, _ = armado
    assert pedir(servicio, "/estado", token=token, metodo="GET").codigo == 401
    assert pedir(servicio, "/agente/sondear", token=CLAVE).codigo == 401


def test_token_malo_de_equipo_no_bloquea_la_app(armado):
    servicio, _, _, _ = armado

    for _ in range(sv.MAX_FALLOS * 2):
        pedir(servicio, "/agente/sondear", token="m" * 40)

    assert pedir(servicio, "/estado", token=CLAVE, metodo="GET").codigo == 200


def test_origin_host_metodo_consulta_y_red_se_niegan(armado):
    servicio, _, token, _ = armado
    assert pedir(servicio, "/agente/sondear", token=token, Origin="http://malo.example").codigo == 403
    assert pedir(servicio, "/agente/sondear", token=token, host="malo.example:8765").codigo == 403
    assert pedir(servicio, "/agente/sondear", token=token, metodo="GET").codigo == 404
    assert pedir(servicio, "/agente/sondear?a=1", token=token).codigo == 404
    assert pedir(servicio, "/agente/otra", token=token).codigo == 404
    assert pedir(servicio, "/agente/sondear", token=token, cliente="192.168.1.9", host="192.168.1.2:8765").codigo == 403
    assert pedir(sv.Servicio(CLAVE), "/agente/sondear", token=token).codigo == 404


def test_flag_apagado_503_y_vacia_la_cola(armado):
    servicio, central, token, ajustes = armado
    central.pedir("laptop", "carpetas", {})
    ajustes["asia_2_x"] = False
    assert pedir(servicio, "/agente/sondear", token=token).codigo == 503 and not central.pendientes


def test_solo_el_resultado_admite_un_cuerpo_grande():
    assert sv.limite_cuerpo("POST", "/agente/resultado") == sv.MAX_CUERPO_RESULTADO
    for metodo, ruta in (("POST", "/agente/sondear"), ("POST", "/preguntar"), ("GET", "/agente/resultado")):
        assert sv.limite_cuerpo(metodo, ruta) == sv.MAX_CUERPO


def test_baja_mientras_preguntaba_no_encola(armado):
    _, central, _, _ = armado

    def baja_y_si(pregunta, detalle=""):
        central.baja("laptop")
        return si(pregunta, detalle)

    ident, motivo = central.pedir("laptop", "escribir", {"ruta": "a"}, baja_y_si)
    assert ident is None and "dado de alta" in motivo and not central.pendientes.get("laptop")


def test_el_servicio_encendido_usa_la_misma_central_que_equipos(tmp_path):
    brain = Brain(tmp_path)
    motor = brain.engine if hasattr(brain, "engine") else PermissionEngine(
        folders=[tmp_path], audit_path=tmp_path / "p.jsonl", config_path=tmp_path / "p.json")
    assert es.encender(brain, motor, si) == ""
    central = equipos.central_de(brain, motor)
    central.archivo, central.log = tmp_path / "equipos.json", tmp_path / "bitacora.jsonl"
    token, _ = central.alta("pc", si)
    r = pedir(brain.servidor_activo_2x.servidor.servicio, "/agente/sondear", token=token,
              host=f"127.0.0.1:{brain.servidor_activo_2x.servidor.servicio.puerto}")
    assert r.codigo == 200 and r.datos == {"ordenes": []}
    es.apagar(brain)


def test_tu_regla_contra_el_servidor_tambien_corta_a_los_equipos(armado):
    servicio, central, token, _ = armado
    central.pedir("laptop", "carpetas", {})
    central.engine.config_path.write_text(json.dumps(
        {"reglas": [{"id": "no", "herramienta": "servidor", "efecto": "prohibido"}]}), encoding="utf-8")
    central.engine.reload_config()
    assert pedir(servicio, "/agente/sondear", token=token).codigo == 403


def test_volver_del_modo_local_no_deja_a_los_equipos_fuera(armado, tmp_path):
    servicio, central, token, _ = armado
    viejo = central.engine
    central.engine = PermissionEngine(folders=[tmp_path], mode="local", audit_path=tmp_path / "l.jsonl",
                                      config_path=tmp_path / "l.json")
    central.vigente = lambda: viejo
    assert pedir(servicio, "/agente/sondear", token=token).codigo == 200
