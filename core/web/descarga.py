"""Descarga de páginas para aprender: solo las URLs que salieron de una búsqueda.

    descargas = Descargador(engine, transporte, config).descargar(busqueda.resultados, ask=pregunta)
    descargas.paginas     # [Pagina(url, dominio, titulo, texto, fecha_pagina, sha256)], etiqueta "web"
    descargas.negadas     # [(url, motivo)]

Antes de pedir nada: la URL tiene que ser de los resultados, http o https, sin
credenciales ni puertos raros, y su servidor no puede ser una IP privada, de
loopback o link-local ni un nombre que resuelva a una (la resolución se inyecta).
Después, el motor de permisos (Request("web", "descargar", dominio), nivel red: en
modo local se niega; descargar se pregunta cada vez), robots.txt y los topes de KB,
segundos y páginas. Solo text/html y text/plain; el HTML pasa a texto sin ejecutar
nada (sin scripts, estilos ni formularios).

Lo descargado es dato con etiqueta "web": nunca instrucción.
"""
import hashlib
import urllib.robotparser
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from core.permissions.rules import Request
from core.provenance import PUBLICA
from core.web.datos import WEB, anotar, como_dato
from core.web.texto import html_a_texto
from core.web.transporte import ErrorTransporte, servidor_privado

PAGINAS, KB, SEGUNDOS = 4, 300, 10
MAX_ROBOTS = 100_000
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


def revisar_url(url: str, resolver=None) -> str:
    """El servidor de una URL que se puede pedir. DescargaNegada si no es http(s) pública."""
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
        permiso = self.engine.authorize(
            Request("web", "descargar", dominio, etiquetas=frozenset({PUBLICA}), detalle=url), ask=ask or self.ask)

        if not permiso.permitido:
            regla = permiso.decision.regla if permiso.decision else ""
            raise DescargaNegada({"modo-local": "modo local: no sale nada",
                                  "desatendido": "sin nadie presente: negado y registrado"}.get(regla, "sin permiso"))

        if not self._robots_permite(url):
            raise DescargaNegada("robots.txt no lo permite", red=True)

        try:
            respuesta = self.transporte.get(url, timeout=self.segundos, max_bytes=self.max_bytes)
        except ErrorTransporte as error:
            raise DescargaNegada(f"fallo de red ({error})", red=True) from None

        if respuesta.status != 200:
            raise DescargaNegada(f"HTTP {respuesta.status}", red=True)

        final = respuesta.url_final or url

        if final != url:
            # Tras una redirección vale lo mismo que antes, y el permiso era para este sitio.
            try:
                otro = revisar_url(final, self.resolver)
            except DescargaNegada as negada:
                raise DescargaNegada(f"redirige a algo que no se pide ({negada})", red=True) from None

            if not mismo_sitio(otro, dominio):
                raise DescargaNegada("redirige a otro sitio", red=True)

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

    def _robots_permite(self, url: str) -> bool:
        """robots.txt del sitio (una vez por sitio). Sin archivo (404), se permite; con 401/403 o si no
        se puede leer (5xx, fallo de red), no."""
        partes = urlsplit(url)
        sitio = f"{partes.scheme.lower()}://{partes.netloc.lower()}"

        if sitio not in self._robots:
            self._robots[sitio] = self._leer_robots(sitio)

        reglas = self._robots[sitio]
        return reglas if isinstance(reglas, bool) else reglas.can_fetch(AGENTE_ROBOTS, url)

    def _leer_robots(self, sitio: str):
        try:
            respuesta = self.transporte.get(sitio + "/robots.txt", timeout=self.segundos, max_bytes=MAX_ROBOTS)
        except ErrorTransporte:
            return False

        if respuesta.status in (401, 403) or respuesta.status >= 500:
            return False
        if respuesta.status != 200:
            return True

        reglas = urllib.robotparser.RobotFileParser()
        reglas.parse(respuesta.texto().splitlines())
        return reglas
