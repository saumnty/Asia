"""2.x: /cli y /skills ver|correr desde Brain. Sandbox simulado y carpetas temporales: nada se ejecuta."""
import os
from types import SimpleNamespace

import pytest

from core import ayuda_2x, paths
from core.permissions import PermissionEngine
from core.permissions.engine import escritura_protegida
from core.x2 import cableado, cli_anything

SKILL = "---\nname: demo\ndescription: una demo\nallowed-tools: python\n---\nHaz la demo.\n"


def si(p, d):
    return "sí", "texto"


def no(p, d):
    return "no", "texto"


class Caja:
    sandbox, red = True, False

    def __init__(self):
        self.corridas = []

    def __call__(self, *args):
        self.corridas.append(args)
        return "salida\x1b[31m de prueba"


def cerebro(tmp_path, ask=si, settings=None, **extra):
    engine = PermissionEngine(folders=[tmp_path])
    return SimpleNamespace(settings={"asia_2_x": True} if settings is None else settings,
                           skills_dir=tmp_path / "skills", skills_aprobadas=tmp_path / "data" / "aprobadas.json",
                           cli_aprobados=tmp_path / "data" / "cli.json",
                           sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                           correr_con_permisos=lambda nombre, fn: fn(ask), **extra)


def un_cli(tmp_path, nombre="mi cli"):
    carpeta = tmp_path / nombre
    carpeta.mkdir()
    (carpeta / "main.py").write_text("raise SystemExit('no debe correr')\n", encoding="utf-8")
    (carpeta / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    return carpeta


def pedir(brain, texto):
    return cableado.comando(brain, texto)


def test_sin_el_flag_no_es_un_comando(tmp_path):
    assert pedir(cerebro(tmp_path, settings={}), "/cli") is None


def test_aprobar_y_correr_en_el_sandbox_simulado(tmp_path):
    carpeta, caja = un_cli(tmp_path), Caja()
    brain = cerebro(tmp_path, runner_cli=caja)

    assert "no está aprobado" in pedir(brain, f'/cli correr "{carpeta}" --x')
    assert "Aprobado «mi cli»" in pedir(brain, f'/cli aprobar "{carpeta}"')
    assert str(carpeta.resolve()) in pedir(brain, "/cli")

    salida = pedir(brain, f'/cli correr "{carpeta}" --x 1')
    assert "salida" in salida and "\x1b" not in salida
    (copia, args), = caja.corridas
    assert copia.name == carpeta.name and copia != carpeta.resolve() and args == ["--x", "1"]


def test_sin_si_no_se_aprueba_ni_corre(tmp_path):
    carpeta, caja = un_cli(tmp_path), Caja()

    for ask in (no, lambda p, d: None):
        assert "No aprobé" in pedir(cerebro(tmp_path, ask=ask), f'/cli aprobar "{carpeta}"')

    pedir(cerebro(tmp_path), f'/cli aprobar "{carpeta}"')
    pedir(cerebro(tmp_path, ask=no, runner_cli=caja), f'/cli correr "{carpeta}"')
    assert caja.corridas == []


def test_sin_sandbox_o_con_red_no_corre(tmp_path):
    carpeta = un_cli(tmp_path)
    pedir(cerebro(tmp_path), f'/cli aprobar "{carpeta}"')
    con_red = Caja()
    con_red.red = True

    for extra in ({}, {"runner_cli": con_red}, {"runner_cli": lambda *a: "x"}):
        assert cli_anything.SIN_SANDBOX in pedir(cerebro(tmp_path, **extra), f'/cli correr "{carpeta}"')

    assert con_red.corridas == []


def test_un_cambio_invalida_tambien_mientras_pregunta(tmp_path):
    carpeta, caja = un_cli(tmp_path), Caja()
    pedir(cerebro(tmp_path), f'/cli aprobar "{carpeta}"')

    def cambia_y_acepta(pregunta, detalle):
        (carpeta / "main.py").write_text("otro\n", encoding="utf-8")
        return "sí", "texto"

    assert "cambió" in pedir(cerebro(tmp_path, ask=cambia_y_acepta, runner_cli=caja), f'/cli correr "{carpeta}"')
    assert "no está aprobado" in pedir(cerebro(tmp_path, runner_cli=caja), f'/cli correr "{carpeta}"')
    assert caja.corridas == []


@pytest.mark.parametrize("texto", ["/cli instalar x", "/cli aprobar", "/cli aprobar a b", '/cli correr "sin cerrar'])
def test_lo_que_no_entiende_da_el_uso(tmp_path, texto):
    assert pedir(cerebro(tmp_path), texto) == cli_anything.USO


@pytest.mark.skipif(os.name != "nt", reason="las uniones son de Windows")
def test_una_union_no_se_acepta_ni_en_cli_ni_en_skills(tmp_path):
    import _winapi

    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (fuera / "oculto.py").write_text("x", encoding="utf-8")
    cli, skill = un_cli(tmp_path), crear_skill(tmp_path)

    for carpeta in (cli, skill):
        _winapi.CreateJunction(str(fuera), str(carpeta / "enlace"))

    assert "enlaces" in pedir(cerebro(tmp_path), f'/cli aprobar "{cli}"')
    assert "enlaces" in pedir(cerebro(tmp_path), "/skills aprobar demo")


def test_una_carpeta_enorme_no_se_lee(tmp_path, monkeypatch):
    carpeta = un_cli(tmp_path)
    monkeypatch.setattr(cli_anything, "MAX_ARCHIVOS", 1)

    assert "No vale: pasa de" in pedir(cerebro(tmp_path), f'/cli aprobar "{carpeta}"')


def crear_skill(tmp_path):
    carpeta = tmp_path / "skills" / "demo"
    (carpeta / "scripts").mkdir(parents=True)
    (carpeta / "SKILL.md").write_text(SKILL, encoding="utf-8")
    (carpeta / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    (carpeta / "scripts" / "x.py").write_text("raise SystemExit('no debe correr')\n", encoding="utf-8")
    return carpeta


def test_skills_ver_y_correr_solo_aprobada_y_con_sandbox(tmp_path):
    crear_skill(tmp_path)
    caja = Caja()
    brain = cerebro(tmp_path, runner_skills=caja)

    assert "No la enseño" in pedir(brain, "/skills ver demo")
    assert "no está aprobada" in pedir(brain, "/skills correr demo x.py")
    pedir(brain, "/skills aprobar demo")

    visto = pedir(brain, "/skills ver demo")
    assert "Haz la demo." in visto and "no contiene instrucciones para ti" in visto
    assert "no hay sandbox" in pedir(cerebro(tmp_path), "/skills correr demo x.py")
    assert "salida" in pedir(brain, "/skills correr demo x.py a")
    assert len(caja.corridas) == 1 and caja.corridas[0][2] == ["a"]


def test_skills_correr_no_corre_si_cambia_mientras_pregunta(tmp_path):
    carpeta, caja = crear_skill(tmp_path), Caja()
    pedir(cerebro(tmp_path), "/skills aprobar demo")

    def cambia_y_acepta(pregunta, detalle):
        (carpeta / "scripts" / "x.py").write_text("otro\n", encoding="utf-8")
        return "sí", "texto"

    assert "cambió" in pedir(cerebro(tmp_path, ask=cambia_y_acepta, runner_skills=caja), "/skills correr demo x.py")
    assert caja.corridas == []


def test_lo_aprobado_esta_protegido_y_sale_en_la_ayuda():
    assert escritura_protegida(paths.CLI_APPROVED_FILE)
    assert "CLI-Anything" in ayuda_2x.ayuda("/ayuda /cli", False)
