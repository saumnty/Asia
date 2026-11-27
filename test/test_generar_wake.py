"""generar_wake v0.3: con Piper de mentira y carpetas temporales."""
import csv
import json
import sys
import wave
import zipfile
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent / "manual"))

import generar_wake as tool  # noqa: E402


def fake_synth(voice, clip):
    """22 050 Hz como Piper; la duración crece con el texto y con length_scale."""
    seconds = 0.08 * len(clip.text) * clip.length_scale
    return np.full(int(seconds * 22050), 0.3, dtype=np.float32), 22050


def run(tmp_path, positives=40, negatives=20, **kwargs):
    loaded = []
    clips = tool.generate(tmp_path, positives, negatives, load_voice=lambda name: loaded.append(name) or name,
                          synth=fake_synth, log=lambda *a, **k: None, **kwargs)
    return clips, loaded


def wav_info(path):
    with wave.open(str(path), "rb") as clip:
        return clip.getframerate(), clip.getnchannels(), clip.getsampwidth(), clip.getnframes()


def test_positivos_y_negativos_en_carpetas(tmp_path):
    clips, loaded = run(tmp_path)

    assert len(list((tmp_path / "sintetico" / "positivos").glob("*.wav"))) == 40
    assert len(list((tmp_path / "sintetico" / "negativos").glob("*.wav"))) == 20
    rate, channels, width, frames = wav_info(tmp_path / "sintetico" / "positivos" / "p00001.wav")
    assert (rate, channels, width) == (16000, 1, 2) and 16000 <= frames <= 48000
    # Cada voz se carga una vez; sharvard da dos hablantes. Seis hablantes, con es_AR.
    assert sorted(loaded) == sorted({voice for voice, _ in tool.VOICES})
    assert {(c.voice, c.speaker) for c in clips} == set(tool.VOICES) and len(tool.VOICES) == 6
    assert any(voice.startswith("es_AR") for voice, _ in tool.VOICES)
    assert not list(tmp_path.rglob("*.tmp"))


def test_de_1_a_3_s(tmp_path):
    clips, _ = run(tmp_path, positives=300)

    assert all(tool.MIN_S <= clip.seconds <= tool.MAX_S for clip in clips)
    assert any(clip.trimmed for clip in clips) and not all(clip.trimmed for clip in clips)


def test_reparto_de_positivos_y_negativos():
    clips = tool.all_clips(30000, 15000)
    positives = [c for c in clips if c.kind == "positivos"]
    negatives = [c for c in clips if c.kind == "negativos"]
    groups = {group: sum(c.group == group for c in positives) for group in tool.POSITIVE_SHARES}

    assert len(positives) == 30000 and groups == {"sola": 15000, "detrás": 10500, "delante": 4500}
    assert {c.text for c in positives if c.group == "sola"} == set(tool.WAKE)
    assert {c.text for c in positives} == set(tool.positive_texts())
    assert all(c.text.startswith("oye Asia, ") for c in positives if c.group == "detrás")
    assert all(c.text.endswith(", oye Asia") for c in positives if c.group == "delante")
    assert len(negatives) == 15000
    hard = {family: sum(c.group == family for c in negatives) for family in tool.HARD_NEGATIVES}
    assert sum(hard.values()) == 7500 and set(hard.values()) <= {1071, 1072}
    assert sum(c.group == "parecidas" for c in negatives) == 7500
    assert len({c.name for c in clips}) == 45000 and positives[-1].name == "p30000.wav" and negatives[0].name == "n00001.wav"


def test_habla_general_aparte_y_sin_la_palabra():
    clips = tool.all_clips(300, 150, general=120)
    general = [c for c in clips if c.group == "general"]

    assert len(general) == 120 and all(c.kind == "negativos" for c in general)
    assert sum(c.kind == "negativos" and c.group != "general" for c in clips) == 150
    assert general[0].name == "n00151.wav" and general[-1].name == "n00270.wav"
    assert {c.text for c in general} <= set(tool.GENERAL_PHRASES) and len({c.text for c in general}) >= 15
    assert len(tool.GENERAL_PHRASES) >= 70 and tool.GENERAL == 3000
    lowered = [phrase.lower() for phrase in tool.GENERAL_PHRASES]
    assert not [p for p in lowered if "asia" in p or "oye" in p]
    # Los mismos positivos y parecidos con o sin habla general: se puede añadir sin rehacer lo demás.
    without = tool.all_clips(300, 150)
    assert [(c.name, c.text, c.length_scale) for c in without] == [(c.name, c.text, c.length_scale) for c in clips[:450]]


