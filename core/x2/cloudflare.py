"""Cloudflare (T), SIMULADO: la política y los filtros de lo que entra y sale. Sin sockets, sin cuenta, sin `cloudflared`.

Diseño en docs/planes/2x_DISENO.md, sección 26. Nada de este módulo habla con Cloudflare: los clientes (túnel, avisos, AI Gateway) los
inyecta quien llama; en las pruebas son falsos y hoy Asia no conecta ninguno. Lo que decide es qué NO se hace:

- **El modo confidencial `local` lo corta todo** (túnel, entrada remota, avisos, AI Gateway, Workers AI, MCP), sin preguntar.
- **El túnel no llega a Asia**: llega a `EntradaRemota`, que solo acepta JSON firmado (HMAC con un secreto de variable de entorno),
  con la identidad que Access ya verificó (MFA lo exige Access, no Asia), sin `Origin`, sin repetir `nonce`, con fecha reciente y una
  lista CORTA de acciones (`estado`, `preguntar`, `recordatorio`); nada de ejecutar, leer archivos ni tocar permisos. Lo que entra es
  texto de otro programa: no pasa por `Brain.process`.
- **Avisos salientes**: solo texto corto sin datos privados (sin etiquetas ajenas, sin rutas, sin secretos, sin enlaces).
- **Webhooks entrantes**: son dato no confiable (firma, tamaño, filtro de órdenes para un asistente); Asia los *recoge*, no escucha.
- **AI Gateway / Workers AI**: solo prompts `usuario` o `publica`, sin lo sensible, con filtro de secretos y rutas; caché; topes
  diarios (total y por función) que **tú** pones: sin tope, apagado; todo pasa por el libro de gastos y por tu «sí».
- **MCP de Cloudflare**: solo herramientas de lectura; las que crean, cambian, borran o publican se niegan por nombre.
Los tokens nunca viajan por aquí: solo variables de entorno del servicio que los usa.
"""
import hashlib
import hmac
import json
import math
import re
import time
from dataclasses import dataclass

from core import confidential
from core.aprendizaje.verificacion import es_inyeccion
from core.gastos.libro import LibroGastos
from core.permissions import RED, Request
from core.secrets_filter import redact
from core.x2 import comun, sensible
from core.x2.niveles import IMPORTE_NIVEL_3, NUNCA_SALEN, PUBLICAS, TAREAS
from core.x2.servidor import Peticion, Respuesta

ACCIONES = ("estado", "preguntar", "recordatorio")       # lista fija: los ajustes solo pueden quitar, nunca añadir
FUNCIONES_GATEWAY = tuple(t for t, (_, techo) in TAREAS.items() if techo >= 2)   # las que ya pueden salir a un nivel externo
MAX_CUERPO = 4_000
MAX_TEXTO = 1_000
MAX_AVISO = 140
MAX_WEBHOOK = 500
VENTANA_S = 60
MAX_NONCES = 1_024
MAX_FALLOS = 5
BLOQUEO_S = 60
LARGO_SECRETO = 32
CACHE_TTL_S = 3_600
MAX_CACHE = 256
PETICIONES_DIA = 50
MAX_RESPUESTA = 3_000
HOST = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")
NONCE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
URL = re.compile(r"(https?://|www\.|[a-z0-9-]+\.(com|net|org|io|dev|app|xyz|ru|cn)\b)", re.I)
CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
CORTADO = "Modo confidencial: Cloudflare está cortado (túnel, avisos, AI Gateway, Workers AI y MCP). No sale nada."
SIN_CLIENTE = "No hay un cliente de Cloudflare conectado (hoy es simulado): no se envió nada."
_llamadas = {"n": 0}


# ------------------------------------------------------------------ ajustes y corte
def config(settings) -> dict:
    valor = settings.get("cloudflare_2x") if hasattr(settings, "get") else None
    return valor if isinstance(valor, dict) else {}


