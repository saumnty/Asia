"""R7: antes de contactar con otro sitio por una redirección, se para y se pregunta como otra descarga.

Cada salto se revisa antes de pedirlo (dirección segura, permiso y robots.txt del sitio nuevo), también al
pedir robots.txt, con tope de saltos. Transporte grabado y DNS inyectado; la única conexión de verdad es a
dos servidores de esta máquina, para ver que el transporte real no sigue nada.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from core import paths
from core.aprendizaje.aprender import REGLAS_AUTO
from core.permissions.engine import PermissionEngine
from core.web.busqueda import Resultado
from core.web.descarga import SALTOS, Descargador, DescargaNegada
from core.web.transporte import Respuesta, Transporte, TransporteGrabado

DNS = {n: ["93.184.216.34"] for n in ("a.test", "www.a.test", "b.test", "c.test")}
DNS["dentro.test"] = ["10.0.0.7"]
HTML = "<p>Hola desde la pagina.</p>"
INICIO = "https://a.test/x"


def a(destino, status=302):
    return Respuesta(status, b"", "text/plain", destino=destino)


class Preguntas:
    """Dice que sí a todo menos a los dominios de `no`."""

    def __init__(self, no=()):
        self.no, self.hechas = no, []

    def __call__(self, pregunta, detalle):
        self.hechas.append((pregunta, detalle))
        return ("no" if any(dominio in pregunta for dominio in self.no) else "sí"), "texto"


def montar(tmp_path, respuestas, ask=None, **motor):
    resueltos = []

    def resolver(servidor):
        resueltos.append(servidor)
        return DNS[servidor]

    t = TransporteGrabado(respuestas)
    engine = PermissionEngine(folders=[tmp_path], **motor)
    return Descargador(engine, t, resolver=resolver, ask=ask or Preguntas()), t, resueltos


def pedir(d, url=INICIO):
    return d.descargar_url(url, [Resultado("t", url, "", "", "wikipedia")])


def hacia(transporte, sitio):
    return [u for u in transporte.urls() if u.split("/")[2] == sitio]


def test_otro_sitio_se_pregunta_y_su_robots_se_mira_antes_de_pedir_la_pagina(tmp_path):
    ask = Preguntas()
    d, t, _ = montar(tmp_path, {INICIO: a("https://b.test/y"), "https://b.test/y": HTML}, ask)
    pagina = pedir(d)

    assert (pagina.url, pagina.dominio) == ("https://b.test/y", "b.test")
    assert [p for p, _ in ask.hechas] == ["Esto no se puede deshacer. ¿Descargo a.test?",
                                          "Esto no se puede deshacer. ¿Descargo b.test?"]
    assert ask.hechas[1][1] == f"{INICIO} redirige a https://b.test/y"
    assert t.urls() == ["https://a.test/robots.txt", INICIO, "https://b.test/robots.txt", "https://b.test/y"]


def test_con_no_no_sale_nada_hacia_el_otro_sitio(tmp_path):
    d, t, _ = montar(tmp_path, {INICIO: a("https://b.test/y"), "https://b.test/y": HTML}, Preguntas(no=("b.test",)))

    with pytest.raises(DescargaNegada, match="redirige a otro sitio .b.test.: sin permiso"):
        pedir(d)

    assert hacia(t, "b.test") == []


def test_sin_nadie_presente_es_un_no_aunque_el_modo_autonomo_deje_libre_descargar(tmp_path):
    d, t, resueltos = montar(tmp_path, {INICIO: a("https://b.test/y"), "https://b.test/y": HTML},
                             attended=False, rules=list(REGLAS_AUTO))

    with pytest.raises(DescargaNegada, match="no hay nadie"):
        pedir(d)

    assert hacia(t, "b.test") == [] and "b.test" not in resueltos      # ni siquiera su nombre
    registro = json.loads(paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8").splitlines()[-1])
    assert (registro["decision"], registro["regla"], registro["parametros"]["objetivo"]) == \
        ("negar", "desatendido", "b.test")


def test_en_modo_local_un_salto_no_sale(tmp_path):
    d, t, resueltos = montar(tmp_path, {}, mode="local")

    with pytest.raises(DescargaNegada, match="modo local"):
        d._salto(INICIO, "https://b.test/y", None, robots=True)

    assert t.llamadas == [] and resueltos == []


@pytest.mark.parametrize("destino", ["https://www.a.test/uno", "/uno", "uno"])
def test_con_y_sin_www_y_las_rutas_relativas_son_el_mismo_sitio(tmp_path, destino):
    ask = Preguntas()
    d, _, _ = montar(tmp_path, {INICIO: a(destino, 301), "https://www.a.test/uno": HTML,
                                "https://a.test/uno": HTML}, ask)

    assert pedir(d).url.endswith("/uno") and len(ask.hechas) == 1


def test_en_el_mismo_sitio_robots_vale_para_el_destino(tmp_path):
    d, t, _ = montar(tmp_path, {"https://a.test/robots.txt": (200, "User-agent: *\nDisallow: /privado/\n",
                                                              "text/plain"),
                                INICIO: a("/privado/y"), "https://a.test/privado/y": HTML})

    with pytest.raises(DescargaNegada, match="robots.txt del destino"):
        pedir(d)

    assert "https://a.test/privado/y" not in t.urls()


def test_robots_del_sitio_nuevo_que_prohibe(tmp_path):
    d, t, _ = montar(tmp_path, {INICIO: a("https://b.test/y"), "https://b.test/y": HTML,
                                "https://b.test/robots.txt": (200, "User-agent: *\nDisallow: /\n", "text/plain")})

    with pytest.raises(DescargaNegada, match="robots.txt del destino"):
        pedir(d)

    assert hacia(t, "b.test") == ["https://b.test/robots.txt"]


def test_cada_salto_se_pregunta_y_un_no_a_medias_para_ahi(tmp_path):
    ask = Preguntas(no=("c.test",))
    d, t, _ = montar(tmp_path, {INICIO: a("https://b.test/y"), "https://b.test/y": a("https://c.test/z"),
                                "https://c.test/z": HTML}, ask)

    with pytest.raises(DescargaNegada, match="c.test"):
        pedir(d)

    assert len(ask.hechas) == 3 and hacia(t, "c.test") == []


@pytest.mark.parametrize("destino, motivo", [
    ("http://a.test/x", "otro esquema"), ("ftp://a.test/x", "otro esquema"), ("", "sin destino"),
    ("https://127.0.0.1/x", "privada"), ("https://router.local/x", "privada"),
    ("https://u:c@b.test/x", "credenciales"), ("https://b.test:8443/x", "puerto"),
    ("https://[mal/x", "mal formada"),
])
def test_destinos_que_no_se_piden_ni_se_preguntan(tmp_path, destino, motivo):
    ask = Preguntas()
    d, t, _ = montar(tmp_path, {INICIO: a(destino)}, ask)

    with pytest.raises(DescargaNegada, match=motivo):
        pedir(d)

    assert t.urls() == ["https://a.test/robots.txt", INICIO] and len(ask.hechas) == 1


def test_con_no_ni_siquiera_se_resuelve_el_nombre_del_sitio_nuevo(tmp_path):
    d, _, resueltos = montar(tmp_path, {INICIO: a("https://b.test/y")}, Preguntas(no=("b.test",)))

    with pytest.raises(DescargaNegada, match="sin permiso"):
        pedir(d)

    assert "b.test" not in resueltos


def test_un_destino_que_resuelve_a_una_privada_no_se_pide_aunque_digas_que_si(tmp_path):
    ask = Preguntas()
    d, t, resueltos = montar(tmp_path, {INICIO: a("https://dentro.test/x")}, ask)

    with pytest.raises(DescargaNegada, match="privada"):
        pedir(d)

    assert len(ask.hechas) == 2 and "dentro.test" in resueltos and hacia(t, "dentro.test") == []


def test_tope_de_saltos(tmp_path):
    vueltas = {INICIO: a("/1"), **{f"https://a.test/{i}": a(f"/{i + 1}") for i in range(1, 20)}}
    d, t, _ = montar(tmp_path, vueltas)

    with pytest.raises(DescargaNegada, match=f"más de {SALTOS} redirecciones"):
        pedir(d)

    assert len(t.urls()) == 1 + 1 + SALTOS          # robots, la primera y los saltos


def test_justo_el_tope_si_llega(tmp_path):
    cadena = {INICIO: a("/1"), **{f"https://a.test/{i}": a(f"/{i + 1}") for i in range(1, SALTOS)},
              f"https://a.test/{SALTOS}": HTML}
    d, _, _ = montar(tmp_path, cadena)

    assert pedir(d).url == f"https://a.test/{SALTOS}"


# ------------------------------------------------------------ robots.txt también redirige

ROBOTS = "https://a.test/robots.txt"


def test_robots_que_redirige_a_otro_sitio_se_pregunta(tmp_path):
    ask = Preguntas()
    d, t, _ = montar(tmp_path, {ROBOTS: a("https://b.test/robots.txt"), INICIO: HTML,
                                "https://b.test/robots.txt": (200, "User-agent: *\nAllow: /\n", "text/plain")}, ask)

    assert pedir(d).url == INICIO
    assert ask.hechas[1][1] == f"{ROBOTS} redirige a https://b.test/robots.txt"
    assert t.urls() == [ROBOTS, "https://b.test/robots.txt", INICIO]


def test_robots_que_redirige_y_dices_que_no(tmp_path):
    ask = Preguntas(no=("b.test",))
    d, t, _ = montar(tmp_path, {ROBOTS: a("https://b.test/robots.txt"), INICIO: HTML}, ask)

    with pytest.raises(DescargaNegada, match="no puedo leer robots.txt"):
        pedir(d)

    assert t.urls() == [ROBOTS]                     # ni el otro sitio ni la página
    ask.no = ()                                     # un "no" no se recuerda como respuesta de robots
    with pytest.raises(DescargaNegada):
        pedir(d, "https://a.test/robots-otra-vez")
    assert len(ask.hechas) == 4


def test_robots_que_redirige_sin_nadie_presente(tmp_path):
    d, t, _ = montar(tmp_path, {ROBOTS: a("https://b.test/robots.txt"), INICIO: HTML},
                     attended=False, rules=list(REGLAS_AUTO))

    with pytest.raises(DescargaNegada, match="no hay nadie"):
        pedir(d)

    assert t.urls() == [ROBOTS]


@pytest.mark.parametrize("respuesta", [a(""), a("/robots.txt")])
def test_un_robots_que_no_llega_a_ningun_sitio_no_permite_la_pagina(tmp_path, respuesta):
    d, t, _ = montar(tmp_path, {ROBOTS: respuesta, INICIO: HTML})

    with pytest.raises(DescargaNegada, match="robots.txt"):
        pedir(d)

    assert INICIO not in t.urls()


# ------------------------------------------------------------ el transporte de verdad, en esta máquina

def servidor(atender):
    vistas = []

    class Manejador(BaseHTTPRequestHandler):
        def do_GET(self):
            vistas.append((self.path, dict(self.headers)))
            status, cabeceras = atender(self.path)
            self.send_response(status)
            for nombre, valor in cabeceras.items():
                self.send_header(nombre, valor)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, vistas


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_el_transporte_real_no_contacta_con_el_destino(status, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    otro, en_otro = servidor(lambda ruta: (200, {}))
    destino = f"http://127.0.0.1:{otro.server_address[1]}/robo"
    primero, en_primero = servidor(lambda ruta: (status, {"Location": destino}))

    try:
        respuesta = Transporte().get(f"http://127.0.0.1:{primero.server_address[1]}/x",
                                     headers={"X-Subscription-Token": "BSA-FALSA"}, timeout=5)
    finally:
        for s in (primero, otro):
            s.shutdown()
            s.server_close()

    assert (respuesta.status, respuesta.destino) == (status, destino)
    assert len(en_primero) == 1 and en_otro == []
