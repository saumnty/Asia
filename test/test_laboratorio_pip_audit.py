"""R4: pip-audit audita sin instalar nada, siempre con una lista nombre==versión (--no-deps --disable-pip): la
unión de lo instalado en el .venv (con pyvenv.cfg), que Asia lee de los METADATA, y las versiones exactas de
requirements.txt; si no hay nada, "no evaluado". Nunca --path ni `pip-audit -r requirements.txt`. Un modo sin
confirmar está desactivado. No se ejecuta ningún pip-audit."""
import shlex
import sys
from pathlib import Path

import pytest

from core.laboratorio import adaptadores as A
from core.laboratorio import reporte as R
from core.permissions import PermissionEngine
from test_laboratorio_corrida import ya_encontrados
from tools import run_command
from tools.run_command import ResultadoComando

PIP = next(a for a in A.ADAPTADORES if a.nombre == "pip-audit")
LIMPIA = '{"dependencies": [{"name": "requests", "version": "2.32.0", "vulns": []}], "fixes": []}'
CON_FALLO = ('{"dependencies": [{"name": "requests", "version": "2.0.0", "vulns": [{"id": "PYSEC-1", '
             '"fix_versions": ["2.32.0"]}]}], "fixes": []}')
REQUISITOS = """# comentario
requests==2.32.0
rich [jupyter] == 13.7.1   # con extras
flask>=3.0
numpy==2.*
pandas==2.2.0 ; python_version > "3.10"
-r otros.txt
-e .
--index-url https://malo.example/simple
https://malo.example/paquete.tar.gz
paquete @ git+https://malo.example/repo.git
certifi==2024.2.2 \\
    --hash=sha256:abc
"""
EXACTAS = ["requests==2.32.0", "rich==13.7.1", "certifi==2024.2.2"]


@pytest.fixture
def repo(tmp_path):
    carpeta = tmp_path / "repo"
    carpeta.mkdir()
    return carpeta


def con_venv(repo, paquetes=(("requests", "2.32.0"),), cfg=True):
    sitio = repo / ".venv" / "Lib" / "site-packages"
    sitio.mkdir(parents=True, exist_ok=True)
    if cfg:
        (repo / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    for nombre, version in paquetes:
        instalar(sitio, nombre, version)
    return sitio


def instalar(sitio, nombre, version, carpeta=None):
    info = sitio / (carpeta or f"{nombre}-{version}.dist-info")
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {nombre}\nVersion: {version}\n\nName: otro\n",
                                   encoding="utf-8")


def con_requisitos(repo, texto=REQUISITOS):
    (repo / "requirements.txt").write_text(texto, encoding="utf-8")


@pytest.fixture
def confirmados(monkeypatch):
    monkeypatch.setattr(A, "MODOS_PIP_AUDIT", frozenset({"venv", "lista"}))


@pytest.fixture
def lanzados(monkeypatch):
    """Lo que llegó a lanzarse, con el contenido del archivo temporal en ese momento."""
    hechos, respuesta = [], {"codigo": 0, "salida": LIMPIA}

    def correr(args, cwd, timeout, max_chars, carpeta, entorno=None):
        archivo = Path(args[args.index("-r") + 1]) if "-r" in args else None
        hechos.append({"args": args, "archivo": archivo,
                       "lineas": archivo.read_text(encoding="utf-8").split() if archivo else None})
        return ResultadoComando(True, respuesta["codigo"], respuesta["salida"])

    monkeypatch.setattr(run_command, "_correr", correr)
    ya_encontrados(monkeypatch)
    monkeypatch.setattr(run_command, "limpiar", lambda *a, **k: 0)
    return hechos, respuesta


def correr(repo, tmp_path, ask=None, **motor):
    adaptador = A.Adaptador(**{**PIP.__dict__, "ejecutable": sys.executable, "modulo": None})
    engine = PermissionEngine(folders=[repo], project_root=tmp_path / "asia", **motor)
    preguntas, alcances = [], {}

    def si(pregunta, detalle=""):
        preguntas.append((pregunta, detalle))
        return (ask or "sí"), "texto"

    hallazgos, nota = adaptador.correr(repo, engine, si, alcances=alcances)
    return hallazgos, nota, alcances.get("pip-audit", ""), preguntas


