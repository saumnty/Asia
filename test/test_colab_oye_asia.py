"""El cuaderno de Colab de "Oye Asia" y empaquetar_mi_voz (sin Colab, sin grabaciones reales)."""
import ast
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent / "manual"))

import empaquetar_mi_voz as tool  # noqa: E402
import generar_wake  # noqa: E402

NOTEBOOK = Path(__file__).parent / "manual" / "colab" / "entrenar_oye_asia.ipynb"


def notebook():
    return json.loads(NOTEBOOK.read_text(encoding="utf-8"))


def python_of(cell) -> str:
    """El Python de una celda sin las líneas de shell (!) ni las mágicas (%); un ! dentro de un bloque deja un pass."""
    lines = []

    for line in "".join(cell["source"]).splitlines():
        stripped = line.lstrip()

        if stripped.startswith(("!", "%")):
            lines.append(line[:len(line) - len(stripped)] + "pass")
        else:
            lines.append(line)

    # Una línea de shell partida con "\" sigue en la siguiente.
    text, skipping = [], False

    for original, line in zip("".join(cell["source"]).splitlines(), lines):
        if skipping:
            skipping = original.rstrip().endswith("\\")
            continue

        text.append(line)
        skipping = original.lstrip().startswith("!") and original.rstrip().endswith("\\")

    return "\n".join(text)


def test_es_un_cuaderno_valido():
    data = notebook()

    assert data["nbformat"] == 4 and isinstance(data["cells"], list) and data["cells"]
    assert data["metadata"]["accelerator"] == "GPU" and data["metadata"]["colab"]["gpuType"] == "T4"

    for cell in data["cells"]:
        assert cell["cell_type"] in ("markdown", "code") and isinstance(cell["source"], list)

        if cell["cell_type"] == "code":
            assert cell["outputs"] == [] and cell["execution_count"] is None


def test_el_python_de_cada_celda_compila():
    for number, cell in enumerate(notebook()["cells"]):
        if cell["cell_type"] == "code":
            compile(python_of(cell), f"celda {number}", "exec")


def config_of(nb) -> dict:
    """Las asignaciones de la primera celda de código; las que no son literales, como texto."""
    code = [cell for cell in nb["cells"] if cell["cell_type"] == "code"]
    values = {}

    for node in ast.parse(python_of(code[0])).body:
        if isinstance(node, ast.Assign):
            target = node.targets[0]
            names = [e.id for e in target.elts] if isinstance(target, ast.Tuple) else [target.id]

            try:
                value = ast.literal_eval(node.value)
            except ValueError:
                value = ast.unparse(node.value)

            values.update(zip(names, value) if len(names) > 1 else {names[0]: value})

    return values


