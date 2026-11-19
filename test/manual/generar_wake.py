"""Clips para entrenar "Oye Asia" (J3). v0.3: pensado para correr en Colab, reanudable.

    python generar_wake.py --destino /content/drive/MyDrive/asia_wake_v03 --voces /content/voces [--cuda]
    .venv\\Scripts\\python.exe test\\manual\\generar_wake.py --destino C:\\AsiaVoz\\wake_v03

1. Positivos con Piper (VOICES: es_MX, es_ES y es_AR), repartidos para que el modelo no
   aprenda "voz que sigue tras Asia" (el v0.1 daba 0,01 a "oye Asia" sola):
   - 50 % "oye Asia" sola y sus variantes, con silencio después;
   - 35 % "oye Asia, <frase corta>";
   - 15 % con algo antes ("bueno, oye Asia"), para que no dependa de empezar en silencio.
   Variando length_scale (velocidad, 0,8–1,3), noise_scale y noise_w; después, sobre el audio,
   tono (±PITCH_ST semitonos en PITCH_SHARE de los clips) y distancia simulada (paso bajo y
   atenuación en DISTANCE_SHARE). El ruido de fondo y la reverberación los pone el cuaderno
   (openWakeWord --augment_clips, con AudioSet y las RIR del MIT). WAV de 16 kHz mono, de 1 a
   3 s: lo que pasa de 3 s se corta con un desvanecido (por delante si la palabra va al final).
2. Negativos con las mismas voces y variaciones: la mitad, las frases que engañaban
   ("hoy hacia", "oye Alicia", "oye así", "hoy así", "Asia" suelto...); la otra mitad, el resto de
   las parecidas. Aparte, GENERAL clips de habla cotidiana (~2 h) para bajar las falsas por hora;
   el habla y el ruido de horas los ponen ACAV100M y AudioSet en el cuaderno.
3. En --destino: sintetico/positivos/, sintetico/negativos/, plan.json (lo que se pidió),
   clips.jsonl (un renglón por clip terminado) y, al final, sintetico/clips.csv y LEEME.txt.
   Cada WAV se escribe a un temporal y se renombra: si se corta (Colab, Ctrl+C), relanzarlo
   con los mismos argumentos sigue donde quedó. Con --zip, además sintetico.zip.

Solo voz sintética; las grabaciones del usuario se empaquetan aparte (empaquetar_mi_voz.py).
"""
import argparse
import csv
import io
import json
import os
import sys
import time
import wave
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

VERSION = "v0.3"
RATE = 16000
MIN_S, MAX_S = 1.0, 3.0
FADE_S = 0.05
POSITIVES = 30000
NEGATIVES = 15000
SEED = 2026
# Silencio tras "oye Asia" sola: que el modelo la vea terminar.
SILENCE_AFTER_S = (0.3, 1.0)
# Tono: remuestreo (cambia tono y, un poco, la duración, como otra garganta).
PITCH_SHARE, PITCH_ST = 0.6, 2.0
# Distancia: paso bajo de DISTANCE_CUTOFF Hz y atenuación de DISTANCE_DB dB.
DISTANCE_SHARE, DISTANCE_CUTOFF, DISTANCE_DB = 0.3, (2500.0, 6000.0), (-18.0, -6.0)

# (voz, hablante): sharvard trae dos (M y F).
VOICES = [("es_MX-claude-high", None), ("es_MX-ald-medium", None), ("es_ES-sharvard-medium", 0),
          ("es_ES-sharvard-medium", 1), ("es_AR-daniela-high", None), ("es_ES-davefx-medium", None)]
LICENSES = {
    "es_MX-claude-high": "datos Apache-2.0",
    "es_MX-ald-medium": "Unlicense",
    "es_ES-sharvard-medium": "CC BY 3.0 (exige atribución: voz sharvard de Piper, rhasspy/piper-voices)",
    # Según su MODEL_CARD en rhasspy/piper-voices v1.0.0 (revisado el 2026-11-12).
    "es_AR-daniela-high": "CC BY-SA 4.0 (exige atribución y compartir igual; datos OpenSLR 61, voz daniela de Piper)",
    "es_ES-davefx-medium": "CC0 (dominio público; datos NabuCasa voice-datasets)",
}
VOICES_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0"

