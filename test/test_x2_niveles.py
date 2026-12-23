"""2.x: proveedores por niveles. Clientes falsos; sin red ni modelos."""
import json
from types import SimpleNamespace

import pytest

from core import paths
from core.gastos.libro import LibroGastos
from core.permissions import PermissionEngine
from core.x2 import cableado, niveles, sensible
from providers.capa import GeminiAdaptador, Proveedor, RegistroGastos

ON = {"asia_2_x": True}
CLAVE = "sk-secreta-1234567890abcdef"


class Gemini(Proveedor):
    nombre, local = "gemini", False

    def __init__(self, texto="de gemini", falla=False):
        self.texto, self.falla, self.vistos = texto, falla, []

    def completar(self, mensajes, **opciones):
        self.vistos.append(mensajes[-1]["content"])

        if self.falla:
            raise OSError("sin red")

        return self.texto


class Preguntas:
    def __init__(self, *respuestas):
        self.respuestas, self.hechas = list(respuestas), []

    def __call__(self, pregunta, detalle):
        self.hechas.append((pregunta, detalle))
        return (self.respuestas.pop(0), "texto") if self.respuestas else None


def montar(tmp_path, local=lambda t: "", nivel2=None, nivel3=None, settings=ON, modo="normal", **kw):
    engine = PermissionEngine(folders=[tmp_path], mode=modo)
    registro = RegistroGastos(libro=LibroGastos(tmp_path / "gastos.jsonl"))
    return niveles.Escalador(settings, engine, local, nivel2, nivel3, registro, **kw)


def test_la_tabla_de_niveles():
    casos = [("conocimiento", ("usuario",), (1, 2)), ("charla", ("usuario",), (1,)), ("afecto", ("usuario",), (1,)),
             ("correo", ("publica",), (1,)), ("inventado", ("publica",), (1,)), ("codigo", ("usuario",), (1, 2, 3)),
             ("codigo", ("archivo",), (1, 3)), ("conocimiento", ("memoria",), (1,)), ("codigo", ("emocional",), (1,)),
             ("codigo", ("reunion", "usuario"), (1,)), ("conocimiento", (), (1,))]

    for tipo, etiquetas, esperado in casos:
        assert niveles.permitidos(tipo, etiquetas, "qué es una matriz")[0] == esperado, (tipo, etiquetas)

    assert niveles.permitidos("codigo", ("usuario",), "qué es una matriz", "local")[0] == (1,)


@pytest.mark.parametrize("texto", ["hoy me siento muy solo, ¿qué es la entropía?", "estoy triste", "tengo ansiedad"])
def test_lo_emocional_se_queda_en_local_sin_preguntar(tmp_path, texto):
    gemini, ask = Gemini(), Preguntas("sí")
    r = montar(tmp_path, nivel2=gemini).responder("conocimiento", texto, ask=ask)

    assert sensible.motivo(texto) and r.nivel == 0 and "No subo de nivel" in r.motivo
    assert not gemini.vistos and not ask.hechas


@pytest.mark.parametrize("texto", ["qué es un proceso muerto en Linux", "cómo ordeno una lista", "maté el hilo"])
def test_el_lenguaje_tecnico_no_cuenta_como_delicado(texto):
    assert sensible.motivo(texto) == ""


def test_si_el_local_responde_no_se_propone_nada(tmp_path):
    ask = Preguntas("sí")
    r = montar(tmp_path, local=lambda t: "local", nivel2=Gemini()).responder("conocimiento", "hola", ask=ask)
    assert (r.nivel, r.texto, ask.hechas) == (1, "local", [])


