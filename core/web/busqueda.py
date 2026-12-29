"""Búsqueda web: motores en orden, cada uno detrás del motor de permisos y del libro de gastos.

    buscador = BuscadorWeb(["wikipedia", "brave"], engine, libro, transporte, config)
    busqueda = buscador.buscar(consulta, n=5, ask=pregunta)     # Busqueda(resultados, usados, negados, errores)

Por cada motor con red: presupuesto (libro.puede) → permiso (engine.authorize con
Request("web", "consultar", dominio); con costo, importe → nivel dinero) → la
petición → libro.registrar(tipo="busqueda"). En modo local el motor de permisos lo
niega sin preguntar y solo queda wikipedia_local; sin nadie presente, lo que
preguntaría se niega y queda en la bitácora de permisos. Un motor que falla no
rompe la búsqueda: se anota y se sigue con el siguiente.

Nada de scraping de buscadores ni la Custom Search JSON API de Google. Las claves
se leen del entorno y no salen en ningún error ni registro.
"""
import hashlib
import importlib.util
import os
import re
from dataclasses import dataclass, field
from html import unescape
from pathlib import Path
from urllib.parse import quote

from core.permissions.rules import Request
from core.web.transporte import ErrorTransporte, servidor_de, servidor_privado

N_RESULTADOS = 5
MAX_RESUMEN = 300
MOTORES_POR_DEFECTO = ("wikipedia", "brave", "searxng")
BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"
BRAVE_CLAVE = "BRAVE_API_KEY"
# Precio por consulta del plan de pago de Brave Search API. Sin verificar en esta fase (no se
# toca la red): se cambia en aprendizaje.brave_usd_por_consulta.
BRAVE_USD = 0.005
SEARXNG_ENGINES = ("wikipedia", "duckduckgo", "brave", "mojeek")
ETIQUETA = re.compile(r"<[^>]+>")


class ErrorMotor(Exception):
    """Un motor no pudo buscar. El mensaje nunca lleva la clave ni la consulta."""


@dataclass(frozen=True)
class Resultado:
    titulo: str
    url: str
    dominio: str
    resumen: str
    motor: str


@dataclass
class Busqueda:
    consulta: str
    resultados: list = field(default_factory=list)
    usados: list = field(default_factory=list)      # motores que respondieron
    negados: list = field(default_factory=list)     # [(motor, motivo)]: permiso, modo local, presupuesto…
    errores: list = field(default_factory=list)     # [(motor, motivo)]: fallos de red o de formato
    aviso: str = ""                                 # del libro de gastos (cerca del límite)

    @property
    def dominios(self) -> set:
        return {r.dominio for r in self.resultados}


def limpio(texto, tope: int = MAX_RESUMEN) -> str:
    """Texto de un resumen: sin etiquetas HTML, en una línea y recortado."""
    plano = " ".join(unescape(ETIQUETA.sub("", str(texto or ""))).split())
    return plano if len(plano) <= tope else plano[:tope - 1] + "…"


def resultado(titulo, url, resumen, motor) -> Resultado | None:
    """Un Resultado, o None si la URL no es http(s) con servidor."""
    url = str(url or "").strip()
    dominio = servidor_de(url)

    if not url.lower().startswith(("http://", "https://")) or not dominio:
        return None

    return Resultado(limpio(titulo, 200), url, dominio, limpio(resumen), motor)


class Motor:
    """Interfaz de un motor de búsqueda."""

    nombre = ""
    dominio = ""          # lo que ve el motor de permisos (y el usuario en la pregunta)
    titulo = ""           # cómo se nombra al usuario: "Wikipedia", "Brave"
    costo_usd = 0.0       # por consulta
    red = True            # False: no sale de esta máquina (ni permiso de red ni libro)

    def disponible(self) -> bool:
        return True

    def urls(self) -> tuple:
        """Las URL (sin la consulta) a las que buscar() hace GET, si se saben de antemano."""
        return ()

    def buscar(self, consulta: str, n: int = N_RESULTADOS) -> list:
        raise NotImplementedError


