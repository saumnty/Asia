"""Escuchar una frase y leer una respuesta (frase por frase, core/voice/reading.py).

Los motores se crean al primer uso: activar la voz no carga Whisper hasta
que se escucha algo. Micrófono, VAD y motores se pueden inyectar (pruebas).
"""
import threading
import time
from dataclasses import dataclass

import numpy as np

from core import flag_2x, timing
from core.voice import build_stt, build_tts, voice_settings
from core.voice.corrections import fix_commands
from core.voice.notices import Notices
from core.voice.reading import Reading
from core.voice.stt import is_hallucination
from core.voice.vocabulary import build_prompt
from core.voice.audio import FRAME, SAMPLE_RATE
from core.voice.vad import DONE, NO_SPEECH, SPEAKING, TOO_LONG, EndOfSpeech

# Heard.reason cuando lo transcrito es una alucinación conocida de Whisper.
HALLUCINATION = "alucinación"
# Audio que se deja antes y después de la voz al pasarlo a Whisper.
MARGIN_FRAMES = round(0.3 * SAMPLE_RATE / FRAME)


@dataclass
class Heard:
    """Lo que se entendió de una frase y cuánto tardó la transcripción.

    audio_seconds es lo que se le pasó a Whisper (la voz con un margen);
    recorded_seconds, todo lo grabado (la espera antes de hablar y el
    silencio del final incluidos).
    """
    text: str
    reason: str
    audio_seconds: float = 0.0
    stt_seconds: float = 0.0
    recorded_seconds: float = 0.0


@dataclass
class Calibration:
    """Ruido del cuarto según el VAD: probabilidad de voz de cada tramo en silencio."""
    p95: float
    peak: float
    over_threshold: float
    threshold_before: float
    threshold: float


def calibrated_threshold(probabilities, threshold, margin=0.15, ceiling=0.9):
    """Umbral para que el ruido no cuente como voz: solo sube, nunca baja."""
    noise = float(np.percentile(probabilities, 95)) if len(probabilities) else 0.0

    if noise + margin <= threshold:
        return threshold

    return round(min(ceiling, noise + margin), 2)


def speech_part(frames, detector):
    """Los tramos con voz y MARGIN_FRAMES antes y después; todos si no se detectó voz."""
    if detector.first_speech is None:
        return frames

    start = max(0, detector.first_speech - MARGIN_FRAMES)
    return frames[start:detector.last_speech + 1 + MARGIN_FRAMES]


@dataclass
class Spoken:
    """Lo que se leyó en voz alta y cuánto tardó en generarse."""
    text: str
    tts_seconds: float = 0.0
    audio_seconds: float = 0.0


