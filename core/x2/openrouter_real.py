"""2.x · OpenRouter real, solo modelos «:free», tope de gasto 0 USD y de pedidos por día. Solo con asia_2_x; simulado por defecto.

- La clave sale SOLO de OPENROUTER_API_KEY (nunca de settings, de un archivo ni de un log; los errores no la llevan).
- Mismo escalón que Gemini gratis: nunca va lo sensible, emocional, confidencial, el código de tus apps ni tu nombre
  (se cambia por «el usuario»); pasa por el filtro de secretos, pide tu «sí» por el motor y deja bitácora sin texto.
- Solo modelos que terminan en «:free». Con `settings["openrouter_2x"]["usd_mes"]` > 0 (tú lo subes) se admiten otros, con
  ese tope mensual; el valor por defecto es 0 y un valor ilegible también vale 0. `pedidos_dia` solo puede bajar el techo.
- Límite diario o error 429: el pedido se cuenta ANTES de enviarse y NUNCA se reintenta solo. El bloqueo es POR MODELO (un :free
  saturado no apaga a los demás); solo es de toda la cuenta si el servicio dice que lo es (límite diario o por minuto de los gratis).
  Tras un 429 de un modelo, `responder_con_relevo` ofrece (con tu «sí») UN solo :free más de la lista; nunca un bucle.
- Cuando no hay modelo en settings se prefieren los que ya respondieron antes (los guarda estado.json).
- Anota qué modelo respondió (el que devuelve el servicio) en data/openrouter/estado.json; /proveedores lo muestra.
"""
import json
import math
import os
import re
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
from core.x2.comun import Puerta, puerta
from core.x2.providers_open import ETIQUETAS_SENSIBLES, Respuesta
from providers.capa import Proveedor

URL = "https://openrouter.ai/api/v1/chat/completions"
VARIABLE = "OPENROUTER_API_KEY"
ARCHIVO = paths.DATA_DIR / "openrouter" / "estado.json"
TECHO_PEDIDOS_DIA = 50              # supuesto del plan gratis sin saldo: sin verificar; confirma en tu cuenta
BLOQUEO_429 = timedelta(minutes=15)
MAX_BUENOS = 10                     # modelos :free que ya respondieron, para preferirlos
URL_MODELOS = "https://openrouter.ai/api/v1/models"
URL_MODELOS_USUARIO = "https://openrouter.ai/api/v1/models/user"     # los que tu cuenta permite (sin verificar: si falla se usa la pública)
SIN_MODELO = ("simulado: no hay modelo elegido (openrouter_2x.modelo en settings). Corre scripts\\x2\\probar_openrouter_real.ps1 --listar "
              "para ver los :free que hay ahora; no hay ninguno fijo en el código")
LIMITES_DE_CUENTA = (b"free-models-per", b"account", b"credits", b"key limit")        # un 429 así no se arregla cambiando de modelo
NO_VA = ETIQUETAS_SENSIBLES | {"confidencial", "codigo_apps", "apps", "nombre", "codigo", "sensible", "privado", "personal", "privada", "datos_personales"}


def _sin_acentos(texto) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(texto)) if not unicodedata.combining(c)).strip().lower()
SIN_CLAVE = "simulado: falta OPENROUTER_API_KEY en el entorno; no se envió nada"


class ErrorOpenRouter(RuntimeError):
    """Nunca lleva la clave ni el contenido."""


class Limite429(RuntimeError):
    """El servicio dijo 429. `cuenta` = el límite es de toda la cuenta (no sirve otro modelo); `modelo` el que lo recibió."""

    def __init__(self, mensaje, modelo="", cuenta=False):
        super().__init__(mensaje)
        self.modelo, self.cuenta = modelo, cuenta