def test_el_local_se_reintenta_una_vez_y_luego_propone_con_vista_previa(tmp_path):
    intentos, gemini, ask = [], Gemini(), Preguntas("sí")
    e = montar(tmp_path, local=lambda t: intentos.append(t) or "no es json", nivel2=gemini)
    r = e.responder("conocimiento", "explica C:\\Users\\santy\\tesis\\notas.py", ask=ask,
                    comprobar=lambda s: s.startswith("{"))

    assert len(intentos) == 2 and r.nivel == 2 and r.texto == "de gemini"
    assert len(ask.hechas) == 1
    previa = ask.hechas[0][1]
    assert "Se enviaría" in previa and "notas.py" in previa and "santy" not in previa
    assert gemini.vistos == ["explica notas.py"]                # se envía lo mismo que se enseñó
    registro = paths.EXTERNAL_AUDIT_FILE.read_text(encoding="utf-8")
    assert json.loads(registro.splitlines()[-1])["proveedor"] == "gemini" and "notas" not in registro


def test_cada_envio_pregunta_otra_vez_y_sin_si_no_sale(tmp_path):
    gemini = Gemini()
    e = montar(tmp_path, nivel2=gemini)
    uno, dos = Preguntas("sí en esta sesión"), Preguntas("no")
    e.responder("conocimiento", "a", ask=uno, lo_pido=True)
    r = e.responder("conocimiento", "b", ask=dos, lo_pido=True)

    assert dos.hechas and "b" not in gemini.vistos and r.nivel == 0
    assert "No se envió nada" in r.motivo


def test_sin_nadie_presente_no_se_sube(tmp_path):
    gemini = Gemini()
    e = montar(tmp_path, nivel2=gemini)
    assert niveles.SIN_PERSONA in e.responder("conocimiento", "a").motivo
    e.engine.attended = False
    assert niveles.SIN_PERSONA in e.responder("conocimiento", "a", ask=Preguntas("sí")).motivo
    assert not gemini.vistos


def test_modo_confidencial_local_y_flag_apagado(tmp_path):
    gemini, ask = Gemini(), Preguntas("sí", "sí")
    assert montar(tmp_path, nivel2=gemini, modo="local").responder("conocimiento", "a", ask=ask).nivel == 0
    e = montar(tmp_path, nivel2=gemini, settings={**ON, "confidential_mode": "local"})
    assert "confidencial" in e.responder("conocimiento", "a", ask=ask).motivo
    llamadas = []
    apagado = montar(tmp_path, local=llamadas.append, nivel2=gemini, settings={})
    assert apagado.responder("conocimiento", "a", ask=ask).nivel == 0
    assert not llamadas and not gemini.vistos and not ask.hechas


def test_el_tope_de_llamadas_y_el_de_5_usd_cortan(tmp_path):
    gemini = Gemini()
    e = montar(tmp_path, nivel2=gemini, config={"limites_uso": {"llamadas_mes": 1}})
    assert e.responder("conocimiento", "a", ask=Preguntas("sí"), lo_pido=True).nivel == 2
    r = e.responder("conocimiento", "b", ask=Preguntas("sí"), lo_pido=True)
    assert r.nivel == 0 and "presupuesto" in r.motivo and gemini.vistos == ["a"]

    caro = montar(tmp_path / "caro", nivel2=gemini, config={"tarifas": {"gemini": {"entrada": 1e9, "salida": 1e9}},
                                                           "presupuesto": {"mes": 999}})
    assert caro.responder("conocimiento", "c", ask=Preguntas("sí"), lo_pido=True).nivel == 0
    assert gemini.vistos == ["a"]


def test_codigo_pasa_al_nivel_3_solo_tras_un_envio_fallido_y_con_otro_si(tmp_path):
    hechos = []
    gemini = Gemini(falla=True)
    e = montar(tmp_path, nivel2=gemini, nivel3=lambda t: hechos.append(t) or "parche")
    ask = Preguntas("sí", "sí")
    r = e.responder("codigo", "arregla el bucle", ask=ask, lo_pido=True)
    assert (r.nivel, r.texto, hechos, len(ask.hechas)) == (3, "parche", ["arregla el bucle"], 2)

    hechos.clear()
    r = e.responder("codigo", "otro", ask=Preguntas("no"), lo_pido=True)
    assert r.nivel == 0 and not hechos                          # sin «sí» al 2 no se ofrece el 3

    r = e.responder("codigo", "mira x", etiquetas=("archivo",), ask=Preguntas("sí"), lo_pido=True)
    assert r.nivel == 3 and "mira x" not in gemini.vistos      # con contenido tuyo, Gemini nunca


