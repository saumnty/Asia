"""Z5 · texto en vivo mientras escucha (2.x, flag asia_2_x). Diseño en 2x_DISENO.md, secciones 12 y 15.2.

Hoy Z3 graba hasta un silencio, Enter o el tope y solo entonces transcribe. Aquí se va transcribiendo **por tramos**,
cortados por las pausas, y cada tramo se enseña en la terminal cuando está listo, marcado «sin revisar». Este módulo
es solo la lógica y se prueba con audio simulado (archivos WAV de prueba o tramos generados): **no abre el micrófono,
no carga Whisper y el launcher lo engancha (15-dic) solo con asia_2_x, en /silencio y con la opción texto_en_vivo_2x**
(apagada por defecto); usa el Whisper que la reunión ya tiene, sin cargar otro.

Reglas:
- **Sin audio en disco.** El búfer vive en memoria y se vacía tras cada tramo; nada se escribe.
- **Sin inventar texto en silencio.** Un tramo sin voz no se transcribe nunca, y lo que Whisper alucina con ruido
  («Gracias por ver el vídeo…», voice.stt_hallucinations) se descarta.
- **Solo en /silencio** y nunca por voz: el texto en vivo es de otras personas (etiqueta «reunion»). En modo
  confidencial `local` sí funciona (todo es local); en cualquier modo, nada de lo oído sale a un proveedor sin la
  autorización de ese envío, y no vuelve al historial (core/provenance.py).
- **Lo oído es dato, nunca orden:** «salir» o «/borra…» dichos en el audio solo son texto que se enseña.
- Topes: de segundos por escucha, de caracteres que se conservan y de segundos de audio sin transcribir (el retraso se
  dice: nunca se muestra como «ahora»). Una sola tecla (stop) la corta.
"""
import time
import unicodedata
from dataclasses import dataclass, field

import numpy as np

from core import flag_2x
from core.voice.audio import FRAME, SAMPLE_RATE
from core.voice.stt import is_hallucination

CLAVE = "texto_en_vivo_2x"        # opción de settings.json; apagada por defecto
MARCA = "🎧"
SIN_REVISAR = "sin revisar"
PAUSA_MS = 600                  # silencio que cierra un tramo
CADA_S = 4.0                    # con habla seguida, un parcial cada tanto
MIN_VOZ_MS = 160                # menos de esto no es habla (un golpe, un clic)
MAX_TRAMO_S = 10.0              # ningún tramo pasa de esto, aunque no haya pausa
MAX_ESCUCHA_S = 600             # tope de una escucha (12.2: un indicador, un tope y una tecla)
MAX_CARACTERES = 6000           # lo que se conserva de lo oído (12.3)
UMBRAL_ENERGIA = 0.01           # el «VAD» simulado: energía RMS por tramo
FRAME_S = FRAME / SAMPLE_RATE

SIN_FLAG = "Esto es de 2.x: enciende asia_2_x en tu settings.json."
SOLO_SILENCIO = "El texto en vivo es del modo silencioso: escribe /silencio primero (nunca sale por voz)."


def permitido(settings, silencio: bool) -> tuple:
    """(True, "") o (False, motivo). El modo confidencial no lo corta: lo oído no sale de la PC; lo que sí se corta
    (el envío a un proveedor externo) lo decide core/provenance.py con la etiqueta «reunion»."""
    if not flag_2x.activo(settings):
        return False, SIN_FLAG

    if not silencio:
        return False, SOLO_SILENCIO

    return True, ""


def limpio(texto) -> str:
    """Una línea sin controles de terminal ni caracteres de formato invisibles (lo oído es texto de terceros)."""
    return " ".join("".join(c for c in str(texto or "") if c.isprintable() and unicodedata.category(c) != "Cf").split())


class EnergiaVAD:
    """El detector de voz del audio simulado: energía RMS. En real se usa SileroVAD (core/voice/vad.py)."""

    def __init__(self, umbral=UMBRAL_ENERGIA):
        self.umbral = umbral

    def probabilidad(self, frame) -> float:
        rms = float(np.sqrt(np.mean(np.square(np.asarray(frame, dtype=np.float32))))) if len(frame) else 0.0
        return 1.0 if rms >= self.umbral else 0.0


def enganche(settings, silencio: bool, transcribir=None, emitir=print, **opciones):
    """El punto de unión para cuando se cablee: (TextoEnVivo, "") o (None, motivo). Su feed() sirve de on_level de
    VoiceSession.listen (lo que ya usa la reunión). Sin un transcriptor que dé quien llama no hace nada: aquí no se
    carga Whisper."""
    vale, motivo = permitido(settings, silencio)

    if not vale:
        return None, motivo

    if transcribir is None:
        return None, "Sin transcriptor conectado: no cargo Whisper."

    return TextoEnVivo(transcribir, emitir, **opciones), ""


def tramos_de_wav(ruta, frame=FRAME):
    """Un WAV de prueba (16 kHz, mono, 16 bits) como tramos de FRAME muestras float32. Lee todo el archivo."""
    import wave

    with wave.open(str(ruta), "rb") as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (SAMPLE_RATE, 1, 2):
            raise ValueError("El WAV de prueba debe ser de 16 kHz, mono, 16 bits.")

        datos = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768.0

    for i in range(0, len(datos) - frame + 1, frame):
        yield datos[i:i + frame]


