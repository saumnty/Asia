"""Capa común de proveedores de modelos (2.0, bloque 3).

Local (Ollama) y nube (Gemini, OpenRouter) con la misma interfaz, selección por tarea y modo
confidencial, respaldo ante fallos y control de gastos. Nada se conecta a Brain todavía: el punto
de entrada es `crear_capa`, que devuelve None mientras el flag `asia_2_0` esté apagado.

Reglas: los adaptadores son perezosos (importar no crea clientes ni toca la red); un proveedor
externo solo se usa si el motor de permisos lo permite (herramienta "proveedor", acción "enviar",
con las etiquetas de procedencia del contenido; con costo > 0, `importe=` y el motor pregunta
siempre); el registro de gastos y los intentos nunca guardan texto de mensajes ni claves.
"""
import hashlib
import ipaddress
import math
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlparse

from core.audit import log_external_send, prompt_hash
from core.gastos.libro import LibroGastos
from core.permissions import Request
from core.provenance import DESCONOCIDO
from core.secrets_filter import redact_messages

DOMINIOS = ("general", "codigo", "matematicas")
MODOS = ("normal", "local", "abierto")
AVISO_PORCENTAJE = 0.8
SALIDA_ESTIMADA = 500          # tokens de salida que se suponen si no se pide max_tokens
IMPORTE_SIN_TARIFA = 0.01      # USD que se pregunta por un externo sin tarifa (pregunta siempre; el USD registrado sigue siendo 0)

CONFIG_BASE = {
    "cadenas": {"general": ["ollama", "gemini"], "codigo": ["ollama", "gemini"],
                "matematicas": ["ollama", "gemini"]},
    "cadenas_calidad": {"general": ["gemini", "openrouter", "ollama"],
                        "codigo": ["openrouter", "gemini", "ollama"],
                        "matematicas": ["openrouter", "gemini", "ollama"]},
    "tarifas": {},                       # {"gemini": {"entrada": 0.30, "salida": 2.50}} USD por 1M tokens
    "presupuesto": {"dia": None, "mes": 5.0},    # USD; None = sin tope. Por defecto, 5 USD al mes (aviso al 80 %)
    "timeout": 120.0,                    # segundos por proveedor
    "limites_uso": {"llamadas_mes": None, "tokens_mes": None},   # tope opcional de llamadas/tokens externos (None = sin tope)
}


