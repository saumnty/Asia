r"""Corta audios largos (una plática, una llamada de Discord) en clips de ~10 s para entrenar como negativos.

    C:\Asia\.venv\Scripts\python.exe test\manual\cortar_negativos.py AUDIO.wav [AUDIO.wav ...]
        [--carpeta C:\AsiaVoz\wake_v03\grabaciones] [--frase habla_llamada] [--segundos 10]
        [--prueba CARPETA ...]

Escribe <carpeta>\negativos\<frase>\NNN.wav (16 kHz, mono, 16 bits), siguiendo la numeración que haya; el
audio original no se toca. Un resto de menos de 2 s se descarta.

Sin decir «Oye Asia» en el audio: lo que se corta se entrena como "no es la palabra".

Se niega (y no escribe nada) con el conjunto de prueba: un archivo llamado intento_* o falsas_*, o idéntico
a uno de ellos en --prueba. falsas_01..03 son solo para medir.
"""
import argparse
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))

from empaquetar_mi_voz import TestLeak, digest, is_test_name, test_recordings  # noqa: E402

RATE = 16000
DEFAULT_FOLDER = Path("C:/AsiaVoz/wake_v03/grabaciones")
PHRASE = "habla_llamada"
CLIP_S = 10.0
MIN_S = 2.0


def read_samples(path) -> np.ndarray:
    with wave.open(str(path), "rb") as source:
        if (source.getnchannels(), source.getsampwidth(), source.getframerate()) != (1, 2, RATE):
            raise ValueError(f"{Path(path).name}: no es mono, 16 bits y {RATE} Hz")

        return np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")


def write_clip(path, samples) -> None:
    with wave.open(str(path), "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(RATE)
        target.writeframes(np.asarray(samples, dtype="<i2").tobytes())


def check_sources(sources, test_folders=()) -> None:
    """TestLeak si algún audio es del conjunto de prueba, por su nombre o por su contenido."""
    tests = test_recordings(test_folders)

    for source in sources:
        if is_test_name(source):
            raise TestLeak(f"{source} es del conjunto de prueba (por su nombre): solo se usa para medir")

        twin = tests.get(digest(source))

        if twin:
            raise TestLeak(f"{source} es idéntico a {twin}, del conjunto de prueba: solo se usa para medir")


def cut(sources, folder, phrase=PHRASE, seconds=CLIP_S, test_folders=()) -> list:
    """Los clips escritos en folder/negativos/phrase. Primero se comprueban todos los audios."""
    sources = [Path(source) for source in sources]
    check_sources(sources, test_folders)
    target = Path(folder) / "negativos" / phrase
    size = int(seconds * RATE)
    pieces = []

    for source in sources:
        samples = read_samples(source)

        for start in range(0, len(samples), size):
            piece = samples[start:start + size]

            if len(piece) >= MIN_S * RATE:
                pieces.append(piece)

    target.mkdir(parents=True, exist_ok=True)
    taken = [int(path.stem) for path in target.glob("*.wav") if path.stem.isdigit()]
    number = max(taken, default=0)
    written = []

    for piece in pieces:
        number += 1
        clip = target / f"{number:03d}.wav"
        write_clip(clip, piece)
        written.append(clip)

    return written


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("audios", type=Path, nargs="+", help="WAV largos, mono de 16 kHz y 16 bits")
    parser.add_argument("--carpeta", type=Path, default=DEFAULT_FOLDER, help="la carpeta de grabaciones")
    parser.add_argument("--frase", default=PHRASE, help="subcarpeta de negativos")
    parser.add_argument("--segundos", type=float, default=CLIP_S, help="duración de cada clip")
    parser.add_argument("--prueba", type=Path, action="append", default=[],
                        help="carpeta con intento_*.wav o falsas_*.wav contra la que comparar (se puede repetir)")
    args = parser.parse_args()

    for audio in args.audios:
        if not audio.is_file():
            parser.error(f"no existe {audio}")

    try:
        written = cut(args.audios, args.carpeta, args.frase, args.segundos, args.prueba)
    except (TestLeak, ValueError) as error:
        parser.error(str(error))

    print(f"{len(written)} clips de ~{args.segundos:g} s en {args.carpeta / 'negativos' / args.frase} "
          f"({sum(len(read_samples(clip)) for clip in written) / RATE / 60:.1f} min).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
