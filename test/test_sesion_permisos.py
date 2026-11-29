"""B2, paso 1: un motor por sesión y una pregunta pendiente que se contesta en el turno siguiente. Todo en
tmp_path: sin modelos, sin micrófono y sin tocar memory/ ni config/ reales."""
import json
import threading

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.permissions import PermissionEngine, Request, puente
from core.permissions import sesion as modulo
from core.permissions.engine import SI_ESCRITO
from core.permissions.sesion import MAX_S, STALE, SesionPermisos
from core.permissions.undo import UndoJournal, write_file
from core.provenance import ARCHIVO, Fragment, current_fragments, record, request_sources
from core.session import Session
from core.window_session import window_conversation
from test_confidencial import make_brain


def bitacora():
    path = paths.PERMISSIONS_AUDIT_FILE
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def encender(**extra):
    SettingsManager.set_overrides({"asia_2_0": True, **extra})


@pytest.fixture
def work(tmp_path, monkeypatch):
    folder = tmp_path / "proyecto"
    folder.mkdir()
    monkeypatch.setattr(Session, "user_cwd", folder)
    return folder


class Reloj:
    now = 0.0

    def __call__(self):
        return self.now


@pytest.fixture
def sesion(work):
    encender()
    session = SesionPermisos(SettingsManager(), interactiva=True, clock=Reloj())
    yield session
    session._olvidar_corrida()


def accion(sesion, hechos, *objetivos, nivel=None):
    """Un consumidor que pregunta una vez por cada objetivo y anota lo que de verdad hace."""
    objetivos = objetivos or ("a.txt",)

    def fn(ask):
        done = []

        for name in objetivos:
            hechos.append("antes:" + name)
            request = Request("archivo", "escribir", name, nivel=nivel, importe=1.0 if nivel == "dinero" else None)
            result = sesion.motor().authorize(request, ask)

            if result.permitido:
                hechos.append("hecho:" + name)

            done.append(f"{name}={result.permitido}")

        return " ".join(done)

    return fn


def sin_hilos():
    return not [t for t in threading.enumerate() if t.name == "asia-permisos"]


@pytest.mark.parametrize("via", ["texto", "voz"])
def test_el_si_del_turno_siguiente_hace_el_efecto_una_sola_vez(sesion, via):
    hechos = []
    turno = sesion.correr(accion(sesion, hechos), "prueba")

    assert turno.pendiente and "a.txt" in turno.texto and "s/N" in turno.texto
    assert hechos == ["antes:a.txt"]

    final = sesion.contestar(turno.pendiente, "sí", via)

    assert final.texto == "a.txt=True" and final.pendiente is None
    assert hechos == ["antes:a.txt", "hecho:a.txt"] and sin_hilos()
    assert bitacora()[-1]["decision"] == "preguntar→si" and bitacora()[-1]["decidio"] == f"usuario:{via}"


def test_un_no_no_hace_nada(sesion):
    hechos = []
    turno = sesion.correr(accion(sesion, hechos), "prueba")

    assert sesion.contestar(turno.pendiente, "no", "texto").texto == "a.txt=False"
    assert hechos == ["antes:a.txt"] and sin_hilos()


@pytest.mark.parametrize("texto,via", [("qué hora es", "texto"), ("¿sí?", "texto"), ("sí", "reunion"), ("sí", None)])
def test_lo_que_no_es_una_respuesta_del_usuario_cuenta_como_no(sesion, texto, via):
    hechos = []
    turno = sesion.correr(accion(sesion, hechos), "prueba")

    assert sesion.contestar(turno.pendiente, texto, via) is None
    assert hechos == ["antes:a.txt"] and sin_hilos()
    assert bitacora()[-1]["decision"] == "preguntar→no" and bitacora()[-1]["decidio"] == "sin-respuesta"


def test_cada_pregunta_necesita_su_si(sesion):
    hechos = []
    primera = sesion.correr(accion(sesion, hechos, "a.txt", "b.txt"), "prueba")
    segunda = sesion.contestar(primera.pendiente, "sí", "texto")

    assert segunda.pendiente and "b.txt" in segunda.texto and "hecho:b.txt" not in hechos
    assert sesion.contestar(segunda.pendiente, "no", "texto").texto == "a.txt=True b.txt=False"
    assert hechos == ["antes:a.txt", "hecho:a.txt", "antes:b.txt"]


def otra_pregunta(sesion):
    sesion.motor().check(Request("archivo", "escribir", "otra.txt"))


def modo_local(sesion):
    encender(confidential_mode="local")


def regla_nueva(sesion):
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text(json.dumps({"reglas": [
        {"id": "no", "efecto": "prohibido", "herramienta": "archivo", "objetivo": "a.txt"}]}), encoding="utf-8")


