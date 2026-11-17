"""Cliente mínimo de OpenRouter por HTTP (API compatible con OpenAI), solo con la biblioteca estándar.

POST https://openrouter.ai/api/v1/chat/completions con la clave de la variable de entorno
OPENROUTER_API_KEY. El transporte es inyectable (`transporte(url, cabeceras, cuerpo, timeout) ->
(estado, bytes)`): las pruebas usan solo uno simulado y nunca tocan la red.

La clave se lee del entorno en cada llamada y no se guarda en ningún atributo; no aparece en repr, en
excepciones ni en logs. Los errores solo llevan el código HTTP o el tipo de fallo, nunca el cuerpo de la
respuesta ni de la petición. Importar o construir el cliente no hace red.

Quien lo usa (providers/capa.py) lo pasa antes por el motor de permisos, el filtro de secretos, la
bitácora de envíos externos y el libro de gastos.
"""
import json
import math
import os
import urllib.error
import urllib.request

URL = "https://openrouter.ai/api/v1/chat/completions"
VARIABLE_CLAVE = "OPENROUTER_API_KEY"
TIMEOUT = 60.0


class OpenRouterError(RuntimeError):
    """Fallo del servicio o de la conexión. Nunca lleva la clave ni el contenido de la petición."""


def transporte_urllib(url, cabeceras, cuerpo, timeout):
    """(estado, bytes). Un error HTTP devuelve su código; un fallo de conexión lanza OpenRouterError."""
    peticion = urllib.request.Request(url, data=cuerpo, headers=cabeceras, method="POST")
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            return respuesta.status, respuesta.read()
    except urllib.error.HTTPError as error:
        return error.code, b""
    except TimeoutError:
        raise TimeoutError("timeout") from None
    except (urllib.error.URLError, OSError):
        raise OpenRouterError("sin conexión con OpenRouter") from None


def _numero(valor):
    if isinstance(valor, bool):
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    return numero if math.isfinite(numero) and numero >= 0 else None


class OpenRouterClient:
    def __init__(self, modelo, transporte=None, timeout=TIMEOUT, url=URL, entorno=None):
        self.modelo = modelo
        self.timeout = timeout
        self.url = url
        self._transporte = transporte or transporte_urllib
        origen = entorno if entorno is not None else os.environ
        self._leer = lambda: origen.get(VARIABLE_CLAVE)      # no se guarda el entorno: su repr llevaría la clave
        self.ultimo_uso = None          # {"tokens_in", "tokens_out", "usd"} de la última respuesta

    def __repr__(self):
        return f"OpenRouterClient(modelo={self.modelo!r})"

    def _clave(self) -> str:
        return str(self._leer() or "").strip()

    def disponible(self) -> bool:
        return bool(self.modelo) and bool(self._clave())

    def complete(self, mensajes, **opciones) -> str:
        clave = self._clave()
        if not clave:
            raise OpenRouterError("falta la clave de OpenRouter")
        if not self.modelo:
            raise OpenRouterError("falta el modelo de OpenRouter")

        carga = {"model": opciones.get("model") or self.modelo,
                 "messages": [{"role": m.get("role", "user"), "content": m.get("content") or ""} for m in mensajes]}
        maximo = _numero(opciones.get("max_tokens"))
        if maximo:
            carga["max_tokens"] = int(maximo)

        cabeceras = {"Authorization": f"Bearer {clave}", "Content-Type": "application/json"}
        self.ultimo_uso = None

        try:
            estado, cuerpo = self._transporte(self.url, cabeceras, json.dumps(carga).encode("utf-8"), self.timeout)
        except (OpenRouterError, TimeoutError):
            raise
        except Exception as error:      # solo el tipo: el mensaje de un transporte ajeno podría llevar cabeceras
            raise OpenRouterError(f"fallo de transporte ({type(error).__name__})") from None

        if not isinstance(estado, int) or estado >= 400 or estado < 200:
            raise OpenRouterError(f"OpenRouter respondió HTTP {estado}")

        try:
            datos = json.loads(cuerpo.decode("utf-8"))
            texto = datos["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise OpenRouterError("respuesta de OpenRouter inválida") from None

        self.ultimo_uso = self._uso(datos.get("usage"))
        return texto if isinstance(texto, str) else ""

    @staticmethod
    def _uso(uso):
        if not isinstance(uso, dict):
            return None
        tokens_in, tokens_out = _numero(uso.get("prompt_tokens")), _numero(uso.get("completion_tokens"))
        if tokens_in is None or tokens_out is None:
            return None
        return {"tokens_in": int(tokens_in), "tokens_out": int(tokens_out), "usd": _numero(uso.get("cost"))}
