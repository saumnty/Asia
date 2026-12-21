"""Brain elige el nivel por tipo de tarea en CADA manejador (core/x2/tareas.py, vía cableado.por_niveles). Simulado: manejadores y
clientes falsos, carpetas temporales; nada sale a la red."""
import inspect
import json
from types import SimpleNamespace

import pytest

from core import brain as brain_mod
from core.brain import Brain
from core.x2 import cableado, tareas
from core.x2.ejemplos import Ejemplos
from test_x2_niveles import ON, Gemini, Preguntas, cerebro


class Claude:
    nombre, local, origen = "claude-code", False, "claude-code:solo-respuesta"
    acepta_etiquetas = True

    def __init__(self, texto="respuesta de claude"):
        self.texto, self.vistos = texto, []

    def __call__(self, texto, etiquetas=None):
        self.vistos.append((texto, frozenset(etiquetas or ())))
        return self.texto


def vacio(texto, params):
    return ""


def montar(tmp_path, ask, **extra):
    return cerebro(tmp_path, ask, ejemplos_2x=Ejemplos(base=tmp_path / "maestro"), **extra)


def test_un_solo_sitio_corre_los_manejadores():
    fuente = inspect.getsource(brain_mod)
    assert fuente.count("self.HANDLERS[") == 1 and "llamar_manejador" in inspect.getsource(Brain.run_file_action)


def test_cada_manejador_de_brain_tiene_tipo_de_tarea_o_es_no_declarado():
    for accion in Brain.HANDLERS:
        assert tareas.tipo_de(accion) in tareas.niveles.TAREAS or tareas.tipo_de(accion) == tareas.NO_DECLARADO
        assert cableado.etiquetas_de_accion(accion, {}) in {("usuario",), ("usuario", "archivo"), ("memoria",)}


def test_sin_flag_corre_el_manejador_de_siempre_y_no_hay_plan(tmp_path):
    brain = SimpleNamespace(settings={})
    assert cableado.por_niveles(brain, "generate_code", "haz algo", {}, lambda: "hecho") == "hecho"
    assert not hasattr(brain, "plan_2x")


@pytest.mark.parametrize("accion,etiquetas,niveles", [
    ("remember", ("memoria",), (1,)), ("show_time", ("usuario",), (1,)), ("generate_code", ("usuario",), (1, 2, 3)),
    ("review_project", ("usuario", "archivo"), (1, 3)), ("accion_inventada", ("usuario",), (1,))])
def test_cada_manejador_deja_su_plan(tmp_path, accion, etiquetas, niveles):
    brain = montar(tmp_path, Preguntas())
    assert cableado.etiquetas_de_accion(accion, {}) == etiquetas
    assert cableado.por_niveles(brain, accion, "texto sin nada", {}, lambda: "listo") == "listo"
    assert brain.plan_2x.niveles == niveles


def test_si_el_manejador_responde_no_se_sube_nada(tmp_path):
    claude = Claude()
    brain = montar(tmp_path, Preguntas("sí"), cliente_nivel3=claude)
    assert cableado.por_niveles(brain, "generate_code", "es confidencial: haz algo", {}, lambda: "hecho") == "hecho"
    assert cableado.por_niveles(brain, "generate_code", "es confidencial: haz algo", {}, lambda: None) is None   # None = charla
    assert claude.vistos == []


def test_sensible_y_dificil_desde_un_manejador_va_a_claude_con_tu_si_y_no_se_guarda(tmp_path):
    claude, gemini, ask = Claude(), Gemini(), Preguntas("sí")
    brain = montar(tmp_path, ask, cliente_nivel3=claude, cliente_nivel2=gemini)
    texto = "es confidencial: escribe una función que ordene una lista"
    assert cableado.por_niveles(brain, "generate_code", texto, {}, lambda: "") .startswith("respuesta de claude")
    assert [v[0] for v in claude.vistos] == [texto] and claude.vistos[0][1] == {"usuario"}
    assert gemini.vistos == [] and len(ask.hechas) == 1
    assert brain.ultimo_nivel_2x == 3
    assert Ejemplos(base=tmp_path / "maestro").todos() == []            # lo sensible nunca es ejemplo