class MotorWikipedia(Motor):
    """La API de MediaWiki (list=search), en español y, si faltan resultados, en inglés."""

    nombre, dominio, titulo = "wikipedia", "wikipedia.org", "Wikipedia"

    def __init__(self, transporte, idiomas=("es", "en")):
        self.transporte = transporte
        self.idiomas = tuple(idiomas)

    @staticmethod
    def _api(idioma: str) -> str:
        return f"https://{idioma}.wikipedia.org/w/api.php"

    def urls(self):
        return tuple(self._api(idioma) for idioma in self.idiomas)

    def buscar(self, consulta, n=N_RESULTADOS):
        encontrados, fallo = [], None

        for idioma in self.idiomas:
            if len(encontrados) >= n:
                break

            try:
                respuesta = self.transporte.get(
                    self._api(idioma),
                    params={"action": "query", "list": "search", "srsearch": consulta, "srlimit": n,
                            "format": "json", "utf8": 1},
                    headers={"Accept": "application/json"})

                if not respuesta.ok:
                    raise ErrorMotor(f"wikipedia ({idioma}): HTTP {respuesta.status}")

                filas = (respuesta.json().get("query") or {}).get("search") or []
            except (ErrorTransporte, ErrorMotor, AttributeError) as error:
                fallo = fallo or ErrorMotor(str(error) if isinstance(error, ErrorMotor)
                                            else f"wikipedia ({idioma}): {error}")
                continue

            for fila in filas:
                titulo = str(fila.get("title") or "")
                url = f"https://{idioma}.wikipedia.org/wiki/{quote(titulo.replace(' ', '_'), safe='()_,:')}"
                hallado = resultado(titulo, url, fila.get("snippet"), self.nombre) if titulo else None

                if hallado:
                    encontrados.append(hallado)

        if not encontrados and fallo:
            raise fallo

        return encontrados[:n]


def articulos_de_zim(source):
    """buscar(consulta, n) -> [(ruta, título, html)] sobre el .zim de source, sin red ni embeddings."""
    def buscar(consulta, n):
        from libzim.reader import Archive

        from core.rag.wikipedia import found_articles

        return found_articles(Archive(str(Path(source.path))), consulta, n)

    return buscar


class MotorWikipediaLocal(Motor):
    """La Wikipedia de la biblioteca (el .zim de core/rag/wikipedia.py): no sale de la máquina.

    articulos: función (consulta, n) -> [(ruta, título, html o texto)], inyectable. Sin ella, se usa la
    enciclopedia en español de la biblioteca, si está instalada y hay libzim.
    """

    nombre, dominio, titulo, red = "wikipedia_local", "", "la Wikipedia de la biblioteca", False
    URL = "https://es.wikipedia.org/wiki/{}"

    def __init__(self, articulos=None, url: str = "", library=None):
        self.articulos = articulos
        self.url = url or self.URL
        self.library = library

    def _fuente(self):
        from core.rag.library import DEFAULT_LANGUAGE, ENCYCLOPEDIA, Library

        try:
            fuentes = (self.library or Library()).all()
        except (OSError, ValueError, TypeError):
            return None

        return next((s for s in fuentes if s.kind == ENCYCLOPEDIA and s.language == DEFAULT_LANGUAGE
                     and Path(s.path).is_file()), None)

    def _preparar(self) -> bool:
        if self.articulos is not None:
            return True
        if importlib.util.find_spec("libzim") is None:
            return False

        fuente = self._fuente()

        if fuente is None:
            return False

        self.articulos = articulos_de_zim(fuente)
        self.url = fuente.url or self.url
        return True

    def disponible(self):
        return self._preparar()

    def buscar(self, consulta, n=N_RESULTADOS):
        if not self._preparar():
            return []

        encontrados = []

        for ruta, titulo, contenido in self.articulos(consulta, n):
            url = self.url.format(quote(str(ruta), safe="()_,:/"))
            hallado = resultado(titulo or ruta, url, self._resumen(contenido), self.nombre)

            if hallado:
                encontrados.append(hallado)

        return encontrados[:n]

    @staticmethod
    def _resumen(contenido) -> str:
        from core.web.texto import html_a_texto

        return html_a_texto(str(contenido or ""))[0]


