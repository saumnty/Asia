"""Maestro-alumno con el cliente real de Claude (ejecutor falso): solo las respuestas a preguntas NO sensibles quedan como ejemplo."""
import json

from core import paths
from core.gastos.libro import LibroGastos
from core.permissions import PermissionEngine
from core.x2 import niveles
from core.x2.ejemplos import Ejemplos
from providers.capa import RegistroGastos
from test_x2_claude_delegado import ON, Ejecutor, cliente, sesion  # noqa: F401 (fixture)
from test_x2_niveles import Gemini, Preguntas


def escalador(tmp_path, sesion, salida, nivel2=None):
    c, ej = cliente(tmp_path, sesion, Ejecutor(salida=salida))
    e = niveles.Escalador(ON, PermissionEngine(folders=[tmp_path]), lambda t: "", nivel2, c,
                          RegistroGastos(libro=LibroGastos(tmp_path / "g.jsonl")), ejemplos=Ejemplos(base=tmp_path / "maestro"))
    return e, ej


def test_lo_no_sensible_que_responde_claude_queda_de_ejemplo(tmp_path, sesion):
    e, ej = escalador(tmp_path, sesion, "Usa sorted(lista).", Gemini(falla=True))
    r = e.responder("codigo", "cómo ordeno una lista de números en python", ask=Preguntas("sí", "sí"))
    assert r.nivel == 3 and r.texto == "Usa sorted(lista)." and len(ej.llamadas) == 1
    filas = Ejemplos(base=tmp_path / "maestro").todos()
    assert [(f["fuente"], f["tipo"], f["respuesta"]) for f in filas] == [("claude", "codigo", "Usa sorted(lista).")]


def test_lo_sensible_que_va_a_claude_con_tu_si_no_queda(tmp_path, sesion):
    e, ej = escalador(tmp_path, sesion, "Respuesta para lo reservado.")
    r = e.responder("conocimiento", "es confidencial: qué es una matriz", ask=Preguntas("sí"))
    assert r.nivel == 3 and len(ej.llamadas) == 1
    assert Ejemplos(base=tmp_path / "maestro").todos() == [] and not (tmp_path / "maestro" / "lora.jsonl").exists()


def test_un_secreto_en_la_respuesta_nunca_queda_y_un_dato_delicado_tampoco(tmp_path, sesion):
    e, _ = escalador(tmp_path, sesion, "usa la clave sk-secreta-1234567890abcdef", Gemini(falla=True))
    assert e.responder("codigo", "pregunta uno sobre python", ask=Preguntas("sí", "sí")).nivel == 3
    antes = Ejemplos(base=tmp_path / "maestro").todos()
    assert "sk-secreta" not in json.dumps(antes)
    e, _ = escalador(tmp_path, sesion, "mi diagnóstico de salud es normal", Gemini(falla=True))
    assert e.responder("codigo", "pregunta dos sobre otra cosa de python", ask=Preguntas("sí", "sí")).nivel == 3
    assert Ejemplos(base=tmp_path / "maestro").todos() == antes


def test_una_pregunta_con_tu_nombre_se_guarda_sin_el(tmp_path, sesion):
    c, _ = cliente(tmp_path, sesion, Ejecutor(salida="Claro, el usuario puede usar sorted."), nombres=lambda: ["Santiago"])
    e = niveles.Escalador(ON, PermissionEngine(folders=[tmp_path]), lambda t: "", Gemini(falla=True), c,
                          RegistroGastos(libro=LibroGastos(tmp_path / "g.jsonl")), nombres=lambda: ["Santiago"],
                          ejemplos=Ejemplos(base=tmp_path / "maestro"))
    e.responder("codigo", "Santiago pregunta cómo ordenar una lista en python", ask=Preguntas("sí", "sí"))
    guardado = (tmp_path / "maestro" / "ejemplos.jsonl").read_text(encoding="utf-8")
    assert "Santiago" not in guardado and json.loads(guardado.splitlines()[0])["fuente"] == "claude"