def test_negativos_que_pidio_el_usuario():
    texts = set(tool.negative_texts())
    assert {"oye así", "hoy así", "oye Alicia", "Asia"} <= texts
    assert {"oye, así", "hoy así"} <= set(tool.HARD_NEGATIVES)


def test_tono_y_distancia_en_su_proporcion():
    clips = tool.all_clips(3000, 1000)
    pitched = [c.pitch for c in clips if c.pitch]
    distant = [c for c in clips if c.cutoff]

    assert 0.55 < len(pitched) / len(clips) < 0.65 and all(abs(p) <= tool.PITCH_ST for p in pitched)
    assert min(pitched) < -1 and max(pitched) > 1
    assert 0.25 < len(distant) / len(clips) < 0.35
    assert all(2500 <= c.cutoff <= 6000 and -18 <= c.gain_db <= -6 for c in distant)
    assert all(c.gain_db == 0 for c in clips if not c.cutoff)


def test_tono_cambia_la_duracion_y_distancia_quita_agudos():
    audio = np.sin(2 * np.pi * 440 * np.arange(16000) / 16000).astype(np.float32)
    assert len(tool.shift_pitch(audio, 2)) == round(16000 / 2 ** (2 / 12))
    assert len(tool.shift_pitch(audio, -2)) > 16000
    assert tool.shift_pitch(audio, 0) is audio

    noise = np.random.default_rng(0).standard_normal(16000).astype(np.float32)
    far = tool.far_away(noise, 3000, -12)
    spectrum = np.abs(np.fft.rfft(far))
    freqs = np.fft.rfftfreq(16000, 1 / 16000)
    assert spectrum[freqs > 6000].mean() < 0.05 * spectrum[freqs < 2000].mean()
    assert np.sqrt(np.mean(far ** 2)) < 0.3 * np.sqrt(np.mean(noise ** 2))


def test_sola_lleva_silencio_despues_y_delante_conserva_el_final(tmp_path):
    clips, _ = run(tmp_path, positives=200)

    alone = [c for c in clips if c.group == "sola"]
    assert all(tool.SILENCE_AFTER_S[0] <= c.silence_after <= tool.SILENCE_AFTER_S[1] for c in alone)
    assert all(c.silence_after == 0 for c in clips if c.group != "sola")
    assert all(c.keep_end for c in clips if c.group == "delante") and not any(c.keep_end for c in clips if c.group != "delante")


def test_variaciones_en_su_rango_y_repetibles(tmp_path):
    clips, _ = run(tmp_path)
    again, _ = run(tmp_path / "otra")

    assert all(0.8 <= c.length_scale <= 1.3 and 0.4 <= c.noise_scale <= 0.9 and 0.5 <= c.noise_w <= 1.1 for c in clips)
    assert len({c.length_scale for c in clips}) > 10
    assert [(c.text, c.length_scale, c.pitch, c.cutoff) for c in clips] == [
        (c.text, c.length_scale, c.pitch, c.cutoff) for c in again]
    assert (tmp_path / "sintetico/positivos/p00007.wav").read_bytes() == (tmp_path / "otra/sintetico/positivos/p00007.wav").read_bytes()


def test_reanuda_donde_quedo_sin_rehacer(tmp_path):
    first, _ = run(tmp_path, stop_after=25)
    assert not tool.complete(tmp_path, first)
    made = {p.name: p.stat().st_mtime_ns for p in (tmp_path / "sintetico").rglob("*.wav")}
    assert len(made) == 25
    # Un renglón a medias (corte en plena escritura) y un .tmp huérfano no estorban.
    with open(tmp_path / "clips.jsonl", "a", encoding="utf-8") as journal:
        journal.write('{"archivo": "p0')
    (tmp_path / "sintetico" / "positivos" / "p00030.tmp").write_bytes(b"medio")

    synthesized = []
    clips = tool.generate(tmp_path, 40, 20, load_voice=lambda name: name, log=lambda *a, **k: None,
                          synth=lambda voice, clip: synthesized.append(clip.name) or fake_synth(voice, clip))

    assert len(synthesized) == 35 and not set(synthesized) & set(made)
    assert tool.complete(tmp_path, clips)
    assert all(p.stat().st_mtime_ns == made[p.name] for p in (tmp_path / "sintetico").rglob("*.wav") if p.name in made)
    # Los hechos antes conservan su duración en la tabla.
    whole, _ = run(tmp_path / "entero")
    assert [(c.name, c.seconds, c.trimmed) for c in clips] == [(c.name, c.seconds, c.trimmed) for c in whole]


