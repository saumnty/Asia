"""ARTEX · el runbook es la única fuente: se parsea, se valida por forma y su guía se imprime sin levantar nada."""
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.permissions import PermissionEngine
from core.x2 import cableado
from core.x2.lab import banco_pruebas, comando

LAB = Path("C:/lab")


def cerebro(tmp_path, texto=None, flag=True):
    engine = PermissionEngine(folders=[tmp_path])
    brain = SimpleNamespace(settings={"asia_2_x": flag}, sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                            correr_con_permisos=lambda nombre, fn: fn(None))
    if texto is not None:
        ruta = tmp_path / "RB.md"
        ruta.write_text(texto, encoding="utf-8")
        brain.runbook_artex = ruta
    return brain


@pytest.mark.skipif(os.name != "nt", reason="el laboratorio vive en C:\\lab")
def test_el_runbook_real_se_lee_sin_errores_y_todos_sus_pasos_validan():
    rb = banco_pruebas.leer_runbook(SimpleNamespace())
    assert rb.errores == []
    assert [p.id for p in rb.fase("preparar")] == ["camelot-up", "artex-up", "ollama-serve", "red-conectar", "salud-camelot", "salud-ollama"]
    assert [p.id for p in rb.fase("apagar")] == ["artex-stop", "camelot-stop"]
    for p in rb.pasos:
        assert banco_pruebas.validar(p, LAB) is None, p.id
    assert rb.url_iu == "http://localhost:8787"
    assert len(rb.sha) == 64


def test_los_comandos_son_los_del_pedido():
    rb = banco_pruebas.leer_runbook(SimpleNamespace())
    por_id = {p.id: p for p in rb.pasos}
    assert por_id["artex-up"].linea == "docker compose -f docker-compose.yml -f docker-compose.desktop.yml up -d --build"
    assert por_id["artex-up"].cwd == r"C:\lab\artex-src" and por_id["camelot-up"].cwd == r"C:\lab\camelot"
    assert por_id["ollama-serve"].env == (("OLLAMA_HOST", "0.0.0.0:11434"),) and por_id["ollama-serve"].fondo
    assert por_id["red-conectar"].linea == "docker network connect camelot_lab artex-src-artex-1"
    assert por_id["salud-camelot"].ok == "http" and "http://app:8080/actuator/health" in por_id["salud-camelot"].linea
    assert por_id["salud-ollama"].ok == "modelos" and "host.docker.internal:11434/api/tags" in por_id["salud-ollama"].linea
    assert por_id["artex-stop"].linea.endswith(" stop") and por_id["camelot-stop"].linea.endswith(" stop")


def test_guia_imprime_la_seccion_a_e_sin_ejecutar_nada(tmp_path, monkeypatch):
    def prohibido(*a, **k):
        raise AssertionError("lanzó un proceso")
    monkeypatch.setattr(subprocess, "Popen", prohibido)
    monkeypatch.setattr(subprocess, "run", prohibido)
    texto = cableado.comando(cerebro(tmp_path), "/laboratorio artex guia")
    assert texto is not None
    for trozo in ("A. ", "B. ", "C. ", "D. ", "E. ", "System → LLM → Create", "host.docker.internal:11434", "qwen3-ctx16k", "Camelot-lab",
                  "Allow · Domain (exact)", "Message the main agent", "/laboratorio artex apagar", "http://localhost:8787"):
        assert trozo in texto, trozo
    assert "Reglas del laboratorio" not in texto          # no se pasa a la sección siguiente


def test_sin_flag_el_comando_no_existe(tmp_path):
    assert cableado.comando(cerebro(tmp_path, flag=False), "/laboratorio artex guia") is None


def test_artex_es_subcomando_y_el_uso_lo_menciona():
    assert comando.es_subcomando("artex guia") and "artex" in comando.USO
    assert "guia" in banco_pruebas.manejar(SimpleNamespace(), "", PermissionEngine(folders=[]), None)


