"""2.x · OpenRouter real, solo modelos «:free», tope de gasto 0 USD y de pedidos por día. Solo con asia_2_x; simulado por defecto.

- La clave sale SOLO de OPENROUTER_API_KEY (nunca de settings, de un archivo ni de un log; los errores no la llevan).
- Mismo escalón que Gemini gratis: nunca va lo sensible, emocional, confidencial, el código de tus apps ni tu nombre
  (se cambia por «el usuario»); pasa por el filtro de secretos, pide tu «sí» por el motor y deja bitácora sin texto.
- Solo modelos que terminan en «:free». Con `settings["openrouter_2x"]["usd_mes"]` > 0 (tú lo subes) se admiten otros, con
  ese tope mensual; el valor por defecto es 0 y un valor ilegible también vale 0. `pedidos_dia` solo puede bajar el techo.
- Límite diario o error 429: el pedido se cuenta ANTES de enviarse, un 429 bloquea más envíos un rato (o el resto del día
  si el servicio habla de límite diario) y NUNCA se reintenta solo. Un solo intento por pregunta.
- Anota qué modelo respondió (el que devuelve el servicio) en data/openrouter/estado.json; /proveedores lo muestra.
"""
import json
import math
import os
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from core import flag_2x, paths
from core.audit import log_external_send
from core.permissions import RED, Request
from core.secrets_filter import redact
from core.x2 import proveedores as pv
from core.x2.comun import puerta
from core.x2.providers_open import ETIQUETAS_SENSIBLES, Respuesta

URL = "https://openrouter.ai/api/v1/chat/completions"
VARIABLE = "OPENROUTER_API_KEY"
ARCHIVO = paths.DATA_DIR / "openrouter" / "estado.json"
TECHO_PEDIDOS_DIA = 50              # supuesto del plan gratis sin saldo: sin verificar; confirma en tu cuenta
BLOQUEO_429 = timedelta(minutes=15)
URL_MODELOS = "https://openrouter.ai/api/v1/models"
URL_MODELOS_USUARIO = "https://openrouter.ai/api/v1/models/user"     # los que tu cuenta permite (sin verificar: si falla se usa la pública)
SIN_MODELO = ("simulado: no hay modelo elegido (openrouter_2x.modelo en settings). Corre scripts\\x2\\probar_openrouter_real.ps1 --listar "
              "para ver los :free que hay ahora; no hay ninguno fijo en el código")
NO_VA = ETIQUETAS_SENSIBLES | {"confidencial", "codigo_apps", "apps", "nombre", "codigo", "sensible", "privado", "personal", "privada", "datos_personales"}


def _sin_acentos(texto) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(texto)) if not unicodedata.combining(c)).strip().lower()
SIN_CLAVE = "simulado: falta OPENROUTER_API_KEY en el entorno; no se envió nada"


class ErrorOpenRouter(RuntimeError):
    """Nunca lleva la clave ni el contenido."""


def es_gratis(modelo) -> bool:
    return isinstance(modelo, str) and modelo.strip().endswith(":free") and len(modelo.strip()) > 5


def _numero(valor, techo, por_defecto):
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return por_defecto

    return por_defecto if math.isnan(n) or n < 0 else min(n, techo)


