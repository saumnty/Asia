"""Transporte HTTP de la búsqueda web: el único sitio que abre una conexión.

Transporte (el real) usa urllib, con tope de bytes y de tiempo. Nunca sigue una
redirección (R7): devuelve el 3xx con su destino, y quien quiera seguirlo revisa
antes la dirección, el permiso y robots.txt (core/web/descarga.py). Así tampoco
viaja ninguna clave a otro sitio. Las pruebas solo lo usan contra un servidor de
esta máquina; para lo demás inyectan TransporteGrabado, que responde desde un diccionario y anota lo
que se le pidió.

Los errores (ErrorTransporte) nunca llevan cabeceras ni parámetros: solo el
servidor y el tipo de fallo, para que una clave no acabe en un mensaje.
"""
import ipaddress
import json
import socket
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import certifi

TIMEOUT = 10
MAX_BYTES = 300_000
AGENTE = "Asia/2.0 (asistente local; busqueda web)"
ESQUEMAS = ("http", "https")
NOMBRES_LOCALES = ("localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback")
SUFIJOS_LOCALES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")


class ErrorTransporte(Exception):
    """Fallo de red. El mensaje no lleva cabeceras, parámetros ni el cuerpo."""


@dataclass(frozen=True)
class Respuesta:
    status: int
    cuerpo: bytes = b""
    tipo: str = ""            # Content-Type tal cual ("text/html; charset=utf-8")
    url_final: str = ""       # la que respondió (el transporte no sigue redirecciones)
    truncada: bool = False    # el cuerpo pasaba de max_bytes
    destino: str = ""         # en un 3xx, la URL absoluta a la que manda (sin haberla pedido)

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def mime(self) -> str:
        return self.tipo.split(";")[0].strip().lower()

    @property
    def charset(self) -> str:
        for parte in self.tipo.split(";")[1:]:
            nombre, _, valor = parte.strip().partition("=")
            if nombre.lower() == "charset" and valor:
                return valor.strip("\"' ")
        return ""

    def texto(self) -> str:
        try:
            return self.cuerpo.decode(self.charset or "utf-8", errors="replace")
        except LookupError:
            return self.cuerpo.decode("utf-8", errors="replace")

    def json(self):
        """El cuerpo como JSON. ErrorTransporte si no lo es."""
        try:
            return json.loads(self.texto())
        except ValueError:
            raise ErrorTransporte("la respuesta no es JSON") from None


def con_parametros(url: str, params=None) -> str:
    """url con params añadidos a su consulta."""
    if not params:
        return url

    partes = urlsplit(url)
    consulta = parse_qsl(partes.query, keep_blank_values=True) + list(dict(params).items())
    return urlunsplit(partes._replace(query=urlencode(consulta)))


