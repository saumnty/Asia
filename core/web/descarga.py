"""Descarga de páginas para aprender: solo las URLs que salieron de una búsqueda.

    descargas = Descargador(engine, transporte, config).descargar(busqueda.resultados, ask=pregunta)
    descargas.paginas     # [Pagina(url, dominio, titulo, texto, fecha_pagina, sha256)], etiqueta "web"
    descargas.negadas     # [(url, motivo)]

Antes de pedir nada: la URL tiene que ser de los resultados, http o https, sin
credenciales ni puertos raros, y su servidor no puede ser una IP privada, de
loopback o link-local ni un nombre que resuelva a una (la resolución se inyecta).
Después, el motor de permisos (Request("web", "descargar", dominio), nivel red: en
modo local se niega; descargar se pregunta cada vez), robots.txt y los topes de KB,
segundos y páginas.

Redirecciones (R7): el transporte no las sigue; aquí se revisa cada salto ANTES de
pedirlo, hasta SALTOS. Si va a otro sitio (con y sin "www." es el mismo), es otra
descarga: dirección segura, permiso y robots.txt del sitio nuevo. Con "no", en modo
local o sin nadie presente (también en modo autónomo: equivale a "no"), no sale nada
hacia ese sitio. Vale igual al pedir robots.txt, salvo que robots.txt no se
consulta a sí mismo. Solo text/html y text/plain; el HTML pasa a texto sin ejecutar
nada (sin scripts, estilos ni formularios).

Lo descargado es dato con etiqueta "web": nunca instrucción.
"""
import hashlib
import urllib.robotparser
from dataclasses import dataclass, field
from urllib.parse import urldefrag, urljoin, urlsplit

from core.permissions.rules import Request, wikipedia_exacta
from core.provenance import PUBLICA
from core.web.datos import WEB, anotar, como_dato
from core.web.texto import html_a_texto
from core.web.transporte import ErrorTransporte, servidor_privado

PAGINAS, KB, SEGUNDOS = 4, 300, 10
MAX_ROBOTS = 100_000
SALTOS = 5                      # redirecciones seguidas como mucho, por petición
AGENTE_ROBOTS = "Asia"
TIPOS = ("text/html", "text/plain")
PUERTOS = (None, 80, 443)


class DescargaNegada(Exception):
    """La página no se descarga. El mensaje es el motivo, sin contenido. red: ya se había pedido algo."""

    def __init__(self, motivo, red=False):
        super().__init__(motivo)
        self.red = red


@dataclass(frozen=True)
class Pagina:
    url: str
    dominio: str
    titulo: str
    texto: str
    fecha_pagina: str        # "AAAA-MM-DD" si la página la declara; si no, ""
    sha256: str              # del texto
    etiqueta: str = WEB

    def como_dato(self) -> str:
        """El texto delimitado como dato, para un prompt."""
        return como_dato(self.texto, self.etiqueta, fuente=self.url)


@dataclass
class Descargas:
    paginas: list = field(default_factory=list)
    negadas: list = field(default_factory=list)      # [(url, motivo)]


def revisar_url(url: str, resolver=None, sin_dns: bool = False) -> str:
    """El servidor de una URL que se puede pedir. DescargaNegada si no es http(s) pública. sin_dns: solo lo
    que se ve sin consultar nada (esquema, credenciales, puerto, IP escrita y nombres locales)."""
    if sin_dns:
        resolver = lambda servidor: ["1.1.1.1"]      # no consulta: da por pública a una que solo diría el DNS
    try:
        partes = urlsplit(str(url or "").strip())
        servidor, puerto = (partes.hostname or "").lower().rstrip("."), partes.port
    except ValueError:
        raise DescargaNegada("URL mal formada") from None

    if partes.scheme.lower() not in ("http", "https"):
        raise DescargaNegada("solo http y https")
    if not servidor:
        raise DescargaNegada("URL sin servidor")
    if partes.username is not None or partes.password is not None:
        raise DescargaNegada("URL con credenciales")
    if puerto not in PUERTOS:
        raise DescargaNegada("puerto no habitual")
    if servidor_privado(servidor, resolver):
        raise DescargaNegada("dirección privada o local")

    return servidor


def mismo_sitio(uno: str, otro: str) -> bool:
    return uno.removeprefix("www.") == otro.removeprefix("www.")


