"""2.x: «crea un Excel con…» en la charla. Modelo simulado, carpetas temporales; no toca data/ ni Ollama."""
import json
from types import SimpleNamespace

import pytest

from core.permissions import PermissionEngine
from core.x2 import cableado, documentos

ON = {"asia_2_x": True}
FRUTAS = {"nombre": "Frutas y precios", "filas": [["Fruta", "Precio"], ["Manzana", 25], ["Pera", 30], ["Uva", 60]]}
CARTA = {"nombre": "carta_de_aviso", "bloques": [["titulo", 1, "Aviso"], ["parrafo", "Hola."], ["lista", ["uno", "dos"]],
                                                  ["tabla", [["A", "B"], ["1", "2"]]]]}


def si(p, d):
    return "sí", "texto"


def hay(modulo):
    try:
        __import__(modulo)
        return True
    except ImportError:
        return False


class Modelo:
    def __init__(self, *respuestas):
        self.respuestas, self.prompts = list(respuestas), []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        r = self.respuestas.pop(0) if len(self.respuestas) > 1 else self.respuestas[0]
        return r if isinstance(r, str) else json.dumps(r)


def cerebro(tmp_path, modelo, ask=si, settings=ON):
    engine = PermissionEngine(folders=[tmp_path])
    return SimpleNamespace(settings=settings, chat_local_2x=modelo,
                           sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                           correr_con_permisos=lambda nombre, fn: fn(ask))


@pytest.fixture(autouse=True)
def carpeta(tmp_path, monkeypatch):
    monkeypatch.setattr(documentos, "CARPETA", tmp_path / "documentos")


@pytest.mark.parametrize("texto,formato", [
    ("crea un Excel con 3 frutas y sus precios", "xlsx"), ("Crea un Word con una carta de aviso", "docx"),
    ("hazme una hoja de cálculo con mis gastos", "xlsx"), ("genera un csv con 5 países", "csv"),
    ("prepara un archivo nuevo de Excel con la lista", "xlsx"), ("crea un documento en markdown con mis notas", "markdown"),
])
def test_reconoce_el_pedido(texto, formato):
    assert documentos.entender(texto).formato == formato


@pytest.mark.parametrize("texto", ["abre el Excel", "¿qué es un CSV?", "haz un resumen del Word", "corrige el Excel",
                                   "crea una app", "/debate crea un Excel", "crea el plan de la semana", "", None])
def test_lo_demas_no_es_un_pedido(texto):
    assert documentos.entender(texto) is None


def test_el_nombre_lo_limpia_el_codigo_y_nunca_es_una_ruta():
    assert documentos.nombre_seguro("Frutas y Precios ñandú", "x") == "frutas_y_precios_nandu"
    assert documentos.nombre_seguro("..\\..\\Windows\\system32\\x", "x") == "windows_system32_x"
    assert documentos.nombre_seguro("", "documento") == documentos.nombre_seguro("///", "documento") == "documento"


@pytest.mark.skipif(not hay("openpyxl"), reason="sin openpyxl")
def test_crea_el_excel_en_la_carpeta_y_dice_donde(tmp_path):
    import openpyxl

    modelo = Modelo(FRUTAS)
    respuesta = cableado.documento(cerebro(tmp_path, modelo), "crea un Excel con 3 frutas y sus precios")

    archivo = tmp_path / "documentos" / "3_frutas_y_sus_precios.xlsx"
    assert "Lista" in respuesta and "3_frutas_y_sus_precios.xlsx" in respuesta and archivo.exists()
    hoja = openpyxl.load_workbook(archivo).active
    assert [[c.value for c in f] for f in hoja.iter_rows()] == FRUTAS["filas"]
    assert "3 frutas" in modelo.prompts[0]                       # el modelo ve el pedido


@pytest.mark.skipif(not hay("docx"), reason="sin python-docx")
def test_crea_el_word(tmp_path):
    import docx

    respuesta = cableado.documento(cerebro(tmp_path, Modelo(CARTA)), "crea un Word con una carta de aviso")

    documento = docx.Document(tmp_path / "documentos" / "carta_de_aviso.docx")
    assert "Lista" in respuesta and "Hola." in [p.text for p in documento.paragraphs]
    assert documento.tables[0].cell(1, 1).text == "2"


