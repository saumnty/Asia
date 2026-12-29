"""Punto 10: credenciales limitadas de los bots y voz en segundo plano simulada."""
from types import SimpleNamespace

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.permissions import PermissionEngine, puente
from core.permissions.engine import escritura_protegida
from core.x2 import bots as bt, bots_credenciales as bc, bots_reunion, cableado, voz_fondo

SI = lambda *a: ("sí", "texto")
ENTORNO = {"BOT_EJEMPLO_TOKEN": "secreto-del-bot", "OTRA_CLAVE": "no-es-suya"}


@pytest.fixture
def mundo(tmp_path):
    s = SettingsManager()
    s.set("asia_2_0", True)
    s.set("asia_2_x", True)
    return s, PermissionEngine(folders=[tmp_path]), tmp_path


def hacer(mundo, ejecutor, ask=SI, **kw):
    s, motor, tmp = mundo
    return bc.ejecutar(s, motor, bt.bot_ejemplo(), "redactar_borrador", {"tema": "x"}, ask, ejecutor, ENTORNO,
                       bitacora=tmp / "b.jsonl", **kw)


def test_la_caja_solo_da_lo_suyo_y_tapa_el_valor(mundo):
    def ejecutor(accion, datos, caja):
        with pytest.raises(bt.ErrorBot):
            caja.usar("OTRA_CLAVE")
        return "usé " + caja.usar("token")

    r = hacer(mundo, ejecutor)
    assert r.ejecutada and r.texto == "usé " + bc.TAPADO


def test_sin_si_no_se_toca_la_credencial(mundo):
    r = hacer(mundo, lambda *a: pytest.fail("ejecutó"), ask=None)
    assert not r.ejecutada and bc.Estado().leer()["usos"] == {}


def test_tope_por_hora(mundo):
    for _ in range(bc.POR_HORA):
        assert hacer(mundo, lambda *a: "ok", reloj=lambda: 1000.0).ejecutada
    assert "última hora" in hacer(mundo, lambda *a: "ok", reloj=lambda: 1001.0).texto
    assert hacer(mundo, lambda *a: "ok", reloj=lambda: 1000.0 + 3601).ejecutada


def test_revocar_permitir_y_estado_roto(mundo):
    s, motor, _ = mundo
    s.set("bots_2x", [{"nombre": "cartero", "proposito": "p", "credenciales": {"token": "BOT_EJEMPLO_TOKEN"},
                       "permisos": ["redactar"], "acciones": [{"nombre": "redactar", "permiso": "redactar"}]}])
    cmd = lambda resto, ask=SI: bots_reunion.comando_bots(SimpleNamespace(settings=s), resto, motor, ask)
    assert "BOT_EJEMPLO_TOKEN" in cmd("credenciales cartero") and "secreto" not in cmd("credenciales cartero")
    cmd("revocar cartero")
    assert "REVOCADO" in cmd("credenciales cartero")
    cmd("permitir cartero", ask=None)
    assert bc.Estado().revocado("cartero")
    cmd("permitir cartero")
    assert not bc.Estado().revocado("cartero")
    paths.BOT_CREDENTIALS_FILE.write_text("roto", encoding="utf-8")
    assert bc.Estado().revocado("cualquiera")


class Fondo:
    def __init__(self, *frases):
        self.frases, self.dichas, self.vias = list(frases), [], []
        self.pendiente = self.silencio = False
        self.fondo = voz_fondo.Fondo(lambda: self.frases.pop(0) if self.frases else None, self.responder,
                                     lambda: self.pendiente, lambda: self.silencio)
        self.fondo.encendido = True

    def responder(self, texto):
        self.dichas.append(texto)
        self.vias.append(puente.via_actual())


def test_de_fondo_solo_con_oye_asia():
    f = Fondo("apaga todo", "Oye Asia, ¿qué hora es?", "oye asia /pc correr x", "oye asia", "Hey Asia: hola")
    assert [f.fondo.paso() for _ in range(6)] == ["descartado", "atendido", "descartado", "descartado", "atendido", "nada"]
    assert f.dichas == ["qué hora es?", "hola"] and f.vias == ["seguida", "seguida"]
    assert puente.via_actual() != "seguida"


def test_de_fondo_nunca_contesta_un_si_y_en_silencio_no_escucha():
    f = Fondo("oye asia sí")
    f.pendiente = True
    assert f.fondo.paso() == "pendiente" and not f.dichas
    f = Fondo("oye asia hola")
    f.silencio = True
    assert f.fondo.paso() == "silencio" and f.frases == ["oye asia hola"]


def test_comando_fondo(mundo):
    s, motor, _ = mundo
    brain = SimpleNamespace(settings=s)
    voz_fondo.comando_fondo(brain, "on", motor, None)
    assert "apagada" in voz_fondo.comando_fondo(brain, "estado", motor, None)
    assert voz_fondo.comando_fondo(brain, "on", motor, SI) == voz_fondo.SIN_MICROFONO
    assert "encendida" in voz_fondo.comando_fondo(brain, "estado", motor, SI)
    voz_fondo.comando_fondo(brain, "off", motor, SI)
    assert brain.fondo.paso() == "apagado"


def test_cableado_y_protegido():
    assert cableado.OTROS["/fondo"] is voz_fondo.comando_fondo
    assert escritura_protegida(paths.PROJECT_ROOT / "data" / "bots" / "credenciales.json")