class VoiceSession:
    def __init__(self, settings, stt=None, microphone=None, vad=None, tts=None, speaker=None, vocabulary=None):
        self.settings = settings
        self.config = voice_settings(settings)
        # Texto para initial_prompt de Whisper; se rehace en cada frase (apps aprendidas).
        self.vocabulary = vocabulary or (lambda: build_prompt(self.settings, self.config))
        self._stt = stt
        self._microphone = microphone
        self._vad = vad
        self._tts = tts
        self._speaker = speaker
        self.reading = None
        self.voice_preload = None
        self.stt_preload = None
        self._wake_model = None

    @property
    def tts(self):
        if self._tts is None:
            self._tts = build_tts(self.settings)

        return self._tts

    @property
    def speaker(self):
        if self._speaker is None:
            from core.voice.audio import Speaker

            self._speaker = Speaker()

        return self._speaker

    def preload_voice(self):
        """Carga la voz en un hilo: la primera lectura no detiene los tokens ni retrasa Ctrl+C.

        Si falla, no se avisa aquí: lo dirá la primera lectura.
        """
        if self.voice_preload is not None:
            return self.voice_preload

        try:
            tts = self.tts
        except Exception:
            return None

        if not hasattr(tts, "load"):
            return None

        def load():
            try:
                tts.load()
                self.notices.warm()
            except Exception:
                pass

        self.voice_preload = threading.Thread(target=load, name="asia-voz", daemon=True)
        self.voice_preload.start()
        return self.voice_preload

    def preload_stt(self):
        """Calienta Whisper en un hilo: la primera frase hablada no paga la carga del modelo.

        Si falla, no se avisa aquí: lo dirá la primera transcripción.
        """
        if self.stt_preload is not None:
            return self.stt_preload

        try:
            stt = self.stt
        except Exception:
            return None

        if not hasattr(stt, "warm"):
            return None

        def warm():
            try:
                try:
                    prompt = self.vocabulary()
                except Exception:
                    prompt = ""

                stt.warm(prompt)
            except Exception:
                pass

        self.stt_preload = threading.Thread(target=warm, name="asia-whisper", daemon=True)
        self.stt_preload.start()
        return self.stt_preload

    @property
    def notices(self) -> Notices:
        """Los avisos fijos (core/voice/notices.py), con la misma voz que las respuestas."""
        if getattr(self, "_notices", None) is None:
            self._notices = Notices(self.tts)

        return self._notices

    def start_reading(self) -> Reading:
        """Una lectura frase por frase (core/voice/reading.py); corta la anterior si seguía."""
        self.stop_speaking()
        self.reading = Reading(self.tts, self.speaker, timing.current(), self.notices,
                               normalizar=flag_2x.activo(self.settings), max_chars=self.config["max_spoken_chars"])
        return self.reading

    @property
    def speaking(self) -> bool:
        return self.reading is not None and self.reading.active

    def stop_speaking(self) -> bool:
        """Corta la lectura en curso. True si había algo sonando o por sonar."""
        reading, self.reading = self.reading, None

        if reading is None or not reading.active:
            return False

        reading.stop()
        return True

    def wait_reading(self, timeout=None):
        if self.reading is not None:
            self.reading.wait(timeout)

    def speak(self, answer: str) -> Spoken:
        """Lee answer entera y espera a que termine (asia --voz "mensaje"). Ctrl+C corta la lectura."""
        reading = self.start_reading()
        reading.finish(answer)

        try:
            reading.wait()
        except KeyboardInterrupt:
            self.stop_speaking()

        return Spoken(" ".join(reading.spoken), reading.tts_seconds, reading.audio_seconds)

    def unload(self):
        """Libera los modelos ("/sin voz"): Whisper y la voz de Piper ocupan ~380 MB."""
        self.stop_speaking()

        for engine in (self._stt, self._tts):
            if engine is not None and hasattr(engine, "unload"):
                engine.unload()

        self._stt = self._tts = None
        self.voice_preload = None
        self.stt_preload = None
        self._wake_model = None

    def wake_listener(self, on_wake):
        """La escucha de la palabra de activación (core/voice/wake.py), sin empezar.

        Usa el micrófono de la sesión y no escucha mientras Asia lee en voz alta.
        El modelo de openWakeWord se carga la primera vez.
        """
        from core.voice.wake import WakeListener, load_model, wake_config

        if self._wake_model is None:
            self._wake_model = load_model(self.config)

        settings = wake_config(self.config)
        return WakeListener(self._wake_model, self.microphone, settings["wake_threshold"], on_wake,
                            paused=lambda: self.speaking, min_chunks=settings["wake_min_chunks"])

    @property
    def stt(self):
        if self._stt is None:
            self._stt = build_stt(self.settings)

        return self._stt

    @property
    def microphone(self):
        if self._microphone is None:
            from core.voice.audio import Microphone

            self._microphone = Microphone()

        return self._microphone

    @property
    def vad(self):
        if self._vad is None:
            from core.voice.vad import SileroVAD

            self._vad = SileroVAD()

        return self._vad

    def listen(self, stop_requested=lambda: False, on_level=None) -> Heard:
        """Graba hasta el fin de la frase (silencio) o hasta stop_requested() (Enter).

        El audio queda solo en memoria. Si no hubo voz, text es "". on_level(tramo), si se da, recibe cada tramo
        mientras se oye (la onda de la ventanita, 2.x): un error suyo no corta la escucha.
        """
        # Volver a escuchar corta la lectura: el micrófono no debe oír a Asia.
        self.stop_speaking()
        detector = EndOfSpeech.from_config(self.config)
        self.vad.reset()
        frames = []
        reason = NO_SPEECH
        spoke = False

        with self.microphone.open() as stream:
            for frame in stream:
                frames.append(frame)
                state = detector.feed(self.vad.probability(frame))
                spoke = spoke or state == SPEAKING

                if on_level is not None:
                    try:
                        on_level(frame)
                    except Exception:
                        on_level = None

                if stop_requested():
                    reason = "enter"
                    break

                if state in (DONE, NO_SPEECH, TOO_LONG):
                    reason = state
                    break

        # Sin voz no se llama a Whisper, tampoco con Enter: con 0 s de voz escribía
        # "Subtítulos por la comunidad de Amara.org".
        if not frames or not spoke:
            return Heard("", reason)

        recorded = len(frames) * FRAME / SAMPLE_RATE
        audio = np.concatenate(speech_part(frames, detector))
        start = time.perf_counter()
        text = self.stt.transcribe(audio, self.vocabulary())
        seconds = time.perf_counter() - start

        if is_hallucination(text, self.config.get("stt_hallucinations") or []):
            return Heard("", HALLUCINATION, len(audio) / SAMPLE_RATE, seconds, recorded)

        text = fix_commands(text, self.config.get("stt_vocabulary") or [])
        return Heard(text, reason, len(audio) / SAMPLE_RATE, seconds, recorded)

    def calibrate(self, seconds=3.0) -> Calibration:
        """Mide el ruido del cuarto (hay que estar en silencio) y sube el umbral del VAD si hace falta.

        El umbral nuevo vale para esta sesión de voz; no se escribe en config.
        """
        self.vad.reset()
        probabilities = []

        with self.microphone.open() as stream:
            for frame in stream:
                probabilities.append(self.vad.probability(frame))

                if len(probabilities) * FRAME >= seconds * SAMPLE_RATE:
                    break

        before = self.config["vad_threshold"]
        self.config["vad_threshold"] = calibrated_threshold(probabilities, before)

        return Calibration(
            p95=float(np.percentile(probabilities, 95)) if probabilities else 0.0,
            peak=max(probabilities, default=0.0),
            over_threshold=sum(p >= before for p in probabilities) / len(probabilities) if probabilities else 0.0,
            threshold_before=before,
            threshold=self.config["vad_threshold"],
        )
