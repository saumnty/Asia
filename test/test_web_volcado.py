"""Volcado nuevo de la Wikipedia en español (F6): comprobación simulada, con permiso de red.

El índice es un HTML grabado; nada toca la red ni descarga nada de verdad.
"""
import json

import pytest

from core import paths
from core.permissions.engine import PermissionEngine
from core.web.transporte import ErrorTransporte, Transporte, TransporteGrabado
from core.web.volcado import (INDICE, Volcado, comprobar_volcado, descargar_volcado, edicion_de, variante_de,
                              volcados_en)

LISTADO = """<html><head><title>Index of /zim/wikipedia/</title></head><body><h1>Index of /zim/wikipedia/</h1><pre>
<a href="../">../</a>
<a href="wikipedia_en_all_maxi_2026-09.zim">wikipedia_en_all_maxi_2026-09.zim</a>      2026-09-20 03:11  118G
<a href="wikipedia_es_all_maxi_2026-06.zim">wikipedia_es_all_maxi_2026-06.zim</a>      2026-06-14 07:40   43G
<a href="wikipedia_es_all_maxi_2026-10.zim">wikipedia_es_all_maxi_2026-10.zim</a>      2026-10-12 09:02   45G
<a href="wikipedia_es_all_mini_2026-11.zim">wikipedia_es_all_mini_2026-11.zim</a>      2026-11-02 01:15  1.9G
<a href="wikipedia_es_all_nopic_2026-10.zim">wikipedia_es_all_nopic_2026-10.zim</a>     2026-10-13 11:30   17G
<a href="wikipedia_es_medicine_maxi_2026-10.zim">wikipedia_es_medicine_maxi_2026-10.zim</a> 2026-10-01 00:00  1.1G
</pre></body></html>"""
TABLA = """<table><tr><td><a href="wikipedia_es_all_maxi_2026-12.zim">wikipedia_es_all_maxi_2026-12.zim</a></td>
<td align="right">2026-12-09 10:00  </td><td align="right"> 46G</td></tr></table>"""
NUEVO = Volcado("wikipedia_es_all_maxi_2026-10.zim", INDICE + "wikipedia_es_all_maxi_2026-10.zim", "2026-10", "45G", "maxi")


def si(pregunta, detalle):
    return ("sí", "texto")


class Preguntas:
    def __init__(self, respuesta="sí"):
        self.respuesta, self.hechas = respuesta, []

    def __call__(self, pregunta, detalle):
        self.hechas.append((pregunta, detalle))
        return (self.respuesta, "texto")


@pytest.fixture
def engine(tmp_path):
    return PermissionEngine(folders=[tmp_path])


def bitacora():
    ruta = paths.PERMISSIONS_AUDIT_FILE
    return [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines()] if ruta.exists() else []


def test_volcados_del_indice():
    volcados = volcados_en(LISTADO)
    assert [(v.fecha, v.variante, v.tamano) for v in volcados] == [
        ("2026-06", "maxi", "43G"), ("2026-10", "maxi", "45G"), ("2026-10", "nopic", "17G"), ("2026-11", "mini", "1.9G")]
    assert volcados[1] == NUEVO
    assert [(v.fecha, v.tamano) for v in volcados_en(TABLA)] == [("2026-12", "46G")]
    assert volcados_en("") == [] and volcados_en("<a href='otra.zim'>otra.zim</a>") == []


def test_edicion_y_variante_del_instalado():
    assert edicion_de(r"D:\zim\wikipedia_es_all_maxi_2026-08.zim") == "2026-08" and edicion_de("2026-08") == "2026-08"
    assert edicion_de("2026-08-15") == "2026-08" and edicion_de("otra_cosa.zim") == "" and edicion_de("") == ""
    assert variante_de("wikipedia_es_all_nopic_2026-08.zim") == "nopic" and variante_de("2026-08") == ""


def test_hay_volcado_nuevo_con_fecha_y_tamano(engine):
    t, ask = TransporteGrabado({INDICE: LISTADO}), Preguntas()
    c = comprobar_volcado(engine, t, "wikipedia_es_all_maxi_2026-08.zim", ask=ask)
    assert c.ok and c.hay_nuevo and c.instalado == "2026-08" and c.disponible == NUEVO
    assert c.mensaje == ("Hay un volcado nuevo de la Wikipedia en español: 2026-10, 45G (instalado: 2026-08). "
                         "Descargarlo es otra pregunta.")
    assert ask.hechas == [("Esto no se puede deshacer. ¿Consulto download.kiwix.org?",
                           "Miraría si hay un volcado nuevo de la Wikipedia en español.")]
    assert t.urls() == [INDICE]                       # mirar no descarga nada
    registro = bitacora()[-1]
    assert (registro["herramienta"], registro["accion"], registro["nivel"]) == ("web", "consultar", "red")


def test_al_dia_sin_instalado_y_otra_variante(engine):
    t = TransporteGrabado({INDICE: LISTADO})
    c = comprobar_volcado(engine, t, "2026-10", ask=si)
    assert c.ok and not c.hay_nuevo and "está al día" in c.mensaje and c.disponible.fecha == "2026-10"
    assert not comprobar_volcado(engine, t, "2026-12", ask=si).hay_nuevo
    c = comprobar_volcado(engine, t, "", ask=si)
    assert c.hay_nuevo and "no hay ninguno instalado" in c.mensaje
    c = comprobar_volcado(engine, t, "wikipedia_es_all_nopic_2026-08.zim", ask=si)
    assert c.hay_nuevo and c.disponible.variante == "nopic" and "17G" in c.mensaje
    assert comprobar_volcado(engine, t, "2026-08", ask=si, variante="mini").disponible.fecha == "2026-11"