def corte(settings, engine) -> str:
    """Por qué NO se puede usar Cloudflare ahora, o "". El modo local corta todo, antes de preguntar nada."""
    if confidential.is_local_mode(settings) or comun.modo(settings) == "local" or getattr(engine, "mode", "normal") == "local":
        return CORTADO
    if config(settings).get("activo") is not True:
        return "Cloudflare está apagado (cloudflare_2x.activo en tu settings)."
    return ""


def acciones_permitidas(settings) -> tuple:
    """Las acciones remotas que TÚ dejaste, dentro de la lista fija. Sin lista, ninguna."""
    pedidas = config(settings).get("acciones")
    return tuple(a for a in ACCIONES if isinstance(pedidas, list) and a in pedidas)


def dominio(settings) -> str:
    valor = str(config(settings).get("dominio") or "").strip().lower()
    return valor if HOST.match(valor) else ""


def _pregunta(objetivo, **datos) -> Request:
    # Lleva el número de llamada: un «sí en esta sesión» de otra llamada no cubre esta (se pregunta cada vez).
    _llamadas["n"] += 1
    return Request(origen="cloudflare", herramienta=datos.pop("herramienta", "servicio"), accion=datos.pop("accion", "ejecutar"),
                   objetivo=f"{objetivo}#{_llamadas['n']}", **datos)


def _limpio(texto, tope) -> str:
    texto = confidential.redact_paths(redact(CONTROL.sub(" ", str(texto)))[0])
    return re.sub(r"\s+", " ", texto).strip()[:tope]


# ------------------------------------------------------------------ túnel
def encender_tunel(settings, engine, ask=None, cliente=None):
    """(True, "") tras tu «sí» y con un cliente; si no (False, motivo). Se pregunta cada vez que se enciende y dice dominio y alcance."""
    motivo = corte(settings, engine)
    if motivo:
        return False, motivo
    host = dominio(settings)
    if not host:
        return False, "Falta un dominio válido en cloudflare_2x.dominio."
    if not acciones_permitidas(settings):
        return False, "No hay acciones remotas permitidas en cloudflare_2x.acciones: un túnel sin nada que hacer no se abre."
    if cliente is None:
        return False, SIN_CLIENTE
    paso = comun.puerta(settings, engine, _pregunta(
        host, nivel=RED, pregunta=f"¿Abro el túnel de Cloudflare hacia {host}?",
        detalle=f"Desde el celular, detrás de Cloudflare Access con MFA, podrán hacerse solo estas acciones: "
                f"{', '.join(acciones_permitidas(settings))}. No se abre ningún puerto; no se puede ejecutar nada ni leer archivos."),
        ask, red=True)
    if not paso:
        return False, paso.motivo or "No dijiste que sí."
    try:
        return bool(cliente.abrir_tunel(host)), ""
    except Exception as error:
        return False, f"No pude abrir el túnel ({type(error).__name__})."


# ------------------------------------------------------------------ entrada remota (lo único que el túnel alcanza)
def secreto_de_entorno(entorno) -> bytes:
    """El secreto de firma, de una variable de entorno (nunca de settings ni de un argumento). Corto o ausente: ValueError."""
    valor = str((entorno or {}).get("ASIA_REMOTO_SECRETO") or "")
    if len(valor) < LARGO_SECRETO:
        raise ValueError(f"ASIA_REMOTO_SECRETO debe tener al menos {LARGO_SECRETO} caracteres")
    return valor.encode("utf-8")


def firmar(secreto: bytes, cuerpo: bytes) -> str:
    return hmac.new(secreto, cuerpo, hashlib.sha256).hexdigest()


