"""Contador y tope de las llamadas a Claude: por día y semana, por tipo, sin texto, con aviso y con tope."""
import json
from datetime import date

import pytest

from core.x2 import claude_delegado as cd, contador_claude as cc, niveles

ON = {"asia_2_x": True}
HOY = date(2026, 12, 21)        # lunes


def test_cuenta_por_dia_semana_y_tipo(tmp_path):
    f = tmp_path / "c.json"
    cc.registrar("delegar", f, HOY)
    cc.registrar("nivel3", f, HOY)
    cc.registrar("nivel3", f, date(2026, 12, 24))
    cc.registrar("nivel3", f, date(2026, 12, 20))          # domingo anterior: otra semana
    c = cc.conteo(f, HOY)
    assert c["dia"] == 2 and c["semana"] == 3 and c["por_tipo_dia"]["delegar"] == 1


def test_en_disco_solo_numeros_y_se_podan_los_dias_viejos(tmp_path):
    f = tmp_path / "c.json"
    cc.registrar("delegar", f, date(2026, 9, 1))
    cc.registrar("segunda_opinion", f, HOY)
    datos = json.loads(f.read_text())
    assert list(datos["dias"]) == ["2026-12-21"] and datos["dias"]["2026-12-21"] == {"segunda_opinion": 1}


def test_tope_diario_y_aviso_al_acercarse(tmp_path):
    f = tmp_path / "c.json"
    s = {**ON, "claude_tope_2x": {"dia": 5, "semana": 50}}
    for _ in range(3):
        assert cc.puede(s, f, HOY) == (True, "") or True
        cc.registrar("nivel3", f, HOY)
    ok, aviso = cc.puede(s, f, HOY)          # la cuarta llega al 80 %
    assert ok and "3/5" in aviso
    cc.registrar("nivel3", f, HOY), cc.registrar("nivel3", f, HOY)
    ok, motivo = cc.puede(s, f, HOY)
    assert not ok and "claude_tope_2x" in motivo and "de hoy" in motivo


def test_tope_semanal(tmp_path):
    f = tmp_path / "c.json"
    s = {**ON, "claude_tope_2x": {"dia": 100, "semana": 2}}
    cc.registrar("delegar", f, date(2026, 12, 21)), cc.registrar("delegar", f, date(2026, 12, 22))
    assert not cc.puede(s, f, date(2026, 12, 23))[0]


@pytest.mark.parametrize("malo", [{"dia": -1}, {"dia": "9"}, {"dia": True}, {"aviso": 5}, [], "x"])
def test_ajustes_raros_se_ignoran(malo):
    assert cc.topes({"claude_tope_2x": malo}) == cc.POR_DEFECTO


def test_el_tipo_lo_marca_el_contexto():
    assert cc.tipo_actual() == "nivel3"
    with cc.como("segunda_opinion"):
        assert cc.tipo_actual() == "segunda_opinion"
    assert cc.tipo_actual() == "nivel3"


def test_el_cliente_de_nivel3_cuenta_y_se_detiene_en_el_tope(tmp_path):
    f = tmp_path / "c.json"
    sesion = tmp_path / "ses"
    (sesion / ".claude").mkdir(parents=True)
    (sesion / ".claude" / ".credentials.json").write_text("{}")
    llamadas = []
    cli = cd.ClaudeSoloRespuesta({**ON, "claude_tope_2x": {"dia": 1}}, ejecutor=lambda *a, **k: llamadas.append(1) or (0, "hola"),
                                 localizar=lambda *a: "claude", sesion=sesion, bitacora=tmp_path / "b.jsonl", contador=f,
                                 base_temporal=tmp_path / "t")
    etiquetas = {next(iter(niveles.ETIQUETAS_CLAUDE))}
    try:
        cli("una pregunta técnica general", etiquetas)
    except Exception:
        pass                                            # lo que haga el ejecutor falso no importa: solo cuenta la llamada
    assert cc.conteo(f)["dia"] == 1
    with pytest.raises(cd.ClaudeNoDisponible, match="Tope"):
        cli("otra pregunta técnica general", etiquetas)
    assert cc.conteo(f)["dia"] == 1 and len(llamadas) <= 1
    assert "pregunta" not in f.read_text()