def test_sin_permiso_no_se_mira(engine, tmp_path):
    t = TransporteGrabado({INDICE: LISTADO})
    assert comprobar_volcado(engine, t, "2026-08", ask=Preguntas("no")).motivo == "sin permiso"
    assert comprobar_volcado(engine, t, "2026-08").motivo == "sin permiso"
    local = comprobar_volcado(PermissionEngine(folders=[tmp_path], mode="local"), t, "2026-08", ask=si)
    solo = comprobar_volcado(PermissionEngine(folders=[tmp_path], attended=False), t, "2026-08", ask=si)
    assert (local.ok, local.motivo) == (False, "modo local: no sale nada")
    assert (solo.ok, solo.motivo) == (False, "sin nadie presente: negado y registrado")
    assert t.llamadas == [] and [r["regla"] for r in bitacora()[-2:]] == ["modo-local", "desatendido"]


@pytest.mark.parametrize("respuesta, motivo", [
    (ErrorTransporte("download.kiwix.org: TimeoutError"), "fallo de red"), ((503, "x"), "HTTP 503"),
    ("<html>nada</html>", "no lista volcados"),
])
def test_indice_que_falla(engine, respuesta, motivo):
    c = comprobar_volcado(engine, TransporteGrabado({INDICE: respuesta}), "2026-08", ask=si)
    assert not c.ok and not c.hay_nuevo and motivo in c.motivo


# ------------------------------------------------------------ descargar es otra pregunta

def test_descargar_exige_el_si(engine, tmp_path):
    t, destino = TransporteGrabado({NUEVO.url: (200, b"ZIM\x04falso", "application/octet-stream")}), tmp_path / "nuevo.zim"
    for ask in (None, Preguntas("no")):
        d = descargar_volcado(NUEVO, destino, engine, t, ask=ask)
        assert not d.ok and d.motivo == "sin permiso" and not destino.exists()
    assert t.llamadas == []


def test_descarga_simulada_con_el_si_y_se_pregunta_cada_vez(engine, tmp_path):
    t, ask = TransporteGrabado({NUEVO.url: (200, b"ZIM\x04falso", "application/octet-stream")}), Preguntas("sí en esta sesión")
    d = descargar_volcado(NUEVO, tmp_path / "zim" / "nuevo.zim", engine, t, ask=ask)
    assert d.ok and d.bytes == 9 and (tmp_path / "zim" / "nuevo.zim").read_bytes() == b"ZIM\x04falso"
    assert not (tmp_path / "zim" / "nuevo.zim.parcial").exists()
    assert ask.hechas == [("Esto no se puede deshacer. ¿Descargo download.kiwix.org?",
                           "wikipedia_es_all_maxi_2026-10.zim (45G) → nuevo.zim")]
    assert descargar_volcado(NUEVO, tmp_path / "otro.zim", engine, t, ask=ask).ok and len(ask.hechas) == 2
    assert bitacora()[-1]["accion"] == "descargar"


def test_con_el_transporte_real_no_se_descarga_ni_se_pregunta(engine, tmp_path):
    ask = Preguntas()
    for transporte in (Transporte(), None):
        d = descargar_volcado(NUEVO, tmp_path / "nuevo.zim", engine, transporte, ask=ask)
        assert not d.ok and "no está implementada" in d.motivo
    assert ask.hechas == [] and not (tmp_path / "nuevo.zim").exists()


def test_descarga_negada_por_destino_origen_modo_o_fallo(engine, tmp_path):
    t, ask = TransporteGrabado({NUEVO.url: (200, b"ZIM", "application/octet-stream")}), Preguntas()
    (tmp_path / "ya.zim").write_bytes(b"x")
    assert not descargar_volcado(NUEVO, tmp_path / "ya.zim", engine, t, ask=ask).ok
    assert not descargar_volcado(NUEVO, tmp_path / "nuevo.txt", engine, t, ask=ask).ok
    ajeno = Volcado(NUEVO.nombre, "https://otro.test/" + NUEVO.nombre, "2026-10", "45G", "maxi")
    inseguro = Volcado(NUEVO.nombre, NUEVO.url.replace("https://", "http://"), "2026-10", "45G", "maxi")
    assert "kiwix" in descargar_volcado(ajeno, tmp_path / "a.zim", engine, t, ask=ask).motivo
    assert "kiwix" in descargar_volcado(inseguro, tmp_path / "a.zim", engine, t, ask=ask).motivo
    assert ask.hechas == [] and t.llamadas == []
    local = PermissionEngine(folders=[tmp_path], mode="local")
    assert descargar_volcado(NUEVO, tmp_path / "a.zim", local, t, ask=ask).motivo == "modo local: no sale nada"
    caido = TransporteGrabado({NUEVO.url: ErrorTransporte("download.kiwix.org: caído")})
    assert "fallo de red" in descargar_volcado(NUEVO, tmp_path / "a.zim", engine, caido, ask=ask).motivo
    assert "HTTP 404" in descargar_volcado(NUEVO, tmp_path / "a.zim", engine, TransporteGrabado(), ask=ask).motivo
    assert not (tmp_path / "a.zim").exists() and ask.hechas != []
