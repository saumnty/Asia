"""O1, esqueleto: el servicio local de Asia (solo con asia_2_x). Ningún comando lo enciende todavía.

- Escucha SOLO en 127.0.0.1: la dirección es una constante, no un ajuste.
- Cada petición lleva "Authorization: Bearer <token>". El token se genera aquí y vive en data/servidor/token.key
  (un *.key: ninguna herramienta lo lee ni lo escribe, y no se versiona).
- Se niega lo que parezca un navegador (cabecera Origin) o un nombre que no sea este equipo (cabecera Host: así una
  página no llega con un dominio que apunte a 127.0.0.1).
- No hay ninguna ruta que ejecute, escriba o lea archivos. Solo GET /estado y, si se le da una función, POST
  /preguntar.
- Encenderlo pasa por el motor de permisos (Ejecutar, cada vez) y el modo local lo impide.

La lógica (Servicio.atender) no sabe de sockets: las pruebas la llaman directamente y sustituyen el servidor HTTP.
No sustituye a un túnel ni a TLS: no está pensado para salir de este equipo.

Límites conocidos, a resolver antes de darle un comando:
- Otro programa de este equipo puede dejarlo ocupado: con tokens malos bloquea a todos BLOQUEO segundos, y atiende
  una conexión a la vez (una colgada lo para ESPERA segundos).
- En Windows el modo 0600 no restringe el token: manda el permiso de la carpeta, y otra cuenta del equipo podría leerlo.
"""
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from core import paths
from core.permissions import EJECUTAR, Request
from core.x2.comun import puerta

DIRECCION = "127.0.0.1"
PUERTO = 8765
MAX_CUERPO = 8_000
MAX_PREGUNTA = 2_000
MAX_FALLOS = 5
BLOQUEO = 60            # segundos sin atender tras demasiados tokens malos
ESPERA = 10             # segundos: una petición a medias no deja el servicio colgado
LARGO_MINIMO = 32


@dataclass
class Peticion:
    metodo: str
    ruta: str
    cabeceras: dict = field(default_factory=dict)
    cuerpo: bytes = b""
    cliente: str = DIRECCION


@dataclass
class Respuesta:
    codigo: int
    datos: dict


def token(ruta=None) -> str:
    """El token del servicio; se crea la primera vez. Uno demasiado corto o ilegible se rechaza, no se arregla."""
    ruta = Path(ruta or paths.SERVER_TOKEN_FILE)

    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        valor = ruta.read_text(encoding="ascii").strip()
    else:
        valor = secrets.token_urlsafe(32)

        with os.fdopen(descriptor, "w", encoding="ascii") as archivo:
            archivo.write(valor)

    if len(valor) < LARGO_MINIMO:
        raise ValueError("el token guardado es demasiado corto: borra el archivo para crear otro")

    return valor