def test_sin_clientes_conectados_no_sale_nada(tmp_path):
    ask = Preguntas("sí")
    r = montar(tmp_path).responder("conocimiento", "a", ask=ask, lo_pido=True)
    assert niveles.SIN_CLIENTE_2 in r.motivo and not ask.hechas


def test_el_adaptador_de_gemini_filtra_secretos():
    visto = []
    adaptador = GeminiAdaptador(lambda: SimpleNamespace(complete=lambda m, **k: visto.append(m) or "ok"))
    adaptador.completar([{"role": "user", "content": f"usa {CLAVE}"}])
    assert CLAVE not in visto[0][0]["content"]


def cerebro(tmp_path, ask, **extra):
    engine = PermissionEngine(folders=[tmp_path])
    return SimpleNamespace(settings=ON, sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                           correr_con_permisos=lambda nombre, fn: fn(ask),
                           registro_2x=RegistroGastos(libro=LibroGastos(tmp_path / "g.jsonl")), **extra)


def test_los_comandos_desde_brain(tmp_path):
    brain = cerebro(tmp_path, Preguntas("sí"), chat_local_2x=lambda t: "respuesta local", cliente_nivel2=Gemini())
    assert cableado.comando(brain, "/preguntar qué es pi") == "[nivel 1: tu modelo local]\nrespuesta local"
    assert "[nivel 2: Gemini]\nde gemini" in cableado.comando(brain, "/subir qué es pi")
    assert cableado.comando(brain, "/subir") == niveles.USO
    assert cableado.comando(SimpleNamespace(settings={}), "/subir qué es pi") is None


def test_desde_brain_el_si_llega_en_el_mensaje_siguiente():
    from test_ayuda_2x import brain

    gemini = Gemini()
    b = brain(asia_2_x=True)
    b.permisos_interactivos = True
    b.cliente_nivel2, b.chat_local_2x = gemini, lambda t: ""
    pregunta = b.process("/subir qué es pi")
    assert not gemini.vistos and "qué es pi" in pregunta
    assert "[nivel 2: Gemini]" in b.process("sí") and gemini.vistos == ["qué es pi"]


@pytest.mark.parametrize("texto", [
    "estoy muy muy triste", "me puse triste ayer", "estoy de luto", "quiero matarme", "tengo miedo de morir",
    "mi pareja me pega", "le conté a mi terapeuta", "se me acabaron mis pastillas", "I feel depressed", "I'm so lonely",
    "mi PIN es 4455", "mi token es abc123", "esto es confi\u200bdencial", "ｅｓｔｏｙ triste"])
def test_frases_comunes_tambien_cuentan_como_delicado(texto):
    assert sensible.motivo(texto), texto


def test_lo_que_no_cabe_en_la_vista_previa_no_se_envia(tmp_path):
    gemini, ask = Gemini(), Preguntas("sí", "sí")
    largo = "explica esta matriz " * 100

    for tipo, lo_demas in (("conocimiento", {"nivel2": gemini}), ("codigo", {"nivel3": lambda t: "x"})):
        r = montar(tmp_path, **lo_demas).responder(tipo, largo, ask=ask, etiquetas=("usuario",) if tipo == "conocimiento"
                                                   else ("archivo",))
        assert r.nivel == 0 and niveles.MUY_LARGO in r.motivo

    assert not gemini.vistos and not ask.hechas


