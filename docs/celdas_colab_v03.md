# Celdas de Colab, J3 v0.3 (en orden)

## A. generar_oye_asia.ipynb (una vez)

> # Generar el dataset de "Oye Asia" v0.3 (Piper) en Colab
> 
> **Entorno de ejecución → Cambiar tipo → T4 GPU**, y luego **Ejecutar todo**.
> 
> Antes, en tu Drive, la carpeta `asia_wake_v03/codigo/` con `generar_wake.py` y `empaquetar_mi_voz.py`
> (de `test/manual/` de Asia). El resultado queda en `asia_wake_v03/bloques/` (un .tar cada BLOCK clips):
> si Colab se corta, **Ejecutar todo** otra vez sigue donde quedó. Piper va en la GPU; si falla, en CPU.

### Celda A1

```python
DRIVE_DIR = "/content/drive/MyDrive/asia_wake_v03"
LOCAL = "/content/gen"          # se genera en el disco de Colab (rápido) y se respalda en Drive por bloques
VOICES_DIR = "/content/voces"
BLOCK = 4000
POSITIVES, NEGATIVES, GENERAL = 30000, 15000, 3000
PIPER = "piper-tts==1.8.0"      # la misma que el venv de Asia
```

> ## 1. Drive, código y Piper (GPU si se puede)

### Celda A2

```python
import os, sys, subprocess, json, tarfile, shutil, time
from pathlib import Path
from google.colab import drive
drive.mount("/content/drive")

CODE = Path(DRIVE_DIR) / "codigo"
assert (CODE / "generar_wake.py").exists(), f"falta {CODE}/generar_wake.py"
BLOCKS = Path(DRIVE_DIR) / "bloques"
BLOCKS.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(CODE))
import generar_wake

def providers():
    out = subprocess.run([sys.executable, "-c", "import onnxruntime as o; print(o.get_available_providers())"],
                         capture_output=True, text=True)
    return out.stdout.strip() or out.stderr.strip()[-300:]

!pip install -q {PIPER} scipy
# GPU: onnxruntime-gpu en lugar del de CPU. Si no queda CUDA, se vuelve al de CPU.
!pip uninstall -y -q onnxruntime
!pip install -q onnxruntime-gpu
USE_CUDA = "CUDAExecutionProvider" in providers()
if not USE_CUDA:
    print("Sin CUDA en onnxruntime-gpu:", providers())
    !pip uninstall -y -q onnxruntime-gpu
    !pip install -q onnxruntime
print("Piper en", "GPU" if USE_CUDA else "CPU", "·", providers())
```

### Celda A3

```python
# Voces de Piper (rhasspy/piper-voices v1.0.0), las de generar_wake.VOICES.
os.makedirs(VOICES_DIR, exist_ok=True)
for name in sorted({voice for voice, _ in generar_wake.VOICES}):
    for extension in (".onnx", ".onnx.json"):
        target = Path(VOICES_DIR) / f"{name}{extension}"
        if not target.exists():
            subprocess.run(["wget", "-q", "-O", str(target), generar_wake.voice_url(name, extension)], check=True)
    generar_wake.load_piper(name, VOICES_DIR)   # que cargue bien antes de la tanda larga (corrige fichas con PhonemeType.ESPEAK)
    print(name, f"{(Path(VOICES_DIR) / f'{name}.onnx').stat().st_size / 1e6:.0f} MB, carga bien")
```

> ## 2. Recuperar lo ya hecho (si hubo un corte)

### Celda A4

```python
def valid_rows(path):
    rows = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return rows

local = Path(LOCAL)
if not (local / "clips.jsonl").exists() and (BLOCKS / "clips.jsonl").exists():
    for part in sorted(BLOCKS.glob("bloque_*.tar")):
        with tarfile.open(part) as archive:
            archive.extractall(local, filter="data")
    for name in ("clips.jsonl", "plan.json"):
        shutil.copy(BLOCKS / name, local / name)
    print("Recuperados", len(valid_rows(local / "clips.jsonl")), "clips de", len(list(BLOCKS.glob("bloque_*.tar"))), "bloques")
else:
    print("Desde cero" if not (local / "clips.jsonl").exists() else "Ya estaba en el disco de Colab")
```

