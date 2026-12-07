"""El proxy de Asia por el que tiene que salir Obscura (2x_DISENO.md, 1.2, opción a).

Vive fuera del proceso del navegador y mira CADA petición: la página, sus redirecciones (el navegador vuelve a pedir y
pasa otra vez por aquí) y sus recursos. Solo deja el sitio de la URL autorizada (con o sin «www.»), http en el 80 con
GET o HEAD, o un túnel al 443. Cada nombre se resuelve una vez, tiene que ser público y se conecta a ESA dirección: un
DNS que cambie después no lleva a tu red. Topes de bytes y de conexiones. Escucha solo en 127.0.0.1.

Lo que NO puede hacer: dentro de un túnel https no ve el método, la ruta ni el nombre (no se descifra): en una IP
compartida (CDN) el navegador podría pedir otro dominio por ese túnel. Y no obliga al navegador a usarlo. Mientras no se compruebe con el binario real que no puede saltárselo (WebSocket, WebRTC, DNS propio, QUIC),
Obscura no se conecta.
"""
import select
import socket
import socketserver
import threading
import time
from urllib.parse import urlsplit

from core.web.descarga import DescargaNegada, mismo_sitio, revisar_url
from core.web.transporte import es_ip, resolver_dns

METODOS = ("GET", "HEAD")
MAX_CABECERA = 32_000
MAX_BYTES = 10 * 1024 * 1024
MAX_CONEXIONES = 100
SEGUNDOS = 30


class ProxyAsia:
    """with ProxyAsia(url) as proxy: ...proxy.direccion...  `conectar((ip, puerto), timeout=…)` se inyecta en pruebas."""

    def __init__(self, url, resolver=None, conectar=None, max_bytes=MAX_BYTES, segundos=SEGUNDOS):
        self.resolver, self.conectar = resolver or resolver_dns, conectar or socket.create_connection
        self.max_bytes, self.segundos = max_bytes, segundos
        self._ips, self._candado = {}, threading.Lock()
        self.sitio = revisar_url(url, self._resolver)
        self.negadas, self.conexiones, self.recibidos, self._limite = [], 0, 0, 0
        self._servidor = None

    def _resolver(self, servidor):
        """La primera respuesta del DNS vale para toda la vida del proxy."""
        if servidor not in self._ips:
            self._ips[servidor] = list(self.resolver(servidor))
        return self._ips[servidor]

    def decidir(self, metodo: str, objetivo: str):
        """(ip, puerto, servidor) a donde se puede conectar. DescargaNegada con el motivo si no."""
        tunel = metodo == "CONNECT"
        if not tunel and metodo not in METODOS:
            raise DescargaNegada("solo GET y HEAD")

        try:
            partes = urlsplit(f"https://{objetivo}" if tunel else objetivo)
            puerto = partes.port or (443 if tunel else 80)
        except ValueError:
            raise DescargaNegada("URL mal formada") from None

        if not tunel and partes.scheme.lower() != "http":
            raise DescargaNegada("solo http o un túnel https")
        if puerto != (443 if tunel else 80):
            raise DescargaNegada("puerto no habitual")

        with self._candado:
            servidor = revisar_url(partes.geturl(), self._resolver)
            if not mismo_sitio(servidor, self.sitio):
                raise DescargaNegada("es de otro sitio")
            self.conexiones += 1
            if self.conexiones > MAX_CONEXIONES or self.recibidos >= self.max_bytes:
                raise DescargaNegada("tope del proxy")
            ip = servidor.strip("[]") if es_ip(servidor) else self._resolver(servidor)[0]

        return ip, puerto, servidor

    # ------------------------------------------------------------ el servidor

    def __enter__(self):
        proxy = self

        class Manejador(socketserver.BaseRequestHandler):
            def handle(self):
                proxy._atender(self.request)

        class Servidor(socketserver.ThreadingTCPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass                    # un corte del navegador no es noticia, y no se imprime la URL

        self._limite = time.monotonic() + self.segundos
        self._servidor = Servidor(("127.0.0.1", 0), Manejador)
        threading.Thread(target=self._servidor.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self._limite = 0                # corta los túneles abiertos
        self._servidor.shutdown()
        self._servidor.server_close()

    @property
    def direccion(self) -> str:
        return f"http://127.0.0.1:{self._servidor.server_address[1]}"

    def entorno(self) -> dict:
        """Las variables que mandan al navegador por aquí. NO_PROXY vacío: nada queda fuera."""
        d = self.direccion
        return {"HTTP_PROXY": d, "HTTPS_PROXY": d, "ALL_PROXY": d, "NO_PROXY": ""}

    def _atender(self, cliente):
        cliente.settimeout(self.segundos)
        datos = b""
        while b"\r\n\r\n" not in datos:
            trozo = cliente.recv(4096)
            if not trozo or len(datos) + len(trozo) > MAX_CABECERA:
                return
            datos += trozo

        cabecera, resto = datos.split(b"\r\n\r\n", 1)
        lineas = cabecera.decode("latin-1").split("\r\n")
        piezas = lineas[0].split(" ")
        # Un salto de línea suelto colaría una cabecera (otro Host) al reenviar.
        if len(piezas) != 3 or piezas[2] not in ("HTTP/1.0", "HTTP/1.1") or any(
                c != "\t" and (c < " " or c == "\x7f") for linea in lineas for c in linea):
            return
        metodo, objetivo, version = piezas

        try:
            ip, puerto, servidor = self.decidir(metodo, objetivo)
        except DescargaNegada as negada:
            self.negadas.append(str(negada))
            cliente.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return

        try:
            origen = self.conectar((ip, puerto), timeout=10)
        except OSError:
            cliente.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return

        with origen:
            if metodo == "CONNECT":
                cliente.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                if resto:
                    origen.sendall(resto)
                self._pasar(cliente, origen, de_vuelta_solo=False)
            else:
                partes = urlsplit(objetivo)
                ruta = (partes.path or "/") + (f"?{partes.query}" if partes.query else "")
                # El Host sale de la URL revisada, no de lo que mande el navegador; sin cuerpo.
                fuera = ("host", "connection", "proxy-", "content-length", "transfer-encoding", "upgrade")
                resto_cabeceras = [x for x in lineas[1:] if not x.lower().startswith(fuera)]
                peticion = "\r\n".join([f"{metodo} {ruta} {version}", f"Host: {servidor}", *resto_cabeceras,
                                        "Connection: close", "", ""])
                origen.sendall(peticion.encode("latin-1"))
                self._pasar(cliente, origen, de_vuelta_solo=True)

    def _pasar(self, cliente, origen, de_vuelta_solo: bool):
        escuchar = [origen] if de_vuelta_solo else [cliente, origen]
        while time.monotonic() < self._limite and self.recibidos < self.max_bytes:
            listos, _, _ = select.select(escuchar, [], [], 0.1)
            for uno in listos:
                try:
                    trozo = uno.recv(16_384)
                    if not trozo:
                        return
                    if uno is origen:
                        with self._candado:
                            trozo = trozo[:max(0, self.max_bytes - self.recibidos)]
                            self.recibidos += len(trozo)
                    (cliente if uno is origen else origen).sendall(trozo)
                except OSError:
                    return
