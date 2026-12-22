"""Escritores de formatos (2.x): texto, Markdown, YAML, JSON, CSV y DXF mínimo. Nunca sobrescriben sin sha256 y confirmación."""
import csv
import hashlib
import json
from types import SimpleNamespace

import pytest
import yaml

from core.permissions import PermissionEngine
from core.permissions.rules import Rule
from core.x2 import escritores as es

ON = SimpleNamespace(get=lambda clave, defecto=None: True if clave == "asia_2_x" else defecto)
OFF = SimpleNamespace(get=lambda clave, defecto=None: defecto)


def si(pregunta, detalle):
    return ("sí", "texto")


def huella(ruta):
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


@pytest.fixture
def engine(tmp_path):
    return PermissionEngine(folders=[tmp_path])


def test_los_formatos_se_crean_y_se_vuelven_a_leer(tmp_path, engine):
    casos = {"a.txt": ("texto", "hola ñ\n"), "a.json": ("json", {"k": [1, "dos"]}),
             "a.csv": ("csv", [["n", "nota"], [1, "a, b"]]),
             "a.dxf": ("dxf", [("linea", 0, 0, 10, 5), ("circulo", 1, 1, 2), ("texto", 0, 0, 2.5, "Planta ñ")])}

    for nombre, (formato, contenido) in casos.items():
        r = es.escribir(ON, engine, tmp_path / nombre, formato, contenido)
        assert r.ok and r.sha256 == huella(tmp_path / nombre), r.mensaje

    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "hola ñ\n"
    assert json.loads((tmp_path / "a.json").read_text(encoding="utf-8")) == {"k": [1, "dos"]}
    with open(tmp_path / "a.csv", encoding="utf-8-sig", newline="") as f:
        assert list(csv.reader(f)) == [["n", "nota"], ["1", "a, b"]]


def test_el_dxf_va_en_pares_y_con_el_texto_en_ascii():
    lineas = es.a_dxf([("linea", 0, 0, 1, 1), ("texto", 0, 0, 1, "año\n0\nEOF")]).decode("ascii").splitlines()

    assert len(lineas) % 2 == 0 and all(c.strip().isdigit() for c in lineas[::2])
    assert lineas[:4] == ["0", "SECTION", "2", "ENTITIES"] and lineas[-2:] == ["0", "EOF"]
    assert "a\\U+00F1o 0 EOF" in lineas                       # el salto de línea no crea entidades


@pytest.mark.parametrize("malas", [[("linea", 0, 0, 1)], [("circulo", 0, 0, -1)], [("arco", 1)], [()],
                                   [("linea", 0, 0, float("nan"), 1)], [("linea", 0, 0, "1", 1)], "x"])
def test_dxf_rechaza_lo_que_no_es_valido(malas):
    with pytest.raises(es.ErrorEscritor):
        es.a_dxf(malas)


def test_csv_no_deja_formulas():
    texto = es.a_csv([["=1+1", "+x", "@y", "-z", -3, "normal"]]).decode("utf-8-sig")
    assert texto == "'=1+1,'+x,'@y,'-z,-3,normal\r\n"


def test_nunca_sobrescribe_sin_sha256(tmp_path, engine):
    ruta = tmp_path / "a.txt"
    ruta.write_text("viejo", encoding="utf-8")

    for previo in (None, "0" * 64):
        r = es.escribir(ON, engine, ruta, "texto", "nuevo", si, sha256_previo=previo)
        assert not r.ok and r.sha256 == huella(ruta)

    assert ruta.read_text(encoding="utf-8") == "viejo"


def test_con_sha256_pide_confirmacion_cada_vez(tmp_path, engine):
    ruta = tmp_path / "a.txt"
    ruta.write_text("viejo", encoding="utf-8")
    preguntas = []

    def ask(pregunta, detalle):
        preguntas.append(detalle)
        return ("sí en esta sesión", "texto")

    assert not es.escribir(ON, engine, ruta, "texto", "nuevo", None, huella(ruta)).ok
    assert es.escribir(ON, engine, ruta, "texto", "nuevo", ask, huella(ruta)).ok
    assert es.escribir(ON, engine, ruta, "texto", "otro", ask, huella(ruta)).ok
    assert ruta.read_text(encoding="utf-8") == "otro" and len(preguntas) == 2


def test_si_cambia_mientras_preguntaba_no_lo_toca(tmp_path, engine):
    ruta = tmp_path / "a.txt"
    ruta.write_text("viejo", encoding="utf-8")
    previo = huella(ruta)

    def ask(pregunta, detalle):
        ruta.write_text("de otro", encoding="utf-8")
        return ("sí", "texto")

    assert not es.escribir(ON, engine, ruta, "texto", "nuevo", ask, previo).ok
    assert ruta.read_text(encoding="utf-8") == "de otro"


def test_una_regla_prohibido_de_archivo_gana(tmp_path, engine):
    ruta = tmp_path / "a.txt"
    ruta.write_text("viejo", encoding="utf-8")
    engine.rules.append(Rule("no-a", "prohibido", herramienta="archivo", objetivo="a.txt"))

    assert not es.escribir(ON, engine, ruta, "texto", "nuevo", si, huella(ruta)).ok
    assert ruta.read_text(encoding="utf-8") == "viejo"