def estimar_tokens(texto: str) -> int:
    """Estimación barata (~4 caracteres por token): sirve para avisos y topes, no para facturar."""
    return max(1, len(texto) // 4) if texto else 0


def _texto(mensajes) -> str:
    return "\n".join(str(m.get("content", "")) for m in mensajes)


def hash_prompt(mensajes) -> str:
    return hashlib.sha256(_texto(mensajes).encode("utf-8")).hexdigest()[:16]


@dataclass
class Respuesta:
    texto: str
    proveedor: str
    tokens_in: int = 0
    tokens_out: int = 0
    usd: float = 0.0
    segundos: float = 0.0
    intentos: list = field(default_factory=list)   # [{"proveedor", "resultado", "motivo"}]
    avisos: list = field(default_factory=list)

    def __repr__(self):
        return f"Respuesta(proveedor={self.proveedor!r}, usd={self.usd:.6f}, intentos={len(self.intentos)})"


class ErrorProveedores(RuntimeError):
    """Ningún proveedor respondió. `intentos` dice qué se probó y por qué falló (sin contenido)."""

    def __init__(self, intentos):
        self.intentos = intentos
        resumen = "; ".join(f"{i['proveedor']}: {i['motivo']}" for i in intentos) or "sin candidatos"
        super().__init__(f"Ningún proveedor respondió ({resumen}).")


# ---------------------------------------------------------------- proveedores

class Proveedor:
    """Interfaz común. `local` True si el contenido no sale de esta máquina."""
    nombre = ""
    local = True

    def disponible(self) -> bool:
        return True

    def completar(self, mensajes, **opciones) -> str:
        raise NotImplementedError

    def __repr__(self):
        return f"{type(self).__name__}({self.nombre!r})"


class _Perezoso(Proveedor):
    """Crea el proveedor real la primera vez que se usa, nunca al importar ni al construir."""

    def __init__(self, fabrica=None):
        self._fabrica = fabrica
        self._real = None

    def _crear(self):
        raise NotImplementedError

    def _obtener(self):
        if self._real is None:
            self._real = self._fabrica() if self._fabrica else self._crear()
        return self._real

    def completar(self, mensajes, **opciones) -> str:
        permitidas = ("on_chunk", "review", "model", "think", "max_tokens")
        return self._obtener().complete(mensajes, **{k: v for k, v in opciones.items() if k in permitidas})


def _host_loopback(host) -> bool:
    """True si el host de Ollama es esta máquina (localhost o dirección loopback); sin host, el de siempre."""
    if not host:
        return True
    texto = str(host)
    nombre = (urlparse(texto if "//" in texto else f"//{texto}").hostname or "").lower()
    if nombre == "localhost":
        return True
    try:
        return ipaddress.ip_address(nombre).is_loopback
    except ValueError:
        return False


class OllamaAdaptador(_Perezoso):
    nombre = "ollama"

    def __init__(self, fabrica=None, host=None):
        super().__init__(fabrica)
        self.host = host
        self.local = _host_loopback(host)      # un host remoto cuenta como externo

    def _crear(self):
        from providers.ollama_provider import OllamaProvider
        return OllamaProvider()


class GeminiAdaptador(_Perezoso):
    nombre, local = "gemini", False

    def motivo_no_disponible(self) -> str:
        return "" if self.disponible() else "falta GEMINI_API_KEY en el entorno"

    def disponible(self) -> bool:
        # Solo mira que exista la variable (sin leerla ni guardarla); con fábrica inyectada, sí.
        return bool(self._fabrica or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))

    def _crear(self):
        from providers.gemini_provider import GeminiProvider
        return GeminiProvider()

    def enviado(self, mensajes) -> list:
        """Lo que sale de verdad: sin secretos (2x_DISENO 17.4, punto 4). De aquí sale el hash de la bitácora."""
        return redact_messages(list(mensajes))[0]

    def completar(self, mensajes, **opciones) -> str:
        return super().completar(self.enviado(mensajes), **opciones)


class OpenRouterAdaptador(Proveedor):
    """OpenRouter. Sin cliente inyectado no está disponible y no hace red. El cliente es un objeto con
    `complete(mensajes, **opciones) -> str` (providers/openrouter_provider.py); si trae `disponible()` y
    `ultimo_uso` ({"tokens_in", "tokens_out", "usd"}), se usan.

    Antes de salir, el contenido pasa por el filtro de secretos y cada envío queda en la bitácora de envíos
    externos (sin texto). El permiso (motor, nivel red y dinero) y el libro de gastos los aplica la Capa."""
    nombre, local = "openrouter", False
    audita = True               # la Capa le pasa etiquetas y autorización para la bitácora

    def __init__(self, cliente=None):
        self._cliente = cliente
        self.ultimo_uso = None

    def enviado(self, mensajes) -> list:
        """Lo que sale de verdad: sin secretos. De aquí sale el hash del permiso, el mismo de su bitácora."""
        return redact_messages(list(mensajes))[0]

    def disponible(self) -> bool:
        if self._cliente is None:
            return False
        comprobar = getattr(self._cliente, "disponible", None)
        return bool(comprobar()) if callable(comprobar) else True

    def completar(self, mensajes, etiquetas=(), autorizacion="motor", **opciones) -> str:
        if self._cliente is None:
            raise RuntimeError("OpenRouter sin cliente")
        limpios, secretos = redact_messages(list(mensajes))
        modelo = getattr(self._cliente, "modelo", None) or "desconocido"
        self.ultimo_uso = None
        try:
            texto = self._cliente.complete(limpios, **opciones)
        except BaseException:
            self._bitacora(modelo, etiquetas, limpios, autorizacion, secretos, False)
            raise
        self._bitacora(modelo, etiquetas, limpios, autorizacion, secretos, True)
        self.ultimo_uso = getattr(self._cliente, "ultimo_uso", None)
        return texto

    @staticmethod
    def _bitacora(modelo, etiquetas, mensajes, autorizacion, secretos, ok):
        try:
            log_external_send("openrouter", modelo, set(etiquetas), mensajes, autorizacion,
                              secrets=len(secretos), ok=ok)
        except OSError:
            pass                # la bitácora no debe tumbar la respuesta; el fallo de escritura no lleva datos