def test_no_mezcla_planes(tmp_path):
    run(tmp_path, stop_after=5)

    with pytest.raises(ValueError, match="otro plan"):
        run(tmp_path, positives=41)


def test_textos():
    assert {"oye Asia", "oye, Asia", "¡oye Asia!", "¿oye Asia?", "oye... Asia"} <= set(tool.positive_texts())
    assert {"oye Asia, abre el bloc de notas", "bueno, oye Asia"} <= set(tool.positive_texts())
    assert len(tool.FOLLOW_UPS) >= 25 and len(tool.LEAD_INS) >= 15
    assert {"oye", "Asia", "hoy hacia", "hoy hacía frío", "oye Alicia", "o ya sí a", "oye, así", "Malasia", "fantasía",
            "Anastasia", "hacia allá"} <= set(tool.negative_texts())
    assert not set(tool.negative_texts()) & set(tool.positive_texts())


def test_url_de_las_voces():
    assert tool.voice_url("es_AR-daniela-high") == (
        "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es/es_AR/daniela/high/es_AR-daniela-high.onnx")
    assert tool.voice_url("es_ES-davefx-medium", ".onnx.json").endswith("es/es_ES/davefx/medium/es_ES-davefx-medium.onnx.json")


def test_split_count_no_pierde_clips():
    assert tool.split_count(40, [0.5, 0.35, 0.15]) == [20, 14, 6]
    assert sum(tool.split_count(7, [1 / 6] * 6)) == 7


def test_corte_con_desvanecido_y_relleno():
    long, trimmed = tool.fit(np.ones(5 * 16000, dtype=np.float32))
    short, padded = tool.fit(np.ones(8000, dtype=np.float32))

    assert trimmed and len(long) == 3 * 16000 and long[-1] == 0.0 and long[0] == 1.0
    assert not padded and len(short) == 16000 and short[-1] == 0.0
    ramp = np.linspace(0, 1, 5 * 16000, dtype=np.float32)
    end, trimmed = tool.fit(ramp, keep_end=True)
    assert trimmed and len(end) == 3 * 16000 and end[0] == 0.0 and end[-1] == ramp[-1]
    assert len(tool.to_16k(np.zeros(22050, dtype=np.float32), 22050)) == 16000


def test_mi_voz_solo_lo_grabado_para_entrenar(tmp_path):
    wake = tmp_path / "wake"
    (wake / "positivos" / "oye_asia").mkdir(parents=True)
    (wake / "negativos" / "hoy_hacia").mkdir(parents=True)
    (wake / "positivos" / "oye_asia" / "001.wav").write_bytes(tool.wav_bytes(np.zeros(16000)))
    (wake / "negativos" / "hoy_hacia" / "001.wav").write_bytes(tool.wav_bytes(np.zeros(16000)))
    (wake / "intento_01.wav").write_bytes(b"no va")
    out = tmp_path / "salida"
    out.mkdir()

    recorded = tool.pack_recordings(wake, out)

    with zipfile.ZipFile(out / "mi_voz.zip") as archive:
        assert sorted(archive.namelist()) == ["negativos/hoy_hacia/001.wav", "positivos/001.wav"]
    assert recorded == {"positivos": 1, "negativos": 1} == tool.count_recordings(out / "mi_voz.zip")


def fake_cli(monkeypatch, tmp_path, *extra):
    voices = tmp_path / "voces"
    voices.mkdir(exist_ok=True)
    for voice, _ in tool.VOICES:
        (voices / f"{voice}.onnx").write_bytes(b"")
        (voices / f"{voice}.onnx.json").write_bytes(b"")
    monkeypatch.setattr(tool, "load_piper", lambda name, folder=None, cuda=False: name)
    monkeypatch.setattr(tool, "synthesize", fake_synth)
    monkeypatch.setattr(sys, "argv", ["generar_wake.py", "--destino", str(tmp_path / "out"), "--voces", str(voices),
                                      "--positivos", "20", "--negativos", "12", "--general", "6", *extra])