ID_MODELO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/\-]{1,100}:free$")      # lo que llega de la red va a la pregunta del «sí»: sin rarezas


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
                "bloqueado_hasta": "", "modelo": "", "modelo_en": "", "bloqueos": {}, "buenos": []}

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

        ahora_s = ahora.isoformat(timespec="seconds")
        bloqueos = d.get("bloqueos") if isinstance(d.get("bloqueos"), dict) else {}
        base["bloqueos"] = {str(m)[:120]: str(h) for m, h in bloqueos.items() if str(h) > ahora_s}
        base["buenos"] = [str(m)[:120] for m in (d.get("buenos") if isinstance(d.get("buenos"), list) else [])[:MAX_BUENOS]]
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
            return {"pedidos": self.pedidos_dia, "usd": 0.0, "bloqueado_hasta": "", "modelo": "", "modelo_en": "", "bloqueos": {}, "buenos": []}

    def reservar(self, modelo=""):
        """Cuenta un pedido o lanza ErrorOpenRouter sin contarlo si ya no cabe o hay bloqueo (de la cuenta o de ese modelo)."""
        with self._bloqueo():
            self._reservar(modelo)

    def bloqueado(self, modelo) -> bool:
        """¿Ese modelo (o toda la cuenta) está esperando por un 429 ahora mismo?"""
        d = self.estado()
        return bool(d["bloqueado_hasta"] and self.reloj().isoformat(timespec="seconds") < d["bloqueado_hasta"]) or str(modelo) in d["bloqueos"]

    def _reservar(self, modelo=""):
        d = self._leer()

        if d["bloqueado_hasta"] and self.reloj().isoformat(timespec="seconds") < d["bloqueado_hasta"]:
            raise ErrorOpenRouter(f"el servicio me dijo 429 para toda la cuenta: espero hasta {d['bloqueado_hasta'][11:16]} (sin reintentar)")

        if modelo and str(modelo) in d["bloqueos"]:
            raise ErrorOpenRouter(f"«{modelo}» dio 429: espero hasta {d['bloqueos'][str(modelo)][11:16]} para ese modelo (sin reintentar); "
                                  "otro :free sí puede responder")

        if d["pedidos"] + 1 > self.pedidos_dia:
            raise ErrorOpenRouter(f"tope de {self.pedidos_dia} pedidos por día")

        d["pedidos"] += 1
        self._guardar(d)

    def bloquear(self, hasta_manana=False, modelo="", cuenta=True):
        """429. Con `cuenta` (o sin modelo) se espera para toda la cuenta; si no, solo para ese modelo."""
        d = self._leer()
        ahora = self.reloj()
        hasta = ((ahora + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
                 if hasta_manana else ahora + BLOQUEO_429).isoformat(timespec="seconds")

        if cuenta or not modelo:
            d["bloqueado_hasta"] = hasta
        else:
            d["bloqueos"][str(modelo)[:120]] = hasta

        self._guardar(d)

    def respondio(self, modelo, usd=0.0):
        d = self._leer()
        d["modelo"], d["modelo_en"] = str(modelo)[:120], self.reloj().isoformat(timespec="seconds")

        if usd <= 0 and es_gratis(modelo):                  # el último que respondió va primero; los demás siguen
            d["buenos"] = [str(modelo)[:120], *[m for m in d["buenos"] if m != str(modelo)[:120]]][:MAX_BUENOS]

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


# Para qué sirve un modelo, según lo que publica de sí mismo: lo que no es conversar (comprimir, clasificar, moderar, ordenar
# resultados, representar texto, solo llamar herramientas…) no se elige solo. Lo que pongas en openrouter_2x.modelo no se filtra.
OTRO_OFICIO = re.compile(r"(?<![a-z])(tool[-_ ]?(call(er|ing)?|use)|function[-_ ]?call(er|ing)?|compress(ion|or)?|embed(ding)?s?|"
                         r"re[-_]?rank(er|ing)?|moderation|guard(rail)?s?|content[-_ ]safety|classifier|router|ocr|transcri(be|ption)|"
                         r"tts)(?![a-z])")
OTRO_OFICIO_DESCRITO = re.compile(r"\b(specialized|designed|built|purpose-built|trained|optimized|fine-tuned)\s+(\w+\s+)?(for|to)\s+"
                                  r"(prompt compression|compress|content (safety|moderation)|classif|rerank|re-rank|embedding)")


def apto_para_charla(m: dict) -> bool:
    """¿La ficha del modelo (capacidades y propósito) es la de uno que conversa? Sin un dato, ese dato no descarta."""
    arquitectura = m.get("architecture") if isinstance(m.get("architecture"), dict) else {}
    entrada, salida = arquitectura.get("input_modalities"), arquitectura.get("output_modalities")

    if isinstance(entrada, list) and entrada and "text" not in entrada:
        return False

    if isinstance(salida, list) and salida and set(map(str, salida)) != {"text"}:
        return False

    parametros = m.get("supported_parameters")

    if isinstance(parametros, list) and parametros and not {"temperature", "max_tokens"} <= set(map(str, parametros)):
        return False

    if OTRO_OFICIO.search(f"{m.get('id', '')} {m.get('name', '')}".lower()):
        return False

    return not OTRO_OFICIO_DESCRITO.search(str(m.get("description") or "").lower())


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
        if not isinstance(m, dict) or not isinstance(m.get("id"), str) or not ID_MODELO.match(m["id"].strip()):
            continue

        precio = m.get("pricing") if isinstance(m.get("pricing"), dict) else {}

        if cero(precio.get("prompt")) and cero(precio.get("completion")) and apto_para_charla(m):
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
              nombres=None, timeout=60.0, modelo=None, motivo_relevo="", ya_autorizado=False) -> Respuesta:
    """Una pregunta a OpenRouter, un solo intento. Devuelve Respuesta(texto, proveedor, simulado, modelo, enviado).
    `modelo` fuerza uno (el relevo tras un 429); `motivo_relevo` va delante de la pregunta del «sí». `ya_autorizado`: la Capa ya pidió el «sí»
    de este proveedor por el motor (no se vuelve a preguntar); lo demás (secretos, nombre, tope, solo :free) se aplica igual."""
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
    modelo = str(modelo).strip() if modelo else _modelo_elegido(settings)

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
    paso = Puerta(True) if ya_autorizado else puerta(settings, engine, Request("proveedor:openrouter", "enviar", "openrouter", nivel=RED, origen="asia",
                                             pregunta=(f"{motivo_relevo} ¿Lo intento con {modelo} (nube gratis)?" if motivo_relevo
                                                       else f"¿Envío esto a OpenRouter ({modelo}, nube gratis)?"),
                                             detalle=" ".join(str(m["content"]) for m in enviados)[:1500]), ask, red=True)

    if not paso:
        return Respuesta("No enviado: " + (paso.motivo or "sin tu «sí»"), "openrouter", True)

    try:
        tope.reservar(modelo)           # se cuenta antes de enviar, también si falla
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
            bajo = (datos or b"").lower()
            diario = b"per-day" in bajo or b"daily" in bajo or b"per day" in bajo
            cuenta = diario or any(k in bajo for k in LIMITES_DE_CUENTA)
            tope.bloquear(hasta_manana=diario, modelo=modelo, cuenta=cuenta)
            motivo = _mensaje(datos)
            motivo = redact(motivo.replace(clave, "***"))[0]
            raise Limite429(f"OpenRouter respondió 429 con «{modelo}» (límite {'diario de la cuenta' if diario else 'de la cuenta' if cuenta else 'de ese modelo'})"
                            + (f": «{motivo}»" if motivo else "") + ". No reintento solo.", modelo, cuenta)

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
        return Respuesta(str(texto) if isinstance(texto, str) else "", "openrouter", False, quien, True)
    except Limite429 as error:
        raise Limite429(str(error).replace(clave, "***"), error.modelo, error.cuenta) from None
    except ErrorOpenRouter as error:
        raise RuntimeError(str(error).replace(clave, "***")) from None
    finally:
        try:
            log_external_send("openrouter", modelo, {str(e) for e in etiquetas}, enviados, "motor", secrets=0, ok=ok)
        except OSError:
            pass