# ---------------------------------------------------------------- gastos

class RegistroGastos:
    """Envoltorio fino sobre LibroGastos (core/gastos/libro.py) con las líneas de la capa: fecha, proveedor,
    tokens, USD y hash del prompt. Nunca texto."""

    def __init__(self, ruta=None, libro=None):
        self.libro = libro or LibroGastos(ruta)

    @property
    def ruta(self):
        return self.libro.ruta

    def registrar(self, proveedor, tokens_in, tokens_out, usd, hash_mensajes, ahora=None, externo=False):
        ahora = ahora or datetime.now()
        linea = {"fecha": ahora.isoformat(timespec="seconds"), "proveedor": proveedor,
                 "tokens_in": int(tokens_in), "tokens_out": int(tokens_out),
                 "usd": round(float(usd), 8), "hash": hash_mensajes, "externo": bool(externo)}
        self.libro._agregar(linea)

    def gastado(self, ahora=None) -> dict:
        """USD gastados hoy y este mes, y las llamadas y tokens externos del mes."""
        total = self.libro.totales(ahora or datetime.now())
        return {"dia": total["usd_dia"], "mes": total["usd_mes"],
                "llamadas_mes": total["llamadas_mes"], "tokens_mes": total["tokens_mes"]}


def costo(tarifa, tokens_in, tokens_out) -> float:
    """USD según la tarifa (USD por 1M tokens, "entrada"/"salida"); sin tarifa, 0."""
    if not tarifa:
        return 0.0
    return (tokens_in * float(tarifa.get("entrada", 0)) + tokens_out * float(tarifa.get("salida", 0))) / 1_000_000


# ---------------------------------------------------------------- selector

def candidatos(config, proveedores, dominio="general", calidad_alta=False, modo="normal"):
    """Cadena de proveedores en orden de prioridad. En modo local, solo los locales."""
    if modo not in MODOS:
        raise ValueError(f"modo desconocido: {modo}")
    dominio = dominio if dominio in DOMINIOS else "general"
    tabla = config.get("cadenas_calidad" if calidad_alta else "cadenas", {})
    nombres = tabla.get(dominio) or config.get("cadenas", {}).get(dominio) or list(proveedores)
    cadena = [proveedores[n] for n in nombres if n in proveedores]
    return [p for p in cadena if p.local] if modo == "local" else cadena


