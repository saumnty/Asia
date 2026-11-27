"""OpenRouter: cliente mínimo con transporte simulado y su paso por la capa. Sin red, sin Ollama."""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from core import audit, paths
from core.permissions import PermissionEngine
from providers import capa, openrouter_provider
from providers.capa import Capa, ErrorProveedores, OpenRouterAdaptador, Proveedor, RegistroGastos
from providers.openrouter_provider import OpenRouterClient, OpenRouterError

CLAVE = "sk-or-FALSA-123456"
AHORA = datetime(2026, 11, 16, 12, 0)
MENSAJES = [{"role": "user", "content": "Explica la recursión en una frase."}]
TARIFA = {"openrouter": {"entrada": 1.0, "salida": 2.0}}


class Transporte:
    def __init__(self, estado=200, texto="La recursión se llama a sí misma.", uso=None, error=None, cuerpo=None):
        self.estado, self.error, self.llamadas = estado, error, []
        uso = {"prompt_tokens": 1000, "completion_tokens": 500, "cost": 0.0123} if uso is None else uso
        self.cuerpo = cuerpo if cuerpo is not None else json.dumps(
            {"choices": [{"message": {"content": texto}}], "usage": uso}).encode()

    def __call__(self, url, cabeceras, cuerpo, timeout):
        self.llamadas.append((url, dict(cabeceras), cuerpo, timeout))
        if self.error:
            raise self.error
        return self.estado, self.cuerpo


class Local(Proveedor):
    nombre, local = "ollama", True

    def complete(self, mensajes, **kw):
        return "respuesta local"

    def completar(self, mensajes, **kw):
        return "respuesta local"


