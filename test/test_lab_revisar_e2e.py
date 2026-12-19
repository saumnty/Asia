"""/laboratorio revisar de punta a punta (punto 3): fixtures REALES de ARTEX (test/fixtures/artex/) + un código de ejemplo → informe combinado y veredicto."""
from core.x2 import cableado
from test_lab_revisar import RESPUESTA, codigo, correr, montar


def test_de_punta_a_punta_nombra_las_clases_sin_evidencia_de_artex_y_los_hallazgos_del_codigo(tmp_path, monkeypatch):
    enviados = []
    brain, engine = montar(tmp_path, monkeypatch, delegar=lambda m: enviados.append(m) or RESPUESTA)
    codigo(tmp_path)
    texto = correr(brain, tmp_path)
    md = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    # el informe de ARTEX real dio 0 hallazgos y admitió no probar XSS ni Spring; el código sí los tiene
    assert "VEREDICTO ÚNICO: HUECO" in texto and "## Veredicto único: HUECO" in md
    cruce = md.split("## Lo que el código halló y ARTEX no vio")[1].split("## Clases sin evidencia")[0]
    assert "XSS" in cruce and "config Spring" in cruce and "app.js" in cruce and "application.properties" in cruce
    assert "HTML escrito sin escapar (XSS)" in md and "Spring expone detalles internos" in md and "Consulta SQL armada" in md
    tabla = md.split("## Lo que ARTEX mostró, clase por clase")[1]
    for fila in ("| XSS |", "| config Spring |"):
        linea = next(l for l in tabla.splitlines() if l.startswith(fila))
        assert "reconoce no haberla probado" in linea and "| ninguna |" in linea.lower() or "no probada" in linea
    sin_ambos = md.split("## Clases sin evidencia ni en el código ni en ARTEX")[1].split("## Hallazgos del código")[0]
    assert "IDOR" in sin_ambos
    # de dónde viene cada parte
    assert "| Código (análisis estático) | HUECO |" in md and "| Segunda opinión (Claude) | PARCIAL |" in md
    assert any(f"| ARTEX (informe y evidencia) | {v} |" in md for v in ("HUECO", "PARCIAL"))     # nunca SÓLIDO con este informe real
    assert len(enviados) == 1 and "Falta revisar la subida de archivos" in md
    assert "eyJ" not in md + texto


def test_misma_corrida_sin_proveedor_seguro_sale_provisional_y_lo_dice(tmp_path, monkeypatch):
    brain, engine = montar(tmp_path, monkeypatch)
    codigo(tmp_path)
    texto = correr(brain, tmp_path)
    md = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    assert "(provisional: sin segunda opinión)" in texto and "No hubo segunda opinión" in md and "Segunda opinión (Claude) | sin datos" in md