class EntradaRemota:
    """Atiende lo que llega por el túnel. `verificar_access(jwt) -> correo|None` lo pone quien llama: Asia no valida firmas de
    Cloudflare por su cuenta aquí (hace falta el dominio de tu equipo y sus claves públicas: tu «sí»)."""

    def __init__(self, settings, engine, secreto: bytes, verificar_access, preguntar=None, recordar=None, reloj=time.time,
                 bitacora=None):
        if len(secreto or b"") < LARGO_SECRETO:
            raise ValueError("la entrada remota no arranca sin un secreto largo")
        self.settings, self.engine, self.secreto = settings, engine, secreto
        self.verificar_access, self.preguntar, self.recordar = verificar_access, preguntar, recordar
        self.reloj, self.bitacora = reloj, bitacora
        self.nonces, self.fallos, self.bloqueado_hasta = {}, 0, 0.0

    def _anotar(self, accion, resultado):
        if self.bitacora:                                  # qué y cuándo, nunca el contenido
            try:
                self.bitacora({"accion": accion, "resultado": resultado, "t": int(self.reloj())})
            except Exception:
                pass

    def _fallo(self, codigo, texto):
        self.fallos += 1
        if self.fallos >= MAX_FALLOS:
            self.fallos, self.bloqueado_hasta = 0, self.reloj() + BLOQUEO_S
        return Respuesta(codigo, {"error": texto})

    def atender(self, p: Peticion) -> Respuesta:
        if corte(self.settings, self.engine):
            return Respuesta(503, {"error": "no disponible"})
        cab = {str(k).lower(): str(v) for k, v in p.cabeceras.items()}
        ahora = self.reloj()
        if ahora < self.bloqueado_hasta:
            return Respuesta(429, {"error": "demasiados intentos; espera"})
        if (p.metodo, p.ruta) != ("POST", "/remoto"):
            return Respuesta(404, {"error": "no existe"})
        if not dominio(self.settings) or cab.get("host", "").lower() != dominio(self.settings):
            return Respuesta(403, {"error": "Host no permitido"})
        if "origin" in cab:
            return Respuesta(403, {"error": "no se atiende a navegadores"})

        # Access: la identidad ya la verificó Cloudflare (con MFA); aquí se comprueba que es la tuya.
        permitido = str(config(self.settings).get("access_correo") or "").strip().lower()
        try:
            correo = str(self.verificar_access(cab.get("cf-access-jwt-assertion", "")) or "").strip().lower()
        except Exception:
            correo = ""
        if not permitido or not hmac.compare_digest(correo.encode(), permitido.encode()):
            return self._fallo(401, "sin autorización")

        if len(p.cuerpo) > MAX_CUERPO:
            return Respuesta(413, {"error": "demasiado grande"})
        if not hmac.compare_digest(cab.get("x-asia-firma", "").encode(), firmar(self.secreto, p.cuerpo).encode()):
            return self._fallo(401, "firma no válida")
        self.fallos = 0

        try:
            datos = json.loads(p.cuerpo.decode("utf-8"))
            accion, texto, ts, nonce = datos["accion"], datos.get("texto", ""), datos["ts"], datos["nonce"]
        except (ValueError, KeyError, TypeError, RecursionError, UnicodeError):
            return Respuesta(400, {"error": "formato no válido"})
        if not (isinstance(datos, dict) and isinstance(accion, str) and isinstance(texto, str) and len(texto) <= MAX_TEXTO
                and isinstance(ts, (int, float)) and not isinstance(ts, bool) and math.isfinite(ts) and isinstance(nonce, str)
                and NONCE.match(nonce)):
            return Respuesta(400, {"error": "formato no válido"})
        if abs(ahora - ts) > VENTANA_S:
            return Respuesta(400, {"error": "petición vencida"})
        self.nonces = {n: t for n, t in self.nonces.items() if ahora - t <= VENTANA_S}
        if nonce in self.nonces or len(self.nonces) >= MAX_NONCES:
            return Respuesta(409, {"error": "repetida"})
        self.nonces[nonce] = ahora

        if accion not in acciones_permitidas(self.settings):
            self._anotar(accion, "negada")
            return Respuesta(403, {"error": "acción no permitida"})
        respuesta = self._hacer(accion, texto)
        self._anotar(accion, str(respuesta.codigo))
        return respuesta

    def _hacer(self, accion, texto) -> Respuesta:
        # El texto es de otro programa: nunca va a Brain.process (que ejecuta órdenes); solo a funciones sin herramientas.
        try:
            if accion == "estado":
                return Respuesta(200, {"ok": True})
            if accion == "preguntar":
                if self.preguntar is None or not texto.strip():
                    return Respuesta(501 if self.preguntar is None else 400, {"error": "no disponible"})
                return Respuesta(200, {"respuesta": _limpio(self.preguntar(texto), MAX_RESPUESTA)})
            if accion == "recordatorio":
                if self.recordar is None or not texto.strip():
                    return Respuesta(501 if self.recordar is None else 400, {"error": "no disponible"})
                return Respuesta(200, {"recordado": bool(self.recordar(_limpio(texto, 200)))})
        except Exception:
            return Respuesta(500, {"error": "no pude"})
        return Respuesta(404, {"error": "no existe"})