def test_de_fabrica_ningun_modo_esta_confirmado(repo, tmp_path, lanzados):
    assert A.MODOS_PIP_AUDIT == frozenset()
    con_requisitos(repo)

    for preparar in (lambda: None, lambda: con_venv(repo)):
        preparar()
        hallazgos, nota, _, preguntas = correr(repo, tmp_path)
        assert hallazgos == [] and "desactivado" in nota and A.estado_de(hallazgos, nota) == A.NO_EVALUADO
        assert preguntas == []

    assert lanzados[0] == []


def test_versiones_exactas_deja_fuera_todo_lo_demas(repo):
    con_requisitos(repo)

    exactas, fuera = A.versiones_exactas(repo / "requirements.txt")

    assert exactas == EXACTAS and fuera == 8


def test_con_venv_audita_sus_metadatos_por_la_lista_sin_path_y_puede_ser_limpio(repo, tmp_path, lanzados,
                                                                               confirmados):
    con_venv(repo, [("requests", "2.32.0"), ("Rich", "13.7.1")])
    con_requisitos(repo, "requests==2.32.0\nrich==13.7.1\n")

    hallazgos, nota, alcance, preguntas = correr(repo, tmp_path)

    (lanzado,) = lanzados[0]
    assert "--path" not in lanzado["args"]
    assert lanzado["args"][:4] == [sys.executable, "-I", "-m", "pip_audit"]          # el de Asia, no el del PATH
    assert lanzado["args"][4:-1] == ["-f", "json", "--no-deps", "--disable-pip", "-r"]
    assert sorted(lanzado["lineas"]) == ["Rich==13.7.1", "requests==2.32.0"]
    assert (hallazgos, nota) == ([], "") and "2 paquete(s) instalados en .venv" in alcance
    assert "metadatos" in alcance and "controla el repo" in alcance
    assert "consulta internet" in preguntas[0][1] and alcance in preguntas[0][1]
    assert "Lanza: python -I -m pip_audit" in preguntas[0][1] and lanzado["archivo"].as_posix() in preguntas[0][1]


def test_la_union_audita_las_dos_versiones_en_tandas_y_no_es_limpio(repo, tmp_path, lanzados, confirmados):
    con_venv(repo, [("requests", "2.32.0"), ("certifi", "2023.1.1")])
    con_requisitos(repo)

    hallazgos, nota, alcance, preguntas = correr(repo, tmp_path)

    primera, segunda = lanzados[0]
    assert sorted(primera["lineas"]) == ["certifi==2023.1.1", "requests==2.32.0", "rich==13.7.1"]
    assert segunda["lineas"] == ["certifi==2024.2.2"]                 # ninguna se pierde
    assert len(preguntas) == 2 and A.estado_de(hallazgos, nota) == A.NO_EVALUADO and "no cuenta como limpio" in nota
    assert "2 tandas" in alcance and "8 línea(s)" in nota
    assert "1 versión(es) de requirements.txt no están en el .venv y 1 no coinciden" in nota


def test_un_no_en_la_segunda_tanda_no_es_no_evaluado(repo, tmp_path, lanzados, confirmados):
    con_venv(repo, [("certifi", "2023.1.1")])
    con_requisitos(repo, "certifi==2024.2.2\n")
    respuestas = iter(["sí", "no"])
    adaptador = A.Adaptador(**{**PIP.__dict__, "ejecutable": sys.executable, "modulo": None})
    engine = PermissionEngine(folders=[repo], project_root=tmp_path / "asia")

    hallazgos, nota = adaptador.correr(repo, engine, lambda p, d="": (next(respuestas), "texto"))

    assert len(lanzados[0]) == 1 and A.estado_de(hallazgos, nota) == A.DESCONOCIDO and "tanda 2 de 2" in nota