def test_main_completo_con_tabla_leeme_y_zip(tmp_path, monkeypatch):
    fake_cli(monkeypatch, tmp_path, "--zip")

    assert tool.main() == 0

    out = tmp_path / "out"
    rows = list(csv.DictReader(open(out / "sintetico" / "clips.csv", encoding="utf-8")))
    assert len(rows) == 38 and rows[0]["texto"] == "oye Asia" and "tono_st" in rows[0]
    assert json.loads((out / "plan.json").read_text(encoding="utf-8"))["version"] == "v0.3"
    text = (out / "LEEME.txt").read_text(encoding="utf-8")
    assert "reparto v0.3" in text and "positivos/: 20 clips" in text and "negativos/: 18 clips" in text
    assert "es_AR-daniela-high" in text and "CC BY 3.0" in text and "no comercial" in text and "ACAV100M" in text
    assert "CC BY-SA 4.0" in text and "CC0" in text and "general" in text
    assert json.loads((out / "plan.json").read_text(encoding="utf-8"))["general"] == 6
    with zipfile.ZipFile(out / "sintetico.zip") as archive:
        names = archive.namelist()
    assert sum(n.endswith(".wav") for n in names) == 38 and "clips.csv" in names and "positivos/p00001.wav" in names


def test_main_por_bloques_con_hasta(tmp_path, monkeypatch):
    fake_cli(monkeypatch, tmp_path, "--hasta", "15")
    out = tmp_path / "out"

    assert tool.main() == 3
    assert len(list((out / "sintetico").rglob("*.wav"))) == 15 and not (out / "LEEME.txt").exists()
    assert tool.main() == 3
    assert tool.main() == 0
    assert len(list((out / "sintetico").rglob("*.wav"))) == 38 and (out / "LEEME.txt").exists()


def test_main_avisa_las_voces_que_faltan(tmp_path, monkeypatch, capsys):
    fake_cli(monkeypatch, tmp_path)
    (tmp_path / "voces" / "es_AR-daniela-high.onnx").unlink()

    with pytest.raises(SystemExit):
        tool.main()

    err = capsys.readouterr().err
    assert "faltan voces" in err and "es_AR-daniela-high" in err and "es_ES-davefx" not in err.split("Se bajan")[0]
    assert tool.voice_url("es_AR-daniela-high") in err


# --- Fichas de voz con "PhonemeType.ESPEAK" ----------------------------------------------

def write_voice_json(path, phoneme_type):
    data = {"num_symbols": 3, "num_speakers": 1, "audio": {"sample_rate": 22050}, "espeak": {"voice": "es"},
            "phoneme_id_map": {"a": [1]}}

    if phoneme_type is not None:
        data["phoneme_type"] = phoneme_type

    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.mark.parametrize("value", ["PhonemeType.ESPEAK", "phonemetype.espeak", "piper.config.PhonemeType.ESPEAK"])
def test_voice_config_corrige_el_nombre_del_enum(tmp_path, value):
    original = write_voice_json(tmp_path / "v.onnx.json", value)
    before = original.read_text(encoding="utf-8")

    fixed = tool.voice_config(original)

    assert fixed == tmp_path / "v.piper.json" and json.loads(fixed.read_text(encoding="utf-8"))["phoneme_type"] == "espeak"
    assert json.loads(fixed.read_text(encoding="utf-8"))["phoneme_id_map"] == {"a": [1]}
    assert original.read_text(encoding="utf-8") == before            # la ficha original no se toca


@pytest.mark.parametrize("value", ["espeak", "text", None])
def test_voice_config_deja_igual_las_fichas_buenas(tmp_path, value):
    original = write_voice_json(tmp_path / "v.onnx.json", value)

    assert tool.voice_config(original) == original and not (tmp_path / "v.piper.json").exists()


def test_voice_config_con_el_piper_real_si_esta(tmp_path):
    config = pytest.importorskip("piper.config")
    bad = write_voice_json(tmp_path / "v.onnx.json", "PhonemeType.ESPEAK")

    with pytest.raises(ValueError):                                  # el error de Colab, reproducido
        config.PiperConfig.from_dict(json.loads(bad.read_text(encoding="utf-8")))

    parsed = config.PiperConfig.from_dict(json.loads(tool.voice_config(bad).read_text(encoding="utf-8")))
    assert parsed.phoneme_type == config.PhonemeType.ESPEAK


def test_load_piper_le_la_ficha_corregida(tmp_path, monkeypatch):
    import types

    seen = {}

    class FakeVoice:
        @staticmethod
        def load(model, config_path=None, use_cuda=False):
            seen.update(model=model, config=config_path, cuda=use_cuda)
            return "voz"

    monkeypatch.setitem(sys.modules, "piper", types.SimpleNamespace(PiperVoice=FakeVoice))
    write_voice_json(tmp_path / "es_AR-daniela-high.onnx.json", "PhonemeType.ESPEAK")

    assert tool.load_piper("es_AR-daniela-high", tmp_path, cuda=True) == "voz"
    assert seen["model"] == tmp_path / "es_AR-daniela-high.onnx" and seen["cuda"] is True
    assert seen["config"] == tmp_path / "es_AR-daniela-high.piper.json"


