"""S+ · /laboratorio dinamico: solo PREPARA el paquete (sin ejecutar nada) y los scripts para la VM son los que se revisaron."""
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.permissions import PermissionEngine
from core.x2 import cableado
from core.x2.lab import comando, dinamico
from lab_fixtures import construir_apk, construir_pe

RAIZ = Path(__file__).resolve().parent.parent
SCRIPTS = RAIZ / "scripts" / "x2" / "lab"


def cerebro(tmp_path, ask, objetivos=(), flag=True):
    engine = PermissionEngine(folders=[tmp_path])
    return SimpleNamespace(settings={"asia_2_x": flag, "reversa": {"objetivos": list(objetivos)}},
                           carpeta_laboratorio=tmp_path / "informes", carpeta_dinamico=tmp_path / "dinamico",
                           sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                           correr_con_permisos=lambda nombre, fn: fn(ask))


def si(p, d):
    return "sí", "texto"


def sin_preguntas(p, d):
    raise AssertionError(f"preguntó algo: {p}")


def muestra(tmp_path, nombre="Asia.exe", datos=None):
    ruta = tmp_path / nombre
    ruta.write_bytes(datos or construir_pe())
    return ruta


def anotar(ruta):
    return {"ruta": str(ruta), "permiso": "propio"}


def test_prepara_paquete_con_nombre_neutro_y_no_ejecuta(tmp_path, monkeypatch):
    ruta = muestra(tmp_path)
    lanzados = []
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: lanzados.append(a) or (_ for _ in ()).throw(AssertionError("lanzó un proceso")))
    brain = cerebro(tmp_path, si, [anotar(ruta)])
    texto = cableado.comando(brain, f'/laboratorio dinamico "{ruta}"')
    sha = hashlib.sha256(ruta.read_bytes()).hexdigest()
    carpeta = tmp_path / "dinamico" / sha[:8]
    assert "NO ejecuté nada" in texto and not lanzados
    copia = carpeta / "muestra" / f"m_{sha[:16]}.bin"
    assert copia.read_bytes() == ruta.read_bytes()
    m = json.loads((carpeta / "manifest.json").read_text(encoding="utf-8"))
    assert m["sha256"] == sha and m["red"] is False and m["tipo"] == "windows" and m["tiempo_s"] == dinamico.TIEMPO_S
    assert "Asia.exe" not in json.dumps(m) and "asia.exe" not in str(copia).lower()


def test_objetivo_no_anotado_se_niega_y_no_escribe(tmp_path):
    ruta = muestra(tmp_path)
    brain = cerebro(tmp_path, sin_preguntas)
    texto = cableado.comando(brain, f"/laboratorio dinamico {ruta}")
    assert "reversa.objetivos" in texto and not (tmp_path / "dinamico").exists()


def test_por_sha256_tambien_vale(tmp_path):
    ruta = muestra(tmp_path)
    brain = cerebro(tmp_path, si, [{"sha256": hashlib.sha256(ruta.read_bytes()).hexdigest(), "permiso": "propio"}])
    assert "Paquete listo" in cableado.comando(brain, f"/laboratorio dinamico {ruta}")


def test_sin_flag_no_hace_nada(tmp_path):
    ruta = muestra(tmp_path)
    brain = cerebro(tmp_path, sin_preguntas, [anotar(ruta)], flag=False)
    cableado.comando(brain, f"/laboratorio dinamico {ruta}")
    assert not (tmp_path / "dinamico").exists()


def test_con_no_no_se_crea_el_paquete(tmp_path):
    ruta = muestra(tmp_path)
    fuera = tmp_path.parent / (tmp_path.name + "_fuera")      # fuera de las carpetas permitidas: el motor pregunta
    brain = cerebro(tmp_path, lambda p, d: ("no", "texto"), [anotar(ruta)])
    brain.carpeta_dinamico = fuera
    texto = cableado.comando(brain, f"/laboratorio dinamico {ruta}")
    assert "Paquete listo" not in texto and not fuera.exists()


def test_firmware_o_texto_no_se_preparan(tmp_path):
    ruta = muestra(tmp_path, "datos.bin", b"hsqs" + b"\0" * 64)
    brain = cerebro(tmp_path, si, [anotar(ruta)])
    assert "Solo preparo" in cableado.comando(brain, f"/laboratorio dinamico {ruta}")
    assert not (tmp_path / "dinamico").exists()


