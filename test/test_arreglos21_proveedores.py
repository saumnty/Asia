"""Arreglos 2.1, bloque 1: proveedores y nube (R07, R03, R21, etiqueta de Claude, Brave con clave mala, Gemini CLI cerrado)."""
import json
from types import SimpleNamespace

import pytest

from core.permissions import PermissionEngine
from core.web.busqueda import BRAVE_URL, ErrorMotor, MotorBrave
from core.web.transporte import TransporteGrabado
from core.x2 import cableado, gemini_cli as gc, niveles, openrouter_real as orr
from providers.capa import RegistroGastos

CLAVE = "sk-or-falsa-1234567890"
ENTORNO = {"OPENROUTER_API_KEY": CLAVE}
ON = {"asia_2_x": True, "proveedores_2x": {"externos": ["openrouter"]}}


def ficha(mid, contexto=1000, **extra):
    return {"id": mid, "context_length": contexto, "pricing": {"prompt": "0", "completion": "0"}, **extra}


def lista_de(*fichas):
    pedidas = []

    def pedir(url, cabeceras, timeout):
        pedidas.append(url)
        return 200, json.dumps({"data": list(fichas)}).encode()

    pedir.pedidas = pedidas
    return pedir


def chat(modelos):
    def transporte(url, cabeceras, cuerpo, timeout):
        modelos.append(json.loads(cuerpo)["model"])
        return 200, json.dumps({"model": modelos[-1], "choices": [{"message": {"content": "una matriz es una tabla"}}]}).encode()

    return transporte


@pytest.fixture(autouse=True)
def _bitacora(tmp_path, monkeypatch):
    monkeypatch.setattr("core.paths.EXTERNAL_AUDIT_FILE", tmp_path / "externos.jsonl")


def subir(tmp_path, respuesta, texto="¿qué es una matriz?", settings=ON):
    modelos, preguntas, lista = [], [], lista_de(ficha("a/charla:free"))
    proveedor = orr.ProveedorOpenRouter(settings, None, ENTORNO, chat(modelos), orr.Tope(tmp_path / "e.json"), transporte_modelos=lista)
    brain = SimpleNamespace(settings=settings, memory=SimpleNamespace(load=lambda: {}), chat_local_2x=lambda t: "",
                            registro_2x=RegistroGastos(tmp_path / "gastos.jsonl"), ejemplos_2x=None)
    assert cableado.niveles_2(brain, externos=[], openrouter=proveedor)
    motor = PermissionEngine(folders=[tmp_path], audit_path=tmp_path / "permisos.jsonl")

    def ask(pregunta, detalle):
        assert not lista.pedidas and not modelos, "nada sale antes del «sí»"
        preguntas.append((pregunta, detalle))
        return (respuesta, "texto")

    salida = niveles.comando_subir(brain, texto, motor, ask)
    return salida, preguntas, lista, modelos


def test_subir_sin_modelo_elegido_pregunta_y_solo_tras_el_si_pide_la_lista_y_envia(tmp_path):
    salida, preguntas, lista, modelos = subir(tmp_path, "sí")
    assert "una matriz es una tabla" in salida and modelos == ["a/charla:free"] and len(lista.pedidas) == 1
    assert len(preguntas) == 1


def test_un_modelo_gratis_no_pregunta_por_dinero(tmp_path):
    _, preguntas, lista, modelos = subir(tmp_path, "no")
    pregunta, detalle = preguntas[0]
    assert "0 USD" in pregunta and "openrouter" in pregunta and "lista" in pregunta
    assert "0.01" not in pregunta and "Pago" not in pregunta and "tope de este mes" not in detalle
    assert not lista.pedidas and not modelos


def test_sin_clave_dice_por_que_no_se_envio(tmp_path):
    proveedor = orr.ProveedorOpenRouter(ON, None, {}, chat([]), orr.Tope(tmp_path / "e.json"))
    escalador = niveles.Escalador(ON, PermissionEngine(folders=[tmp_path]), lambda t: "", proveedor,
                                  registro=RegistroGastos(tmp_path / "gastos.jsonl"))
    r = escalador.responder("conocimiento", "¿qué es una matriz?", ask=lambda p, d: ("sí", "texto"), lo_pido=True)
    assert r.nivel == 0 and "falta OPENROUTER_API_KEY" in r.motivo