@pytest.mark.parametrize("cfg", [False, True])
def test_metadatos_inventados_no_tapan_requirements(repo, tmp_path, lanzados, confirmados, cfg):
    """Antes: con un .venv (aun sin pyvenv.cfg) se ignoraba requirements.txt y salía "limpio"."""
    con_venv(repo, [("django", "4.2.0")], cfg=cfg)
    con_requisitos(repo, "django==1.2\n")

    hallazgos, nota, _, _ = correr(repo, tmp_path)

    lineas = [linea for hecho in lanzados[0] for linea in hecho["lineas"]]
    assert "django==1.2" in lineas and ("django==4.2.0" in lineas) == cfg     # sin pyvenv.cfg no es un entorno
    assert A.estado_de(hallazgos, nota) == A.NO_EVALUADO and "no cuenta como limpio" in nota


def test_lo_que_no_se_puede_leer_no_se_sigue_y_se_cuenta(repo, tmp_path, lanzados, confirmados):
    sitio = con_venv(repo)
    fuera = tmp_path / "fuera" / "testigo_de_fuera-1.0.dist-info"
    fuera.mkdir(parents=True)
    (fuera / "METADATA").write_text("Name: testigo-de-fuera\nVersion: 1.0\n", encoding="utf-8")
    (sitio / "algo.egg-link").write_text(f"{fuera.parent}\n.\n", encoding="utf-8")
    (sitio / "viejo-1.0-py3.11.egg-info").mkdir()
    (sitio / "sin_metadata-1.0.dist-info").mkdir()
    instalar(sitio, "nombre raro", "1.0")
    instalar(sitio, "bueno", "1.0; import os", carpeta="version_rara-1.0.dist-info")
    (sitio / "archivo-1.0.dist-info").write_text("Name: x\nVersion: 1\n", encoding="utf-8")
    enlazados = 0
    for nombre, crear in [("enlace-1.0.dist-info", lambda d: d.symlink_to(fuera, target_is_directory=True)),
                          ("union-1.0.dist-info", lambda d: __import__("_winapi").CreateJunction(str(fuera), str(d)))]:
        try:
            crear(sitio / nombre)
            enlazados += 1
        except (OSError, ImportError, AttributeError):
            pass

    hallazgos, nota, _, _ = correr(repo, tmp_path)

    (lanzado,) = lanzados[0]
    assert lanzado["lineas"] == ["requests==2.32.0"] and "testigo" not in str(lanzado["lineas"])
    assert f"{6 + enlazados} entrada(s) de .venv/Lib/site-packages no se pudieron leer" in nota
    assert A.estado_de(hallazgos, nota) == A.NO_EVALUADO and "no cuenta como limpio" in nota


def test_los_topes_hacen_el_resultado_parcial(repo, tmp_path, lanzados, confirmados, monkeypatch):
    sitio = con_venv(repo, [("a", "1.0"), ("b", "1.0")])
    monkeypatch.setattr(A, "MAX_PAQUETES", 1)

    _, nota, _, _ = correr(repo, tmp_path)

    assert len(lanzados[0][0]["lineas"]) == 1 and "1 entrada(s)" in nota and "no miré todas" not in nota
    monkeypatch.setattr(A, "MAX_ENTRADAS_SITIO", 1)
    instalar(sitio, "c", "1.0")

    _, nota, _, _ = correr(repo, tmp_path)

    assert "no miré todas" in nota and "no cuenta como limpio" in nota