def test_la_configuracion_va_primero_y_es_la_de_v0_3():
    values = config_of(notebook())

    assert values["LAYER_SIZE"] in (32, 64) and values["MODEL_NAME"] == "f'oye_asia_v0.3_l{LAYER_SIZE}'"
    assert values["STEPS"] == 50000 and values["AUGMENTATION_ROUNDS"] == 2
    assert values["ACAV_ROWS"] == 1_000_000 and values["VALIDATION_SHARE"] == 0.5
    assert values["TEST_SHARE_SYNTHETIC"] == 0.10 and values["TEST_SHARE_MINE"] == 0.15 and values["MINE_COPIES"] == 20
    assert values["THRESHOLDS"] == [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
    assert values["DRIVE_DIR"] == "/content/drive/MyDrive/asia_wake_v03"


def test_la_prueba_se_separa_antes_de_aumentar_y_se_vigila():
    text = "".join("".join(cell["source"]) for cell in notebook()["cells"])
    split_at = text.index("train, test = empaquetar_mi_voz.split_recordings(mine[kind], TEST_SHARE_MINE, rng)")

    assert "is_test_name" in text and "grabaciones de prueba en mi_voz.zip" in text
    assert text.index("augment_folder(train,") > split_at and "augment_folder(test" not in text
    assert 'place(test, f"{label}_test", "mio")' in text
    # La comprobación va entre la separación y los aumentos, por ruta relativa y contenido (no por el nombre NNN.wav).
    assert split_at < text.index("check_split(train, test, root=Path(") < text.index("augment_folder(train,")
    assert "train_names" not in text


def test_la_segunda_vuelta_reutiliza_las_caracteristicas():
    text = "".join("".join(cell["source"]) for cell in notebook()["cells"])

    assert "caracteristicas" in text and "reuse" in text and "origen.json" in text
    assert 'AUGMENT = "" if reuse else' in text and "--train_model" in text
    assert 'DRIVE / "modelos"' in text and "bloques" in text and 'filter="data"' in text


# --- Cuaderno de generación ---------------------------------------------------------

GENERATION = NOTEBOOK.parent / "generar_oye_asia.ipynb"


def test_generacion_cuaderno_valido_y_compila():
    data = json.loads(GENERATION.read_text(encoding="utf-8"))

    assert data["nbformat"] == 4 and data["metadata"]["colab"]["gpuType"] == "T4"
    for number, cell in enumerate(data["cells"]):
        if cell["cell_type"] == "code":
            assert cell["outputs"] == [] and cell["execution_count"] is None
            compile(python_of(cell), f"celda {number}", "exec")

    values = config_of(data)
    assert (values["POSITIVES"], values["NEGATIVES"], values["GENERAL"]) == (
        generar_wake.POSITIVES, generar_wake.NEGATIVES, generar_wake.GENERAL)
    assert values["PIPER"] == "piper-tts==1.8.0" and values["BLOCK"] > 0


def test_generacion_gpu_y_si_falla_cpu_por_bloques():
    raw = GENERATION.read_text(encoding="utf-8")
    text = "".join("".join(cell["source"]) for cell in json.loads(raw)["cells"])

    for needed in ("onnxruntime-gpu", "CUDAExecutionProvider", '["--cuda"] if cuda', "USE_CUDA = False", "sigue en CPU",
                   "--hasta", "(0, 3)", "bloque_", "lineas.txt", "voice_url", "drive.mount", "--general",
                   "generar_wake.load_piper(name, VOICES_DIR)"):
        assert needed in text, needed

    assert "C:\\\\" not in text and "AsiaVoz" not in text and "santy" not in text.lower()


def test_lo_que_pide_el_entrenamiento():
    text = "".join("".join(cell["source"]) for cell in notebook()["cells"])

    for needed in ("torch==2.8.0", "torchaudio==2.8.0", "torchvision==0.23.0", '"datasets>=3,<4"', "--no-deps -e ./openwakeword",
                   "ai-edge-litert", "set_audio_backend", "generate_samples = None", "best_model.state_dict()",
                   "val_set_hrs", "resolve/4e17ae0/data/bal_train09.tar", "MIT_environmental_impulse_responses",
                   "files.upload()", "files.download", "nohup", "--augment_clips", "--train_model", "/proc/meminfo",
                   "v0.5.1", "dd"):
        assert needed in text, needed

    for absent in ("tensorflow", "onnx_tf", "piper-phonemize", "fma", "--generate_clips"):
        assert absent not in text.lower().replace("sin fma", "").replace("sin tensorflow", ""), absent


def test_no_lleva_rutas_ni_nombres_del_equipo():
    text = NOTEBOOK.read_text(encoding="utf-8")

    assert "C:\\\\" not in text and "AsiaVoz" not in text and "santy" not in text.lower()


# --- empaquetar_mi_voz ------------------------------------------------------------

def recordings(root, positives=3, negatives=("hoy_hacia", "oye")):
    (root / "positivos" / "oye_asia").mkdir(parents=True)

    for number in range(1, positives + 1):
        (root / "positivos" / "oye_asia" / f"{number:03d}.wav").write_bytes(generar_wake.wav_bytes(np.zeros(16000)))

    for phrase in negatives:
        (root / "negativos" / phrase).mkdir(parents=True)
        (root / "negativos" / phrase / "001.wav").write_bytes(generar_wake.wav_bytes(np.zeros(16000)))

    return root


def test_vuelve_a_armar_el_zip_con_todo(tmp_path):
    destination = tmp_path / "wake"
    destination.mkdir()
    (destination / "mi_voz.zip").write_bytes(b"viejo")
    (destination / "sintetico.zip").write_bytes(b"no se toca")

    counts = tool.repack(recordings(tmp_path / "grabaciones", positives=5), destination)

    assert counts == {"positivos": 5, "negativos": 2, "prueba_vigilada": 0}
    with zipfile.ZipFile(destination / "mi_voz.zip") as archive:
        assert len(archive.namelist()) == 7 and "negativos/hoy_hacia/001.wav" in archive.namelist()

    assert (destination / "sintetico.zip").read_bytes() == b"no se toca"
    assert sorted(path.name for path in destination.iterdir()) == ["mi_voz.zip", "sintetico.zip"]


def test_sin_grabaciones_lo_dice(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["empaquetar_mi_voz.py", "--grabaciones", str(tmp_path), "--destino", str(tmp_path)])

    with pytest.raises(SystemExit):
        tool.main()

    assert "no hay grabaciones" in capsys.readouterr().err


def patch_cell():
    return next(c for c in notebook()["cells"] if c["cell_type"] == "code" and "val_set_hrs" in "".join(c["source"]) and "TRAIN =" in "".join(c["source"]))


def test_el_parche_de_val_set_hrs_es_un_re_subn_y_no_un_sed():
    source = "".join(patch_cell()["source"])

    assert "re.subn(" in source and "flags=re.M" in source and "VAL_HOURS" in source
    assert not any(line.lstrip().startswith("!sed") and "val_set_hrs" in line for line in source.splitlines())
    # _best.pt solo se añade si todavía no está: correr la celda dos veces no lo duplica.
    best = next(line for line in source.splitlines() if "oww.export_model" in line)
    assert best.startswith('!grep -q "_best.pt" {TRAIN} ||')


def test_el_parche_de_val_set_hrs_cambia_la_linea_y_se_puede_repetir(tmp_path, capsys):
    train = tmp_path / "train.py"
    train.write_text("def auto_train():\n    val_set_hrs = 11.3\n    x = 1\n", encoding="utf-8")
    # Solo el Python de la celda (los ! no corren aquí): los pasos de shell se simulan a mano.
    code = python_of(patch_cell()).replace('"/content/openwakeword/openwakeword/train.py"', repr(str(train)))
    code = code.replace("import torch_audiomentations, pathlib", "import pathlib").replace(
        'ta_dir = pathlib.Path(torch_audiomentations.__file__).parent', "")
    namespace = {"VALIDATION_SHARE": 0.5}

    with pytest.raises(AssertionError):             # sin los demás parches (shell), las comprobaciones ❌ fallan
        exec(code, namespace)

    first = capsys.readouterr().out
    assert "val_set_hrs: 1 reemplazo(s)" in first and "✅ f\"val_set_hrs" not in first
    assert "✅ val_set_hrs = 5.65" in first and "❌ generate_samples = None" in first
    assert "    val_set_hrs = 5.65\n" in train.read_text(encoding="utf-8")

    with pytest.raises(AssertionError):
        exec(code, namespace)

    assert "val_set_hrs: 0 reemplazo(s)" in capsys.readouterr().out
    assert train.read_text(encoding="utf-8").count("val_set_hrs = 5.65") == 1


def test_v0_4_usa_otras_caracteristicas_y_mas_copias_de_negativos():
    nb = notebook()
    text = "".join("".join(cell["source"]) for cell in nb["cells"])
    values = config_of(nb)

    # Con las etiquetas por defecto nada cambia respecto de v0.3; v0.4 se pide cambiando DATASET.
    assert values["DATASET"] == "v0.3" and values["MINE_COPIES_NEGATIVE"] == 20
    assert 'SHARED = DRIVE / ("caracteristicas" if DATASET == "v0.3" else f"caracteristicas_{DATASET}")' in text
    assert 'copies=MINE_COPIES if kind == "positivos" else MINE_COPIES_NEGATIVE' in text
    assert '"dataset": DATASET' in text