class Capa:
    def __init__(self, proveedores, config=None, engine=None, registro=None, reloj=None):
        self.proveedores = {p.nombre: p for p in proveedores}
        self.config = {**CONFIG_BASE, **(config or {})}
        # el presupuesto se mezcla por clave: poner solo "dia" no quita el tope mensual por defecto
        self.config["presupuesto"] = {**CONFIG_BASE["presupuesto"], **((config or {}).get("presupuesto") or {})}
        self.engine = engine
        self.registro = registro or RegistroGastos()
        self.reloj = reloj or datetime.now
        self.libro = self.registro.libro
        self.libro.reloj = self.reloj
        if self._limites() and not self.libro.limites:      # un libro con límites propios manda; si no, el presupuesto de la config
            self.libro.limites = {**{f"usd_{k}": v for k, v in self._limites().items()}, "aviso": AVISO_PORCENTAJE}

    @property
    def modo(self) -> str:
        return getattr(self.engine, "mode", "normal")

    # --- presupuesto
    def _limites(self):
        presupuesto = self.config.get("presupuesto") or {}
        return {k: float(v) for k, v in presupuesto.items() if v is not None and k in ("dia", "mes")}

    def _cabe(self, extra, avisos):
        """False si lo ya gastado más lo estimado pasa algún tope (o ya lo alcanzó). Sin topes, no hay corte."""
        if not self.libro._topes():
            return True
        veredicto = self.libro.puede(extra, "proveedor")
        if veredicto.aviso:
            avisos.append(veredicto.aviso)
        return veredicto.ok

    def _excede(self, extra=0.0):
        return not self._cabe(extra, [])

    def _excede_uso(self, tokens_extra=0):
        """Tope opcional de llamadas/tokens externos al mes (config["limites_uso"])."""
        limites = self.config.get("limites_uso") or {}
        gastado = self.registro.gastado(self.reloj())
        try:
            llamadas = limites.get("llamadas_mes")
            tokens = limites.get("tokens_mes")
            if llamadas is not None and gastado["llamadas_mes"] + 1 > float(llamadas):
                return True
            if tokens is not None and gastado["tokens_mes"] + tokens_extra > float(tokens):
                return True
        except (TypeError, ValueError):
            return True
        return False

    def _avisos(self):
        return self.libro.avisos()

    # --- permisos
    def _permitido(self, proveedor, etiquetas, usd, ask, sha256=None, pregunta=""):
        if self.engine is None:
            return False, "sin motor de permisos"
        if self.modo == "local" and not proveedor.local:
            return False, "modo local"
        # Con `pregunta` (un proveedor que no cuesta) el importe 0 se queda: mismas reglas de dinero (una vez, escrito), otra frase.
        pedido = Request("proveedor", "enviar", proveedor.nombre, etiquetas=frozenset(etiquetas),
                         importe=usd if usd > 0 or pregunta else None, sha256=sha256, pregunta=pregunta)
        try:
            resultado = self.engine.authorize(pedido, ask)
        except Exception as exc:
            return False, f"motor: {type(exc).__name__}"
        return bool(resultado.permitido), "permiso negado"

    # --- ejecución con tiempo límite
    @staticmethod
    def _con_tiempo(proveedor, mensajes, opciones, timeout):
        salida = {}

        def trabajo():
            try:
                salida["texto"] = proveedor.completar(mensajes, **opciones)
            except BaseException as exc:      # el motivo solo lleva el tipo, nunca el mensaje
                salida["error"] = exc

        hilo = threading.Thread(target=trabajo, daemon=True)
        hilo.start()
        hilo.join(timeout)
        if hilo.is_alive():
            raise TimeoutError("timeout")
        if "error" in salida:
            raise salida["error"]
        return salida.get("texto")

    def _registrar_fallo(self, prov, tarifa, entrada, huella):
        """La petición salió aunque falle: se cuenta el costo estimado de la entrada (y los tokens)."""
        if prov.local:
            return
        self.registro.registrar(prov.nombre, entrada, 0, costo(tarifa, entrada, 0), huella, self.reloj(), externo=True)

    def completar(self, mensajes, dominio="general", calidad_alta=False, etiquetas=(), ask=None, **opciones):
        cadena = candidatos(self.config, self.proveedores, dominio, calidad_alta, self.modo)
        intentos = []
        avisos_previos = []
        entrada = estimar_tokens(_texto(mensajes))
        salida_est = SALIDA_ESTIMADA
        if "max_tokens" in opciones:
            # negativo, NaN, inf o no numérico: se descarta y se estima con el valor por defecto
            try:
                valor = float(opciones["max_tokens"])
                valido = math.isfinite(valor) and valor > 0 and not isinstance(opciones["max_tokens"], bool)
            except (TypeError, ValueError, OverflowError):
                valido = False
            if valido:
                salida_est = int(valor)
            else:
                opciones = {k: v for k, v in opciones.items() if k != "max_tokens"}
        huella = hash_prompt(mensajes)

        enviados = {}

        def saliente(prov):
            """Lo que de verdad sale hacia prov: un proveedor que tapa algo antes de enviar (SinNombre) lo declara
            en `enviado`. El hash y la bitácora cuentan lo ya tapado, igual que /preguntar y /subir."""
            if prov.nombre not in enviados:                 # una vez por proveedor: el hash del permiso y el de la bitácora cuadran
                tapar = getattr(type(prov), "enviado", None)
                enviados[prov.nombre] = tapar(prov, mensajes) if callable(tapar) else mensajes

            return enviados[prov.nombre]

        def falla(prov, motivo):
            intentos.append({"proveedor": prov.nombre, "resultado": "descartado", "motivo": motivo})

        def salio(prov, ok):
            # Lo que fue a un externo queda en logs/external_audit.jsonl (sin el texto), aunque falle.
            # Un proveedor que se audita solo (audita=True, OpenRouter) ya escribió su entrada: no se duplica.
            if not prov.local and not getattr(prov, "audita", False):
                log_external_send(prov.nombre, opciones.get("model"), set(etiquetas) or {DESCONOCIDO}, saliente(prov),
                                  "motor de permisos", ok=ok)

        for prov in cadena:
            if not prov.disponible():
                motivo = getattr(prov, "motivo_no_disponible", None)
                falla(prov, (motivo() if callable(motivo) else "") or "no disponible")
                continue
            tarifa = self.config.get("tarifas", {}).get(prov.nombre)
            estimado = 0.0 if prov.local else costo(tarifa, entrada, salida_est)
            if not prov.local:
                if not self._cabe(estimado, avisos_previos) or self._excede_uso(entrada + salida_est):
                    falla(prov, "presupuesto agotado")
                    continue
                # sin tarifa conocida el costo es 0, pero un externo siempre cuenta como dinero y pregunta
                importe = estimado if estimado > 0 else IMPORTE_SIN_TARIFA
                sin_costo = getattr(prov, "pregunta_sin_costo", None)
                pregunta = sin_costo() if estimado <= 0 and callable(sin_costo) else ""
                if pregunta:
                    importe = 0.0
                # El mismo sha256 en la decisión del motor (logs/permisos.jsonl) y en la bitácora de envíos.
                ok, motivo = self._permitido(prov, etiquetas, importe, ask, prompt_hash(saliente(prov)), pregunta)
                if not ok:
                    falla(prov, motivo)
                    continue
            inicio = time.monotonic()
            try:
                extra = {"etiquetas": tuple(etiquetas), "autorizacion": "motor"} if getattr(prov, "audita", False) else {}
                texto = self._con_tiempo(prov, mensajes, {**opciones, **extra},
                                         float(self.config.get("timeout") or 0) or None)
            except TimeoutError:
                self._registrar_fallo(prov, tarifa, entrada, huella)
                salio(prov, False)
                falla(prov, "timeout")
                continue
            except Exception as exc:
                self._registrar_fallo(prov, tarifa, entrada, huella)
                salio(prov, False)
                falla(prov, f"excepción {type(exc).__name__}")
                continue
            if not texto or not str(texto).strip():
                self._registrar_fallo(prov, tarifa, entrada, huella)
                salio(prov, False)
                falla(prov, "respuesta vacía")
                continue
            segundos = time.monotonic() - inicio
            salida = estimar_tokens(str(texto))
            usd = 0.0 if prov.local else costo(tarifa, entrada, salida)
            uso = None if prov.local else getattr(prov, "ultimo_uso", None)
            if isinstance(uso, dict) and uso.get("tokens_in") is not None and uso.get("tokens_out") is not None:
                # Costo real: lo que dice la respuesta (usage); si no trae el USD, la tarifa con los tokens reales.
                entrada, salida = int(uso["tokens_in"]), int(uso["tokens_out"])
                real = uso.get("usd")
                usd = float(real) if isinstance(real, (int, float)) and math.isfinite(real) and real >= 0                     else costo(tarifa, entrada, salida)
            self.registro.registrar(prov.nombre, entrada, salida, usd, huella, self.reloj(), externo=not prov.local)
            salio(prov, True)
            intentos.append({"proveedor": prov.nombre, "resultado": "ok", "motivo": ""})
            return Respuesta(str(texto), prov.nombre, entrada, salida, usd, segundos, intentos, avisos_previos + self._avisos())
        raise ErrorProveedores(intentos)


def habilitada(settings) -> bool:
    return bool(settings.get("asia_2_0", False))


def crear_capa(settings, engine, config=None, openrouter=None, registro=None):
    """Punto de entrada: None si el flag `asia_2_0` está apagado (por defecto)."""
    if not habilitada(settings):
        return None
    config = config or settings.get("proveedores_2_0", None)
    modelo = ((config or {}).get("openrouter") or {}).get("modelo")
    if openrouter is None and modelo:
        from providers.openrouter_provider import OpenRouterClient     # no hace red al construirse
        openrouter = OpenRouterClient(modelo, timeout=float((config or {}).get("timeout") or 60))
    proveedores = [OllamaAdaptador(host=settings.get("ollama_host")), GeminiAdaptador(), OpenRouterAdaptador(openrouter)]
    return Capa(proveedores, config, engine, registro)
