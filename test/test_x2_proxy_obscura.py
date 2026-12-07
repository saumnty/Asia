"""2.x: el proxy de Asia para Obscura revisa la página, las redirecciones y los recursos. Solo sockets locales."""
import socket
import socketserver
import threading
from urllib.parse import urlsplit

import pytest

from core.web.descarga import DescargaNegada
from core.x2.proxy_obscura import ProxyAsia

PUBLICA = lambda host: ["93.184.216.34"]
URL = "http://ejemplo.com/pagina"


class Origen(socketserver.ThreadingTCPServer):
    """El «sitio»: anota lo que recibe y manda a tu red con un 302."""
    daemon_threads = True

    def __init__(self):
        origen = self
        self.recibido = []

        class M(socketserver.BaseRequestHandler):
            def handle(self):
                origen.recibido.append(self.request.recv(4096))
                self.request.sendall(b"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1:11434/\r\n"
                                     b"Content-Length: 0\r\nConnection: close\r\n\r\n")

        super().__init__(("127.0.0.1", 0), M)
        threading.Thread(target=self.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()


@pytest.fixture
def mundo():
    origen, conectados = Origen(), []

    def conectar(destino, timeout=None):
        conectados.append(destino)
        return socket.create_connection(origen.server_address, timeout=timeout)

    yield origen, conectados, conectar
    origen.shutdown()
    origen.server_close()


def pedir(proxy, primera_linea, extra=""):
    partes = urlsplit(proxy.direccion)
    with socket.create_connection((partes.hostname, partes.port), timeout=5) as s:
        s.sendall(f"{primera_linea}\r\n{extra}\r\n".encode())
        respuesta = b""
        while True:
            trozo = s.recv(4096)
            if not trozo:
                return respuesta
            respuesta += trozo


def test_la_pagina_pasa_con_su_host_y_la_redireccion_a_tu_red_se_corta(mundo):
    origen, conectados, conectar = mundo
    with ProxyAsia(URL, resolver=PUBLICA, conectar=conectar) as proxy:
        primera = pedir(proxy, f"GET {URL} HTTP/1.1", "Host: router.local\r\nProxy-Authorization: x\r\n")
        salto = pedir(proxy, "GET http://127.0.0.1:11434/ HTTP/1.1")     # lo que haría el navegador con el 302

    assert b"302 Found" in primera and b"403" in salto
    assert conectados == [("93.184.216.34", 80)]
    assert b"Host: ejemplo.com" in origen.recibido[0] and b"router.local" not in origen.recibido[0]
    assert b"Proxy-Authorization" not in origen.recibido[0]


@pytest.mark.parametrize("linea", [
    "GET http://otro.com/x.js HTTP/1.1",             # recurso de otro sitio
    "GET http://192.168.1.1/ HTTP/1.1",
    "GET http://localhost/ HTTP/1.1",
    "GET http://ejemplo.com:8080/ HTTP/1.1",
    "POST http://ejemplo.com/ HTTP/1.1",
    "CONNECT 127.0.0.1:443 HTTP/1.1",
    "CONNECT ejemplo.com:22 HTTP/1.1",
    "CONNECT otro.com:443 HTTP/1.1",
    "GET ftp://ejemplo.com/ HTTP/1.1",
])
def test_lo_demas_no_llega_a_conectar(mundo, linea):
    _, conectados, conectar = mundo
    with ProxyAsia(URL, resolver=PUBLICA, conectar=conectar) as proxy:
        assert pedir(proxy, linea).startswith(b"HTTP/1.1 403")
        assert len(proxy.negadas) == 1
    assert conectados == []


def test_el_dns_que_cambia_no_cambia_el_destino(mundo):
    _, conectados, conectar = mundo
    respuestas = iter([["93.184.216.34"], ["127.0.0.1"], ["127.0.0.1"]])
    with ProxyAsia(URL, resolver=lambda h: next(respuestas), conectar=conectar) as proxy:
        pedir(proxy, f"GET {URL} HTTP/1.1")
        pedir(proxy, f"GET {URL} HTTP/1.1")
    assert conectados == [("93.184.216.34", 80)] * 2


def test_una_url_privada_no_abre_proxy():
    with pytest.raises(DescargaNegada):
        ProxyAsia("http://intranet.ejemplo.com/", resolver=lambda h: ["10.0.0.5"])


def test_tope_de_bytes(mundo):
    _, _, conectar = mundo
    with ProxyAsia(URL, resolver=PUBLICA, conectar=conectar, max_bytes=10) as proxy:
        assert len(pedir(proxy, f"GET {URL} HTTP/1.1")) == 10
        assert pedir(proxy, f"GET {URL} HTTP/1.1").startswith(b"HTTP/1.1 403")


def test_el_tunel_al_443_del_sitio_pasa_los_bytes(mundo):
    origen, conectados, conectar = mundo
    with ProxyAsia("https://ejemplo.com/", resolver=PUBLICA, conectar=conectar) as proxy:
        respuesta = pedir(proxy, "CONNECT ejemplo.com:443 HTTP/1.1", "\r\nsaludo")
    assert respuesta.startswith(b"HTTP/1.1 200") and b"302 Found" in respuesta
    assert conectados == [("93.184.216.34", 443)]


@pytest.mark.parametrize("linea, extra", [
    (f"GET {URL} HTTP/1.1", "X: a\nHost: otro.com\r\n"),
    (f"GET {URL} HTTP/9", ""),
])
def test_cabeceras_con_saltos_sueltos_o_version_rara_no_salen(mundo, linea, extra):
    _, conectados, conectar = mundo
    with ProxyAsia(URL, resolver=PUBLICA, conectar=conectar) as proxy:
        assert pedir(proxy, linea, extra) == b""
    assert conectados == []