def tarde(sesion):
    sesion.clock.now = MAX_S + 1


def huella_distinta(sesion):
    sesion.corrida.detalle = "otro contenido"


def reglas_rotas(sesion):
    paths.PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    paths.PERMISSIONS_FILE.write_text("{roto", encoding="utf-8")


@pytest.mark.parametrize("cambio,respuesta", [
    (otra_pregunta, STALE), (modo_local, STALE), (tarde, STALE), (huella_distinta, STALE),
    (regla_nueva, "No lo hago:"), (reglas_rotas, "No lo hago:"),
])
def test_un_si_a_una_pregunta_vieja_no_hace_nada(sesion, cambio, respuesta):
    hechos = []
    turno = sesion.correr(accion(sesion, hechos), "prueba")
    cambio(sesion)

    final = sesion.contestar(turno.pendiente, "sí", "texto")

    assert final.texto.startswith(respuesta) and final.pendiente is None
    assert hechos == ["antes:a.txt"] and sin_hilos()


def test_cambiar_de_carpeta_olvida_la_pregunta(sesion, tmp_path, monkeypatch):
    hechos = []
    turno = sesion.correr(accion(sesion, hechos), "prueba")
    anterior = turno.pendiente.engine
    monkeypatch.setattr(Session, "user_cwd", tmp_path)

    assert sesion.contestar(turno.pendiente, "sí", "texto").texto == STALE
    assert sesion.motor() is not anterior and hechos == ["antes:a.txt"] and sin_hilos()


def test_otra_corrida_olvida_la_anterior(sesion):
    hechos = []
    vieja = sesion.correr(accion(sesion, hechos, "a.txt"), "uno")
    nueva = sesion.correr(accion(sesion, hechos, "b.txt"), "dos")

    assert sesion.contestar(vieja.pendiente, "sí", "texto").texto == STALE
    assert sesion.contestar(nueva.pendiente, "sí", "texto").texto == "b.txt=True"
    assert hechos == ["antes:a.txt", "antes:b.txt", "hecho:b.txt"]


def test_pagar_por_voz_pide_el_si_escrito(sesion):
    hechos = []
    turno = sesion.correr(accion(sesion, hechos, nivel="dinero"), "pago")
    pide = sesion.contestar(turno.pendiente, "sí", "voz")

    assert pide.pendiente and pide.texto.startswith(SI_ESCRITO) and "hecho:a.txt" not in hechos
    assert sesion.contestar(pide.pendiente, "sí", "texto").texto == "a.txt=True"


def test_dos_si_por_voz_no_pagan(sesion):
    hechos = []
    turno = sesion.correr(accion(sesion, hechos, nivel="dinero"), "pago")
    pide = sesion.contestar(turno.pendiente, "sí", "voz")

    assert sesion.contestar(pide.pendiente, "sí", "voz").texto == "a.txt=False" and "hecho:a.txt" not in hechos


def test_sin_modo_interactivo_se_niega_como_antes(work):
    encender()
    session, hechos = SesionPermisos(SettingsManager(), interactiva=False), []

    turno = session.correr(accion(session, hechos), "prueba")

    assert turno.pendiente is None and turno.texto == "a.txt=False" and hechos == ["antes:a.txt"] and sin_hilos()


@pytest.mark.parametrize("despues", [False, True], ids=["antes-de-preguntar", "despues-del-si"])
def test_un_error_no_deja_nada_pendiente(sesion, despues):
    def fn(ask):
        if despues:
            sesion.motor().authorize(Request("archivo", "escribir", "a.txt"), ask)
        raise RuntimeError("roto")

    turno = sesion.correr(fn, "prueba")

    if despues:
        turno = sesion.contestar(turno.pendiente, "sí", "texto")

    assert turno.texto == puente.ERROR.format(error="RuntimeError") and turno.pendiente is None
    assert sesion.motor().pending is None and sin_hilos()


def test_ask_fuera_de_una_corrida_o_sin_motor_no_contesta(sesion):
    assert sesion.ask("¿Hago algo?", "") is None
    turno = sesion.correr(lambda ask: str(ask("¿Pregunto sin motor?", "")), "prueba")

    assert turno.texto == "None" and turno.pendiente is None


def test_ctrl_c_mientras_trabaja_no_deja_pregunta(sesion, monkeypatch):
    def interrumpe(self, timeout=None):
        raise KeyboardInterrupt

    hechos = []
    turno = sesion.correr(accion(sesion, hechos), "prueba")
    corrida = turno.pendiente.corrida
    monkeypatch.setattr(corrida._salida, "wait", interrumpe.__get__(corrida._salida))

    with pytest.raises(KeyboardInterrupt):
        corrida._esperar()

    assert corrida.cancelada and hechos == ["antes:a.txt"]


