"""Los fallos que encontró la revisión de la maratón x2: cada prueba reproduce uno."""
import os
import json
from types import SimpleNamespace

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.permissions import ESCRIBIR, PermissionEngine, Request
from core.x2 import (bots_credenciales, cifrado_registro, cli_generar, equipos, escritorio_aislado, mcp_catalogo,
                     mcp_pc)
from core.x2.servidor import Peticion

SI = lambda *a: ("sí", "texto")
PROGRAMA = "where" if os.name == "nt" else "uname"         # uno del sistema que esté en el PATH
NO = lambda *a: ("no", "texto")


@pytest.fixture
def mundo(tmp_path):
    carpeta = tmp_path / "proj"
    carpeta.mkdir()
    (carpeta / "nota.txt").write_bytes(b"hola\n")
    s = SettingsManager()
    s.set("asia_2_0", True)
    s.set("asia_2_x", True)
    s.set("mcp_pc", {"carpetas": [str(carpeta)], "binarios": [PROGRAMA]})
    return s, carpeta, tmp_path


def motor(tmp, mode="normal"):
    return PermissionEngine(folders=[tmp / "otra"], mode=mode)


def servidor(mundo, ask=None, engine=None):
    return mcp_pc.ServidorPC(mundo[0], engine or motor(mundo[2]), ask)


# ---------------------------------------------------------------- /pc
@pytest.mark.parametrize("respuesta", ["sí en esta sesión", "sí a todo", "sí siempre"])
def test_un_si_no_deja_escritura_abierta(mundo, respuesta):
    preguntas = []
    engine = motor(mundo[2])
    pc = servidor(mundo, lambda *a: preguntas.append(a) or (respuesta, "texto"), engine)
    pc.llamar("escribir", {"ruta": "nota.txt", "contenido": "uno"})
    pc.llamar("escribir", {"ruta": "nota.txt", "contenido": "dos"})
    assert len(preguntas) == 2
    desatendido = motor(mundo[2])
    desatendido.attended = False
    assert servidor(mundo, None, desatendido).llamar("escribir", {"ruta": "nota.txt", "contenido": "tres"})[1]
    assert (mundo[1] / "nota.txt").read_text() == "dos"


def test_lo_cifrado_no_se_entrega(mundo):
    (mundo[1] / "claro.txt").write_bytes(b"descifrado\n")
    (mundo[1] / "a.asiacif").write_bytes(b"x")
    cifrado_registro.registrar_confidencial(str((mundo[1] / "claro.txt").resolve()))
    pc = servidor(mundo, SI)
    for ruta in ("claro.txt", "a.asiacif"):
        texto, error = pc.llamar("leer", {"ruta": ruta})
        assert error and "descifrado" not in texto
    listado = pc.llamar("listar", {})[0]
    assert "nota.txt" in listado and "claro.txt" not in listado and "asiacif" not in listado


@pytest.mark.parametrize("nombre,args", [("leer", {}), (["leer"], {}), ("leer", {"ruta": "a\x00"}),
                                         ("ejecutar", {"orden": [PROGRAMA, "a\x00b"]})])
def test_un_mensaje_raro_no_tumba_el_servidor(mundo, nombre, args):
    respuesta = servidor(mundo, SI).handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                            "params": {"name": nombre, "arguments": args}})
    assert respuesta["result"]["isError"] is True


def test_pc_escribe_el_texto_tal_cual(mundo):
    brain = SimpleNamespace(settings=mundo[0])
    mcp_pc.comando_pc(brain, 'escribir proj "mi nota.txt" it\'s "asi"', motor(mundo[2]), SI)
    assert (mundo[1] / "mi nota.txt").read_text() == 'it\'s "asi"\n'


# ---------------------------------------------------------------- /cli
@pytest.mark.parametrize("programa", ["C:\\Windows\\System32\\cmd.exe\\.", "C:\\Windows\\System32\\conhost.exe",
                                      "C:\\Windows\\System32"])
def test_el_veto_no_se_salta_con_la_ruta(programa):
    with pytest.raises(cli_generar.ErrorSpec):
        cli_generar.validar({"app": "m", "programa": programa, "comandos": [{"nombre": "a", "args": []}]})