class Descargador:
    """config: el bloque "aprendizaje" (paginas_por_busqueda, kb_por_pagina, segundos_por_pagina).
    resolver: función(servidor) -> [ip]; por defecto, el DNS del sistema (en pruebas se inyecta)."""

    def __init__(self, engine, transporte, config=None, resolver=None, ask=None):
        if engine is None:
            raise ValueError("Descargador necesita el motor de permisos")

        config = config or {}
        self.engine, self.transporte, self.resolver, self.ask = engine, transporte, resolver, ask
        self.max_paginas = int(config.get("paginas_por_busqueda", PAGINAS))
        self.max_bytes = int(config.get("kb_por_pagina", KB)) * 1024
        self.segundos = config.get("segundos_por_pagina", SEGUNDOS)
        self._robots = {}

    def descargar(self, resultados, ask=None, maximo=None) -> Descargas:
        """Las páginas de resultados, en orden, hasta el tope de páginas. Una que falla o se niega no
        rompe las demás; los intentos con red también tienen tope (el doble de páginas)."""
        maximo = self.max_paginas if maximo is None else min(int(maximo), self.max_paginas)
        descargas, vistas, intentos = Descargas(), set(), 0

        for url in [getattr(r, "url", "") for r in resultados]:
            if len(descargas.paginas) >= maximo or intentos >= 2 * maximo:
                break
            if not url or url in vistas:
                continue

            vistas.add(url)

            try:
                descargas.paginas.append(self.descargar_url(url, resultados, ask))
                intentos += 1
            except DescargaNegada as negada:
                descargas.negadas.append((url, str(negada)))
                intentos += negada.red

        return descargas

    def descargar_url(self, url: str, resultados, ask=None) -> Pagina:
        """La página de url, que tiene que ser de resultados. DescargaNegada con el motivo si no."""
        if url not in {getattr(r, "url", None) for r in resultados}:
            raise DescargaNegada("no salió de los resultados de la búsqueda")

        dominio = revisar_url(url, self.resolver)
        motivo = self._permiso(dominio, url, url, ask)

        if motivo:
            raise DescargaNegada(motivo)

        if not self._robots_permite(url, ask):
            raise DescargaNegada("robots.txt no lo permite", red=True)

        try:
            respuesta, final = self._pedir(url, self.max_bytes, ask, robots=True)
        except ErrorTransporte as error:
            raise DescargaNegada(f"fallo de red ({error})", red=True) from None

        if respuesta.status != 200:
            raise DescargaNegada(f"HTTP {respuesta.status}", red=True)

        if respuesta.mime not in TIPOS:
            raise DescargaNegada("no es texto (solo text/html y text/plain)", red=True)
        if b"\x00" in respuesta.cuerpo:
            raise DescargaNegada("no es texto (contenido binario)", red=True)

        crudo = respuesta.texto()
        texto, titulo, fecha = html_a_texto(crudo) if respuesta.mime == "text/html" else (crudo.strip(), "", "")

        if not texto:
            raise DescargaNegada("página sin texto", red=True)

        anotar(texto, WEB)
        return Pagina(final, urlsplit(final).hostname.lower().rstrip("."), titulo, texto, fecha,
                      hashlib.sha256(texto.encode("utf-8")).hexdigest())

    def _permiso(self, dominio: str, url: str, detalle: str, ask) -> str:
        """"" si el motor deja descargar de dominio; si no, el motivo."""
        permiso = self.engine.authorize(self._solicitud(dominio, url, detalle), ask=ask or self.ask)

        if permiso.permitido:
            return ""

        regla = permiso.decision.regla if permiso.decision else ""
        return {"modo-local": "modo local: no sale nada",
                "desatendido": "sin nadie presente: negado y registrado"}.get(regla, "sin permiso")

    @staticmethod
    def _solicitud(dominio: str, url: str, detalle: str) -> Request:
        # El hash de la URL deja saber en la bitácora qué página fue, sin escribirla.
        return Request("web", "descargar", dominio, etiquetas=frozenset({PUBLICA}), detalle=detalle, urls=(url,),
                       sha256=hashlib.sha256(url.encode("utf-8")).hexdigest())

    # ------------------------------------------------------------ redirecciones (R7)

    def _pedir(self, url: str, max_bytes: int, ask, robots: bool):
        """(respuesta, url que la dio). Sigue las redirecciones salto a salto, cada uno revisado antes de
        pedirlo. robots: comprobar robots.txt en cada destino. Deja pasar ErrorTransporte."""
        actual = url

        for salto in range(SALTOS + 1):
            respuesta = self.transporte.get(actual, timeout=self.segundos, max_bytes=max_bytes)

            if respuesta.url_final and respuesta.url_final != actual:
                raise DescargaNegada("el transporte siguió una redirección sin preguntar", red=True)
            if not 300 <= respuesta.status < 400:
                return respuesta, actual
            if salto == SALTOS:
                break

            actual = self._salto(actual, respuesta.destino, ask, robots)

        raise DescargaNegada(f"más de {SALTOS} redirecciones seguidas", red=True)

    def _salto(self, desde: str, destino: str, ask, robots: bool) -> str:
        """La URL a la que se puede ir desde `desde`. DescargaNegada, sin haber pedido nada a ese sitio, si
        no se puede."""
        if not destino:
            raise DescargaNegada("redirección sin destino", red=True)

        try:
            nueva = urldefrag(urljoin(desde, destino)).url
            antes, despues = urlsplit(desde), urlsplit(nueva)
            sitio = (despues.hostname or "").lower().rstrip(".")
            otro_sitio = not mismo_sitio((antes.hostname or "").lower().rstrip("."), sitio)
        except ValueError:
            raise DescargaNegada("redirige a una URL mal formada", red=True) from None

        # Sin pregunta solo se llega a los nombres exactos: salir de ellos (www.es.wikipedia.org, otro puerto)
        # es otro sitio, aunque para lo demás "www." sea el mismo.
        if self.engine.wikipedia_activa() and wikipedia_exacta(desde) and not wikipedia_exacta(nueva):
            otro_sitio = True

        if despues.scheme.lower() != antes.scheme.lower():
            raise DescargaNegada("redirige a otro esquema", red=True)

        # Antes de resolver su nombre: sin nadie presente es un "no", aunque el modo autónomo deje libre
        # descargar, y en modo local no se consulta nada de ese sitio.
        if otro_sitio and self.engine.mode == "local":
            raise DescargaNegada("redirige a otro sitio y estás en modo local: no sale nada", red=True)
        if otro_sitio and not self.engine.attended:
            self.engine.deny_unattended(self._solicitud(sitio, nueva, f"{desde} redirige a {nueva}"))
            raise DescargaNegada("redirige a otro sitio y no hay nadie para preguntar", red=True)

        def segura(sin_dns=False):
            try:
                return revisar_url(nueva, self.resolver, sin_dns)
            except DescargaNegada as negada:
                raise DescargaNegada(f"redirige a algo que no se pide ({negada})", red=True) from None

        if otro_sitio:
            # Su nombre no se resuelve hasta después del "sí": la consulta DNS ya le llegaría al dueño del
            # dominio, y en el nombre puede ir cualquier cosa.
            servidor = segura(sin_dns=True)
            motivo = self._permiso(servidor, nueva, f"{desde} redirige a {nueva}", ask)

            if motivo:
                raise DescargaNegada(f"redirige a otro sitio ({servidor}): {motivo}", red=True)

        segura()

        if robots and not self._robots_permite(nueva, ask):
            raise DescargaNegada("robots.txt del destino no lo permite", red=True)

        return nueva

    # ------------------------------------------------------------ robots.txt

    def _robots_permite(self, url: str, ask=None) -> bool:
        """robots.txt del sitio (una vez por sitio). Sin archivo (404), se permite; con 401/403 o si no
        se puede leer (5xx, fallo de red), no. Si su redirección no se puede seguir, DescargaNegada (y no
        se recuerda: la próxima vez se vuelve a preguntar)."""
        partes = urlsplit(url)
        sitio = f"{partes.scheme.lower()}://{partes.netloc.lower()}"

        if sitio not in self._robots:
            self._robots[sitio] = self._leer_robots(sitio, ask)

        reglas = self._robots[sitio]
        return reglas if isinstance(reglas, bool) else reglas.can_fetch(AGENTE_ROBOTS, url)

    def _leer_robots(self, sitio: str, ask=None):
        try:
            respuesta, _ = self._pedir(sitio + "/robots.txt", MAX_ROBOTS, ask, robots=False)
        except ErrorTransporte:
            return False
        except DescargaNegada as negada:
            raise DescargaNegada(f"no puedo leer robots.txt: {negada}", red=True) from None

        if respuesta.status in (401, 403) or respuesta.status >= 500:
            return False
        if respuesta.status != 200:
            return True

        reglas = urllib.robotparser.RobotFileParser()
        reglas.parse(respuesta.texto().splitlines())
        return reglas
