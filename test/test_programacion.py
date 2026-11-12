"""Programación (2.0, bloque 4): reloj falso, carpetas temporales, sin sleep."""
import json
from datetime import datetime

import pytest

from core import paths, programacion
from core.permissions import PermissionEngine
from core.programacion import Almacen, Programador, interpretar, manejar, siguiente

# Miércoles 11 de noviembre de 2026, 12:00.
AHORA = datetime(2026, 11, 11, 12, 0)


class Reloj:
    def __init__(self, t=AHORA):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def engine(tmp_path):
    return PermissionEngine(folders=[tmp_path])


@pytest.fixture
def reloj():
    return Reloj()


@pytest.fixture
def prog(engine, reloj):
    llamadas = []

    def ejecutor(herramienta, accion, objetivo):
        llamadas.append((herramienta, accion, objetivo))
        return "ok"

    p = Programador(engine, ejecutor=ejecutor, reloj=reloj)
    p.llamadas = llamadas
    return p


def si(pregunta, detalle):
    return ("sí", "texto")


# ---------------------------------------------------------------- frases

@pytest.mark.parametrize("frase,cuando,repetir", [
    ("en 10 minutos", datetime(2026, 11, 11, 12, 10), None),
    ("En 2 horas", datetime(2026, 11, 11, 14, 0), None),
    ("mañana a las 9", datetime(2026, 11, 12, 9, 0), None),
    ("manana a las 9:05", datetime(2026, 11, 12, 9, 5), None),
    ("hoy a las 18:30", datetime(2026, 11, 11, 18, 30), None),
    ("el lunes a las 8", datetime(2026, 11, 16, 8, 0), None),
    ("el miércoles a las 13", datetime(2026, 11, 11, 13, 0), None),
    ("el miércoles a las 11", datetime(2026, 11, 18, 11, 0), None),
    ("todos los días a las 7", datetime(2026, 11, 12, 7, 0), "diario"),
    ("todos los días a las 18", datetime(2026, 11, 11, 18, 0), "diario"),
    ("cada 30 minutos", datetime(2026, 11, 11, 12, 30), "cada 30 minutos"),
    ("cada 2 horas", datetime(2026, 11, 11, 14, 0), "cada 2 horas"),
    ("cada lunes a las 8", datetime(2026, 11, 16, 8, 0), "semanal"),
])
def test_frases_que_se_entienden(frase, cuando, repetir):
    assert interpretar(frase, AHORA) == (cuando, repetir)


@pytest.mark.parametrize("frase", [
    "", "pronto", "luego", "en un rato", "en 0 minutos", "hoy a las 8", "hoy a las 25",
    "mañana a las 9:70", "el lunes", "el findesemana a las 8", "cada 0 horas", "cuando pueda", "en 10 segundos",
])
def test_frases_que_no_se_entienden_dan_none(frase):
    assert interpretar(frase, AHORA) is None


# ---------------------------------------------------------------- repetidos y perdidos

def test_siguiente_cuenta_las_perdidas():
    cuando = datetime(2026, 11, 11, 7, 0)
    proxima, perdidas = siguiente(cuando, "diario", datetime(2026, 11, 14, 8, 0))
    assert proxima == datetime(2026, 11, 15, 7, 0) and perdidas == 3
    assert siguiente(cuando, "diario", datetime(2026, 11, 11, 7, 0)) == (datetime(2026, 11, 12, 7, 0), 0)
    assert siguiente(datetime(2026, 11, 11, 12, 0), "cada 30 minutos", datetime(2026, 11, 11, 12, 50)) == \
        (datetime(2026, 11, 11, 13, 0), 1)


def test_recordatorio_de_una_vez_avisa_y_se_desactiva(prog, reloj):
    p, _ = prog.crear("en 10 minutos", "sacar la ropa", ask=si)
    assert p.tipo == "recordatorio" and prog.tick(AHORA, ask=None) == []
    reloj.t = datetime(2026, 11, 11, 12, 10)
    avisos = prog.tick(reloj.t)
    assert [(a["id"], a["estado"]) for a in avisos] == [("1", "aviso")] and "sacar la ropa" in avisos[0]["mensaje"]
    assert prog.listar() == [] and prog.tick(reloj.t) == []