class ProveedorOpenRouter(Proveedor):
    """OpenRouter como primer paso del escalón 2 (core/x2/cableado.py). La Capa ya pidió tu «sí» por el motor; aquí van el filtro de
    secretos, tu nombre, solo :free, el tope diario y el 429 por modelo. Con clave está disponible: usa el modelo de settings o el que
    ya respondió; si no hay ninguno, pide la lista de :free SOLO después de tu «sí» (la pregunta lo dice) y no escribe en settings."""
    nombre, local = "openrouter", False
    audita = True

    def __init__(self, settings, engine=None, entorno=None, transporte=None, tope=None, nombres=None, transporte_modelos=None):
        self.settings, self.engine, self.entorno, self.transporte, self.tope, self.nombres = settings, engine, entorno, transporte, tope, nombres
        self.transporte_modelos, self._elegido, self.motivo_fallo = transporte_modelos, "", ""

    def _tope(self):
        return self.tope or Tope.desde(self.settings)

    def _entorno(self):
        return os.environ if self.entorno is None else self.entorno

    def modelo(self) -> str:
        """El de settings; si no, el último que respondió y no espera por un 429; si no, el ya elegido de la lista (o "")."""
        elegido = _modelo_elegido(self.settings)

        if elegido:
            return elegido

        tope = self._tope()
        estado = tope.estado()
        previos = [*estado["buenos"], estado["modelo"]]
        libre = "" if tope.bloqueado(self._elegido) else self._elegido
        return next((m for m in previos if ID_MODELO.match(m) and not tope.bloqueado(m)), libre)

    def motivo_no_disponible(self) -> str:
        if not flag_2x.activo(self.settings):
            return "asia_2_x apagado"

        return "" if (self._entorno().get(VARIABLE) or "").strip() else f"falta {VARIABLE} en el entorno"

    def disponible(self) -> bool:
        return not self.motivo_no_disponible()

    def pregunta_sin_costo(self) -> str:
        """La frase del «sí» cuando no cuesta (modelo :free); "" si es de pago (la Capa pregunta entonces por el dinero)."""
        modelo = self.modelo()

        if not modelo:
            return "¿Lo envío a openrouter (pido antes su lista de modelos :free y uso uno; 0 USD)?"

        return f"¿Lo envío a openrouter ({modelo}, 0 USD)?" if es_gratis(modelo) else ""

    def _elegir_de_la_lista(self):
        try:
            libres, _ = modelos_gratis(self._entorno(), self.transporte_modelos)
        except ErrorOpenRouter as error:
            raise ErrorOpenRouter(f'no pude pedir la lista de modelos :free ({str(error)[:100]}); pon "openrouter_2x": '
                                  '{"modelo": "<un modelo>:free"} en settings.json') from None

        self._elegido = siguiente_libre(libres, self._tope())

        if not self._elegido:
            raise ErrorOpenRouter('no hay ningún modelo :free libre ahora; pon "openrouter_2x": {"modelo": "<un modelo>:free"} '
                                  "en settings.json")

    def completar(self, mensajes, etiquetas=(), autorizacion="motor", **opciones) -> str:
        self.motivo_fallo = ""

        try:
            if not self.modelo():
                self._elegir_de_la_lista()

            nombres = self.nombres() if callable(self.nombres) else self.nombres    # cableado pasa una función (se lee en cada envío)
            r = responder(self.settings, self.engine, list(mensajes), tuple(etiquetas), None, self.entorno, self.transporte,
                          self._tope(), nombres, modelo=self.modelo(), ya_autorizado=True)

            if not r.enviado:
                raise ErrorOpenRouter(r.texto[:200])
        except RuntimeError as error:                   # nuestros errores: sin la clave ni el contenido
            self.motivo_fallo = str(error)[:200]
            raise

        return r.texto