class Servicio:
    def __init__(self, clave: str, puerto: int = PUERTO, preguntar=None, reloj=time.monotonic):
        if len(clave or "") < LARGO_MINIMO:
            raise ValueError("el servicio no arranca sin un token largo")

        self.clave = clave.encode("utf-8")
        self.puerto = puerto
        self.preguntar = preguntar
        self.reloj = reloj
        self.fallos = 0
        self.bloqueado_hasta = 0.0

    def atender(self, peticion: Peticion) -> Respuesta:
        cabeceras = {str(k).lower(): str(v) for k, v in peticion.cabeceras.items()}

        if peticion.cliente != DIRECCION:
            return Respuesta(403, {"error": "solo este equipo"})

        if cabeceras.get("host", "").lower() not in (f"{DIRECCION}:{self.puerto}", f"localhost:{self.puerto}"):
            return Respuesta(403, {"error": "Host no permitido"})

        if "origin" in cabeceras:
            return Respuesta(403, {"error": "no se atiende a navegadores"})

        if self.reloj() < self.bloqueado_hasta:
            return Respuesta(429, {"error": "demasiados intentos; espera"})

        tipo, _, dado = cabeceras.get("authorization", "").partition(" ")

        # compare_digest sobre bytes: ni el tiempo delata el token ni un texto no ASCII lo hace fallar.
        if tipo.lower() != "bearer" or not hmac.compare_digest(dado.strip().encode("utf-8"), self.clave):
            self.fallos += 1

            if self.fallos >= MAX_FALLOS:
                self.fallos, self.bloqueado_hasta = 0, self.reloj() + BLOQUEO

            return Respuesta(401, {"error": "sin autorización"})

        self.fallos = 0

        if (peticion.metodo, peticion.ruta) == ("GET", "/estado"):
            return Respuesta(200, {"ok": True, "pregunta": self.preguntar is not None})

        if (peticion.metodo, peticion.ruta) == ("POST", "/preguntar"):
            return self._preguntar(peticion.cuerpo)

        return Respuesta(404, {"error": "no existe"})

    def _preguntar(self, cuerpo: bytes) -> Respuesta:
        if self.preguntar is None:
            return Respuesta(501, {"error": "este servicio no contesta preguntas todavía"})

        if len(cuerpo) > MAX_CUERPO:
            return Respuesta(413, {"error": "demasiado grande"})

        try:
            texto = json.loads(cuerpo.decode("utf-8"))["texto"]
        except (ValueError, KeyError, TypeError, RecursionError):
            return Respuesta(400, {"error": 'se espera {"texto": "..."}'})

        if not isinstance(texto, str) or not texto.strip() or len(texto) > MAX_PREGUNTA:
            return Respuesta(400, {"error": "texto vacío o demasiado largo"})

        # Lo que llega es texto de otro programa. Quien conecte `preguntar` no puede pasarlo a Brain.process (que
        # ejecuta órdenes y acepta confirmaciones): solo a una respuesta sin herramientas.
        try:
            return Respuesta(200, {"respuesta": str(self.preguntar(texto))})
        except Exception:
            return Respuesta(500, {"error": "no pude contestar"})


def _manejador(servicio: Servicio):
    class Manejador(BaseHTTPRequestHandler):
        timeout = ESPERA
        server_version, sys_version = "Asia", ""

        def log_message(self, *args):       # nada a la consola: las cabeceras llevan el token
            return

        def _atender(self):
            try:
                largo = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                largo = -1

            if not 0 <= largo <= MAX_CUERPO:
                respuesta = Respuesta(413, {"error": "tamaño no válido"})
            else:
                respuesta = servicio.atender(Peticion(self.command, self.path, dict(self.headers.items()),
                                                      self.rfile.read(largo), self.client_address[0]))

            datos = json.dumps(respuesta.datos, ensure_ascii=False).encode("utf-8")
            self.send_response(respuesta.codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

        do_GET = do_POST = _atender

    return Manejador


class _Local(HTTPServer):
    allow_reuse_address = False     # en Windows, reutilizar dejaría que otro programa tome el mismo puerto


def encender(settings, engine, ask=None, *, puerto=PUERTO, preguntar=None, ruta_token=None, fabrica=_Local):
    """(servidor, "") tras tu «sí», o (None, motivo). No arranca el bucle: quien llama decide servir_forever().

    El token no se crea ni se lee antes del «sí»."""
    paso = puerta(settings, engine, Request(
        "servicio", "ejecutar", f"{DIRECCION}:{puerto}", nivel=EJECUTAR, origen="servidor",
        pregunta=f"¿Enciendo el servicio de Asia en {DIRECCION}:{puerto}?",
        detalle="Solo este equipo, con token. No ejecuta ni lee archivos."), ask, red=True)

    if not paso:
        return None, paso.motivo or "sin tu sí"

    try:
        servicio = Servicio(token(ruta_token), puerto, preguntar)
        return fabrica((DIRECCION, puerto), _manejador(servicio)), ""
    except (OSError, ValueError) as error:
        return None, f"no pude encenderlo ({type(error).__name__})"
