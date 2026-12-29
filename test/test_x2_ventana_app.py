"""/escritorio en ventana propia: modo app de Edge o Chrome; sin ellos, el navegador. Nada se lanza de verdad."""
import os

from core.permissions import PermissionEngine
from core.x2 import escritorio as es, ventana_app as va
from test_x2_escritorio import Brain, si

URL = "http://127.0.0.1:8765/#codigo=ABCD2345"


def test_busca_edge_antes_que_chrome(tmp_path):
    entorno = {"ProgramFiles": str(tmp_path / "pf"), "ProgramFiles(x86)": str(tmp_path / "x86")}
    chrome = os.path.join(entorno["ProgramFiles"], *va.CANDIDATOS[1])
    edge = os.path.join(entorno["ProgramFiles(x86)"], *va.CANDIDATOS[0])

    for ruta in (chrome, edge):
        os.makedirs(os.path.dirname(ruta))
        open(ruta, "w").close()

    assert va.buscar(entorno) == edge
    os.remove(edge)
    assert va.buscar(entorno) == chrome
    os.remove(chrome)
    assert va.buscar(entorno) is None and va.buscar({}) is None


def test_con_edge_abre_en_modo_app_y_sin_nada_usa_el_navegador():
    lanzado, abierto = [], []
    navegador = lambda u: abierto.append(u) or True
    assert va.abrir(URL, encontrar=lambda: "msedge.exe", lanzar=lanzado.append, navegador=navegador) == "ventana"
    assert lanzado == [["msedge.exe", f"--app={URL}"]] and not abierto
    assert va.abrir(URL, encontrar=lambda: None, lanzar=lanzado.append, navegador=navegador) == "navegador"
    assert abierto == [URL] and len(lanzado) == 1


def test_si_no_arranca_cae_al_navegador_y_si_tampoco_lo_dice():
    def falla(orden):
        raise OSError("no arranca")

    assert va.abrir(URL, encontrar=lambda: "msedge.exe", lanzar=falla, navegador=lambda u: True) == "navegador"
    assert va.abrir(URL, encontrar=lambda: "msedge.exe", lanzar=falla, navegador=lambda u: False) == ""


def test_escritorio_dice_donde_se_abrio(tmp_path):
    b = Brain(tmp_path)
    b.abrir_navegador_2x = lambda url: "ventana"
    assert "su propia ventana" in es.comando_escritorio(b, "", PermissionEngine(folders=[tmp_path]), si)
