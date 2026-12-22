"""ARTEX · permiso permanente acotado: solo los comandos literales del runbook aprobado, solo en modo real, con veto del motor y bitácora."""
import json
import re

import pytest

from core.permissions import PermissionEngine
from core.permissions.rules import PROHIBIDO, Rule
from core.x2 import cableado
from core.x2.lab import banco_pruebas
from test_lab_artex_preparar import Falso, FalsoOllama, cerebro, responder, PREGUNTAS


def motor(tmp_path, **kw):
    return PermissionEngine(folders=[tmp_path], audit_path=tmp_path / "permisos.jsonl", **kw)


def con_motor(brain, engine):
    brain.sesion_permisos = lambda: type("S", (), {"motor": lambda self: engine})()
    return brain


def aprobar(tmp_path, brain, engine, si=True):
    responder(si)
    return banco_pruebas.manejar(brain, "aprobar", engine, PREGUNTAS["ask"])


def decisiones(tmp_path):
    ruta = tmp_path / "permisos.jsonl"
    return [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines()] if ruta.exists() else []


def test_aprobar_pide_un_si_muestra_los_comandos_y_guarda_la_huella(tmp_path):
    brain, engine = cerebro(tmp_path)
    hechas = responder()
    texto = banco_pruebas.manejar(brain, "aprobar", engine, PREGUNTAS["ask"])
    assert len(hechas) == 1 and "docker compose" in hechas[0][1] and "ollama serve" in hechas[0][1] and "SOLO estos comandos" in hechas[0][1]
    assert "Autorizados por adelantado 7 pasos" in texto and "config\\settings.json" in texto
    datos = json.loads((tmp_path / "estado" / "artex_aprobado.json").read_text())
    assert datos["sha256"] == banco_pruebas.leer_runbook(brain).sha and len(datos["pasos"]) == 7


def test_aprobar_diciendo_no_no_guarda_nada(tmp_path):
    brain, engine = cerebro(tmp_path)
    aprobar(tmp_path, brain, engine, si=False)
    assert not (tmp_path / "estado" / "artex_aprobado.json").exists()