def test_un_site_packages_por_una_union_no_se_lee(repo, tmp_path, lanzados, confirmados):
    _winapi = pytest.importorskip("_winapi")
    otro = repo / "otro"
    con_venv(otro)
    (repo / ".venv").mkdir()
    (repo / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    _winapi.CreateJunction(str(otro / ".venv" / "Lib"), str(repo / ".venv" / "Lib"))

    _, nota, _, _ = correr(repo, tmp_path)

    assert "no paso a la lista" in nota and lanzados[0] == []


def test_sin_venv_solo_las_versiones_exactas_sin_resolver_y_no_es_limpio(repo, tmp_path, lanzados, confirmados):
    con_requisitos(repo)

    hallazgos, nota, alcance, _ = correr(repo, tmp_path)

    (lanzado,) = lanzados[0]
    assert lanzado["args"][1:-1] == ["-I", "-m", "pip_audit", "-f", "json", "--no-deps", "--disable-pip", "-r"]
    assert lanzado["lineas"] == EXACTAS and not lanzado["archivo"].exists()          # temporal y borrado
    assert not lanzado["archivo"].is_relative_to(repo)
    assert hallazgos == [] and A.estado_de(hallazgos, nota) == A.NO_EVALUADO and "no cuenta como limpio" in nota
    assert "3 versión(es) exacta(s)" in alcance and "8 línea(s)" in alcance and "sin sus dependencias" in alcance


def test_la_lista_con_una_vulnerabilidad_sale_expuesta(repo, tmp_path, lanzados, confirmados):
    con_requisitos(repo)
    lanzados[1].update(codigo=1, salida=CON_FALLO)

    hallazgos, nota, _, _ = correr(repo, tmp_path)

    assert nota == "" and [h.codigo for h in hallazgos] == ["PYSEC-1"]
    assert A.estado_de(hallazgos, nota) == A.EXPUESTO


@pytest.mark.parametrize("codigo, salida", [
    (2, "error: --disable-pip no existe"), (1, ""), (0, "Traceback"),
    (0, '{"dependencies": [{"name": "x", "skip_reason": "no está en PyPI"}]}'),
])
def test_si_falla_no_vuelve_al_metodo_anterior(repo, tmp_path, lanzados, confirmados, codigo, salida):
    con_requisitos(repo)
    lanzados[1].update(codigo=codigo, salida=salida)

    hallazgos, nota, _, _ = correr(repo, tmp_path)

    assert len(lanzados[0]) == 1 and A.estado_de(hallazgos, nota) == A.DESCONOCIDO
    assert all("--disable-pip" in h["args"] for h in lanzados[0])


@pytest.mark.parametrize("texto, motivo", [
    (None, "no hay .venv (con pyvenv.cfg) ni requirements.txt"), ("flask>=3\n-r x.txt\n", "ninguna versión exacta"),
    ("", "ninguna versión exacta"),
])
def test_sin_nada_que_auditar_no_se_evalua_ni_se_pregunta(repo, tmp_path, lanzados, confirmados, texto, motivo):
    if texto is not None:
        con_requisitos(repo, texto)

    _, nota, _, preguntas = correr(repo, tmp_path)

    assert motivo in nota and preguntas == [] and lanzados[0] == []


def test_un_venv_sin_paquetes_no_pasa_a_la_lista(repo, tmp_path, lanzados, confirmados):
    (repo / ".venv").mkdir()
    (repo / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    con_requisitos(repo)

    _, nota, _, _ = correr(repo, tmp_path)

    assert "no paso a la lista" in nota and lanzados[0] == []


def test_solo_un_modo_confirmado_no_activa_el_otro(repo, tmp_path, lanzados, monkeypatch):
    monkeypatch.setattr(A, "MODOS_PIP_AUDIT", frozenset({"lista"}))
    con_venv(repo)
    con_requisitos(repo)

    _, nota, _, _ = correr(repo, tmp_path)

    assert "del .venv está desactivado" in nota and lanzados[0] == []
    monkeypatch.setattr(A, "MODOS_PIP_AUDIT", frozenset({"venv"}))          # la unión necesita los dos

    assert "de la lista está desactivado" in correr(repo, tmp_path)[1] and lanzados[0] == []


def test_con_un_no_y_en_modo_local_no_corre(repo, tmp_path, lanzados, confirmados):
    con_requisitos(repo)

    assert "sin permiso" in correr(repo, tmp_path, ask="no")[1]
    assert "modo local" in correr(repo, tmp_path, mode="local")[1]
    assert lanzados[0] == []


def test_el_informe_dice_que_reviso(repo, tmp_path, lanzados, confirmados):
    con_requisitos(repo)
    adaptador = A.Adaptador(**{**PIP.__dict__, "ejecutable": sys.executable, "modulo": None})
    engine = PermissionEngine(folders=[repo, tmp_path], project_root=tmp_path / "asia")

    informe = R.analizar(repo, engine, lambda p, d="": ("sí", "texto"), {"laboratorio_repos": [str(repo)]},
                         adaptadores=[adaptador], carpeta=tmp_path / "docs")

    texto = informe.ruta.read_text(encoding="utf-8")
    assert "pip-audit: no evaluado" in texto and "3 versión(es) exacta(s) de requirements.txt" in texto


def test_la_ruta_del_temporal_sobrevive_a_los_espacios(tmp_path):
    ruta = (tmp_path / "con espacios" / "requisitos.txt").as_posix()

    assert shlex.split(A.ORDEN_PIP_AUDIT.format(ruta=shlex.quote(ruta)))[-1] == ruta


# ------------------------------------------------------------ enlaces: nada los sigue al planear

@pytest.fixture
def sin_seguir(monkeypatch):
    """Falla si algo sigue (os.stat, scandir, realpath) una ruta que pase por lo vigilado."""
    vigiladas = []
    stat_real, scandir_real, final_real = A.os.stat, A.os.scandir, getattr(A.os.path, "realpath")

    def comprobar(ruta):
        texto = str(ruta).lower()
        assert not any(texto.startswith(str(v).lower()) for v in vigiladas), f"siguió {ruta}"

    monkeypatch.setattr(A.os, "stat", lambda ruta, *a, **k: comprobar(ruta) or stat_real(ruta, *a, **k))
    monkeypatch.setattr(A.os, "scandir", lambda ruta=".": comprobar(ruta) or scandir_real(ruta))
    monkeypatch.setattr(A.os.path, "realpath", lambda ruta, *a, **k: comprobar(ruta) or final_real(ruta, *a, **k))
    return vigiladas


def test_un_venv_que_es_una_union_no_se_sigue_ni_se_calla(repo, tmp_path, lanzados, confirmados, sin_seguir):
    _winapi = pytest.importorskip("_winapi")
    fuera = tmp_path / "fuera"
    con_venv(fuera)
    con_requisitos(repo, "requests==2.32.0\n")
    _winapi.CreateJunction(str(fuera / ".venv"), str(repo / ".venv"))
    sin_seguir.append(repo / ".venv")

    hallazgos, nota, _, preguntas = correr(repo, tmp_path)

    assert ".venv" in nota and "enlace" in nota and A.estado_de(hallazgos, nota) == A.NO_EVALUADO
    assert lanzados[0] == [] and preguntas == []


def test_un_requirements_que_es_un_enlace_no_se_sigue(repo, tmp_path, lanzados, confirmados, sin_seguir,
                                                      monkeypatch):
    con_requisitos(repo, "django==1.2\n")
    lstat_real = A.os.lstat

    class Enlace:
        st_mode, st_file_attributes, st_size = 0o100644, A.stat.FILE_ATTRIBUTE_REPARSE_POINT, 10

    monkeypatch.setattr(A.os, "lstat", lambda ruta, *a, **k: Enlace() if str(ruta).endswith("requirements.txt")
                        else lstat_real(ruta, *a, **k))
    sin_seguir.append(repo / "requirements.txt")

    hallazgos, nota, _, _ = correr(repo, tmp_path)

    assert "requirements.txt" in nota and "enlace" in nota and A.estado_de(hallazgos, nota) == A.NO_EVALUADO
    assert lanzados[0] == []


def test_un_entorno_que_es_una_union_se_deja_fuera_sin_mirar_dentro(repo, tmp_path, sin_seguir):
    _winapi = pytest.importorskip("_winapi")
    fuera = tmp_path / "fuera"
    con_venv(fuera)
    (repo / "a.py").write_text("A = 1\n", encoding="utf-8")
    _winapi.CreateJunction(str(fuera / ".venv"), str(repo / "venv"))
    _winapi.CreateJunction(str(fuera / ".venv"), str(repo / "otra"))
    sin_seguir.extend([repo / "venv" / "", repo / "otra" / ""])

    assert A.entornos(repo) == ["venv"]
    assert A.rutas_del_proyecto(repo)[0] == ["./a.py"]
