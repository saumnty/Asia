"""mi_voz.zip con lo grabado para entrenar "Oye Asia" (check_wake --grabar y --negativos), y sus aumentos.

    .venv\\Scripts\\python.exe test\\manual\\empaquetar_mi_voz.py [--grabaciones data\\wake] [--destino C:\\AsiaVoz\\wake_v03] [--prueba CARPETA ...]

Mete data/wake/positivos/oye_asia/*.wav en positivos/ y data/wake/negativos/<frase>/*.wav
en negativos/<frase>/. Reemplaza el mi_voz.zip de --destino; las grabaciones solo se leen.

Conjunto de prueba aparte: las grabaciones de check_wake --aciertos (intento_NN.wav) y
--falsas (falsas_NN.wav), en --grabaciones o en cualquier --prueba, NUNCA entran. Si un clip de
entrenamiento se llama así o es idéntico a una de ellas (una copia renombrada), se para con error
y no se escribe nada.

augment_folder() hace los aumentos (tono y velocidad, ruido, reverberación y distancia). No corre
aquí: el cuaderno de Colab lo llama después de separar la parte de prueba, para que ninguna
variante de un clip de prueba entre al entrenamiento.
"""
import argparse
import fnmatch
import hashlib
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))

from generar_wake import RATE, ROOT, far_away, fit, pack_recordings, shift_pitch, wav_bytes  # noqa: E402

DESTINATION = Path("C:/AsiaVoz/wake_v03")
# Lo que check_wake guarda para medir (--aciertos y --falsas): el conjunto de prueba.
TEST_PATTERNS = ("intento_*.wav", "falsas_*.wav")
COPIES = 20
SEED = 2026
PITCH_ST = 2.0
NOISE_SHARE, NOISE_SNR_DB = 0.7, (10.0, 30.0)
REVERB_SHARE, REVERB_RT60_S = 0.5, (0.15, 0.6)
DISTANCE_SHARE, DISTANCE_CUTOFF, DISTANCE_DB = 0.5, (2500.0, 6000.0), (-15.0, -3.0)


class TestLeak(ValueError):
    """Una grabación de prueba iba a entrar al entrenamiento."""


def is_test_name(path) -> bool:
    return any(fnmatch.fnmatch(Path(path).name.lower(), pattern) for pattern in TEST_PATTERNS)


def digest(path) -> str:
    sha = hashlib.sha256()

    with open(path, "rb") as source:
        for block in iter(lambda: source.read(1 << 20), b""):
            sha.update(block)

    return sha.hexdigest()


def split_recordings(paths, share, rng) -> tuple:
    """(entrenamiento, prueba): separa por contenido, no por nombre. Los clips idénticos (la misma grabación
    copiada con otro nombre) van juntos al mismo lado, así que ninguna copia de un clip de prueba entrena."""
    groups = {}

    for path in sorted(paths):
        groups.setdefault(digest(path), []).append(path)

    keys = sorted(groups)
    rng.shuffle(keys)
    cut = max(1, round(len(keys) * share)) if keys else 0
    pick = lambda chosen: [path for key in chosen for path in groups[key]]  # noqa: E731
    return pick(keys[cut:]), pick(keys[:cut])


def check_split(train, test, root=None) -> None:
    """Lanza TestLeak, con los clips que chocan, si un clip está en los dos lados: por la ruta relativa a root
    (NNN.wav se repite en cada carpeta de frase, así que el nombre solo no sirve) o por el contenido."""
    def relative(path):
        path = Path(path)
        return path.relative_to(root).as_posix() if root else path.as_posix()

    test_paths = {relative(path): path for path in test}
    test_hashes = {}

    for path in test:
        test_hashes.setdefault(digest(path), path)

    clashes = []

    for path in train:
        if relative(path) in test_paths:
            clashes.append(f"{relative(path)}: está en entrenamiento y en prueba")
        elif digest(path) in test_hashes:
            clashes.append(f"{relative(path)}: idéntico a {relative(test_hashes[digest(path)])} (prueba)")

    if clashes:
        raise TestLeak(f"{len(clashes)} clip(s) chocan entre entrenamiento y prueba:\n  " + "\n  ".join(clashes[:20]))


def test_recordings(folders) -> dict:
    """{huella: ruta} de los intento_*.wav y falsas_*.wav bajo folders (con subcarpetas)."""
    found = {}

    for folder in folders:
        folder = Path(folder)

        if folder.is_dir():
            for pattern in TEST_PATTERNS:
                for path in folder.rglob(pattern):
                    found[digest(path)] = path

    return found


def training_recordings(recordings) -> list:
    recordings = Path(recordings)
    return sorted((recordings / "positivos" / "oye_asia").glob("*.wav")) + sorted((recordings / "negativos").glob("*/*.wav"))


def check_no_test(recordings, test_folders=()) -> int:
    """Lanza TestLeak si un clip de entrenamiento es de prueba (por nombre o por contenido);
    devuelve cuántas grabaciones de prueba se vigilaron."""
    tests = test_recordings([recordings, *test_folders])

    for path in training_recordings(recordings):
        if is_test_name(path):
            raise TestLeak(f"{path} es del conjunto de prueba (por su nombre) y no puede entrar al entrenamiento")

        twin = tests.get(digest(path))

        if twin:
            raise TestLeak(f"{path} es idéntico a {twin}, del conjunto de prueba; no puede entrar al entrenamiento")

    return len(tests)


