"""Los scripts de Cloudflare son para que los corras tú: aquí solo se comprueba que se leen bien y que no hacen nada sin -Aplicar,
sin guardar ni imprimir el token y sin abrir puertos. Nunca se ejecutan."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

CARPETA = Path(__file__).resolve().parent.parent / "scripts" / "x2" / "cloudflare"
PS1 = sorted(CARPETA.glob("*.ps1"))


def texto(nombre):
    return (CARPETA / nombre).read_text(encoding="utf-8")


def test_estan_los_cuatro_y_la_plantilla():
    assert {p.name for p in PS1} == {"access_politica.ps1", "crear_tunel.ps1", "instalar_cloudflared.ps1"}
    assert (CARPETA / "worker_avisos.js").is_file() and (CARPETA / "wrangler.toml.ejemplo").is_file()


@pytest.mark.parametrize("ps1", PS1, ids=lambda p: p.name)
def test_simulacro_por_defecto_y_pide_si(ps1):
    t = ps1.read_text(encoding="utf-8")
    assert "[switch] $Aplicar" in t and "if (-not $Aplicar)" in t and "'SI'" in t
    primera_accion = min(i for i in (t.find("\nwinget install --exact"), t.find("\n& cloudflared"), t.find("= Invoke-RestMethod")) if i >= 0)
    assert t.index("if (-not $Aplicar)") < primera_accion


@pytest.mark.capa_windows
@pytest.mark.skipif(shutil.which("powershell") is None, reason="sin PowerShell")
@pytest.mark.parametrize("ps1", PS1, ids=lambda p: p.name)
def test_los_ps1_se_analizan_sin_errores(ps1):
    orden = ("$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile($args[0],[ref]$t,[ref]$e);"
             "if($e){$e|%{$_.Message};exit 1}")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", f"& {{{orden}}}", str(ps1)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


def test_el_token_nunca_se_imprime_ni_va_de_argumento():
    t = texto("access_politica.ps1")
    assert "$env:CLOUDFLARE_API_TOKEN" in t and "param(" in t
    parametros = t[t.index("param("):t.index(")\nSet-StrictMode")]
    assert "Token" not in parametros
    assert not re.search(r"Write-(Host|Output)[^\n]*\$env:CLOUDFLARE_API_TOKEN", t)
    assert "mfa" in t and "allow" in t


def test_el_tunel_solo_llega_a_loopback_y_no_instala_servicio():
    t = texto("crear_tunel.ps1")
    assert "http://127.0.0.1:" in t and "http_status:404" in t
    for prohibido in ("service install", "0.0.0.0", "New-NetFirewallRule", "netsh"):
        assert prohibido not in t
    assert ".cloudflared" in t and "C:\\Asia" not in t.replace("NO en C:\\Asia", "")


def test_el_worker_verifica_firma_y_no_recibe_conexiones_hacia_asia():
    js = texto("worker_avisos.js")
    for pieza in ("crypto.subtle", "MAX_CUERPO", "VENTANA_S", "iguales(", "/recoger"):
        assert pieza in js
    assert "ASIA_AVISO_SECRETO" in js and "env.ASIA_AVISO_SECRETO" in js
    assert not re.search(r"(secret|secreto|token)\w*\s*[:=]\s*['\"][A-Za-z0-9]{12,}", js, re.I)      # sin secretos escritos


@pytest.mark.skipif(shutil.which("node") is None, reason="sin node")
def test_el_worker_se_analiza_como_modulo(tmp_path):
    copia = tmp_path / "w.mjs"
    copia.write_text(texto("worker_avisos.js"), encoding="utf-8")
    r = subprocess.run(["node", "--check", str(copia)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_la_plantilla_no_lleva_secretos():
    t = texto("wrangler.toml.ejemplo")
    assert "secret put" in t and "<ID-de-tu-KV>" in t and not re.search(r"token|secret\s*=", t.replace("secret put", ""), re.I)


def test_el_worker_firma_la_ruta_no_repite_nonces_y_firma_lo_que_entrega():
    js = texto("worker_avisos.js")
    for pieza in ("datos.ruta !== ruta", "expirationTtl", "Number.isFinite", "x-respuesta-firma", "VENTANA_S = 60"):
        assert pieza in js, pieza
