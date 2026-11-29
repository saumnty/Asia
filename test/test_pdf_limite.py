"""R8 (decisión 14): el límite de tiempo del PDF detiene de verdad la lectura: el proceso que lee muere."""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from core import formatos
from core.formatos import leer_documento
from test_formatos import hacer_pdf

RAIZ = Path(__file__).resolve().parents[1]

# Un "lector" que no acaba nunca y va dejando señales de que sigue vivo.
SIN_FIN = """import time
while True:
    with open(r"{latido}", "a") as f:
        f.write(".")
    time.sleep(0.05)
"""


def lector_sin_fin(tmp_path, monkeypatch, segundos=2.0):
    latido = tmp_path / "latido.txt"
    lector = tmp_path / "lector_sin_fin.py"
    lector.write_text(SIN_FIN.format(latido=latido), encoding="utf-8")
    monkeypatch.setattr(formatos, "LECTOR_PDF", lector)
    monkeypatch.setattr(formatos, "PDF_SEGUNDOS", segundos)
    monkeypatch.setattr(formatos, "pdf_disponible", lambda: "pypdf")
    return latido


def test_pasado_el_limite_el_proceso_muere_y_no_queda_nada_leyendo(tmp_path, monkeypatch):
    latido = lector_sin_fin(tmp_path, monkeypatch, segundos=3.0)
    ruta = hacer_pdf(tmp_path / "a.pdf")
    inicio = time.monotonic()

    doc = leer_documento(ruta)

    assert time.monotonic() - inicio < 30
    assert doc.texto == "" and any("detuve la lectura" in a for a in doc.avisos)
    tras_volver = latido.stat().st_size
    assert tras_volver > 0                  # estaba corriendo
    time.sleep(1.0)
    assert latido.stat().st_size == tras_volver      # y ya no


def test_cancelar_tambien_lo_mata(tmp_path, monkeypatch):
    import subprocess

    latido = lector_sin_fin(tmp_path, monkeypatch, segundos=60)
    original = subprocess.Popen.wait
    llamadas = []

    def espera_cancelada(self, timeout=None):
        if not llamadas:
            llamadas.append(1)
            limite = time.monotonic() + 20
            while not latido.exists() and time.monotonic() < limite:
                time.sleep(0.05)
            raise KeyboardInterrupt
        return original(self, timeout=timeout)

    monkeypatch.setattr(subprocess.Popen, "wait", espera_cancelada)

    with pytest.raises(KeyboardInterrupt):
        formatos._correr_lector("pypdf", hacer_pdf(tmp_path / "a.pdf"))

    tras_volver = latido.stat().st_size
    time.sleep(1.0)
    assert latido.stat().st_size == tras_volver


@pytest.mark.skipif(os.name != "nt", reason="job object de Windows")
def test_si_asia_muere_de_golpe_el_lector_muere_con_ella(tmp_path):
    latido = tmp_path / "latido.txt"
    lector = tmp_path / "lector_sin_fin.py"
    lector.write_text(SIN_FIN.format(latido=latido), encoding="utf-8")
    ruta = hacer_pdf(tmp_path / "a.pdf")
    programa = ("import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); from core import formatos; "
                "formatos.LECTOR_PDF = Path(sys.argv[2]); formatos._correr_lector('pypdf', sys.argv[3])")
    asia = subprocess.Popen([sys.executable, "-c", programa, str(RAIZ), str(lector), str(ruta)])
    limite = time.monotonic() + 25

    while not latido.exists() and time.monotonic() < limite:
        time.sleep(0.05)

    assert latido.exists()
    # Sin /T: se mata a "Asia" y no a sus hijos. En un venv, su python.exe es un lanzador con su propio job.
    subprocess.run(["taskkill", "/F", "/PID", str(asia.pid)], check=True, capture_output=True)
    asia.wait(timeout=10)
    time.sleep(1.5)
    tras_morir = latido.stat().st_size
    time.sleep(1.0)
    assert latido.stat().st_size == tras_morir


def test_un_lector_que_se_cae_avisa_sin_tumbar_a_asia(tmp_path, monkeypatch):
    lector = tmp_path / "roto.py"
    lector.write_text("raise SystemExit(3)\n", encoding="utf-8")
    monkeypatch.setattr(formatos, "LECTOR_PDF", lector)
    monkeypatch.setattr(formatos, "pdf_disponible", lambda: "pypdf")

    doc = leer_documento(hacer_pdf(tmp_path / "a.pdf"))

    assert doc.texto == "" and any("no se pudo leer" in a for a in doc.avisos)


def test_un_pdf_danado_da_el_motivo(tmp_path):
    pytest.importorskip("pypdf")
    ruta = tmp_path / "malo.pdf"
    ruta.write_bytes(b"%PDF-1.4\nesto no es un pdf")

    doc = leer_documento(ruta)

    assert doc.texto == "" and any("no se pudo leer" in a for a in doc.avisos)


def test_un_pdf_normal_se_lee_con_acentos(tmp_path):
    pytest.importorskip("pypdf")

    doc = leer_documento(hacer_pdf(tmp_path / "bien.pdf", "La turbina gira"))

    assert doc.paginas == 1 and "turbina" in doc.texto