WAKE = ["oye Asia", "oye, Asia", "¡oye Asia!", "¿oye Asia?", "oye... Asia", "oye Asia.", "¡oye, Asia!", "oye Asia..."]
FOLLOW_UPS = ["abre el bloc de notas", "qué hora es", "cómo estás", "pon música", "qué tiempo hace",
              "abre Chrome", "¿me ayudas?", "explica este archivo", "busca en Wikipedia", "recuérdame algo",
              "¿qué es un grafo?", "apaga la voz", "cuéntame un chiste", "resume esto", "¿estás ahí?",
              "una pregunta", "lee esto", "para", "sube el volumen", "¿qué día es hoy?", "abre la carpeta",
              "escucha", "ayúdame con esto", "¿qué opinas?", "busca un archivo", "otra vez"]
LEAD_INS = ["bueno", "a ver", "mira", "perdón", "hola", "entonces", "una cosa", "ya está", "oye, espera",
            "oye", "ahora", "listo", "y", "eh", "vale", "disculpa", "por favor", "ya"]
# Los que engañaban al v0.1, con más peso, algunos con una frase detrás.
HARD_NEGATIVES = {
    "hoy hacia": ["hoy hacia", "hoy hacia el centro, ¿vienes?"],
    "hoy hacía frío": ["hoy hacía frío", "hoy hacía frío en la mañana"],
    "oye Alicia": ["oye Alicia", "oye Alicia, qué hora es"],
    "o ya sí a": ["o ya sí a", "o ya sí a la escuela"],
    "Asia": ["Asia", "Asia es muy grande", "¿Asia?", "en Asia"],
    "oye, así": ["oye, así", "oye así", "oye, así no se hace", "oye así no"],
    "hoy así": ["hoy así", "hoy así no", "hoy así está bien"],
}
NEGATIVE_PHRASES = ["oye", "Asia Menor", "hey", "Malasia", "fantasía", "Anastasia", "oye tía", "hacia allá", "oye Lucía",
                    "eutanasia", "gimnasia", "oye, amiga", "hoy hay sol", "ya casi", "oiga", "así sí", "Asia y Europa",
                    "oye, ¿y ya?", "hacía calor", "hay sí", "o sea, sí", "oye Anastasia", "oye, ¿así?", "oye, hacía",
                    "oye Asunción", "oye Aída", "o yo sí", "asiático", "oye, Alicia", "hoy hacía sol", "oye, ¿ya?",
                    "a ver así", "ya sí", "oye, Andrea", "oye, Lidia", "Indonesia", "oye, mira"]
# Habla general (sin "oye" ni "Asia"), para bajar las falsas por hora: unas 2 h con GENERAL clips.
GENERAL = 3000
GENERAL_PHRASES = [
    "hoy voy a llegar un poco tarde", "¿dónde dejaste las llaves?", "pásame la sal, por favor", "mañana hay que madrugar",
    "no encuentro el cargador", "la reunión se movió al jueves", "¿ya comiste?", "qué calor hace hoy",
    "voy a la tienda, ¿quieres algo?", "el tráfico estaba terrible", "apaga la luz de la cocina", "tengo que lavar la ropa",
    "ese programa me encanta", "¿a qué hora sale el camión?", "se me olvidó el paraguas", "la comida ya está lista",
    "hay que pagar la luz", "no sé qué ver en la tele", "llámame cuando llegues", "el perro quiere salir",
    "¿me prestas tu lápiz?", "estoy muy cansado", "vamos al parque el domingo", "la película estuvo buenísima",
    "cierra la ventana, que hace frío", "mi hermana viene a cenar", "¿cuánto cuesta esto?", "ya terminé la tarea",
    "pon el agua a hervir", "el café está muy caliente", "no hay internet otra vez", "¿viste el partido?",
    "tengo cita con el doctor", "los niños están dormidos", "la próxima semana me voy de viaje", "hace mucho que no llueve",
    "compra pan de regreso", "el vecino está haciendo ruido", "¿quién se acabó la leche?", "me duele un poco la cabeza",
    "vamos a pedir pizza", "esta canción es nueva", "ya casi es fin de mes", "el examen fue difícil",
    "¿te acuerdas de aquel día?", "mi computadora está muy lenta", "hay que regar las plantas", "salgo en cinco minutos",
    "la tienda cierra a las nueve", "qué bonito día", "no me gusta el frío", "el tren viene retrasado",
    "¿dónde queda la farmacia?", "estoy viendo una serie", "el gato se subió a la mesa", "baja el volumen, por favor",
    "el lunes empiezo la dieta", "¿cómo te fue en el trabajo?", "la sopa está deliciosa", "se acabó el papel",
    "mira esa foto", "ahorita vengo", "dime la verdad", "hoy no tengo ganas de cocinar",
    "¿ya pagaste la renta?", "el cumpleaños es el sábado", "tengo mucho trabajo pendiente", "la casa está muy limpia",
    "vamos tarde otra vez", "pon la mesa, ya vamos a comer", "qué rico huele", "el autobús ya pasó",
    "luego te cuento", "no te preocupes", "ya lo arreglé", "eso no tiene sentido",
]
POSITIVE_SHARES = {"sola": 0.50, "detrás": 0.35, "delante": 0.15}
HARD_SHARE = 0.5


