"""O1: el servicio local de Asia (solo con asia_2_x). Lo enciende `/servidor encender` o `/escritorio`; nada más.

- Por defecto escucha SOLO en 127.0.0.1. La red local es opción de tu settings.json ("servidor_2x": {"red_local": true})
  Y tu «sí» cada vez que se enciende; aun así solo atiende direcciones privadas (192.168.x, 10.x, 172.16-31.x) y un
  Host que sea una de ellas escrita con números (no un nombre: así un dominio que apunte aquí no pasa).
- Cada dispositivo entra con SU token, que se canjea con un código de un solo uso mostrado en la terminal
  (core/x2/emparejar.py); revocable, con lista y bitácora (logs/servidor.jsonl, sin tokens ni textos). El token maestro
  (data/servidor/token.key, un *.key que ninguna herramienta lee) solo vale desde este equipo.
- Sirve la app de escritorio (core/x2/escritorio_web, solo archivos de esa carpeta, con CSP estricta y sin CDN) y estas
  rutas: GET /estado, GET /yo, GET /eventos?desde=N, POST /emparejar, POST /forma, POST /preguntar, y GET/POST
  /panel/<pantalla> (las pantallas de la app, core/x2/panel.py: hoy datos de ejemplo en memoria; solo desde este equipo).
- POST /agente/sondear y /agente/resultado: los equipos de /equipos, cada uno con SU token (core/x2/equipos.py). Recogen
  órdenes que ya aprobaste en la terminal y devuelven el resultado; no dan de alta ni aprueban nada.
  No hay ninguna ruta que ejecute, escriba o lea archivos de este equipo ni que empareje desde la red. La app, solo desde
  este equipo, puede quitar un acceso (revocar, olvidar) con tu «sí» en dos pasos (core/x2/confirmar_app.py).
- Lo que llega por /preguntar es texto de otro programa: va a una respuesta sin herramientas (nunca a Brain.process) y
  cada petición pasa antes por el motor de permisos (`autorizar`), que puede vetarla.
- Se rechaza lo que parezca un navegador de otro origen (Origin distinto de este mismo servicio).
- Nada de túneles ni de Cloudflare todavía: hueco `# CLOUDFLARE` en `encender`.

La lógica (Servicio.atender) no sabe de sockets: las pruebas la llaman directamente y sustituyen el servidor HTTP.
No sustituye a TLS: en la red local el tráfico va sin cifrar (el token podría verse en una red no confiable).

Límites conocidos:
- Otro programa de este equipo puede dejarlo ocupado: con tokens malos bloquea a todos BLOQUEO segundos.
- En Windows el modo 0600 no restringe el token maestro: manda el permiso de la carpeta.
"""
import hmac
import ipaddress
import json
import os
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core import diagnostico, paths
from core.permissions import EJECUTAR, LEER, RED, Request
from core import flag_2x
from core.x2 import comun
from core.x2.comun import puerta
from core.x2.emparejar import bitacora

DIRECCION = "127.0.0.1"
PUERTO = 8765
MAX_CUERPO = 8_000
RUTAS_AGENTE = ("/agente/sondear", "/agente/resultado")
MAX_CUERPO_RESULTADO = 100_000      # lo que ocupa en JSON un resultado de agente (Central recorta a 8000 letras)
MAX_PREGUNTA = 2_000
MAX_FALLOS = 5
BLOQUEO = 60            # segundos sin atender tras demasiados tokens malos o códigos malos
ESPERA = 10             # segundos: una petición a medias no deja el servicio colgado
LARGO_MINIMO = 32
FORMAS = ("orbe", "boxer")
MAX_ESTATICO = 10_000_000
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".glb": "model/gltf-binary",
         ".gltf": "model/gltf+json", ".json": "application/json", ".ico": "image/x-icon"}