> ## 3. Generar por bloques (cada bloque, a Drive)

### Celda A5

```python
def backup(final=False):
    """Un .tar en Drive con los clips nuevos desde el último bloque, y clips.jsonl / plan.json al día."""
    rows = valid_rows(local / "clips.jsonl")
    saved = int((BLOCKS / "lineas.txt").read_text()) if (BLOCKS / "lineas.txt").exists() else 0
    new = rows[saved:]
    extra = [p for p in (local / "sintetico" / "clips.csv", local / "LEEME.txt") if final and p.exists()]
    if new or extra:
        part = BLOCKS / f"bloque_{len(list(BLOCKS.glob('bloque_*.tar'))) + 1:03d}.tar"
        with tarfile.open(str(part) + ".tmp", "w") as archive:
            for row in new:
                archive.add(local / "sintetico" / row["tipo"] / row["archivo"], f"sintetico/{row['tipo']}/{row['archivo']}")
            for path in extra:
                archive.add(path, path.relative_to(local).as_posix())
        os.replace(str(part) + ".tmp", part)
    for name in ("clips.jsonl", "plan.json"):
        shutil.copy(local / name, BLOCKS / name)
    (BLOCKS / "lineas.txt").write_text(str(len(rows)))
    print(f"Respaldo: {len(rows)} clips en Drive")

def run(cuda):
    command = [sys.executable, str(CODE / "generar_wake.py"), "--destino", LOCAL, "--voces", VOICES_DIR,
               "--positivos", str(POSITIVES), "--negativos", str(NEGATIVES), "--general", str(GENERAL),
               "--hasta", str(BLOCK)] + (["--cuda"] if cuda else [])
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    tail = []
    for line in process.stdout:
        tail = (tail + [line])[-40:]
        if "clips" in line or "Reanudando" in line or "Error" in line or "error" in line:
            print(line, end="")
    process.wait()
    if process.returncode not in (0, 3):
        print("".join(tail))
    return process.returncode

started = time.time()
while True:
    code = run(USE_CUDA)
    if code not in (0, 3):
        if USE_CUDA:
            print(f"Falló con GPU (código {code}); sigue en CPU donde quedó.")
            USE_CUDA = False
            continue
        raise RuntimeError(f"generar_wake terminó con código {code}")
    backup(final=code == 0)
    if code == 0:
        break
print(f"Listo en {(time.time() - started) / 60:.0f} min ({'GPU' if USE_CUDA else 'CPU'})")
```

### Celda A6

```python
print((local / "LEEME.txt").read_text(encoding="utf-8"))
!du -sh {BLOCKS}
```

## B. entrenar_oye_asia.ipynb (dos veces: LAYER_SIZE 32 y 64)

> # Entrenar "Oye Asia" v0.3 (openWakeWord) en Colab
> 
> Para Colab gratuito con GPU T4 (Python 3.13): **Entorno de ejecución → Cambiar tipo → T4 GPU**, y luego **Ejecutar todo**.
> Antes: `generar_oye_asia.ipynb` terminado (los bloques en `asia_wake_v03/bloques/` de Drive) y `mi_voz.zip`
> (de `empaquetar_mi_voz.py`) en `asia_wake_v03/`. Se corre dos veces: con `LAYER_SIZE = 32` y con `64`. La segunda
> reutiliza las características de la primera (`asia_wake_v03/caracteristicas/`): mismo dataset, menos tiempo.
> 
> Tus grabaciones de prueba (`check_wake --aciertos` y `--falsas`) no se suben: se evalúan en tu laptop con
> `comparar_wake.py --audios`. La parte de prueba de `mi_voz` se separa antes de los aumentos.
> 
> Basado en `automatic_model_training.ipynb` de openWakeWord, con los arreglos del entrenamiento del 2026-11-05
> (ROADMAP de Asia, J3). El modelo hereda el uso no comercial de ACAV100M (CC BY-NC-SA 4.0): personal, no distribuible.

> ## 0. Configuración

### Celda B1

