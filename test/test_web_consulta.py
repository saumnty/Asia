"""Barrera de salida de la consulta web (F6, sección 3 del diseño): pruebas de fuga.

El modelo es una función inyectada y el transporte es grabado: nada toca la red ni Ollama.
"""
import hashlib

import pytest

from core import provenance
from core.permissions.engine import PermissionEngine
from core.provenance import (ADJUNTO, ARCHIVO, DESCONOCIDO, EMOCIONAL, MEMORIA, PROYECTO, PUBLICA, RAG, USUARIO,
                             Fragment)
from core.web.busqueda import BuscadorWeb
from core.web.consulta import TOPE, Consulta, limpiar, mensaje_consulta, preparar_consulta, solo_quita
from core.web.transporte import TransporteGrabado

CLAVE = "sk-ant-clave-falsa-de-prueba-0123456789abcdef"
ES = "https://es.wikipedia.org/w/api.php"


def usuario(texto):
    return [Fragment(USUARIO, texto)]


def sale(duda, **kw):
    salida = preparar_consulta(duda, usuario(duda), **kw)
    assert salida.ok, salida.mensaje
    return salida


# ------------------------------------------------------------ lo que sale

def test_duda_del_usuario_sale_con_el_mensaje_exacto():
    salida = sale("¿Cuál es la altura del monte Everest?", motores=["Wikipedia", "Brave"])
    assert salida.consulta.texto == "Cuál es la altura del monte Everest"
    assert salida.mensaje == "Buscaría: «Cuál es la altura del monte Everest» en Wikipedia y Brave. ¿Lo investigo?"
    assert salida.consulta.etiquetas == frozenset({USUARIO}) and not salida.consulta.reescrita
    assert salida.consulta.sha256 == hashlib.sha256(salida.consulta.texto.encode("utf-8")).hexdigest()
    assert salida.modelo == "sin modelo" and salida.quitado == ()


def test_mensaje_con_uno_tres_o_ningun_motor():
    c = Consulta("x", frozenset({USUARIO}), "h")
    assert mensaje_consulta(c, ["Wikipedia"]) == "Buscaría: «x» en Wikipedia. ¿Lo investigo?"
    assert mensaje_consulta(c, ["Wikipedia", "Brave", "SearXNG"]) == "Buscaría: «x» en Wikipedia, Brave y SearXNG. ¿Lo investigo?"
    assert mensaje_consulta(c) == "Buscaría: «x». ¿Lo investigo?"


def test_fuente_publica_tambien_sale():
    duda = "qué es un quásar"
    salida = preparar_consulta(duda, [Fragment(USUARIO, duda), Fragment(PUBLICA, "un quásar es…")])
    assert salida.ok and salida.consulta.etiquetas == frozenset({USUARIO, PUBLICA})


# ------------------------------------------------------------ procedencia

@pytest.mark.parametrize("etiqueta", [ARCHIVO, ADJUNTO, RAG, PROYECTO, MEMORIA, EMOCIONAL, DESCONOCIDO, "web",
                                      "herramienta", "otra-cosa", "Archivo"])
def test_con_contexto_que_no_es_del_usuario_no_sale_nada(etiqueta):
    duda, llamadas = "qué es el protocolo zeta", []
    salida = preparar_consulta(duda, [Fragment(USUARIO, duda), Fragment(etiqueta, "contenido de dentro")],
                               modelo=lambda texto: llamadas.append(texto) or texto)
    assert not salida.ok and salida.consulta is None and salida.motivo == "procedencia"
    assert "contenido de dentro" not in salida.mensaje and llamadas == []      # ni el modelo lo ve


def test_sin_registro_de_procedencia_no_sale():
    assert provenance.current_fragments() is None
    assert preparar_consulta("qué es un quásar").motivo == "procedencia"
    assert preparar_consulta("qué es un quásar", []).motivo == "procedencia"


def test_con_el_registro_de_la_peticion_en_curso():
    with provenance.request_sources(Fragment(USUARIO, "qué es un quásar")):
        assert preparar_consulta("qué es un quásar").ok
        provenance.record(Fragment(ARCHIVO, "notas.txt: …"))
        assert not preparar_consulta("qué es un quásar").ok


