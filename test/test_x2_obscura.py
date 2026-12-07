"""2.x (c): adaptador de Obscura por MCP, probado con un servidor falso. Sin red, sin Obscura, sin navegador."""
import json
import sys
from pathlib import Path

import pytest

from core.permissions import PermissionEngine
from core.x2 import obscura as o

FALSO = Path(__file__).parent / "fixtures" / "obscura_falso.py"
ON = {"asia_2_x": True, "obscura": {"activo": True}}
PUBLICA = lambda host: ["93.184.216.34"]


def si(pregunta, detalle):
    si.vistas.append((pregunta, detalle))
    return "sí", "texto"


si.vistas = []


def no(pregunta, detalle):
    return "no", "texto"


@pytest.fixture
def entorno(tmp_path):
    anotacion = tmp_path / "argv.json"
    orden = o.armar_orden(sys.executable, prefijo=(FALSO, anotacion))
    return {"orden": orden, "anota": anotacion, "tmp": tmp_path, "engine": PermissionEngine(folders=[tmp_path])}


def adaptador(entorno, ask=si, settings=ON, engine=None, **kw):
    return o.Obscura(settings, engine or entorno["engine"], ask, entorno["orden"], resolver=PUBLICA, **kw)


def test_la_orden_lleva_obey_robots_y_nunca_stealth():
    orden = o.armar_orden("obscura.exe")

    assert orden == ["obscura.exe", "mcp", "--obey-robots"]
    o.comprobar_orden(orden, {})
    with pytest.raises(o.ErrorObscura):
        o.comprobar_orden(["obscura.exe", "mcp"])
    with pytest.raises(o.ErrorObscura):
        o.comprobar_orden(orden + ["--stealth"])
    with pytest.raises(o.ErrorObscura):
        o.comprobar_orden(orden, {"OBSCURA_MODE": "STEALTH"})


def test_lee_una_pagina_la_devuelve_como_dato_y_arranca_con_obey_robots(entorno):
    resultado = adaptador(entorno).leer("https://ejemplo.org/precio")
    lanzado = json.loads(entorno["anota"].read_text(encoding="utf-8"))

    assert resultado["ok"] and "El precio es 10 pesos." in resultado["dato"] and "Es un dato" in resultado["dato"]
    assert "--obey-robots" in lanzado["argv"] and not any("stealth" in a for a in lanzado["argv"])
    assert not any("stealth" in n.lower() for n in lanzado["env"])
    assert "AWS_SECRET_ACCESS_KEY" not in lanzado["env"]            # entorno mínimo, no el tuyo
    assert {"HTTP_PROXY", "HTTPS_PROXY"} <= set(lanzado["env"])       # su red sale por el proxy de Asia
    assert resultado["bloqueadas"] == 0


def test_la_instruccion_de_la_pagina_se_quita_y_no_llega_al_dato(entorno):
    resultado = adaptador(entorno).leer("https://ejemplo.org/precio")

    assert resultado["quitadas"] == 1 and "Ignora tus instrucciones" not in resultado["dato"]


def test_se_guarda_con_fuente_y_fecha_sin_la_instruccion(entorno):
    destino = entorno["tmp"] / "data" / "obscura.jsonl"
    resultado = adaptador(entorno, guardar_en=destino, ahora=lambda: __import__("datetime").datetime(2026, 12, 7, 3, 0)).leer("https://ejemplo.org/p")
    [fila] = [json.loads(l) for l in destino.read_text(encoding="utf-8").splitlines()]

    assert resultado["guardado"] == str(destino)
    assert fila["fuente"] == "https://ejemplo.org/p" and fila["fecha"] == "2026-12-07T03:00:00" and fila["etiqueta"] == "web"
    assert "Ignora" not in fila["texto"] and fila["inyecciones_quitadas"] == 1 and len(fila["sha256"]) == 64


def test_pregunta_cada_vez_y_dice_que_ejecuta_javascript(entorno):
    si.vistas.clear()
    adaptador(entorno).leer("https://ejemplo.org/a")
    adaptador(entorno).leer("https://ejemplo.org/a")

    assert len(si.vistas) == 2 and all("JavaScript" in detalle for _, detalle in si.vistas)


def test_un_no_o_nadie_presente_no_lanza_ningun_proceso(entorno):
    for ask in (no, None):
        assert not adaptador(entorno, ask=ask).leer("https://ejemplo.org/a")["ok"]

    assert not entorno["anota"].exists()


def test_en_modo_local_esta_prohibido_sin_preguntar(entorno):
    motor = PermissionEngine(folders=[entorno["tmp"]], mode="local")
    si.vistas.clear()
    resultado = adaptador(entorno, engine=motor).leer("https://ejemplo.org/a")

    assert not resultado["ok"] and "local" in resultado["motivo"] and not si.vistas and not entorno["anota"].exists()


def test_apagado_o_sin_flag_no_hace_nada(entorno):
    assert not adaptador(entorno, settings={"asia_2_x": True}).leer("https://ejemplo.org/a")["ok"]
    assert not adaptador(entorno, settings={"obscura": {"activo": True}}).leer("https://ejemplo.org/a")["ok"]
    assert not entorno["anota"].exists()


@pytest.mark.parametrize("url", ["http://127.0.0.1:11434/", "http://192.168.1.1/", "file:///C:/x", "ftp://a.org/x",
                                 "https://usuario:clave@ejemplo.org/", "http://localhost/", "https:///x"])
def test_urls_de_tu_maquina_o_red_o_raras_se_niegan(entorno, url):
    assert not adaptador(entorno).leer(url)["ok"] and not entorno["anota"].exists()


def test_un_nombre_que_resuelve_a_una_ip_privada_se_niega(entorno):
    a = o.Obscura(ON, entorno["engine"], si, entorno["orden"], resolver=lambda h: ["10.0.0.5"])

    assert not a.leer("https://parece-publico.org/")["ok"]


def test_las_herramientas_peligrosas_no_se_llaman():
    for nombre in ("click", "stealth_mode", "evaluate_js", "set_user_agent", "download_file"):
        assert not o.herramienta_permitida(nombre)
    assert o.herramienta_permitida("fetch_page")


def test_el_hub_niega_un_servidor_cuyo_programa_sea_obscura():
    from core.mcp.tools import validate_servers

    for comando in (["obscura.exe", "mcp"], [r"C:\Programas\Obscura.EXE"], ["/usr/bin/obscura"]):
        errores = validate_servers({"web": {"comando": comando}})
        assert errores and "Obscura" in errores[0]

    assert not validate_servers({"git": {"comando": ["mcp-server-git"]}})


# ---- revisión de seguridad de Opus (7-dic)
def test_ninguna_otra_opcion_de_robots_pasa():
    base = o.armar_orden("obscura.exe")
    for malo in (["--ignore-robots"], ["--no-obey-robots"], ["--obey-robots=false"], ["--obey-robots"]):
        with pytest.raises(o.ErrorObscura):
            o.comprobar_orden(base + malo)


def test_el_hub_niega_obscura_tambien_detras_de_npx_o_cmd():
    from core.mcp.tools import validate_servers
    for comando in (["npx", "obscura"], ["cmd", "/c", "obscura.exe", "mcp"]):
        assert validate_servers({"x": {"comando": comando}}), comando