def test_si_el_motor_deja_pasar_sin_preguntar_no_se_envia(tmp_path):
    class Permisivo:
        mode, attended = "normal", True

        def authorize(self, request, ask):
            return SimpleNamespace(permitido=True)

    gemini = Gemini()
    registro = RegistroGastos(libro=LibroGastos(tmp_path / "g.jsonl"))
    escalador = niveles.Escalador(ON, Permisivo(), lambda t: "", gemini, registro=registro)
    r = escalador.responder("conocimiento", "qué es una matriz", ask=Preguntas("sí"))

    assert not gemini.vistos and r.nivel == 0 and "no pasó por tu «sí»" in r.motivo


def test_tu_nombre_no_sale_a_gemini_y_se_restaura_al_mostrar(tmp_path):
    from core.x2 import proveedores as pv

    gemini = Gemini(texto="Claro: el usuario puede usar pi.")
    nombres = lambda: ["Santiago"]
    ask = Preguntas("sí")
    e = montar(tmp_path, nivel2=gemini, nombres=nombres)
    r = e.responder("conocimiento", "Santiago pregunta qué es pi, dice santiago", ask=ask, lo_pido=True)
    assert gemini.vistos == ["el usuario pregunta qué es pi, dice el usuario"]
    assert "Santiago" not in ask.hechas[0][1]                       # ni siquiera en la vista previa
    assert r.nivel == 2 and r.texto == "Claro: Santiago puede usar pi."
    assert pv.sin_nombre("Santiagoo y Santiago.", ["Santiago"]) == "Santiagoo y el usuario."


def test_sin_nombres_conocidos_el_texto_no_cambia(tmp_path):
    from core.x2 import proveedores as pv

    assert pv.sin_nombre("hola Ana", []) == "hola Ana" and pv.con_nombre("el usuario", []) == "el usuario"


def test_arrancar_conecta_gemini_con_el_nombre_tapado(tmp_path, monkeypatch):
    from core.x2 import proveedores as pv

    gemini = Gemini()
    brain = SimpleNamespace(settings={"asia_2_x": True, "proveedores_2x": {"externos": ["gemini"], "nombres": ["Santy"]}},
                            memory=SimpleNamespace(load=lambda: {"nombre": "Santiago"}))
    assert cableado.niveles_2(brain, [gemini]) is True
    assert pv.nombres_del_usuario(brain) == ["Santiago", "Santy"]
    brain.cliente_nivel2.completar([{"role": "user", "content": "Santy y Santiago"}])
    assert gemini.vistos == ["el usuario y el usuario"]
    assert cableado.niveles_2(SimpleNamespace(settings={"asia_2_x": True}), []) is False


def test_el_nombre_tapado_aguanta_variantes_y_la_restauracion_no_rompe(tmp_path):
    from core.x2 import proveedores as pv

    n = ["Santy Saucedo"]
    for txt in ("Santy dijo", "Santy\nSaucedo", "Santy  Saucedo", "Sántý Saucedo", "Ｓａｎｔｙ", "San\u200bty", "notas_santy_saucedo.txt",
                "SAUCEDO escribió"):
        assert "usuario" in pv.sin_nombre(txt, n), txt
        assert not any(x in pv.sin_nombre(txt, n).lower() for x in ("santy", "saucedo", "sánt")), txt

    assert pv.sin_nombre("Santyago y Santysta", n) == "Santyago y Santysta"          # otra palabra: no se toca
    assert pv.con_nombre("hola el usuario", ["Ana\\g<0>x"]) == "hola Ana\\g<0>x"         # el nombre no es plantilla
    assert pv.con_nombre("el usuario", ["A\\"]) == "A\\"
    assert pv.con_nombre("El Usuario root", ["Ana"]) == "Ana root"


