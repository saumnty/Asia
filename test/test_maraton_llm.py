

import pytest

from core.maraton import Context, Edit, Marathon
from core.maraton import llm

# B1.2: las pruebas de M preguntan cada vez; este ask falso dice sí SOLO a ejecutar pruebas (lo demás, sin respuesta).
SI_PRUEBAS = lambda pregunta, detalle="": ("sí", "texto") if "Pregunto cada vez." in pregunta else None

RESPUESTA = """Aquí va:
=== ARCHIVO: calc.py ===
def suma(a, b):
    return a + b
=== FIN ===
=== ARCHIVO: test_calc.py ===
```python
from calc import suma


def test_suma():
    assert suma(1, 2) == 3
```
=== FIN ===
=== BORRAR: viejo.py ===
"""


def test_parse_files():
    edits = llm.parse_files(RESPUESTA)
    assert edits[0] == Edit("calc.py", "def suma(a, b):\n    return a + b\n")
    assert edits[1].path == "test_calc.py" and edits[1].content.startswith("from calc import suma")
    assert "```" not in edits[1].content
    assert edits[2] == Edit("viejo.py", None)


def test_parse_files_sin_bloques():
    assert llm.parse_files("No sé hacerlo.") == []
    assert llm.parse_files("") == []


def test_parse_steps():
    text = "Plan:\n1. Crear calc.py\n2) Agregar pruebas\n- Revisar\nTexto suelto"
    assert llm.parse_steps(text) == ["Crear calc.py", "Agregar pruebas", "Revisar"]
    assert len(llm.parse_steps("\n".join(f"{i}. paso" for i in range(30)))) == llm.MAX_STEPS


def test_prompt_del_constructor_lleva_paso_pistas_y_archivos():
    prompts = []
    build = llm.builder(lambda p: prompts.append(p) or RESPUESTA)
    context = Context("Hacer calc", "suma", 1, "", "", {"calc.py": "x = 1\n"}, ["Falló: assert"], 2)
    assert len(build(context)) == 3
    assert "Paso 1" in prompts[0] and "suma" in prompts[0] and "Falló: assert" in prompts[0]
    assert "--- calc.py ---\nx = 1" in prompts[0]


def test_archivos_grandes_se_recortan():
    text = llm.render_files({"a.py": "x" * 10_000, "b.py": "y" * 30_000})
    assert "(recortado)" in text and len(text) < 20_000


def test_planner_y_splitter():
    assert llm.planner(lambda p: "1. a\n2. b")("tarea") == ["a", "b"]
    split = llm.splitter(lambda p: "1. a\n2. b\n3. c\n4. d")
    assert split("paso", "E   assert 1 == 2\n") == ["a", "b", "c"]


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_m_con_el_adaptador_y_un_modelo_falso(tmp_path):
    respuestas = iter([
        "1. Crear suma con su prueba",
        "=== ARCHIVO: calc.py ===\ndef suma(a, b):\n    return a + b\n=== FIN ===\n"
        "=== ARCHIVO: test_calc.py ===\nfrom calc import suma\n\n\ndef test_suma():\n    assert suma(1, 2) == 3\n"
        "=== FIN ===\n",
    ])
    chat = lambda prompt: next(respuestas)
    m = Marathon(tmp_path / "sb", llm.builder(chat), planner=llm.planner(chat), planner_local=True, lessons_dir=tmp_path / "l", ask=SI_PRUEBAS)
    result = m.run("Calc", "Una función suma con prueba.")
    assert result.exito and result.pasos_total == 1