def test_csv_y_markdown(tmp_path):
    cableado.documento(cerebro(tmp_path, Modelo(FRUTAS)), "genera un csv con frutas")
    cableado.documento(cerebro(tmp_path, Modelo(CARTA)), "crea un documento en markdown con un aviso")

    assert "Manzana" in (tmp_path / "documentos" / "frutas.csv").read_text(encoding="utf-8-sig")
    assert "# Aviso" in (tmp_path / "documentos" / "aviso.md").read_text(encoding="utf-8")


def test_nunca_pisa_lo_que_ya_hay(tmp_path):
    carpeta = tmp_path / "documentos"
    carpeta.mkdir()
    (carpeta / "frutas.csv").write_text("MIO", encoding="utf-8")
    (carpeta / "frutas_2.csv").write_text("MIO2", encoding="utf-8")

    respuesta = cableado.documento(cerebro(tmp_path, Modelo(FRUTAS)), "genera un csv con frutas")

    assert (carpeta / "frutas.csv").read_text(encoding="utf-8") == "MIO"
    assert (carpeta / "frutas_2.csv").read_text(encoding="utf-8") == "MIO2"
    assert (carpeta / "frutas_3.csv").exists() and "frutas_3.csv" in respuesta


def test_el_modelo_no_elige_la_carpeta(tmp_path):
    mal = {**FRUTAS, "nombre": "../../fuera", "ruta": str(tmp_path / "otra" / "x.csv")}
    cableado.documento(cerebro(tmp_path, Modelo(mal)), "genera un csv")

    assert [p.name for p in (tmp_path / "documentos").iterdir()] == ["fuera.csv"]
    assert not (tmp_path / "otra").exists() and not (tmp_path.parent / "fuera.csv").exists()


def test_una_formula_sale_como_texto(tmp_path):
    peligro = {"nombre": "x", "filas": [["a"], ["=HYPERLINK(\"http://malo\",\"clic\")"]]}
    cableado.documento(cerebro(tmp_path, Modelo(peligro)), "genera un csv")

    assert "'=HYPERLINK" in (tmp_path / "documentos" / "x.csv").read_text(encoding="utf-8-sig")


def test_si_el_motor_pregunta_y_dices_no_no_se_crea_nada(tmp_path):
    # Una carpeta fuera de la de trabajo: el motor pregunta antes de crear.
    afuera = tmp_path.parent / (tmp_path.name + "_afuera")
    brain = cerebro(tmp_path, Modelo(FRUTAS), ask=lambda p, d: ("no", "texto"))

    respuesta = documentos.crear(brain, documentos.entender("genera un csv con frutas"),
                                 brain.sesion_permisos().motor(), lambda p, d: ("no", "texto"), carpeta=afuera)

    assert respuesta.startswith("No") and "No creé" in respuesta and not list(afuera.glob("*"))


def test_si_el_modelo_devuelve_basura_reintenta_una_vez_y_no_crea_nada(tmp_path):
    modelo = Modelo("no sé", "tampoco", "otra vez")
    respuesta = cableado.documento(cerebro(tmp_path, modelo), "genera un csv con frutas")

    assert respuesta == documentos.CONTENIDO_MALO.format(formato="CSV") and len(modelo.prompts) == 2
    assert not (tmp_path / "documentos").exists() or not list((tmp_path / "documentos").iterdir())


def test_el_reintento_arregla_un_json_malo(tmp_path):
    modelo = Modelo({"nombre": "x", "filas": "no es una lista"}, FRUTAS)

    assert "Lista" in cableado.documento(cerebro(tmp_path, modelo), "genera un csv con frutas")
    assert "no sirvió" in modelo.prompts[1]


def test_si_ollama_falla_lo_dice_sin_datos(tmp_path):
    def roto(prompt):
        raise ConnectionError("http://secreto:11434 caído")

    respuesta = cableado.documento(cerebro(tmp_path, roto), "genera un csv con frutas")

    assert "ConnectionError" in respuesta and "secreto" not in respuesta


def test_sin_la_libreria_lo_dice_y_no_instala(tmp_path, monkeypatch):
    import builtins

    real = builtins.__import__
    monkeypatch.setattr(builtins, "__import__",
                        lambda n, *a, **k: (_ for _ in ()).throw(ImportError(n)) if n == "openpyxl" else real(n, *a, **k))

    respuesta = cableado.documento(cerebro(tmp_path, Modelo(FRUTAS)), "crea un Excel con frutas")

    assert "openpyxl" in respuesta and "no lo instalo" in respuesta


