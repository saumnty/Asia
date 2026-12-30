"""R8 (decisión 14): programados.json y gastos.jsonl son escritura protegida. Sus propios módulos siguen
guardando."""
import os
from datetime import datetime

import pytest

from core import delegar, delegar_hook, paths
from core.gastos.libro import LibroGastos
from core.permissions import PermissionEngine, Request
from core.permissions.rules import LIBRE, Rule
from core.programacion import Programador

RELATIVAS = ("logs/gastos.jsonl", "data/programacion/programados.json")
TODO_LIBRE = [Rule("todo", LIBRE, "*", "*", "*", "regla del usuario")]
SI = lambda pregunta, detalle="": ("sí", "texto")


def motor(raiz, **kw):
    return PermissionEngine(folders=[raiz], project_root=raiz, rules=list(TODO_LIBRE), **kw)


@pytest.mark.parametrize("relativa", [*RELATIVAS, "LOGS/Gastos.jsonl", *(["data\\programacion\\programados.json"] if os.name == "nt" else []),
                                      "logs/../logs/gastos.jsonl", "logs/gastos.jsonl. "])
@pytest.mark.parametrize("accion", ["escribir", "anexar", "borrar", "mover", "crear"])
def test_ninguna_regla_ni_respuesta_abre_su_escritura(tmp_path, relativa, accion):
    resultado = motor(tmp_path).authorize(Request("archivo", accion, relativa), SI)

    assert not resultado.permitido and resultado.decision.regla == "protegido"


@pytest.mark.parametrize("herramienta, accion", [("asia", "apply_change"), ("asia", "append_file"),
                                                 ("mcp:archivos", "escribir")])
def test_tampoco_por_las_acciones_de_1_0_ni_por_mcp(tmp_path, herramienta, accion):
    for relativa in RELATIVAS:
        assert not motor(tmp_path).authorize(Request(herramienta, accion, relativa), SI).permitido


@pytest.mark.parametrize("carpeta", ["logs", *(["LOGS"] if os.name == "nt" else []), "data", "data/programacion", "."])
@pytest.mark.parametrize("accion", ["borrar", "mover"])
def test_tampoco_moviendo_o_borrando_la_carpeta_que_los_contiene(tmp_path, carpeta, accion):
    # Como llega: de la herramienta de archivos, o de un servidor MCP ya con la raíz delante (core/mcp/tools.py).
    for herramienta, ruta in (("archivo", carpeta), ("mcp:archivos", str(tmp_path / carpeta))):
        resultado = motor(tmp_path).authorize(Request(herramienta, accion, ruta), SI)

        assert not resultado.permitido and resultado.decision.regla == "protegido", (herramienta, ruta)


@pytest.mark.parametrize("ruta", ["logs/otro.log", "data/chroma", "docs"])
def test_borrar_lo_demas_no_lo_toca_esta_proteccion(tmp_path, ruta):
    assert motor(tmp_path).check(Request("archivo", "borrar", ruta)).regla != "protegido"


def test_el_veto_de_1_0_tambien(tmp_path):
    for relativa in RELATIVAS:
        assert motor(tmp_path).veto(Request("asia", "apply_change", relativa)).regla == "protegido"


def test_leerlos_no_cambia(tmp_path):
    for relativa in RELATIVAS:
        assert motor(tmp_path).check(Request("archivo", "leer", relativa)).regla != "protegido"


def test_donde_de_verdad_esten(tmp_path):
    for ruta in (paths.SPEND_FILE, paths.SCHEDULE_FILE):
        decision = PermissionEngine(folders=[tmp_path], rules=list(TODO_LIBRE)).check(
            Request("archivo", "escribir", str(ruta)))
        assert (decision.efecto, decision.regla) == ("prohibido", "protegido"), ruta


def test_otro_archivo_con_el_mismo_nombre_en_otra_carpeta_sigue_normal(tmp_path):
    assert motor(tmp_path).check(Request("archivo", "escribir", "datos/gastos.jsonl")).efecto == "libre"


def test_su_modulo_sigue_anotando_el_gasto():
    libro = LibroGastos(limites={"usd_dia": 1})

    assert libro.registrar("prueba", usd=0.01)
    assert "prueba" in paths.SPEND_FILE.read_text(encoding="utf-8") and libro.gastado()["usd_dia"] == 0.01


def test_su_modulo_sigue_guardando_lo_programado(tmp_path):
    programador = Programador(PermissionEngine(folders=[tmp_path]), reloj=lambda: datetime(2026, 12, 1, 10, 0))

    programado, mensaje = programador.crear("en 10 minutos", "sacar la ropa", ask=SI)

    assert programado, mensaje
    assert "sacar la ropa" in paths.SCHEDULE_FILE.read_text(encoding="utf-8")


@pytest.mark.parametrize("relativa", RELATIVAS)
def test_el_delegado_tampoco(relativa):
    assert delegar_hook.protegido(relativa) and delegar._protegido(relativa)
