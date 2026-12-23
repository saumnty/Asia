"""Auditor · punto 5: cruce con /laboratorio fuente: lo que el código revela y el pentester dijo que no existía = prueba de informe hueco."""
from core.x2.lab import auditor_clases as ac, auditor_cruce as cr
from test_lab_auditor_datos import cerebro, ejecutar, escribir, har
from test_lab_auditor_delegado import con_si

FUENTE = """# Laboratorio · revisión de seguridad del código fuente de Camelot

## Hallazgos

### 1. [alta] SQL armado con concatenación de cadenas (CWE-89)

- Dónde: `src/main/java/app/UserRepo.java:42`
- Regla: sql · dudoso
- **Dato**: la consulta se arma con + y la entrada del usuario.

### 2. [media] Endpoints de Spring Actuator expuestos sin autenticación

- Dónde: `src/main/resources/application.properties:9`
- **Dato**: management.endpoints.web.exposure.include=*

### 3. [baja] XSS posible por innerHTML

- Dónde: `web/app.js:3`

## Archivos de prueba (aparte; no cuentan en el riesgo)
"""


def test_hallazgos_solo_alta_y_media_con_su_ubicacion():
    h = cr.hallazgos(FUENTE)
    assert [x["nivel"] for x in h] == ["alta", "media"] and h[0]["donde"].endswith("UserRepo.java:42")


def test_prueba_cuando_el_pentester_dijo_que_no_habia_nada_y_el_codigo_lo_revela():
    r = ac.analizar("Probé SQLi: no hay nada. Actuator revisado, no hay nada.", [], [])
    cruces = cr.cruzar(r, FUENTE)
    pruebas = {c["clase"] for c in cruces if c["prueba"]}
    assert pruebas == {"sqli", "spring"}
    arriba = "\n".join(cr.destacado(cruces))
    assert "PRUEBA DE INFORME HUECO" in arriba and "UserRepo.java:42" in arriba and "Actuator" in arriba


def test_pista_cuando_no_lo_cubrio_pero_tampoco_dijo_que_no_habia():
    r = ac.analizar("Sin comentarios sobre inyección.", [], [])
    cruces = cr.cruzar(r, FUENTE)
    assert cruces and not any(c["prueba"] for c in cruces) and cr.destacado(cruces) == []


def test_sin_contradiccion_si_lo_cubrio_con_evidencia_y_no_nego_nada():
    from core.x2.lab.auditor_datos import Traza
    trazas = [Traza("POST", "http://a/q", "", "id=1 union select null", 200, "", "t")]
    r = ac.analizar("Probé SQLi con varios payloads y encontré respuestas distintas.", [], trazas)
    assert [c for c in cr.cruzar(r, FUENTE) if c["clase"] == "sqli"] == []


def test_buscar_elige_el_del_proyecto_el_mas_nuevo_y_no_sigue_rutas(tmp_path):
    brain, _, _ = cerebro(tmp_path)
    carpeta = tmp_path / "informes"
    carpeta.mkdir()
    (carpeta / "fuente-vault-1.md").write_text("x")
    (carpeta / "fuente-camelot-a.md").write_text(FUENTE)
    assert cr.buscar(brain, carpeta).name == "fuente-camelot-a.md"
    brain.settings["laboratorio_artex_2x"]["fuente"] = "fuente-vault-1.md"
    assert cr.buscar(brain, carpeta).name == "fuente-vault-1.md"
    brain.settings["laboratorio_artex_2x"]["fuente"] = "../../config/settings.json"
    assert cr.buscar(brain, carpeta) is None
    brain.settings["laboratorio_artex_2x"].pop("fuente")
    brain.settings["laboratorio_artex_2x"]["proyecto"] = "inexistente"
    assert cr.buscar(brain, carpeta) is None


def montar(tmp_path):
    brain, engine, datos = cerebro(tmp_path, chat_auditor=lambda p: "{}")
    escribir(datos, "tarea/report.md", "Probé SQLi: no hay nada. Revisé Actuator: sin hallazgos.")
    escribir(datos, "tarea/traces.json", har(("GET", "http://app:8080/", "", 200, "x")))
    return brain, engine


def test_el_comando_destaca_la_prueba_arriba_del_veredicto_y_en_el_informe(tmp_path):
    brain, engine = montar(tmp_path)
    escribir(tmp_path / "informes", "fuente-camelot-1.md", FUENTE)
    texto = ejecutar(brain, engine, ask=con_si([]))
    assert texto.index("PRUEBA DE INFORME HUECO") < texto.index("VEREDICTO: HUECO")
    assert "Cruce con fuente-camelot-1.md" in texto
    cuerpo = next((tmp_path / "informes").glob("auditoria-*.md")).read_text(encoding="utf-8")
    assert cuerpo.index("PRUEBA DE INFORME HUECO") < cuerpo.index("## Veredicto") and "## Cruce con el código fuente" in cuerpo


def test_sin_informe_de_codigo_lo_dice_y_sigue(tmp_path):
    brain, engine = montar(tmp_path)
    texto = ejecutar(brain, engine, ask=con_si([]))
    assert "Sin cruce con el código" in texto and "VEREDICTO" in texto and "PRUEBA DE INFORME HUECO" not in texto