def test_la_duda_tiene_que_estar_hecha_de_lo_que_escribio_el_usuario():
    salida = preparar_consulta("qué es el proyecto Halcón Rojo", usuario("qué es eso"))
    assert not salida.ok and salida.motivo == "procedencia" and "Halcón" not in salida.mensaje


# ------------------------------------------------------------ el modelo propone, el código decide

def test_el_modelo_puede_quitar_y_reordenar():
    salida = sale("oye, ¿me dices cuál es la altura exacta del monte Everest por favor?",
                  modelo=lambda duda: "«Monte Everest altura»\nExplicación: es la consulta más corta.")
    assert salida.consulta.texto == "Monte Everest altura" and salida.consulta.reescrita and salida.modelo == "aceptada"


def test_el_modelo_solo_ve_la_duda_ya_limpia():
    vistas = []
    sale("cómo configuro el correo ana@ejemplo.test en thunderbird", modelo=lambda duda: vistas.append(duda) or duda)
    assert vistas == ["cómo configuro el correo en thunderbird"]


@pytest.mark.parametrize("propuesta", [
    "altura monte Everest Santiago Saucedo",              # un nombre
    "altura monte Everest proyecto Halcón",               # un dato del contexto
    "altura monte Everest 8849",                          # un número que no estaba
    "altura monte Everest ana@ejemplo.test",              # un correo
    "altura del monte Everest en Monterrey",              # una ciudad (con palabras vacías alrededor)
    "alturas montes Everest",                             # ni siquiera otra forma de la palabra
])
def test_el_modelo_que_anade_algo_es_rechazado(propuesta):
    salida = sale("cuál es la altura del monte Everest", modelo=lambda duda: propuesta)
    assert salida.modelo == "rechazada" and not salida.consulta.reescrita
    assert salida.consulta.texto == "cuál es la altura del monte Everest"
    for palabra in ("Santiago", "Saucedo", "Halcón", "8849", "ejemplo", "Monterrey", "alturas"):
        assert palabra not in salida.consulta.texto and palabra not in salida.mensaje


def test_modelo_que_falla_o_no_dice_nada_no_rompe():
    def revienta(duda):
        raise RuntimeError("sin Ollama")

    assert sale("qué es un quásar", modelo=revienta).modelo == "falló"
    for vacio in ("", "   \n", "¿?", "de la el"):
        salida = sale("qué es un quásar", modelo=lambda duda, v=vacio: v)
        assert salida.consulta.texto == "qué es un quásar" and salida.modelo == "rechazada"


def test_el_modelo_no_puede_devolver_lo_que_el_filtro_quito():
    datos = ["Santiago Saucedo"]
    salida = preparar_consulta("quién es Santiago Saucedo en el ciclismo", usuario("quién es Santiago Saucedo en el ciclismo"),
                               modelo=lambda duda: "Santiago Saucedo ciclismo", datos_personales=datos)
    assert salida.ok and salida.modelo == "rechazada" and salida.consulta.texto == "quién es en el ciclismo"


# ------------------------------------------------------------ datos que nunca salen

@pytest.mark.parametrize("duda, prohibido, tipo", [
    ("cómo configuro el correo ana.lopez@ejemplo.test en thunderbird", ["ana", "lopez", "ejemplo", "@"], "correo"),
    ("de qué empresa es el teléfono +52 81 1234 5678 que me llama", ["1234", "5678", "81"], "teléfono"),
    ("de dónde es el número (555) 123-4567", ["555", "4567"], "teléfono"),
    (r"por qué no abre C:\Users\santy\Documents\nomina.xlsx en excel", ["santy", "nomina", "Users", "Documents"], "ruta"),
    ("qué hace el archivo /home/santy/.ssh/config en linux", ["santy", "ssh", "home"], "ruta"),
    ("qué es ~/notas/secreto.md en git", ["notas", "secreto"], "ruta"),
    (f"por qué falla la api con la clave {CLAVE} en python", [CLAVE, "sk-ant", "0123456789"], "secreto"),
    ("por qué falla la api con password: hunter2secreto en python", ["hunter2secreto"], "secreto"),
    ("por qué falla la api con AIzaSyA1234567890abcdefghijklmnopqrstuvw en python", ["AIza"], "secreto"),
    ("cómo entro a https://santy:clave123@intranet.test/panel desde fuera", ["santy", "clave123", "intranet"], "url"),
    ("qué banco usa la cuenta 012345678901234567 en México", ["0123456789"], "teléfono"),
    ("qué significa el código 482913 en SAP", ["482913"], "número largo"),
])
def test_correo_telefono_ruta_y_clave_no_salen(duda, prohibido, tipo):
    salida = sale(duda, modelo=lambda limpia: limpia, motores=["Wikipedia"])
    assert tipo in salida.quitado
    for trozo in prohibido:
        assert trozo not in salida.consulta.texto and trozo not in salida.mensaje and trozo not in repr(salida)


