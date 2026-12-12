"""El cuaderno de Colab de la voz propia (sin Colab, sin audios): válido, compila y cumple lo pedido."""
import ast
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_colab_oye_asia import python_of  # noqa: E402

NOTEBOOK = Path(__file__).parent / "manual" / "colab" / "entrenar_voz_propia.ipynb"


def notebook():
    return json.loads(NOTEBOOK.read_text(encoding="utf-8"))


def code_cells():
    return [cell for cell in notebook()["cells"] if cell["cell_type"] == "code"]


def all_code() -> str:
    return "\n".join("".join(cell["source"]) for cell in code_cells())


def test_es_un_cuaderno_valido_y_compila():
    data = notebook()

    assert data["nbformat"] == 4 and data["metadata"]["accelerator"] == "GPU"

    for number, cell in enumerate(data["cells"]):
        assert cell["cell_type"] in ("markdown", "code") and isinstance(cell["source"], list)

        if cell["cell_type"] == "code":
            assert cell["outputs"] == [] and cell["execution_count"] is None
            compile(python_of(cell), f"celda {number}", "exec")


def test_la_configuracion_va_primero():
    values = {}

    for node in ast.parse(python_of(code_cells()[0])).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            try:
                values[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass

    assert values["BASE"] == "ald" and values["BATCH_SIZE"] == 16 and values["ESPEAK_VOICE"] == "es-419"
    assert set(values["BASES"]) == {"ald", "sharvard"}
    assert values["BASES"]["ald"]["path"] == "es_MX/ald/medium" and values["BASES"]["sharvard"]["path"] == "es_ES/sharvard/medium"
    assert all(len(base["sha256"]) == 64 for base in values["BASES"].values())
    assert values["DATASET_ZIP"].endswith("_22050.zip")


def test_checkpoints_en_drive_y_se_puede_reanudar():
    text = all_code()

    assert "drive.mount" in text and "/checkpoints" in text
    assert "--ckpt_path" in text and "--model.warmstart_ckpt" in text
    assert "os.replace" in text  # la copia a Drive es atómica


def test_exporta_a_onnx_con_su_json():
    text = all_code()

    assert "piper.train.export_onnx" in text and ".onnx.json" in text and "--output-file" in text


def test_borra_los_audios_de_drive_al_terminar():
    last = "".join(code_cells()[-1]["source"])

    assert "DELETE_AUDIO" in last and "rmtree" in last and "entrada" in last
    assert "Papelera" in "".join(notebook()["cells"][-2]["source"])


def test_las_instalaciones_solo_van_dentro_del_cuaderno():
    # Todo pip/apt va como línea de shell de Colab (!): nunca se ejecuta en el PC.
    installs = [line.strip() for line in all_code().splitlines() if "pip install" in line or "apt-get" in line]

    assert len(installs) >= 2 and all(line.startswith("!") for line in installs)


def test_no_lleva_datos_ni_claves():
    raw = NOTEBOOK.read_text(encoding="utf-8")

    for forbidden in ("GEMINI", "api_key", "AIza", "AsiaVoz"):
        assert forbidden not in raw


# --- Modo humo ------------------------------------------------------------------------

def verdicts():
    """Las funciones puras de la sección 4b, ejecutadas aquí sin Colab."""
    import os

    cell = next(c for c in code_cells() if "def judge_max_time" in "".join(c["source"]))
    namespace = {"os": os}
    exec(compile(python_of(cell), "veredictos", "exec"), namespace)
    return namespace


def config_values():
    values = {}

    for node in ast.parse(python_of(code_cells()[0])).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            try:
                values[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass

    return values


def test_el_modo_humo_se_activa_con_una_variable_al_inicio():
    values = config_values()

    assert values["SMOKE"] is False and values["SMOKE_PHRASES"] == 20 and values["SMOKE_MAX_TIME"] == "00:00:03:00"
    assert "lines[:SMOKE_PHRASES]" in all_code()


def test_los_segundos_de_max_time():
    v = verdicts()

    assert v["seconds_of"]("00:00:03:00") == 180 and v["seconds_of"]("00:03:30:00") == 12600 and v["seconds_of"]("01:00:00:00") == 86400


def test_a_max_time_se_respeta():
    judge = verdicts()["judge_max_time"]

    assert judge(0, 200, False, 180, 240)[0]
    assert not judge(0, 200, True, 180, 240)[0]    # hubo que matarlo
    assert not judge(1, 200, False, 180, 240)[0]   # falló
    assert not judge(0, 20, False, 180, 240)[0]    # paró antes: no fue por max_time
    assert not judge(0, 600, False, 180, 240)[0]   # tardó demasiado


def test_b_reanudar_sigue_contando_y_no_empieza_de_cero():
    judge = verdicts()["judge_resume"]
    before = {"epoch": 40, "global_step": 80}

    assert judge(0, before, {"epoch": 42, "global_step": 84})[0]
    assert not judge(0, before, {"epoch": 1, "global_step": 2})[0]    # empezó de cero
    assert not judge(0, before, before)[0]                            # no avanzó
    assert not judge(0, None, None)[0]                                # no había checkpoint
    assert not judge(1, before, {"epoch": 42, "global_step": 84})[0]  # falló


def write_wav(path, seconds, level):
    import math
    import struct
    import wave

    rate = 22050
    with wave.open(str(path), "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(rate)
        clip.writeframes(b"".join(struct.pack("<h", int(level * 32767 * math.sin(2 * math.pi * 220 * i / rate)))
                                  for i in range(int(seconds * rate))))


def test_c_exporta_y_sintetiza_una_frase_que_suena(tmp_path):
    judge = verdicts()["judge_synth"]
    good, silent, short = tmp_path / "bien.wav", tmp_path / "silencio.wav", tmp_path / "corta.wav"
    write_wav(good, 1.0, 0.3)
    write_wav(silent, 1.0, 0.0)
    write_wav(short, 0.2, 0.3)

    assert judge(True, True, str(good))[0]
    assert not judge(False, False, str(good))[0]                   # no se exportó
    assert not judge(True, False, str(good))[0]                    # no se sintetizó
    assert not judge(True, True, str(tmp_path / "nada.wav"))[0]    # no hay audio
    assert not judge(True, True, str(silent))[0] and not judge(True, True, str(short))[0]


def test_cada_punto_imprime_check_o_cruz():
    text = all_code()

    assert "✅" in text and "❌" in text and text.count("show(judge_") == 3
    assert "(a)" in text and "(b)" in text and "(c)" in text


def test_el_modo_humo_no_toca_lo_real():
    text = all_code()

    # Rutas propias para los checkpoints, los registros y la voz de la prueba.
    assert "checkpoints_humo" in text and 'LOGS = f"{LOCAL}/humo"' in text and 'ONNX = f"{LOCAL}/humo/' in text
    # Reanuda con --ckpt_path desde el last.ckpt de Drive, y en la primera vuelta no.
    assert "run_training(100000, SMOKE_MAX_TIME, False" in text and 'run_training(before["epoch"] + 2, "00:00:10:00", True' in text
    # En humo, el borrado solo quita lo suyo (y no el zip de entrada).
    last = "".join(code_cells()[-1]["source"])
    smoke_branch = last[last.index("if SMOKE:"):last.index("elif DELETE_AUDIO")]
    assert "entrada" not in smoke_branch.replace("el zip de entrada", "") and "humo" in smoke_branch
    # El entrenamiento real no corre en modo humo.
    assert "if SMOKE:" in text and "run_training(MAX_EPOCHS, SESSION_MAX_TIME" in text


# --- Los 8 arreglos (12-dic) ------------------------------------------------------------

def functions(**namespace):
    """Las funciones del cuaderno, sin ejecutar ninguna celda (ni Colab, ni descargas)."""
    nodes = [node for cell in code_cells() for node in ast.parse(python_of(cell)).body if isinstance(node, ast.FunctionDef)]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "funciones", "exec"), namespace)
    return namespace


def test_checkpoint_de_base_a_medias_se_borra_y_se_baja_otra_vez(tmp_path):
    import hashlib
    import os

    path = tmp_path / "base.ckpt"
    base_ok = functions(os=os, hashlib=hashlib, info={"sha256": hashlib.sha256(b"PK entero").hexdigest()})["base_ok"]

    assert not base_ok(str(path))
    path.write_bytes(b"PK ent")
    assert not base_ok(str(path))
    path.write_bytes(b"<html>")
    assert not base_ok(str(path))
    path.write_bytes(b"PK entero")
    assert base_ok(str(path))
    assert "os.remove(leftover)" in all_code() and ".aria2" in all_code()


def test_se_comprueba_espeakbridge_antes_de_entrenar():
    assert "from piper import espeakbridge" in all_code() and "assert espeakbridge_ok()" in all_code()


def test_max_time_cuenta_solo_esta_sesion_al_reanudar():
    v = functions()

    assert v["elapsed_in"]({"callbacks": {"Timer": {"time_elapsed": {"train": 12600.5}}}}) == 12600.5
    assert v["elapsed_in"]({}) == 0 and v["elapsed_in"]({"callbacks": {"ModelCheckpoint": {}}}) == 0
    assert v["format_max_time"](12600 + v["to_seconds"]("00:03:30:00")) == "00:07:00:00"
    assert v["format_max_time"](90061) == "01:01:01:01"


def test_se_copia_a_drive_mientras_se_entrena():
    text = all_code()

    assert "threading.Thread(target=keep_syncing" in text and 'PYTHONUNBUFFERED="1"' in text
    assert "except OSError" in text


def test_ejecutar_todas_no_borra_los_audios():
    assert "DELETE_AUDIO = False" in "".join(code_cells()[-1]["source"])
    assert "test -d /content/piper1-gpl ||" in all_code()


def test_guarda_la_copia_con_mejor_val_mos(tmp_path):
    import os
    import re
    import shutil

    last = tmp_path / "last.ckpt"
    v = functions(os=os, re=re, shutil=shutil)
    v["newest_last"] = lambda: str(last)

    assert v["val_mos_in"]("Epoch 3: val_mos=1.5, val_mos=2.191") == 2.191 and v["val_mos_in"]("loss=3") is None

    for content, score in (("uno", 2.0), ("peor", 1.5), ("sin dato", None), ("mejor", 2.4)):
        last.write_text(content, encoding="utf-8")
        v["keep_best"](score, str(tmp_path))

    assert (tmp_path / "mejor.ckpt").read_text(encoding="utf-8") == "mejor"
    assert (tmp_path / "mejor_val_mos.txt").read_text(encoding="utf-8") == "2.400"


class Peso:
    def __init__(self, value, shape=(1,), decimal=True):
        self.value, self.shape, self.decimal = value, shape, decimal

    def is_floating_point(self):
        return self.decimal

    def __mul__(self, factor):
        return Peso(self.value * factor, self.shape)

    def __add__(self, other):
        return Peso(self.value + other.value, self.shape)


def test_la_mezcla_solo_toca_pesos_compatibles():
    mix = functions()["mix_state"]
    trained = {"a": Peso(10), "forma": Peso(10, (2,)), "entero": Peso(10, decimal=False), "nuevo": Peso(10)}
    base = {"a": Peso(0), "forma": Peso(0), "entero": Peso(0)}
    mixed = mix(base, trained, 0.7)

    assert mixed["a"].value == 7
    assert [mixed[k] for k in ("forma", "entero", "nuevo")] == [trained[k] for k in ("forma", "entero", "nuevo")]
    assert "A · tu voz sola" in all_code() and "B · mezcla" in all_code()


def test_la_voz_exportada_sale_con_la_inferencia_elegida(tmp_path):
    values = config_values()["INFERENCE"]
    assert values == {"noise_scale": 0.5, "length_scale": 1.35, "noise_w": 0.6}

    config = tmp_path / "voz.onnx.json"
    config.write_text(json.dumps({"inference": {"noise_scale": 0.667, "length_scale": 1}, "audio": {"sample_rate": 22050}}))
    functions(json=json)["set_inference"](str(config), values)
    data = json.loads(config.read_text(encoding="utf-8"))

    assert data["inference"] == values and data["audio"] == {"sample_rate": 22050}
    assert "set_inference(CONFIG, INFERENCE)" in all_code()
