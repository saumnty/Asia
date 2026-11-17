import json
from datetime import datetime

import pytest

from core.gastos import LibroGastos
from core.gastos.comandos import manejar

LIMITES = {"usd_dia": 0.5, "usd_mes": 5, "busquedas_dia": 30, "aviso": 0.8}


class Reloj:
    def __init__(self, ahora=datetime(2026, 11, 16, 10, 0, 0)):
        self.ahora = ahora

    def __call__(self):
        return self.ahora


@pytest.fixture
def reloj():
    return Reloj()


@pytest.fixture
def libro(tmp_path, reloj):
    return LibroGastos(tmp_path / "gastos.jsonl", LIMITES, reloj)


def test_gasto_dentro_del_tope(libro):
    assert libro.puede(0.1).ok
    libro.registrar("openrouter", 0.1)
    assert libro.gastado() == {"usd_dia": pytest.approx(0.1), "usd_mes": pytest.approx(0.1), "busquedas_dia": 0}


def test_tope_diario(libro):
    libro.registrar("x", 0.4)
    assert not libro.puede(0.2).ok                       # 0.6 > 0.5
    libro.registrar("x", 0.1)
    v = libro.puede(0.0)                                  # ya en el tope: se niega aunque no cueste más
    assert not v.ok and "día" in v.motivo


def test_tope_mensual(tmp_path, reloj):
    libro = LibroGastos(tmp_path / "g.jsonl", {"usd_dia": 100, "usd_mes": 5, "aviso": 0.8}, reloj)
    libro.registrar("x", 4.9)
    assert not libro.puede(0.2).ok and "mes" in libro.puede(0.2).motivo
    assert libro.puede(0.05).ok


def test_tope_de_busquedas(libro):
    for _ in range(29):
        libro.registrar("busqueda", 0.0, tipo="busqueda")
    assert libro.puede(tipo="busqueda").ok
    libro.registrar("busqueda", 0.0, tipo="busqueda")
    v = libro.puede(tipo="busqueda")
    assert not v.ok and "búsquedas" in v.motivo
    assert not LibroGastos(libro.ruta, LIMITES, libro.reloj).puede(tipo="busqueda", unidades=1).ok
    assert libro.puede(0.1).ok                             # un proveedor no depende del tope de búsquedas


def test_varias_unidades_de_busqueda(libro):
    assert libro.puede(tipo="busqueda", unidades=30).ok
    assert not libro.puede(tipo="busqueda", unidades=31).ok


def test_aviso_al_80_una_sola_vez(libro):
    libro.registrar("x", 0.3)
    assert libro.puede(0.05).aviso is None                # 70 %
    v = libro.puede(0.15)                                  # 90 %
    assert v.ok and v.aviso and "día" in v.aviso and "90%" in v.aviso
    assert libro.puede(0.15).aviso is None                 # ya avisado hoy
    assert libro.avisos() == []


def test_aviso_vuelve_al_dia_siguiente(libro, reloj):
    libro.registrar("x", 0.45)
    assert libro.puede(0.0).aviso
    assert libro.puede(0.0).aviso is None
    reloj.ahora = datetime(2026, 11, 17, 9, 0, 0)
    libro.registrar("x", 0.45)
    assert libro.puede(0.0).aviso


def test_sin_presupuesto_se_niega(tmp_path):
    for limites in (None, {}, {"aviso": 0.8}):
        libro = LibroGastos(tmp_path / "g.jsonl", limites)
        v = libro.puede(0.01)
        assert not v.ok and "sin presupuesto" in v.motivo
        assert not libro.puede(tipo="busqueda").ok
        assert libro.puede(0.0).ok                          # lo que no cuesta, pasa


def test_limite_cero_se_niega(tmp_path, reloj):
    libro = LibroGastos(tmp_path / "g.jsonl", {"usd_dia": 0, "usd_mes": 5}, reloj)
    assert not libro.puede(0.01).ok
    libro = LibroGastos(tmp_path / "g.jsonl", {"busquedas_dia": 0, "usd_mes": 5}, reloj)
    assert not libro.puede(tipo="busqueda").ok