@pytest.mark.parametrize("linea,motivo", [
    ("docker run --rm --network camelot_lab curlimages/curl http://app:8080", "docker run"),
    ("docker run --rm --pull=never --network host curlimages/curl -s -o /dev/null -w %{http_code} http://app:8080/x", "docker run"),
    ("docker run --rm --pull=never --network bridge curlimages/curl -s -o /dev/null -w %{http_code} http://app:8080/x", "docker run"),
    ("docker run --rm --pull=never --network camelot_lab curlimages/curl -s -o /dev/null -w %{http_code} http://example.com:80/x", "docker run"),
    ("docker run --rm --pull=never --network camelot_lab curlimages/curl -s -o /dev/null -w %{http_code} http://8.8.8.8:80/x", "docker run"),
    ("docker run -v C:/:/h --rm --pull=never --network camelot_lab curlimages/curl", "docker run"),
    ("docker exec artex-src-artex-1 wget -qO- http://evil.example:80/api", "docker exec"),
    ("docker exec artex-src-artex-1 sh -c x", "docker exec"),
    ("docker network connect host artex-src-artex-1", "docker network"),
    ("docker rm -f artex-src-artex-1", "no está entre"),
    ("docker system prune -af", "no está entre"),
    ("powershell -c calc", "solo se aceptan"),
    ("curl http://x", "solo se aceptan"),
    ("ollama pull llama3", "ollama serve"),
])
def test_formas_fuera_de_lo_del_laboratorio_no_validan(linea, motivo):
    paso = banco_pruebas.Paso("preparar", "x", tuple(linea.split()))
    assert motivo in (banco_pruebas.validar(paso, LAB) or "")


@pytest.mark.skipif(os.name != "nt", reason="el laboratorio vive en C:\\lab")
def test_compose_rechaza_rutas_fuera_de_lab_banderas_y_verbos_nuevos():
    def p(linea, cwd=r"C:\lab\camelot"):
        return banco_pruebas.validar(banco_pruebas.Paso("preparar", "x", tuple(linea.split()), cwd), LAB)
    assert p("docker compose -f compose.yml up -d") is None
    assert p("docker compose -f compose.yml up -d", cwd=r"C:\Windows") is not None
    assert p("docker compose -f compose.yml up -d", cwd=r"C:\lab\..\Users") is not None
    assert p("docker compose -f ..\\x.yml up -d") is not None and p("docker compose -f /etc/x.yml up -d") is not None
    assert p("docker compose -f compose.yml down -v") is not None
    assert p("docker compose -f compose.yml up -d --privileged") is not None
    assert p("docker compose -f compose.yml up -d", cwd="") is not None


def test_ollama_solo_serve_con_host_acotado():
    ok = banco_pruebas.Paso("preparar", "o", ("ollama", "serve"), env=(("OLLAMA_HOST", "0.0.0.0:11434"),), fondo=True)
    assert banco_pruebas.validar(ok, LAB) is None
    mala = banco_pruebas.Paso("preparar", "o", ("ollama", "serve"), env=(("PATH", "C:\\x"),), fondo=True)
    assert banco_pruebas.validar(mala, LAB) is not None
    mala = banco_pruebas.Paso("preparar", "o", ("ollama", "serve"), env=(("OLLAMA_HOST", "evil.com:1"),), fondo=True)
    assert banco_pruebas.validar(mala, LAB) is not None


def test_un_runbook_torcido_deja_errores_y_ese_paso_no_existe(tmp_path):
    texto = """
```paso preparar a cwd=C:\\lab\\camelot
docker compose -f compose.yml up -d && calc
```
```paso preparar b
docker network connect camelot_lab x
docker network connect camelot_lab y
```
```paso preparar c raro=1
docker network connect camelot_lab x
```
```paso borrar d
docker network connect camelot_lab x
```
```paso preparar ok
docker network connect camelot_lab x
```
"""
    rb = banco_pruebas.leer_runbook(cerebro(tmp_path, texto))
    assert [p.id for p in rb.pasos] == ["ok"] and len(rb.errores) == 4


def test_runbook_ausente_no_revienta(tmp_path):
    brain = SimpleNamespace(settings={}, runbook_artex=tmp_path / "no_esta.md")
    rb = banco_pruebas.leer_runbook(brain)
    assert rb.pasos == [] and rb.errores
    assert "No encuentro" in banco_pruebas.guia(brain)


def test_la_huella_cambia_si_cambia_cualquier_comando(tmp_path):
    base = "```paso preparar a\ndocker network connect camelot_lab x\n```\n"
    a = banco_pruebas.leer_runbook(cerebro(tmp_path, base)).sha
    assert a == banco_pruebas.leer_runbook(cerebro(tmp_path, base)).sha
    assert a != banco_pruebas.leer_runbook(cerebro(tmp_path, base.replace(" x", " y"))).sha