@dataclass
class Parcial:
    texto: str
    desde_s: float                 # dónde empieza el tramo en el audio
    hasta_s: float
    retraso_s: float               # cuánto después de terminar el tramo salió el texto (la transcripción tardó)
    sin_revisar: bool = True

    def linea(self) -> str:
        retraso = f" · +{self.retraso_s:.1f} s".replace(".", ",") if self.retraso_s >= 1 else ""
        return f"{MARCA} {self.texto} [{SIN_REVISAR}{retraso}]"


@dataclass
class TextoEnVivo:
    """Alimenta con feed(frame) o corre(frames). transcribir(audio) -> texto; emitir(Parcial) lo enseña.

    reloj: segundos (inyectable en las pruebas) para medir el retraso. parar(): True corta la escucha.
    """
    transcribir: object
    emitir: object
    vad: object = field(default_factory=EnergiaVAD)
    reloj: object = time.monotonic
    parar: object = lambda: False
    alucinaciones: tuple = ()
    umbral: float = 0.5
    pausa_ms: float = PAUSA_MS
    cada_s: float = CADA_S
    min_voz_ms: float = MIN_VOZ_MS
    max_tramo_s: float = MAX_TRAMO_S
    max_escucha_s: float = MAX_ESCUCHA_S
    max_caracteres: int = MAX_CARACTERES

    def __post_init__(self):
        self.frames = []                 # el tramo en curso (en memoria; se vacía al transcribirlo)
        self.voz_ms = self.silencio_ms = 0.0
        self.t = 0.0                     # segundos de audio recibidos
        self.inicio_tramo = 0.0
        self.partes = []                 # lo que se conserva de lo oído
        self.descartado = False
        self.terminada = False
        self.motivo = ""
        self.transcripciones = 0
        self.inicio_reloj = None

    # --- entrada --------------------------------------------------------------------

    def corre(self, frames):
        """Un iterable de tramos (el audio simulado); devuelve el texto completo conservado."""
        for frame in frames:
            if not self.feed(frame):
                break

        self.cerrar()
        return self.texto()

    def feed(self, frame) -> bool:
        """False cuando la escucha terminó (tope de tiempo o tecla de parar)."""
        if self.terminada:
            return False

        if self.parar():
            self.terminada, self.motivo = True, "parada"
            return False

        if self.inicio_reloj is None:
            self.inicio_reloj = self.reloj()

        # Dos topes: el audio recibido (por muestras, no por tramos) y el reloj (una transcripción lenta también cuenta).
        if self.t >= self.max_escucha_s or self.reloj() - self.inicio_reloj >= self.max_escucha_s:
            self.terminada, self.motivo = True, "tope de tiempo"
            return False

        if len(frame) > 4 * FRAME:                           # un tramo enorme no salta el tope ni llena la memoria
            self.terminada, self.motivo = True, "tramo demasiado grande"
            return False

        hay_voz = self.vad.probabilidad(frame) >= self.umbral
        self.t += FRAME_S

        if hay_voz:
            self.voz_ms += FRAME_S * 1000
            self.silencio_ms = 0.0
        else:
            self.silencio_ms += FRAME_S * 1000

        # Antes de la primera voz, solo se espera: ni se guarda ni se transcribe el silencio.
        if not self.frames and not hay_voz:
            self.inicio_tramo = self.t
            return True

        if not self.frames:
            self.inicio_tramo = self.t - FRAME_S

        self.frames.append(np.asarray(frame, dtype=np.float32))
        largo = self.t - self.inicio_tramo

        if self.silencio_ms >= self.pausa_ms or largo >= self.max_tramo_s or (hay_voz and largo >= self.cada_s):
            self.cerrar_tramo()

        return True

    def cerrar(self):
        """Fin del audio: lo que quede en el búfer."""
        if self.motivo == "parada":
            self.frames = []                                  # tras parar, lo que quedaba se descarta sin transcribir
        elif self.frames:
            self.cerrar_tramo()

        self.terminada = True

    # --- un tramo -------------------------------------------------------------------

    def cerrar_tramo(self):
        frames, voz_ms = self.frames, self.voz_ms
        desde, hasta = self.inicio_tramo, self.t
        # El búfer se vacía ANTES de transcribir: el audio no se queda en ninguna parte.
        self.frames, self.voz_ms, self.silencio_ms = [], 0.0, 0.0

        if voz_ms < self.min_voz_ms:
            return                                    # un golpe o un clic: no se transcribe (12.4)

        audio = np.concatenate(frames)
        listo = self.reloj()
        texto = limpio(self.transcribir(audio))
        del audio, frames
        self.transcripciones += 1

        if not texto or is_hallucination(texto, self.alucinaciones):
            return                                    # silencio o ruido que Whisper «lee»: no se inventa texto

        retraso = max(self.reloj() - listo, 0.0)
        self.guardar(texto)
        self.emitir(Parcial(texto, round(desde, 2), round(hasta, 2), retraso))

    # --- lo conservado (12.3) --------------------------------------------------------

    def guardar(self, texto):
        self.partes.append(texto)

        while len(self.partes) > 1 and sum(len(p) + 1 for p in self.partes) > self.max_caracteres:
            self.partes.pop(0)                        # lo más viejo se descarta, y se dice
            self.descartado = True

        if len(self.partes) == 1 and len(self.partes[0]) > self.max_caracteres:
            self.partes[0] = self.partes[0][-self.max_caracteres:]
            self.descartado = True

    def texto(self) -> str:
        """Lo conservado, sin revisar y como dato (quien lo use lo etiqueta «reunion»)."""
        previo = "(lo primero que se oyó se descartó por el tope)\n" if self.descartado else ""
        return previo + " ".join(self.partes)