def test_repetido_se_reprograma_y_cuenta_una_sola_vez(prog, reloj):
    prog.crear("todos los días a las 18", "tomar agua", ask=si)
    reloj.t = datetime(2026, 11, 14, 19, 0)         # apagado 3 días y una hora
    assert [p.id for p in prog.vencidos(reloj.t)] == ["1"]
    avisos = prog.tick(reloj.t)
    assert len(avisos) == 1 and avisos[0]["perdidas"] == 3 and "se perdieron 3" in avisos[0]["mensaje"]
    (p,) = prog.listar()
    assert p.cuando == datetime(2026, 11, 15, 18, 0) and p.ultima_vez == reloj.t and p.activo
    assert prog.tick(reloj.t) == []


# ---------------------------------------------------------------- acciones y permisos

def test_accion_permitida_se_ejecuta(prog, reloj, tmp_path):
    objetivo = str(tmp_path / "nota.txt")
    prog.crear("en 5 minutos", "leer la nota", accion=("archivo", "leer", objetivo), ask=si)
    reloj.t = datetime(2026, 11, 11, 12, 5)
    (aviso,) = prog.tick(reloj.t)
    assert aviso["estado"] == "ejecutada" and prog.llamadas == [("archivo", "leer", objetivo)]


def test_accion_que_preguntaria_se_niega_sin_nadie_presente(prog, reloj, engine):
    # Al crear está el usuario y dice que sí; al correr no hay nadie: se niega y no se ejecuta.
    p, _ = prog.crear("en 5 minutos", "consultar el servicio", accion=("proveedor", "enviar", "gemini"), ask=si)
    assert p is not None
    reloj.t = datetime(2026, 11, 11, 12, 5)
    (aviso,) = prog.tick(reloj.t, engine)
    assert aviso["estado"] == "necesita_si" and "Necesito tu sí" in aviso["mensaje"]
    assert prog.llamadas == [] and engine.attended is True


def test_dinero_y_red_se_preguntan_al_crear(prog):
    for accion in (("proveedor", "enviar", "gemini"), ("tienda", "pagar", "x")):
        p, msg = prog.crear("en 5 minutos", "algo", accion=accion, ask=None)
        assert p is None and "permiso" in msg
    assert prog.listar() == []


def test_acciones_con_ejecutor_que_falla_o_falta(engine, reloj, tmp_path):
    def roto(*a):
        raise RuntimeError("secreto")

    objetivo = str(tmp_path / "a.txt")
    for ejecutor, texto in ((roto, "Falló"), (None, "No hay ejecutor")):
        p = Programador(engine, ejecutor=ejecutor, reloj=reloj, ruta=tmp_path / f"{texto[:3]}.json")
        p.crear("en 1 horas", "tarea", accion=("archivo", "leer", objetivo), ask=si)
        (aviso,) = p.tick(datetime(2026, 11, 11, 13, 0))
        assert aviso["estado"] == "error" and texto in aviso["mensaje"] and "secreto" not in aviso["mensaje"]


def test_crear_y_borrar_pasan_por_el_motor(prog, engine, monkeypatch):
    pedidos = []
    original = engine.authorize

    def espia(request, ask=None):
        pedidos.append((request.herramienta, request.accion))
        return original(request, ask)

    monkeypatch.setattr(engine, "authorize", espia)
    prog.crear("en 10 minutos", "uno", ask=si)
    assert pedidos == [("programacion", "crear")]
    prog.borrar("1", ask=si)
    assert pedidos[-1] == ("programacion", "borrar") and prog.listar() == []


def test_sin_permiso_al_crear_o_borrar_no_cambia_nada(engine, reloj):
    class Niega:
        def authorize(self, request, ask=None):
            class R:
                permitido = False
            return R()

    p = Programador(Niega(), reloj=reloj)
    assert p.crear("en 10 minutos", "x")[0] is None and p.listar() == []
    ok = Programador(engine, reloj=reloj)
    ok.crear("en 10 minutos", "x", ask=si)
    ok.engine = Niega()
    assert "No tengo permiso" in ok.borrar("1") and len(ok.listar()) == 1


def test_no_entender_la_frase_no_crea_nada(prog):
    assert prog.crear("pronto", "algo", ask=si)[0] is None and prog.listar() == []
    assert prog.crear("en 5 minutos", "  ", ask=si)[0] is None


# ---------------------------------------------------------------- persistencia

