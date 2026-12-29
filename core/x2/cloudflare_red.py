"""Cloudflare (T), la parte «con cables», SIMULADA: el servidor HTTP de entrada y los clientes de AI Gateway y Workers AI.

- **ServidorEntrada** traduce HTTP a `cloudflare.EntradaRemota`. No abre ningún puerto: `encender` exige una fábrica de servidor
  inyectada y hoy Asia no le pasa ninguna (abrirlo es tu «sí»). Cuando se abra, solo en 127.0.0.1 (es `cloudflared` quien entra).
- **ClienteCloudflare** arma la petición y entiende la respuesta, pero no sale a la red: el `transporte(url, cabeceras, cuerpo,
  segundos) -> (código, bytes)` lo pone quien llama (en las pruebas, falso). El token sale de `CLOUDFLARE_API_TOKEN` en el momento
  de usarlo; no se guarda, ni se registra, ni aparece en los errores.

El modo confidencial `local` corta las dos cosas. Las rutas de la API no se verificaron contra Cloudflare.
"""
import json
import re
from http.server import BaseHTTPRequestHandler

from core.x2 import cloudflare, comun
from core.x2.servidor import Peticion

DIRECCION = "127.0.0.1"
PUERTO = 8788
ESPERA_S = 10
MAX_RESPUESTA_RED = 200_000
SIMULADO = "Simulado: no abro ningún puerto (falta el servidor real y tu «sí»)."
CUENTA = re.compile(r"^[0-9a-f]{32}$")
PASARELA = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
MODELO = re.compile(r"^@cf/[a-z0-9._-]+/[a-z0-9._-]+$")
MODELO_DEFECTO = "@cf/meta/llama-3.1-8b-instruct"


class ErrorCloudflare(Exception):
    """El mensaje nunca lleva el token, la URL ni el cuerpo."""


class ServidorEntrada:
    def __init__(self, entrada: cloudflare.EntradaRemota, puerto: int = PUERTO):
        self.entrada, self.puerto, self.servidor = entrada, puerto, None

    def manejar(self, metodo, ruta, cabeceras: dict, leer, cliente=DIRECCION) -> tuple:
        """(código, cuerpo JSON en bytes). `leer(n)` lee n bytes del cuerpo: no se lee nada hasta saber que cabe."""
        cab = {str(k).lower(): str(v) for k, v in cabeceras.items()}

        def salida(codigo, datos):
            return codigo, json.dumps(datos, ensure_ascii=False).encode("utf-8")

        if cliente != DIRECCION:
            return salida(403, {"error": "solo este equipo"})
        if "transfer-encoding" in cab:
            return salida(411, {"error": "falta Content-Length"})
        largo = cab.get("content-length", "0").strip()
        if not (largo.isascii() and largo.isdigit()) or len(largo) > 9:
            return salida(400, {"error": "Content-Length no válido"})
        if int(largo) > cloudflare.MAX_CUERPO:
            return salida(413, {"error": "demasiado grande"})
        cuerpo = leer(int(largo)) if int(largo) else b""
        r = self.entrada.atender(Peticion(metodo, ruta, cabeceras, cuerpo, cliente))
        return salida(r.codigo, r.datos)

    def manejador(self):
        servidor = self

        class Manejador(BaseHTTPRequestHandler):
            timeout = ESPERA_S
            server_version, sys_version = "Asia", ""

            def _atender(self):
                codigo, cuerpo = servidor.manejar(self.command, self.path, dict(self.headers.items()), self.rfile.read,
                                                  self.client_address[0])
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(cuerpo)
                self.close_connection = True

            do_GET = do_POST = _atender

            def log_message(self, *args):          # la consola no muestra rutas ni cabeceras
                pass

        return Manejador

    def encender(self, settings, engine, ask=None, fabrica=None) -> tuple:
        """(True, "") con el servidor creado en `self.servidor`; (False, motivo) si no."""
        motivo = cloudflare.corte(settings, engine)
        if motivo:
            return False, motivo
        if fabrica is None:
            return False, SIMULADO
        paso = comun.puerta(settings, engine, cloudflare._pregunta(
            f"entrada-remota:{self.puerto}", nivel=cloudflare.RED,
            pregunta=f"¿Abro la entrada remota en {DIRECCION}:{self.puerto}?",
            detalle="Solo la alcanza este equipo (cloudflared). Exige Access, firma y una acción de tu lista."), ask, red=True)
        if not paso:
            return False, paso.motivo or "No dijiste que sí."
        self.servidor = fabrica((DIRECCION, self.puerto), self.manejador())
        return True, ""


class ClienteCloudflare:
    """El cliente que pide `cloudflare.AIGateway.consultar`: `completar(envio, funcion, respaldo)` -> {"texto", "usd"}."""

    def __init__(self, settings, engine, transporte=None, entorno=None):
        self.settings, self.engine, self.transporte, self.entorno = settings, engine, transporte, entorno or {}

    def _peticion(self, envio: str, respaldo: bool) -> tuple:
        c = cloudflare.config(self.settings)
        cuenta, pasarela = str(c.get("cuenta") or ""), str(c.get("pasarela") or "")
        modelo = str(c.get("modelo") or MODELO_DEFECTO)
        token = str(self.entorno.get("CLOUDFLARE_API_TOKEN") or "").strip()
        if not CUENTA.match(cuenta) or not MODELO.match(modelo) or ".." in modelo:
            raise ErrorCloudflare("falta cloudflare_2x.cuenta o el modelo no es válido")
        if not token or any(ch.isspace() or ord(ch) > 126 for ch in token):
            raise ErrorCloudflare("falta la variable de entorno CLOUDFLARE_API_TOKEN")
        cabeceras = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        mensajes = [{"role": "user", "content": envio}]
        if respaldo:                                  # Workers AI directo
            url = f"https://api.cloudflare.com/client/v4/accounts/{cuenta}/ai/run/{modelo}"
            return url, cabeceras, {"messages": mensajes}
        if not PASARELA.match(pasarela):
            raise ErrorCloudflare("falta cloudflare_2x.pasarela (el nombre de tu AI Gateway)")
        url = f"https://gateway.ai.cloudflare.com/v1/{cuenta}/{pasarela}/workers-ai/v1/chat/completions"
        return url, cabeceras, {"model": modelo, "messages": mensajes}

    def completar(self, envio, funcion="", respaldo=False) -> dict:
        motivo = cloudflare.corte(self.settings, self.engine)     # segunda barrera: aunque alguien llame al cliente directo
        if motivo:
            raise ErrorCloudflare("cortado")
        if self.transporte is None:
            raise ErrorCloudflare("simulado: no hay transporte de red")
        url, cabeceras, cuerpo = self._peticion(str(envio), respaldo)
        try:
            codigo, datos = self.transporte(url, cabeceras, json.dumps(cuerpo).encode("utf-8"), ESPERA_S * 3)
        except Exception as error:
            raise ErrorCloudflare(f"la red falló ({type(error).__name__})") from None
        if codigo != 200 or len(datos) > MAX_RESPUESTA_RED:
            raise ErrorCloudflare(f"respuesta {int(codigo)}")
        try:
            d = json.loads(datos.decode("utf-8"))
            texto = d["result"]["response"] if respaldo else d["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError, RecursionError):
            raise ErrorCloudflare("respuesta que no entiendo") from None
        if not isinstance(texto, str):
            raise ErrorCloudflare("respuesta que no entiendo")
        return {"texto": texto, "usd": 0.0}           # AIGateway cuenta lo estimado si no hay cifra
