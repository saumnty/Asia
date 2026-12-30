"""Los scripts de B8 (scripts/b8/) no se ejecutan en las pruebas: se mira su sintaxis y lo que nunca deben hacer."""
import os
import shutil
import subprocess

import pytest

from core import paths

# Solo los dos de la rama pre-2.0-flag: bateria, etiquetar y vuelta_atras_completa escriben/etiquetan a propósito y
# tienen sus propias reglas en test_b8_scripts.py.
SCRIPTS = [paths.PROJECT_ROOT / "scripts" / "b8" / n for n in ("crear_rama_pre_flag.ps1", "ensayar_vuelta_atras.ps1")]


def test_estan_los_dos():
    assert [s.name for s in SCRIPTS] == ["crear_rama_pre_flag.ps1", "ensayar_vuelta_atras.ps1"]


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda s: s.name)
def test_ni_push_ni_reescritura_ni_escribir_la_configuracion(script):
    texto = script.read_text(encoding="utf-8-sig").lower()

    for prohibido in ("git push", "reset --hard", "git checkout", "git tag", "git commit", "git revert",
                      "branch -d", "branch -f", "remove-item", "set-content", "add-content", "out-file", "write_text"):
        assert prohibido not in texto, prohibido


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda s: s.name)
def test_lleva_bom_para_powershell_5(script):
    assert script.read_bytes().startswith(b"\xef\xbb\xbf")


@pytest.mark.capa_windows
@pytest.mark.skipif(not shutil.which("powershell"), reason="sin PowerShell")
@pytest.mark.parametrize("script", SCRIPTS, ids=lambda s: s.name)
def test_la_sintaxis_es_valida_sin_ejecutarlo(script):
    orden = ("$e = $null; [System.Management.Automation.Language.Parser]::ParseFile($env:SCRIPT_B8, "
             "[ref]$null, [ref]$e) | Out-Null; $e | ForEach-Object { $_.Message }; exit $e.Count")
    salida = subprocess.run([shutil.which("powershell"), "-NoProfile", "-NonInteractive", "-Command", orden],
                            env={**os.environ, "SCRIPT_B8": str(script)}, capture_output=True, text=True, timeout=120)

    assert salida.returncode == 0, salida.stdout + salida.stderr
