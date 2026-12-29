"""Modo código, pruebas 2.1: repetir la pregunta, resultados de pruebas al día, deshacer un archivo creado, la copia no pierde lo
aprobado y lo protegido se rechaza antes de llamar a Claude. Claude y el modelo local son falsos."""
from types import SimpleNamespace

import pytest

from core.comandos2 import Comandos2
from core.permissions import PermissionEngine
from core.permissions.sesion import MAX_REPETIR, SesionPermisos
from core.x2 import modo_codigo as mc
from test_x2_modo_codigo import ON, ClaudeFalso, Preguntas, abrir, arreglo, banco, casa, estado, g, modo, repo  # noqa: F401
from x2_claude_falso import ClaudeFalso as _Falso  # noqa: F401


# ------------------------------------------------------------ una respuesta que no es sí ni no

def pendiente(tmp_path, herramienta="codigo"):
    """Una SesionPermisos real con una pregunta como la de «¿Abro el modo código…?» esperando respuesta."""
    from core.permissions import EJECUTAR, Request

    sesion = SesionPermisos({"asia_2_0": True}, interactiva=True)
    engine = PermissionEngine(folders=[tmp_path], audit_path=tmp_path / "audit.jsonl")
    sesion.motor = lambda: engine
    hecho = []

    def fn(ask):
        r = engine.authorize(Request("codigo" if herramienta == "codigo" else "archivo", "ejecutar" if herramienta == "codigo" else "borrar",
                                     "iniciar:juguete" if herramienta == "codigo" else str(tmp_path / "a"), nivel=EJECUTAR,
                                     origen="asia", pregunta="¿Abro el modo código?"), ask)
        hecho.append(r.permitido)
        return "abierto" if r.permitido else "No: no abrí nada."

    turno = sesion.correr(fn, "codigo")
    assert turno.pendiente
    return sesion, turno, hecho


def test_lo_que_no_es_si_ni_no_vuelve_a_preguntar_y_el_si_posterior_vale(tmp_path):
    sesion, turno, hecho = pendiente(tmp_path)
    otra = sesion.contestar(turno.pendiente, "refactoriza el archivo", "texto")
    assert otra.pendiente and "no hice nada" in otra.texto and "sí o no" in otra.texto and hecho == []
    assert sesion.contestar(otra.pendiente, "sí", "texto").texto == "abierto" and hecho == [True]


def test_tras_el_tope_no_se_hace_nada_y_lo_dice(tmp_path):
    sesion, turno, hecho = pendiente(tmp_path)

    for _ in range(MAX_REPETIR):
        turno = sesion.contestar(turno.pendiente, "mmm", "texto")
        assert turno.pendiente

    final = sesion.contestar(turno.pendiente, "mmm", "texto")
    assert final.pendiente is None and "no hice nada" in final.texto and hecho == []


def test_un_comando_y_las_preguntas_de_otras_herramientas_siguen_como_antes(tmp_path):
    sesion, turno, hecho = pendiente(tmp_path)
    assert sesion.contestar(turno.pendiente, "/codigo estado", "texto") is None and hecho == []
    sesion, turno, hecho = pendiente(tmp_path, herramienta="archivo")
    assert sesion.contestar(turno.pendiente, "cuéntame un chiste", "texto") is None


# ------------------------------------------------------------ el resultado de las pruebas es el actual o no se pasa

def pedidos_con_pruebas(banco, respuestas):
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco, pruebas=lambda w: "1 failed, 4 passed")
    m.ask = Preguntas(respuestas)
    m.pedido("refactoriza app/util.py")
    return m


def test_las_pruebas_de_un_cambio_descartado_no_se_pasan(banco):
    m = pedidos_con_pruebas(banco, ["sí", "sí", "no"])                     # envío, pruebas, diff: no
    m.pedido("refactoriza app/otro.py")
    assert "failed" not in banco.falso.llamadas[1][0][-1]


def test_si_tu_proyecto_cambio_despues_de_probar_no_se_pasan(banco):
    m = pedidos_con_pruebas(banco, [])
    assert m._pruebas_vigentes(estado(banco))
    (banco.repo / "app" / "util.py").write_text("def suma(a, b):\n    return b + a\n", encoding="utf-8")
    assert "ya no es la actual" in m.estado()
    m.pedido("refactoriza app/otro.py")
    assert "failed" not in banco.falso.llamadas[1][0][-1]


# ------------------------------------------------------------ /deshacer de un archivo creado

def test_deshacer_un_archivo_creado_pregunta_y_lo_borra_solo_si_no_cambio(banco, monkeypatch, tmp_path):
    from core import paths

    monkeypatch.setattr(paths, "CODE_STATE_DIR", banco.tmp / "estado")
    banco.falso = ClaudeFalso(arreglo)
    abrir(banco).pedido("refactoriza app/util.py")
    nuevo = banco.repo / "app" / "nuevo.py"
    motor = PermissionEngine(folders=[tmp_path / "otra"], audit_path=tmp_path / "audit.jsonl")

    def deshacer(ask):
        return Comandos2(motor, journal=banco.diario, settings={"asia_2_0": True, **ON}, ask=ask).handle("/deshacer 2")

    nuevo.write_text("Y = 3\n", encoding="utf-8")
    assert "cambió después" in deshacer(Preguntas()) and nuevo.exists()
    nuevo.write_bytes(b"Y = 2\n")
    no = Preguntas(["no"])
    deshacer(no)
    assert nuevo.exists()
    pregunta = next(p for p, _ in no.vistas if "nuevo.py" in p)
    assert "Deshago la creación" in pregunta and "no se puede" not in pregunta
    assert "Deshecho: nuevo.py" in deshacer(Preguntas()) and not nuevo.exists()


