"""/modelos recomendar con hardware simulado: nada de nvidia-smi ni de red."""
import json
from types import SimpleNamespace

import pytest

from core import paths
from core.model_explorer import Hardware
from core.permissions import PermissionEngine
from core.x2 import cableado


class Ajustes:
    """Como SettingsManager: solo get()."""

    def __init__(self, datos):
        self.datos = datos

    def get(self, clave, defecto=None):
        return self.datos.get(clave, defecto)


def equipo(vram=4.0, ram=15.3, libre=1.7, fuente_vram="nvidia-smi"):
    return Hardware(ram, libre, vram, vram, "RTX falsa" if vram else None, 8, 16, False,
                    {"ram": "psutil", "vram": fuente_vram})


@pytest.fixture
def brain(tmp_path):
    engine = PermissionEngine(folders=[paths.CONFIG_DIR])
    brain = SimpleNamespace(settings={"asia_2_x": True}, sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                            correr_con_permisos=lambda nombre, fn: fn(None))
    defaults = json.loads((paths.CONFIG_DIR / "defaults.json").read_text(encoding="utf-8"))
    for clave in ("model_catalog", "model_explorer", "ollama_num_ctx", "ollama_model_options"):
        brain.settings[clave] = defaults.get(clave)
    brain.detectar_hardware, brain.disco_libre = equipo, 100.0
    brain.settings = Ajustes(brain.settings)
    return brain


def test_recomienda_con_tamanos_sin_verificar_y_avisa_de_la_ram_libre(brain):
    texto = cableado.comando(brain, "/modelos recomendar")

    assert "RTX falsa" in texto and "1.7 libre" in texto and "sin verificar" in texto
    assert "No descargué nada" in texto and texto.count(chr(10) + "- ") <= 8


def test_un_modelo_que_pide_mas_ram_que_la_libre_lo_dice(brain):
    brain.detectar_hardware = lambda: equipo(libre=0.1)

    assert "cierra programas" in cableado.comando(brain, "/modelos recomendar code")


def test_sin_gpu_degrada_con_aviso(brain):
    brain.detectar_hardware = lambda: equipo(vram=0.0, fuente_vram="ninguna")

    texto = cableado.comando(brain, "/modelos recomendar")

    assert "sin GPU NVIDIA" in texto and "no pude leer la GPU" in texto and "solo CPU" in texto


@pytest.mark.parametrize("orden", ["/modelos", "/modelos descargar", "/modelos recomendar video"])
def test_cualquier_otra_cosa_da_el_uso(brain, orden):
    assert cableado.comando(brain, orden).startswith("Uso: /modelos recomendar")


def test_sin_el_flag_no_responde(brain):
    brain.settings.datos["asia_2_x"] = False

    assert cableado.comando(brain, "/modelos recomendar") is None
