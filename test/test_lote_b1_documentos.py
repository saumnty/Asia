"""Lote b1 · punto 3: crear un Excel, Word, Markdown o YAML pregunta siempre «¿Creo…?» (aunque la carpeta sea la de trabajo) y
«crea un YAML con 2 claves» crea el archivo de verdad."""
import json
from types import SimpleNamespace

import pytest

from core.permissions import PermissionEngine
from core.x2 import cableado, documentos

ON = {"asia_2_x": True}
FILAS = {"filas": [["Fruta", "Precio"], ["Manzana", 25]]}
BLOQUES = {"bloques": [["parrafo", "Hola."]]}
DATOS = {"datos": {"nombre": "Asia", "version": 2}}


class Modelo:
    def __init__(self, respuesta):
        self.respuesta, self.llamadas = respuesta, 0

    def __call__(self, prompt):
        self.llamadas += 1
        return json.dumps(self.respuesta)


def cerebro(tmp_path, modelo, ask):
    engine = PermissionEngine(folders=[tmp_path])          # documentos/ queda DENTRO de la carpeta de trabajo: el motor no preguntaría
    return SimpleNamespace(settings=ON, chat_local_2x=modelo, sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                           correr_con_permisos=lambda nombre, fn: fn(ask))


@pytest.fixture(autouse=True)
def carpeta(tmp_path, monkeypatch):
    monkeypatch.setattr(documentos, "CARPETA", tmp_path / "documentos")


@pytest.mark.parametrize("pedido,respuesta,pregunta,extension", [
    ("crea un Excel con 1 fruta y su precio", FILAS, "Excel", ".xlsx"),
    ("crea un Word con un saludo", BLOQUES, "Word", ".docx"),
    ("crea un documento en markdown con un saludo", BLOQUES, "Markdown", ".md"),
    ("crea un YAML con 2 claves", DATOS, "YAML", ".yaml"),
])
def test_pregunta_antes_de_crear_y_con_tu_si_lo_crea(tmp_path, pedido, respuesta, pregunta, extension):
    pytest.importorskip("openpyxl") if extension == ".xlsx" else pytest.importorskip("docx") if extension == ".docx" else None
    preguntas = []
    modelo = Modelo(respuesta)

    def ask(p, d):
        preguntas.append(p)
        assert modelo.llamadas == 0                         # se pregunta ANTES de llamar al modelo
        return "sí", "texto"

    texto = cableado.documento(cerebro(tmp_path, modelo, ask), pedido)
    assert len(preguntas) == 1 and preguntas[0].startswith(f"¿Creo un archivo {pregunta} nuevo con")
    assert texto.startswith("Listo: creé") and list((tmp_path / "documentos").glob("*" + extension))


def test_sin_tu_si_no_se_llama_al_modelo_ni_se_crea_nada(tmp_path):
    modelo = Modelo(DATOS)

    for ask in (lambda p, d: ("no", "texto"), None):
        texto = cableado.documento(cerebro(tmp_path, modelo, ask), "crea un YAML con 2 claves")
        assert texto.startswith("No") and "No creé ningún YAML" in texto

    assert modelo.llamadas == 0 and not (tmp_path / "documentos").exists()


def test_crea_un_yaml_con_2_claves_se_reconoce_y_el_archivo_trae_las_claves(tmp_path):
    import yaml

    assert documentos.entender("crea un YAML con 2 claves").formato == "yaml"
    assert documentos.entender("haz un archivo yml con mi configuración").formato == "yaml"
    cableado.documento(cerebro(tmp_path, Modelo(DATOS), lambda p, d: ("sí", "texto")), "crea un YAML con 2 claves")
    [archivo] = list((tmp_path / "documentos").glob("*.yaml"))
    assert yaml.safe_load(archivo.read_text(encoding="utf-8")) == {"nombre": "Asia", "version": 2}


def test_un_yaml_sin_datos_o_con_una_lista_no_se_guarda(tmp_path):
    for malo in ({"datos": {}}, {"datos": ["a", "b"]}, {"filas": [["a"]]}):
        texto = cableado.documento(cerebro(tmp_path, Modelo(malo), lambda p, d: ("sí", "texto")), "crea un YAML con 2 claves")
        assert "No creé" in texto

    assert not (tmp_path / "documentos").exists() or not list((tmp_path / "documentos").iterdir())