def test_flag_extension_tope_y_enlace(tmp_path, engine):
    assert not es.escribir(OFF, engine, tmp_path / "a.txt", "texto", "x").ok
    assert not es.escribir(ON, engine, tmp_path / "a.py", "texto", "x", si).ok
    assert not es.escribir(ON, engine, tmp_path / "a.json", "json", {"n": float("inf")}, si).ok
    assert not es.escribir(ON, engine, tmp_path / "g.txt", "texto", "a" * (es.MAX_BYTES + 1), si).ok
    assert list(tmp_path.iterdir()) == []

    real = tmp_path / "real.txt"
    real.write_text("viejo", encoding="utf-8")
    enlace = tmp_path / "enlace.txt"

    try:
        enlace.symlink_to(real)
    except OSError:
        pytest.skip("sin permiso para crear enlaces en esta máquina")

    assert not es.escribir(ON, engine, enlace, "texto", "nuevo", si, huella(real)).ok
    assert real.read_text(encoding="utf-8") == "viejo"


def test_yaml_se_vuelve_a_leer_y_no_construye_objetos(tmp_path, engine):
    dato = {"z": 1, "año": ["sí", "no", None], "a": {"ruta": "C:\\x"}}
    assert es.escribir(ON, engine, tmp_path / "a.yml", "yaml", dato).ok
    texto = (tmp_path / "a.yml").read_text(encoding="utf-8")

    assert yaml.safe_load(texto) == dato and texto.startswith("z: 1\naño:")
    r = es.escribir(ON, engine, tmp_path / "b.yaml", "yaml", {"f": print}, si)
    assert not r.ok and "YAML" in r.mensaje and not (tmp_path / "b.yaml").exists()


def test_markdown_por_bloques_no_deja_colar_formato(tmp_path, engine):
    bloques = [("titulo", 2, "Plan\n# otro"), ("parrafo", "# <script>x</script>"), ("lista", ["uno", "- dos"]),
               ("tabla", [["a", "b|c"], [1, None]]), ("codigo", "python", "x = '```'")]
    assert es.escribir(ON, engine, tmp_path / "a.md", "markdown", bloques).ok

    assert (tmp_path / "a.md").read_text(encoding="utf-8") == (
        "## Plan # otro\n\n\\# &lt;script>x&lt;/script>\n\n- uno\n- - dos\n\n"
        "| a | b\\|c |\n| --- | --- |\n| 1 |  |\n\n````python\nx = '```'\n````\n")

    for malos in ([("titulo", 9, "x")], [("tabla", [["a"], ["b", "c"]])], [("codigo", "a b", "x")], [("html", "x")], 3):
        with pytest.raises(es.ErrorEscritor):
            es.a_markdown(malos)


def test_la_codificacion_se_respeta_y_nunca_cambia_letras(tmp_path, engine):
    for codificacion in es.CODIFICACIONES:
        ruta = tmp_path / f"{codificacion}.txt"
        assert es.escribir(ON, engine, ruta, "texto", "año", codificacion=codificacion).ok
        assert ruta.read_bytes() == "año".encode(codificacion)

    for formato, contenido, codificacion in (("texto", "π", "cp1252"), ("json", {}, "cp1252"), ("texto", "x", "rot13")):
        ruta = tmp_path / f"no.{'json' if formato == 'json' else 'txt'}"
        assert not es.escribir(ON, engine, ruta, formato, contenido, si, codificacion=codificacion).ok
        assert not ruta.exists()


def test_los_nuevos_tampoco_sobrescriben_sin_sha256(tmp_path, engine):
    for nombre, formato, contenido in (("a.md", "markdown", "nuevo"), ("a.yaml", "yaml", {"n": 1})):
        ruta = tmp_path / nombre
        ruta.write_text("viejo", encoding="utf-8")
        assert not es.escribir(ON, engine, ruta, formato, contenido, si).ok
        assert ruta.read_text(encoding="utf-8") == "viejo"
        assert es.escribir(ON, engine, ruta, formato, contenido, si, huella(ruta)).ok


def _hay(modulo):
    try:
        __import__(modulo)
        return True
    except ImportError:
        return False


def test_xlsx_y_docx_sin_la_libreria_dicen_que_falta_y_no_instalan_nada(tmp_path, engine, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "openpyxl", None)
    monkeypatch.setitem(sys.modules, "docx", None)
    r = es.escribir(ON, engine, tmp_path / "a.xlsx", "xlsx", [["a", 1]], ask=si)
    assert not r.ok and "pip install openpyxl" in r.mensaje and not (tmp_path / "a.xlsx").exists()
    r = es.escribir(ON, engine, tmp_path / "a.docx", "docx", [("parrafo", "hola")], ask=si)
    assert not r.ok and "python-docx" in r.mensaje and not (tmp_path / "a.docx").exists()


def test_xlsx_y_docx_validan_antes_de_buscar_la_libreria():
    for malo in ("texto", [1, 2], [["x"] * 101], [[1]] * 5001):
        with pytest.raises(es.ErrorEscritor):
            es.a_xlsx(malo)

    with pytest.raises(es.ErrorEscritor):
        es.a_docx([("html", "<b>")])


@pytest.mark.skipif(not _hay("openpyxl"), reason="openpyxl no está instalado")
def test_xlsx_real_no_deja_formulas(tmp_path, engine):
    import openpyxl

    r = es.escribir(ON, engine, tmp_path / "a.xlsx", "xlsx", [["=1+1", "ok", 3]], ask=si)
    assert r.ok
    celdas = [c.value for c in openpyxl.load_workbook(tmp_path / "a.xlsx").active[1]]
    assert celdas == ["'=1+1", "ok", 3]


@pytest.mark.skipif(not _hay("docx"), reason="python-docx no está instalado")
def test_docx_real_se_vuelve_a_leer(tmp_path, engine):
    import docx

    r = es.escribir(ON, engine, tmp_path / "a.docx", "docx",
                            [("titulo", 1, "Hola"), ("parrafo", "texto"), ("lista", ["a", "b"])], ask=si)
    assert r.ok
    assert [p.text for p in docx.Document(tmp_path / "a.docx").paragraphs][:2] == ["Hola", "texto"]