def servidor_de(url: str) -> str:
    """El nombre del servidor de una URL, en minúsculas y sin puerto ("" si no tiene)."""
    try:
        return (urlsplit(url if "://" in url else "http://" + url).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def ip_privada(texto: str) -> bool:
    """texto es una IP que no es pública: privada, loopback, link-local, reservada, multicast o sin especificar.
    Una IPv6 que envuelve una IPv4 se mira por la IPv4."""
    try:
        ip = ipaddress.ip_address((texto or "").strip("[]").split("%")[0])
    except ValueError:
        return False

    envuelta = getattr(ip, "ipv4_mapped", None) or getattr(ip, "sixtofour", None) or getattr(ip, "teredo", None)

    if envuelta:
        ip = envuelta[1] if isinstance(envuelta, tuple) else envuelta

    return not ip.is_global or ip.is_multicast


def es_ip(texto: str) -> bool:
    try:
        ipaddress.ip_address((texto or "").strip("[]").split("%")[0])
        return True
    except ValueError:
        return False


def resolver_dns(servidor: str) -> list:
    """Las IP de servidor (el resolver real; en las pruebas se inyecta otro)."""
    return sorted({info[4][0] for info in socket.getaddrinfo(servidor, None)})


def servidor_privado(servidor: str, resolver=None) -> bool:
    """servidor es de esta máquina o de la red local: por nombre, por IP o porque resuelve a una
    IP privada. Lo que no se puede resolver cuenta como privado (en la duda, no se sale)."""
    servidor = (servidor or "").lower().rstrip(".")

    if not servidor or servidor in NOMBRES_LOCALES or servidor.endswith(SUFIJOS_LOCALES):
        return True

    if es_ip(servidor):
        return ip_privada(servidor)

    # Formas raras de escribir una IP ("2130706433", "0x7f.1", "127.1"): el sistema las aceptaría.
    if all(parte.isdigit() or parte.lower().startswith("0x") for parte in servidor.split(".")):
        return True

    try:
        direcciones = list((resolver or resolver_dns)(servidor))
    except Exception:
        return True

    return not direcciones or any(ip_privada(ip) for ip in direcciones)


def contexto_tls() -> ssl.SSLContext:
    """Verificación TLS completa (certificado y nombre) con las raíces de certifi: el almacén de Windows puede
    tener caducada una raíz que la web todavía manda ("certificate has expired")."""
    return ssl.create_default_context(cafile=certifi.where())


class _SinRedirecciones(urllib.request.HTTPRedirectHandler):
    """urllib no sigue ninguna redirección: el 3xx sale como HTTPError y llega a quien pidió."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _es_bucle_local(servidor) -> bool:
    texto = str(servidor or "").strip("[]").lower()

    if texto == "localhost":
        return True

    try:
        return ipaddress.ip_address(texto.split("%")[0]).is_loopback
    except ValueError:
        return False


class Transporte:
    """El transporte real (urllib). Nunca se usa en las pruebas."""

    real = True

    def __init__(self, agente: str = AGENTE):
        self.agente = agente

    def get(self, url, params=None, headers=None, timeout=TIMEOUT, max_bytes=MAX_BYTES) -> Respuesta:
        completa = con_parametros(url, params)
        servidor = servidor_de(completa)

        if urlsplit(completa).scheme.lower() not in ESQUEMAS or not servidor:
            raise ErrorTransporte("solo http y https")

        cabeceras = {"User-Agent": self.agente, **(headers or {})}
        manejadores = [_SinRedirecciones(), urllib.request.HTTPSHandler(context=contexto_tls())]

        # Un servidor de esta misma máquina (SearXNG de Duet) nunca pasa por el proxy del sistema ni de HTTP_PROXY.
        if _es_bucle_local(servidor):
            manejadores.append(urllib.request.ProxyHandler({}))

        abridor = urllib.request.build_opener(*manejadores)

        try:
            with abridor.open(urllib.request.Request(completa, headers=cabeceras), timeout=timeout) as r:
                return self._respuesta(r, r.status, max_bytes, completa)
        except urllib.error.HTTPError as error:
            return self._respuesta(error, error.code, max_bytes, completa)
        except ErrorTransporte:
            raise
        except Exception as error:
            # Solo el servidor y la clase del error: str(error) podría llevar la URL con su consulta.
            raise ErrorTransporte(f"{servidor}: {type(error).__name__}") from None

    @staticmethod
    def _respuesta(r, status, max_bytes, pedida) -> Respuesta:
        cuerpo = r.read(max_bytes + 1)
        cabeceras = getattr(r, "headers", None)
        tipo = cabeceras.get("Content-Type", "") if cabeceras is not None else ""
        destino = ""

        if 300 <= status < 400 and cabeceras is not None and cabeceras.get("Location"):
            try:
                destino = urljoin(pedida, cabeceras.get("Location").strip())
            except ValueError:
                destino = ""

        return Respuesta(status, cuerpo[:max_bytes], tipo or "", getattr(r, "url", "") or pedida,
                         len(cuerpo) > max_bytes, destino)


class TransporteGrabado:
    """Responde desde un diccionario {url: respuesta}; lo que no está, 404. Para pruebas y simulaciones.

    La clave es la URL completa (con su consulta) o, si no está, la URL sin consulta. El valor puede
    ser una Respuesta, bytes o str (200, text/html), un dict o una lista (200, JSON), una tupla
    (status, cuerpo[, tipo[, url_final]]), una excepción (se lanza) o una función(url, params, headers).
    Cada petición queda en llamadas: {"url", "params", "headers", "timeout", "max_bytes"}.
    """

    real = False

    def __init__(self, respuestas=None):
        self.respuestas = dict(respuestas or {})
        self.llamadas = []

    def get(self, url, params=None, headers=None, timeout=TIMEOUT, max_bytes=MAX_BYTES) -> Respuesta:
        completa = con_parametros(url, params)
        self.llamadas.append({"url": completa, "params": dict(params or {}), "headers": dict(headers or {}),
                              "timeout": timeout, "max_bytes": max_bytes})
        valor = self.respuestas.get(completa, self.respuestas.get(url, self.respuestas.get(completa.split("?")[0])))

        if callable(valor) and not isinstance(valor, type):
            valor = valor(completa, dict(params or {}), dict(headers or {}))

        if isinstance(valor, BaseException) or (isinstance(valor, type) and issubclass(valor, BaseException)):
            raise valor

        respuesta = self._respuesta(valor, completa)
        cortada = len(respuesta.cuerpo) > max_bytes
        return Respuesta(respuesta.status, respuesta.cuerpo[:max_bytes], respuesta.tipo,
                         respuesta.url_final or completa, respuesta.truncada or cortada, respuesta.destino)

    @staticmethod
    def _respuesta(valor, url) -> Respuesta:
        if valor is None:
            return Respuesta(404, b"", "text/plain", url)
        if isinstance(valor, Respuesta):
            return valor
        if isinstance(valor, (dict, list)):
            return Respuesta(200, json.dumps(valor, ensure_ascii=False).encode("utf-8"), "application/json", url)
        if isinstance(valor, tuple):
            status, cuerpo, *resto = valor
            cuerpo = cuerpo.encode("utf-8") if isinstance(cuerpo, str) else cuerpo
            return Respuesta(status, cuerpo, resto[0] if resto else "text/html; charset=utf-8",
                             resto[1] if len(resto) > 1 else url)
        cuerpo = valor.encode("utf-8") if isinstance(valor, str) else bytes(valor)
        return Respuesta(200, cuerpo, "text/html; charset=utf-8", url)

    def urls(self) -> list:
        return [llamada["url"] for llamada in self.llamadas]
