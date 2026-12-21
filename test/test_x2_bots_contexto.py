"""Bots: contexto preciso, crítico que debe encontrar un problema real o justificar, y OpenRouter :free por bot."""
from types import SimpleNamespace

from core.x2 import bots_reunion as br

ON = {"asia_2_x": True}


def test_el_contexto_dice_una_persona_en_windows_sin_usuarios():
    assert "UNA persona" in br.CONTEXTO_BOTS and "Windows" in br.CONTEXTO_BOTS and "no es un producto con usuarios" in br.CONTEXTO_BOTS
    bot = br.ejemplos()[0]
    sistema = br._mensajes(bot, "tema", [])[0]["content"]
    assert br.CONTEXTO_BOTS in sistema
    cierre = []
    br.cerrar(SimpleNamespace(completar=lambda m, **k: cierre.append(m) or SimpleNamespace(texto="Acuerdos: x.")), "t", [("a", "dijo algo")])
    assert br.CONTEXTO_BOTS in cierre[0][0]["content"]


def test_el_critico_debe_encontrar_un_problema_o_justificar():
    critico = next(b for b in br.ejemplos() if b.nombre == "critico")
    for frase in ("al menos UN problema real", "No encuentro problemas", "justifica", "No inventes"):
        assert frase in critico.instrucciones or frase in br.CRITICO
    assert critico.instrucciones == " ".join(br.CRITICO.split())[:600]


class Local:
    def __init__(self):
        self.llamadas = 0

    def completar(self, mensajes, **kw):
        self.llamadas += 1
        return SimpleNamespace(texto="Respuesta local completa.")


class Esc:
    def __init__(self, nivel=2):
        self.nivel, self.vistos = nivel, []

    def responder(self, tipo, texto, **kw):
        self.vistos.append((tipo, kw))
        return SimpleNamespace(texto="Respuesta de la nube completa.", nivel=self.nivel, motivo="sin tu sí")


def bot(nube):
    return br.ejemplos()[0].__class__(**{**br.ejemplos()[0].__dict__, "nube": nube})


def test_un_bot_sin_nube_solo_usa_el_local():
    local, esc = Local(), Esc()
    enr = br.Enrutador(local, esc, salida=lambda l: None)
    assert enr.para(bot(False)) is local and not esc.vistos


def test_con_nube_y_tema_normal_usa_openrouter_con_etiqueta_usuario():
    local, esc = Local(), Esc()
    enr = br.Enrutador(local, esc, salida=lambda l: None)
    r = enr.para(bot(True)).completar([{"role": "user", "content": "¿Qué es un bucle for?"}], ask=lambda p, d: ("sí", "texto"))
    assert r.texto.startswith("Respuesta de la nube") and local.llamadas == 0
    assert esc.vistos[0][0] == "conocimiento" and esc.vistos[0][1]["lo_pido"] is True


def test_lo_delicado_nunca_sale_aunque_el_bot_tenga_nube():
    local, esc, avisos = Local(), Esc(), []
    enr = br.Enrutador(local, esc, salida=avisos.append)
    r = enr.para(bot(True)).completar([{"role": "user", "content": "Me siento muy triste y solo, mi madre murió"}])
    assert r.texto.startswith("Respuesta local") and not esc.vistos and "delicado" in avisos[0]


def test_sin_tu_si_o_sin_openrouter_cae_al_local_y_avisa_una_vez():
    local, avisos = Local(), []
    enr = br.Enrutador(local, Esc(nivel=0), salida=avisos.append)
    nube = enr.para(bot(True))

    for _ in range(3):
        assert nube.completar([{"role": "user", "content": "hola"}]).texto.startswith("Respuesta local")

    assert len(avisos) == 1 and "sin tu sí" in avisos[0]
    avisos2 = []
    enr2 = br.Enrutador(local, None, salida=avisos2.append)
    assert enr2.para(bot(True)).completar([{"role": "user", "content": "hola"}]).texto.startswith("Respuesta local")
    assert "no está pedido" in avisos2[0]


def test_nube_on_off_se_guarda_aparte_y_aplica_a_los_ejemplos(tmp_path):
    archivo = tmp_path / "definiciones.json"
    assert not br.buscar(ON, "critico", archivo).nube
    assert "podrá hablar por OpenRouter" in br.poner_nube(ON, "critico", True, archivo)
    assert br.buscar(ON, "critico", archivo).nube is True
    assert "OpenRouter :free" in br.ver(ON, "critico", archivo)
    br.poner_nube(ON, "critico", False, archivo)
    assert not br.buscar(ON, "critico", archivo).nube
    assert "No hay un bot" in br.poner_nube(ON, "nadie", True, archivo)


def test_el_escalador_de_openrouter_solo_toma_ese_cliente():
    assert br.escalador_openrouter(SimpleNamespace(settings=ON), None) is None
    assert br.escalador_openrouter(SimpleNamespace(settings=ON, cliente_nivel2=[SimpleNamespace(nombre="gemini")]), None) is None
    e = br.escalador_openrouter(SimpleNamespace(settings=ON, cliente_nivel2=[SimpleNamespace(nombre="gemini"),
                                                                             SimpleNamespace(nombre="openrouter")]), None)
    assert [c.nombre for c in e.nivel2] == ["openrouter"] and e.nivel3 is None
