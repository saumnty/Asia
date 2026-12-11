"""Pruebas del explorador de modelos: hardware simulado, sin GPU ni Ollama reales."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from core import model_explorer as me
from core.model_explorer import Hardware

DEFAULTS = json.loads((Path(__file__).resolve().parent.parent / "config" / "defaults.json")
                      .read_text(encoding="utf-8"))
CATALOGO = DEFAULTS["model_catalog"]
PARAMS = dict(DEFAULTS["model_explorer"])   # kv_cache_type q8_0
MODELOS = {m["ollama"]: m for m in CATALOGO["modelos"]}


def hw(ram=16.0, vram=0.0, unificada=False):
    return Hardware(ram_total_gb=ram, ram_libre_gb=None, vram_total_gb=vram, vram_libre_gb=None,
                    gpu_nombre=None, nucleos_fisicos=4, nucleos_logicos=8,
                    memoria_unificada=unificada, fuentes={"ram": "psutil", "vram": "ninguna"})


LAPTOP = hw(16.0, 4.0)
JETSON = hw(8.0, 8.0, unificada=True)


# 1. Los dos ejemplos del diseño
@pytest.mark.parametrize("equipo,modelo,cuant,ctx,modo,capas,kv,total_o_ram", [
    (LAPTOP, "qwen2.5-coder:7b", "Q4_K_M", 16384, "parcial", 16, 0.46, 2.6),
    (LAPTOP, "qwen2.5-coder:7b", "Q8_0", 16384, "parcial", 9, 0.46, 6.2),
    (LAPTOP, "qwen3:4b-instruct-2507-q4_K_M", "Q4_K_M", 4096, "gpu_completa", 37, 0.30, None),
    (LAPTOP, "qwen3:4b-instruct-2507-q4_K_M", "Q4_K_M", 16384, "parcial", 29, 1.19, None),
    (LAPTOP, "qwen2.5-coder:3b", "Q4_K_M", 16384, "gpu_completa", 37, 0.30, None),
    (LAPTOP, "qwen2.5-coder:14b", "Q4_K_M", 16384, "parcial", 13, 1.59, None),
    (JETSON, "qwen2.5-coder:7b", "Q4_K_M", 16384, "gpu_completa", 29, 0.46, None),
    (JETSON, "qwen2.5-coder:7b", "Q5_K_M", 16384, "no_cabe", 0, 0.46, None),
    (JETSON, "qwen3:8b", "Q4_K_M", 16384, "no_cabe", 0, 1.19, None),
    (JETSON, "qwen3:4b-instruct-2507-q4_K_M", "Q8_0", 16384, "gpu_completa", 37, 1.19, None),
])
def test_ejemplos_del_diseno(equipo, modelo, cuant, ctx, modo, capas, kv, total_o_ram):
    r = me.evaluar(equipo, MODELOS[modelo], cuant, ctx, PARAMS)
    assert (r.modo, r.capas_gpu) == (modo, capas)
    assert r.kv_gb == pytest.approx(kv, abs=0.01)
    if total_o_ram is not None:
        assert r.ram_gb == pytest.approx(total_o_ram, abs=0.1)


def test_ejemplos_detalles():
    m14 = me.evaluar(LAPTOP, MODELOS["qwen2.5-coder:14b"], "Q4_K_M", 16384, PARAMS)
    assert m14.lento is True
    m7q8 = me.evaluar(LAPTOP, MODELOS["qwen2.5-coder:7b"], "Q8_0", 16384, PARAMS)
    assert m7q8.lento is False                      # 9/29 = 31 % >= 30 %
    assert me.evaluar(LAPTOP, MODELOS["qwen3:4b-instruct-2507-q4_K_M"], "Q4_K_M",
                      16384, PARAMS).nota == "gpu_completa con num_ctx <= 4096"
    j8 = me.evaluar(JETSON, MODELOS["qwen3:8b"], "Q4_K_M", 16384, PARAMS)
    assert j8.nota == "gpu_completa con num_ctx <= 4096"
    j7 = me.evaluar(JETSON, MODELOS["qwen2.5-coder:7b"], "Q4_K_M", 16384, PARAMS)
    assert j7.margen_gb == pytest.approx(0.34, abs=0.01)
    j4 = me.evaluar(JETSON, MODELOS["qwen3:4b-instruct-2507-q4_K_M"], "Q8_0", 16384, PARAMS)
    assert j4.margen_gb == pytest.approx(0.01, abs=0.01)


# 2. kv_gb
def test_kv_gb_factor_recorte_y_option_por_modelo():
    m7 = MODELOS["qwen2.5-coder:7b"]
    f16 = me.kv_gb(m7, 16384, "f16", PARAMS)
    assert me.kv_gb(m7, 16384, "q8_0", PARAMS) == pytest.approx(f16 * 0.53)
    # recortado a ctx_max (32768)
    assert me.kv_gb(m7, 10 ** 6, "f16", PARAMS) == pytest.approx(me.kv_gb(m7, 32768, "f16", PARAMS))
    # la option por modelo gana a ollama_num_ctx
    settings = dict(DEFAULTS)
    recs = me.recommend(LAPTOP, CATALOGO, settings=settings, uso="intent")
    por_modelo = {r.modelo: r.num_ctx for r in recs}
    assert por_modelo["qwen3:4b-instruct-2507-q4_K_M"] == 4096
    assert por_modelo["qwen2.5-coder:1.5b"] == 16384


# 3. Sin GPU
def test_sin_gpu_cpu_y_lento():
    r = me.evaluar(hw(16.0), MODELOS["qwen2.5-coder:7b"], "Q4_K_M", 16384, PARAMS)
    assert r.modo == "cpu" and r.lento is True


def test_poca_ram_solo_caben_los_pequenos(monkeypatch):
    monkeypatch.delenv("OLLAMA_KV_CACHE_TYPE", raising=False)
    # Con 4 GB y ram_reserva 4.0 la RAM útil es 0: no cabe nada (el diseño decía
    # "salvo los <= 1.5B", pero con esa reserva ni ellos). Con 6 GB solo cabe el 1.5B.
    assert me.recommend(hw(4.0), CATALOGO, settings=DEFAULTS) == []
    caben = {r.modelo for r in me.recommend(hw(6.0), CATALOGO, settings=DEFAULTS)}
    assert caben == {"qwen2.5-coder:1.5b"}


# 4. parse_nvidia_smi
def test_parse_nvidia_smi():
    assert me.parse_nvidia_smi("NVIDIA GeForce RTX 3050 Laptop GPU, 4096, 3500\n") == \
        ("NVIDIA GeForce RTX 3050 Laptop GPU", 4.0, 3.42)
    assert me.parse_nvidia_smi("") is None
    assert me.parse_nvidia_smi("basura sin comas") is None
    assert me.parse_nvidia_smi("a, x, y") is None


# 5. es_jetson
def test_es_jetson():
    assert me.es_jetson("NVIDIA Jetson Orin Nano Super", False) is True
    assert me.es_jetson(None, True) is True
    assert me.es_jetson(None, False) is False


# 6. detect_hardware sin psutil, sin nvidia-smi y con timeout
def test_detect_hardware_no_lanza(monkeypatch):
    monkeypatch.setitem(sys.modules, "psutil", None)
    monkeypatch.setattr(me.programas, "buscar", lambda _n: None)
    h = me.detect_hardware()
    assert h.vram_total_gb == 0 and h.fuentes["vram"] == "ninguna"
    assert h.fuentes["ram"] in ("ctypes", "proc", "ninguna")
    assert h.nucleos_logicos >= 1

    monkeypatch.setattr(me.programas, "buscar", lambda _n: "nvidia-smi")

    def timeout(*a, **k):
        raise subprocess.TimeoutExpired("nvidia-smi", 5)
    monkeypatch.setattr(me.subprocess, "run", timeout)
    h = me.detect_hardware()
    assert h.vram_total_gb == 0 and h.fuentes["vram"] == "ninguna"


def test_detect_hardware_con_nvidia_smi_simulado(monkeypatch):
    monkeypatch.setattr(me.programas, "buscar", lambda _n: "nvidia-smi")
    monkeypatch.setattr(me, "_jetson", lambda: False)
    monkeypatch.setattr(me.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, 0, stdout="RTX Falsa, 4096, 3500\n", stderr=""))
    h = me.detect_hardware()
    assert (h.gpu_nombre, h.vram_total_gb, h.fuentes["vram"]) == ("RTX Falsa", 4.0, "nvidia-smi")


# 7. Orden de recommend, filtro por uso, incluir_no_caben
def test_recommend_orden_filtro_y_no_caben(monkeypatch):
    monkeypatch.delenv("OLLAMA_KV_CACHE_TYPE", raising=False)
    recs = me.recommend(LAPTOP, CATALOGO, settings=DEFAULTS)
    assert all(r.modo != "no_cabe" for r in recs)
    rangos = [me._rango_modo(r) for r in recs]
    assert rangos == sorted(rangos)
    assert recs[0].modo == "gpu_completa"
    # dentro de un mismo modelo y modo, Q8_0 antes que Q5_K_M antes que Q4_K_M
    del7 = [r.cuantizacion for r in recs if r.modelo == "qwen2.5-coder:7b" and r.modo == "parcial"]
    orden = [me._CUANT_ORDEN[c] for c in del7]
    assert orden == sorted(orden)
    solo_chat = me.recommend(LAPTOP, CATALOGO, settings=DEFAULTS, uso="chat")
    assert solo_chat and all("chat" in r.uso for r in solo_chat)
    pocos = me.recommend(hw(6.0), CATALOGO, settings=DEFAULTS)
    todos = me.recommend(hw(6.0), CATALOGO, settings=DEFAULTS, incluir_no_caben=True)
    assert len(todos) == 30 and len(pocos) < len(todos)
    assert todos[-1].modo == "no_cabe"


# 8. Catálogo en defaults.json
def test_catalogo_completo():
    claves = {"ollama", "params_b", "uso", "ctx_max", "capas", "kv_mib_por_1k_f16", "cuantizaciones"}
    assert len(CATALOGO["modelos"]) == 10
    for m in CATALOGO["modelos"]:
        assert claves <= set(m), m["ollama"]
        assert {"Q4_K_M", "Q5_K_M", "Q8_0"} <= set(m["cuantizaciones"])
    assert {"vram_reserva_gb", "gpu_overhead_gb", "ram_reserva_gb", "unificada_reserva_gb",
            "cpu_overhead_gb", "kv_cache_type", "kv_factor", "fraccion_gpu_minima"} <= set(PARAMS)


# 9. CLI --json con hardware simulado
def test_cli_json(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(me, "detect_hardware", lambda: LAPTOP)
    monkeypatch.setattr(me, "_cargar_settings", lambda: dict(DEFAULTS))
    assert me.main(["--json", "--uso", "code", "--todos"]) == 0
    datos = json.loads(capsys.readouterr().out)
    assert datos["hardware"]["vram_total_gb"] == 4.0
    assert datos["recomendaciones"] and all("code" in r["uso"] for r in datos["recomendaciones"])
    # y la salida de texto no falla
    assert me.main(["--ctx", "4096"]) == 0
    assert "No se descargó nada" in capsys.readouterr().out


def test_en_codigo_no_salen_modelos_de_charla():
    assert "code" not in MODELOS["qwen3:8b"]["uso"]
    assert {n for n, m in MODELOS.items() if "code" in m["uso"]} == {n for n in MODELOS if "coder" in n}
