"""Los scripts de scripts/b8/ (B8) están preparados para que los corra el usuario, no se ejecutan aquí: se lee su
texto. Que existan los check_* que nombran, que no hagan push ni escriban en config/ o memory/, y que parseen."""
import os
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
    assert {s.name for s in SCRIPTS} >= {"bateria.ps1", "crear_rama_pre_flag.ps1", "ensayar_vuelta_atras.ps1",
                                         "etiquetar_v2_0.ps1", "vuelta_atras_completa.ps1"}


@pytest.mark.parametrize("ruta", SCRIPTS, ids=lambda r: r.name)
def test_ningun_script_hace_push_ni_toca_lo_protegido(ruta):
    codigo = sin_comentarios(ruta)
    # "git push" como orden (al principio de línea o tras ; | & o paréntesis), no dentro de un mensaje.
    assert not re.search(r"(^|[;|&(])\s*&?\s*git\s+push\b", codigo, re.I | re.M)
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


def test_la_bateria_aparta_la_salida_anterior_y_no_corre_con_modelos_cargados():
    codigo = sin_comentarios(B8 / "bateria.ps1")
    assert "Move-SalidaAnterior $Salida" in codigo
    assert "ollama ps" in codigo


def _con_funciones(tmp_path, funciones, cuerpo):
    """Carga solo esas funciones de la batería y corre `cuerpo` en un PowerShell aparte."""
    cabecera = ("$ast = [System.Management.Automation.Language.Parser]::ParseFile('"
                + str(B8 / "bateria.ps1").replace("'", "''") + "', [ref]$null, [ref]$null)\n"
                "$ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $true) |"
                " Where-Object { $_.Name -in " + ",".join(f"'{f}'" for f in funciones) +
                " } | ForEach-Object { Invoke-Expression $_.Extent.Text }\n$ErrorActionPreference = 'Stop'\n")
    guion = tmp_path / "prueba.ps1"
    guion.write_text(cabecera + cuerpo, encoding="utf-8-sig")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(guion)],
                       capture_output=True, text=True, timeout=90)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def _ps(valor):
    return "'" + str(valor).replace("'", "''") + "'"


@pytest.mark.capa_windows
@pytest.mark.skipif(shutil.which("powershell") is None, reason="sin PowerShell")
def test_la_salida_anterior_se_renombra_con_fecha_sin_pisar_otra(tmp_path):
    salida = tmp_path / "b8_bateria.txt"
    cuerpo = f"Move-SalidaAnterior {_ps(salida)}\n"
    for contenido in ("uno", "dos"):
        salida.write_text(contenido, encoding="utf-8")
        os.utime(salida, (1_800_000_000, 1_800_000_000))     # la misma fecha las dos veces
        _con_funciones(tmp_path, ["Move-SalidaAnterior"], cuerpo)
        assert not salida.exists()
    apartadas = sorted(tmp_path.glob("b8_bateria_*.txt"))
    assert [p.read_text(encoding="utf-8") for p in apartadas] == ["uno", "dos"]
    _con_funciones(tmp_path, ["Move-SalidaAnterior"], cuerpo)       # sin archivo anterior no hace nada


@pytest.mark.capa_windows
@pytest.mark.skipif(shutil.which("powershell") is None, reason="sin PowerShell")
def test_un_paso_que_pasa_de_su_tope_muere_con_sus_hijos_y_queda_como_timeout(tmp_path):
    import sys

    nieto = tmp_path / "pid.txt"
    lento = tmp_path / "lento.py"
    lento.write_text("import subprocess, sys, time\n"
                     "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
                     f"open(r'{nieto}', 'w').write(str(p.pid))\n"
                     "print('empezado ✅')\ntime.sleep(120)\n", encoding="utf-8")
    rapido = tmp_path / "rapido.py"
    rapido.write_text("import sys\nprint('hecho → ✅')\nprint(repr(sys.stdin.readline()))\nsys.exit(7)\n",
                      encoding="utf-8")
    salida = tmp_path / "salida.txt"
    cuerpo = (f"$py = {_ps(sys.executable)}\n$Salida = {_ps(salida)}\n"
              f"Write-Host \"a=$(Invoke-Paso 'rapido' @({_ps(rapido)}) 1)\"\n"
              f"Write-Host \"b=$(Invoke-Paso 'lento' @({_ps(lento)}) 0.1)\"\n")
    dicho = _con_funciones(tmp_path, ["Add-Linea", "Invoke-Paso"], cuerpo)

    assert "a=7" in dicho and "b=TIMEOUT" in dicho
    texto_salida = salida.read_text(encoding="utf-8-sig")
    assert "hecho → ✅" in texto_salida and "''" in texto_salida        # la entrada es NUL: fin de archivo
    assert "!! TIMEOUT: lento" in texto_salida and "empezado ✅" in texto_salida
    import psutil

    assert not psutil.pid_exists(int(nieto.read_text()))