def test_lo_emocional_con_un_secreto_no_sale_nada(tmp_path):
    salida, preguntas, lista, modelos = subir(tmp_path, "sí", "me siento triste, mi clave es sk-inventada-1234567890")
    assert "No subo de nivel" in salida and not preguntas and not lista.pedidas and not modelos


def test_solo_se_eligen_solos_los_modelos_que_conversan():
    arq = {"input_modalities": ["text"], "output_modalities": ["text"]}
    fichas = [
        ficha("x/charla:free", 10, architecture=arq, supported_parameters=["temperature", "max_tokens", "tools"],
              description="A general chat model that supports tool calling and function calling."),
        ficha("sin/datos:free", 9),
        ficha("x/toolcall-7b:free", 999999, architecture=arq),
        ficha("x/squeeze:free", 999999, description="A model specialized for prompt compression."),
        ficha("x/llama-guard:free", 999999),
        ficha("x/embed-large:free", 999999),
        ficha("x/dibuja:free", 999999, architecture={"input_modalities": ["text"], "output_modalities": ["image"]}),
        ficha("x/fijo:free", 999999, supported_parameters=["tools", "tool_choice"]),
    ]
    libres, _ = orr.modelos_gratis({}, lista_de(*fichas))
    assert libres == ["x/charla:free", "sin/datos:free"]


def test_brave_con_clave_invalida_lo_dice_sin_imprimirla():
    clave = "BSA-clave-falsa-123456"
    cuerpo = json.dumps({"error": {"code": "SUBSCRIPTION_TOKEN_INVALID", "detail": clave}}).encode()
    motor = MotorBrave(TransporteGrabado({BRAVE_URL: (422, cuerpo)}), {"BRAVE_API_KEY": clave})
    with pytest.raises(ErrorMotor) as error:
        motor.buscar("algo")
    assert "no es válida" in str(error.value) and clave not in str(error.value)


def test_la_busqueda_que_falla_no_dice_sin_resultados(tmp_path):
    from core.x2 import brave_real

    clave = "BSA-clave-falsa-123456"
    transporte = TransporteGrabado({BRAVE_URL: (422, b'{"error": {"code": "SUBSCRIPTION_TOKEN_INVALID"}}')})
    r = brave_real.buscar({"asia_2_x": True}, PermissionEngine(folders=[tmp_path], audit_path=tmp_path / "p.jsonl"), "algo publico",
                          ask=lambda p, d: ("sí", "texto"), transporte=transporte, entorno={"BRAVE_API_KEY": clave},
                          tope=brave_real.TopeBrave(tmp_path / "c.json"), etiquetas=("publica",))
    assert "no es válida" in r.motivo and clave not in r.motivo


def test_gemini_cli_queda_como_no_disponible(tmp_path):
    proveedor = gc.GeminiCli({"asia_2_x": True, "gemini_cli_2x": {"ruta": "C:/x/gemini.exe"}})
    assert not proveedor.disponible() and "AI Studio" in proveedor.motivo_no_disponible()


def test_el_script_de_openrouter_pide_un_si_para_la_lista_y_uno_por_el_envio(tmp_path):
    import importlib.util
    from pathlib import Path

    ruta = Path(__file__).resolve().parent / "manual" / "probar_openrouter_real.py"
    spec = importlib.util.spec_from_file_location("probar_or", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    pedidos = []

    def entrada(texto):
        pedidos.append(texto)
        return "si"

    modulo.main([], engine=PermissionEngine(folders=[tmp_path], audit_path=tmp_path / "p.jsonl"), transporte=chat([]),
                transporte_modelos=lista_de(ficha("a/charla:free")), entorno=ENTORNO, tope=orr.Tope(tmp_path / "e.json"), entrada=entrada)
    assert len(pedidos) == 2