class MotorBrave(Motor):
    """Brave Search API. La clave se lee de BRAVE_API_KEY y va solo en la cabecera
    X-Subscription-Token; cada consulta cuesta y cuenta en el libro de gastos."""

    nombre, dominio, titulo = "brave", "api.search.brave.com", "Brave"

    def __init__(self, transporte, entorno=None, costo_usd: float = BRAVE_USD):
        self.transporte = transporte
        self.entorno = os.environ if entorno is None else entorno
        self.costo_usd = float(costo_usd)

    def _clave(self) -> str:
        return (self.entorno.get(BRAVE_CLAVE) or "").strip()

    def disponible(self):
        return bool(self._clave())

    def buscar(self, consulta, n=N_RESULTADOS):
        clave = self._clave()

        if not clave:
            raise ErrorMotor("brave: falta la clave (BRAVE_API_KEY)")

        try:
            respuesta = self.transporte.get(
                BRAVE_URL, params={"q": consulta, "count": min(max(int(n), 1), 20)},
                headers={"X-Subscription-Token": clave, "Accept": "application/json"})

            if not respuesta.ok:
                # Una clave mala llega como 401/403 o como 422 con «token» en el cuerpo (que no se copia: podría repetirla).
                mala = respuesta.status in (401, 403) or (respuesta.status == 422 and b"token" in bytes(respuesta.cuerpo).lower())
                raise ErrorMotor(f"brave: la clave (BRAVE_API_KEY) no es válida (HTTP {respuesta.status})" if mala
                                 else f"brave: HTTP {respuesta.status}")

            filas = (respuesta.json().get("web") or {}).get("results") or []
        except ErrorMotor:
            raise
        except Exception as error:
            # Sea lo que sea lo que diga el error, sin la clave.
            raise ErrorMotor("brave: " + sin_secreto(f"{type(error).__name__}: {error}", clave)) from None

        hallados = (resultado(f.get("title"), f.get("url"), f.get("description"), self.nombre)
                    for f in filas if isinstance(f, dict))
        return [h for h in hallados if h][:n]


class MotorSearxng(Motor):
    """Un SearXNG propio, en esta máquina o en la red local (aprendizaje.searxng_url). Sin Google: se
    piden solo los motores de la lista (sin ninguno de Google) y se descarta lo que venga de Google."""

    nombre, titulo = "searxng", "SearXNG"

    def __init__(self, transporte, url: str = "", engines=SEARXNG_ENGINES, resolver=None):
        self.transporte = transporte
        self.url = (url or "").strip().rstrip("/")
        self.engines = tuple(e for e in (str(x).strip().lower() for x in engines or ()) if e and not es_google(e))
        self.resolver = resolver
        self.dominio = servidor_de(self.url)

    def disponible(self):
        """Solo una URL http(s) local: una instancia pública de otro vería todas las consultas."""
        return bool(self.url.lower().startswith(("http://", "https://")) and self.dominio and self.engines
                    and servidor_privado(self.dominio, self.resolver))

    def buscar(self, consulta, n=N_RESULTADOS):
        if not self.disponible():
            raise ErrorMotor("searxng: sin URL local configurada")

        try:
            respuesta = self.transporte.get(
                self.url + "/search", params={"q": consulta, "format": "json", "engines": ",".join(self.engines)},
                headers={"Accept": "application/json"})

            if not respuesta.ok:
                raise ErrorMotor(f"searxng: HTTP {respuesta.status}")

            filas = respuesta.json().get("results") or []
        except (ErrorTransporte, AttributeError) as error:
            raise ErrorMotor(f"searxng: {error}") from None

        encontrados = []

        for fila in filas:
            if not isinstance(fila, dict) or self._de_google(fila):
                continue

            hallado = resultado(fila.get("title"), fila.get("url"), fila.get("content"), self.nombre)

            if hallado:
                encontrados.append(hallado)

        return encontrados[:n]

    @staticmethod
    def _de_google(fila: dict) -> bool:
        motores = [fila.get("engine"), *(fila.get("engines") or [])]
        return any(es_google(m) for m in motores if m)


