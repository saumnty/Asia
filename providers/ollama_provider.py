import re
import sys

from config.settings_manager import SettingsManager
from core.timing import ollama_metrics, step
from providers.ollama_models import (ThinkFilter, drop_client, strip_think, think_kwargs, turno_de_carga,
                                     unload_others)


# Medido en prompts reales de Asia: entre 3,3 y 4,1 caracteres por token.
# Se usa el valor bajo para que la estimación peque de grande.
CHARS_PER_TOKEN = 3.3

# Espacio que se deja para la respuesta dentro de la ventana de contexto.
RESPONSE_RESERVE_TOKENS = 1024

# Opciones que van encima de todas las demás en cada llamada (ollama_fixed_options).
# Las mediciones de test/manual fijan REPEATABLE_OPTIONS: misma respuesta en cada corrida.
FIXED_OPTIONS_SETTING = "ollama_fixed_options"
REPEATABLE_OPTIONS = {"seed": 42, "temperature": 0}


def make_repeatable():
    """Seed fijo y temperatura 0 en todas las llamadas a Ollama de esta ejecución."""
    SettingsManager.set_overrides({**SettingsManager.overrides, FIXED_OPTIONS_SETTING: REPEATABLE_OPTIONS})


def estimate_tokens(messages: list[dict]) -> int:
    return int(sum(len(message["content"]) for message in messages) / CHARS_PER_TOKEN)


def model_options(settings, model: str) -> dict:
    """num_ctx (ollama_num_ctx) y lo propio del modelo (ollama_model_options, p. ej. num_gpu).

    Todas las llamadas que cargan un modelo las llevan iguales: si una cambia
    num_ctx o num_gpu, Ollama lo vuelve a cargar.
    """
    own = (settings.get("ollama_model_options") or {}).get(model) or {}
    return {"num_ctx": settings.get("ollama_num_ctx"), **own}


def ollama_options(settings, messages: list[dict], model: str | None = None, **extra) -> dict:
    """Opciones de Ollama para model (sin él, ollama_model), con su ventana de contexto.

    Si el prompt más la respuesta no caben, Ollama recorta el principio del
    prompt sin avisar (p. ej. la petición del usuario en generate_code), así
    que se avisa por stderr para que el resultado no se tome como fiable.
    """
    options = model_options(settings, model or settings.get("ollama_model"))
    num_ctx = options["num_ctx"]
    estimated = estimate_tokens(messages)

    if estimated + RESPONSE_RESERVE_TOKENS > num_ctx:
        print(
            f"[Aviso] El prompt (~{estimated} tokens estimados) y la respuesta "
            f"no caben en ollama_num_ctx={num_ctx}: Ollama descartará el "
            f"principio del prompt. Sube ollama_num_ctx en config/settings.json.",
            file=sys.stderr
        )

    return {**options, **extra, **(settings.get(FIXED_OPTIONS_SETTING) or {})}


def review_options(settings) -> dict:
    """Opciones para las revisiones de código, no para el chat.

    Temperatura baja para que el modelo no improvise hallazgos y penalización
    de repetición porque qwen2.5-coder:7b repetía el mismo hallazgo varias
    veces.
    """
    return {
        "temperature": settings.get("ollama_temperature"),
        "repeat_penalty": settings.get("ollama_repeat_penalty"),
    }


def cut_notice(response, max_tokens) -> str:
    """Aviso si Ollama cortó la respuesta por el tope (done_reason "length")."""
    if not max_tokens or response is None or response.get("done_reason") != "length":
        return ""

    return f"\n\n{CUT_NOTICE.format(max_tokens)}"


# Fin de frase: como en core/voice/reading.py, y también al final del texto.
# Lo más que se retiene sin ver un fin de frase cuando hay tope de tokens.
HELD_MAX_CHARS = 160
# Con lo que acaba una frase completa (para marcar con «…» una respuesta cortada a media frase).
CUT_SENTENCE_END = (".", "!", "?", "…", ":", "»", "\"", ")", "]")
SENTENCE_END = re.compile(r"(?<=[^\d\s])[.!?…]+[\"')\]»]*(?=\s|$)|\n")


def sentence_split(text: str) -> tuple:
    """(frases completas, resto sin terminar): el resto es lo que va después del último fin de frase."""
    ends = [match.end() for match in SENTENCE_END.finditer(text)]

    return (text[:ends[-1]], text[ends[-1]:]) if ends else ("", text)


def until_last_sentence(text: str) -> str:
    """text hasta la última frase completa; igual si no tiene ninguna."""
    done, _ = sentence_split(text)

    return done.rstrip() if done else text


CUT_NOTICE = "[Respuesta recortada en {} tokens (answer_limits en config).]"
CUT_PREFIX, _, CUT_SUFFIX = CUT_NOTICE.partition("{}")