@dataclass
class Clip:
    name: str
    kind: str
    voice: str
    speaker: object
    text: str
    length_scale: float
    noise_scale: float
    noise_w: float
    group: str = ""
    silence_after: float = 0.0
    keep_end: bool = False
    pitch: float = 0.0
    cutoff: float = 0.0
    gain_db: float = 0.0
    seconds: float = 0.0
    trimmed: bool = False


def positive_groups() -> dict:
    return {
        "sola": WAKE,
        "detrás": [f"oye Asia, {follow}" for follow in FOLLOW_UPS],
        "delante": [f"{lead}, oye Asia" for lead in LEAD_INS],
    }


def positive_texts() -> list:
    return [text for texts in positive_groups().values() for text in texts]


def negative_texts() -> list:
    return [text for texts in HARD_NEGATIVES.values() for text in texts] + NEGATIVE_PHRASES + GENERAL_PHRASES


def split_count(total, shares) -> list:
    """total repartido según shares (que suman 1), redondeando sin perder clips."""
    counts = [int(total * share) for share in shares]

    for index in range(total - sum(counts)):
        counts[index % len(counts)] += 1

    return counts


def positive_plan(count) -> list:
    """[(grupo, textos, cuántos)] de los positivos."""
    groups = positive_groups()
    counts = split_count(count, list(POSITIVE_SHARES.values()))
    return [(name, groups[name], n) for name, n in zip(POSITIVE_SHARES, counts)]


def negative_plan(count, general=0) -> list:
    """[(grupo, textos, cuántos)]: de count, HARD_SHARE para los difíciles, a partes iguales, y el resto para
    las demás parecidas; aparte, general clips de habla general."""
    hard, rest = split_count(count, [HARD_SHARE, 1 - HARD_SHARE])
    per_family = split_count(hard, [1 / len(HARD_NEGATIVES)] * len(HARD_NEGATIVES))
    plan = [(family, texts, n) for (family, texts), n in zip(HARD_NEGATIVES.items(), per_family)]
    return plan + [("parecidas", NEGATIVE_PHRASES, rest)] + ([("general", GENERAL_PHRASES, general)] if general else [])