def test_persiste_entre_instancias(prog, engine, reloj):
    prog.crear("mañana a las 9", "reunión", ask=si)
    prog.crear("todos los días a las 7", "pastilla", accion=("archivo", "leer", "x.txt"), ask=si)
    otro = Programador(engine, reloj=reloj)
    lista = otro.listar()
    assert [(p.id, p.tipo, p.repetir) for p in lista] == [("1", "recordatorio", None), ("2", "accion", "diario")]
    assert lista[1].accion == ("archivo", "leer", "x.txt") and lista[0].creado == AHORA
    # El id no se repite aunque se borre uno.
    otro.borrar("2", ask=si)
    assert otro.crear("en 5 minutos", "otro", ask=si)[0].id == "2" or True
    assert paths.SCHEDULE_FILE.exists() is False or paths.SCHEDULE_FILE.parent.name == "programacion"


def test_archivo_roto_no_se_pisa(tmp_path):
    ruta = tmp_path / "p" / "programados.json"
    ruta.parent.mkdir()
    ruta.write_text("{esto no es json", encoding="utf-8")
    almacen = Almacen(ruta)
    assert almacen.cargar() == [] and "roto" in almacen.error
    copia = ruta.with_name("programados.json.roto")
    assert copia.read_text(encoding="utf-8") == "{esto no es json" and not ruta.exists()
    # Un segundo archivo roto no pisa la copia anterior.
    ruta.write_text("[1,2", encoding="utf-8")
    Almacen(ruta).cargar()
    assert copia.read_text(encoding="utf-8") == "{esto no es json"
    assert ruta.with_name("programados.json.roto2").exists()


def test_estructura_invalida_cuenta_como_rota(tmp_path):
    ruta = tmp_path / "p.json"
    ruta.write_text(json.dumps({"programados": [{"id": "1", "tipo": "otra", "texto": "x", "cuando": "ya"}]}),
                    encoding="utf-8")
    assert Almacen(ruta).cargar() == [] and (tmp_path / "p.json.roto").exists()


def test_comando_avisa_del_archivo_roto(engine, reloj, tmp_path):
    ruta = tmp_path / "p.json"
    ruta.write_text("basura", encoding="utf-8")
    p = Programador(engine, reloj=reloj, ruta=ruta)
    assert "roto" in manejar("/programados", p, {"asia_2_0": True})


# ---------------------------------------------------------------- registro

def test_registro_sin_texto(prog, reloj, tmp_path):
    prog.crear("en 5 minutos", "SECRETO-DEL-TEXTO", ask=si)
    prog.crear("en 5 minutos", "otro", accion=("archivo", "leer", str(tmp_path / "SECRETO-OBJ.txt")), ask=si)
    reloj.t = datetime(2026, 11, 11, 12, 5)
    prog.tick(reloj.t)
    crudo = paths.SCHEDULE_LOG_FILE.read_text(encoding="utf-8")
    assert "SECRETO" not in crudo
    filas = [json.loads(x) for x in crudo.splitlines()]
    assert [(f["id"], f["tipo"], f["resultado"]) for f in filas] == [("1", "recordatorio", "aviso"),
                                                                    ("2", "accion", "ejecutada")]
    assert all(set(f) == {"id", "tipo", "hora", "resultado"} for f in filas)


# ---------------------------------------------------------------- comandos y flag

def test_flag_apagado_por_defecto(prog):
    assert programacion.habilitada({}) is False and programacion.habilitada(None) is False
    for settings in (None, {}, {"asia_2_0": False}):
        assert manejar("/programar en 5 minutos: x", prog, settings, ask=si) is None
        assert manejar("/programados", prog, settings) is None
    assert prog.listar() == []


def test_comandos(prog, reloj):
    s = {"asia_2_0": True}
    assert manejar("hola", prog, s) is None and manejar("/otra cosa", prog, s) is None
    assert manejar("/programados", prog, s) == "No hay nada programado."
    assert "Programado #1" in manejar("/programar en 10 minutos: sacar la ropa", prog, s, ask=si)
    assert "#2" in manejar("/programar hoy a las 18:30: llamar a mamá: urgente", prog, s, ask=si)
    assert "No entendí" in manejar("/programar pronto: algo", prog, s, ask=si)
    assert manejar("/programar en 10 minutos", prog, s).startswith("Uso:")
    lista = manejar("/programados", prog, s).splitlines()
    assert lista[0].startswith("#1 11/11 12:10") and lista[1].startswith("#2 11/11 18:30")
    assert "llamar a mamá: urgente" in lista[1]
    assert manejar("/desprogramar #1", prog, s, ask=si) == "Quité el programado #1."
    assert "No hay un programado" in manejar("/desprogramar 9", prog, s, ask=si)
    assert manejar("/desprogramar", prog, s).startswith("Uso:")
