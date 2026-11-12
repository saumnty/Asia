"""Capa común de proveedores (2.0, bloque 3), con proveedores falsos: sin red, sin Ollama."""
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

from core.permissions import PermissionEngine
from providers import capa
from providers.capa import (Capa, ErrorProveedores, GeminiAdaptador, OllamaAdaptador, OpenRouterAdaptador,
                            Proveedor, RegistroGastos, candidatos)

MENSAJES = [{"role": "user", "content": "SECRETO-TEXTO-DEL-PROMPT " * 40}]
AHORA = datetime(2026, 11, 11, 12, 0)
RAIZ = Path(capa.__file__).resolve().parent.parent


class Falso(Proveedor):
    def __init__(self, nombre, local, salida="respuesta " * 40, falla=None, demora=0.0, disp=True):
        self.nombre, self.local = nombre, local
        self.salida, self.falla, self.demora, self.disp, self.llamadas = salida, falla, demora, disp, 0

    def disponible(self):
        return self.disp

    def completar(self, mensajes, **opciones):
        self.llamadas += 1
        if self.demora:
            time.sleep(self.demora)
        if self.falla:
            raise self.falla
        return self.salida


@pytest.fixture
def engine(tmp_path):
    return PermissionEngine(folders=[tmp_path])


def hacer(tmp_path, provs, engine=None, **config):
    registro = RegistroGastos(tmp_path / "gastos.jsonl")
    return Capa(provs, config, engine, registro, reloj=lambda: AHORA), registro


def si(pregunta, detalle):
    return ("sí", "texto")


def test_flag_apagado_por_defecto():
    class Ajustes(dict):
        pass

    assert capa.habilitada(Ajustes()) is False
    assert capa.crear_capa(Ajustes(), None) is None
    assert isinstance(capa.crear_capa(Ajustes(asia_2_0=True), None), Capa)


def test_adaptadores_perezosos_no_crean_clientes():
    creados = []
    ol = OllamaAdaptador(fabrica=lambda: creados.append("o"))
    ge = GeminiAdaptador(fabrica=lambda: creados.append("g"))
    OpenRouterAdaptador()
    assert creados == [] and ol._real is None and ge._real is None
    codigo = ("import sys, providers.capa as c; c.OllamaAdaptador(); c.GeminiAdaptador(); "
              "malos = [m for m in sys.modules if m in ('ollama', 'google.genai', 'providers.ollama_provider', "
              "'providers.gemini_provider')]; print(malos)")
    salida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, cwd=str(RAIZ))
    assert salida.stdout.strip() == "[]", salida.stderr


def test_adaptador_crea_el_real_al_usarlo_y_filtra_opciones():
    visto = {}

    class Real:
        def complete(self, messages, **kw):
            visto.update(kw)
            return "hola"

    ol = OllamaAdaptador(fabrica=Real)
    assert ol.completar(MENSAJES, max_tokens=5, otra=1) == "hola"
    assert visto == {"max_tokens": 5}


def test_openrouter_sin_cliente_no_disponible():
    class Cli:
        def complete(self, m, **kw):
            return "ok"

    assert OpenRouterAdaptador().disponible() is False
    assert OpenRouterAdaptador(Cli()).disponible() is True


def test_seleccion_por_dominio_y_calidad():
    provs = {p.nombre: p for p in (Falso("ollama", True), Falso("gemini", False), Falso("openrouter", False))}
    config = capa.CONFIG_BASE
    assert [p.nombre for p in candidatos(config, provs, "general")] == ["ollama", "gemini"]
    assert [p.nombre for p in candidatos(config, provs, "codigo", True)] == ["openrouter", "gemini", "ollama"]
    cfg = {"cadenas": {"general": ["gemini"], "matematicas": ["ollama"]}}
    assert [p.nombre for p in candidatos(cfg, provs, "matematicas")] == ["ollama"]
    assert [p.nombre for p in candidatos(cfg, provs, "desconocido")] == ["gemini"]


def test_modo_local_nunca_usa_externos(tmp_path):
    ext = Falso("gemini", False)
    cadena = candidatos(capa.CONFIG_BASE, {"gemini": ext, "ollama": Falso("ollama", True)}, modo="local")
    assert [p.nombre for p in cadena] == ["ollama"]
    local = Falso("ollama", True, falla=RuntimeError("x"))
    c, _ = hacer(tmp_path, [local, ext], PermissionEngine(folders=[tmp_path], mode="local"))
    with pytest.raises(ErrorProveedores):
        c.completar(MENSAJES, etiquetas={"usuario"})
    assert ext.llamadas == 0