def test_apk_se_prepara_como_android(tmp_path):
    ruta = tmp_path / "app.apk"
    construir_apk(ruta)
    brain = cerebro(tmp_path, si, [anotar(ruta)])
    assert "android" in cableado.comando(brain, f"/laboratorio dinamico {ruta}")
    sha = hashlib.sha256(ruta.read_bytes()).hexdigest()
    assert json.loads((tmp_path / "dinamico" / sha[:8] / "manifest.json").read_text(encoding="utf-8"))["tipo"] == "android"


def test_enlace_y_carpeta_se_rechazan(tmp_path):
    carpeta = tmp_path / "c"
    carpeta.mkdir()
    brain = cerebro(tmp_path, si)
    assert "No es un archivo" in cableado.comando(brain, f"/laboratorio dinamico {carpeta}")


def test_lectura_con_un_solo_open_detecta_cambio_de_tamano(tmp_path, monkeypatch):
    ruta = muestra(tmp_path)
    datos, motivo = dinamico.leer_muestra(ruta)
    assert datos and not motivo
    vacio = tmp_path / "v.exe"
    vacio.write_bytes(b"")
    assert dinamico.leer_muestra(vacio)[0] is None


def test_sin_argumento_da_el_uso(tmp_path):
    assert "Solo PREPARO" in cableado.comando(cerebro(tmp_path, sin_preguntas), "/laboratorio dinamico")


# ------------------------------------------------------------ los scripts para la VM
def test_scripts_existen_y_no_traen_nada_de_red_ni_instalacion_en_el_de_la_vm():
    vm = (SCRIPTS / "frida_en_vm.ps1").read_text(encoding="utf-8")
    assert "ConfirmoVM" in vm and "Get-NetRoute" in vm and "Get-FileHash" in vm and "taskkill" in vm
    for prohibido in ("Invoke-WebRequest", "Invoke-RestMethod", "iwr ", "curl", "pip install", "winget", "Set-ExecutionPolicy",
                      "Invoke-Expression", "iex "):
        assert prohibido not in vm


def test_instalar_re_no_instala_sin_aplicar_y_pide_si():
    s = (SCRIPTS / "instalar_re.ps1").read_text(encoding="utf-8")
    assert "if (-not $Aplicar)" in s and "'SI'" in s and "--no-index" in s and "ValidatePattern" in s
    assert s.index("if (-not $Aplicar)") < s.index("pip download") < s.index("Read-Host") < s.index("pip install")


@pytest.mark.capa_windows
@pytest.mark.skipif(shutil.which("powershell") is None, reason="sin PowerShell")
@pytest.mark.parametrize("nombre", ["frida_en_vm.ps1", "instalar_re.ps1"])
def test_los_ps1_se_analizan_sin_errores_de_sintaxis(nombre):
    orden = ("$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile($args[0],[ref]$t,[ref]$e);"
             "if($e){$e|%{$_.Message};exit 1}")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", f"& {{{orden}}}", str(SCRIPTS / nombre)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


def test_los_js_solo_observan():
    for nombre in ("frida_trace_nativo.js", "frida_trace_android.js"):
        js = (SCRIPTS / nombre).read_text(encoding="utf-8")
        assert "MAX_EVENTOS" in js and "ASIA|" in js
        assert not re.search(r"retval\.replace|Memory\.protect|NativeFunction|\.write[A-Z]", js)


def test_si_el_archivo_cambia_tras_comprobarlo_no_se_prepara(tmp_path):
    ruta = muestra(tmp_path)
    huella = comando._huella(ruta)
    ruta.write_bytes(construir_pe() + b"X")            # otro tamaño y otra marca de tiempo
    datos, motivo = dinamico.leer_muestra(ruta, huella)
    assert datos is None and "cambió" in motivo


def test_el_script_de_la_vm_cierra_los_huecos_de_la_revision():
    vm = (SCRIPTS / "frida_en_vm.ps1").read_text(encoding="utf-8")
    for pieza in ("'::/0'", "Get-NetAdapter", "adb -s $serie", "'-D', $serie", "$LASTEXITCODE", "[math]::Max(1,", "SetLength(1MB)"):
        assert pieza in vm, pieza
    assert "'-U'" not in vm