```python
# Lo que se cambia de una versión a otra. El resto, como en custom_model.yml de openWakeWord.
LAYER_SIZE = 32               # 32 o 64: una vuelta con cada uno, mismo dataset
MODEL_NAME = f"oye_asia_v0.3_l{LAYER_SIZE}"
TARGET_PHRASE = "oye Asia"
STEPS = 50000
AUGMENTATION_ROUNDS = 2
MAX_NEGATIVE_WEIGHT = 1500
TARGET_FP_PER_HOUR = 0.2
DRIVE_DIR = "/content/drive/MyDrive/asia_wake_v03"

# Datos
TEST_SHARE_SYNTHETIC = 0.10   # de los clips de Piper, a prueba
TEST_SHARE_MINE = 0.15        # de los clips del usuario, a prueba (se separan ANTES de aumentar)
MINE_COPIES = 20              # variantes de cada clip del usuario en entrenamiento (tono, ruido, sala, distancia)
MINE_COPIES_NEGATIVE = 20     # variantes de cada negativo del usuario (v0.4: 40, para que pesen frente a los de Piper)
DATASET = "v0.3"             # etiqueta del conjunto: otra etiqueta (v0.4) no reutiliza las características de Drive
ACAV_ROWS = 1_000_000         # negativos de ACAV100M (3 GB): con todos, la RAM de 12 GB no alcanza
VALIDATION_SHARE = 0.5        # de validation_set_features.npy (11,3 h -> ~5,7 h)
SEED = 2026

# Evaluación
THRESHOLDS = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
REFRACTORY_FRAMES = 25        # 2 s entre activaciones (tramos de 80 ms), como core/voice/wake.py
```

> ## 1. Instalación (versiones fijas y parches)

### Celda B2

```python
import subprocess, sys
print(sys.version)
print(subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv"], capture_output=True, text=True).stdout)
```

### Celda B3

```python
%cd /content
!git clone -q https://github.com/dscripka/openwakeword
!git clone -q https://github.com/dscripka/piper-sample-generator

# torch fijo para todo lo que se instala después (torch_audiomentations 0.11 no va con torchaudio 2.11).
!printf "torch==2.8.0\ntorchaudio==2.8.0\ntorchvision==0.23.0\n" > /content/torch.txt
!pip install -q -c /content/torch.txt torch==2.8.0 torchaudio==2.8.0 torchvision==0.23.0
# --no-deps: speexdsp-ns no existe para Python 3.13.
!pip install -q --no-deps -e ./openwakeword
!pip install -q -c /content/torch.txt onnxruntime ai-edge-litert onnx "datasets>=3,<4" webrtcvad \
    mutagen==1.47.0 torchinfo==1.8.0 torchmetrics==1.2.0 speechbrain==0.5.14 audiomentations==0.33.0 \
    torch-audiomentations==0.11.0 acoustics==0.2.6 pronouncing==0.2.0 deep-phonemizer==0.0.19 \
    pyyaml tqdm scipy scikit-learn
```

### Celda B4

```python
# Modelos de características de openWakeWord, versión v0.5.1.
!mkdir -p ./openwakeword/openwakeword/resources/models
for name in ["embedding_model.onnx", "melspectrogram.onnx"]:
    !wget -q -O ./openwakeword/openwakeword/resources/models/{name} https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/{name}
!ls -la ./openwakeword/openwakeword/resources/models
```

### Celda B5