class MotorGeminiGrounding(Motor):
    """Adaptador apagado: los límites y el precio del grounding de Gemini están sin verificar, así
    que no está disponible y no hace nada (ni toca el transporte) hasta que se verifiquen."""

    nombre, dominio, titulo = "gemini_grounding", "generativelanguage.googleapis.com", "Gemini"
    verificado = False
    estado = "sin verificar"

    def __init__(self, transporte=None, **_):
        self.transporte = transporte

    def disponible(self):
        return False

    def buscar(self, consulta, n=N_RESULTADOS):
        return []


def es_google(motor) -> bool:
    return "google" in str(motor or "").lower()


def sin_secreto(texto: str, *secretos) -> str:
    for secreto in secretos:
        if secreto:
            texto = texto.replace(secreto, "[…]")
    return texto


def crear_motor(nombre: str, transporte, config=None, entorno=None, resolver=None) -> Motor:
    """El motor de ese nombre con la configuración de aprendizaje. ValueError si no existe."""
    config = config or {}
    nombre = (nombre or "").strip().lower()

    if nombre == "wikipedia":
        return MotorWikipedia(transporte)
    if nombre == "wikipedia_local":
        return MotorWikipediaLocal()
    if nombre == "brave":
        return MotorBrave(transporte, entorno, config.get("brave_usd_por_consulta", BRAVE_USD))
    if nombre == "searxng":
        return MotorSearxng(transporte, config.get("searxng_url", ""),
                            config.get("searxng_engines", SEARXNG_ENGINES), resolver)
    if nombre == "gemini_grounding":
        return MotorGeminiGrounding(transporte)

    raise ValueError(f"motor de búsqueda desconocido: {nombre}")


