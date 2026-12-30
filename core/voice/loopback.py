"""Audio de la PC (loopback) para Z3: lo que suena en la reunión, no el micrófono.

LoopbackSource se usa como el Microphone de core/voice/audio.py: open() da
tramos de FRAME muestras float32, mono, 16 kHz, así VoiceSession.listen (VAD
y Whisper) funciona igual. El audio solo vive en memoria: nada se escribe en
disco.

Motores, en este orden (find_backend):
1. sounddevice (ya instalado) si ve un dispositivo de entrada que sea el
   audio del sistema ("Loopback", "Monitor of…", "Mezcla estéreo"…): no hace
   falta instalar nada.
2. soundcard: WASAPI loopback en Windows y el "monitor" de PulseAudio o
   PipeWire en Linux. Se importa solo al usarlo; no está en
   requirements-voice.txt ni se instala solo.
En Mac no hay loopback sin un dispositivo virtual (BlackHole): se avisa.

Si no llega audio (en Windows el loopback no da datos mientras nada suena),
se cuentan tramos de silencio: así el fin por silencio, el tope de tiempo y
Enter siguen funcionando.
"""
import importlib
import queue
import threading
from contextlib import contextmanager

import numpy as np

from core import plataforma
from core.voice.audio import FRAME, SAMPLE_RATE

# Nombres de dispositivo que son el audio del sistema, en minúsculas.
LOOPBACK_HINTS = ("loopback", "monitor of", "stereo mix", "mezcla estéreo", "mezcla estereo", "what u hear",
                  "blackhole")
# Si el mismo dispositivo sale por varias API de Windows, se prefiere en este orden (WDM-KS es la
# más delicada: formatos fijos y acceso exclusivo).
HOSTAPI_ORDER = ("Windows WASAPI", "Windows DirectSound", "MME", "Windows WDM-KS")
# Lo que se espera un bloque antes de contarlo como silencio.
WAIT_S = 0.25
# Lo que se espera a que el hilo de captura suelte el dispositivo.
CLOSE_WAIT_S = 2
# Tamaño de cada bloque que se le pide al motor: 0,1 s.
BLOCK_S = 0.1

NO_BACKEND_MAC = (
    "En Mac no puedo oír el audio de la PC sin un dispositivo virtual (por ejemplo BlackHole) "
    "como salida de la reunión."
)
NO_BACKEND = (
    "No encuentro cómo oír el audio de la PC: activa «Mezcla estéreo» en Windows o instala "
    "soundcard (.venv\\Scripts\\python.exe -m pip install soundcard)."
)


def to_mono_16k(data, rate) -> np.ndarray:
    """Un bloque (muestras × canales, o solo muestras) a mono float32 de 16 kHz."""
    audio = np.asarray(data, dtype=np.float32)

    if audio.ndim == 2:
        audio = audio.mean(axis=1)

    if rate == SAMPLE_RATE or not len(audio):
        return audio.astype(np.float32)

    count = max(1, round(len(audio) * SAMPLE_RATE / rate))
    positions = np.arange(count) * (rate / SAMPLE_RATE)
    return np.interp(positions, np.arange(len(audio)), audio).astype(np.float32)


class FrameSplitter:
    """Junta bloques de cualquier tamaño y los corta en tramos de FRAME."""

    def __init__(self, frame=FRAME):
        self.frame = frame
        self.pending = np.zeros(0, dtype=np.float32)

    def feed(self, audio):
        self.pending = np.concatenate([self.pending, audio])
        frames = []

        while len(self.pending) >= self.frame:
            frames.append(self.pending[:self.frame])
            self.pending = self.pending[self.frame:]

        return frames


