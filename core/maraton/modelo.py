"""El modelo de M: el de código en tu Ollama local (decisión 4 de 2.0: qwen2.5-coder:7b).

Planificador, constructor y divisor usan la misma función, con el mismo modelo y las mismas opciones de
carga (num_ctx, num_gpu), así que Ollama lo carga una sola vez por corrida. Antes de la primera llamada se
descargan los demás modelos (qwen3 incluido), y se comprueba otra vez en cada una: entre una pregunta de
permiso y tu "sí" pudo cargarse otro, y nunca debe haber dos a la vez.

M no sale de esta máquina: con un ollama_host que no es local, o un modelo "cloud", se niega.
"""
import os
from urllib.parse import urlsplit

from core.model_selection import model_for
from core.timing import measure_request

MAX_TOKENS = 4096
LOCALES = ("localhost", "127.0.0.1", "::1")


class ModeloNoLocal(RuntimeError):
    pass


def comprobar_local(settings, modelo: str) -> None:
    host = str(settings.get("ollama_host") or os.environ.get("OLLAMA_HOST") or "localhost")
    nombre = urlsplit(host if "://" in host else "http://" + host).hostname or ""

    if nombre not in LOCALES:
        raise ModeloNoLocal(f"ollama_host no es local ({host}): M no envía código fuera de esta máquina")

    if "cloud" in (modelo or "").lower():
        raise ModeloNoLocal(f"{modelo} corre en la nube de Ollama: M no envía código fuera de esta máquina")


class ChatLocal:
    """chat(prompt) -> texto. `uso` acumula llamadas, tokens y segundos de modelo."""

    def __init__(self, settings=None, modelo: str | None = None, proveedor=None, max_tokens: int = MAX_TOKENS):
        if proveedor is None:
            from providers.ollama_provider import OllamaProvider

            proveedor = OllamaProvider()

        self.proveedor = proveedor
        self.settings = settings if settings is not None else proveedor.settings
        self.modelo = modelo or model_for(self.settings, "code") or self.settings.get("ollama_model")
        self.max_tokens = max_tokens
        comprobar_local(self.settings, self.modelo)
        self.uso = {"llamadas": 0, "tokens_in": 0, "tokens_out": 0, "segundos": 0.0}

    def __call__(self, prompt: str) -> str:
        import time

        inicio = time.monotonic()

        with measure_request() as tiempos:
            try:
                # complete() descarga antes cualquier otro modelo cargado (unload_others) y usa siempre
                # las mismas opciones de carga para este modelo.
                texto = self.proveedor.complete([{"role": "user", "content": prompt}], model=self.modelo,
                                                max_tokens=self.max_tokens)
            finally:
                metricas = tiempos.pending or {}
                self.uso["llamadas"] += 1
                self.uso["tokens_in"] += metricas.get("prompt_tokens") or 0
                self.uso["tokens_out"] += metricas.get("tokens") or 0
                self.uso["segundos"] += time.monotonic() - inicio

        return texto

    def cancel(self):
        cancelar = getattr(self.proveedor, "cancel", None)

        if cancelar:
            cancelar()
