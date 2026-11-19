"""cortar_negativos: audios largos a clips de ~10 s, y nunca el conjunto de prueba. Carpetas temporales."""
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent / "manual"))

import cortar_negativos as tool  # noqa: E402
from empaquetar_mi_voz import TestLeak as Leak  # noqa: E402


def long_audio(path, seconds, seed=1):
    rng = np.random.default_rng(seed)
    tool.write_clip(path, (rng.standard_normal(int(seconds * 16000)) * 3000).astype("<i2"))
    return path


def test_corta_en_clips_de_10_s_y_descarta_un_resto_corto(tmp_path):
    source = long_audio(tmp_path / "platica.wav", 25.5)

    written = tool.cut([source], tmp_path / "grab")

    assert [clip.name for clip in written] == ["001.wav", "002.wav", "003.wav"]
    assert written[0].parent == tmp_path / "grab" / "negativos" / "habla_llamada"
    assert [len(tool.read_samples(clip)) for clip in written] == [160000, 160000, 88000]
    assert source.exists()


def test_sigue_la_numeracion_y_con_dos_audios(tmp_path):
    first = long_audio(tmp_path / "a.wav", 10, 1)
    second = long_audio(tmp_path / "b.wav", 10, 2)

    tool.cut([first], tmp_path / "grab")
    written = tool.cut([second], tmp_path / "grab")

    assert [clip.name for clip in written] == ["002.wav"]


def test_un_resto_de_menos_de_2_s_no_da_clip(tmp_path):
    assert tool.cut([long_audio(tmp_path / "a.wav", 11)], tmp_path / "grab")[-1].name == "001.wav"


@pytest.mark.parametrize("name", ["falsas_03.wav", "intento_07.wav", "FALSAS_01.WAV"])
def test_se_niega_con_los_audios_de_prueba_por_el_nombre(tmp_path, name):
    source = long_audio(tmp_path / name, 12)

    with pytest.raises(Leak, match="prueba"):
        tool.cut([source], tmp_path / "grab")

    assert not (tmp_path / "grab").exists()


def test_se_niega_con_una_copia_renombrada_de_una_prueba(tmp_path):
    (tmp_path / "prueba").mkdir()
    long_audio(tmp_path / "prueba" / "falsas_02.wav", 12, 5)
    copy = tmp_path / "mi_charla.wav"
    copy.write_bytes((tmp_path / "prueba" / "falsas_02.wav").read_bytes())

    with pytest.raises(Leak, match="idéntico"):
        tool.cut([copy], tmp_path / "grab", test_folders=[tmp_path / "prueba"])


def test_si_uno_de_los_audios_es_de_prueba_no_se_escribe_ninguno(tmp_path):
    good = long_audio(tmp_path / "bien.wav", 12)
    bad = long_audio(tmp_path / "falsas_01.wav", 12, 2)

    with pytest.raises(Leak):
        tool.cut([good, bad], tmp_path / "grab")

    assert not (tmp_path / "grab").exists()


def test_formato_distinto_se_rechaza(tmp_path):
    path = tmp_path / "estereo.wav"

    with wave.open(str(path), "wb") as target:
        target.setnchannels(2)
        target.setsampwidth(2)
        target.setframerate(44100)
        target.writeframes(b"\0" * 400)

    with pytest.raises(ValueError, match="16 bits"):
        tool.cut([path], tmp_path / "grab")