# --- Negativos casi homófonos de la palabra de activación ---------------------------------

@pytest.mark.parametrize("text", ["hoy hacia", "hoy hacía frío", "oye, así", "o ya sí a", "Hoy hacia el centro, ¿vienes?",
                                  "¿oye Asia?", "OYE ASIA", "oye así no se hace",
                                  "hoy así", "hoy así no", "hoy así está bien"])
def test_los_casi_homofonos_se_detectan(text):
    assert tool.is_wake_homophone(text)


@pytest.mark.parametrize("text", ["oye", "Asia", "oye Alicia", "oye Lucía", "oye tía", "oye, amiga", "Malasia", "fantasía",
                                  "Anastasia", "hacia allá", "hoy hay sol", "oiga", "así sí", "hay sí", "oye, ¿y ya?"])
def test_lo_distinto_no_se_descarta(text):
    assert not tool.is_wake_homophone(text)


def test_clave_fonetica_sin_acentos_ni_h_muda():
    assert tool.phonetic_key("hoy hacia") == "oyasia"
    assert tool.phonetic_key("¡Oye, ASÍA!") == "oyeasia"
    assert tool.phonetic_key("hacía") == tool.phonetic_key("asia") == "asia"
    assert tool.phonetic_key("chico") == "chiko" and tool.phonetic_key("llama") == "yama"


def test_sin_homofonos_ningun_negativo_suena_como_la_palabra():
    clips = tool.all_clips(500, 3000, general=300, sin_homofonos=True)
    negatives = [c for c in clips if c.kind == "negativos"]

    assert not [c.text for c in negatives if tool.is_wake_homophone(c.text)]
    # De los difíciles quedan "oye Alicia" y "Asia", a partes iguales; el total no cambia.
    assert {family: sum(c.group == family for c in negatives) for family in tool.hard_negatives()} == {
        "oye Alicia": 750, "Asia": 750}
    assert len(negatives) == 3300 and sum(c.group == "parecidas" for c in negatives) == 1500
    assert not {"hoy hacia", "oye así", "hoy así", "o ya sí a"} & set(tool.negative_texts(sin_homofonos=True))
    assert not [c.text for c in clips if c.kind == "positivos"
                and not tool.is_wake_homophone(c.text.split(", ")[-1] if c.group == "delante" else c.text)]


def test_por_defecto_el_plan_sigue_siendo_el_de_v03():
    clips = tool.all_clips(200, 150)

    assert {"hoy hacia", "oye, así", "hoy así"} <= {c.group for c in clips}
    assert tool.SILENCE_AFTER_S == (0.3, 1.0)
    assert all(0.3 <= c.silence_after <= 1.0 for c in clips if c.group == "sola")
    assert set(tool.plan_signature(200, 150)) == {"version", "positivos", "negativos", "general", "semilla", "voces"}


def test_positivos_ajustados_solo_cambia_el_silencio():
    plain, tight = tool.all_clips(200, 50), tool.all_clips(200, 50, ajustados=True)

    assert all(0.0 <= c.silence_after <= 0.1 for c in tight if c.group == "sola")
    assert [(c.name, c.text, c.length_scale, c.pitch, c.cutoff) for c in plain] == [
        (c.name, c.text, c.length_scale, c.pitch, c.cutoff) for c in tight]


@pytest.mark.parametrize("option", ["sin_homofonos", "ajustados"])
def test_las_opciones_no_se_mezclan_con_una_carpeta_de_v03(tmp_path, option):
    run(tmp_path, stop_after=5)

    with pytest.raises(ValueError, match="otro plan"):
        run(tmp_path, **{option: True})


def test_main_acepta_las_opciones_de_2_0(tmp_path, monkeypatch):
    fake_cli(monkeypatch, tmp_path, "--sin-homofonos", "--positivos-ajustados")

    assert tool.main() == 0

    out = tmp_path / "out"
    saved = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    assert saved["sin_homofonos"] is True and saved["positivos_ajustados"] is True
    rows = list(csv.DictReader(open(out / "sintetico" / "clips.csv", encoding="utf-8")))
    assert not {"hoy hacia", "oye, así", "hoy así"} & {row["grupo"] for row in rows}
    assert "0–0.1 s de silencio" in (out / "LEEME.txt").read_text(encoding="utf-8")