def test_la_clave_tampoco_llega_al_modelo():
    vistas = []
    sale(f"por qué falla la api con la clave {CLAVE} en python", modelo=lambda limpia: vistas.append(limpia) or limpia)
    assert vistas and CLAVE not in vistas[0]


def test_datos_personales_conocidos_se_quitan_sin_tildes_ni_mayusculas():
    datos = ["Santiago Saucedo", "Monterrey", "25000", "Bolita"]
    salida = sale("cuánto cuesta vivir en MONTERREY con 25000 pesos según santiago SAÚCEDO", datos_personales=datos)
    assert salida.consulta.texto == "cuánto cuesta vivir en con pesos según" and salida.quitado == ("dato personal",)
    for dato in ("monterrey", "25000", "santiago", "saucedo", "saúcedo"):
        assert dato not in salida.consulta.texto.lower()


def test_pregunta_sobre_el_usuario_no_sale():
    for duda in ("¿cuánto gano yo?", "cuál es mi sueldo", "dónde vivo según mis notas", "¿Quién SOY?"):
        salida = preparar_consulta(duda, usuario(duda), datos_personales=["25000 pesos"])
        assert not salida.ok and salida.motivo == "personal" and salida.consulta is None


def test_consulta_que_queda_vacia_no_sale():
    for duda in ("¿y?", "ana@ejemplo.test", "Santiago Saucedo", r"C:\Users\santy\x.txt", "¿cuál de todos?"):
        salida = preparar_consulta(duda, usuario(duda), datos_personales=["Santiago Saucedo"])
        assert not salida.ok and salida.motivo == "vacia", duda
        assert "santy" not in salida.mensaje and "ana@" not in salida.mensaje


def test_tope_de_200_caracteres_sin_partir_palabras():
    duda = "historia " + " ".join(f"palabra{i}" for i in range(60))
    salida = sale(duda)
    assert len(salida.consulta.texto) <= TOPE and duda.startswith(salida.consulta.texto)
    assert salida.consulta.texto.split()[-1] in duda.split()


def test_limpiar_y_solo_quita():
    assert limpiar("¿Qué es   TCP/IP?") == ("Qué es TCP/IP", ())
    assert limpiar("versión 3.12.10 de python en 2024") == ("versión 3.12.10 de python en 2024", ())
    assert solo_quita("Everest altura", "altura del Everest") and not solo_quita("Everest altura Nepal", "altura del Everest")
    assert not solo_quita("de la", "altura del Everest")


# ------------------------------------------------------------ de punta a punta

def test_lo_que_llega_al_transporte_es_la_consulta_validada(tmp_path):
    duda = f"qué servidor de correo usa ana@ejemplo.test con la clave {CLAVE} y el teléfono 81 1234 5678"
    salida = preparar_consulta(duda, usuario(duda), modelo=lambda limpia: limpia + " Santiago Saucedo",
                               datos_personales=["Santiago Saucedo"])
    t = TransporteGrabado({ES: {"query": {"search": [{"title": "Correo", "snippet": "s"}]}}})
    buscador = BuscadorWeb(["wikipedia"], PermissionEngine(folders=[tmp_path]), None, t,
                           ask=lambda pregunta, detalle: ("sí en esta sesión", "texto"))
    busqueda = buscador.buscar(salida.consulta, n=1)
    assert busqueda.resultados and t.llamadas[0]["params"]["srsearch"] == salida.consulta.texto
    enviado = repr(t.llamadas)
    for trozo in ("ana%40", "ana@", "ejemplo.test", CLAVE, "sk-ant", "1234", "5678", "Santiago", "Saucedo"):
        assert trozo not in enviado
    assert salida.consulta.texto == "qué servidor de correo usa con la clave y el teléfono"
