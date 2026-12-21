"""2.x · Brave real con tope. Transporte grabado: ninguna llamada de verdad."""
import os
import json
from datetime import datetime

import pytest

from core.permissions import PermissionEngine
from core.web.busqueda import BRAVE_URL
from core.web.transporte import TransporteGrabado
from core.x2 import brave_real as br

CLAVE = "BSA-clave-falsa-de-prueba-0123456789"
ON = {"asia_2_x": True}
U = frozenset({"usuario"})


class Ajustes(dict):
    pass


def brave(*urls):
    return {"web": {"results": [{"title": f"T{i}", "url": u, "description": "Python es un lenguaje de programación"} for i, u in enumerate(urls)]}}


def si(p, d):
    return "sí", "texto"


@pytest.fixture
def engine(tmp_path):
    return PermissionEngine(folders=[tmp_path])


def tope(tmp_path, **kw):
    return br.TopeBrave(tmp_path / "c.json", **kw)


def test_sin_flag_o_sin_clave_es_simulado_y_sin_red(engine, tmp_path):
    t = TransporteGrabado({BRAVE_URL: brave("https://a.test/1")})
    r = br.buscar(Ajustes(), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tope(tmp_path), etiquetas=U)
    assert r.simulado and not t.llamadas and not r.confirmado
    r = br.buscar(Ajustes(ON), engine, "x", si, t, {}, tope(tmp_path), etiquetas=U)
    assert r.simulado and "BRAVE_API_KEY" in r.motivo and not t.llamadas
    assert CLAVE not in r.motivo


def test_dos_fuentes_independientes_confirman(engine, tmp_path):
    t = TransporteGrabado({BRAVE_URL: brave("https://a.test/1", "https://b.test/2")})
    r = br.buscar(Ajustes(ON), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tope(tmp_path), etiquetas=U)
    assert r.confirmado and br.afirmar(r, "Python lenguaje").startswith("Confirmado por 2")
    assert br.afirmar(r, "la luna es de queso").startswith("No confirmado")        # la búsqueda no respalda cualquier hecho
    assert t.llamadas[0]["headers"]["X-Subscription-Token"] == CLAVE


def test_una_fuente_o_dos_paginas_del_mismo_dominio_no_confirman(engine, tmp_path):
    t = TransporteGrabado({BRAVE_URL: brave("https://es.a.test/1", "https://en.a.test/2")})
    r = br.buscar(Ajustes(ON), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tope(tmp_path), etiquetas=U)
    assert not r.confirmado and br.afirmar(r, "Python lenguaje").startswith("No confirmado")


def test_un_simulado_nunca_confirma():
    assert br.afirmar(br.ResultadoBrave(simulado=True, motivo="x"), "H").startswith("No confirmado")


def test_corta_al_tope_y_no_llama_de_mas(engine, tmp_path):
    t = TransporteGrabado({BRAVE_URL: brave("https://a.test/1", "https://b.test/2")})
    tp = tope(tmp_path, consultas_mes=2)
    for _ in range(2):
        br.buscar(Ajustes(ON), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tp, etiquetas=U)
    r = br.buscar(Ajustes(ON), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tp, etiquetas=U)
    assert len(t.llamadas) == 2 and not r.confirmado and "tope" in r.motivo and tp.uso()["consultas"] == 2


def test_la_config_solo_baja_el_techo():
    assert br.TopeBrave(consultas_mes=10**6).consultas_mes == br.TECHO_CONSULTAS_MES
    assert br.TopeBrave(consultas_mes=-5).consultas_mes == br.TECHO_CONSULTAS_MES
    assert br.TopeBrave(consultas_mes=float("nan")).consultas_mes == br.TECHO_CONSULTAS_MES
    assert br.TopeBrave(consultas_mes=7).consultas_mes == 7
    assert br.TopeBrave(usd_mes=50).usd_mes == br.TECHO_USD_MES


def test_el_mes_nuevo_reinicia_y_un_archivo_roto_no_rompe(tmp_path):
    f = tmp_path / "c.json"
    f.write_text(json.dumps({"mes": "2026-11", "consultas": 999, "usd": 0}), encoding="utf-8")
    tp = br.TopeBrave(f, consultas_mes=3, reloj=lambda: datetime(2026, 12, 19))
    assert tp.uso()["consultas"] == 0
    tp.reservar()


def test_archivo_dañado_o_negativo_corta_en_vez_de_reiniciar(engine, tmp_path):
    f = tmp_path / "c.json"
    t = TransporteGrabado({BRAVE_URL: brave("https://a.test/1", "https://b.test/2")})
    for malo in ("{no json", json.dumps({"mes": datetime.now().strftime("%Y-%m"), "consultas": -999999, "usd": 0})):
        f.write_text(malo, encoding="utf-8")
        r = br.buscar(Ajustes(ON), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, br.TopeBrave(f), etiquetas=U)
        assert not r.confirmado and not t.llamadas


def test_cuenta_tambien_las_que_fallan(engine, tmp_path):
    t = TransporteGrabado({BRAVE_URL: RuntimeError("caído con " + CLAVE)})
    tp = tope(tmp_path, consultas_mes=5)
    r = br.buscar(Ajustes(ON), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tp, etiquetas=U)
    assert tp.uso()["consultas"] == 1 and not r.confirmado and CLAVE not in str(r.informe.errores)


def test_clave_en_la_config_se_ignora_y_se_avisa_sin_mostrarla(engine, tmp_path):
    t = TransporteGrabado({BRAVE_URL: brave("https://a.test/1")})
    aj = Ajustes({**ON, "brave_2x": {"api_key": "OTRA-CLAVE-EN-CONFIG"}})
    r = br.buscar(aj, engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tope(tmp_path), etiquetas=U)
    assert any("api_key" in a for a in r.informe.avisos) and "OTRA-CLAVE" not in str(r.informe.avisos)
    assert t.llamadas[0]["headers"]["X-Subscription-Token"] == CLAVE


def test_script_de_prueba_real_sin_clave_no_hace_red(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[1]
    entorno = {k: v for k, v in os.environ.items() if k != "BRAVE_API_KEY"}
    r = subprocess.run([sys.executable, "-I", str(raiz / "test" / "manual" / "probar_brave_real.py"), "--si"],
                       capture_output=True, text=True, env=entorno, cwd=tmp_path, timeout=60)
    assert r.returncode == 3 and "BRAVE_API_KEY" in r.stdout


def test_el_script_real_corre_con_el_motor_de_permisos_real_y_red_grabada(tmp_path, capsys):
    """Antes fallaba con '_Motor' no tiene 'authorize': el script usa PermissionEngine y la misma ruta que Asia."""
    import importlib.util
    from pathlib import Path

    ruta = Path(__file__).resolve().parents[1] / "test" / "manual" / "probar_brave_real.py"
    spec = importlib.util.spec_from_file_location("probar_brave_real_t", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    t = TransporteGrabado({BRAVE_URL: brave("https://a.test/1", "https://b.test/2")})
    motor = PermissionEngine(folders=[tmp_path], config_path=tmp_path / "permisos.json", audit_path=tmp_path / "audit.jsonl")
    codigo = modulo.main(["--si"], engine=motor, transporte=t, entorno={"BRAVE_API_KEY": CLAVE}, tope=tope(tmp_path))
    salida = capsys.readouterr().out
    assert codigo == 0 and "OK: búsqueda real" in salida and len(t.llamadas) == 1
    assert CLAVE not in salida
