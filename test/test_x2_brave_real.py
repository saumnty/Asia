"""2.x · Brave real con tope. Transporte grabado: ninguna llamada de verdad."""
import json
from datetime import datetime

import pytest

from core.permissions import PermissionEngine
from core.web.busqueda import BRAVE_URL
from core.web.transporte import TransporteGrabado
from core.x2 import brave_real as br

CLAVE = "BSA-clave-falsa-de-prueba-0123456789"
ON = {"asia_2_x": True}


class Ajustes(dict):
    pass


def brave(*urls):
    return {"web": {"results": [{"title": f"T{i}", "url": u, "description": "d"} for i, u in enumerate(urls)]}}


def si(p, d):
    return "sí", "texto"


@pytest.fixture
def engine(tmp_path):
    return PermissionEngine(folders=[tmp_path])


def tope(tmp_path, **kw):
    return br.TopeBrave(tmp_path / "c.json", **kw)


def test_sin_flag_o_sin_clave_es_simulado_y_sin_red(engine, tmp_path):
    t = TransporteGrabado({BRAVE_URL: brave("https://a.test/1")})
    r = br.buscar(Ajustes(), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tope(tmp_path))
    assert r.simulado and not t.llamadas and not r.confirmado
    r = br.buscar(Ajustes(ON), engine, "x", si, t, {}, tope(tmp_path))
    assert r.simulado and "BRAVE_API_KEY" in r.motivo and not t.llamadas
    assert CLAVE not in r.motivo


def test_dos_fuentes_independientes_confirman(engine, tmp_path):
    t = TransporteGrabado({BRAVE_URL: brave("https://a.test/1", "https://b.test/2")})
    r = br.buscar(Ajustes(ON), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tope(tmp_path))
    assert r.confirmado and br.afirmar(r, "H").startswith("Confirmado por 2")
    assert t.llamadas[0]["headers"]["X-Subscription-Token"] == CLAVE


def test_una_fuente_o_dos_paginas_del_mismo_dominio_no_confirman(engine, tmp_path):
    t = TransporteGrabado({BRAVE_URL: brave("https://es.a.test/1", "https://en.a.test/2")})
    r = br.buscar(Ajustes(ON), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tope(tmp_path))
    assert not r.confirmado and br.afirmar(r, "H").startswith("No confirmado")


def test_un_simulado_nunca_confirma():
    assert br.afirmar(br.ResultadoBrave(simulado=True, motivo="x"), "H").startswith("No confirmado")


def test_corta_al_tope_y_no_llama_de_mas(engine, tmp_path):
    t = TransporteGrabado({BRAVE_URL: brave("https://a.test/1", "https://b.test/2")})
    tp = tope(tmp_path, consultas_mes=2)
    for _ in range(2):
        br.buscar(Ajustes(ON), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tp)
    r = br.buscar(Ajustes(ON), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tp)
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
    f.write_text("{no json", encoding="utf-8")
    assert tp.uso()["consultas"] == 0


def test_cuenta_tambien_las_que_fallan(engine, tmp_path):
    t = TransporteGrabado({BRAVE_URL: RuntimeError("caído con " + CLAVE)})
    tp = tope(tmp_path, consultas_mes=5)
    r = br.buscar(Ajustes(ON), engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tp)
    assert tp.uso()["consultas"] == 1 and not r.confirmado and CLAVE not in str(r.informe.errores)


def test_clave_en_la_config_se_ignora_y_se_avisa_sin_mostrarla(engine, tmp_path):
    t = TransporteGrabado({BRAVE_URL: brave("https://a.test/1")})
    aj = Ajustes({**ON, "brave_2x": {"api_key": "OTRA-CLAVE-EN-CONFIG"}})
    r = br.buscar(aj, engine, "x", si, t, {"BRAVE_API_KEY": CLAVE}, tope(tmp_path))
    assert any("api_key" in a for a in r.informe.avisos) and "OTRA-CLAVE" not in str(r.informe.avisos)
    assert t.llamadas[0]["headers"]["X-Subscription-Token"] == CLAVE