```python
# Parches. torch_audiomentations: set_audio_backend ya no existe en torchaudio 2.8.
import torch_audiomentations, pathlib
ta_dir = pathlib.Path(torch_audiomentations.__file__).parent
!grep -rl "set_audio_backend" {ta_dir} | xargs -r sed -i 's/^\(\s*\)\(torchaudio.set_audio_backend\)/\1# \2/'
!grep -rn "set_audio_backend" {ta_dir} || true

TRAIN = "/content/openwakeword/openwakeword/train.py"
# Sin generación de clips (los clips vienen en los zip): no importar piper.
!sed -i 's/^\(\s*\)from generate_samples import generate_samples/\1generate_samples = None/' {TRAIN}
# Guardar los pesos del mejor modelo antes de exportarlo (por si falla la exportación). Solo si no está ya: así se puede correr dos veces.
!grep -q "_best.pt" {TRAIN} || sed -i 's/^\(\s*\)oww.export_model(model=best_model/\1torch.save(best_model.state_dict(), os.path.join(config["output_dir"], config["model_name"] + "_best.pt"))\n\1oww.export_model(model=best_model/' {TRAIN}
# auto_train tiene fijas las 11,3 h de la validación completa: con la mitad, contaría la mitad de falsas por hora.
VAL_HOURS = round(11.3 * VALIDATION_SHARE, 2)
import re
text = pathlib.Path(TRAIN).read_text()
text, n_val = re.subn(r"^([ \t]*)val_set_hrs = 11\.3[ \t]*$", lambda m: m.group(1) + f"val_set_hrs = {VAL_HOURS}", text, flags=re.M)
pathlib.Path(TRAIN).write_text(text)
print(f"val_set_hrs: {n_val} reemplazo(s) (0 si el parche ya estaba aplicado).")

# Sin TensorFlow no hay conversión a tflite: Asia usa el .onnx.
!sed -i 's/^\(\s*\)convert_onnx_to_tflite(/\1if False: convert_onnx_to_tflite(/' {TRAIN}

checks = ["generate_samples = None", "_best.pt", f"val_set_hrs = {VAL_HOURS}", "if False: convert_onnx_to_tflite("]
text = pathlib.Path(TRAIN).read_text()
failed = []
for needle in checks:
    ok = needle in text
    print("✅" if ok else "❌", needle)
    if not ok:
        failed.append(needle)
print(f"_best.pt aparece {text.count('_best.pt')} vez/veces (debe ser 1).")
assert not failed and text.count("_best.pt") == 1, f"el parche no se aplicó: {failed}"
print("Parches aplicados.")
```

> ## 2. Datos de fondo y negativos

### Celda B6

```python
import os, numpy as np, scipy.io.wavfile, datasets
from pathlib import Path
from tqdm import tqdm

# Respuestas de sala (MIT RIR).
os.makedirs("mit_rirs", exist_ok=True)
if not os.listdir("mit_rirs"):
    rirs = datasets.load_dataset("davidscripka/MIT_environmental_impulse_responses", split="train", streaming=True)
    for row in tqdm(rirs):
        name = row["audio"]["path"].split("/")[-1]
        scipy.io.wavfile.write(os.path.join("mit_rirs", name), 16000, (row["audio"]["array"] * 32767).astype(np.int16))
print("RIR:", len(os.listdir("mit_rirs")))
```

### Celda B7

```python
# AudioSet bal_train09, desde un commit fijo (el repositorio movió sus archivos). Sin FMA (el streaming de zip no va).
os.makedirs("audioset", exist_ok=True)
if not os.path.exists("audioset/bal_train09.tar"):
    !wget -q -O audioset/bal_train09.tar https://huggingface.co/datasets/agkphysics/AudioSet/resolve/4e17ae0/data/bal_train09.tar
    !cd audioset && tar -xf bal_train09.tar
os.makedirs("audioset_16k", exist_ok=True)
if not os.listdir("audioset_16k"):
    files = [str(p) for p in Path("audioset").glob("**/*.flac")]
    audioset = datasets.Dataset.from_dict({"audio": files}).cast_column("audio", datasets.Audio(sampling_rate=16000))
    for row in tqdm(audioset):
        name = row["audio"]["path"].split("/")[-1].replace(".flac", ".wav")
        scipy.io.wavfile.write(os.path.join("audioset_16k", name), 16000, (row["audio"]["array"] * 32767).astype(np.int16))
print("AudioSet:", len(os.listdir("audioset_16k")))
```

### Celda B8