def without_cut_notice(text: str) -> tuple:
    """(texto, aviso): separa el aviso de cut_notice, que no es parte de la respuesta del modelo."""
    body, mark, rest = text.rpartition(f"\n\n{CUT_PREFIX}")

    if mark and rest.endswith(CUT_SUFFIX) and rest.removesuffix(CUT_SUFFIX).isdigit():
        return body, f"{CUT_PREFIX}{rest}"

    return text, ""


class OllamaProvider:
    def __init__(self):
        self.settings = SettingsManager()
        self._client = None

    @property
    def client(self):
        """Cliente de Ollama. Se importa al primer uso: la librería tarda ~2 s en cargar."""
        if self._client is None:
            import ollama
            from core.rag.embedder import direct_host

            # 127.0.0.1: con "localhost" Windows espera ~2 s en cada conexión nueva (tras >5 s inactiva).
            self._client = ollama.Client(host=direct_host(self.settings.get("ollama_host") or "http://localhost:11434"))

        return self._client

    @client.setter
    def client(self, client):
        self._client = client

    def cancel(self):
        """Ctrl+C: cierra la conexión para que Ollama deje de generar."""
        drop_client(self)

    def complete(self, messages: list[dict], on_chunk=None, review=False, model=None, think=False, max_tokens=None) -> str:
        """Envía los mensajes y devuelve la respuesta completa.

        Si se pasa on_chunk, la respuesta se transmite en streaming y cada
        fragmento se entrega a on_chunk a medida que llega. Con review=True
        se usan las opciones de revisión (review_options). model elige el
        modelo de esta llamada; sin él, ollama_model. think activa el modo
        de razonamiento en los modelos que lo tienen; el razonamiento no se
        devuelve, solo la respuesta. max_tokens limita la longitud de la
        respuesta (num_predict).
        """
        # Se lee en cada llamada para que un cambio en settings.json se
        # aplique sin reiniciar Asia.
        model = model or self.settings.get("ollama_model")
        with turno_de_carga(), step("descargar otros modelos", minimo=0.1):
            unload_others(self.client, model, self.settings)

        extra = review_options(self.settings) if review else {}

        # Tope de la respuesta: num_predict no recarga el modelo (num_ctx sí).
        if max_tokens:
            extra["num_predict"] = max_tokens

        options = ollama_options(self.settings, messages, model, **extra)
        thinking = think_kwargs(self.client, model, think)

        if on_chunk is None:
            response = self.client.chat(
                model=model,
                messages=messages,
                options=options,
                **thinking
            )
            ollama_metrics(response)

            answer = strip_think(response["message"]["content"])
            notice = cut_notice(response, max_tokens)

            # Si el tope la cortó, termina en la última frase completa, no a la mitad.
            return (until_last_sentence(answer) if notice else answer) + notice

        stream = self.client.chat(
            model=model,
            messages=messages,
            stream=True,
            options=options,
            **thinking
        )

        visible = ThinkFilter()
        full_response = ""
        # Con tope, la frase a medias no se muestra hasta que termina: si el tope corta la
        # respuesta, esa frase se descarta y lo que se vio ya acaba en una frase completa.
        held = ""
        last = None
        forced = False

        def show(text):
            nonlocal full_response

            if text:
                on_chunk(text)
                full_response += text

        def release():
            nonlocal held, forced

            done, held = sentence_split(held)
            show(done)

            # Sin fin de frase en mucho texto («Teeee amoooo…», una lista sin puntos): no se retiene
            # todo hasta el tope, que dejaba la pantalla (y la voz) vacía durante la generación.
            if len(held) > HELD_MAX_CHARS:
                cut = max(held.rfind(" "), held.rfind("\n")) + 1 or len(held)
                show(held[:cut])
                held = held[cut:]
                forced = True

        for chunk in stream:
            last = chunk
            content = visible.feed(chunk["message"]["content"] or "")

            if not content:
                continue

            if max_tokens:
                held += content
                release()
            else:
                show(content)

        # El último fragmento (done) trae las métricas de la respuesta.
        ollama_metrics(last)
        held += visible.flush()
        notice = cut_notice(last, max_tokens)

        if held:
            release()

        # Cortada por el tope y con una frase completa ya mostrada: lo que queda a medias sobra.
        if held and not (notice and full_response):
            show(held)

        # Cortada por el tope con una frase a medias ya mostrada (el corte forzado de release): se marca con «…»
        # para que no parezca una frase terminada. Se muestra y no se reescribe: ya salió por pantalla y por voz.
        if notice and forced and full_response.rstrip() and not full_response.rstrip().endswith(CUT_SENTENCE_END):
            show("…")

        show(notice)
        return full_response
