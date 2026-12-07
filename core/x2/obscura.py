"""Adaptador de Obscura (navegador sin cabeza con JavaScript) como servidor MCP, por el cliente MCP de B5.

Reglas (docs/planes/2x_DISENO.md, sección 1):
- La orden la arma Asia como lista fija, sin shell; `--obey-robots` va siempre y no hay ajuste que lo quite. Nunca
  `--stealth`: antes de lanzar se niega si falta lo primero o aparece «stealth» en un argumento o en el entorno.
- Nivel Red, pregunta cada vez («ejecuta el JavaScript de la página»); en modo local, prohibido sin preguntar; sin nadie
  presente, no. Solo URL http(s) de un servidor que no sea de esta máquina ni de tu red.
- Solo una lista permitida de herramientas (abrir una URL y leer su texto); clic, escribir, JavaScript propio, subir o
  descargar, y todo lo que mencione stealth, no se exponen ni se llaman.
- Lo que devuelve es DATO: se delimita, se le quitan las líneas que suenan a orden para el asistente (el mismo filtro de
  inyecciones de Aprender) y se guarda con su fuente y su fecha, pasando por el motor.
- Un proceso por consulta, con entorno mínimo y carpeta temporal propia; no queda residente.

- Su red sale por el proxy de Asia (core/x2/proxy_obscura.py), que revisa la página, las redirecciones y los recursos.

NO CONECTADO. Probado el binario v0.2.8 el 8-dic (docs/planes/OBSCURA_PRUEBA_8DIC.md): este adaptador NO sirve tal
cual. En modo `mcp` el binario ignora --obey-robots (solo vale en `fetch` y `scrape`) y sus herramientas se llaman
browser_*, no las de PERMITIDAS. Para conectarlo habría que rehacerlo sobre `fetch --dump text --proxy … --obey-robots`.
"""
import json
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from core.aprendizaje.verificacion import es_inyeccion
from core.mcp.client import MCPError, StdioClient
from core.mcp.tools import result_text
from core.permissions import RED, Request
from core.web.datos import WEB, como_dato
from core.web.descarga import DescargaNegada
from core.web.transporte import servidor_privado
from core.x2.comun import puerta, sha256
from core.x2.proxy_obscura import ProxyAsia
from tools.sandbox import minimal_env

OBEY_ROBOTS = "--obey-robots"
SUBCOMANDO_MCP = ("mcp",)                  # sin verificar
PERMITIDAS = ("fetch_page", "open_url", "get_page_text", "read_page", "obscura_fetch")
PROHIBIDAS = ("stealth", "click", "type", "fill", "eval", "execute", "script", "upload", "download", "submit",
              "form", "cookie", "screenshot", "proxy", "user_agent", "useragent", "robots")
MAX_TEXTO = 20_000
AVISO = "Esto ejecuta el JavaScript de la página en un navegador sin cabeza (Obscura)."


class ErrorObscura(Exception):
    pass


def armar_orden(programa, prefijo=(), base=SUBCOMANDO_MCP) -> list:
    """La orden fija. `prefijo` es solo para pruebas (un intérprete y un script falso delante)."""
    return [str(programa), *[str(p) for p in prefijo], *base, OBEY_ROBOTS]


def comprobar_orden(orden, env=None):
    """Niega si falta --obey-robots o si algo nombra stealth, en argumentos o en el entorno."""
    if [str(x) for x in orden].count(OBEY_ROBOTS) != 1:
        raise ErrorObscura("falta --obey-robots (o está repetido)")
    if any("robots" in str(x).lower() and str(x) != OBEY_ROBOTS for x in orden):
        raise ErrorObscura("ninguna otra opción sobre robots: solo --obey-robots")

    textos = [str(x) for x in orden] + [f"{k}={v}" for k, v in (env or {}).items()]
    if any("stealth" in t.lower() for t in textos):
        raise ErrorObscura("«stealth» no se usa nunca")


def herramienta_permitida(nombre: str) -> bool:
    bajo = nombre.lower()
    return nombre in PERMITIDAS and not any(p in bajo for p in PROHIBIDAS)


