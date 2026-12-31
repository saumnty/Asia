"""«escribe una función …» sin archivo: el código sale en el chat; el diff, solo si nombras un archivo."""
import pytest

from core.actions.code import as_chat_code, code_for_chat
from test_confidencial import make_brain

CODE = "def factorial(n):\n    return 1 if n < 2 else n * factorial(n - 1)"


@pytest.mark.parametrize("pedido", [
    "escribe una función en Python llamada es_primo que diga si un número es primo",
    "escribe en Python una función llamada factorial",
    "¿Puedes escribirme un script que ordene una lista?",
    "genera una función para limpiar texto",
])
def test_codigo_nuevo_sin_archivo(pedido):
    assert code_for_chat(pedido)


@pytest.mark.parametrize("pedido", [
    "escribe una función factorial en utils.py", "crea el archivo nuevo con una función", "corrige a.py",
    "arregla los bugs de la función de brain", "cambia el cerebro",
])
def test_con_archivo_o_para_corregir_sigue_con_diff(pedido):
    assert not code_for_chat(pedido)


@pytest.mark.parametrize("respuesta", [
    f"```python\n{CODE}\n```\n\nListo.", f"```\n{CODE}\n```\n\nListo.", CODE,
    f"FILE_PATH:\nx.py\n\nCODE:\n{CODE}\n\nEXPLANATION:\nListo.",
])
def test_siempre_en_un_bloque_python(respuesta):
    shown = as_chat_code(respuesta)

    assert f"```python\n{CODE}\n```" in shown and "FILE_PATH" not in shown


def test_brain_no_propone_ningun_cambio(monkeypatch):
    brain = make_brain()
    brain.provider_router.ask = lambda prompt, **kwargs: f"```python\n{CODE}\n```"
    brain.tool_registry = None              # ni lee el proyecto ni propone: no se toca ninguna herramienta
    brain.intent_engine.detect = lambda text, **kwargs: {"action": "generate_code", "params": {"request": text}}

    answer = brain.process("escribe en Python una función llamada factorial")

    assert answer == f"```python\n{CODE}\n```"
