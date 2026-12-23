"""Autoaprendizaje 2.x: dos fuentes, verificador que solo veta, y sí/no por hecho. Sin red ni modelos reales."""
from types import SimpleNamespace

import pytest

from core.aprendizaje import verificacion as V
from core.aprendizaje.almacen import Almacen
from core.permissions.engine import PermissionEngine
from core.web.busqueda import Busqueda, Motor, Resultado
from core.x2 import aprender_2x as a2

ON = {"asia_2_x": True}


def hecho(afirmacion="La capital de Francia es París", fuentes=2, confianza="alta", cita="París es la capital de Francia"):
    return V.Hecho(afirmacion, cita, "https://x.test/a", "x.test", "T", "", confianza, ["https://y.test/b"], [], fuentes)


class Esc:
    """Un escalador falso: devuelve lo que se le diga y recuerda lo que «salió»."""
    def __init__(self, texto="", nivel=2, motivo=""):
        self.texto, self.nivel, self.motivo, self.enviado = texto, nivel, motivo, []

    def responder(self, tipo, texto, **kw):
        self.enviado.append((tipo, texto, kw))
        return SimpleNamespace(texto=self.texto, nivel=self.nivel, motivo=self.motivo)


def aprendiz(tmp_path, esc, **kw):
    engine = PermissionEngine(folders=[tmp_path])
    engine.attended = True
    ap = a2.Aprendiz2x(engine, None, None, Almacen(tmp_path / "a.db"), config={"activo": True},
                       verificador=a2.Verificador(SimpleNamespace(settings=ON), engine, esc), **kw)
    return ap


def test_leer_veredicto_solo_acepta_booleanos_exactos():
    assert a2.leer_veredicto('[{"n":1,"respalda":true,"inversion":false}]', 1) == {1: True}
    assert a2.leer_veredicto('[{"n":1,"respalda":"true","inversion":false}]', 1) == {1: False}
    assert a2.leer_veredicto('[{"n":1,"respalda":true,"inversion":true}]', 1) == {1: False}
    assert a2.leer_veredicto('[{"n":1,"respalda":true}]', 1) == {1: False}
    assert a2.leer_veredicto("claro que sí, todo bien", 2) == {1: False, 2: False}
    assert a2.leer_veredicto('[{"n":9,"respalda":true,"inversion":false}]', 1) == {1: False}


def test_el_verificador_aprueba_y_rechaza_por_item(tmp_path):
    esc = Esc('[{"n":1,"respalda":true,"inversion":false},{"n":2,"respalda":false,"inversion":false}]')
    ap = aprendiz(tmp_path, esc, confirmar=False)
    buenos, malos = hecho(), hecho("Marte es un planeta rojo", cita="Marte es rojo")
    ap.filtrar([buenos, malos], ask=lambda p, d: ("sí", "texto"))
    assert buenos.aprendible and not malos.aprendible and len(ap.rechazados) == 1
    # un solo envío por lote, con tipo conocimiento y solo la etiqueta pública
    assert len(esc.enviado) == 1 and esc.enviado[0][2]["etiquetas"] == ("publica",) and esc.enviado[0][2]["lo_pido"] is True


def test_si_duda_falla_o_no_hay_proveedor_no_se_propone(tmp_path):
    for esc in (Esc(nivel=0, motivo="sin tu sí"), Esc("no sé"), Esc(nivel=0, motivo="no hay cliente")):
        ap = aprendiz(tmp_path, esc, confirmar=False)
        h = hecho()
        ap.filtrar([h], ask=None)
        assert not h.aprendible, esc.motivo
    ap = aprendiz(tmp_path, Esc(), confirmar=False)
    ap.verificador = None
    h = hecho()
    ap.filtrar([h])
    assert not h.aprendible and "sin verificador" in ap.rechazados[0][1]


def test_una_sola_fuente_no_se_propone_ni_se_envia(tmp_path):
    esc = Esc('[{"n":1,"respalda":true,"inversion":false}]')
    ap = aprendiz(tmp_path, esc, confirmar=False)
    h = hecho(fuentes=1)
    ap.filtrar([h])
    assert not h.aprendible and not esc.enviado
    ap = aprendiz(tmp_path, esc, confirmar=False, min_fuentes=1)
    h2 = hecho(fuentes=1)
    ap.filtrar([h2])
    assert h2.aprendible


@pytest.mark.parametrize("texto", ["Me siento muy triste y solo desde que mi madre murió", "mi clave es sk-abcdefghijklmnopqrstuvwxyz123456"])
def test_lo_sensible_nunca_sale(tmp_path, texto):
    esc = Esc('[{"n":1,"respalda":true,"inversion":false}]')
    ap = aprendiz(tmp_path, esc, confirmar=False)
    h = hecho(texto, cita=texto)
    ap.filtrar([h])
    assert not esc.enviado and not h.aprendible


