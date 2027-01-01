"""Micrófono y altavoz con sounddevice. El audio solo vive en memoria."""
import queue
import sys
from contextlib import contextmanager

import numpy as np

SAMPLE_RATE = 16000
# 512 muestras a 16 kHz (32 ms): el tamaño de tramo de Silero VAD.
FRAME = 512


class Remuestreador:
    """De la frecuencia propia del micrófono a SAMPLE_RATE, por tramos y con estado: un filtro paso bajo (FIR, con su
    estado entre tramos) y una interpolación lineal con la fase acarreada, así no hay saltos en los empalmes."""

    def __init__(self, origen: int, destino: int = SAMPLE_RATE):
        from scipy.signal import firwin

        self.paso = origen / destino
        corte = min(0.45 * destino, 0.45 * origen) / (origen / 2)       # normalizado a Nyquist del origen
        self.b = firwin(63, corte) if origen > destino else np.array([1.0])
        self.z = np.zeros(len(self.b) - 1)
        self.fase = 0.0                         # posición (en muestras de origen) de la próxima muestra de salida
        self.resto = np.zeros(1, dtype=np.float32)      # última muestra filtrada del tramo anterior

    def feed(self, x: np.ndarray) -> np.ndarray:
        from scipy.signal import lfilter

        filtrado, self.z = lfilter(self.b, 1.0, np.asarray(x, dtype=np.float64), zi=self.z)
        todo = np.concatenate([self.resto, filtrado])               # índice 0 = la última muestra del tramo anterior
        posiciones = np.arange(self.fase, len(todo) - 1, self.paso)
        salida = np.interp(posiciones, np.arange(len(todo)), todo).astype(np.float32)
        self.fase = (posiciones[-1] + self.paso if len(posiciones) else self.fase) - (len(todo) - 1)
        self.resto = todo[-1:]
        return salida


def nombre_microfono(sd=None) -> str:
    """El dispositivo de entrada predeterminado, el que abre Asia; no abre el micrófono. Nunca lanza."""
    try:
        if sd is None:
            import sounddevice as sd

        return str((sd.query_devices(kind="input") or {}).get("name") or "").strip() or "no detectado"
    except Exception:
        return "no detectado"


class Microphone:
    """Tramos de FRAME muestras float32 (mono, 16 kHz) mientras está abierto.

    Por defecto abre el dispositivo a 16 kHz (el camino de siempre, el de Enter). Con nativo=True lo abre a su frecuencia
    propia y remuestrea a 16 kHz aquí (por si el remuestreo de Windows entrega silencio). `ruta` dice qué se abrió."""

    def __init__(self, sample_rate=SAMPLE_RATE, frame=FRAME, nativo=False):
        self.sample_rate = sample_rate
        self.frame = frame
        self.nativo = nativo
        self.ruta = {}

    @contextmanager
    def open(self):
        import sounddevice as sd

        frames = queue.Queue()
        tasa, bloque, remuestreo = self.sample_rate, self.frame, None
        dispositivo = {}

        try:
            dispositivo = sd.query_devices(kind="input") or {}
        except Exception:
            pass

        if self.nativo:
            propia = int(dispositivo.get("default_samplerate") or 0)

            if propia and propia != self.sample_rate:
                tasa, bloque = propia, round(self.frame * propia / self.sample_rate)
                remuestreo = Remuestreador(propia, self.sample_rate)

        pendiente = np.zeros(0, dtype=np.float32)

        def callback(data, count, time_info, status):
            nonlocal pendiente
            mono = data[:, 0].copy()

            if remuestreo is None:
                frames.put(mono)
                return

            pendiente = np.concatenate([pendiente, remuestreo.feed(mono)])

            while len(pendiente) >= self.frame:
                frames.put(pendiente[:self.frame].copy())
                pendiente = pendiente[self.frame:]

        stream = sd.InputStream(
            samplerate=tasa, channels=1, dtype="float32",
            blocksize=bloque, callback=callback,
        )
        self.ruta = {"dispositivo": f"[{dispositivo.get('index', '?')}] {dispositivo.get('name', 'predeterminado')}",
                     "frecuencia": tasa, "destino": self.sample_rate, "blocksize": bloque,
                     "latencia": getattr(stream, "latency", None), "canales": 1,
                     "modo": "frecuencia propia + remuestreo" if remuestreo else "directo",
                     "apertura": "al empezar a escuchar"}

        with stream:
            yield FrameReader(frames)


class FrameReader:
    def __init__(self, frames):
        self.frames = frames

    def __iter__(self):
        while True:
            try:
                yield self.frames.get(timeout=2)
            except queue.Empty:
                return


def _a_la_app(audio=None, frecuencia=0):
    """La boca del avatar sigue a la voz (solo si el servicio de la app está encendido). Nunca rompe el sonido."""
    try:
        escritorio = sys.modules.get("core.x2.escritorio")      # sin cargar: no hay servicio, no se importa nada

        if escritorio is not None:
            escritorio.publicar_voz(audio, frecuencia)
    except Exception:
        pass


class Speaker:
    _cortes = 0     # cuántas veces se ha cortado: un corte justo al empezar no deja la boca moviéndose

    def play(self, audio: np.ndarray, sample_rate: int):
        """Reproduce y espera a que termine."""
        import sounddevice as sd

        cortes = self._cortes
        sd.play(audio, sample_rate)
        _a_la_app(audio, sample_rate)

        if cortes != self._cortes:
            _a_la_app()

        sd.wait()

    def stop(self):
        import sounddevice as sd

        self._cortes += 1
        sd.stop()
        _a_la_app()