# --- Positivos: sin silencio largo al final y sin clips cortados -----------------------------

def voiced(seconds, level=0.3):
    return np.full(int(seconds * tool.RATE), level, dtype=np.float32)


def test_trim_tail_deja_como_mucho_0_1_s():
    audio = np.concatenate([voiced(0.8), np.zeros(int(0.9 * tool.RATE), dtype=np.float32)])

    assert len(tool.trim_tail(audio)) == int(0.8 * tool.RATE) + int(0.1 * tool.RATE)
    assert len(tool.trim_tail(voiced(0.5))) == int(0.5 * tool.RATE)           # sin silencio: igual
    assert len(tool.trim_tail(np.zeros(100, dtype=np.float32))) == 100         # todo silencio: no inventa


def test_los_positivos_cortos_se_rellenan_por_delante_y_los_negativos_por_detras():
    short = voiced(0.4)

    positive, _ = tool.fit(short, pad_front=True)
    negative, _ = tool.fit(short)

    assert len(positive) == len(negative) == tool.RATE
    assert positive[-1] == 0.3 and positive[0] == 0.0           # la voz queda al final
    assert negative[0] == 0.3 and negative[-1] == 0.0


def test_los_positivos_no_terminan_en_mas_de_0_1_s_de_silencio(tmp_path):
    def synth(voice, clip):
        # Piper deja casi un segundo de silencio al final.
        return np.concatenate([voiced(0.7), np.zeros(22050, dtype=np.float32)]), 22050

    clips = tool.generate(tmp_path, 40, 10, load_voice=lambda name: name, synth=synth, log=lambda *a, **k: None,
                          ajustados=True)

    for clip in (c for c in clips if c.kind == "positivos"):
        raw = (tmp_path / "sintetico" / "positivos" / clip.name).read_bytes()
        audio = np.frombuffer(raw[44:], dtype="<i2").astype(np.float32) / 32767
        loud = np.flatnonzero(np.abs(audio) > 0.1 * np.abs(audio).max())   # relativo: la distancia atenúa
        assert (len(audio) - 1 - loud[-1]) / tool.RATE <= 0.1 + 0.02, clip.name


def test_un_positivo_largo_se_vuelve_a_sintetizar_mas_rapido_y_no_se_corta(tmp_path):
    calls = []

    def synth(voice, clip):
        calls.append(clip.length_scale)
        return voiced(3.4 * clip.length_scale), tool.RATE          # a 1,0 mide 3,4 s: no cabe

    clips = tool.generate(tmp_path, 8, 0, load_voice=lambda name: name, synth=synth, log=lambda *a, **k: None,
                          ajustados=True)

    assert all(not c.dropped and not c.trimmed and c.seconds <= tool.MAX_S for c in clips)
    assert len(calls) > len(clips)                                   # hubo reintentos


def test_un_positivo_que_no_cabe_ni_acelerando_no_se_guarda(tmp_path):
    messages, calls = [], []

    def synth(voice, clip):
        calls.append(clip.name)
        return voiced(30.0), tool.RATE

    def attempt():
        return tool.generate(tmp_path, 4, 0, load_voice=lambda name: name, synth=synth, ajustados=True,
                             log=lambda *a, **k: messages.append(a[0]))

    clips = attempt()

    assert all(c.dropped for c in clips) and len(messages) == 4 and len(calls) == 4 * tool.RETRIES
    assert not list((tmp_path / "sintetico").rglob("*.wav"))
    # Cuentan como resueltos: no quedan "faltando" para siempre ni se reintentan al relanzar.
    assert tool.complete(tmp_path, clips)
    again = attempt()
    assert len(calls) == 4 * tool.RETRIES and all(c.dropped for c in again)
    tool.write_table(tmp_path, again)
    assert not list(csv.DictReader(open(tmp_path / "sintetico" / "clips.csv", encoding="utf-8")))
    assert "positivos/: 0 clips" in tool.readme(again, ajustados=True)


def test_los_negativos_largos_se_siguen_cortando_con_desvanecido(tmp_path):
    clips = tool.generate(tmp_path, 0, 6, load_voice=lambda name: name, synth=lambda voice, clip: (voiced(5.0), tool.RATE),
                          log=lambda *a, **k: None)

    assert all(c.trimmed and c.seconds == tool.MAX_S for c in clips)