class Tope:
    """Pedidos del día, gasto del mes, bloqueo por 429 y último modelo, en un archivo (falla cerrado si está dañado)."""

    def __init__(self, archivo=None, pedidos_dia=None, usd_mes=None, reloj=datetime.now):
        self.archivo = Path(archivo or ARCHIVO)
        self.pedidos_dia = int(_numero(pedidos_dia, TECHO_PEDIDOS_DIA, TECHO_PEDIDOS_DIA))
        self.usd_mes = _numero(usd_mes, 1000.0, 0.0)        # el que lo sube eres tú; ilegible = 0
        self.reloj = reloj

    @classmethod
    def desde(cls, settings, archivo=None, reloj=datetime.now):
        c = settings.get("openrouter_2x") if hasattr(settings, "get") else None
        c = c if isinstance(c, dict) else {}
        return cls(archivo, c.get("pedidos_dia"), c.get("usd_mes"), reloj)

    def _leer(self) -> dict:
        ahora = self.reloj()
        base = {"dia": ahora.strftime("%Y-%m-%d"), "pedidos": 0, "mes": ahora.strftime("%Y-%m"), "usd": 0.0,
                "bloqueado_hasta": "", "modelo": "", "modelo_en": ""}

        if not self.archivo.exists():
            return base

        try:
            d = json.loads(self.archivo.read_text(encoding="utf-8"))
            pedidos, usd = int(d.get("pedidos", 0)), float(d.get("usd", 0.0))

            if pedidos < 0 or usd < 0 or math.isnan(usd):
                raise ValueError
        except (OSError, ValueError, TypeError, AttributeError):
            raise ErrorOpenRouter("el archivo de consumo está dañado: no envío hasta que lo revises") from None

        if d.get("dia") == base["dia"]:
            base["pedidos"] = pedidos

        if d.get("mes") == base["mes"]:
            base["usd"] = usd

        for k in ("bloqueado_hasta", "modelo", "modelo_en"):
            base[k] = str(d.get(k) or "")

        return base

    def _bloqueo(self):
        """Candado exclusivo en un archivo vecino (dos procesos no pasan juntos el tope). Uno viejo (>10 s) se da por muerto."""
        candado = self.archivo.with_suffix(".lock")
        candado.parent.mkdir(parents=True, exist_ok=True)

        class _C:
            def __enter__(_s):
                for _ in range(100):
                    try:
                        os.close(os.open(candado, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                        return _s
                    except FileExistsError:
                        try:
                            if time.time() - candado.stat().st_mtime > 10:
                                candado.unlink()
                        except OSError:
                            pass
                        time.sleep(0.05)
                raise ErrorOpenRouter("otro proceso tiene el archivo de consumo: no envío ahora")

            def __exit__(_s, *a):
                try:
                    candado.unlink()
                except OSError:
                    pass

        return _C()

    def _guardar(self, d):
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        temporal = self.archivo.with_suffix(".tmp")
        temporal.write_text(json.dumps(d), encoding="utf-8")
        os.replace(temporal, self.archivo)

    def estado(self) -> dict:
        try:
            return self._leer()
        except ErrorOpenRouter:
            return {"pedidos": self.pedidos_dia, "usd": 0.0, "bloqueado_hasta": "", "modelo": "", "modelo_en": ""}

    def reservar(self):
        """Cuenta un pedido o lanza ErrorOpenRouter sin contarlo si ya no cabe o hay bloqueo."""
        with self._bloqueo():
            self._reservar()

    def _reservar(self):
        d = self._leer()

        if d["bloqueado_hasta"] and self.reloj().isoformat(timespec="seconds") < d["bloqueado_hasta"]:
            raise ErrorOpenRouter(f"el servicio me dijo 429: espero hasta {d['bloqueado_hasta'][11:16]} (sin reintentar)")

        if d["pedidos"] + 1 > self.pedidos_dia:
            raise ErrorOpenRouter(f"tope de {self.pedidos_dia} pedidos por día")

        d["pedidos"] += 1
        self._guardar(d)

    def bloquear(self, hasta_manana=False):
        d = self._leer()
        ahora = self.reloj()
        d["bloqueado_hasta"] = ((ahora + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
                                if hasta_manana else ahora + BLOQUEO_429).isoformat(timespec="seconds")
        self._guardar(d)

    def respondio(self, modelo, usd=0.0):
        d = self._leer()
        d["modelo"], d["modelo_en"] = str(modelo)[:120], self.reloj().isoformat(timespec="seconds")
        d["usd"] = round(d["usd"] + max(0.0, float(usd or 0.0)), 6)
        self._guardar(d)


class _SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None             # un 3xx es un error: la clave (Authorization) no viaja a otro anfitrión


_ABRIR = urllib.request.build_opener(_SinRedireccion())


def transporte_urllib(url, cabeceras, cuerpo, timeout):
    """(estado, bytes). Un error HTTP devuelve su código y su cuerpo (solo para leer el motivo del 429)."""
    peticion = urllib.request.Request(url, data=cuerpo, headers=cabeceras, method="POST")

    try:
        with _ABRIR.open(peticion, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as error:
        try:
            return error.code, error.read()[:4000]
        except OSError:
            return error.code, b""
    except TimeoutError:
        raise ErrorOpenRouter("tiempo agotado") from None
    except (urllib.error.URLError, OSError):
        raise ErrorOpenRouter("sin conexión con OpenRouter") from None


def _modelo_elegido(settings) -> str:
    c = settings.get("openrouter_2x") if hasattr(settings, "get") else None
    modelo = c.get("modelo") if isinstance(c, dict) else None
    return str(modelo).strip() if modelo else ""


def _mensaje(datos) -> str:
    """El texto de error que manda el servicio (nunca la clave, nunca tu pregunta), corto."""
    try:
        d = json.loads((datos or b"").decode("utf-8", "replace"))
        e = d.get("error") if isinstance(d, dict) else None
        texto = e.get("message") if isinstance(e, dict) else (e if isinstance(e, str) else "")
    except (ValueError, AttributeError):
        texto = (datos or b"").decode("utf-8", "replace")

    return " ".join(str(texto or "").split())[:300]


def error_http(estado, datos, clave="") -> str:
    """Qué contestó el servicio, en claro. Un 404 por política de datos se dice como tal: no se sugiere relajarla."""
    cuerpo = _mensaje(datos)
    cuerpo = redact(cuerpo.replace(clave, "***") if clave else cuerpo)[0]
    bajo = cuerpo.lower()

    if estado == 404 and any(k in bajo for k in ("data policy", "guardrail", "privacy", "no endpoints found matching")):
        return (f"OpenRouter respondió HTTP 404: «{cuerpo}». Ese modelo no tiene ningún proveedor que cumpla la política de datos "
                "de tu cuenta (la que pide proveedores que no entrenen). No la toco ni te propongo relajarla: elige otro modelo :free.")

    return f"OpenRouter respondió HTTP {estado}" + (f": «{cuerpo}»" if cuerpo else "")


def transporte_get(url, cabeceras, timeout):
    peticion = urllib.request.Request(url, headers=cabeceras, method="GET")

    try:
        with _ABRIR.open(peticion, timeout=timeout) as r:
            return r.status, r.read(2_000_000)
    except urllib.error.HTTPError as error:
        return error.code, b""
    except TimeoutError:
        raise ErrorOpenRouter("tiempo agotado") from None
    except (urllib.error.URLError, OSError):
        raise ErrorOpenRouter("sin conexión con OpenRouter") from None


def _gratis_en(datos) -> list:
    """[(id, contexto)] de los modelos :free con precio 0 (más contexto primero, luego por nombre)."""
    try:
        lista = json.loads(datos.decode("utf-8")).get("data", [])
    except (ValueError, AttributeError):
        return []

    def cero(v):
        try:
            return float(v) == 0.0
        except (TypeError, ValueError):
            return False

    salida = []

    for m in lista if isinstance(lista, list) else []:
        if not isinstance(m, dict) or not es_gratis(m.get("id")):
            continue

        precio = m.get("pricing") if isinstance(m.get("pricing"), dict) else {}

        if cero(precio.get("prompt")) and cero(precio.get("completion")):
            salida.append((str(m["id"]).strip(), int(m.get("context_length") or 0)))

    return sorted(salida, key=lambda x: (-x[1], x[0]))


def modelos_gratis(entorno=None, transporte=None, timeout=30.0) -> tuple:
    """(lista de ids :free, de dónde salió). Primero los que tu cuenta permite (con clave), si no los públicos.
    No envía nada tuyo: solo pide la lista."""
    entorno = os.environ if entorno is None else entorno
    clave = (entorno.get(VARIABLE) or "").strip()
    pedir = transporte or transporte_get

    if clave:
        try:
            estado, datos = pedir(URL_MODELOS_USUARIO, {"Authorization": f"Bearer {clave}"}, timeout)
            lista = _gratis_en(datos) if estado == 200 else []

            if lista:
                return [m for m, _ in lista], "los que permite tu cuenta"
        except ErrorOpenRouter:
            pass

    estado, datos = pedir(URL_MODELOS, {}, timeout)

    if estado != 200:
        raise ErrorOpenRouter(error_http(estado, datos, clave))

    return [m for m, _ in _gratis_en(datos)], "lista pública (tu política de datos puede quitar alguno)"


def responder(settings, engine, mensajes, etiquetas=(), ask=None, entorno=None, transporte=None, tope=None,
              nombres=None, timeout=60.0) -> Respuesta:
    """Una pregunta a OpenRouter, un solo intento. Devuelve Respuesta(texto, proveedor, simulado, modelo)."""
    entorno = os.environ if entorno is None else entorno

    def simulada(motivo):
        return Respuesta(f"[simulado:openrouter] {motivo}", "openrouter", True)

    if not flag_2x.activo(settings):
        return simulada("asia_2_x apagado: sin red")

    if {_sin_acentos(e) for e in (etiquetas or ())} & {_sin_acentos(n) for n in NO_VA}:
        return simulada("es delicado: nunca va a la nube gratis, se queda en local")

    clave = (entorno.get(VARIABLE) or "").strip()

    if not clave:
        return simulada(SIN_CLAVE)

    tope = tope or Tope.desde(settings)
    modelo = _modelo_elegido(settings)

    if not modelo:
        return simulada(SIN_MODELO)

    if not es_gratis(modelo) and tope.usd_mes <= 0:
        return simulada(f"«{modelo}» no es :free y el tope de gasto es 0 USD: no se envió nada")

    try:
        if not es_gratis(modelo) and tope.estado()["usd"] >= tope.usd_mes:
            return simulada(f"tope de {tope.usd_mes:.2f} USD al mes alcanzado")

        tope._leer()            # falla cerrado si el archivo de consumo está dañado
    except ErrorOpenRouter as error:
        return simulada(str(error))

    if nombres is None:                 # sin lista explícita, los de settings; tu nombre no sale tal cual por olvido de quien llama
        c = settings.get("proveedores_2x") if hasattr(settings, "get") else None
        nombres = [str(n) for n in (c.get("nombres") if isinstance(c, dict) and isinstance(c.get("nombres"), list) else [])]

    enviados = [{**m, "content": pv.sin_nombre(redact(str(m.get("content", "")))[0], list(nombres))} for m in mensajes]
    paso = puerta(settings, engine, Request("proveedor:openrouter", "enviar", "openrouter", nivel=RED, origen="asia",
                                             pregunta=f"¿Envío esto a OpenRouter ({modelo}, nube gratis)?",
                                             detalle=" ".join(str(m["content"]) for m in enviados)[:1500]), ask, red=True)

    if not paso:
        return Respuesta("No enviado: " + (paso.motivo or "sin tu «sí»"), "openrouter", True)

    try:
        tope.reservar()                 # se cuenta antes de enviar, también si falla
    except ErrorOpenRouter as error:
        return Respuesta(f"No enviado: {error}", "openrouter", True)

    cuerpo = json.dumps({"model": modelo, "messages": [{"role": m.get("role", "user"), "content": m["content"]} for m in enviados]})
    cabeceras = {"Authorization": f"Bearer {clave}", "Content-Type": "application/json"}
    ok = False

    try:
        try:
            estado, datos = (transporte or transporte_urllib)(URL, cabeceras, cuerpo.encode("utf-8"), timeout)
        except ErrorOpenRouter:
            raise
        except Exception as error:      # solo el tipo: un transporte ajeno podría llevar cabeceras
            raise ErrorOpenRouter(f"fallo de transporte ({type(error).__name__})") from None

        if estado == 429:
            diario = b"per-day" in (datos or b"").lower() or b"daily" in (datos or b"").lower()
            tope.bloquear(hasta_manana=diario)
            raise ErrorOpenRouter("OpenRouter respondió 429 (límite " + ("diario" if diario else "por minuto")
                                  + "): no reintento, espero")

        if not isinstance(estado, int) or not 200 <= estado < 300:
            raise ErrorOpenRouter(error_http(estado, datos, clave))

        try:
            d = json.loads(datos.decode("utf-8"))
            texto = d["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise ErrorOpenRouter("respuesta de OpenRouter inválida") from None

        quien = str(d.get("model") or modelo)
        usd = _numero((d.get("usage") or {}).get("cost") if isinstance(d.get("usage"), dict) else 0, 1000.0, 0.0)

        if es_gratis(modelo) and not es_gratis(quien):
            tope.respondio(quien, usd)              # el gasto que diga el servicio se anota aunque se descarte la respuesta
            raise ErrorOpenRouter("el servicio respondió con un modelo que no es :free: descarto la respuesta")

        tope.respondio(quien, usd if not es_gratis(quien) else 0.0)
        ok = True
        return Respuesta(str(texto) if isinstance(texto, str) else "", "openrouter", False, quien)
    except ErrorOpenRouter as error:
        raise RuntimeError(str(error).replace(clave, "***")) from None
    finally:
        try:
            log_external_send("openrouter", modelo, {str(e) for e in etiquetas}, enviados, "motor", secrets=0, ok=ok)
        except OSError:
            pass


def resumen(settings, tope=None) -> str:
    """Una línea para /proveedores: qué modelo respondió la última vez y cuánto queda del día."""
    tope = tope or Tope.desde(settings)
    e = tope.estado()
    ultimo = f"último modelo que respondió: {e['modelo']} ({e['modelo_en'][:16].replace('T', ' ')})" if e["modelo"] \
        else "aún no ha respondido ninguno"
    return f"OpenRouter: {ultimo} · pedidos hoy {e['pedidos']}/{tope.pedidos_dia} · gasto del mes {e['usd']:.2f}/{tope.usd_mes:.2f} USD"