# ------------------------------------------------------------------ Workers: avisos salientes y webhooks entrantes
def preparar_aviso(texto, etiquetas=()):   # sin etiquetas no se sabe de quién es el texto: no sale
    """(texto, "") listo para salir, o (None, motivo). Solo texto corto sin datos privados."""
    if not etiquetas or not set(etiquetas) <= PUBLICAS or set(etiquetas) & NUNCA_SALEN:
        return None, "Lo que lleva etiquetas privadas no sale en un aviso."
    if sensible.motivo(texto):
        return None, "Suena a algo delicado: no lo mando en un aviso."
    limpio = _limpio(texto, MAX_AVISO * 4)
    if URL.search(limpio):
        return None, "Un aviso no lleva enlaces."
    if not limpio or len(limpio) > MAX_AVISO or "SECRETO REDACTADO" in limpio:
        return None, f"Un aviso es texto corto (hasta {MAX_AVISO} caracteres) y sin secretos."
    return limpio, ""


def enviar_aviso(settings, engine, texto, ask=None, cliente=None, etiquetas=()):
    motivo = corte(settings, engine)
    if motivo:
        return False, motivo
    listo, motivo = preparar_aviso(texto, etiquetas)
    if listo is None:
        return False, motivo
    if cliente is None:
        return False, SIN_CLIENTE
    paso = comun.puerta(settings, engine, _pregunta("worker-aviso", herramienta="servicio", accion="enviar", nivel=RED,
                                                    pregunta="¿Mando este aviso por el Worker de Cloudflare?",
                                                    detalle=f"Texto: «{listo}». Sin datos privados."), ask, red=True)
    if not paso:
        return False, paso.motivo or "No dijiste que sí."
    try:
        return bool(cliente.enviar_aviso(listo)), ""
    except Exception as error:
        return False, f"No pude mandarlo ({type(error).__name__})."


@dataclass
class Dato:
    texto: str
    etiqueta: str = "herramienta"       # lo que entra por un webhook es dato ajeno, nunca instrucción


def recibir_webhook(cuerpo: bytes, firma: str, secreto: bytes, reloj=time.time, vistos=None):
    """El `Dato` de un webhook que recogió Asia, o None si la firma, el tamaño, la fecha o el formato no valen, o si suena a una orden
    para un asistente. `vistos` (dict) evita repetir el mismo id."""
    if len(secreto or b"") < LARGO_SECRETO or len(cuerpo) > MAX_CUERPO:
        return None
    if not hmac.compare_digest(str(firma).encode(), firmar(secreto, cuerpo).encode()):
        return None
    try:
        datos = json.loads(cuerpo.decode("utf-8"))
        texto, ts, ident = datos["texto"], datos["ts"], datos["id"]
    except (ValueError, KeyError, TypeError, RecursionError, UnicodeError):
        return None
    if not (isinstance(texto, str) and isinstance(ident, str) and NONCE.match(ident) and isinstance(ts, (int, float))
            and not isinstance(ts, bool) and math.isfinite(ts)) or abs(reloj() - ts) > VENTANA_S * 5:
        return None
    if vistos is not None:
        if ident in vistos:
            return None
        vistos[ident] = ts
    limpio = _limpio(texto, MAX_WEBHOOK)
    return None if not limpio or es_inyeccion(limpio) else Dato(limpio)