def test_cambio_de_dia_y_de_mes(libro, reloj):
    libro.registrar("x", 0.5)
    libro.registrar("busqueda", 0, tipo="busqueda")
    assert not libro.puede(0.1).ok
    reloj.ahora = datetime(2026, 11, 17, 0, 5)              # otro día, mismo mes
    assert libro.puede(0.1).ok
    assert libro.gastado() == {"usd_dia": 0.0, "usd_mes": pytest.approx(0.5), "busquedas_dia": 0}
    reloj.ahora = datetime(2026, 12, 1, 0, 5)               # otro mes
    assert libro.gastado()["usd_mes"] == 0.0 and libro.puede(0.5).ok


def test_archivo_roto_no_rompe(tmp_path, reloj):
    ruta = tmp_path / "g.jsonl"
    ruta.write_bytes(b'basura {{{\n\xff\xfe\x00\n[1,2]\n"texto"\n'
                     b'{"fecha": "2026-11-16T09:00:00", "usd": NaN}\n'
                     b'{"fecha": "2026-11-16T09:00:00", "usd": Infinity}\n'
                     b'{"fecha": "2026-11-16T09:00:00", "usd": -3}\n'
                     b'{"fecha": "2026-11-16T09:00:00", "usd": 0.2, "tipo": "proveedor"}\n')
    libro = LibroGastos(ruta, LIMITES, reloj)
    assert libro.gastado()["usd_dia"] == pytest.approx(0.2)
    assert libro.puede(0.1).ok and not libro.puede(0.4).ok
    libro.registrar("x", 0.1)
    assert "x" in libro.resumen() or libro.resumen()


def test_ruta_ilegible_no_rompe(tmp_path, reloj):
    carpeta = tmp_path / "es_carpeta"
    carpeta.mkdir()
    libro = LibroGastos(carpeta, LIMITES, reloj)             # la ruta es una carpeta: no se puede leer ni escribir
    libro.registrar("x", 0.3)
    assert libro.gastado()["usd_dia"] == pytest.approx(0.3)  # sigue contando en memoria
    assert not libro.puede(0.3).ok


def test_numeros_invalidos_se_ignoran(libro):
    for malo in (float("nan"), float("inf"), -1.0, "abc", None):
        assert libro.registrar("x", malo) == {}
    assert libro.registrar("x", 0.1, unidades=-2) == {}
    assert not libro.ruta.exists()
    assert not libro.puede(float("nan")).ok and not libro.puede(-1).ok


def test_linea_sin_texto_ni_claves(libro, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaCLAVE-FALSA-1234567890")
    linea = libro.registrar("openrouter\nsk-or-FALSA-123456 AIzaCLAVE-FALSA-1234567890", 0.1, sha256="ab" * 32)
    contenido = libro.ruta.read_text(encoding="utf-8")
    assert "AIzaCLAVE" not in contenido and "\\n" not in linea["concepto"]
    assert set(json.loads(contenido)) == {"fecha", "tipo", "concepto", "usd", "unidades", "sha256"}
    assert len(contenido.splitlines()) == 1 and len(linea["concepto"]) <= 80


def test_desde_config(tmp_path):
    libro = LibroGastos.desde_config({"gastos": LIMITES}, tmp_path / "g.jsonl")
    assert libro.limites == LIMITES and not LibroGastos.desde_config({}, tmp_path / "g.jsonl").puede(0.1).ok


def test_defaults_json_trae_los_limites():
    from core import paths
    datos = json.loads((paths.PROJECT_ROOT / "config" / "defaults.json").read_text(encoding="utf-8"))
    assert datos["gastos"] == LIMITES


def test_comando_gastos(libro):
    libro.registrar("x", 0.25)
    texto = manejar("/gastos", libro)
    assert "0.2500 USD de 0.5000 USD (50%)" in texto and "Búsquedas de hoy: 0 de 30" in texto
    assert manejar(" /GASTOS ", libro) == texto
    assert manejar("hola", libro) is None and manejar("/gastos extra", libro) is None and manejar("", libro) is None


def test_comando_gastos_sin_presupuesto(tmp_path):
    assert "sin presupuesto" in manejar("/gastos", LibroGastos(tmp_path / "g.jsonl"))