def test_un_nombre_que_ya_es_usuario_no_cuenta():
    from core.x2 import proveedores as pv

    brain = SimpleNamespace(settings={"proveedores_2x": {"nombres": ["Usuario", "el usuario", "x", "Rafa"]}},
                            memory=SimpleNamespace(load=lambda: {"nombre": "Santiago"}))
    assert pv.nombres_del_usuario(brain) == ["Santiago", "Rafa"]


# ------------------------------------------------------------------ decisión del 16-dic: sensible Y difícil va a Claude, sin preguntar
class Claude:
    def __init__(self, texto="respuesta de claude", falla=False):
        self.texto, self.falla, self.vistos = texto, falla, []

    def __call__(self, envio):
        self.vistos.append(envio)

        if self.falla:
            raise OSError("sin red")

        return self.texto


@pytest.mark.parametrize("texto", ["es confidencial: el plan de la reunión con la empresa", "cuál es mi diagnóstico de la receta",
                                   f"mi llave es {CLAVE}, ¿cómo la roto?"])
def test_sensible_y_dificil_va_a_claude_solo_con_tu_si_y_nunca_a_gemini(tmp_path, texto):
    """Desde el 21-dic: siempre pregunta, también en lo sensible."""
    gemini, claude, ask = Gemini(), Claude(), Preguntas("sí")
    r = montar(tmp_path, nivel2=gemini, nivel3=claude).responder("conocimiento", texto, ask=ask)

    assert r.nivel == 3 and r.texto == "respuesta de claude" and len(ask.hechas) == 1
    assert "sensible y difícil" in ask.hechas[0][0] and "sin secretos ni tu nombre" in ask.hechas[0][1]
    assert not gemini.vistos and len(claude.vistos) == 1
    assert CLAVE not in claude.vistos[0]                         # el filtro de secretos sigue activo


@pytest.mark.parametrize("respuesta", ["no", None])
def test_sensible_y_dificil_sin_tu_si_no_sale_nada(tmp_path, respuesta):
    claude, gemini = Claude(), Gemini()
    ask = Preguntas(respuesta) if respuesta else Preguntas()
    r = montar(tmp_path, nivel2=gemini, nivel3=claude).responder("conocimiento", "es confidencial: el plan de la reunión", ask=ask)
    assert r.nivel == 0 and not claude.vistos and not gemini.vistos and len(ask.hechas) == 1


def test_sensible_pero_facil_se_queda_en_local(tmp_path):
    claude = Claude()
    r = montar(tmp_path, local=lambda t: "lo resolvió el local", nivel3=claude).responder("conocimiento", "es confidencial: dame un tip")
    assert r.nivel == 1 and not claude.vistos


@pytest.mark.parametrize("tipo", ["afecto", "reunion", "correo", "memoria", "charla", "inventado"])
def test_los_tipos_que_no_salen_no_van_ni_a_claude(tmp_path, tipo):
    claude = Claude()
    r = montar(tmp_path, nivel3=claude).responder(tipo, "es confidencial: el plan", ask=Preguntas("sí"))
    assert r.nivel == 0 and not claude.vistos


@pytest.mark.parametrize("etiquetas", [("emocional",), ("reunion", "usuario"), ("memoria",), ("secreto",)])
def test_las_etiquetas_que_no_salen_no_van_a_claude(tmp_path, etiquetas):
    claude = Claude()
    r = montar(tmp_path, nivel3=claude).responder("conocimiento", "cuál es mi diagnóstico", etiquetas=etiquetas, ask=Preguntas("sí"))
    assert r.nivel == 0 and not claude.vistos


def test_en_modo_local_ni_a_claude(tmp_path):
    claude = Claude()
    r = montar(tmp_path, nivel3=claude, modo="local").responder("conocimiento", "es confidencial: el plan", ask=Preguntas("sí"))
    assert r.nivel == 0 and not claude.vistos


def test_sin_nadie_presente_no_sube(tmp_path):
    claude = Claude()
    r = montar(tmp_path, nivel3=claude).responder("conocimiento", "es confidencial: el plan", ask=None)
    assert r.nivel == 0 and "nadie presente" in r.motivo and not claude.vistos