def test_externo_libre_si_el_motor_lo_permite(tmp_path, engine):
    ext = Falso("gemini", False)
    c, _ = hacer(tmp_path, [ext], engine, cadenas={"general": ["gemini"]})
    r = c.completar(MENSAJES, etiquetas={"usuario"}, ask=si)   # sin tarifa pregunta siempre
    assert r.proveedor == "gemini" and ext.llamadas == 1


def test_permiso_negado_salta_al_siguiente(tmp_path, engine):
    ext, loc = Falso("gemini", False), Falso("ollama", True)
    c, _ = hacer(tmp_path, [ext, loc], engine, cadenas={"general": ["gemini", "ollama"]})
    r = c.completar(MENSAJES, etiquetas={"archivo"})   # contenido local: el motor pregunta; sin ask, niega
    assert r.proveedor == "ollama" and ext.llamadas == 0
    assert r.intentos[0] == {"proveedor": "gemini", "resultado": "descartado", "motivo": "permiso negado"}


def test_sin_motor_no_sale(tmp_path):
    ext = Falso("gemini", False)
    c, _ = hacer(tmp_path, [ext, Falso("ollama", True)], None, cadenas={"general": ["gemini", "ollama"]})
    assert c.completar(MENSAJES, etiquetas={"usuario"}).proveedor == "ollama"
    assert ext.llamadas == 0


@pytest.mark.parametrize("caso", ["excepcion", "vacio", "timeout", "no_disponible"])
def test_respaldo(tmp_path, engine, caso):
    mal = {"excepcion": Falso("gemini", False, falla=ValueError("clave AIza-SECRETA")),
           "vacio": Falso("gemini", False, salida="  "),
           "timeout": Falso("gemini", False, demora=0.5),
           "no_disponible": Falso("gemini", False, disp=False)}[caso]
    bien = Falso("ollama", True)
    c, _ = hacer(tmp_path, [mal, bien], engine, cadenas={"general": ["gemini", "ollama"]}, timeout=0.05)
    r = c.completar(MENSAJES, etiquetas={"usuario"}, ask=si)
    assert r.proveedor == "ollama"
    esperado = {"excepcion": "excepción ValueError", "vacio": "respuesta vacía",
                "timeout": "timeout", "no_disponible": "no disponible"}[caso]
    assert r.intentos[0]["motivo"] == esperado
    assert "AIza" not in json.dumps(r.intentos) and "SECRETO" not in json.dumps(r.intentos)


def test_todos_fallan_lista_intentos(tmp_path, engine):
    c, _ = hacer(tmp_path, [Falso("ollama", True, falla=RuntimeError("x"))], engine,
                 cadenas={"general": ["ollama"]})
    with pytest.raises(ErrorProveedores) as e:
        c.completar(MENSAJES)
    assert e.value.intentos[0]["motivo"] == "excepción RuntimeError" and "SECRETO" not in str(e.value)


TARIFA = {"gemini": {"entrada": 1000.0, "salida": 1000.0}}   # USD por 1M tokens: caro a propósito


def test_costo_pide_importe_al_motor(tmp_path, engine):
    peticiones = []
    original = engine.authorize

    def espia(req, ask=None):
        peticiones.append(req)
        return original(req, ask)

    engine.authorize = espia
    ext = Falso("gemini", False)
    c, registro = hacer(tmp_path, [ext], engine, cadenas={"general": ["gemini"]}, tarifas=TARIFA)
    with pytest.raises(ErrorProveedores):            # dinero pregunta siempre; sin ask se niega
        c.completar(MENSAJES, etiquetas={"usuario"})
    assert peticiones[0].importe and peticiones[0].level == "dinero" and ext.llamadas == 0
    r = c.completar(MENSAJES, etiquetas={"usuario"}, ask=si)
    assert r.proveedor == "gemini" and r.usd > 0
    assert registro.gastado(AHORA)["dia"] == pytest.approx(r.usd)


def test_presupuesto_corte_100_salta_a_local(tmp_path, engine):
    ext, loc = Falso("gemini", False), Falso("ollama", True)
    c, registro = hacer(tmp_path, [ext, loc], engine, cadenas={"general": ["gemini", "ollama"]},
                        tarifas=TARIFA, presupuesto={"dia": 1.0})
    registro.registrar("gemini", 0, 0, 1.0, "h", AHORA)      # llegó al 100 %
    r = c.completar(MENSAJES, etiquetas={"usuario"}, ask=si)
    assert r.proveedor == "ollama" and ext.llamadas == 0
    assert r.intentos[0]["motivo"] == "presupuesto agotado"