def test_lo_que_lee_el_consumidor_entra_en_la_procedencia_del_turno(sesion):
    def fn(ask):
        record(Fragment(ARCHIVO, "leído"))
        return "listo"

    with request_sources():
        assert sesion.correr(fn, "prueba").texto == "listo"
        assert [f.label for f in current_fragments()] == [ARCHIVO]


# ------------------------------------------------------------ con Brain

@pytest.fixture
def brain(work):
    encender()
    brain = make_brain()
    brain.permisos_interactivos = True
    yield brain
    brain.olvidar_permiso()


def escribir(contenido="nuevo\n"):
    """Una escritura con copia para deshacer, ya permitida."""
    target = Session.get_user_cwd() / "nota.txt"
    target.write_text("antes\n", encoding="utf-8")
    engine = PermissionEngine(folders=[Session.get_user_cwd()], session=puente.SESION)
    write_file(engine, puente.diario(), target, contenido, ask=lambda *a: ("sí", "texto"))
    assert target.read_text(encoding="utf-8") == contenido
    return target


def test_deshaz_eso_pregunta_y_el_si_restaura(brain):
    target = escribir()

    pregunta = brain.process("deshaz eso")

    assert "nota.txt" in pregunta and "s/N" in pregunta and brain.pending_permiso and brain.last_action is None
    assert target.read_text(encoding="utf-8") == "nuevo\n"
    assert brain.process("sí") == "Deshecho: nota.txt."
    assert target.read_text(encoding="utf-8") == "antes\n" and brain.pending_permiso is None


def test_deshaz_eso_con_un_no_no_toca_nada(brain):
    target = escribir()
    brain.process("deshaz eso")

    brain.process("no")

    assert target.read_text(encoding="utf-8") == "nuevo\n" and brain.pending_permiso is None and sin_hilos()


def test_si_el_archivo_cambia_mientras_se_espera_no_se_revierte(brain):
    target = escribir()
    brain.process("deshaz eso")
    target.write_text("otra cosa\n", encoding="utf-8")

    assert "cambió mientras esperaba" in brain.process("sí")
    assert target.read_text(encoding="utf-8") == "otra cosa\n"


def test_otro_mensaje_olvida_la_pregunta_y_un_si_posterior_no_la_contesta(brain):
    target = escribir()
    brain.process("deshaz eso")

    assert brain.process("qué hora es").startswith(("Son", "Es"))
    brain.process("sí")

    assert target.read_text(encoding="utf-8") == "nuevo\n" and brain.pending_permiso is None and sin_hilos()


def test_cada_conversacion_tiene_su_pregunta(brain):
    target = escribir()
    brain.process("deshaz eso")
    ventana = {}

    with window_conversation(brain, ventana):
        assert brain.pending_permiso is None
        brain.process("sí")

    assert target.read_text(encoding="utf-8") == "nuevo\n" and brain.pending_permiso is not None


def test_lo_oido_en_la_reunion_no_contesta(brain):
    target = escribir()
    brain.process("deshaz eso")
    puente.entrada(puente.REUNION)

    brain.process("sí")

    assert target.read_text(encoding="utf-8") == "nuevo\n" and sin_hilos()


def test_sin_modo_interactivo_deshaz_eso_se_niega(work):
    encender()
    target = escribir()
    brain = make_brain()

    assert brain.process("deshaz eso") == "Sin respuesta: no lo hago."
    assert target.read_text(encoding="utf-8") == "nuevo\n"


def test_sin_el_flag_no_hay_sesion(work):
    brain = make_brain()

    brain.process("qué hora es")

    assert getattr(brain, "permisos", None) is None


def test_un_archivo_creado_mientras_se_pregunta_no_se_sobrescribe(sesion, work):
    journal = UndoJournal(session=puente.SESION)
    (work / ".github").mkdir()                       # crear ahí pregunta (se ejecuta solo)
    target = work / ".github" / "x.yml"
    turno = sesion.correr(lambda ask: write_file(sesion.motor(), journal, target, "mío", ask=ask).mensaje, "escribir")
    target.write_text("de otro", encoding="utf-8")

    assert "cambió mientras esperaba" in sesion.contestar(turno.pendiente, "sí", "texto").texto
    assert target.read_text(encoding="utf-8") == "de otro"


# ------------------------------------------------------------ el launcher

def test_una_linea_que_no_llega_a_brain_olvida_la_pregunta(brain):
    import launcher

    target = escribir()
    brain.process("deshaz eso")

    with launcher.one_message(brain):
        pass

    assert brain.pending_permiso is None and sin_hilos()
    assert bitacora()[-1]["decision"] == "preguntar→no"
    assert target.read_text(encoding="utf-8") == "nuevo\n"
    assert modulo.MAX_S == 600
