"""Los scripts de scripts/b8/ (B8) están preparados para que los corra el usuario, no se ejecutan aquí: se lee su
texto. Que existan los check_* que nombran, que no hagan push ni escriban en config/ o memory/, y que parseen."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
B8 = RAIZ / "scripts" / "b8"
SCRIPTS = sorted(B8.glob("*.ps1"))


def texto(ruta):
    return ruta.read_text(encoding="utf-8-sig")


def sin_comentarios(ruta):
    return "\n".join(l for l in texto(ruta).splitlines() if not l.lstrip().startswith("#"))


def test_estan_los_scripts_esperados():
    assert {s.name for s in SCRIPTS} >= {"bateria.ps1", "crear_rama_pre_flag.ps1", "ensayar_vuelta_atras.ps1"}


@pytest.mark.parametrize("ruta", SCRIPTS, ids=lambda r: r.name)
def test_ningun_script_hace_push_ni_toca_lo_protegido(ruta):
    codigo = sin_comentarios(ruta)
    assert not re.search(r"\bgit\b[^\n|;]*\bpush\b|&\s*git\s+push", codigo, re.I)
    assert not re.search(r"(Set-Content|Add-Content|Out-File|Remove-Item|Move-Item|Rename-Item|New-Item\s+-ItemType\s+File)"
                         r"[^\n]*(config.|memory.|settings\.json|defaults\.json)", codigo, re.I)
    assert not re.search(r"(>|>>)\s*['\"]?(config|memory).", codigo, re.I)
    assert "--force" not in codigo.lower() and "reset --hard" not in codigo.lower()


def test_la_bateria_nombra_check_que_existen_y_no_sale_a_la_red():
    codigo = sin_comentarios(B8 / "bateria.ps1")
    nombrados = set(re.findall(r"test.manual.(check_\w+\.py)", codigo))
    assert len(nombrados) >= 10
    for nombre in nombrados:
        assert (RAIZ / "test" / "manual" / nombre).is_file(), nombre
    # lo que gasta el plan o sale a la red no entra en la batería
    for prohibido in ("check_delegar", "check_pip_audit", "check_mcp", "--real", "check_gemini"):
        assert prohibido not in codigo
    assert "--asia-2-0" in codigo and "-m', 'pytest'" in codigo


def test_la_bateria_usa_opciones_que_existen_en_cada_check():
    codigo = sin_comentarios(B8 / "bateria.ps1")
    for check, opcion in re.findall(r"test.manual.(check_\w+\.py)'(?:, '([^']+)')?", codigo):
        if opcion.startswith("--"):
            assert opcion in (RAIZ / "test" / "manual" / check).read_text(encoding="utf-8"), (check, opcion)


def test_la_bateria_no_pisa_una_salida_existente_ni_corre_con_modelos_cargados():
    codigo = sin_comentarios(B8 / "bateria.ps1")
    assert "ya existe $Salida" in codigo
    assert "ollama ps" in codigo


@pytest.mark.skipif(shutil.which("powershell") is None, reason="sin PowerShell")
@pytest.mark.parametrize("ruta", SCRIPTS, ids=lambda r: r.name)
def test_los_scripts_parsean(ruta):
    orden = ("$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile($args[0],[ref]$t,[ref]$e);"
             "if($e.Count){$e|%{$_.Message};exit 1}")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "& {" + orden + "}", str(ruta)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