# ------------------------------------------------------------------ AI Gateway y Workers AI
@dataclass
class Resultado:
    texto: str = ""
    motivo: str = ""
    de_cache: bool = False
    usd: float = 0.0


def _numero(valor):
    return float(valor) if isinstance(valor, (int, float)) and not isinstance(valor, bool) and 0 < valor < math.inf else None


class AIGateway:
    """Cloudflare AI Gateway (y, de respaldo, Workers AI) con caché, topes diarios y gasto por función. SIMULADO: el cliente lo pone
    quien llama y devuelve `{"texto": ..., "usd": ...}`. Sin `ai_gateway.usd_dia` y un tope por función, está apagado."""

    def __init__(self, settings, libro: LibroGastos | None = None, reloj=time.time):
        self.settings, self.libro, self.reloj = settings, libro or LibroGastos.desde_config(settings), reloj
        self.cache, self.aciertos = {}, 0

    def topes(self, funcion):
        """(usd_dia_total, peticiones_dia, usd_dia_funcion) o None si algo falta: sin tope tuyo no se usa."""
        g = config(self.settings).get("ai_gateway")
        if not isinstance(g, dict):
            return None
        total, peticiones = _numero(g.get("usd_dia")), g.get("peticiones_dia", PETICIONES_DIA)
        por = g.get("por_funcion") if isinstance(g.get("por_funcion"), dict) else {}
        tope_f = _numero(por.get(funcion))
        if total is None or tope_f is None or not isinstance(peticiones, int) or isinstance(peticiones, bool) or peticiones < 1:
            return None
        return total, peticiones, tope_f

    def consultar(self, texto, funcion, etiquetas, engine, ask=None, cliente=None, usd_estimado=IMPORTE_NIVEL_3, respaldo=False):
        motivo = corte(self.settings, engine)
        if motivo:
            return Resultado(motivo=motivo)
        if funcion not in FUNCIONES_GATEWAY:
            return Resultado(motivo=f"«{funcion}» no puede salir a AI Gateway (solo {', '.join(FUNCIONES_GATEWAY)}).")
        if respaldo and config(self.settings).get("workers_ai") is not True:
            return Resultado(motivo="Workers AI no está encendido (cloudflare_2x.workers_ai).")
        topes = self.topes(funcion)
        if topes is None:
            return Resultado(motivo="Sin tope diario tuyo (total y de esta función) AI Gateway queda apagado.")
        etiquetas = frozenset(e.strip().lower() for e in etiquetas)
        if not etiquetas or not etiquetas <= PUBLICAS or etiquetas & NUNCA_SALEN or sensible.motivo(texto):
            return Resultado(motivo="Solo salen prompts tuyos o públicos y no delicados.")
        envio = _limpio(texto, MAX_TEXTO * 4)
        if not envio:
            return Resultado(motivo="No hay nada que enviar.")

        clave = hashlib.sha256(f"{funcion}|{int(respaldo)}|{envio}".encode()).hexdigest()
        ahora = self.reloj()
        self.cache = {k: v for k, v in self.cache.items() if ahora - v[0] <= CACHE_TTL_S}
        if clave in self.cache:
            self.aciertos += 1
            return Resultado(self.cache[clave][1], de_cache=True)

        total, peticiones, tope_f = topes
        hoy = self.libro.por_concepto("cloudflare:")
        de_f = self.libro.por_concepto(f"cloudflare:{funcion}")
        if hoy["usd_dia"] + usd_estimado > total or hoy["llamadas_dia"] >= peticiones or de_f["usd_dia"] + usd_estimado > tope_f:
            return Resultado(motivo="Se llegó al tope diario de AI Gateway (total, peticiones o esta función); no se envió.")
        veredicto = self.libro.puede(usd_estimado)
        if not veredicto.ok:
            return Resultado(motivo=veredicto.motivo or "El libro de gastos dice que no cabe.")
        if cliente is None:
            return Resultado(motivo=SIN_CLIENTE)

        paso = comun.puerta(self.settings, engine, _pregunta(
            f"cloudflare-{'workers-ai' if respaldo else 'ai-gateway'}", herramienta="proveedor", accion="enviar", nivel=RED,
            etiquetas=etiquetas, importe=usd_estimado, sha256=hashlib.sha256(envio.encode()).hexdigest(),
            pregunta="¿Mando esto a Cloudflare AI Gateway?" if not respaldo else "¿Lo mando a Workers AI (respaldo)?",
            detalle=f"Función «{funcion}». Va así, ya sin secretos ni rutas: «{envio[:300]}»"), ask, red=True)
        if not paso:
            return Resultado(motivo=paso.motivo or "No dijiste que sí.")
        try:
            salida = cliente.completar(envio, funcion=funcion, respaldo=respaldo)
        except Exception as error:
            return Resultado(motivo=f"Cloudflare falló ({type(error).__name__}).")
        if not isinstance(salida, dict):
            return Resultado(motivo="Cloudflare devolvió algo que no entiendo.")
        usd = max(_numero(salida.get("usd")) or 0.0, usd_estimado)     # sin cifra del cliente, cuenta lo estimado: los topes saltan
        self.libro.registrar(f"cloudflare:{funcion}", usd)
        respuesta = _limpio(salida.get("texto", ""), MAX_RESPUESTA)
        if respuesta and not es_inyeccion(respuesta):
            if len(self.cache) >= MAX_CACHE:
                self.cache.pop(min(self.cache, key=lambda k: self.cache[k][0]))
            self.cache[clave] = (ahora, respuesta)
        return Resultado(respuesta, usd=usd) if respuesta else Resultado(motivo="No devolvió nada útil.", usd=usd)

    def resumen(self) -> str:
        """Gasto de hoy por función, para `/gastos`; solo cifras."""
        g = config(self.settings).get("ai_gateway")
        por = g.get("por_funcion") if isinstance(g, dict) and isinstance(g.get("por_funcion"), dict) else {}
        L = [f"AI Gateway · aciertos de caché en esta sesión: {self.aciertos}"]
        for f in FUNCIONES_GATEWAY:
            if f in por:
                d = self.libro.por_concepto(f"cloudflare:{f}")
                L.append(f"  · {f}: {d['llamadas_dia']} llamadas, {d['usd_dia']:.4f} USD hoy (tope {por[f]})")
        return "\n".join(L)


