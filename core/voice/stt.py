"""Voz a texto.

Interfaz: transcribe(audio float32 mono a 16 kHz, prompt) -> texto. prompt es
el vocabulario de Asia (core/voice/vocabulary.py) como initial_prompt. FasterWhisperSTT
corre siempre en CPU (int8): la GPU de 4 GB la ocupa el 7B de Ollama y no
debe desalojarse. El modelo se lee de models_dir; Asia no lo descarga.
"""
import os
import re
import threading
import unicodedata

import numpy as np

from core.voice import project_path


def plain_words(text: str) -> str:
    """Minúsculas, sin acentos ni puntuación: "¡Suscríbete!" -> "suscribete"."""
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", text))


def is_hallucination(text: str, phrases) -> bool:
    """True si text son solo frases de voice.stt_hallucinations ("Subtítulos por la comunidad
    de Amara.org", "Gracias por ver el video"): lo que Whisper escribe con silencio o ruido.
    Con algo más ("gracias por ver el video que mandé"), es lo que se dijo."""
    words = plain_words(text)

    if not words:
        return False

    # Las más largas primero: "suscribete al canal" antes que "suscribete".
    for phrase in sorted({plain_words(p) for p in phrases if plain_words(p)}, key=len, reverse=True):
        words = re.sub(rf"\b{re.escape(phrase)}\b", " ", words)

    return not words.strip()


class MissingModel(RuntimeError):
    pass


class FasterWhisperSTT:
    def __init__(self, config):
        self.config = config
        self.model = None
        # Un solo hilo carga y transcribe a la vez: si el calentamiento sigue, la primera
        # frase espera a que termine en vez de cargar el modelo por segunda vez.
        self.busy = threading.RLock()

    def model_path(self):
        return project_path(self.config["models_dir"]) / f"faster-whisper-{self.config['stt_model']}"

    def load(self):
        with self.busy:
            return self._load()

    def _load(self):
        if self.model is not None:
            return self.model

        path = self.model_path()

        if not (path / "model.bin").exists():
            raise MissingModel(
                f"Falta el modelo de voz a texto en {path}. Descárgalo (una vez) con:\n"
                f"  .venv\\Scripts\\python.exe -c \"from faster_whisper.utils import download_model; "
                f"download_model('{self.config['stt_model']}', output_dir=r'{path}')\""
            )

        from faster_whisper import WhisperModel

        # Siempre CPU: device no se lee de config a propósito.
        self.model = WhisperModel(
            str(path), device="cpu", compute_type=self.config["stt_compute_type"],
            cpu_threads=max(1, (os.cpu_count() or 4) // 2), local_files_only=True,
        )
        return self.model

    def transcribe(self, audio: np.ndarray, prompt: str = "") -> str:
        with self.busy:
            segments, _ = self.load().transcribe(
                audio, language=self.config["language"], beam_size=self.config["stt_beam_size"],
                condition_on_previous_text=False, vad_filter=False, initial_prompt=prompt or None,
            )
            return " ".join(segment.text.strip() for segment in segments).strip()

    def warm(self, prompt: str = ""):
        """Carga el modelo y transcribe un segundo de silencio: la primera frase real ya no paga
        la carga ni el arranque en frío de CPU. El texto que salga se descarta."""
        self.transcribe(np.zeros(16000, dtype=np.float32), prompt)

    def unload(self):
        with self.busy:
            self.model = None
