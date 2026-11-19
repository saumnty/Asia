"""empaquetar_mi_voz v0.3: el conjunto de prueba nunca entra, y los aumentos. Carpetas temporales."""
import sys
import wave
import zipfile
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent / "manual"))

import empaquetar_mi_voz as tool  # noqa: E402
from generar_wake import wav_bytes  # noqa: E402


def voice(seed, seconds=1.2):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * 16000)) / 16000
    return (0.3 * np.sin(2 * np.pi * (180 + 40 * seed) * t) + 0.02 * rng.standard_normal(len(t))).astype(np.float32)


def recordings(root, positives=3):
    (root / "positivos" / "oye_asia").mkdir(parents=True)
    (root / "negativos" / "hoy_hacia").mkdir(parents=True)

    for number in range(1, positives + 1):
        (root / "positivos" / "oye_asia" / f"{number:03d}.wav").write_bytes(wav_bytes(voice(number)))

    (root / "negativos" / "hoy_hacia" / "001.wav").write_bytes(wav_bytes(voice(50)))
    # Lo de check_wake --aciertos y --falsas, como queda en data/wake.
    (root / "intento_01.wav").write_bytes(wav_bytes(voice(90)))
    (root / "prueba_v02").mkdir()
    (root / "prueba_v02" / "intento_01.wav").write_bytes(wav_bytes(voice(91)))
    (root / "prueba_v02" / "falsas_01.wav").write_bytes(wav_bytes(voice(92, 3.0)))
    return root


def zip_names(path):
    with zipfile.ZipFile(path) as archive:
        return sorted(archive.namelist())


def test_empaqueta_solo_entrenamiento_y_vigila_la_prueba(tmp_path):
    counts = tool.repack(recordings(tmp_path / "wake"), tmp_path / "salida")

    assert counts == {"positivos": 3, "negativos": 1, "prueba_vigilada": 3}
    names = zip_names(tmp_path / "salida" / "mi_voz.zip")
    assert names == ["negativos/hoy_hacia/001.wav", "positivos/001.wav", "positivos/002.wav", "positivos/003.wav"]
    assert not [n for n in names if "intento" in n or "falsas" in n]


@pytest.mark.parametrize("name", ["intento_07.wav", "falsas_01.wav", "INTENTO_02.WAV"])
def test_para_si_un_clip_de_prueba_esta_entre_los_de_entrenamiento(tmp_path, name):
    wake = recordings(tmp_path / "wake")
    (wake / "positivos" / "oye_asia" / name).write_bytes(wav_bytes(voice(7)))
    (tmp_path / "salida").mkdir()
    (tmp_path / "salida" / "mi_voz.zip").write_bytes(b"anterior")

    with pytest.raises(tool.TestLeak, match="conjunto de prueba"):
        tool.repack(wake, tmp_path / "salida")

    assert (tmp_path / "salida" / "mi_voz.zip").read_bytes() == b"anterior"


def test_para_con_una_copia_renombrada_de_la_prueba(tmp_path):
    wake = recordings(tmp_path / "wake")
    (wake / "negativos" / "hoy_hacia" / "002.wav").write_bytes((wake / "prueba_v02" / "falsas_01.wav").read_bytes())

    with pytest.raises(tool.TestLeak, match="idéntico a .*falsas_01.wav"):
        tool.repack(wake, tmp_path / "salida")

    assert not (tmp_path / "salida" / "mi_voz.zip").exists()


def test_vigila_tambien_carpetas_de_prueba_de_fuera(tmp_path):
    wake = recordings(tmp_path / "wake")
    outside = tmp_path / "otra_prueba"
    outside.mkdir()
    (outside / "intento_05.wav").write_bytes((wake / "positivos" / "oye_asia" / "002.wav").read_bytes())

    assert tool.repack(wake, tmp_path / "salida")["prueba_vigilada"] == 3
    with pytest.raises(tool.TestLeak):
        tool.repack(wake, tmp_path / "salida", [outside])


def test_main_lo_dice_y_sale_con_error(tmp_path, monkeypatch, capsys):
    wake = recordings(tmp_path / "wake")
    (wake / "positivos" / "oye_asia" / "intento_03.wav").write_bytes(wav_bytes(voice(3)))
    monkeypatch.setattr(sys, "argv", ["empaquetar_mi_voz.py", "--grabaciones", str(wake), "--destino", str(tmp_path / "s")])

    with pytest.raises(SystemExit):
        tool.main()

    assert "conjunto de prueba" in capsys.readouterr().err


def read(path):
    with wave.open(str(path), "rb") as clip:
        return clip.getframerate(), clip.getnframes(), np.frombuffer(clip.readframes(clip.getnframes()), dtype="<i2")


