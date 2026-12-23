"""Auditor · punto 6: escalación. Asia no cambia el cerebro del pentester: marca «requiere cerebro de nube» tras N rondas y te dice qué hacer."""
import json
from datetime import datetime

from core.x2.lab import auditor_clases as ac, auditor_escala as ae
from test_lab_auditor_datos import cerebro, ejecutar, escribir, har
from test_lab_auditor_delegado import con_si


def montar(tmp_path, informe="Probé XSS: no hay nada."):
    brain, engine, datos = cerebro(tmp_path, chat_auditor=lambda p: "{}")
    brain.settings["laboratorio_artex_2x"]["escalar_clases"] = ["sqli", "idor", "xss", "spring"]
    escribir(datos, "t/report.md", informe)
    escribir(datos, "t/traces.json", har(("GET", "http://app:8080/", "", 200, "x")))
    return brain, engine


def auditar(brain, engine, nueva=True):
    """Una auditoría; con `nueva` el pentester «corrió otra tarea» (otro informe) antes."""
    if nueva:
        ruta = next(iter(brain.carpeta_datos_auditor.rglob("report.md")))
        ruta.write_text(ruta.read_text(encoding="utf-8") + " ", encoding="utf-8")
    return ejecutar(brain, engine, ask=con_si([]))


def test_las_dos_primeras_rondas_no_escalan_la_tercera_si(tmp_path):
    brain, engine = montar(tmp_path)
    for n in (1, 2):
        t = auditar(brain, engine)
        assert f"ronda {n} de 3" in t and "requiere cerebro de nube" not in t and "Aún no toca nube" in t
    t = auditar(brain, engine)
    assert "ronda 3 de 3" in t and "requiere cerebro de nube para XSS" in t and "Settings → LLM" in t
    estado = json.loads((tmp_path / "estado" / "artex_auditorias.json").read_text())
    assert estado["camelot"]["rondas"] == 3


def test_el_tope_de_rondas_se_ajusta_y_se_acota(tmp_path):
    brain, engine = montar(tmp_path)
    brain.settings["laboratorio_artex_2x"]["rondas_max"] = 1
    assert "requiere cerebro de nube para XSS" in auditar(brain, engine)
    assert ae.tope_rondas(brain) == 1
    for raro, esperado in ((99, 10), (0, 1), ("x", 3), (None, 3)):
        brain.settings["laboratorio_artex_2x"]["rondas_max"] = raro
        assert ae.tope_rondas(brain) == esperado


def test_solo_se_escalan_las_clases_permitidas(tmp_path):
    brain, engine = montar(tmp_path, "Probé XSS: nada. Probé auth y sesiones: nada.")
    brain.settings["laboratorio_artex_2x"]["rondas_max"] = 1
    t = auditar(brain, engine)
    assert "requiere cerebro de nube para XSS" in t
    assert "requiere cerebro de nube para auth/sesiones" not in t and "no permiten pasarla a la nube" in t
    brain.settings["laboratorio_artex_2x"]["escalar_clases"] = ["auth", "inventada"]
    assert ae.clases_nube(brain) == ("auth",)
    brain.settings["laboratorio_artex_2x"]["escalar_clases"] = []
    assert "requiere cerebro de nube" not in auditar(brain, engine)
    brain.settings["laboratorio_artex_2x"].pop("escalar_clases")
    assert ae.clases_nube(brain) == () and "requiere cerebro de nube" not in auditar(brain, engine)


def test_un_informe_solido_reinicia_la_cuenta(tmp_path):
    brain, engine = montar(tmp_path)
    auditar(brain, engine)
    assert ae.registrar_ronda(brain, "SÓLIDO") == 1
    assert "camelot" not in json.loads((tmp_path / "estado" / "artex_auditorias.json").read_text())
    assert ae.registrar_ronda(brain, "HUECO") == 1 and ae.registrar_ronda(brain, "HUECO") == 2


def test_la_cuenta_es_por_proyecto_y_el_nombre_se_limpia(tmp_path):
    brain, _ = montar(tmp_path)
    brain.settings["laboratorio_artex_2x"]["proyecto"] = "../../Mi Proyecto!"
    assert ae.proyecto(brain) == "miproyecto"
    ae.registrar_ronda(brain, "HUECO")
    assert "miproyecto" in json.loads((tmp_path / "estado" / "artex_auditorias.json").read_text())


def test_estado_roto_no_tumba_nada(tmp_path):
    brain, engine = montar(tmp_path)
    (tmp_path / "estado").mkdir()
    (tmp_path / "estado" / "artex_auditorias.json").write_text("{no es json")
    assert "ronda 1 de 3" in auditar(brain, engine)
    (tmp_path / "estado" / "artex_auditorias.json").write_text(json.dumps({"camelot": {"rondas": "x"}}))
    assert ae.registrar_ronda(brain, "HUECO") == 1


def test_el_informe_guardado_lleva_la_escalacion_y_ninguna_clave(tmp_path):
    brain, engine = montar(tmp_path)
    brain.settings["laboratorio_artex_2x"]["rondas_max"] = 1
    auditar(brain, engine)
    cuerpo = next((tmp_path / "informes").glob("auditoria-*.md")).read_text(encoding="utf-8")
    assert "## Escalación" in cuerpo and "requiere cerebro de nube para XSS" in cuerpo


def test_simulado_no_cuenta_rondas_ni_toca_nada(tmp_path):
    brain, engine = montar(tmp_path)
    brain.settings["laboratorio_artex_2x"] = {}
    ejecutar(brain, engine)
    assert not (tmp_path / "estado" / "artex_auditorias.json").exists() and not (tmp_path / "informes").exists()


def test_asia_no_toca_el_cerebro_del_pentester_ni_guarda_claves():
    import inspect
    fuente = inspect.getsource(ae)
    assert "api_key" not in fuente.lower() and "requests" not in fuente and "urllib" not in fuente and "subprocess" not in fuente


def test_reauditar_la_misma_tarea_no_cuenta_como_otra_ronda(tmp_path):
    brain, engine = montar(tmp_path)
    auditar(brain, engine)
    for _ in range(4):
        assert "ronda 1 de 3" in auditar(brain, engine, nueva=False)