def test_con_la_aprobacion_preparar_corre_sin_preguntar_y_lo_deja_en_las_dos_bitacoras(tmp_path):
    ej = Falso()
    brain, _ = cerebro(tmp_path, ej)
    engine = motor(tmp_path)
    con_motor(brain, engine)
    aprobar(tmp_path, brain, engine)
    hechas = responder()
    texto = cableado.comando(brain, "/laboratorio artex preparar")
    assert texto.startswith("ARTEX listo") and len(hechas) == 1 and "artex-up" in hechas[0][1]      # --build puede bajar imágenes: siempre pregunta
    assert len(ej.llamadas) == 5 and ej.lanzados
    lineas = [json.loads(l) for l in (tmp_path / "logs" / "artex_lab.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(lineas) == 6 and sorted(l["permiso"] for l in lineas) == ["runbook-permanente"] * 5 + ["si"]
    auto = [d for d in decisiones(tmp_path) if d.get("decidio") == "runbook-permanente"]
    assert len(auto) == 5 and all(d["herramienta"] == "comando" and d["decision"] == "permitir" for d in auto)


def test_sin_aprobacion_sigue_preguntando_cada_comando(tmp_path):
    brain, engine = cerebro(tmp_path)
    hechas = responder()
    cableado.comando(brain, "/laboratorio artex preparar")
    assert len(hechas) == 6


def test_con_la_bandera_o_el_ajuste_apagados_aunque_este_aprobado_solo_simula(tmp_path):
    for kw in ({"real": False}, {"flag": False}):
        ej = Falso()
        brain, engine = cerebro(tmp_path, ej)
        brain.settings.update({"asia_2_x": True, "laboratorio_artex_2x": {"real": True}})
        aprobar(tmp_path, brain, engine)
        brain, engine = cerebro(tmp_path, ej, **kw)
        hechas = responder()
        texto = banco_pruebas.manejar(brain, "preparar", engine, PREGUNTAS["ask"])
        assert "SIMULADO" in texto and not ej.llamadas and not ej.lanzados and not hechas


def test_cambiar_un_paso_del_runbook_invalida_la_aprobacion_y_vuelve_a_preguntar(tmp_path):
    ej = Falso()
    brain, engine = cerebro(tmp_path, ej)
    aprobar(tmp_path, brain, engine)
    texto = brain.runbook_artex.read_text(encoding="utf-8").replace("artex-src-artex-1", "otro-contenedor-1", 1)
    brain.runbook_artex.write_text(texto, encoding="utf-8")
    hechas = responder()
    cableado.comando(brain, "/laboratorio artex preparar")
    assert len(hechas) == 6                                       # todos preguntan otra vez
    aprobar(tmp_path, brain, engine)                              # y se vuelve a aprobar con la huella nueva
    hechas = responder()
    cableado.comando(brain, "/laboratorio artex preparar")
    assert len(hechas) == 1                                       # solo artex-up (auto=no)


def test_un_paso_con_auto_no_siempre_pregunta(tmp_path):
    ej = Falso()
    brain, engine = cerebro(tmp_path, ej)
    texto = brain.runbook_artex.read_text(encoding="utf-8").replace("```paso preparar red-conectar ", "```paso preparar red-conectar auto=no ")
    brain.runbook_artex.write_text(texto, encoding="utf-8")
    aprobar(tmp_path, brain, engine)
    hechas = responder()
    cableado.comando(brain, "/laboratorio artex preparar")
    assert len(hechas) == 2 and "red-conectar" in hechas[1][1]


def test_el_veto_del_motor_gana_al_permiso_permanente(tmp_path):
    ej = Falso()
    brain, _ = cerebro(tmp_path, ej)
    engine = motor(tmp_path, rules=[Rule("sin-ollama", PROHIBIDO, "comando", "ejecutar", "*ollama serve*", "no quiero ollama")])
    con_motor(brain, engine)
    aprobar(tmp_path, brain, engine)
    responder()
    texto = cableado.comando(brain, "/laboratorio artex preparar")
    assert "FALLÓ el paso 3" in texto and not ej.lanzados and len(ej.llamadas) == 2


def test_en_modo_local_las_comprobaciones_de_red_no_corren_ni_con_permiso(tmp_path):
    ej = Falso()
    brain, _ = cerebro(tmp_path, ej)
    engine = motor(tmp_path, mode="local")
    con_motor(brain, engine)
    aprobar(tmp_path, brain, engine)
    responder()
    texto = cableado.comando(brain, "/laboratorio artex preparar")
    assert "ARTEX listo" not in texto and not any("curlimages" in " ".join(a) for a, *_ in ej.llamadas)


def test_sin_nadie_presente_el_permiso_permanente_no_corre_nada(tmp_path):
    ej = Falso()
    brain, engine = cerebro(tmp_path, ej)
    aprobar(tmp_path, brain, engine)
    ausente = motor(tmp_path, attended=False)
    assert "sin nadie presente" in banco_pruebas.manejar(brain, "preparar", ausente, None) and not ej.llamadas


def test_apagar_tambien_va_sin_preguntar_pero_parar_ollama_siempre_pregunta(tmp_path):
    ej = FalsoOllama()
    brain, engine = cerebro(tmp_path, ej)
    con_motor(brain, motor(tmp_path))
    banco_pruebas.guardar_estado(brain, {"ollama_pid": 4242})
    aprobar(tmp_path, brain, motor(tmp_path))
    hechas = responder()
    cableado.comando(brain, "/laboratorio artex apagar")
    assert len(ej.llamadas) == 2 and len(hechas) == 1 and "Ollama" in hechas[0][1] and ej.detenidos == [4242]


def test_revocar_quita_el_permiso_por_adelantado(tmp_path):
    brain, engine = cerebro(tmp_path)
    aprobar(tmp_path, brain, engine)
    assert "Quité" in banco_pruebas.manejar(brain, "revocar", engine, None)
    assert "No había" in banco_pruebas.manejar(brain, "revocar", engine, None)
    hechas = responder()
    cableado.comando(brain, "/laboratorio artex preparar")
    assert len(hechas) == 6


def test_un_runbook_con_errores_no_se_aprueba(tmp_path):
    brain, engine = cerebro(tmp_path)
    brain.runbook_artex.write_text(brain.runbook_artex.read_text(encoding="utf-8") + "\n```paso preparar mal\nrm -rf x\n```\n", encoding="utf-8")
    texto = aprobar(tmp_path, brain, engine)
    assert "no ejecuto nada" in texto or "errores" in texto
    assert not (tmp_path / "estado" / "artex_aprobado.json").exists()


@pytest.mark.parametrize("linea", [
    "git push origin main", "pip install requests", "docker pull curlimages/curl", "docker compose -f compose.yml pull",
    "docker compose -f compose.yml up -d --pull always", "docker compose -f ..\\config\\settings.json up -d",
    "ollama pull qwen3", "ollama create x -f y", "docker cp a b", "docker run --rm --pull=never --network camelot_lab -v C:\\:/h curlimages/curl",
    "docker run --rm --network camelot_lab curlimages/curl -s http://app:8080", "curl http://app:8080",
    "docker exec artex-src-artex-1 wget -qO- http://169.254.169.254/",
    "docker exec artex-src-artex-1 wget -qO- http://host.docker.internal:11434/api/tags/../../x",
])
def test_nada_de_esto_puede_entrar_al_permiso_aunque_se_escriba_en_el_runbook(tmp_path, linea):
    paso = banco_pruebas.Paso("preparar", "x", tuple(linea.split()), cwd=str(tmp_path / "lab" / "camelot"))
    assert banco_pruebas.validar(paso, tmp_path / "lab")


def test_la_aprobacion_el_estado_y_la_bitacora_estan_protegidos_contra_escritura_de_otras_herramientas():
    from core import paths
    from core.permissions.engine import escritura_protegida
    for rel in ("data/laboratorio/artex_aprobado.json", "data/laboratorio/artex_estado.json", "logs/artex_lab.jsonl"):
        assert escritura_protegida(paths.PROJECT_ROOT / rel), rel
    assert escritura_protegida(paths.PROJECT_ROOT / "data" / "laboratorio" / "otro.json") is None


def test_cambiar_el_compose_yml_o_el_env_invalida_la_aprobacion(tmp_path):
    carpeta = tmp_path / "lab" / "camelot"
    carpeta.mkdir(parents=True)
    (carpeta / "compose.yml").write_text("services: {}", encoding="utf-8")
    brain, engine = cerebro(tmp_path)
    antes = banco_pruebas.leer_runbook(brain).sha
    (carpeta / "compose.yml").write_text("services: {a: {volumes: ['C:/:/h']}}", encoding="utf-8")
    medio = banco_pruebas.leer_runbook(brain).sha
    (carpeta / ".env").write_text("X=1", encoding="utf-8")
    assert len({antes, medio, banco_pruebas.leer_runbook(brain).sha}) == 3


def test_sin_comprobaciones_de_salud_o_con_tolera_en_ellas_no_hay_listo(tmp_path):
    brain, engine = cerebro(tmp_path)
    base = brain.runbook_artex.read_text(encoding="utf-8")
    quitado = re.sub(r"```paso preparar salud-ollama.*?```", "", base, flags=re.S)
    brain.runbook_artex.write_text(quitado, encoding="utf-8")
    assert "comprobaciones de salud" in banco_pruebas.manejar(brain, "preparar", engine, None)
    brain.runbook_artex.write_text(base.replace("salud-camelot ok=http", "salud-camelot ok=http tolera=error"), encoding="utf-8")
    assert banco_pruebas.leer_runbook(brain).errores


def test_el_entorno_de_los_hijos_no_lleva_docker_ni_compose(monkeypatch):
    monkeypatch.setenv("DOCKER_HOST", "tcp://otro:2375")
    monkeypatch.setenv("COMPOSE_FILE", "x.yml")
    env = banco_pruebas.entorno_limpio()
    assert "DOCKER_HOST" not in env and "COMPOSE_FILE" not in env
