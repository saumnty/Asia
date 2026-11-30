"""config/ también tiene la protección de carpetas: moverla, borrarla o escribir sobre ella se llevaría
settings.json, apps.json y las reglas de permisos."""
import os

import pytest

from core.permissions import LIBRE, PREGUNTAR, PROHIBIDO, PermissionEngine, Request, Rule


@pytest.fixture
def raiz(tmp_path):
    carpeta = tmp_path / "asia"
    (carpeta / "config").mkdir(parents=True)
    (carpeta / "config" / "settings.json").write_text("{}", encoding="utf-8")
    (carpeta / "docs").mkdir()
    return carpeta


def motor(raiz, tmp_path, **extra):
    return PermissionEngine(folders=[raiz], project_root=raiz, audit_path=tmp_path / "bitacora.jsonl", **extra)


@pytest.mark.parametrize("herramienta, accion", [("archivo", "borrar"), ("archivo", "mover"),
                                                 ("archivo", "escribir"), ("archivo", "anexar"),
                                                 ("mcp:archivos", "escribir"), ("asia", "borrar")])
@pytest.mark.parametrize("ruta", ["config", "config/", "CONFIG", "config/../config"])
def test_nada_cambia_la_carpeta_config(raiz, tmp_path, herramienta, accion, ruta):
    # Con la raíz delante: un nombre suelto de otra herramienta el motor no lo toma por ruta (anotado en el plan).
    if ruta == "CONFIG" and os.name != "nt":
        pytest.skip("fuera de Windows las mayúsculas cuentan")

    hecho = motor(raiz, tmp_path).check(Request(herramienta, accion, str(raiz) + "/" + ruta))

    assert hecho.efecto == PROHIBIDO and "protegido" in hecho.motivo


def test_ni_una_regla_libre_la_abre(raiz, tmp_path):
    engine = motor(raiz, tmp_path, rules=[Rule("todo", LIBRE, "archivo", "*", "*", "todo vale")])

    assert engine.check(Request("archivo", "borrar", str(raiz / "config"))).efecto == PROHIBIDO


def test_la_carpeta_de_las_reglas_que_use_el_motor_tambien(raiz, tmp_path):
    reglas = raiz / "ajustes" / "permisos.json"
    reglas.parent.mkdir()
    reglas.write_text("{}", encoding="utf-8")

    hecho = motor(raiz, tmp_path, config_path=reglas).check(Request("archivo", "mover", str(reglas.parent)))

    assert hecho.efecto == PROHIBIDO


@pytest.mark.parametrize("herramienta, accion", [("archivo", "crear"), ("archivo", "escribir"), ("archivo", "anexar"),
                                                 ("archivo", "borrar"), ("archivo", "mover"),
                                                 ("mcp:archivos", "escribir"), ("asia", "apply_change")])
def test_defaults_json_no_se_cambia_ni_con_una_regla_libre(raiz, tmp_path, herramienta, accion):
    (raiz / "config" / "defaults.json").write_text("{}", encoding="utf-8")
    engine = motor(raiz, tmp_path, rules=[Rule("todo", LIBRE, "*", "*", "*", "todo vale")])

    hecho = engine.check(Request(herramienta, accion, str(raiz / "config" / "defaults.json")))

    assert hecho.efecto == PROHIBIDO and "protegido" in hecho.motivo


def test_defaults_json_ni_por_un_enlace_duro_y_se_puede_leer(raiz, tmp_path):
    defaults = raiz / "config" / "defaults.json"
    defaults.write_text("{}", encoding="utf-8")
    os.link(defaults, raiz / "docs" / "copia.json")
    engine = motor(raiz, tmp_path)

    assert engine.check(Request("archivo", "escribir", str(raiz / "docs" / "copia.json"))).efecto == PROHIBIDO
    assert engine.check(Request("archivo", "leer", str(defaults))).efecto == LIBRE


@pytest.mark.parametrize("accion, ruta", [("borrar", "docs"), ("escribir", "config/nuevo.json")])
def test_lo_demas_sigue_preguntando(raiz, tmp_path, accion, ruta):
    assert motor(raiz, tmp_path).check(Request("archivo", accion, str(raiz / ruta))).efecto == PREGUNTAR


def test_leer_config_y_las_acciones_de_1_0_sobre_el_proyecto_siguen(raiz, tmp_path):
    engine = motor(raiz, tmp_path)

    assert engine.check(Request("archivo", "leer", str(raiz / "config"))).efecto == LIBRE
    assert engine.check(Request("asia", "summarize_and_save_project", str(raiz))).efecto != PROHIBIDO