def siguiente_libre(libres, tope, excluir=()) -> str:
    """El :free que usaría ahora: primero los que ya respondieron antes, luego el orden de la lista; sin los excluidos ni los que esperan un 429."""
    estado = tope.estado()
    fuera = {str(m) for m in excluir}
    libres = [m for m in libres if isinstance(m, str) and ID_MODELO.match(m) and m not in fuera and not tope.bloqueado(m)]
    previos = [m for m in estado["buenos"] if m in libres]
    return (previos or libres or [""])[0]


def responder_con_relevo(settings, engine, mensajes, etiquetas=(), ask=None, entorno=None, transporte=None, tope=None,
                         nombres=None, timeout=60.0, lista=None, modelo=None) -> Respuesta:
    """Como `responder`, pero si un modelo da 429 (y el límite no es de toda la cuenta) ofrece UNA vez el siguiente :free de la lista,
    con tu «sí» (la pregunta lo dice). Un segundo 429, o que no haya otro, termina con el error: nunca hay un bucle."""
    tope = tope or Tope.desde(settings)
    comunes = dict(etiquetas=etiquetas, ask=ask, entorno=entorno, transporte=transporte, tope=tope, nombres=nombres, timeout=timeout)

    try:
        return responder(settings, engine, mensajes, modelo=modelo, **comunes)
    except Limite429 as primero:
        if primero.cuenta:
            raise

        if not callable(lista):         # pedir la lista es una petición de red: antes, tu «sí» (aunque no lleve nada tuyo)
            paso = puerta(settings, engine, Request("proveedor:openrouter-modelos", "consultar", "openrouter", nivel=RED, origen="asia",
                                                    pregunta=f"«{primero.modelo}» dio 429. ¿Pido a OpenRouter la lista de modelos :free para buscar otro? "
                                                             "(no envía nada tuyo)", detalle=""), ask, red=True)

            if not paso:
                raise primero from None

        try:
            libres = lista() if callable(lista) else modelos_gratis(entorno)[0]
        except ErrorOpenRouter:
            raise primero from None

        otro = siguiente_libre(libres, tope, excluir=(primero.modelo,))

        if not otro:
            raise Limite429(str(primero) + " No hay otro modelo :free libre en la lista ahora.", primero.modelo, False) from None

        return responder(settings, engine, mensajes, modelo=otro, motivo_relevo=f"«{primero.modelo}» dio 429.", **comunes)


def resumen(settings, tope=None) -> str:
    """Una línea para /proveedores: qué modelo respondió la última vez y cuánto queda del día."""
    tope = tope or Tope.desde(settings)
    e = tope.estado()
    ultimo = f"último modelo que respondió: {e['modelo']} ({e['modelo_en'][:16].replace('T', ' ')})" if e["modelo"] \
        else "aún no ha respondido ninguno"
    esperan = f" · esperando por 429: {', '.join(sorted(e['bloqueos']))}" if e.get("bloqueos") else ""
    return f"OpenRouter: {ultimo} · pedidos hoy {e['pedidos']}/{tope.pedidos_dia} · gasto del mes {e['usd']:.2f}/{tope.usd_mes:.2f} USD{esperan}"