def test_aumentos_original_mas_copias_distintas_y_repetibles(tmp_path):
    wake = recordings(tmp_path / "wake", positives=2)
    paths = sorted((wake / "positivos" / "oye_asia").glob("*.wav"))

    written = tool.augment_folder(paths, tmp_path / "a", copies=5)
    again = tool.augment_folder(paths, tmp_path / "b", copies=5)

    assert len(written) == 12 and written[0].name == "mio_oye_asia_001_a00.wav" and written[-1].name == "mio_oye_asia_002_a05.wav"
    assert [p.read_bytes() for p in written] == [p.read_bytes() for p in again]
    audios = [read(p) for p in written[:6]]
    assert all(rate == 16000 and 16000 <= frames <= 48000 for rate, frames, _ in audios)
    assert len({samples.tobytes() for _, _, samples in audios}) == 6


def test_no_aumenta_un_clip_de_prueba(tmp_path):
    wake = recordings(tmp_path / "wake")

    with pytest.raises(tool.TestLeak):
        tool.augment_folder([wake / "prueba_v02" / "intento_01.wav"], tmp_path / "a")

    assert not list((tmp_path / "a").glob("*.wav"))


def test_cada_aumento_hace_lo_suyo():
    rng = np.random.default_rng(0)
    clean = voice(1, 2.0)

    noisy = tool.add_noise(clean, 10, rng)
    snr = 10 * np.log10(np.mean(clean ** 2) / np.mean((noisy - clean) ** 2))
    assert 9.5 < snr < 10.5

    room = tool.reverb(clean, 0.5, rng)
    assert len(room) == len(clean) and not np.allclose(room, clean)

    params = [tool.augment(clean, np.random.default_rng(seed))[1] for seed in range(200)]
    assert all(abs(p["tono_st"]) <= tool.PITCH_ST for p in params)
    for key, share in (("snr_db", tool.NOISE_SHARE), ("rt60_s", tool.REVERB_SHARE), ("paso_bajo_hz", tool.DISTANCE_SHARE)):
        assert abs(sum(key in p for p in params) / 200 - share) < 0.12, key


def test_solo_wav_de_16_khz_mono(tmp_path):
    path = tmp_path / "x.wav"

    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(44100)
        out.writeframes(b"\0" * 400)

    with pytest.raises(ValueError, match="16 kHz"):
        tool.read_wav(path)


# --- Separar prueba de mi_voz: nombres NNN.wav repetidos en cada carpeta de frase ----------

def mi_voz_like(tmp_path, per_phrase=6, phrases=("oye", "hoy_hacia", "asia")):
    """mi_voz/negativos/<frase>/NNN.wav: el mismo NNN.wav en cada frase, con audio distinto."""
    root = tmp_path / "mi_voz"
    paths = []

    for number, phrase in enumerate(phrases, start=1):
        (root / "negativos" / phrase).mkdir(parents=True)

        for clip in range(1, per_phrase + 1):
            path = root / "negativos" / phrase / f"{clip:03d}.wav"
            path.write_bytes(wav_bytes(np.full(1600, 0.01 * number * clip)))
            paths.append(path)

    return root, paths


def test_nombres_repetidos_en_carpetas_distintas_no_son_choque(tmp_path):
    import random

    root, paths = mi_voz_like(tmp_path)
    train, test = tool.split_recordings(paths, 0.25, random.Random(2026))

    # El caso de Colab: la prueba comparaba solo Path.name y NNN.wav se repite en cada frase.
    assert {p.name for p in train} & {p.name for p in test}
    tool.check_split(train, test, root=root)                       # no lanza
    assert sorted(train + test) == sorted(paths) and test


def test_check_split_dice_que_clips_chocan(tmp_path):
    root, paths = mi_voz_like(tmp_path)

    with pytest.raises(tool.TestLeak) as error:                   # la misma ruta en los dos lados
        tool.check_split(paths[:4], paths[3:6], root=root)

    assert "negativos/oye/004.wav" in str(error.value) and "entrenamiento y en prueba" in str(error.value)

    copy = root / "negativos" / "asia" / "007.wav"                 # mismo audio con otro nombre
    copy.write_bytes(paths[0].read_bytes())

    with pytest.raises(tool.TestLeak) as error:
        tool.check_split([copy], [paths[0]], root=root)

    assert "negativos/asia/007.wav" in str(error.value) and "idéntico a negativos/oye/001.wav" in str(error.value)


def test_los_clips_identicos_van_juntos_al_mismo_lado(tmp_path):
    import random

    root, paths = mi_voz_like(tmp_path)
    twin = root / "negativos" / "asia" / "007.wav"
    twin.write_bytes(paths[0].read_bytes())

    for seed in range(20):
        train, test = tool.split_recordings(paths + [twin], 0.25, random.Random(seed))
        assert (paths[0] in train) == (twin in train)
        tool.check_split(train, test, root=root)


def test_la_separacion_es_repetible_y_no_deja_la_prueba_vacia(tmp_path):
    import random

    root, paths = mi_voz_like(tmp_path)

    assert tool.split_recordings(paths, 0.15, random.Random(1)) == tool.split_recordings(paths, 0.15, random.Random(1))
    assert len(tool.split_recordings(paths[:2], 0.01, random.Random(1))[1]) == 1
    assert tool.split_recordings([], 0.15, random.Random(1)) == ([], [])
