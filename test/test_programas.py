"""run_command y los analizadores nunca toman un programa de la carpeta actual (en Windows, shutil.which y un
nombre suelto en subprocess la miran antes que el PATH). Los señuelos dejan una marca si llegan a correr."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from core import arnes, programas
from core.laboratorio import adaptadores as A
from core.permissions import PermissionEngine
from tools import run_command, sandbox

solo_windows = pytest.mark.skipif(os.name != "nt", reason="el caso es de Windows")
SI = lambda pregunta, detalle: ("sí", "texto")
NOMBRE = "asia-sonda-xyz"


def programa(carpeta: Path, nombre: str, dice: str) -> Path:
    """Un programa que imprime `dice` y deja la marca `corrio-<dice>.txt` junto a sí mismo."""
    carpeta.mkdir(parents=True, exist_ok=True)

    if os.name == "nt":
        archivo = carpeta / f"{nombre}.cmd"
        archivo.write_text(f'@echo {dice}\r\n@echo x> "%~dp0corrio-{dice}.txt"\r\n', encoding="utf-8")
    else:
        archivo = carpeta / nombre
        archivo.write_text(f'#!/bin/sh\necho {dice}\ntouch "$(dirname "$0")/corrio-{dice}.txt"\n', encoding="utf-8")
        archivo.chmod(0o755)

    return archivo


@pytest.fixture
def carpetas(tmp_path, monkeypatch):
    """Un proyecto (que además es la carpeta actual) y una carpeta aparte para el PATH."""
    proyecto, en_path = tmp_path / "proyecto", tmp_path / "en_path"
    proyecto.mkdir()
    en_path.mkdir()
    monkeypatch.chdir(proyecto)
    # Hay entornos que ya la definen (p. ej. el shell de Claude Code): sin quitarla la prueba no dice nada.
    monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath", raising=False)
    monkeypatch.setenv("PATH", os.pathsep.join([str(en_path), os.environ["PATH"]]))
    return proyecto, en_path


def engine_de(proyecto, tmp_path):
    return PermissionEngine(folders=[proyecto], project_root=tmp_path / "asia")


# ------------------------------------------------------------ el buscador


@solo_windows
def test_el_senuelo_de_la_carpeta_actual_si_engana_a_which(carpetas):
    proyecto, _ = carpetas
    programa(proyecto, NOMBRE, "SENUELO")

    assert shutil.which(NOMBRE) is not None and programas.buscar(NOMBRE) is None


def test_gana_el_del_path_aunque_haya_otro_en_la_carpeta_actual(carpetas):
    proyecto, en_path = carpetas
    programa(proyecto, NOMBRE, "SENUELO")
    bueno = programa(en_path, NOMBRE, "BUENO")

    hallado = programas.buscar(NOMBRE)

    assert hallado and Path(hallado).samefile(bueno)


def test_las_entradas_relativas_o_vacias_del_path_no_valen(carpetas, monkeypatch):
    proyecto, _ = carpetas
    programa(proyecto, NOMBRE, "SENUELO")
    programa(proyecto / "bin", NOMBRE, "SENUELO")
    sin_unidad = os.path.splitdrive(str(proyecto))[1] if os.name == "nt" else "bin"
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", "bin", f".{os.sep}bin", sin_unidad]))

    assert programas.buscar(NOMBRE) is None


def test_nada_de_dentro_de_la_carpeta_evitada_aunque_este_en_el_path(carpetas, monkeypatch):
    proyecto, en_path = carpetas
    programa(proyecto / ".venv" / "Scripts", NOMBRE, "SENUELO")
    monkeypatch.setenv("PATH", os.pathsep.join([str(proyecto / ".venv" / "Scripts"), str(en_path)]))

    assert programas.buscar(NOMBRE, evitar=proyecto) is None
    bueno = programa(en_path, NOMBRE, "BUENO")
    assert Path(programas.buscar(NOMBRE, evitar=proyecto)).samefile(bueno)


def test_el_venv_de_asia_vale_aunque_se_revise_asia(carpetas, monkeypatch):
    proyecto, _ = carpetas
    propio = programa(proyecto / ".venv" / "Scripts", NOMBRE, "BUENO")
    monkeypatch.setattr(programas.sys, "prefix", str(proyecto / ".venv"))
    monkeypatch.setenv("PATH", str(propio.parent))

    assert Path(programas.buscar(NOMBRE, evitar=proyecto)).samefile(propio)


def test_extra_va_despues_del_path(carpetas, tmp_path):
    _, en_path = carpetas
    extra = tmp_path / "extra"
    de_extra = programa(extra, NOMBRE, "EXTRA")
    assert Path(programas.buscar(NOMBRE, extra=[extra])).samefile(de_extra)

    del_path = programa(en_path, NOMBRE, "BUENO")

    assert Path(programas.buscar(NOMBRE, extra=[extra])).samefile(del_path)


@pytest.mark.parametrize("nombre", ["", "./asia-sonda-xyz", "bin/asia-sonda-xyz", "bin\\asia-sonda-xyz",
                                    "C:asia-sonda-xyz", "..\\asia-sonda-xyz"])
def test_una_ruta_relativa_no_se_busca(carpetas, nombre):
    proyecto, _ = carpetas
    programa(proyecto, NOMBRE, "SENUELO")

    assert programas.buscar(nombre) is None


def test_una_ruta_absoluta_vale_si_existe(tmp_path):
    assert programas.buscar(sys.executable) == sys.executable
    assert programas.buscar(str(tmp_path / "no-esta.exe")) is None


# ------------------------------------------------------------ run_command


def test_run_command_no_lanza_lo_que_solo_esta_en_la_carpeta_actual(carpetas, tmp_path):
    proyecto, _ = carpetas
    programa(proyecto, NOMBRE, "SENUELO")

    hecho = run_command.ejecutar(NOMBRE, engine_de(proyecto, tmp_path), proyecto, ask=SI)

    assert hecho.codigo is None and "no encuentro" in hecho.motivo and hecho.salida == ""
    assert not (proyecto / "corrio-SENUELO.txt").exists()


@solo_windows
def test_run_command_tampoco_un_exe_de_la_carpeta_actual(carpetas, tmp_path):
    proyecto, _ = carpetas
    shutil.copy(Path(os.environ["SYSTEMROOT"]) / "System32" / "whoami.exe", proyecto / f"{NOMBRE}.exe")

    hecho = run_command.ejecutar(NOMBRE, engine_de(proyecto, tmp_path), proyecto, ask=SI)

    assert hecho.codigo is None and "no encuentro" in hecho.motivo


def test_run_command_usa_el_del_path(carpetas, tmp_path):
    proyecto, en_path = carpetas
    programa(proyecto, NOMBRE, "SENUELO")
    programa(en_path, NOMBRE, "BUENO")

    hecho = run_command.ejecutar(NOMBRE, engine_de(proyecto, tmp_path), proyecto, ask=SI)

    assert hecho.codigo == 0 and "BUENO" in hecho.salida
    assert (en_path / "corrio-BUENO.txt").exists() and not (proyecto / "corrio-SENUELO.txt").exists()


def test_una_ruta_escrita_a_proposito_se_respeta(tmp_path):
    assert run_command._argumentos(["./herramienta", "-v"], tmp_path) == ["./herramienta", "-v"]
    assert run_command._argumentos(["python", "-V"], tmp_path) == [sys.executable, "-V"]


@solo_windows
def test_lo_que_se_lanza_hereda_que_no_se_busca_en_la_carpeta_actual(carpetas, tmp_path):
    proyecto, _ = carpetas
    programa(proyecto, NOMBRE, "SENUELO")
    cmd = str(Path(os.environ["SYSTEMROOT"]) / "System32" / "cmd.exe")
    env = sandbox.minimal_env(tmp_path)

    hecho = subprocess.run([cmd, "/d", "/c", NOMBRE], cwd=proyecto, env=env, capture_output=True, timeout=30)

    assert hecho.returncode != 0 and not (proyecto / "corrio-SENUELO.txt").exists()


@solo_windows
def test_al_matar_el_arbol_taskkill_va_con_ruta_completa(monkeypatch):
    ordenes = []
    monkeypatch.setattr(sandbox.subprocess, "run", lambda orden, **kw: ordenes.append(orden))
    proceso = type("P", (), {"pid": 1, "kill": lambda self: None})()

    sandbox.kill_tree(proceso)

    assert Path(ordenes[0][0]).is_absolute() and Path(ordenes[0][0]).is_file()


# ------------------------------------------------------------ analizadores


def adaptador_sonda():
    return A.Adaptador("sonda", NOMBRE, lambda salida, repo: [], ejecutable=NOMBRE,
                       informe_vacio=lambda salida: "BUENO" in salida)


def test_un_analizador_plantado_no_cuenta_como_instalado_ni_corre(carpetas, tmp_path):
    proyecto, _ = carpetas
    programa(proyecto, NOMBRE, "SENUELO")

    hallazgos, nota = adaptador_sonda().correr(proyecto, engine_de(proyecto, tmp_path), ask=SI)

    assert not adaptador_sonda().instalada() and hallazgos == [] and nota.startswith("no instalada")
    assert not (proyecto / "corrio-SENUELO.txt").exists()


def test_el_analizador_corre_el_del_path_no_el_del_repo(carpetas, tmp_path):
    proyecto, en_path = carpetas
    programa(proyecto, NOMBRE, "SENUELO")
    programa(en_path, NOMBRE, "BUENO")

    hallazgos, nota = adaptador_sonda().correr(proyecto, engine_de(proyecto, tmp_path), ask=SI)

    assert hallazgos == [] and nota == ""
    assert (en_path / "corrio-BUENO.txt").exists() and not (proyecto / "corrio-SENUELO.txt").exists()


def test_el_arnes_no_toma_ruff_del_proyecto(carpetas, monkeypatch):
    proyecto, en_path = carpetas
    programa(proyecto, NOMBRE, "SENUELO")
    programa(proyecto / "bin", NOMBRE, "SENUELO")
    monkeypatch.setenv("PATH", os.pathsep.join([str(proyecto / "bin"), str(en_path)]))

    assert arnes._ejecutable(NOMBRE, proyecto) is None
    bueno = programa(en_path, NOMBRE, "BUENO")
    assert Path(arnes._ejecutable(NOMBRE, proyecto)).samefile(bueno)
