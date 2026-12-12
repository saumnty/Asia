"""Fase B del maratón del 12-dic: lo seguro de la sección 15 de 2x_DISENO.md, con datos simulados (sin red)."""
import re
import subprocess
from pathlib import Path

import pytest

from core import paths
from core.x2 import avisos

RAIZ = Path(__file__).resolve().parent.parent


# --- 13.B: la huella cubre lo que el vigía puede hacer --------------------------------------------------

def vigia():
    return avisos.Vigia("1", "batallas de freestyle", "Ciudad de México", "diario", 9)


@pytest.mark.parametrize("nombre, valor", [
    ("MAX_CONSULTAS_VIGIA_DIA", 50), ("MAX_CONSULTAS_TOTAL_DIA", 500), ("MAX_RESULTADOS", 80),
    ("MAX_AVISOS_POR_CORRIDA", 99), ("DESDE", 0), ("HASTA", 25), ("CANAL_AVISO", "otro"), ("MOTOR_BUSQUEDA", "web"),
])
def test_cambiar_un_tope_o_el_canal_invalida_la_aprobacion(monkeypatch, nombre, valor):
    v = vigia()
    v.aprobado = v.huella()
    assert v.aprobado_vigente

    monkeypatch.setattr(avisos, nombre, valor)

    assert not v.aprobado_vigente


def test_la_huella_sigue_cubriendo_la_frase(monkeypatch):
    v = vigia()
    antes = v.huella()
    v.consulta = "otra cosa"

    assert v.huella() != antes
    assert vigia().huella() == antes


# --- 13.G: SearXNG solo en esta máquina, sin resolver nombres ----------------------------------------------

@pytest.mark.parametrize("url", ["http://127.0.0.1:8888", "http://localhost:8888", "https://[::1]:8888/", "http://127.1.2.3"])
def test_url_de_bucle_local_si(url):
    assert avisos.url_de_bucle_local(url)


@pytest.mark.parametrize("url", [
    "", "http://searx.ejemplo.org", "http://192.168.1.20:8888", "http://10.0.0.5", "http://localhost.evil.com",
    "http://127.0.0.1.evil.com", "ftp://127.0.0.1", "http://", "127.0.0.1:8888", "http://0.0.0.0:8888",
    "http://[::ffff:192.168.1.1]/",
])
def test_url_de_bucle_local_no(url):
    assert not avisos.url_de_bucle_local(url)


def test_el_buscador_de_duet_rechaza_una_ip_de_la_red_de_casa():
    ajustes = {"aprendizaje": {"searxng_url": "http://192.168.1.20:8888", "searxng_engines": ["duckduckgo"]}}

    class Ajustes:
        def get(self, clave, defecto=None):
            return ajustes.get(clave, defecto)

    assert avisos.buscador_searxng(Ajustes(), None) is None


# --- 13.D: un enlace es texto; Duet nunca abre nada ---------------------------------------------------------

def test_duet_no_abre_enlaces_ni_archivos():
    for archivo in ("avisos.py", "avisos_correo.py"):
        codigo = (RAIZ / "core" / "x2" / archivo).read_text(encoding="utf-8")
        assert not re.search(r"webbrowser|os\.startfile|\bstart\s+http|Start-Process|explorer\.exe", codigo), archivo


# --- 13.A: nada de lo que 2.x guarda en el repo puede acabar en un commit --------------------------------

def rutas_de_datos():
    """Cada constante de core/paths.py que cuelga de data/ o logs/ (el archivo, o la carpeta de un archivo)."""
    for nombre, valor in vars(paths).items():
        if nombre.startswith("_") or not isinstance(valor, Path):
            continue

        try:
            relativa = valor.relative_to(RAIZ)
        except ValueError:
            continue

        if len(relativa.parts) > 1 and relativa.parts[0] in ("data", "logs"):
            yield nombre, relativa


def ignorada(relativa: Path) -> bool:
    ruta = relativa.as_posix()
    # Un archivo o una carpeta (se prueba con un archivo dentro, que es lo que Asia escribiría).
    for candidata in (ruta, ruta + "/archivo-de-prueba.json"):
        hecho = subprocess.run(["git", "check-ignore", "-q", "--no-index", candidata], cwd=RAIZ, capture_output=True)
        if hecho.returncode == 0:
            return True
    return False


def test_todo_lo_que_paths_guarda_en_data_o_logs_esta_en_gitignore():
    sin_ignorar = [f"{nombre} → {ruta}" for nombre, ruta in rutas_de_datos() if not ignorada(ruta)]

    assert not sin_ignorar, f"git add . los llevaría a un commit: {sin_ignorar}"


def test_la_prueba_de_gitignore_detecta_una_carpeta_nueva_sin_ignorar():
    assert not ignorada(Path("data/carpeta_inventada_sin_ignorar/datos.json"))


# --- Revisión de Opus (12-dic): los ajustes solo estrechan; el servidor local no usa proxy ---------------------

def test_los_ajustes_no_pueden_subir_los_topes_ni_ensanchar_el_horario():
    from datetime import datetime
    from test_x2_avisos import duet
    import tempfile

    d = duet(Path(tempfile.mkdtemp()), max_consultas_dia=999, max_consultas_total_dia=999, desde=0, hasta=99, tiempo_max_s=9999)

    assert d._tope_vigia() == avisos.MAX_CONSULTAS_VIGIA_DIA and d._tope_total() == avisos.MAX_CONSULTAS_TOTAL_DIA
    assert not d._ventana(datetime(2026, 12, 12, 3, 0)) and d._ventana(datetime(2026, 12, 12, 10, 0))


def test_los_ajustes_si_pueden_estrechar():
    from test_x2_avisos import duet
    import tempfile

    d = duet(Path(tempfile.mkdtemp()), max_consultas_dia=1)

    assert d._tope_vigia() == 1


def test_un_servidor_local_no_pasa_por_el_proxy_del_sistema(monkeypatch):
    import urllib.request

    from core.web import transporte

    manejadores = []
    real = urllib.request.build_opener

    def espia(*args):
        manejadores.append(args)
        raise RuntimeError("parado")

    monkeypatch.setenv("HTTP_PROXY", "http://10.9.9.9:3128")
    monkeypatch.setattr(urllib.request, "build_opener", espia)

    for url, con_proxy_vacio in (("http://127.0.0.1:8888/x", True), ("http://localhost:8888/x", True), ("http://example.org/x", False)):
        manejadores.clear()
        with pytest.raises(Exception):
            transporte.Transporte().get(url)
        vacios = [m for m in manejadores[0] if isinstance(m, urllib.request.ProxyHandler)]
        assert bool(vacios) is con_proxy_vacio, url
