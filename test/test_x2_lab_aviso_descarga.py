"""Lote 21-dic (red sin sí) · media: la pregunta de docker compose up dice que puede descargar; lo que no descarga lo sigue diciendo."""
from core.x2.lab import banco_pruebas as bp


def test_up_avisa_que_puede_descargar_imagenes_y_con_build_tambien_las_base():
    t = bp.aviso_descarga("docker compose -f a.yml up -d")
    assert "DESCARGA" in t and "no descarga" not in t.lower() and "base" not in t
    assert "imágenes base y paquetes" in bp.aviso_descarga("docker compose -f a.yml up -d --build")


def test_pull_descarga_y_stop_start_no():
    assert "DESCARGA" in bp.aviso_descarga("docker pull algo") and "DESCARGA" in bp.aviso_descarga("ollama pull modelo")
    for verbo in ("stop", "start", "ps", "restart"):
        assert bp.aviso_descarga(f"docker compose -f a.yml {verbo}") == "No instala ni descarga nada."


def test_la_pregunta_del_arrancador_y_la_del_runbook_usan_el_aviso():
    from pathlib import Path
    import re
    for archivo in ("arrancador.py", "banco_pruebas.py"):
        fuente = (Path(bp.__file__).parent / archivo).read_text(encoding="utf-8")
        assert "aviso_descarga(" in fuente
        assert not re.search(r"detalle=f?\"[^\"]*no instala ni descarga nada", fuente)