def test_sin_el_flag_o_con_otro_mensaje_no_responde(tmp_path):
    assert cableado.documento(cerebro(tmp_path, Modelo(FRUTAS), settings={}), "crea un Excel con frutas") is None
    assert cableado.documento(cerebro(tmp_path, Modelo(FRUTAS)), "hola") is None


def test_desde_brain_la_charla_ya_no_dice_que_no_puede(tmp_path):
    from test_ayuda_2x import brain

    b = brain(asia_2_x=True)
    b.chat_local_2x = Modelo(FRUTAS)
    b.permisos_interactivos = True
    respuesta = b.process("crea un csv con 3 frutas y sus precios")

    assert respuesta.startswith("¿Creo un archivo CSV nuevo con")          # pregunta siempre antes de crear; aún no hay archivo
    assert not (tmp_path / "documentos").exists() or not list((tmp_path / "documentos").iterdir())
    respuesta = b.process("sí")

    if respuesta == "¿Creo 3_frutas_y_sus_precios.csv? s/N":                # fuera de la carpeta de trabajo el motor pregunta una segunda vez
        respuesta = b.process("sí")

    assert respuesta.startswith("Lista: creé 3_frutas_y_sus_precios.csv")
    assert "Manzana" in (tmp_path / "documentos" / "3_frutas_y_sus_precios.csv").read_text(encoding="utf-8-sig")


@pytest.mark.parametrize("texto", ["¿Cómo creo un Excel con macros?", "dime cómo crear un csv en python",
                                   "haz que el excel se abra", "escribe en el Word del informe que ya tengo"])
def test_preguntas_y_ordenes_sobre_archivos_existentes_no_crean_nada(texto):
    assert documentos.entender(texto) is None


def test_crea_un_excel_con_gastos_del_mes_si_es_un_pedido():
    assert documentos.entender("crea un Excel con mis gastos del mes").formato == "xlsx"


def test_markdown_exige_lista_y_los_nombres_reservados_se_cambian():
    with pytest.raises(documentos.escritores.ErrorEscritor):
        documentos.contenido_de("markdown", {"bloques": "![](http://malo/x.png)"})

    assert documentos.nombre_seguro("nul", "documento") == "documento" == documentos.nombre_seguro("COM1", "documento")


@pytest.mark.skipif(not hay("docx"), reason="sin python-docx")
def test_word_con_el_nombre_del_pedido_sin_titulo_de_plantilla_y_con_el_contexto_de_asia(tmp_path):
    import docx

    # Lo que hizo el modelo en la prueba real: copió el nombre del ejemplo y dejó «Título» tal cual.
    mal = {"nombre": "carta_de_aviso", "bloques": [["titulo", 1, "Título"], ["parrafo", "Asia es mi asistente local."]]}
    modelo = Modelo(mal)
    respuesta = cableado.documento(cerebro(tmp_path, modelo), "crea un Word con un párrafo sobre Asia")

    documento = docx.Document(tmp_path / "documentos" / "parrafo_sobre_asia.docx")
    assert "parrafo_sobre_asia.docx" in respuesta and not (tmp_path / "documentos" / "carta_de_aviso.docx").exists()
    assert [p.text for p in documento.paragraphs if p.text] == ["Asia es mi asistente local."]
    assert "No es el continente" in modelo.prompts[0]
    assert "carta_de_aviso" not in modelo.prompts[0] and '"Título"' not in modelo.prompts[0]


def test_titulos_genericos_se_quitan_pero_uno_real_se_queda():
    bloques = [["titulo", 1, "Título"], ["titulo", 2, " titulo: "], ["titulo", 1, "Riego"], ["parrafo", "Título"]]

    assert documentos.contenido_de("markdown", {"bloques": bloques}) == [["titulo", 1, "Riego"], ["parrafo", "Título"]]


@pytest.mark.parametrize("texto,nombre", [("crea un Word con un párrafo sobre Asia", "parrafo_sobre_asia"),
                                          ("hazme una hoja de cálculo con mis gastos", "mis_gastos"),
                                          ("crea un Word", "")])
def test_el_nombre_sale_del_pedido(texto, nombre):
    assert documentos.entender(texto).nombre == nombre


def test_la_carpeta_de_documentos_creados_esta_en_gitignore():
    from pathlib import Path

    raiz = Path(__file__).resolve().parent.parent
    assert "data/documentos/" in (raiz / ".gitignore").read_text(encoding="utf-8").splitlines()