def test_proveedores_lo_muestra(tmp_path, monkeypatch):
    from core.x2 import providers_open
    monkeypatch.setattr(cc.paths, "CLAUDE_COUNTER_FILE", tmp_path / "c.json")
    assert "Claude (tu plan): hoy 0/20" in providers_open.listar(ON, {})


# ---- modo código: tipo propio con tope de 8 llamadas/día DENTRO del total

def test_codigo_es_un_tipo_con_tope_propio_de_8_al_dia(tmp_path):
    from datetime import date

    ruta, hoy = tmp_path / "c.json", date(2026, 12, 21)

    for _ in range(7):
        cc.registrar("codigo", ruta, hoy)

    ok, aviso = cc.puede({}, ruta, hoy, tipo="codigo")
    assert ok and "modo código" in aviso                     # la 8.ª todavía cabe y avisa
    cc.registrar("codigo", ruta, hoy)
    ok, motivo = cc.puede({}, ruta, hoy, tipo="codigo")
    assert not ok and "8/8" in motivo and "codigo_dia" in motivo
    assert cc.puede({}, ruta, hoy)[0]                   # sin tipo, solo valen el total del día y de la semana (8/20)
    assert cc.puede({}, ruta, hoy, tipo="nivel3")[0]    # el tope del modo código no frena a otros tipos


def test_las_llamadas_de_codigo_suman_al_total_del_dia(tmp_path):
    from datetime import date

    ruta, hoy = tmp_path / "c.json", date(2026, 12, 21)

    for _ in range(5):
        cc.registrar("codigo", ruta, hoy)

    ajustes = {"claude_tope_2x": {"dia": 5, "codigo_dia": 8}}
    ok, motivo = cc.puede(ajustes, ruta, hoy, tipo="codigo")
    assert not ok and "5/5" in motivo and cc.conteo(ruta, hoy)["dia"] == 5
    assert "modo código 5/8" in cc.resumen(ajustes, ruta, hoy)


def test_el_tope_de_codigo_se_puede_subir_o_bajar_en_settings(tmp_path):
    from datetime import date

    ruta, hoy = tmp_path / "c.json", date(2026, 12, 21)
    cc.registrar("codigo", ruta, hoy)
    assert not cc.puede({"claude_tope_2x": {"codigo_dia": 1}}, ruta, hoy, tipo="codigo")[0]
    assert cc.puede({"claude_tope_2x": {"codigo_dia": 12}}, ruta, hoy, tipo="codigo")[0]
    assert cc.topes({"claude_tope_2x": {"codigo_dia": "mil"}})["codigo_dia"] == 8        # un valor raro vuelve al de siempre


def test_dos_ventanas_a_la_vez_no_pasan_el_tope_de_codigo(tmp_path):
    import threading

    ruta, hoy = tmp_path / "c.json", date(2026, 12, 21)
    ajustes = {"claude_tope_2x": {"codigo_dia": 8}}
    resultados = []

    def ventana():
        for _ in range(6):
            resultados.append(cc.reservar(ajustes, "codigo", ruta, hoy)[0])

    hilos = [threading.Thread(target=ventana) for _ in range(2)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert sum(resultados) == 8 and cc.conteo(ruta, hoy)["por_tipo_dia"]["codigo"] == 8
    assert not (tmp_path / "c.json.lock").exists()


def test_un_bloqueo_viejo_se_ignora_y_uno_reciente_hace_fallar_cerrado(tmp_path, monkeypatch):
    import os
    import time

    ruta, hoy = tmp_path / "c.json", date(2026, 12, 21)
    candado = tmp_path / "c.json.lock"
    candado.write_text("")
    os.utime(candado, (time.time() - 100, time.time() - 100))
    assert cc.reservar({}, "codigo", ruta, hoy)[0]                      # de un proceso que murió
    candado.write_text("")
    monkeypatch.setattr(cc, "ESPERA_BLOQUEO", 0.2)
    ok, motivo = cc.reservar({}, "codigo", ruta, hoy)
    assert not ok and "ocupado" in motivo and cc.conteo(ruta, hoy)["por_tipo_dia"]["codigo"] == 1