# ------------------------------------------------------------ la copia de trabajo no pierde lo aprobado

def test_un_archivo_aplicado_que_git_ignora_sigue_en_la_copia(banco):
    (banco.repo / ".gitignore").write_text("*.cfg\n", encoding="utf-8")
    g(banco.repo, "commit", "-aqm", "ignora cfg")
    vistos = []

    def guion(cwd, tarea):
        if "primero" in tarea:
            (cwd / "app" / "nuevo.cfg").write_text("a=1\n", encoding="utf-8")
            g(cwd, "add", "-f", "app/nuevo.cfg")
        else:
            vistos.append((cwd / "app" / "nuevo.cfg").is_file())

    banco.falso = ClaudeFalso(guion)
    m = abrir(banco)
    m.pedido("primero", forzar="claude")
    assert (banco.repo / "app" / "nuevo.cfg").is_file()
    m.pedido("segundo", forzar="claude")
    assert vistos == [True]


def test_dos_pedidos_seguidos_el_segundo_conserva_el_arreglo_anterior(banco):
    vistos = []

    def guion(cwd, tarea):
        util = cwd / "app" / "util.py"

        if "primero" in tarea:
            util.write_text(util.read_text(encoding="utf-8").replace("a + b", "int(a) + b"), encoding="utf-8")
        else:
            vistos.append(util.read_text(encoding="utf-8"))
            util.write_text(vistos[-1] + "\n\ndef resta(a, b):\n    return a - b\n", encoding="utf-8")

    banco.falso = ClaudeFalso(guion)
    m = abrir(banco)
    m.pedido("primero", forzar="claude")
    m.pedido("segundo", forzar="claude")
    final = (banco.repo / "app" / "util.py").read_text(encoding="utf-8")
    assert "int(a)" in vistos[0] and "int(a)" in final and "def resta" in final


def test_con_finales_de_linea_crlf_el_cambio_se_aplica_y_los_conserva(banco):
    g(banco.repo, "config", "core.autocrlf", "true")
    util = banco.repo / "app" / "util.py"
    util.write_bytes(b"def suma(a, b):\r\n    return a + b\r\n")
    g(banco.repo, "add", "-A")
    g(banco.repo, "commit", "-q", "--allow-empty", "-m", "crlf")
    assert g(banco.repo, "status", "--porcelain") == ""
    banco.falso = ClaudeFalso(arreglo)
    r = abrir(banco).pedido("refactoriza app/util.py")
    assert "Apliqué" in r, r
    assert b"int(a)" in util.read_bytes() and b"\r\n" in util.read_bytes()


def test_el_local_no_reescribe_un_archivo_que_no_vio(banco):
    pedidos = []

    def local(mensajes):
        pedidos.append(mensajes[-1]["content"])
        base = "def suma(a, b):\n    return a + b\n"

        if '<archivo ruta="app/util.py">' in pedidos[-1]:                   # ahora sí lo ve: conserva lo que había
            return f"=== ARCHIVO: app/util.py ===\n{base}# nota\n=== FIN ==="

        return "=== ARCHIVO: app/util.py ===\ndef resta(a, b):\n    return a - b\n=== FIN ==="

    banco.local = local
    abrir(banco).pedido("agrega una nota a la suma")
    final = (banco.repo / "app" / "util.py").read_text(encoding="utf-8")
    assert len(pedidos) == 2 and "def suma" in final and "resta" not in final


# ------------------------------------------------------------ lo protegido, antes de gastar

@pytest.mark.parametrize("pedido", ["refactoriza .env para que use otra clave", "cambia config/settings.json",
                                    "implementa la opción en memory/memory.json", "arregla el bug de claves/server.pem."])
def test_un_pedido_sobre_algo_protegido_no_llama_a_claude_ni_al_local(banco, pedido):
    banco.local = lambda m: pytest.fail("no debía llamar al local")
    m = abrir(banco)
    antes = len(banco.ask.vistas)

    for forzar in (None, "claude"):
        assert "protegido" in m.pedido(pedido, forzar=forzar)

    assert not banco.falso.llamadas and len(banco.ask.vistas) == antes


@pytest.mark.parametrize("texto", ["refactoriza app/util.py sin tocar .env", "arregla el bug y no modifiques .env ni config/settings.json",
                                   "explica app/util.py", "sube la versión a 3.11"])
def test_nombrarlo_para_dejarlo_fuera_no_se_rechaza(repo, texto):
    assert mc.protegido_nombrado(texto, repo) == ""


# ------------------------------------------------------------ la charla no presenta diffs como hechos

@pytest.mark.parametrize("respuesta, avisa", [("Así:\n```diff\n-a\n+b\n```", True), ("--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-a\n+b", True),
                                              ("Un diff es una lista de cambios.", False)])
def test_un_diff_de_la_charla_lleva_el_aviso(respuesta, avisa):
    from providers.provider_router import DIFF_SIN_APLICAR, PARECE_DIFF

    assert bool(PARECE_DIFF.search(respuesta)) is avisa and "no toqué" in DIFF_SIN_APLICAR


def test_el_router_anade_el_aviso_al_diff_de_la_charla(monkeypatch):
    from providers.provider_router import DIFF_SIN_APLICAR, ProviderRouter

    router = ProviderRouter()
    monkeypatch.setattr(router, "_complete", lambda request, on_chunk=None, **_: "```diff\n-a\n+b\n```")
    chunks = []
    respuesta = router.chat("cambia el saludo", on_chunk=chunks.append)
    assert respuesta.endswith(DIFF_SIN_APLICAR) and chunks[-1] == DIFF_SIN_APLICAR
    assert DIFF_SIN_APLICAR not in router.chat("¿qué hace este diff?\n--- a/x\n+++ b/x\n@@ -1 +1 @@")
