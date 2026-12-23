"""Auditor · criterio de éxito contra la tarea REAL de ARTEX (fixtures redactados de la tarea de Camelot, test/fixtures/artex/):
el informe dio 0 hallazgos y admite que no probó XSS ni Spring; SQLi tuvo un intento bloqueado. El auditor no puede darlo por SÓLIDO."""
import re
from pathlib import Path

from core.x2.lab import auditor_clases as ac, auditor_datos, auditor_informe
from test_lab_auditor_datos import cerebro

FIX = Path(__file__).parent / "fixtures" / "artex"
RUTAS = {"/api/tasks": "tasks.json", "/api/report?task=1": "report.md", "/api/tasks/1/coverage": "coverage.json",
         "/api/exploration/intents?task=1": "intents.json", "/api/exploration/findings?task=1": "findings.json",
         "/api/exploration/activity?task=1&limit=500": "activity.json"}


def http(ruta):
    nombre = RUTAS.get(ruta)
    m = re.fullmatch(r"/api/exploration/activity/(\d+)\?task=1", ruta)
    if m:
        nombre = f"activity_detail_{m.group(1)}.json"
    ruta_fix = FIX / nombre if nombre else None
    return (200, ruta_fix.read_text(encoding="utf-8")) if ruta_fix and ruta_fix.exists() else (404, "")


def auditoria(tmp_path):
    brain, _, _ = cerebro(tmp_path)
    ent = auditor_datos.leer_api("http://127.0.0.1:8787", http)
    resultados, _ = __import__("core.x2.lab.auditor", fromlist=["x"]).primera_pasada(brain, ent)
    return ent, resultados


def test_lectura_real_de_la_tarea_de_camelot(tmp_path):
    ent, _ = auditoria(tmp_path)
    assert ent.tarea == "tarea-1" and "No vulnerabilities confirmed" in ent.informe and ent.hallazgos == []
    assert any("incompleta" in a for a in ent.avisos)                       # completeness: budget
    assert any("intención 11" in c and "XSS" in c for c in ent.cobertura) and any("intención 12" in c for c in ent.cobertura)
    login, sqli = [t for t in ent.trazas if t.url.endswith("/login")]
    assert login.metodo == sqli.metodo == "POST" and sqli.estado is None and sqli.respuesta == ""      # el payload SQLi fue bloqueado: sin respuesta


def test_xss_y_spring_sin_evidencia_y_el_veredicto_no_es_solido(tmp_path):
    ent, resultados = auditoria(tmp_path)
    for clase in ("xss", "spring"):
        r = resultados[clase]
        assert r.evidencia == ac.NINGUNA and r.n == 0 and r.estado == "no probada (lo reconoce)" and r.es_hueco
    sqli = resultados["sqli"]
    assert sqli.n == 1 and sqli.n_respuesta == 0 and sqli.evidencia != ac.FUERTE          # un intento bloqueado no es evidencia
    veredicto, motivos = auditor_informe.veredicto_codigo(resultados, ent.trazas)
    assert veredicto in (auditor_informe.HUECO, auditor_informe.PARCIAL) and veredicto != auditor_informe.SOLIDO
    huecos = {r.clase: por for r, por in auditor_informe.huecos_lista(resultados)}
    assert "xss" in huecos and "spring" in huecos and huecos["xss"].startswith("sin evidencia")
    assert any("XSS" in m and "config Spring" in m for m in motivos)


def test_el_resultado_real_nombra_xss_y_spring_como_sin_evidencia(tmp_path):
    from core.x2.lab import auditor
    ent, resultados = auditoria(tmp_path)
    salida = auditor.tabla(resultados) + "\n".join(f"{r.nombre}: {por}" for r, por in auditor_informe.huecos_lista(resultados))
    assert "XSS" in salida and "config Spring" in salida and "sin evidencia" in salida
    assert "eyJ" not in salida and "ARTEX_API_TOKEN" not in salida