def test_se_puede_quitar_la_decision(tmp_path):
    claude = Claude()
    r = montar(tmp_path, nivel3=claude, settings={**ON, "proveedores_2x": {"claude_sensible_dificil": False}}).responder(
        "conocimiento", "es confidencial: el plan", ask=Preguntas("no"))
    assert r.nivel == 0 and not claude.vistos


def test_sin_cliente_de_claude_dice_que_no_envio_nada(tmp_path):
    gemini = Gemini()
    r = montar(tmp_path, nivel2=gemini).responder("conocimiento", "es confidencial: el plan", ask=Preguntas("sí"))
    assert r.nivel == 0 and "Claude" in r.motivo and not gemini.vistos


def test_el_nombre_y_las_rutas_no_salen_hacia_claude(tmp_path):
    claude = Claude(texto="Hola Santiago, listo")
    r = montar(tmp_path, nivel3=claude, nombres=lambda: ["Santiago"]).responder(
        "conocimiento", r"es confidencial: soy Santiago y mi archivo es C:\Users\santy\secreto.txt", ask=Preguntas("sí"))
    assert "Santiago" not in claude.vistos[0] and "santy" not in claude.vistos[0]
    assert "Hola Santiago" in r.texto                              # al mostrar se restaura


def test_claude_caido_no_inventa(tmp_path):
    r = montar(tmp_path, nivel3=Claude(falla=True)).responder("conocimiento", "es confidencial: el plan", ask=Preguntas("sí"))
    assert r.nivel == 0 and "falló" in r.motivo


# ------------------------------------------------------------------ arreglos de la revisión de Opus (17-dic)
def test_lo_emocional_no_sale_ni_con_un_secreto_al_lado(tmp_path):
    claude = Claude()
    r = montar(tmp_path, nivel3=claude).responder("conocimiento", f"me siento deprimido y mi token es {CLAVE}", ask=Preguntas())
    assert r.nivel == 0 and not claude.vistos


@pytest.mark.parametrize("texto", ["me  siento triste y es confidencial", "estoy\ntriste y es confidencial", "me\tsiento triste, confidencial"])
def test_espacios_raros_no_evaden_lo_emocional(tmp_path, texto):
    claude = Claude()
    assert montar(tmp_path, nivel3=claude).responder("conocimiento", texto, ask=Preguntas()).nivel == 0 and not claude.vistos


@pytest.mark.parametrize("etiquetas", [(), ("web",), ("herramienta",), ("adjunto",), ("desconocido",), ("usuario", "web")])
def test_etiquetas_ajenas_o_vacias_no_activan_la_ruta_directa(tmp_path, etiquetas):
    claude = Claude()
    r = montar(tmp_path, nivel3=claude).responder("conocimiento", "es confidencial: el plan", etiquetas=etiquetas, ask=Preguntas("no"))
    assert not claude.vistos and r.nivel == 0


def test_el_banco_no_guarda_tu_nombre_ni_rutas(tmp_path):
    from core.x2.ejemplos import Ejemplos
    from test_x2_niveles import Gemini
    b = Ejemplos(tmp_path / "m")
    e = montar(tmp_path, nivel2=Gemini(falla=True), nivel3=Claude("Santiago, así se hace una cadena de derivadas"), ejemplos=b,
               nombres=lambda: ["Santiago"], settings=ON)
    e.responder("codigo", r"Santiago pregunta cómo derivar una función compuesta en C:\Users\santy\x.py", etiquetas=("usuario",),
                ask=Preguntas("sí", "sí"))
    guardado = (b.ruta.read_text(encoding="utf-8") if b.ruta.exists() else "") + (b.ruta_lora.read_text(encoding="utf-8") if b.ruta_lora.exists() else "")
    assert "Santiago" not in guardado and "santy" not in guardado