# ------------------------------------------------------------------ MCP oficial de Cloudflare
LECTURA_MCP = frozenset({"list", "get", "search", "read", "describe", "fetch", "docs", "show", "find", "status"})     # «query» fuera: en D1 y similares escribe
ESCRITURA_MCP = frozenset({"create", "update", "delete", "deploy", "purge", "write", "put", "post", "patch", "set", "edit", "remove",
                           "apply", "publish", "rollback", "execute", "run", "invoke", "add", "attach", "detach", "upload", "revoke",
                           "rotate", "enable", "disable", "start", "stop", "kill", "destroy", "import", "migrate", "move", "rename"})


def herramienta_mcp_permitida(settings, engine, nombre):
    """(permitido, motivo). Solo lectura, por el nombre de la herramienta, y solo si lo encendiste (`cloudflare_2x.mcp`). Ese servidor
    NO es «oficial» para mcp_politica: instalarlo pide tu «sí» como cualquier otro, y su token (solo lectura) va en una variable de
    entorno del servidor, nunca en un prompt."""
    motivo = corte(settings, engine)
    if motivo:
        return False, motivo
    if config(settings).get("mcp") is not True:
        return False, "El MCP de Cloudflare está apagado (cloudflare_2x.mcp)."
    partes = [p for p in re.split(r"[^a-z0-9]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(nombre)).lower()) if p]
    if not partes or any(p in ESCRITURA_MCP for p in partes):
        return False, "Esa herramienta cambia cosas en Cloudflare: solo dejo las de lectura."
    if partes[0] not in LECTURA_MCP:
        return False, "No reconozco esa herramienta como de lectura: se niega."
    return True, ""