# Carga solo las funciones de la batería y sustituye "ollama" por una de mentira: no se toca el Ollama real.
_OLLAMA_FALSO = r"""
$ast = [System.Management.Automation.Language.Parser]::ParseFile('@BATERIA@', [ref]$null, [ref]$null)
$ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $true) |
    Where-Object { $_.Name -in 'Stop-Paso', 'Get-Modelos', 'Clear-Modelos' } | ForEach-Object { Invoke-Expression $_.Extent.Text }
$ErrorActionPreference = 'Stop'
$global:cargados = @(@CARGADOS@)
function ollama {
    $global:LASTEXITCODE = 0
    if ($args[0] -eq 'stop') {
        $nombre = $args[1]
        Write-Host "stop $nombre"
        if (@SE_DESCARGA@) { $global:cargados = @($global:cargados | Where-Object { $_ -ne $nombre }) }
        return
    }
    'NAME    ID    SIZE    PROCESSOR    UNTIL'
    $global:cargados | ForEach-Object { "$_    0edc    2.9 GB    100% GPU    4 minutes from now" }
}
Write-Host "vacio $(Clear-Modelos 2)"
"""


@pytest.mark.capa_windows
@pytest.mark.skipif(shutil.which("powershell") is None, reason="sin PowerShell")
@pytest.mark.parametrize("cargados, se_descarga, esperado", [
    ("", True, ["vacio True"]),
    ("'qwen3:4b', 'nomic-embed-text:latest'", True, ["stop qwen3:4b", "stop nomic-embed-text:latest", "vacio True"]),
    ("'qwen3:4b'", False, ["stop qwen3:4b", "vacio False"]),
], ids=["sin_modelos", "se_descargan", "no_se_vacia"])
def test_la_bateria_descarga_los_modelos_antes_de_cada_check(tmp_path, cargados, se_descarga, esperado):
    guion = tmp_path / "prueba.ps1"
    guion.write_text(_OLLAMA_FALSO.replace("@BATERIA@", str(B8 / "bateria.ps1").replace("'", "''"))
                     .replace("@CARGADOS@", cargados).replace("@SE_DESCARGA@", "$true" if se_descarga else "$false"),
                     encoding="utf-8-sig")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(guion)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.split("\n")[:-1] == esperado
    assert "if (-not (Clear-Modelos))" in sin_comentarios(B8 / "bateria.ps1")


@pytest.mark.capa_windows
@pytest.mark.skipif(shutil.which("powershell") is None, reason="sin PowerShell")
@pytest.mark.parametrize("ruta", SCRIPTS, ids=lambda r: r.name)
def test_los_scripts_parsean(ruta):
    orden = ("$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile($args[0],[ref]$t,[ref]$e);"
             "if($e.Count){$e|%{$_.Message};exit 1}")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "& {" + orden + "}", str(ruta)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


def test_etiquetar_solo_crea_la_etiqueta_local_y_con_condiciones():
    codigo = sin_comentarios(B8 / "etiquetar_v2_0.ps1")
    assert codigo.count("git tag -a") == 1 and "tag -d" not in codigo.replace("(si no se subió: git tag -d", "")
    for condicion in ("'main'", "git status --porcelain", "refs/tags/", "pre-2.0-flag", "PLAN.md", "asia_2_0", "Read-Host"):
        assert condicion in codigo, condicion
    assert not re.search(r"(^|[;|&(])\s*&?\s*git\s+(branch|checkout|commit|reset|push|merge)\b", codigo, re.M)


def test_vuelta_atras_completa_usa_revert_y_aborta_si_hay_conflicto():
    codigo = sin_comentarios(B8 / "vuelta_atras_completa.ps1")
    assert "git revert --no-edit" in codigo and "git revert --abort" in codigo
    assert not re.search(r"(^|[;|&(])\s*&?\s*git\s+(reset|checkout|tag|push|branch|commit)\b", codigo, re.M)
    assert "Read-Host" in codigo and "pre-2.0-flag" in codigo


def test_el_readme_lista_todos_los_scripts():
    readme = (B8 / "README.md").read_text(encoding="utf-8")
    for script in SCRIPTS:
        assert script.name in readme, script.name


def test_wikipedia_exige_11_de_12_y_ninguna_trampa():
    import sys

    sys.path.insert(0, str(RAIZ / "test" / "manual"))
    import check_rag

    base = check_rag.load_base()
    assert check_rag.wikipedia_failures(11, 0, base) == []
    assert check_rag.wikipedia_failures(10, 0, base) != []
    assert check_rag.wikipedia_failures(12, 1, base) != []
    fila = next(linea for linea in (RAIZ / "scripts" / "b8" / "bateria.ps1").read_text(encoding="utf-8-sig").splitlines()
                if "@('check_rag --wikipedia 0'" in linea)
    assert "11/12" in fila and "12/12" not in fila


@pytest.mark.capa_windows
@pytest.mark.skipif(shutil.which("powershell") is None, reason="sin PowerShell")
def test_m_agente_sin_terminal_se_corre_aparte_y_no_es_fallo(tmp_path):
    cuerpo = ("foreach ($c in @(@(0,$false), @(3,$true), @(3,$false), @(1,$true), @('TIMEOUT',$true))) "
              "{ Write-Host (Get-Estado $c[0] $c[1]) }\n")
    dicho = _con_funciones(tmp_path, ["Get-Estado"], cuerpo).split("\n")[:-1]
    assert dicho == ["ok", "se corre aparte", "fallo", "fallo", "fallo"]
    # solo la fila de m_agente lleva la marca
    codigo = sin_comentarios(B8 / "bateria.ps1")
    marcadas = [l for l in codigo.splitlines() if l.strip().startswith("@('check_") and "$true)" in l]
    assert len(marcadas) == 1 and "check_m_agente" in marcadas[0]