def test_confirmar_si_guarda_aprendido_y_no_rechaza_sin_repetir(tmp_path):
    ap = aprendiz(tmp_path, Esc())
    preguntas = []

    def di(resp):
        def ask(p, d):
            preguntas.append((p, d))
            return resp, "texto"
        return ask

    id_ = ap.guardar_hecho(hecho(), "q", "autonomo", di("sí"))
    assert id_ and ap.almacen.ver(id_)["estado"] == "aprendido"
    assert "sí o no" in preguntas[0][0] and "Cita" in preguntas[0][1]
    mal = hecho("Otra cosa distinta", cita="otra cita")
    assert ap.guardar_hecho(mal, "q", "autonomo", di("no")) is None
    assert ap.guardar_hecho(mal, "q", "autonomo", di("sí")) is None            # ya rechazado: no vuelve
    assert not [g for g in ap.engine.grants if g.accion == "guardar-hecho"]


def test_confirmar_con_siempre_no_crea_permiso_permanente(tmp_path):
    ap = aprendiz(tmp_path, Esc())
    ap.guardar_hecho(hecho(), "q", "autonomo", lambda p, d: ("sí siempre", "texto"))
    assert not [g for g in ap.engine.grants if g.accion == "guardar-hecho"]
    contador = []
    ap.guardar_hecho(hecho("Un hecho nuevo y distinto", cita="c2"), "q", "autonomo", lambda p, d: contador.append(1) or ("no", "texto"))
    assert contador == [1]


def test_sin_nadie_queda_pendiente_nunca_aprendido(tmp_path):
    ap = aprendiz(tmp_path, Esc())
    ap.engine.attended = False
    id_ = ap.guardar_hecho(hecho(), "q", "autonomo", None)
    assert ap.almacen.ver(id_)["estado"] == "pendiente"


def test_sin_confirmacion_es_como_2_0(tmp_path):
    ap = aprendiz(tmp_path, Esc(), confirmar=False)
    id_ = ap.guardar_hecho(hecho(), "q", "autonomo", None)
    assert ap.almacen.ver(id_)["estado"] == "aprendido"


def test_ajustes_y_comando_confirmar(tmp_path):
    assert a2.ajustes({}) == {"confirmar": True, "min_fuentes": 2}
    assert a2.ajustes({"aprendizaje_2x": {"confirmar": False, "min_fuentes": 1}}) == {"confirmar": False, "min_fuentes": 1}
    assert a2.ajustes({"aprendizaje_2x": {"min_fuentes": 0}})["min_fuentes"] == 2
    from core.aprendizaje.comandos import ComandosAprendizaje
    ap = aprendiz(tmp_path, Esc())
    c = ComandosAprendizaje(ap.almacen, ap)
    assert "Sin confirmación" in c.handle("/aprender confirmar off") and ap.confirmar is False
    assert "sí/no" in c.handle("/aprender confirmar on") and ap.confirmar is True


class Fijo(Motor):
    def __init__(self, nombre, dominio, n):
        self.nombre, self.dominio, self.titulo, self.n = nombre, dominio, nombre, n
        self.red, self.costo_usd = False, 0.0

    def disponible(self):
        return True

    def buscar(self, consulta, n=5):
        return [Resultado(f"{self.nombre}{i}", f"https://{self.dominio}/{i}", self.dominio, "", self.nombre) for i in range(self.n)]


def test_las_dos_fuentes_se_consultan_siempre_y_se_intercalan(tmp_path, monkeypatch):
    from core.web import busqueda as bw
    from core.x2 import brave_real

    monkeypatch.setattr(bw, "MotorWikipedia", lambda t: Fijo("wikipedia", "es.wikipedia.org", 5))
    monkeypatch.setattr(bw, "MotorBrave", lambda t, e, c: Fijo("brave", "api.brave.test", 3))
    monkeypatch.setattr(brave_real.TopeBrave, "desde", classmethod(lambda cls, s: None))
    engine = PermissionEngine(folders=[tmp_path], mode="normal")
    buscador = a2.buscador_2x(engine, None, object(), {}, ON)
    buscador._permiso = lambda *a, **k: ""
    r = buscador.buscar("consulta")
    assert [x.motor for x in r.resultados[:4]] == ["wikipedia", "brave", "wikipedia", "brave"]
    assert {x.motor for x in r.resultados} == {"wikipedia", "brave"}


def test_new_learner_usa_el_aprendiz_2x_solo_con_el_flag(tmp_path):
    from core.actions.comandos_2_0 import Comandos2Actions
    from core.aprendizaje.aprender import Aprendiz

    def nuevo(settings):
        yo = SimpleNamespace(settings=settings, extraction_model=lambda: None, personal_data=lambda: [],
                             sesion_permisos=lambda: SimpleNamespace(ask=None))
        return Comandos2Actions.new_learner(yo, PermissionEngine(folders=[tmp_path]))

    assert isinstance(nuevo(dict(ON, aprendizaje={"activo": True})), a2.Aprendiz2x)
    assert type(nuevo({"aprendizaje": {"activo": True}})) is Aprendiz