def test_presupuesto_no_deja_pasar_un_gasto_que_lo_excede(tmp_path, engine):
    ext = Falso("gemini", False)
    c, registro = hacer(tmp_path, [ext], engine, cadenas={"general": ["gemini"]},
                        tarifas=TARIFA, presupuesto={"dia": 0.5})
    with pytest.raises(ErrorProveedores) as e:               # estimado ~0.5 USD de salida + entrada > tope
        c.completar(MENSAJES, etiquetas={"usuario"}, ask=si)
    assert e.value.intentos[0]["motivo"] == "presupuesto agotado" and ext.llamadas == 0


def test_aviso_al_80(tmp_path, engine):
    c, registro = hacer(tmp_path, [Falso("ollama", True)], engine, cadenas={"general": ["ollama"]},
                        presupuesto={"dia": 1.0, "mes": 100.0})
    assert c.completar(MENSAJES).avisos == []
    registro.registrar("gemini", 0, 0, 0.85, "h", AHORA)
    r = c.completar(MENSAJES)
    assert len(r.avisos) == 1 and "día" in r.avisos[0] and "85%" in r.avisos[0]


def test_registro_sin_contenido_ni_claves(tmp_path, engine, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaCLAVE-QUE-NO-DEBE-SALIR")
    c, registro = hacer(tmp_path, [Falso("ollama", True)], engine, cadenas={"general": ["ollama"]})
    r = c.completar(MENSAJES)
    contenido = (tmp_path / "gastos.jsonl").read_text(encoding="utf-8")
    dato = json.loads(contenido)
    assert set(dato) == {"fecha", "proveedor", "tokens_in", "tokens_out", "usd", "hash", "externo"}
    assert "SECRETO" not in contenido and "AIza" not in contenido and "respuesta" not in contenido
    assert dato["hash"] == capa.hash_prompt(MENSAJES) and dato["usd"] == 0.0
    assert "SECRETO" not in repr(r) and "respuesta" not in repr(r)


def test_ruta_por_defecto_va_a_tmp(tmp_path, engine):
    from core import paths

    c = Capa([Falso("ollama", True)], {"cadenas": {"general": ["ollama"]}}, engine)
    c.completar(MENSAJES)
    assert paths.SPEND_FILE.exists() and str(tmp_path) in str(paths.SPEND_FILE)


def test_tope_mensual_por_defecto_5_usd_con_aviso_al_80(tmp_path, engine):
    c, registro = hacer(tmp_path, [Falso("ollama", True)], engine, cadenas={"general": ["ollama"]})
    assert capa.CONFIG_BASE["presupuesto"]["mes"] == 5.0 and c._limites() == {"mes": 5.0}
    registro.registrar("gemini", 0, 0, 3.9, "h", AHORA)               # 78 %: sin aviso
    assert c.completar(MENSAJES).avisos == []
    registro.registrar("gemini", 0, 0, 0.2, "h", AHORA)               # 4.1 de 5 = 82 %: avisa
    r = c.completar(MENSAJES)
    assert len(r.avisos) == 1 and "mes" in r.avisos[0] and "82%" in r.avisos[0]


def test_tope_mensual_por_defecto_corta_a_los_5_usd(tmp_path, engine):
    ext, loc = Falso("gemini", False), Falso("ollama", True)
    c, registro = hacer(tmp_path, [ext, loc], engine, cadenas={"general": ["gemini", "ollama"]}, tarifas=TARIFA)
    registro.registrar("gemini", 0, 0, 5.0, "h", AHORA)
    r = c.completar(MENSAJES, etiquetas={"usuario"}, ask=si)
    assert r.proveedor == "ollama" and ext.llamadas == 0 and r.intentos[0]["motivo"] == "presupuesto agotado"


def test_poner_solo_el_tope_diario_no_quita_el_mensual(tmp_path, engine):
    c, _ = hacer(tmp_path, [Falso("ollama", True)], engine, presupuesto={"dia": 1.0})
    assert c._limites() == {"dia": 1.0, "mes": 5.0}
    c2, _ = hacer(tmp_path, [Falso("ollama", True)], engine, presupuesto={"mes": None})
    assert c2._limites() == {}                       # quitarlo es explícito


def test_tarifas_en_cero_por_defecto_no_cuestan(tmp_path, engine):
    ext = Falso("gemini", False)
    c, registro = hacer(tmp_path, [ext], engine, cadenas={"general": ["gemini"]})
    r = c.completar(MENSAJES, etiquetas={"usuario"}, ask=si)
    assert r.usd == 0.0 and registro.gastado(AHORA)["mes"] == 0.0


def test_la_configuracion_se_lee_de_settings_proveedores_2_0(tmp_path, engine):
    ajustes = {"asia_2_0": True, "proveedores_2_0": {"presupuesto": {"mes": 2.0}, "timeout": 7}}
    c = capa.crear_capa(ajustes, engine, registro=RegistroGastos(tmp_path / "g.jsonl"))
    assert c.config["timeout"] == 7 and c._limites() == {"mes": 2.0}


# ---- revisión de seguridad: hallazgos 5, 6, 7, 16, 22

def test_externo_sin_tarifa_pregunta_siempre_y_cuenta_tokens(tmp_path, engine):
    ext = Falso("gemini", False)
    preguntas = []

    def ask(pregunta, detalle):
        preguntas.append(pregunta)
        return ("sí", "texto")

    c, reg = hacer(tmp_path, [ext], engine)              # sin tarifas
    c.completar(MENSAJES, etiquetas={"turno"}, ask=ask)
    assert preguntas, "un externo sin tarifa debe preguntar como dinero"
    linea = json.loads((tmp_path / "gastos.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert linea["usd"] == 0 and linea["tokens_in"] > 0 and linea["tokens_out"] > 0
    assert reg.gastado(AHORA)["llamadas_mes"] == 1


def test_tope_opcional_de_llamadas_externas(tmp_path, engine):
    ext = Falso("gemini", False)
    c, _ = hacer(tmp_path, [ext], engine, limites_uso={"llamadas_mes": 2})
    for _ in range(2):
        c.completar(MENSAJES, etiquetas={"turno"}, ask=si)
    with pytest.raises(ErrorProveedores):
        c.completar(MENSAJES, etiquetas={"turno"}, ask=si)
    assert ext.llamadas == 2


@pytest.mark.parametrize("malo", [-10_000_000, float("nan"), float("inf"), "abc", None, -1])
def test_max_tokens_invalido_no_anula_el_importe(tmp_path, engine, malo):
    ext = Falso("gemini", False)
    preguntas = []
    c, _ = hacer(tmp_path, [ext], engine, tarifas={"gemini": {"entrada": 1000, "salida": 1000}})
    c.completar(MENSAJES, etiquetas={"turno"}, ask=lambda p, d: preguntas.append(p) or ("sí", "texto"),
                max_tokens=malo)
    assert preguntas, "con max_tokens inválido sigue habiendo pregunta de dinero"


def test_llamadas_que_fallan_se_registran_como_gasto_estimado(tmp_path, engine):
    tarifa = {"gemini": {"entrada": 1000, "salida": 1000}}
    for ext in (Falso("gemini", False, demora=0.5), Falso("gemini", False, falla=RuntimeError("x")),
                Falso("gemini", False, salida="  ")):
        destino = tmp_path / ext.__class__.__name__ / str(id(ext))
        destino.mkdir(parents=True)
        c, reg = hacer(destino, [ext], engine, tarifas=tarifa, timeout=0.1)
        with pytest.raises(ErrorProveedores):
            c.completar(MENSAJES, etiquetas={"turno"}, ask=si)
        gasto = reg.gastado(AHORA)
        assert gasto["llamadas_mes"] == 1 and gasto["mes"] > 0


def test_ollama_remoto_es_externo_y_nan_no_apaga_el_tope(tmp_path):
    assert OllamaAdaptador().local is True
    for host in ("http://localhost:11434", "127.0.0.1:11434", "http://[::1]:11434"):
        assert OllamaAdaptador(host=host).local is True
    for host in ("http://192.168.1.50:11434", "http://mi-servidor:11434", "evil.com"):
        assert OllamaAdaptador(host=host).local is False
    ruta = tmp_path / "gastos.jsonl"
    reg = RegistroGastos(ruta)
    ruta.write_text('{"fecha": "2026-11-11T10:00:00", "usd": NaN}\n'
                    '{"fecha": "2026-11-11T10:00:00", "usd": Infinity}\n'
                    '{"fecha": "2026-11-11T10:00:00", "usd": -5}\n', encoding="utf-8")
    reg.registrar("gemini", 10, 10, 999.0, "h", AHORA, externo=True)
    total = reg.gastado(AHORA)
    assert total["mes"] == 999.0
    c = Capa([Falso("gemini", False)], {}, None, reg, reloj=lambda: AHORA)
    assert c._excede() is True