def plan(groups, kind, rng, start=0) -> list:
    """Los clips de groups, [(grupo, textos, cuántos)], repartidos por igual entre voces y textos,
    con parámetros al azar (semilla fija)."""
    clips, number = [], start

    for group, texts, count in groups:
        for index in range(count):
            voice, speaker = VOICES[index % len(VOICES)]
            clip = Clip(
                name=f"{kind[0]}{number + 1:05d}.wav", kind=kind, voice=voice, speaker=speaker,
                text=texts[(index // len(VOICES)) % len(texts)], group=group,
                length_scale=round(float(rng.uniform(0.8, 1.3)), 3), noise_scale=round(float(rng.uniform(0.4, 0.9)), 3),
                noise_w=round(float(rng.uniform(0.5, 1.1)), 3),
            )
            # Se sortean siempre, se usen o no: así cada clip sale igual aunque cambien las proporciones.
            pitch, use_pitch = round(float(rng.uniform(-PITCH_ST, PITCH_ST)), 2), rng.random() < PITCH_SHARE
            cutoff, gain = round(float(rng.uniform(*DISTANCE_CUTOFF))), round(float(rng.uniform(*DISTANCE_DB)), 1)
            use_distance = rng.random() < DISTANCE_SHARE
            silence = round(float(rng.uniform(*SILENCE_AFTER_S)), 2)

            clip.pitch = pitch if use_pitch else 0.0
            clip.cutoff, clip.gain_db = (cutoff, gain) if use_distance else (0.0, 0.0)
            clip.silence_after = silence if kind == "positivos" and group == "sola" else 0.0
            clip.keep_end = kind == "positivos" and group == "delante"
            clips.append(clip)
            number += 1

    return clips


def voice_url(name, extension=".onnx") -> str:
    """De dónde bajar una voz de Piper: es_AR-daniela-high -> es/es_AR/daniela/high/es_AR-daniela-high.onnx."""
    locale, speaker, quality = name.split("-")
    return f"{VOICES_URL}/{locale.split('_')[0]}/{locale}/{speaker}/{quality}/{name}{extension}"


def voice_config(config_path) -> Path:
    """La ficha .onnx.json lista para Piper. Algunas fichas guardan "phoneme_type" como "PhonemeType.ESPEAK"
    (el nombre del enum, no su valor "espeak") y Piper falla con «'PhonemeType.ESPEAK' is not a valid
    PhonemeType». Si hace falta, se escribe una copia corregida (.piper.json) y se devuelve su ruta; la original
    no se toca. Vale igual para las versiones de Piper que ya aceptan el valor."""
    config_path = Path(config_path)
    data = json.loads(config_path.read_text(encoding="utf-8"))
    value = data.get("phoneme_type")

    if not isinstance(value, str) or "." not in value:
        return config_path

    data["phoneme_type"] = value.rsplit(".", 1)[1].lower()
    fixed = config_path.with_name(config_path.name.removesuffix(".onnx.json") + ".piper.json")
    fixed.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return fixed


def load_piper(name, voices_dir=None, cuda=False):
    from piper import PiperVoice

    folder = Path(voices_dir) if voices_dir else ROOT / "data" / "voices"
    return PiperVoice.load(folder / f"{name}.onnx", config_path=voice_config(folder / f"{name}.onnx.json"), use_cuda=cuda)


def synthesize(voice, clip) -> tuple:
    """(audio float32, frecuencia) de clip con su voz y sus parámetros."""
    from piper import SynthesisConfig

    config = SynthesisConfig(speaker_id=clip.speaker, length_scale=clip.length_scale, noise_scale=clip.noise_scale,
                             noise_w_scale=clip.noise_w)
    chunks = list(voice.synthesize(clip.text, syn_config=config))

    if not chunks:
        return np.zeros(0, dtype=np.float32), RATE

    return np.concatenate([c.audio_float_array for c in chunks]).astype(np.float32), chunks[0].sample_rate


def to_16k(audio, rate) -> np.ndarray:
    if rate == RATE:
        return audio.astype(np.float32)

    from math import gcd

    from scipy.signal import resample_poly

    common = gcd(RATE, rate)
    return resample_poly(audio, RATE // common, rate // common).astype(np.float32)


def shift_pitch(audio, semitones) -> np.ndarray:
    """Sube o baja el tono remuestreando: +2 semitonos sale un 11 % más corto."""
    if not semitones or not len(audio):
        return audio

    from scipy.signal import resample

    length = max(1, round(len(audio) / 2 ** (semitones / 12)))
    return resample(audio, length).astype(np.float32)


def far_away(audio, cutoff, gain_db) -> np.ndarray:
    """Distancia simulada: se pierden los agudos (paso bajo) y baja el volumen."""
    if not cutoff or not len(audio):
        return audio

    from scipy.signal import butter, sosfilt

    sos = butter(4, cutoff, btype="low", fs=RATE, output="sos")
    return (sosfilt(sos, audio) * 10 ** (gain_db / 20)).astype(np.float32)


def fit(audio, keep_end=False) -> tuple:
    """(audio de MIN_S a MAX_S, si se cortó). Se corta con un desvanecido: por el final, o por
    el principio si keep_end (la palabra va al final). Lo corto se rellena con silencio."""
    longest, shortest = int(MAX_S * RATE), int(MIN_S * RATE)
    fade = int(FADE_S * RATE)

    if len(audio) > longest:
        if keep_end:
            audio = audio[-longest:].copy()
            audio[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
        else:
            audio = audio[:longest].copy()
            audio[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)

        return audio, True

    if len(audio) < shortest:
        return np.concatenate([audio, np.zeros(shortest - len(audio), dtype=np.float32)]), False

    return audio, False


def render(voice, clip, synth=synthesize) -> np.ndarray:
    """El audio final de clip: Piper, 16 kHz, tono, silencio después, distancia y 1–3 s."""
    audio = shift_pitch(to_16k(*synth(voice, clip)), clip.pitch)

    if clip.silence_after:
        audio = np.concatenate([audio, np.zeros(int(clip.silence_after * RATE), dtype=np.float32)])

    audio, clip.trimmed = fit(far_away(audio, clip.cutoff, clip.gain_db), clip.keep_end)
    clip.seconds = round(len(audio) / RATE, 3)
    return audio


def wav_bytes(audio, rate=RATE) -> bytes:
    buffer = io.BytesIO()

    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes((np.clip(audio, -1.0, 1.0) * 32767).astype("<i2").tobytes())

    return buffer.getvalue()


def all_clips(positives, negatives, general=0) -> list:
    rng = np.random.default_rng(SEED)
    return plan(positive_plan(positives), "positivos", rng) + plan(negative_plan(negatives, general), "negativos", rng)


def plan_signature(positives, negatives, general=0) -> dict:
    return {"version": VERSION, "positivos": positives, "negativos": negatives, "general": general, "semilla": SEED,
            "voces": [f"{voice}:{'' if speaker is None else speaker}" for voice, speaker in VOICES]}


def finished(destination) -> dict:
    """{nombre: (segundos, cortado)} de los clips ya escritos (clips.jsonl); ignora un renglón a medias."""
    done = {}
    log = destination / "clips.jsonl"

    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue

            if (destination / "sintetico" / row["tipo"] / row["archivo"]).exists():
                done[row["archivo"]] = (row["segundos"], row["cortado"])

    return done


def generate(destination, positives=POSITIVES, negatives=NEGATIVES, load_voice=None, synth=None,
             log=print, stop_after=None, general=0) -> list:
    """Escribe los clips en destination/sintetico/, saltando los que ya están; devuelve todos con su duración.
    Si el plan guardado (plan.json) no coincide, se niega a mezclar. stop_after: para tras N clips nuevos (pruebas)."""
    destination = Path(destination)
    load_voice, synth = load_voice or load_piper, synth or synthesize
    signature = plan_signature(positives, negatives, general)
    saved = destination / "plan.json"
    destination.mkdir(parents=True, exist_ok=True)

    if saved.exists() and json.loads(saved.read_text(encoding="utf-8")) != signature:
        raise ValueError(f"{destination} tiene clips de otro plan (plan.json); usa otra carpeta")

    saved.write_text(json.dumps(signature, ensure_ascii=False, indent=1), encoding="utf-8")
    clips = all_clips(positives, negatives, general)
    done = finished(destination)
    pending = [clip for clip in clips if clip.name not in done]

    for clip in clips:
        if clip.name in done:
            clip.seconds, clip.trimmed = done[clip.name]

    if done:
        log(f"Reanudando: {len(done)} clips hechos, faltan {len(pending)}.", flush=True)

    for kind in ("positivos", "negativos"):
        (destination / "sintetico" / kind).mkdir(parents=True, exist_ok=True)

    voices, started = {}, time.perf_counter()

    with open(destination / "clips.jsonl", "a", encoding="utf-8") as journal:
        for number, clip in enumerate(pending, 1):
            if stop_after is not None and number > stop_after:
                break

            if clip.voice not in voices:
                voices[clip.voice] = load_voice(clip.voice)

            audio = render(voices[clip.voice], clip, synth)
            target = destination / "sintetico" / clip.kind / clip.name
            temporary = target.with_suffix(".tmp")
            temporary.write_bytes(wav_bytes(audio))
            os.replace(temporary, target)
            journal.write(json.dumps({"archivo": clip.name, "tipo": clip.kind, "segundos": clip.seconds,
                                      "cortado": clip.trimmed}) + "\n")
            journal.flush()

            if number % 500 == 0:
                rate = number / (time.perf_counter() - started)
                log(f"{len(done) + number}/{len(clips)} clips, {rate:.1f}/s, faltan "
                    f"{(len(pending) - number) / rate / 60:.0f} min", flush=True)

    return clips


def complete(destination, clips) -> bool:
    return all((Path(destination) / "sintetico" / c.kind / c.name).exists() for c in clips)


def write_table(destination, clips):
    with open(Path(destination) / "sintetico" / "clips.csv", "w", encoding="utf-8", newline="") as table:
        writer = csv.writer(table)
        writer.writerow(["archivo", "tipo", "grupo", "voz", "hablante", "texto", "length_scale", "noise_scale", "noise_w",
                         "tono_st", "paso_bajo_hz", "ganancia_db", "silencio_despues", "segundos", "cortado"])
        writer.writerows([f"{c.kind}/{c.name}", c.kind, c.group, c.voice, "" if c.speaker is None else c.speaker, c.text,
                          c.length_scale, c.noise_scale, c.noise_w, c.pitch, c.cutoff, c.gain_db, c.silence_after,
                          c.seconds, c.trimmed] for c in clips)


def make_zip(destination):
    """sintetico.zip con la carpeta sintetico/ (sin comprimir los WAV, que apenas ganan)."""
    destination = Path(destination)

    with zipfile.ZipFile(destination / "sintetico.zip", "w", zipfile.ZIP_STORED) as archive:
        for path in sorted((destination / "sintetico").rglob("*")):
            if path.is_file() and path.suffix in (".wav", ".csv"):
                archive.write(path, path.relative_to(destination / "sintetico").as_posix())


def pack_recordings(wake_dir, destination) -> dict:
    """mi_voz.zip con data/wake/positivos/oye_asia y data/wake/negativos/<frase>; {carpeta: clips}."""
    wake_dir = Path(wake_dir)
    counts = {"positivos": 0, "negativos": 0}

    with zipfile.ZipFile(destination / "mi_voz.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted((wake_dir / "positivos" / "oye_asia").glob("*.wav")):
            archive.write(path, f"positivos/{path.name}")
            counts["positivos"] += 1

        for path in sorted((wake_dir / "negativos").glob("*/*.wav")):
            archive.write(path, f"negativos/{path.parent.name}/{path.name}")
            counts["negativos"] += 1

    return counts


def count_recordings(archive_path) -> dict:
    """Los clips de un mi_voz.zip ya armado."""
    with zipfile.ZipFile(archive_path) as archive:
        names = [name for name in archive.namelist() if name.endswith(".wav")]

    return {kind: sum(name.startswith(f"{kind}/") for name in names) for kind in ("positivos", "negativos")}


def readme(clips) -> str:
    def groups(kind):
        totals = {}

        for clip in clips:
            if clip.kind == kind:
                count, seconds = totals.get(clip.group, (0, 0.0))
                totals[clip.group] = (count + 1, seconds + clip.seconds)

        return "\n".join(f"  - {group}: {count} clips ({seconds / 60:.1f} min)" for group, (count, seconds) in totals.items())

    count = {kind: sum(c.kind == kind for c in clips) for kind in ("positivos", "negativos")}
    trimmed = sum(c.trimmed for c in clips)
    pitched = sum(bool(c.pitch) for c in clips)
    distant = sum(bool(c.cutoff) for c in clips)
    speakers = "\n".join(f"- {voice}{'' if speaker is None else f' (hablante {speaker})'}" for voice, speaker in VOICES)
    licenses = "\n".join(f"- {name}: {license}" for name, license in LICENSES.items())
    return f"""Clips para entrenar "Oye Asia" (openWakeWord), reparto {VERSION}

sintetico/ (Piper, voz sintética):
- positivos/: {count['positivos']} clips. Grupos:
{groups('positivos')}
  ("sola": {", ".join(WAKE)}, con {SILENCE_AFTER_S[0]:g}–{SILENCE_AFTER_S[1]:g} s de silencio después;
  "detrás": "oye Asia, <frase corta>"; "delante": "<frase corta>, oye Asia").
- negativos/: {count['negativos']} clips. Grupos (los que engañaban, las demás parecidas y, en
  "general", habla cotidiana sin "oye" ni "Asia"):
{groups('negativos')}
- WAV de 16 kHz, mono, 16 bits, de {MIN_S:g} a {MAX_S:g} s ({trimmed} cortados a {MAX_S:g} s con un desvanecido).
- Velocidad (length_scale) de 0,8 a 1,3, noise_scale de 0,4 a 0,9 y noise_w de 0,5 a 1,1, al azar (semilla {SEED}).
- Tono: {pitched} clips con ±{PITCH_ST:g} semitonos. Distancia simulada: {distant} clips con paso bajo de
  {DISTANCE_CUTOFF[0]:g}–{DISTANCE_CUTOFF[1]:g} Hz y {DISTANCE_DB[0]:g} a {DISTANCE_DB[1]:g} dB.
- Ruido de fondo y reverberación: en el cuaderno (openWakeWord --augment_clips).
- clips.csv: el grupo, la voz, el texto y los parámetros de cada clip.

Hablantes:
{speakers}

Voces de Piper y sus licencias:
{licenses}

El modelo que se entrene con las características de ACAV100M (CC BY-NC-SA 4.0)
hereda el uso no comercial: personal, no distribuible.
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--destino", type=Path, required=True, help="carpeta de salida (fuera del repositorio; en Colab, en Drive)")
    parser.add_argument("--voces", type=Path, default=ROOT / "data" / "voices", help="carpeta con los .onnx de Piper")
    parser.add_argument("--positivos", type=int, default=POSITIVES)
    parser.add_argument("--negativos", type=int, default=NEGATIVES, help="parecidos")
    parser.add_argument("--general", type=int, default=GENERAL, help="negativos de habla general, aparte")
    parser.add_argument("--cuda", action="store_true", help="Piper en la GPU (onnxruntime-gpu)")
    parser.add_argument("--zip", action="store_true", help="al terminar, también sintetico.zip")
    parser.add_argument("--hasta", type=int, metavar="N", help="para tras N clips nuevos (código 3 si faltan más)")
    args = parser.parse_args()
    missing = sorted({voice for voice, _ in VOICES if not (args.voces / f"{voice}.onnx").exists()
                      or not (args.voces / f"{voice}.onnx.json").exists()})

    if missing:
        parser.error("faltan voces en {}: {}. Se bajan de:\n{}".format(
            args.voces, ", ".join(missing), "\n".join(voice_url(v, e) for v in missing for e in (".onnx", ".onnx.json"))))

    started = time.perf_counter()

    try:
        clips = generate(args.destino, args.positivos, args.negativos, general=args.general, stop_after=args.hasta,
                         load_voice=lambda name: load_piper(name, args.voces, args.cuda))
    except ValueError as error:
        parser.error(str(error))
    except KeyboardInterrupt:
        print("\nPausado. Para seguir, el mismo comando.")
        return 130

    print(f"\n{len(clips)} clips; esta vez, {(time.perf_counter() - started) / 60:.1f} min.")

    if not complete(args.destino, clips):
        print("Faltan clips: relanza el mismo comando.")
        return 3

    write_table(args.destino, clips)
    text = readme(clips)
    (args.destino / "LEEME.txt").write_text(text, encoding="utf-8")

    if args.zip:
        make_zip(args.destino)
        print(f"sintetico.zip: {(args.destino / 'sintetico.zip').stat().st_size / 1e6:.0f} MB")

    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