class LoopbackSource:
    """Como Microphone, pero con el audio del sistema.

    backend: un objeto con name, rate y blocks(stop) (un generador de
    bloques numpy que termina cuando stop está puesto). Corre en un hilo.
    """

    def __init__(self, backend, wait_s=WAIT_S):
        self.backend = backend
        self.wait_s = wait_s
        # El hilo de una captura que no terminó a tiempo: mientras viva, no se abre otra.
        self.stuck = None

    @property
    def name(self):
        return self.backend.name

    @contextmanager
    def open(self):
        if self.stuck is not None and self.stuck.is_alive():
            raise RuntimeError("La captura anterior del audio de la PC todavía no se cerró.")

        blocks = queue.Queue()
        stop = threading.Event()
        failed = []

        def capture():
            try:
                for block in self.backend.blocks(stop):
                    blocks.put(block)

                    if stop.is_set():
                        break
            except Exception as e:  # el hilo no debe morir callado
                failed.append(e)

        thread = threading.Thread(target=capture, name="asia-loopback", daemon=True)
        thread.start()

        try:
            yield self._frames(blocks, failed, thread)
        finally:
            stop.set()
            thread.join(timeout=CLOSE_WAIT_S)
            self.stuck = thread if thread.is_alive() else None

    def _frames(self, blocks, failed, thread):
        splitter = FrameSplitter()
        silence = np.zeros(round(self.wait_s * SAMPLE_RATE), dtype=np.float32)

        while True:
            if failed:
                raise RuntimeError(f"Falló la captura del audio de la PC: {failed[0]}")

            try:
                audio = to_mono_16k(blocks.get(timeout=self.wait_s), self.backend.rate)
            except queue.Empty:
                if not thread.is_alive() and not failed:
                    return

                audio = silence

            yield from splitter.feed(audio)


class SoundcardBackend:
    """WASAPI loopback (Windows) o monitor de PulseAudio/PipeWire (Linux) con soundcard."""

    def __init__(self, module, rate=48000):
        self.sc = module
        self.rate = rate
        speaker = module.default_speaker()
        self.microphone = module.get_microphone(id=str(speaker.name), include_loopback=True)
        self.name = f"soundcard: {speaker.name}"

    def blocks(self, stop):
        numframes = round(self.rate * BLOCK_S)

        with self.microphone.recorder(samplerate=self.rate, blocksize=numframes) as recorder:
            while not stop.is_set():
                yield recorder.record(numframes=numframes)


class SounddeviceBackend:
    """Un dispositivo de entrada de sounddevice que ya es el audio del sistema."""

    def __init__(self, module, index, device):
        self.sd = module
        self.index = index
        self.rate = int(device.get("default_samplerate") or 48000)
        self.channels = max(1, min(2, int(device.get("max_input_channels") or 1)))
        self.name = f"sounddevice: {device.get('name')}"

    def blocks(self, stop):
        chunks = queue.Queue()

        def callback(data, count, time_info, status):
            chunks.put(data.copy())

        stream = self.sd.InputStream(device=self.index, samplerate=self.rate, channels=self.channels,
                                     dtype="float32", blocksize=round(self.rate * BLOCK_S), callback=callback)

        with stream:
            while not stop.is_set():
                try:
                    yield chunks.get(timeout=WAIT_S)
                except queue.Empty:
                    continue


def loopback_device(devices, hostapis=()):
    """(índice, dispositivo) de entrada que es el audio del sistema, o None.

    hostapis: los nombres de las API (sd.query_hostapis()); con ellos se prefiere WASAPI a WDM-KS.
    """
    found = []

    for index, device in enumerate(devices):
        name = str(device.get("name") or "").lower()

        if int(device.get("max_input_channels") or 0) > 0 and any(hint in name for hint in LOOPBACK_HINTS):
            api = hostapis[device["hostapi"]] if "hostapi" in device and device["hostapi"] < len(hostapis) else ""
            rank = HOSTAPI_ORDER.index(api) if api in HOSTAPI_ORDER else len(HOSTAPI_ORDER)
            found.append((rank, index, device))

    if not found:
        return None

    _, index, device = min(found, key=lambda item: item[:2])
    return index, device


def find_backend(platform=None, importer=importlib.import_module):
    """(motor, "") o (None, por qué no se puede). No instala nada: solo prueba lo que ya hay."""
    platform = platform or plataforma.nombre()
    problems = []

    try:
        sd = importer("sounddevice")
        hostapis = [api.get("name", "") for api in sd.query_hostapis()] if hasattr(sd, "query_hostapis") else []
        found = loopback_device(list(sd.query_devices()), hostapis)

        if found:
            return SounddeviceBackend(sd, *found), ""
    except Exception as e:
        problems.append(f"sounddevice: {e}")

    if platform == "darwin":
        return None, NO_BACKEND_MAC

    try:
        sc = importer("soundcard")
    except ImportError:
        return None, NO_BACKEND

    try:
        return SoundcardBackend(sc), ""
    except Exception as e:
        problems.append(f"soundcard: {e}")

    detail = "; ".join(problems)
    return None, "No pude abrir el audio de la PC" + (f" ({detail})." if detail else ".")
