"""B6, revisión de seguridad de Opus: sin .cmd, sin procesos que sobrevivan, el token renovado y sus trozos se
detectan, y la copia olvidada de la versión anterior se borra al arrancar. Sesión falsa; no se lanza ningún delegado."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from core import delegar
from core.delegar import DelegacionError, Encargo, TiempoAgotado, ejecutable_de
from test_delegar import Falso, activo, bueno, correr, engine, repo  # noqa: F401 (fixtures)
from test_delegar_sesion import Mirón, TOKEN, delegar_claude, sesion  # noqa: F401 (fixtures)

solo_windows = pytest.mark.skipif(os.name != "nt", reason="el caso es de Windows")


@solo_windows
@pytest.mark.parametrize("nombre", ["claude.cmd", "opencode.bat", "claude.ps1", "claude"])
def test_solo_vale_un_exe(tmp_path, nombre):
    programa = tmp_path / nombre
    programa.write_text("@echo off\n", encoding="utf-8")

    with pytest.raises(DelegacionError, match=".exe"):
        ejecutable_de("claude-code", {"delegar": {"claude_code_ruta": str(programa)}})


def nieto(marca: Path, segundos: float) -> str:
    """Un programa que lanza un hijo que vive `segundos`, escribe en marca y hereda la salida."""
    hijo = f"import time, pathlib; time.sleep({segundos}); pathlib.Path(r'{marca}').write_text('sigue vivo')"
    return f"import subprocess, sys; subprocess.Popen([sys.executable, '-c', {hijo!r}]); print('padre listo')"


def test_si_el_delegado_termina_su_hijo_no_cuelga_ni_sobrevive(tmp_path):
    marca = tmp_path / "vivo.txt"
    inicio = time.monotonic()

    codigo, salida = delegar.ejecutor_real([sys.executable, "-c", nieto(marca, 4)], tmp_path, dict(os.environ), 60)

    assert codigo == 0 and "padre listo" in salida and time.monotonic() - inicio < 3.5
    time.sleep(5)
    assert not marca.exists()


def test_al_pasar_el_tope_mueren_tambien_los_nietos(tmp_path):
    marca = tmp_path / "vivo.txt"
    # El padre intermedio muere enseguida: su nieto ya no cuelga del árbol que mata taskkill.
    intermedio = nieto(marca, 6)
    programa = f"import subprocess, sys, time; subprocess.run([sys.executable, '-c', {intermedio!r}]); time.sleep(60)"
    inicio = time.monotonic()

    with pytest.raises(TiempoAgotado):
        delegar.ejecutor_real([sys.executable, "-c", programa], tmp_path, dict(os.environ), 3)

    assert time.monotonic() - inicio < 5.5
    time.sleep(6)
    assert not marca.exists()


def test_una_salida_enorme_se_recorta_sin_colgarse(tmp_path):
    programa = "import sys; sys.stdout.write('a' * 3_000_000 + 'FIN')"

    codigo, salida = delegar.ejecutor_real([sys.executable, "-c", programa], tmp_path, dict(os.environ), 60)

    assert codigo == 0 and salida.endswith("FIN") and len(salida) == delegar.TOPE_SALIDA


NUEVO = "sk-ant-oat01-RENOVADO-" + "q" * 40


class Renueva(Mirón):
    def __call__(self, comando, cwd, env, timeout):
        super().__call__(comando, cwd, env, timeout)
        self.copia.write_text(json.dumps({"claudeAiOauth": {"accessToken": NUEVO}}), encoding="utf-8")
        return 0, self.salida


def test_un_token_renovado_durante_la_corrida_tambien_se_detecta(repo, engine, activo, tmp_path, sesion):  # noqa: F811
    falso = Renueva(bueno, salida=f"ahora es {NUEVO}")

    informe = delegar_claude(repo, engine, activo, falso, tmp_path, sesion, conservar_worktree=True)

    assert informe.resultado == "rechazado" and falso.copia.exists() and NUEVO not in informe.mensaje      # la propia se conserva


@pytest.mark.parametrize("trozo", [TOKEN[:40], TOKEN[:delegar.TROZO_SECRETO]])
def test_un_trozo_del_token_en_el_registro_del_hook_se_rechaza_y_no_se_repite(repo, engine, activo, tmp_path,  # noqa: F811
                                                                              sesion, trozo):  # noqa: F811
    def guion(cwd):
        linea = {"herramienta": "Bash", "objetivo": f"echo x {trozo}", "negado": True, "motivo": "expansión"}
        (cwd.parent / "config" / "hook.jsonl").write_text(json.dumps(linea) + "\n", encoding="utf-8")
        bueno(cwd)

    informe = delegar_claude(repo, engine, activo, Mirón(guion), tmp_path, sesion)

    assert informe.resultado == "rechazado" and informe.negados == []
    assert trozo not in informe.mensaje and "pidió y le negué" not in informe.mensaje


def test_una_clave_en_lo_negado_no_llega_al_mensaje(repo, engine, activo, tmp_path):  # noqa: F811
    clave = "sk-ant-api03-" + "k" * 30

    def guion(cwd):
        linea = {"herramienta": "Bash", "objetivo": f"curl {clave}", "negado": True, "motivo": "red"}
        (cwd.parent / "config" / "hook.jsonl").write_text(json.dumps(linea) + "\n", encoding="utf-8")
        bueno(cwd)

    informe = correr(Encargo(repo, "x", "claude-code"), engine, activo, Falso(guion), tmp_path)

    assert "pidió y le negué" in informe.mensaje and clave not in informe.mensaje


@pytest.mark.parametrize("encendido", [True, False])
def test_al_arrancar_con_el_flag_se_borra_la_copia_olvidada(tmp_path, monkeypatch, encendido):
    import launcher

    copia = tmp_path / "asia-delegado-x" / "home" / ".claude" / ".credentials.json"
    copia.parent.mkdir(parents=True)
    copia.write_text("{}", encoding="utf-8")
    os.utime(copia, (time.time() - 10_000,) * 2)
    monkeypatch.setattr(delegar.tempfile, "gettempdir", lambda: str(tmp_path))
    brain = type("B", (), {"settings": {"asia_2_0": encendido}})()

    launcher.forget_delegate_sessions(brain)

    assert copia.exists() is not encendido