class BuscadorWeb:
    """Prueba los motores en orden, cada uno con su permiso y su presupuesto.

    motores: nombres o instancias de Motor (por defecto, aprendizaje.motores). engine: el
    PermissionEngine. libro: el libro de gastos (puede/registrar) o None (entonces lo que cuesta no
    se usa). config: el bloque "aprendizaje" de la configuración. ask: como en engine.authorize.
    """

    def __init__(self, motores=None, engine=None, libro=None, transporte=None, config=None, entorno=None,
                 ask=None, resolver=None):
        if engine is None:
            raise ValueError("BuscadorWeb necesita el motor de permisos")

        self.config = dict(config or {})
        self.engine, self.libro, self.transporte, self.ask = engine, libro, transporte, ask
        nombres = motores if motores is not None else self.config.get("motores", MOTORES_POR_DEFECTO)
        self.motores = [m if isinstance(m, Motor) else crear_motor(m, transporte, self.config, entorno, resolver)
                        for m in nombres]

    # ------------------------------------------------------------ qué motores

    def _candidatos(self) -> list:
        """Los motores en orden. En modo local se añade wikipedia_local al final si no estaba."""
        motores = list(self.motores)

        if self.engine.mode == "local" and not any(not m.red for m in motores):
            self._local = getattr(self, "_local", None) or MotorWikipediaLocal()
            motores.append(self._local)

        return motores

    def previstos(self) -> list:
        """Los motores que se usarían ahora (disponibles y, en modo local, sin red): para la pregunta
        "Buscaría: «…» en Wikipedia y Brave"."""
        local = self.engine.mode == "local"
        return [m for m in self._candidatos() if m.disponible() and not (local and m.red)]

    def nombres_previstos(self) -> list:
        return [m.titulo or m.nombre for m in self.previstos()]

    # ------------------------------------------------------------ buscar

    def buscar(self, consulta, n: int = N_RESULTADOS, ask=None, etiquetas=None, todos: bool = False) -> Busqueda:
        """Busca en los motores en orden hasta tener n resultados (todos=True: en todos los permitidos).

        consulta: el texto, o la Consulta que da core/web/consulta.py (con .texto y .etiquetas).
        etiquetas: la procedencia de la consulta; sin ellas cuenta como desconocida y el motor de
        permisos la trata como contenido local (pregunta cada vez).
        """
        texto = " ".join(str(getattr(consulta, "texto", consulta) or "").split())
        etiquetas = frozenset(etiquetas if etiquetas is not None else getattr(consulta, "etiquetas", ()))
        busqueda = Busqueda(texto)
        ask = ask or self.ask
        vistas = set()

        if not texto:
            busqueda.negados.append(("*", "consulta vacía"))
            return busqueda

        for motor in self._candidatos():
            if len(busqueda.resultados) >= n and not todos:
                break

            if not motor.disponible():
                busqueda.negados.append((motor.nombre, getattr(motor, "estado", "") or "no disponible"))
                continue

            motivo = self._permiso(motor, texto, etiquetas, ask, busqueda)

            if motivo:
                busqueda.negados.append((motor.nombre, motivo))
                continue

            try:
                hallados = list(motor.buscar(texto, n))
            except Exception as error:
                busqueda.errores.append((motor.nombre, self._motivo_error(error, texto)))
                continue
            finally:
                self._registrar(motor)

            busqueda.usados.append(motor.nombre)

            for hallado in hallados:
                if hallado.url not in vistas:
                    vistas.add(hallado.url)
                    busqueda.resultados.append(hallado)

        if not todos:
            busqueda.resultados = busqueda.resultados[:n]

        return busqueda

    def _permiso(self, motor, texto, etiquetas, ask, busqueda) -> str:
        """"" si el motor puede buscar; si no, el motivo."""
        if not motor.red:
            return ""

        local = self.engine.mode == "local"
        costo = float(motor.costo_usd or 0.0)

        if not local:
            if costo > 0 and self.libro is None:
                return "sin libro de gastos, lo que cuesta no se usa"

            if self.libro is not None:
                veredicto = self.libro.puede(usd=costo, tipo="busqueda", unidades=1)

                if not veredicto.ok:
                    return "presupuesto: " + (getattr(veredicto, "motivo", "") or "agotado")

                busqueda.aviso = getattr(veredicto, "aviso", "") or busqueda.aviso

        # En modo local la solicitud va sin importe: así es de nivel red y el motor de permisos la
        # niega sin preguntar (una de nivel dinero preguntaría).
        solicitud = Request("web", "consultar", motor.dominio, etiquetas=etiquetas,
                            importe=costo if costo > 0 and not local else None, urls=motor.urls(),
                            sha256=hashlib.sha256(texto.encode("utf-8")).hexdigest(),
                            detalle=f"Buscaría: «{texto}» en {motor.titulo or motor.nombre}.")
        permiso = self.engine.authorize(solicitud, ask=ask)

        if permiso.permitido:
            return ""

        regla = permiso.decision.regla if permiso.decision else ""
        return {"modo-local": "modo local: no sale nada", "desatendido": "sin nadie presente: negado y registrado",
                "emocional": "lo emocional nunca sale"}.get(regla, "sin permiso")

    def _registrar(self, motor):
        """Cada consulta con red cuenta en el libro, salga bien o mal (la de pago se cobra igual)."""
        if motor.red and self.libro is not None:
            self.libro.registrar(f"busqueda:{motor.nombre}", usd=float(motor.costo_usd or 0.0), unidades=1,
                                 tipo="busqueda")

    def _motivo_error(self, error, texto) -> str:
        """El error sin la consulta ni las claves del entorno (por si un motor ajeno las pone)."""
        from core.secrets_filter import redact

        motivo = f"{type(error).__name__}: {error}" if not isinstance(error, ErrorMotor) else str(error)
        motivo = sin_secreto(motivo, texto, (os.environ.get(BRAVE_CLAVE) or "").strip())
        return redact(motivo)[0][:200]