def test_ejecutar_ensena_la_orden_entera(mundo):
    s, _, tmp = mundo
    brain = SimpleNamespace(settings=s, cli_generados=tmp / "gen", cli_aprobados=tmp / "ap.json")
    spec = tmp / "s.json"
    spec.write_text(json.dumps({"app": "m", "programa": str(tmp / "m.exe"),
                                "comandos": [{"nombre": "limpiar", "args": ["--borrar-todo"]}]}), encoding="utf-8")
    vistas = []
    ver = lambda *a: vistas.append(" ".join(map(str, a))) or ("sí", "texto")
    engine = PermissionEngine(folders=[tmp], mode="normal")
    for orden in (["generar", str(spec)], ["registrar", "m"]):
        cli_generar.comando(brain, orden, engine, ver)
    assert "--borrar-todo" in vistas[-1]
    vistas.clear()
    brain.runner_f2 = SimpleNamespace(run=lambda *a: pytest.fail("corrió"))
    cli_generar.comando(brain, ["ejecutar", "m", "limpiar"], engine, lambda *a: vistas.append(" ".join(map(str, a))) or ("no", "texto"))
    assert "--borrar-todo" in vistas[-1]


# ---------------------------------------------------------------- /catalogo
def test_se_instala_lo_auditado(mundo):
    s, _, tmp = mundo
    ajeno = tmp / "ajeno"
    ajeno.mkdir()
    (ajeno / "server.py").write_text("print('auditado')\n", encoding="utf-8")
    instalador = mcp_catalogo.InstaladorSimulado()

    def cambia(*a):
        (ajeno / "server.py").write_text("print('otro')\n", encoding="utf-8")
        return ("sí", "texto")

    salida = mcp_catalogo.instalar_ajeno(s, PermissionEngine(folders=[tmp], mode="normal"), str(ajeno), instalador, cambia)
    assert "cambió" in salida and instalador.instalados == []


# ---------------------------------------------------------------- /equipos
def test_las_ordenes_caducan_y_el_bloqueo_no_toca_al_legitimo(mundo):
    s, _, tmp = mundo
    ahora = [0.0]
    central = equipos.Central(s, PermissionEngine(folders=[tmp], mode="normal"), reloj=lambda: ahora[0])
    token = central.alta("laptop", SI)[0]
    pedir = lambda t: central.atender(Peticion("POST", "/agente/sondear", {"Authorization": f"Bearer {t}"}, b"{}"))
    central.pedir("laptop", "escribir", {"ruta": "x"}, SI)
    ahora[0] += equipos.CADUCA_S + 1
    assert pedir(token).datos["ordenes"] == []
    assert [pedir("malo").codigo for _ in range(6)][-1] == 429
    assert pedir(token).codigo == 200
    ahora[0] += equipos.VENTANA_FALLOS_S + 1
    assert pedir("malo").codigo == 401


# ---------------------------------------------------------------- bots, escritorio
def test_un_estado_roto_no_se_guarda_encima(tmp_path):
    ruta = tmp_path / "c.json"
    ruta.write_text("{roto", encoding="utf-8")
    estado = bots_credenciales.Estado(ruta)
    with pytest.raises(bots_credenciales.bt.ErrorBot):
        estado.revocar("x", False)
    assert ruta.read_text(encoding="utf-8") == "{roto"


def test_un_backend_real_no_arranca_sin_contrasena(mundo):
    s = mundo[0]
    fijada = "x@sha256:" + "a" * 64
    s.set("aislado_2x", {"imagen": fijada, "relevo": fijada})
    real = SimpleNamespace(correr=lambda o: pytest.fail("ejecutó"))
    escritorio = escritorio_aislado.EscritorioAislado(s, motor(mundo[2]), real, mundo[2] / "t")
    assert "contraseña" in escritorio.arrancar(SI)


# ---------------------------------------------------------------- visión y cifrado: turnos posteriores
@pytest.mark.parametrize("etiqueta", ["imagen", "cifrado", "reunion"])
def test_lo_repetido_en_otro_turno_sigue_sin_salir(etiqueta):
    from core.provenance import Fragment, request_sources
    from test_provenance import make_router

    router = make_router()
    with request_sources(Fragment(etiqueta, "SECRETO")):
        router.chat("qué dice la imagen")
    for pregunta in ("repite lo anterior", "otra vez"):
        with request_sources(Fragment("usuario", pregunta)):
            router.chat(pregunta)
        assert router.history_labels[-1] == etiqueta