```python
# Negativos (ACAV100M) y validación, recortados con dd: un .npy es una cabecera y los datos seguidos.
import numpy.lib.format as npformat

def header_info(path):
    with open(path, "rb") as source:
        version = npformat.read_magic(source)
        read = npformat.read_array_header_1_0 if version == (1, 0) else npformat.read_array_header_2_0
        shape, fortran, dtype = read(source)
        return shape, fortran, dtype, source.tell()

def trim_npy(source, target, rows):
    """target con las primeras rows filas de source; borra source."""
    shape, fortran, dtype, offset = header_info(source)
    rows = min(rows, shape[0])
    new_shape = (rows,) + tuple(shape[1:])
    with open(target, "wb") as out:
        npformat.write_array_header_1_0(out, {"descr": npformat.dtype_to_descr(dtype), "fortran_order": fortran, "shape": new_shape})
    size = rows * int(np.prod(shape[1:])) * dtype.itemsize
    subprocess.run(["dd", f"if={source}", f"of={target}", "bs=4M", "iflag=skip_bytes,count_bytes", f"skip={offset}",
                    f"count={size}", "oflag=append", "conv=notrunc", "status=none"], check=True)
    os.remove(source)
    check = np.load(target, mmap_mode="r")
    print(target, check.shape, check.dtype, f"{os.path.getsize(target) / 1e9:.2f} GB")

BASE = "https://huggingface.co/datasets/davidscripka/openwakeword_features/resolve/main"
if not os.path.exists("acav100m.npy"):
    !wget -q -O acav_full.npy {BASE}/openwakeword_features_ACAV100M_2000_hrs_16bit.npy
    trim_npy("acav_full.npy", "acav100m.npy", ACAV_ROWS)
if not os.path.exists("validation.npy"):
    !wget -q -O validation_full.npy {BASE}/validation_set_features.npy
    full_rows = header_info("validation_full.npy")[0][0]
    trim_npy("validation_full.npy", "validation.npy", int(full_rows * VALIDATION_SHARE))
VALIDATION_HOURS = np.load("validation.npy", mmap_mode="r").shape[0] * 0.08 / 3600
print(f"Validación: {VALIDATION_HOURS:.2f} h")
!df -h /content | tail -1
```

> ## 3. Clips de Piper (de Drive) y del usuario

### Celda B9

```python
import json, random, shutil, sys, tarfile, zipfile
from google.colab import drive, files
drive.mount("/content/drive")
DRIVE = Path(DRIVE_DIR)
sys.path.insert(0, str(DRIVE / "codigo"))
import empaquetar_mi_voz

# Piper: los bloques de generar_oye_asia.ipynb.
plan = json.load(open(DRIVE / "bloques" / "plan.json"))
expected = plan["positivos"] + plan["negativos"] + plan["general"]
if len(list(Path("sintetico").rglob("*.wav"))) != expected:
    shutil.rmtree("sintetico", ignore_errors=True)
    for part in tqdm(sorted((DRIVE / "bloques").glob("bloque_*.tar")), desc="bloques"):
        with tarfile.open(part) as archive:
            archive.extractall(".", filter="data")
found = len(list(Path("sintetico").rglob("*.wav")))
assert found == expected, f"hay {found} clips de Piper y el plan dice {expected}: termina generar_oye_asia.ipynb"

# Del usuario: mi_voz.zip en Drive (o se sube).
if not (DRIVE / "mi_voz.zip").exists() and not os.path.exists("mi_voz.zip"):
    print("No está asia_wake_v03/mi_voz.zip en Drive: súbelo")
    files.upload()
shutil.rmtree("mi_voz", ignore_errors=True)
with zipfile.ZipFile(DRIVE / "mi_voz.zip" if (DRIVE / "mi_voz.zip").exists() else "mi_voz.zip") as archive:
    archive.extractall("mi_voz")

OUT = Path("model_output") / MODEL_NAME
for folder in ["positive_train", "positive_test", "negative_train", "negative_test"]:
    shutil.rmtree(OUT / folder, ignore_errors=True)
    (OUT / folder).mkdir(parents=True)

rng = random.Random(SEED)

def split(paths, share):
    paths = sorted(paths)
    rng.shuffle(paths)
    cut = max(1, round(len(paths) * share)) if paths else 0
    return paths[cut:], paths[:cut]

def place(paths, folder, prefix):
    for path in paths:
        shutil.copy(path, OUT / folder / f"{prefix}_{Path(path).parent.name}_{Path(path).name}")

synthetic = {kind: list(Path("sintetico", kind).glob("*.wav")) for kind in ["positivos", "negativos"]}
mine = {"positivos": list(Path("mi_voz", "positivos").glob("*.wav")), "negativos": list(Path("mi_voz", "negativos").glob("*/*.wav"))}
# Bloqueo: nada del conjunto de prueba de check_wake (intento_*, falsas_*) en mi_voz.
leaked = [str(p) for paths in mine.values() for p in paths if empaquetar_mi_voz.is_test_name(p)]
assert not leaked, f"grabaciones de prueba en mi_voz.zip: {leaked[:5]}"
for kind, label in [("positivos", "positive"), ("negativos", "negative")]:
    train, test = split(synthetic[kind], TEST_SHARE_SYNTHETIC)
    place(train, f"{label}_train", "piper"); place(test, f"{label}_test", "piper")
    train, test = empaquetar_mi_voz.split_recordings(mine[kind], TEST_SHARE_MINE, rng)   # por contenido, no por nombre
    empaquetar_mi_voz.check_split(train, test, root=Path("mi_voz"))   # ruta relativa en el zip y contenido; si choca, imprime los clips
    # Primero se separa la prueba; solo lo de entrenamiento se aumenta.
    empaquetar_mi_voz.augment_folder(train, OUT / f"{label}_train", copies=MINE_COPIES if kind == "positivos" else MINE_COPIES_NEGATIVE, seed=SEED, prefix=f"mio_{kind}")
    place(test, f"{label}_test", "mio")

print({kind: len(paths) for kind, paths in synthetic.items()}, "de Piper;", {kind: len(paths) for kind, paths in mine.items()}, "del usuario")
for folder in ["positive_train", "positive_test", "negative_train", "negative_test"]:
    print(folder, len(os.listdir(OUT / folder)))
```