@pytest.fixture(autouse=True)
def clave(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", CLAVE)


@pytest.fixture
def engine(tmp_path):
    return PermissionEngine(folders=[tmp_path], audit_path=tmp_path / "permisos_motor.jsonl")


def si(pregunta, detalle):
    si.preguntas.append(pregunta)
    return "sí", "texto"


si.preguntas = []


def no(pregunta, detalle):
    return "no", "texto"


def montar(tmp_path, transporte, engine, mes=5.0, **config):
    cliente = OpenRouterClient("modelo/falso", transporte)
    capa_ = Capa([Local(), OpenRouterAdaptador(cliente)],
                 {"cadenas": {"general": ["openrouter", "ollama"]}, "tarifas": TARIFA,
                  "presupuesto": {"mes": mes}, **config},
                 engine, RegistroGastos(tmp_path / "logs" / "gastos.jsonl"), reloj=lambda: AHORA)
    return capa_


def todo_lo_escrito(tmp_path):
    return "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in tmp_path.rglob("*") if f.is_file())


# ---------------------------------------------------------------- cliente

def test_cliente_envia_openai_compatible_con_la_clave_en_la_cabecera():
    t = Transporte()
    cliente = OpenRouterClient("modelo/falso", t, timeout=7)
    assert cliente.complete(MENSAJES, max_tokens=50) == "La recursión se llama a sí misma."
    url, cab, cuerpo, timeout = t.llamadas[0]
    assert url == "https://openrouter.ai/api/v1/chat/completions" and timeout == 7
    assert cab["Authorization"] == f"Bearer {CLAVE}"
    datos = json.loads(cuerpo)
    assert datos == {"model": "modelo/falso", "messages": MENSAJES, "max_tokens": 50}
    assert CLAVE not in cuerpo.decode()
    assert cliente.ultimo_uso == {"tokens_in": 1000, "tokens_out": 500, "usd": 0.0123}


def test_cliente_sin_clave_no_esta_disponible_ni_llama(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    t = Transporte()
    cliente = OpenRouterClient("m", t)
    assert not cliente.disponible() and not OpenRouterClient("", t).disponible()
    with pytest.raises(OpenRouterError):
        cliente.complete(MENSAJES)
    assert t.llamadas == []


def test_clave_no_sale_en_repr_ni_atributos():
    cliente = OpenRouterClient("m", Transporte())
    cliente.complete(MENSAJES)
    assert CLAVE not in repr(cliente) and CLAVE not in repr(vars(cliente)) and CLAVE not in repr(OpenRouterAdaptador(cliente))


@pytest.mark.parametrize("estado", [401, 429, 500, 503])
def test_error_http_no_lleva_la_clave(estado):
    cliente = OpenRouterClient("m", Transporte(estado=estado, cuerpo=f"eco {CLAVE}".encode()))
    with pytest.raises(OpenRouterError) as e:
        cliente.complete(MENSAJES)
    assert str(estado) in str(e.value) and CLAVE not in str(e.value) and CLAVE not in repr(e.value)


def test_transporte_que_falla_solo_deja_el_tipo():
    cliente = OpenRouterClient("m", Transporte(error=ConnectionError(f"Authorization: Bearer {CLAVE}")))
    with pytest.raises(OpenRouterError) as e:
        cliente.complete(MENSAJES)
    assert CLAVE not in str(e.value) and "ConnectionError" in str(e.value) and e.value.__cause__ is None
    assert e.value.__suppress_context__


@pytest.mark.parametrize("cuerpo", [b"no es json", b"{}", b'{"choices": []}', b'{"choices": [{"message": 1}]}'])
def test_respuesta_invalida(cuerpo):
    with pytest.raises(OpenRouterError):
        OpenRouterClient("m", Transporte(cuerpo=cuerpo)).complete(MENSAJES)


def test_importar_no_hace_red():
    codigo = ("import sys, providers.openrouter_provider as o, providers.capa as c; "
              "o.OpenRouterClient('m'); c.OpenRouterAdaptador(); print([m for m in sys.modules if m in ('requests','httpx')])")
    salida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True,
                            cwd=str(Path(capa.__file__).resolve().parent.parent))
    assert salida.stdout.strip() == "[]", salida.stderr


# ---------------------------------------------------------------- por la capa

def test_pasa_por_motor_filtro_bitacora_y_libro(tmp_path, engine):
    t = Transporte()
    c = montar(tmp_path, t, engine)
    mensajes = [{"role": "user", "content": f"mi clave es {CLAVE} y AIzaSyA1234567890123456789012345678901234"}]
    si.preguntas.clear()
    r = c.completar(mensajes, etiquetas={"usuario"}, ask=si)
    assert r.proveedor == "openrouter" and len(si.preguntas) == 1 and "USD" in si.preguntas[0]   # dinero: pregunta
    cuerpo = t.llamadas[0][2].decode()
    assert CLAVE not in cuerpo and "AIzaSyA" not in cuerpo and "SECRETO REDACTADO" in cuerpo          # filtro
    entradas = audit.recent_entries(limit=0)
    assert len(entradas) == 1 and entradas[0]["proveedor"] == "openrouter" and entradas[0]["modelo"] == "modelo/falso"
    assert entradas[0]["secretos_redactados"] >= 2 and entradas[0]["respuesta"] == "ok"
    assert entradas[0]["tipos"] == ["usuario"] and entradas[0]["autorizacion"] == "motor"
    gastado = c.libro.gastado()
    assert gastado["usd_mes"] == pytest.approx(0.0123) and r.usd == pytest.approx(0.0123)              # costo real
    assert (r.tokens_in, r.tokens_out) == (1000, 500)
    linea = json.loads((tmp_path / "logs" / "gastos.jsonl").read_text().splitlines()[0])
    assert linea["tokens_in"] == 1000 and linea["externo"] is True


def test_sin_cost_en_usage_usa_la_tarifa_con_tokens_reales(tmp_path, engine):
    t = Transporte(uso={"prompt_tokens": 1000, "completion_tokens": 500})
    r = montar(tmp_path, t, engine).completar(MENSAJES, etiquetas={"usuario"}, ask=si)
    assert r.usd == pytest.approx((1000 * 1.0 + 500 * 2.0) / 1_000_000)


def test_la_clave_no_aparece_en_nada_de_lo_escrito(tmp_path, engine, monkeypatch):
    monkeypatch.setattr(paths, "PERMISSIONS_AUDIT_FILE", tmp_path / "logs" / "permisos.jsonl")
    c = montar(tmp_path, Transporte(), engine)
    r = c.completar([{"role": "user", "content": f"usa {CLAVE}"}], etiquetas={"usuario"}, ask=si)
    c2 = montar(tmp_path, Transporte(estado=500, cuerpo=CLAVE.encode()), engine)
    r2 = c2.completar(MENSAJES, etiquetas={"usuario"}, ask=si)
    assert r2.proveedor == "ollama"
    escrito = todo_lo_escrito(tmp_path)
    assert CLAVE not in escrito and CLAVE not in repr(r) and CLAVE not in repr(r2) and CLAVE not in str(r2.intentos)
    assert (tmp_path / "logs" / "external_audit.jsonl").exists() and (tmp_path / "logs" / "gastos.jsonl").exists()


def test_error_de_la_capa_no_lleva_la_clave(tmp_path, engine):
    cliente = OpenRouterClient("m", Transporte(error=RuntimeError(f"fallo con {CLAVE}")))
    c = Capa([OpenRouterAdaptador(cliente)], {"cadenas": {"general": ["openrouter"]}, "tarifas": TARIFA},
             engine, RegistroGastos(tmp_path / "g.jsonl"), reloj=lambda: AHORA)
    with pytest.raises(ErrorProveedores) as e:
        c.completar(MENSAJES, etiquetas={"usuario"}, ask=si)
    assert CLAVE not in str(e.value) and CLAVE not in repr(e.value) and CLAVE not in repr(e.value.intentos)
    assert CLAVE not in todo_lo_escrito(tmp_path)


@pytest.mark.parametrize("transporte", [Transporte(estado=500), Transporte(estado=429),
                                        Transporte(error=TimeoutError("lento")),
                                        Transporte(error=OSError("red caída"))])
def test_http_o_timeout_saltan_al_respaldo(tmp_path, engine, transporte):
    r = montar(tmp_path, transporte, engine).completar(MENSAJES, etiquetas={"usuario"}, ask=si)
    assert r.proveedor == "ollama" and r.intentos[0]["proveedor"] == "openrouter"
    assert r.intentos[0]["resultado"] == "descartado"
    assert audit.recent_entries(limit=0)[0]["respuesta"] == "error"      # el intento quedó en la bitácora


def test_sin_nadie_o_con_no_se_niega_y_no_sale_nada(tmp_path, engine):
    t = Transporte()
    c = montar(tmp_path, t, engine)
    assert c.completar(MENSAJES, etiquetas={"usuario"}, ask=None).proveedor == "ollama"
    assert c.completar(MENSAJES, etiquetas={"usuario"}, ask=no).proveedor == "ollama"
    assert t.llamadas == [] and audit.recent_entries(limit=0) == []


def test_modo_local_se_niega(tmp_path):
    engine = PermissionEngine(folders=[tmp_path], mode="local", audit_path=tmp_path / "p.jsonl")
    t = Transporte()
    c = montar(tmp_path, t, engine)
    assert c.completar(MENSAJES, etiquetas={"usuario"}, ask=si).proveedor == "ollama"
    assert t.llamadas == []
    assert c._permitido(c.proveedores["openrouter"], {"usuario"}, 0.01, si) == (False, "modo local")


def test_tope_agotado_no_sale(tmp_path, engine):
    t = Transporte()
    c = montar(tmp_path, t, engine, mes=0.01)
    c.registro.registrar("gemini", 0, 0, 0.02, "h", AHORA)
    r = c.completar(MENSAJES, etiquetas={"usuario"}, ask=si)
    assert r.proveedor == "ollama" and t.llamadas == []


def test_contenido_local_o_emocional_no_sale(tmp_path, engine):
    t = Transporte()
    c = montar(tmp_path, t, engine)
    assert c.completar(MENSAJES, etiquetas={"emocional"}, ask=si).proveedor == "ollama"
    assert t.llamadas == []


def test_sin_clave_el_adaptador_no_esta_disponible(tmp_path, engine, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    t = Transporte()
    c = montar(tmp_path, t, engine)
    r = c.completar(MENSAJES, etiquetas={"usuario"}, ask=si)
    assert r.proveedor == "ollama" and r.intentos[0]["motivo"] == "no disponible" and t.llamadas == []


def test_crear_capa_arma_el_cliente_desde_la_config(tmp_path, engine):
    c = capa.crear_capa({"asia_2_0": True}, engine, config={"openrouter": {"modelo": "vendor/modelo"}},
                        registro=RegistroGastos(tmp_path / "g.jsonl"))
    cliente = c.proveedores["openrouter"]._cliente
    assert cliente.modelo == "vendor/modelo" and CLAVE not in repr(cliente)
    sin = capa.crear_capa({"asia_2_0": True}, engine, registro=RegistroGastos(tmp_path / "g.jsonl"))
    assert sin.proveedores["openrouter"]._cliente is None