def test_lo_emocional_y_la_memoria_no_suben_desde_ningun_manejador(tmp_path):
    claude = Claude()
    brain = montar(tmp_path, Preguntas("sí"), cliente_nivel3=claude)
    assert cableado.por_niveles(brain, "generate_code", "me siento muy triste, es confidencial", {}, lambda: "") == ""
    assert cableado.por_niveles(brain, "remember", "es confidencial: mi diagnóstico", {}, lambda: "") == ""
    assert claude.vistos == []


def test_lo_que_toca_archivos_no_sube_ni_con_cliente(tmp_path):
    claude = Claude()
    brain = montar(tmp_path, Preguntas("sí"), cliente_nivel3=claude)
    assert cableado.por_niveles(brain, "review_file", "revisa mi contraseña en a.py", {"file_path": "a.py"}, lambda: "") == ""
    assert cableado.por_niveles(brain, "generate_code", "haz esto", {"file_path": "a.py"}, lambda: "") == ""
    assert claude.vistos == []


def test_sin_clientes_se_comporta_como_sin_la_jerarquia(tmp_path):
    brain = montar(tmp_path, Preguntas("sí"))
    assert cableado.por_niveles(brain, "generate_code", "es confidencial: haz algo", {}, lambda: "") == ""


def test_maestro_alumno_guarda_la_respuesta_de_claude_a_lo_no_sensible(tmp_path):
    claude = Claude("Usa sorted(lista) para ordenar.")
    ask = Preguntas("sí", "sí")
    brain = montar(tmp_path, ask, cliente_nivel2=Gemini(falla=True), cliente_nivel3=claude)
    r = cableado.por_niveles(brain, "generate_code", "escribe una función python que ordene una lista de números", {}, lambda: "")
    assert r == "Usa sorted(lista) para ordenar." and brain.ultimo_nivel_2x == 3
    filas = Ejemplos(base=tmp_path / "maestro").todos()
    assert len(filas) == 1 and filas[0]["fuente"] == "claude" and filas[0]["tipo"] == "codigo"


def test_un_brain_real_pasa_por_el_plan_y_con_el_flag_apagado_no(tmp_path, monkeypatch):
    from test_ayuda_2x import brain

    b = brain(asia_2_x=True)
    monkeypatch.setattr(b, Brain.HANDLERS["show_time"], lambda t, p: "son las 3")
    assert b.llamar_manejador("show_time", "qué hora es", {}) == "son las 3" and b.plan_2x.tipo == "ordenes"
    apagado = brain(asia_2_x=False)
    monkeypatch.setattr(apagado, Brain.HANDLERS["show_time"], lambda t, p: "son las 4")
    assert apagado.llamar_manejador("show_time", "qué hora es", {}) == "son las 4" and not hasattr(apagado, "plan_2x")


def test_lo_pegado_o_ajeno_no_sube_ni_con_texto_sensible(tmp_path):
    from core import provenance as prov

    claude = Claude()
    brain = montar(tmp_path, Preguntas("sí"), cliente_nivel3=claude)

    with prov.request_sources(prov.Fragment(prov.ADJUNTO, "es confidencial: correo ajeno")):
        assert "adjunto" in cableado.etiquetas_de_accion("generate_code", {})
        assert cableado.por_niveles(brain, "generate_code", "es confidencial: correo ajeno", {}, lambda: "") == ""

    assert claude.vistos == []


def test_en_silencio_o_reunion_no_sube(tmp_path):
    claude = Claude()
    brain = montar(tmp_path, Preguntas("sí"), cliente_nivel3=claude, silent=True)
    assert cableado.por_niveles(brain, "generate_code", "es confidencial: haz algo", {}, lambda: "") == ""
    assert claude.vistos == []


def test_lo_sensible_que_sube_avisa_en_ese_turno_que_fue_con_tu_si(tmp_path):
    brain = montar(tmp_path, Preguntas("sí"), cliente_nivel3=Claude())
    r = cableado.por_niveles(brain, "generate_code", "es confidencial: haz algo", {}, lambda: "")
    assert r.startswith("respuesta de claude") and "con tu sí" in r and "sin preguntarte" not in r