def filtrar(texto: str) -> tuple:
    """(texto sin las líneas que suenan a orden, cuántas se quitaron)."""
    buenas, quitadas = [], 0
    for linea in str(texto)[:MAX_TEXTO].splitlines():
        if es_inyeccion(linea):
            quitadas += 1
        else:
            buenas.append(linea)
    return "\n".join(buenas), quitadas


def url_valida(url: str, resolver=None) -> str:
    """"" si se puede pedir; si no, el motivo."""
    try:
        partes = urlsplit(url)
    except ValueError:
        return "URL mal formada"
    if partes.scheme not in ("http", "https") or not partes.hostname or partes.username or partes.password:
        return "solo URL http(s) sin usuario ni contraseña"
    if servidor_privado(partes.hostname, resolver):
        return "es de esta máquina o de tu red"
    return ""


class Obscura:
    def __init__(self, settings, engine, ask, orden, cliente=StdioClient, guardar_en=None, resolver=None, ahora=None,
                 proxy=ProxyAsia):
        self.settings, self.engine, self.ask, self.orden = settings, engine, ask, list(orden)
        self.cliente, self.guardar_en, self.resolver = cliente, guardar_en, resolver
        self.ahora = ahora or datetime.now
        self.proxy = proxy

    def activo(self) -> bool:
        config = self.settings.get("obscura") if hasattr(self.settings, "get") else None
        return isinstance(config, dict) and config.get("activo") is True

    def leer(self, url: str) -> dict:
        """Abre la URL con Obscura y devuelve {ok, dato|motivo, quitadas, guardado}."""
        def no(motivo):
            return {"ok": False, "motivo": motivo}

        if not self.activo():
            return no("Obscura está apagado (obscura.activo no es true)")

        problema = url_valida(url, self.resolver)
        if problema:
            return no(problema)

        host = urlsplit(url).hostname
        paso = puerta(self.settings, self.engine,
                      Request("web", "renderizar", host, nivel=RED, origen="obscura", urls=(url,), detalle=f"{AVISO}\n{url}"),
                      self.ask, red=True)
        if not paso:
            return no(paso.motivo or "sin tu sí")

        with tempfile.TemporaryDirectory(prefix="asia_obscura_") as carpeta:
            env = minimal_env(Path(carpeta))
            try:
                with self.proxy(url, resolver=self.resolver) as proxy:
                    env.update(proxy.entorno())
                    comprobar_orden(self.orden, env)
                    with self.cliente(self.orden, cwd=carpeta, env=env, timeout=30) as cliente:
                        nombres = [t["name"] for t in cliente.list_tools()]
                        herramienta = next((n for n in PERMITIDAS if n in nombres and herramienta_permitida(n)), None)
                        if herramienta is None:
                            return no("el servidor no ofrece una herramienta permitida para leer páginas")
                        texto = result_text(cliente.call_tool(herramienta, {"url": url}))
                    bloqueadas = len(proxy.negadas)
            except DescargaNegada as error:
                return no(str(error))
            except ErrorObscura as error:
                return no(str(error))                      # mensajes propios, sin contenido ajeno
            except MCPError as error:
                return no(f"el servidor MCP falló ({type(error).__name__})")      # nunca su stderr

        limpio, quitadas = filtrar(texto)
        resultado = {"ok": True, "dato": como_dato(limpio, WEB, fuente=url), "quitadas": quitadas, "guardado": None,
                     "bloqueadas": bloqueadas}
        resultado["guardado"] = self._guardar(url, limpio, quitadas)
        return resultado

    def _guardar(self, url: str, texto: str, quitadas: int):
        """Una línea JSON por página, con su fuente y su fecha; por el motor. None si no se guardó."""
        if self.guardar_en is None:
            return None

        destino = Path(self.guardar_en)
        paso = puerta(self.settings, self.engine,
                      Request("archivo", "anexar" if destino.exists() else "crear", str(destino), origen="obscura",
                              existe=destino.exists(), sha256=sha256(texto)), self.ask)
        if not paso:
            return None

        destino.parent.mkdir(parents=True, exist_ok=True)
        registro = {"fuente": url, "fecha": self.ahora().isoformat(timespec="seconds"), "sha256": sha256(texto),
                    "etiqueta": WEB, "inyecciones_quitadas": quitadas, "texto": texto}
        with open(destino, "a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
        return str(destino)