def repack(recordings, destination, test_folders=()) -> dict:
    """{"positivos": n, "negativos": n, "prueba_vigilada": n}; primero el bloqueo, luego el zip nuevo se arma
    aparte y solo entonces reemplaza al anterior."""
    guarded = check_no_test(recordings, test_folders)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    staging = destination / ".mi_voz_nuevo"
    staging.mkdir(parents=True, exist_ok=True)
    counts = pack_recordings(recordings, staging)
    (staging / "mi_voz.zip").replace(destination / "mi_voz.zip")
    staging.rmdir()
    return {**counts, "prueba_vigilada": guarded}


# --- Aumentos (se usan en Colab) -------------------------------------------------

def add_noise(audio, snr_db, rng) -> np.ndarray:
    """Ruido rosado (más grave que el blanco, como el de un cuarto) a snr_db de la voz."""
    if not len(audio):
        return audio

    white = rng.standard_normal(len(audio))
    spectrum = np.fft.rfft(white)
    spectrum /= np.sqrt(np.maximum(np.arange(len(spectrum)), 1))
    pink = np.fft.irfft(spectrum, len(audio))
    voice_power, noise_power = np.mean(audio ** 2), np.mean(pink ** 2)

    if voice_power == 0 or noise_power == 0:
        return audio

    pink *= np.sqrt(voice_power / (noise_power * 10 ** (snr_db / 10)))
    return (audio + pink).astype(np.float32)


def reverb(audio, rt60, rng, wet=0.35) -> np.ndarray:
    """Sala sintética: respuesta de ruido que cae 60 dB en rt60 segundos, mezclada con la voz."""
    if not len(audio):
        return audio

    length = int(rt60 * RATE)
    response = rng.standard_normal(length) * np.exp(-6.91 * np.arange(length) / length)
    response /= np.sqrt(np.sum(response ** 2))
    tail = np.convolve(audio, response)[:len(audio)]
    return ((1 - wet) * audio + wet * tail).astype(np.float32)


def augment(audio, rng) -> tuple:
    """(audio aumentado, parámetros): tono y velocidad siempre; ruido, sala y distancia con su probabilidad."""
    params = {"tono_st": round(float(rng.uniform(-PITCH_ST, PITCH_ST)), 2)}
    audio = shift_pitch(audio.astype(np.float32), params["tono_st"])

    if rng.random() < REVERB_SHARE:
        params["rt60_s"] = round(float(rng.uniform(*REVERB_RT60_S)), 2)
        audio = reverb(audio, params["rt60_s"], rng)

    if rng.random() < DISTANCE_SHARE:
        params["paso_bajo_hz"] = round(float(rng.uniform(*DISTANCE_CUTOFF)))
        params["ganancia_db"] = round(float(rng.uniform(*DISTANCE_DB)), 1)
        audio = far_away(audio, params["paso_bajo_hz"], params["ganancia_db"])

    if rng.random() < NOISE_SHARE:
        params["snr_db"] = round(float(rng.uniform(*NOISE_SNR_DB)), 1)
        audio = add_noise(audio, params["snr_db"], rng)

    return audio, params


def read_wav(path) -> np.ndarray:
    import wave

    with wave.open(str(path), "rb") as clip:
        if (clip.getframerate(), clip.getnchannels(), clip.getsampwidth()) != (RATE, 1, 2):
            raise ValueError(f"{path}: se esperaba WAV de 16 kHz, mono, 16 bits")

        return np.frombuffer(clip.readframes(clip.getnframes()), dtype="<i2").astype(np.float32) / 32768


def augment_folder(paths, output, copies=COPIES, seed=SEED, prefix="mio") -> list:
    """Escribe en output el original y copies variantes de cada clip de paths; devuelve las rutas escritas.
    Se niega a aumentar un clip de prueba (por su nombre)."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    written = []

    for path in sorted(Path(p) for p in paths):
        if is_test_name(path):
            raise TestLeak(f"{path} es del conjunto de prueba: no se aumenta ni entra al entrenamiento")

        audio = read_wav(path)
        tag = f"{prefix}_{path.parent.name}_{path.stem}"
        variants = [audio] + [augment(audio, rng)[0] for _ in range(copies)]

        for number, variant in enumerate(variants):
            target = output / f"{tag}_a{number:02d}.wav"
            target.write_bytes(wav_bytes(fit(variant)[0]))
            written.append(target)

    return written


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--grabaciones", type=Path, default=ROOT / "data" / "wake", help="lo grabado con check_wake")
    parser.add_argument("--destino", type=Path, default=DESTINATION, help="carpeta de mi_voz.zip")
    parser.add_argument("--prueba", type=Path, action="append", default=[],
                        help="otra carpeta con intento_*.wav o falsas_*.wav que vigilar (se puede repetir)")
    args = parser.parse_args()

    if not (args.grabaciones / "positivos" / "oye_asia").is_dir():
        parser.error(f"no hay grabaciones en {args.grabaciones / 'positivos' / 'oye_asia'}")

    try:
        counts = repack(args.grabaciones, args.destino, args.prueba)
    except TestLeak as error:
        parser.error(str(error))

    size = (args.destino / "mi_voz.zip").stat().st_size / 1e6
    print(f"mi_voz.zip: {counts['positivos']} positivos y {counts['negativos']} negativos, {size:.1f} MB, en {args.destino}")
    print(f"Conjunto de prueba vigilado y fuera: {counts['prueba_vigilada']} grabaciones (intento_*, falsas_*).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