> ## 4. Configuración del entrenamiento

### Celda B10

```python
import yaml
config = yaml.safe_load(open("openwakeword/examples/custom_model.yml"))
config.update({
    "model_name": MODEL_NAME,
    "target_phrase": [TARGET_PHRASE],
    "custom_negative_phrases": [],
    "n_samples": len(os.listdir(OUT / "positive_train")),
    "n_samples_val": len(os.listdir(OUT / "positive_test")),
    "piper_sample_generator_path": "/content/piper-sample-generator",
    "output_dir": str(OUT.parent.resolve()),
    "rir_paths": [str(Path("mit_rirs").resolve())],
    "background_paths": [str(Path("audioset_16k").resolve())],
    "background_paths_duplication_rate": [1],
    "false_positive_validation_data_path": str(Path("validation.npy").resolve()),
    "feature_data_files": {"ACAV100M_sample": str(Path("acav100m.npy").resolve())},
    "augmentation_rounds": AUGMENTATION_ROUNDS,
    "steps": STEPS,
    "max_negative_weight": MAX_NEGATIVE_WEIGHT,
    "target_false_positives_per_hour": TARGET_FP_PER_HOUR,
    "layer_size": LAYER_SIZE,
})
yaml.safe_dump(config, open("my_model.yaml", "w"), allow_unicode=True)
print(yaml.safe_dump(config, allow_unicode=True))
```

> ## 5. Aumentar y entrenar (en segundo plano)

### Celda B11

```python
# Las características (aumentos de openWakeWord ya calculados) se guardan en Drive: la vuelta con el otro
# LAYER_SIZE las reutiliza y entrena con el mismo dataset sin volver a aumentar.
FEATURES = ["positive_features_train.npy", "positive_features_test.npy", "negative_features_train.npy", "negative_features_test.npy"]
SHARED = DRIVE / ("caracteristicas" if DATASET == "v0.3" else f"caracteristicas_{DATASET}")
SHARED.mkdir(parents=True, exist_ok=True)
reuse = all((SHARED / name).exists() for name in FEATURES)
if reuse:
    for name in FEATURES:
        shutil.copy(SHARED / name, OUT / name)
    print("Reutilizo las características de", json.load(open(SHARED / "origen.json"))["modelo"])

# nohup: si el navegador se desconecta un momento, el entrenamiento sigue. done.txt guarda el código de salida.
!rm -f done.txt train.log
AUGMENT = "" if reuse else "python openwakeword/openwakeword/train.py --training_config my_model.yaml --augment_clips && "
!nohup bash -c "{AUGMENT}python openwakeword/openwakeword/train.py --training_config my_model.yaml --train_model; echo \$? > done.txt" > train.log 2>&1 &
print("En marcha: train.log", "(sin --augment_clips)" if reuse else "")
```

