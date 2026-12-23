"""Punto 0 de /laboratorio revisar: el cruce con las fixtures REALES de ARTEX (test/fixtures/artex/) y un fuente-*.md con hallazgos que ARTEX no vio."""
from core.x2.lab import auditor, auditor_cruce as cr
from test_lab_auditor_api_fixtures import auditoria, http, FIX
from test_lab_auditor_datos import cerebro

FUENTE_REAL = """# Laboratorio · revisión de seguridad del código fuente de Camelot

## Hallazgos

### 1. [alta] XSS posible por innerHTML con datos del usuario (CWE-79)

- Dónde: `web/app.js:3`
- **Dato**: el nombre del cliente se pinta con innerHTML sin escapar.

### 2. [media] Endpoints de Spring Actuator expuestos a todo el mundo

- Dónde: `src/main/resources/application.properties:9`
- **Dato**: management.endpoints.web.exposure.include=*
"""


def test_el_cruce_con_la_tarea_real_marca_lo_que_el_codigo_hallo_y_artex_no(tmp_path):
    ent, resultados = auditoria(tmp_path)
    cruces = {c["clase"]: c for c in cr.cruzar(resultados, FUENTE_REAL)}
    assert set(cruces) == {"xss", "spring"}, "XSS y Spring: el código los halló y ARTEX reconoció no haberlos probado"
    for c in cruces.values():
        assert c["no_vio"] is True and c["hallazgos"][0]["donde"]
    assert "web/app.js:3" in cruces["xss"]["hallazgos"][0]["donde"]


def test_clase_que_artex_cubrio_con_evidencia_no_se_marca(tmp_path):
    from core.x2.lab.auditor_datos import Traza
    from core.x2.lab import auditor_clases as ac
    trazas = [Traza("GET", "http://a/q?x=<script>alert(1)</script>", "", "", 200, "<script>alert(1)</script>", "t")]
    r = ac.analizar("Probé XSS con payloads y se reflejan.", [], trazas)
    assert [c for c in cr.cruzar(r, FUENTE_REAL) if c["clase"] == "xss"] == []
