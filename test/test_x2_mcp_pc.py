"""P: el servidor MCP de archivos y terminal: lectura libre en tus carpetas, escribir y ejecutar solo con «sí»."""
import io
import json
import os

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.permissions import PermissionEngine
from core.permissions.engine import escritura_protegida
from core.x2 import mcp_pc

PROGRAMA = "where" if os.name == "nt" else "uname"         # uno del sistema que esté en el PATH
SI = lambda *a: ("sí", "texto")
NO = lambda *a: ("no", "texto")


@pytest.fixture
def mundo(tmp_path):
    carpeta = tmp_path / "proyecto"
    carpeta.mkdir()
    (carpeta / "nota.txt").write_bytes(b"hola\n")
    (carpeta / ".env").write_text("X=1", encoding="utf-8")
    (tmp_path / "fuera.txt").write_text("fuera", encoding="utf-8")
    s = SettingsManager()
    s.set("asia_2_0", True)
    s.set("asia_2_x", True)
    s.set("mcp_pc", {"carpetas": [str(carpeta)], "binarios": [PROGRAMA, "git", "python"]})
    return s, carpeta, tmp_path


def servidor(mundo, ask=None, mode="normal", runner=None):
    s, carpeta, tmp = mundo
    return mcp_pc.ServidorPC(s, PermissionEngine(folders=[tmp / "otra"], mode=mode), ask, runner=runner)


def bitacora():
    return [json.loads(x) for x in paths.MCP_PC_LOG_FILE.read_text(encoding="utf-8").splitlines()]


def test_leer_es_libre_sin_preguntar(mundo):
    p = servidor(mundo)                       # sin nadie que conteste
    assert p.llamar("leer", {"ruta": "nota.txt"}) == ("hola\n", False)
    texto, error = p.llamar("listar", {})
    assert "nota.txt" in texto and ".env" not in texto and not error
    assert [x["herramienta"] for x in bitacora()] == ["leer", "listar"]


@pytest.mark.parametrize("ruta", [".env", "../fuera.txt", "C:\\Windows\\win.ini", "\\\\srv\\x", "no_existe"])
def test_lo_que_no_se_lee(mundo, ruta):
    assert servidor(mundo, SI).llamar("leer", {"ruta": ruta})[1] is True


def test_carpeta_no_elegida_y_disco_entero(mundo):
    assert servidor(mundo, SI).llamar("leer", {"carpeta": "otra", "ruta": "x"})[1]
    mundo[0].set("mcp_pc", {"carpetas": [mundo[1].anchor, "relativa"]})
    assert mcp_pc.carpetas(mundo[0]) == {}


def test_escribir_pide_si(mundo):
    args = {"ruta": "nota.txt", "contenido": "adios\n"}
    assert servidor(mundo).llamar("escribir", args)[1]
    assert servidor(mundo, NO).llamar("escribir", args)[1]
    assert (mundo[1] / "nota.txt").read_text(encoding="utf-8") == "hola\n"
    preguntas = []
    ok = servidor(mundo, lambda q, d: preguntas.append((q, d)) or ("sí", "texto")).llamar("escribir", args)
    assert not ok[1] and (mundo[1] / "nota.txt").read_bytes() == b"adios\n"
    assert "-hola" in preguntas[0][1] and "+adios" in preguntas[0][1]
    respaldos = list((paths.MCP_PC_LOG_FILE.parent / "respaldos").iterdir())
    assert [r.read_text(encoding="utf-8") for r in respaldos] == ["hola\n"]
    assert [x["decision"] for x in bitacora()] == ["negado", "negado", "permitido"]


def test_un_archivo_nuevo_tambien_pregunta(mundo):
    assert servidor(mundo).llamar("escribir", {"ruta": "nuevo.txt", "contenido": "x"})[1]
    assert not (mundo[1] / "nuevo.txt").exists()


def test_si_cambia_mientras_pregunta_no_escribe(mundo):
    def cambia(*a):
        (mundo[1] / "nota.txt").write_text("otro", encoding="utf-8")
        return "sí", "texto"

    assert servidor(mundo, cambia).llamar("escribir", {"ruta": "nota.txt", "contenido": "y"})[1]
    assert (mundo[1] / "nota.txt").read_text(encoding="utf-8") == "otro"


def test_ejecutar_pide_si_cada_vez(mundo):
    corridas, preguntas = [], []

    def runner(argv, carpeta, segundos):
        corridas.append((argv, carpeta, segundos))
        return "(código 0)\nAPI_KEY=sk-abcdefghijklmnopqrstuvwxyz123456"

    assert servidor(mundo, None, runner=runner).llamar("ejecutar", {"orden": [PROGRAMA, PROGRAMA]})[1]
    p = servidor(mundo, lambda q, d: preguntas.append(q) or ("sí", "texto"), runner=runner)
    for _ in range(2):
        texto, error = p.llamar("ejecutar", {"orden": [PROGRAMA, PROGRAMA]})
        assert not error and "sk-abc" not in texto
    assert len(preguntas) == 2 and len(corridas) == 2 and corridas[0][1] == mundo[1]


@pytest.mark.parametrize("orden", [["git", "push"], ["python", "-c", "1"], ["cmd", "/c", "dir"], ["C:\\x\\where.exe", "a"],
                                   [PROGRAMA, "a & b"], [PROGRAMA, "../.."], ["notepad"], "where where", []])
def test_ordenes_vetadas(mundo, orden):
    corridas = []
    p = servidor(mundo, SI, runner=lambda *a: corridas.append(a) or "")
    assert p.llamar("ejecutar", {"orden": orden})[1] and not corridas


def test_modo_local_y_flag_apagado(mundo):
    assert servidor(mundo, SI, mode="local").llamar("leer", {"ruta": "nota.txt"}) == (mcp_pc.APAGADO_LOCAL, True)
    mundo[0].set("asia_2_x", False)
    assert servidor(mundo, SI).llamar("leer", {"ruta": "nota.txt"})[1]


def test_protocolo(mundo):
    entrada = io.StringIO('basura\n{"jsonrpc":"2.0","id":1,"method":"initialize"}\n{"method":"notifications/initialized"}\n'
                          '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'
                          '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"leer","arguments":{"ruta":"nota.txt"}}}\n')
    salida = io.StringIO()
    mcp_pc.servir(servidor(mundo), entrada, salida)
    r = [json.loads(x) for x in salida.getvalue().splitlines()]
    assert [x["id"] for x in r] == [1, 2, 3]
    assert {h["name"] for h in r[1]["result"]["tools"]} == {"carpetas", "listar", "leer", "escribir", "ejecutar"}
    assert r[2]["result"]["content"][0]["text"] == "hola\n"


def test_la_bitacora_esta_protegida():
    assert escritura_protegida(paths.PROJECT_ROOT / "data" / "mcp_pc" / "bitacora.jsonl")