### Celda B12

```python
# Progreso y memoria cada minuto, hasta que termine (con "Ejecutar todo", la evaluación espera aquí).
import time, re
from IPython.display import clear_output

def memory():
    info = dict(re.findall(r"(\w+):\s+(\d+) kB", open("/proc/meminfo").read()))
    used = (int(info["MemTotal"]) - int(info["MemAvailable"])) / 1e6
    gpu = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()
    return f"RAM {used:.1f} de {int(info['MemTotal']) / 1e6:.1f} GB; GPU {gpu}"

started, peak = time.time(), 0.0
while not os.path.exists("done.txt"):
    clear_output(wait=True)
    lines = open("train.log", errors="replace").read().replace("\r", "\n").splitlines() if os.path.exists("train.log") else []
    peak = max(peak, float(memory().split()[1]))
    print(f"{(time.time() - started) / 60:.0f} min · {memory()} · pico RAM {peak:.1f} GB")
    print("\n".join(lines[-15:]))
    time.sleep(60)

print("Código de salida:", open("done.txt").read().strip())
!tail -n 30 train.log
ONNX = OUT.parent / f"{MODEL_NAME}.onnx"
assert ONNX.exists(), "no se exportó el modelo: mira train.log"
```

### Celda B13

```python
if not reuse:
    for name in FEATURES:
        shutil.copy(OUT / name, SHARED / name)
    json.dump({"modelo": MODEL_NAME, "dataset": DATASET}, open(SHARED / "origen.json", "w"))
    print("Características guardadas en Drive para la otra vuelta")
```

> ## 6. Evaluación

### Celda B14

```python
# Como la evaluación del 2026-11-05: el ONNX tiene batch fijo de 1, así que se pasa muestra a muestra.
import onnxruntime as ort
session = ort.InferenceSession(str(ONNX), providers=["CPUExecutionProvider"])
inp = session.get_inputs()[0]
frames = inp.shape[1]
print("Entrada:", inp.shape, f"{os.path.getsize(ONNX) / 1000:.0f} KB")

def score(window):
    return float(session.run(None, {inp.name: window[None].astype(np.float32)})[0].ravel()[0])

def share_over(path, threshold):
    data = np.load(path, mmap_mode="r")
    scores = [score(np.asarray(sample)[-frames:]) for sample in tqdm(data, desc=Path(path).name)]
    return scores

positive = share_over(OUT / "positive_features_test.npy", 0.5)
negative = share_over(OUT / "negative_features_test.npy", 0.5)
for threshold in THRESHOLDS:
    print(f"umbral {threshold}: positivos de prueba {np.mean(np.array(positive) >= threshold) * 100:.0f} %, "
          f"negativos de prueba {np.mean(np.array(negative) >= threshold) * 100:.1f} %")
```

### Celda B15

```python
# Falsas activaciones por hora en la validación (ventanas de `frames` tramos, de una en una).
validation = np.load("validation.npy", mmap_mode="r")
scores = np.array([score(np.asarray(validation[i:i + frames])) for i in tqdm(range(0, validation.shape[0] - frames), desc="validación")])
hours = validation.shape[0] * 0.08 / 3600
for threshold in THRESHOLDS:
    count, last = 0, -REFRACTORY_FRAMES
    for index in np.flatnonzero(scores >= threshold):
        if index - last >= REFRACTORY_FRAMES:
            count, last = count + 1, index
    print(f"umbral {threshold}: {count} falsas en {hours:.1f} h = {count / hours:.2f} por hora")
```

> ## 7. Descargar el modelo

### Celda B16

```python
# A Drive (asia_wake_v03/modelos/) y descarga. En Asia va a data/models/openwakeword/; se compara con
# comparar_wake.py --audios antes de configurar nada.
(DRIVE / "modelos").mkdir(exist_ok=True)
shutil.copy(ONNX, DRIVE / "modelos" / ONNX.name)
files.download(str(ONNX))
```