SEGURIDAD = {"Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; "
                                        "script-src 'self'; connect-src 'self' blob: data:; frame-ancestors 'none'; base-uri 'none'; "
                                        "form-action 'none'",
             "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}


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
    cuerpo: bytes | None = None         # archivo estático (la app); si no, `datos` va como JSON
    tipo: str = ""
    extra: dict = field(default_factory=dict)


class Bus:
    """Lo que la app ve moverse: el estado de la voz, los avisos y la forma. Se pide con GET /eventos?desde=N.
    Guarda los últimos 200 y nunca texto de chat."""

    def __init__(self, tope=200):
        self._eventos = deque(maxlen=tope)
        self._n = 0
        self._candado = threading.Lock()

    def publicar(self, tipo: str, datos: dict | None = None):
        with self._candado:
            self._n += 1
            self._eventos.append({"n": self._n, "tipo": str(tipo)[:20], "datos": datos or {}})

    def desde(self, n: int) -> dict:
        with self._candado:
            return {"eventos": [e for e in self._eventos if e["n"] > n], "ultimo": self._n}


def token(ruta=None) -> str:
    """El token maestro del servicio; se crea la primera vez. Uno demasiado corto o ilegible se rechaza, no se arregla."""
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


def _privada(texto) -> bool:
    """Una IPv4 de red local (no loopback, no enlace local, no pública), escrita con números."""
    try:
        ip = ipaddress.ip_address(str(texto))
    except ValueError:
        return False

    return ip.version == 4 and ip.is_private and not ip.is_loopback and not ip.is_link_local and not ip.is_unspecified


class Servicio:
    def __init__(self, clave: str, puerto: int = PUERTO, preguntar=None, reloj=time.monotonic, *, emparejador=None,
                 bus=None, estatico=None, red_local=False, forma="orbe", guardar_forma=None, autorizar=None, log=None, panel=None,
                 agentes=None):
        if len(clave or "") < LARGO_MINIMO:
            raise ValueError("el servicio no arranca sin un token largo")

        self.clave = clave.encode("utf-8")
        self.puerto = puerto
        self.preguntar = preguntar
        self.reloj = reloj
        self.emparejador = emparejador
        self.bus = bus or Bus()
        self.estatico = Path(estatico).resolve() if estatico else None
        self.red_local = bool(red_local)
        self.forma = forma if forma in FORMAS else "orbe"
        self.guardar_forma = guardar_forma
        self.autorizar = autorizar          # (accion, dispositivo_id) -> motivo de veto o "" si el motor lo permite
        self.log = log
        self.panel = panel
        self.agentes = agentes              # Peticion -> Respuesta (core/x2/equipos.py): los equipos, con SU token
        self.fallos = 0
        self._ultimo_rechazo = -1e9
        self.bloqueado_hasta = 0.0
        self._candado = threading.Lock()
        self._ocupado = threading.Semaphore(1)      # una pregunta a la vez: no se satura el modelo local

    # ------------------------------------------------------------ entrada

    def _anotar(self, evento, **datos):
        bitacora(evento, self.log, **datos)

    def _fallo(self, ip, motivo):
        with self._candado:
            self.fallos += 1

            if self.fallos >= MAX_FALLOS:
                self.fallos, self.bloqueado_hasta = 0, self.reloj() + BLOQUEO
                self._anotar("bloqueo", ip=ip, motivo=motivo)

    def _host_ok(self, host: str) -> bool:
        if host in (f"{DIRECCION}:{self.puerto}", f"localhost:{self.puerto}"):
            return True

        nombre, _, puerto = host.rpartition(":")
        return self.red_local and puerto == str(self.puerto) and _privada(nombre)

    def atender(self, peticion: Peticion) -> Respuesta:
        respuesta = self._atender(peticion)

        # L15 (la app no contesta): cómo acabó cada mensaje del chat, también los rechazados antes de llegar al modelo.
        # De otros equipos de la red solo lo que llegó a contestarse: así no llenan el log a base de rechazos.
        if peticion.ruta.partition("?")[0] == "/preguntar" and (peticion.cliente == DIRECCION or respuesta.codigo == 200):
            datos = respuesta.datos or {}
            diagnostico.anotar("L15", "resultado", codigo=respuesta.codigo, error=datos.get("error"),
                               largo_respuesta=len(str(datos.get("respuesta") or "")))

        return respuesta

    def _atender(self, peticion: Peticion) -> Respuesta:
        cabeceras = {str(k).lower(): str(v) for k, v in peticion.cabeceras.items()}
        local = peticion.cliente == DIRECCION

        if not local and not (self.red_local and _privada(peticion.cliente)):
            return Respuesta(403, {"error": "solo este equipo"})

        host = cabeceras.get("host", "").lower()

        if not self._host_ok(host):
            return Respuesta(403, {"error": "Host no permitido"})

        # El navegador manda Origin en POST aun del mismo sitio: solo se acepta el de este mismo servicio.
        if "origin" in cabeceras and cabeceras["origin"].lower() != f"http://{host}":
            return Respuesta(403, {"error": "no se atiende a navegadores"})

        if self.reloj() < self.bloqueado_hasta:
            return Respuesta(429, {"error": "demasiados intentos; espera"})

        ruta, _, consulta = peticion.ruta.partition("?")
        metodo = peticion.metodo

        # Antes de mirar tokens de dispositivo: el de un equipo no cuenta como intento fallido ni abre nada más.
        if ruta.startswith("/agente/"):
            if self.agentes is None or metodo != "POST" or consulta or ruta not in RUTAS_AGENTE:
                return Respuesta(404, {"error": "no existe"})

            return self.agentes(peticion)

        if self.estatico is not None and metodo == "GET" and not consulta_con_token(consulta):
            archivo = self._estatico(ruta)

            if archivo is not None:
                return archivo

            if ruta.startswith("/static/") or ruta == "/favicon.ico":       # lo que la app pide y no existe: 404, no un intento fallido
                return Respuesta(404, {"error": "no existe"})

        if (metodo, ruta) == ("POST", "/emparejar") and self.emparejador is not None:
            return self._emparejar(peticion, cabeceras)

        dispositivo = self._autenticar(cabeceras, local, peticion.cliente)

        if dispositivo is None:
            if ruta == "/preguntar" and self.reloj() - self._ultimo_rechazo > 60:          # uno por minuto: la LAN no infla la bitácora
                self._ultimo_rechazo = self.reloj()
                self._anotar("rechazo", donde=ruta, codigo=401)          # sin esto, un chat que no contesta no deja ni rastro

            return Respuesta(401, {"error": "sin autorización"})

        with self._candado:
            self.fallos = 0

        if (metodo, ruta) == ("GET", "/estado"):
            return Respuesta(200, {"ok": True, "pregunta": self.preguntar is not None})

        if (metodo, ruta) == ("GET", "/yo"):
            return Respuesta(200, {"dispositivo": dispositivo["nombre"], "forma": self.forma, "red_local": self.red_local})

        if (metodo, ruta) == ("GET", "/eventos"):
            # Contadores de la app (nunca texto): mensajes que no envió por estar esperando otro, y envíos cortados.
            ignorados, cortes = _entero(consulta, "ignorados"), _entero(consulta, "cortes")

            if ignorados or cortes:
                diagnostico.anotar("L15", "app_descarto", ignorados=ignorados, cortes=cortes)

            return Respuesta(200, self.bus.desde(_entero(consulta, "desde")))

        pantalla = ruta[len("/panel/"):] if ruta.startswith("/panel/") and self.panel is not None else None

        # Las pantallas enseñarán cosas tuyas (memoria, permisos) cuando se conecten: un aparato de la red no las ve.
        if pantalla is not None and not local:
            return Respuesta(403, {"error": "solo desde este equipo"})

        con_veto = ruta in ("/preguntar", "/forma") or pantalla is not None
        veto = self.autorizar(f"{metodo} {ruta}", dispositivo["id"]) if self.autorizar and con_veto else ""

        if veto:
            self._anotar("veto", donde=ruta, codigo=403, motivo=veto)
            return Respuesta(403, {"error": str(veto)[:160]})

        if (metodo, ruta) == ("POST", "/forma"):
            return self._forma(peticion.cuerpo)

        if (metodo, ruta) == ("POST", "/preguntar"):
            return self._preguntar(peticion.cuerpo, dispositivo)

        if pantalla is not None:
            return self._panel(metodo, pantalla, peticion.cuerpo, dispositivo)

        return Respuesta(404, {"error": "no existe"})

    def _panel(self, metodo: str, pantalla: str, cuerpo: bytes, dispositivo: dict) -> Respuesta:
        actual = self.panel.leer(pantalla, dispositivo["id"])

        if actual is None:
            return Respuesta(404, {"error": "no existe"})

        if metodo == "GET":
            return Respuesta(500 if "error" in actual else 200, actual)

        if metodo != "POST":
            return Respuesta(404, {"error": "no existe"})

        if len(cuerpo) > MAX_CUERPO:
            return Respuesta(413, {"error": "demasiado grande"})

        try:
            datos = json.loads(cuerpo.decode("utf-8"))
            accion, ident, valor = datos["accion"], datos.get("id", ""), datos.get("valor")
            confirmar = datos.get("confirmar")
        except (ValueError, KeyError, TypeError, RecursionError, AttributeError):
            return Respuesta(400, {"error": 'se espera {"accion": "...", "id": "...", "valor": ...}'})

        hecho, resultado = self.panel.accion(pantalla, accion, ident, valor, dispositivo["id"], confirmar)

        if not hecho:
            return Respuesta(400 if confirmar is None else 409, {"error": resultado})

        return Respuesta(202 if "confirmar" in resultado else 200, resultado)

    def _autenticar(self, cabeceras, local, ip):
        """{"id", "nombre"} del dispositivo o del token maestro (solo desde este equipo); None y un fallo contado si no."""
        tipo, _, dado = cabeceras.get("authorization", "").partition(" ")

        if tipo.lower() == "bearer":
            dado = dado.strip()

            # compare_digest sobre bytes: ni el tiempo delata el token ni un texto no ASCII lo hace fallar.
            if local and hmac.compare_digest(dado.encode("utf-8"), self.clave):
                return {"id": "maestro", "nombre": "este equipo"}

            if self.emparejador is not None and (dispositivo := self.emparejador.verificar(dado)):
                return dispositivo

        if cabeceras.get("authorization"):          # sin cabecera (un <img> de otra web, el favicon) no cuenta como intento
            self._fallo(ip, "token")

        return None

    def _emparejar(self, peticion, cabeceras) -> Respuesta:
        try:
            datos = json.loads(peticion.cuerpo.decode("utf-8")) if len(peticion.cuerpo) <= MAX_CUERPO else {}
            codigo, nombre = datos["codigo"], datos.get("nombre", "")
        except (ValueError, KeyError, TypeError, RecursionError, AttributeError):
            self._fallo(peticion.cliente, "cuerpo")
            return Respuesta(400, {"error": 'se espera {"codigo": "...", "nombre": "..."}'})

        hecho = self.emparejador.canjear(codigo, nombre, peticion.cliente) if isinstance(codigo, str) else None

        if hecho is None:
            self._fallo(peticion.cliente, "codigo")
            return Respuesta(401, {"error": "código no válido o vencido"})

        with self._candado:
            self.fallos = 0

        return Respuesta(200, {"token": hecho[1], "id": hecho[0]})

    def _forma(self, cuerpo: bytes) -> Respuesta:
        try:
            forma = json.loads(cuerpo.decode("utf-8"))["forma"]
        except (ValueError, KeyError, TypeError, RecursionError):
            return Respuesta(400, {"error": 'se espera {"forma": "orbe" | "boxer"}'})

        if forma not in FORMAS:
            return Respuesta(400, {"error": 'se espera {"forma": "orbe" | "boxer"}'})

        self.cambiar_forma(forma)
        return Respuesta(200, {"forma": forma})

    def cambiar_forma(self, forma: str):
        self.forma = forma

        if self.guardar_forma:
            try:
                self.guardar_forma(forma)
            except OSError:
                pass

        self.bus.publicar("forma", {"forma": forma})

    def _estatico(self, ruta: str) -> Respuesta | None:
        """El archivo de la app, o None si no es una ruta de la app. Solo dentro de la carpeta, solo extensiones conocidas."""
        relativa = "index.html" if ruta == "/" else ruta[len("/static/"):] if ruta.startswith("/static/") else None

        if not relativa or "\\" in relativa or ".." in relativa.split("/") or relativa.startswith("/"):
            return None

        destino = (self.estatico / relativa)

        try:
            destino = destino.resolve(strict=True)
            destino.relative_to(self.estatico)
            tipo = TIPOS.get(destino.suffix.lower())

            if tipo is None or not destino.is_file() or destino.stat().st_size > MAX_ESTATICO:
                return None

            return Respuesta(200, {}, destino.read_bytes(), tipo, dict(SEGURIDAD))
        except (OSError, ValueError):
            return None

    def _preguntar(self, cuerpo: bytes, dispositivo=None) -> Respuesta:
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

        if not self._ocupado.acquire(blocking=False):
            return Respuesta(429, {"error": "estoy contestando otra pregunta"})

        # Lo que llega es texto de otro programa. Quien conecte `preguntar` no puede pasarlo a Brain.process (que
        # ejecuta órdenes y acepta confirmaciones): solo a una respuesta sin herramientas.
        try:
            self.bus.publicar("estado", {"estado": "pensando"})
            self._anotar("pregunta", id=(dispositivo or {}).get("id", ""), largo=len(texto))
            inicio = time.monotonic()
            diagnostico.anotar("L15", "llego", largo=len(texto))          # sin «resultado» detrás: el modelo sigue o se colgó
            respuesta = str(self.preguntar(texto))

            if not respuesta.strip():
                # Una burbuja vacía parece que Asia no contesta: se dice que no hubo texto.
                self._anotar("sin_texto", donde="/preguntar")
                diagnostico.anotar("L15", "respuesta_vacia", segundos=time.monotonic() - inicio)
                respuesta = "No tengo respuesta para eso ahora: mira la terminal de Asia por si pasó algo."

            diagnostico.anotar("L15", "contestado", segundos=time.monotonic() - inicio)
            self.bus.publicar("estado", {"estado": "hablando"})
            return Respuesta(200, {"respuesta": respuesta})
        except Exception as error:
            self._anotar("error", donde="/preguntar", codigo=500, tipo=type(error).__name__)
            diagnostico.anotar("L15", "excepcion", error=diagnostico.excepcion(error))
            return Respuesta(500, {"error": "no pude contestar"})
        finally:
            self._ocupado.release()
            self.bus.publicar("estado", {"estado": "libre"})


def _entero(consulta: str, nombre: str) -> int:
    for par in consulta.split("&"):
        clave, _, valor = par.partition("=")

        if clave == nombre and valor.isdecimal() and len(valor) < 12:
            return int(valor)

    return 0


def consulta_con_token(consulta: str) -> bool:
    """Un token en la dirección acabaría en historiales y bitácoras: ninguna ruta lo acepta ahí."""
    return "token=" in consulta.lower()


def limite_cuerpo(metodo: str, ruta: str) -> int:
    """Cuánto se lee antes de saber quién es: solo el resultado de un equipo pasa del tope corto."""
    return MAX_CUERPO_RESULTADO if (metodo, ruta) == ("POST", "/agente/resultado") else MAX_CUERPO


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

            if not 0 <= largo <= limite_cuerpo(self.command, self.path):
                respuesta = Respuesta(413, {"error": "tamaño no válido"})
            else:
                respuesta = servicio.atender(Peticion(self.command, self.path, dict(self.headers.items()),
                                                      self.rfile.read(largo), self.client_address[0]))

            if respuesta.cuerpo is not None:
                datos, tipo = respuesta.cuerpo, respuesta.tipo
            else:
                datos, tipo = json.dumps(respuesta.datos, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"

            self.send_response(respuesta.codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(datos)))

            for nombre, valor in respuesta.extra.items():
                self.send_header(nombre, valor)

            try:
                self.end_headers()
                self.wfile.write(datos)
            except OSError as error:                      # la app cerró la conexión antes de recibir la respuesta
                if self.path.startswith("/preguntar"):
                    diagnostico.anotar("L15", "no_se_entrego", tipo=type(error).__name__, codigo=respuesta.codigo)

                raise

        do_GET = do_POST = _atender

    return Manejador


class _Local(ThreadingHTTPServer):
    allow_reuse_address = False     # en Windows, reutilizar dejaría que otro programa tome el mismo puerto
    daemon_threads = True


def ajustes(settings) -> dict:
    """settings["servidor_2x"] ({"red_local": bool, "puerto": int}); lo que no sea de ese tipo se ignora."""
    datos = settings.get("servidor_2x") if hasattr(settings, "get") else None
    datos = datos if isinstance(datos, dict) else {}
    puerto = datos.get("puerto")
    return {"red_local": datos.get("red_local") is True,
            "puerto": puerto if isinstance(puerto, int) and not isinstance(puerto, bool) and 1024 <= puerto <= 65535 else PUERTO}


def motor_autorizar(settings, engine):
    """El veto por petición: el motor de permisos decide si un cliente puede preguntar o cambiar la forma. Sin nadie
    que conteste (ask=None), todo lo que el motor preguntaría se niega: un cliente remoto no aprueba nada."""
    """`engine` puede ser el motor o una función que dé el vigente."""
    def autorizar(accion, dispositivo):
        # engine.veto no deja ninguna pregunta pendiente: desde el hilo HTTP no puede anular la que contestas en la terminal.
        if not flag_2x.activo(settings):
            return comun.FLAG_APAGADO

        try:
            motor = engine() if callable(engine) else engine
        except (OSError, ValueError, KeyError, TypeError):
            return "no pude leer tus permisos"

        if comun.modo(settings) == "local" or getattr(motor, "mode", "normal") == "local":
            return comun.MODO_LOCAL

        objetivo = "".join(c for c in f"{accion}:{dispositivo}" if c.isalnum() or c in " :_-")      # sin «/»: no es una ruta
        decision = motor.veto(Request("servidor", "leer", objetivo, nivel=LEER, origen="servidor"))
        return "" if decision is None else (decision.motivo or "el motor de permisos lo veta")

    return autorizar


def encender(settings, engine, ask=None, *, puerto=None, preguntar=None, ruta_token=None, fabrica=_Local,
             emparejador=None, bus=None, estatico=None, forma="orbe", guardar_forma=None, log=None, pregunta=None,
             panel=None, agentes=None, vigente=None):
    """(servidor, "") tras tu «sí», o (None, motivo). No arranca el bucle: quien llama decide servir_forever().

    El token no se crea ni se lee antes del «sí». Con "red_local": true en tus ajustes hace falta además un segundo «sí»
    que nombra la red; sin él (o con el modo local) se queda en 127.0.0.1 solo si lo pides: aquí se niega."""
    ajuste = ajustes(settings)
    puerto = puerto or ajuste["puerto"]
    paso = puerta(settings, engine, Request(
        "servicio", "ejecutar", f"{DIRECCION}:{puerto}", nivel=EJECUTAR, origen="servidor",
        pregunta=pregunta or f"¿Enciendo el servicio de Asia en {DIRECCION}:{puerto}?",
        detalle="Solo este equipo, con token. No ejecuta ni lee archivos."), ask, red=True)

    if not paso:
        return None, paso.motivo or "sin tu sí"

    red_local = ajuste["red_local"]

    if red_local:
        paso = puerta(settings, engine, Request(
            "servicio", "red", f"red local:{puerto}", nivel=RED, origen="servidor",
            pregunta=f"¿Dejo que otros aparatos de tu red local se emparejen con Asia (puerto {puerto})?",
            detalle="Quien tenga un código que tú le des podrá preguntarle a Asia, y los equipos que diste de alta podrán "
                    "recoger las órdenes que apruebes y mandar sus resultados. Sin cifrado (HTTP): solo en una red tuya y de "
                    "confianza. Puedes revocar cada dispositivo con /servidor revocar."), ask, red=True)

        if not paso:
            return None, paso.motivo or "sin tu sí para la red local"

    # CLOUDFLARE: aquí entraría la entrada remota firmada (core/x2/cloudflare.py); hoy no hay nada que enganchar.
    try:
        servicio = Servicio(token(ruta_token), puerto, preguntar, emparejador=emparejador, bus=bus, estatico=estatico,
                            red_local=red_local, forma=forma, guardar_forma=guardar_forma, log=log,
                            autorizar=motor_autorizar(settings, vigente or engine), panel=panel, agentes=agentes)
        servidor = fabrica(("0.0.0.0" if red_local else DIRECCION, puerto), _manejador(servicio))
        servidor.servicio = servicio
        bitacora("encendido", log, red_local=red_local, puerto=puerto)
        return servidor, ""
    except (OSError, ValueError) as error:
        return None, f"no pude encenderlo ({type(error).__name__})"
