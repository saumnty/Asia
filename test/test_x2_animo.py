"""2.x: afecto, capas 1 a 3, en simulado. Sin modelos, sin red."""
import json
from datetime import date
from types import SimpleNamespace

import pytest

from core import paths
from core.permissions import PermissionEngine
from core.permissions.engine import PROTECTED_READ
from core.x2 import animo, cableado

ON = {"asia_2_x": True, "animo_registro": True}


@pytest.mark.parametrize("texto, emocion, intensidad", [
    ("estoy muy frustrado con esto", "frustrado", 4), ("estoy un poco triste", "triste", 2),
    ("ando cansada", "cansado", 3), ("qué padre, por fin salió", "contento", 3), ("otra vez no", "frustrado", 3),
    ("me siento tranquilo", "tranquilo", 3), ("estoy super nervioso, no voy a llegar", "ansioso", 4),
    ("me quiero morir", "triste", 5)])
def test_el_mapa_de_emociones(texto, emocion, intensidad):
    e = animo.estimar(texto)
    assert (e.emocion, e.intensidad) == (emocion, intensidad)


@pytest.mark.parametrize("texto", [
    "el proceso está muerto", "maté el hilo", "no estoy enojado", "nunca me siento triste", "mi amigo está triste",
    "el personaje dice «estoy harto»", "compila el proyecto", "la señal está fundida"])
def test_lo_que_no_es_tu_animo_queda_en_neutral(texto):
    assert animo.estimar(texto).emocion == animo.NEUTRAL


def test_orden_correccion_reglas_modelo_voz():
    modelo = lambda t: {"emocion": "triste", "intensidad": 5}
    assert animo.estimar("estoy feliz", correccion="cansado").emocion == "cansado"
    assert animo.estimar("estoy feliz", modelo=modelo).emocion == "contento"
    por_modelo = animo.estimar("hmm", modelo=modelo)
    assert (por_modelo.emocion, por_modelo.intensidad, por_modelo.fuente) == ("triste", 3, "modelo")
    assert animo.estimar("hmm", voz={"volumen": 2, "velocidad": 2}).emocion == animo.NEUTRAL       # la voz sola, nada
    assert animo.estimar("estoy harto", voz={"volumen": 1.4, "velocidad": 1.3}).intensidad == 4
    assert animo.estimar("estoy triste", voz={"volumen": 1.4, "velocidad": 1.3}).intensidad == 2
    assert animo.estimar("hmm", modelo=lambda t: 1 / 0).emocion == animo.NEUTRAL


def test_el_tono():
    assert animo.ajuste(animo.estimar("hola")) == animo.Ajuste()
    harto = animo.ajuste(animo.estimar("estoy muy harto"))
    assert "un solo paso" in harto.instruccion and harto.callar
    assert animo.ajuste(animo.estimar("estoy muy harto"), silencio=True) == animo.Ajuste()
    assert "profesional" in animo.ajuste(animo.estimar("me quiero morir")).instruccion
    assert "profesional" not in animo.ajuste(animo.estimar("estoy triste")).instruccion
    assert animo.ajuste(animo.estimar("estoy un poco cansado")) == animo.Ajuste()
    dudoso = animo.ajuste(animo.Estimacion("triste", 3, 0.3, "pista"))
    assert dudoso.preguntar and not dudoso.callar


def registro(tmp_path, dia=date(2026, 12, 14)):
    return animo.Registro(tmp_path / "animo.jsonl", hoy=lambda: dia)


def test_el_registro_no_guarda_frases_y_esta_apagado(tmp_path):
    r = registro(tmp_path)
    e = animo.estimar("estoy muy triste por Fulano")
    assert not r.anotar({"asia_2_x": True}, e) and not r.anotar({"animo_registro": True}, e) and not r.ruta.exists()
    assert r.anotar(ON, e)
    texto = r.ruta.read_text(encoding="utf-8")
    assert "Fulano" not in texto
    assert set(json.loads(texto)) == {"fecha", "emocion", "intensidad", "confianza", "corregida"}
    assert not r.anotar(ON, animo.estimar("hola"))


def test_caduca_se_ve_y_se_borra(tmp_path):
    registro(tmp_path, date(2026, 8, 1)).anotar(ON, animo.estimar("estoy triste"))
    registro(tmp_path, date(2026, 11, 30)).anotar(ON, animo.estimar("estoy feliz"))
    hoy = registro(tmp_path)
    hoy.anotar(ON, animo.estimar("estoy cansado"))
    assert [f["fecha"] for f in hoy.ver()] == ["2026-11-30", "2026-12-14"]
    assert hoy.borrar("2026-11") == 1 and len(hoy.ver()) == 1
    assert hoy.borrar() == 1 and hoy.ruta.read_text(encoding="utf-8") == ""


def test_el_comando(tmp_path):
    engine = PermissionEngine(folders=[tmp_path])
    brain = SimpleNamespace(settings=ON, registro_animo=registro(tmp_path),
                            sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                            correr_con_permisos=lambda nombre, fn: fn(lambda p, d: ("sí", "texto")))
    assert "No hay nada" in cableado.comando(brain, "/animo")
    assert cableado.comando(brain, "/animo soy cansado") == "Anotado."
    assert "cansado 3/5 (lo dijiste tú)" in cableado.comando(brain, "/animo 2026-12")
    assert cableado.comando(brain, "/animo soy eufórico") == animo.USO
    assert cableado.comando(brain, "/animo borrar todo") == "Borradas: 1."
    assert cableado.comando(SimpleNamespace(settings={}), "/animo") is None
    # Borrar pasa por el motor (pregunta antes), con un nombre genérico: nada de ánimo (ni la palabra) queda en la bitácora de permisos.
    auditoria = paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8").lower() if paths.PERMISSIONS_AUDIT_FILE.exists() else ""
    assert "animo" not in auditoria and "ánimo" not in auditoria and "cansado" not in auditoria


def test_el_registro_esta_protegido_de_las_herramientas():
    assert "data/afecto/animo.jsonl" in PROTECTED_READ


def test_nada_de_esto_toca_proveedores_ni_permisos():
    fuente = (paths.PROJECT_ROOT / "core" / "x2" / "animo.py").read_text(encoding="utf-8")
    assert "providers" not in fuente and "core.permissions" not in fuente and "requests" not in fuente


def test_el_registro_no_se_lee_ni_se_recorre(tmp_path, monkeypatch):
    from core.permissions import Request
    from core.paths import iter_files
    from tools.file_tool import FileTool

    monkeypatch.setattr(paths, "PROJECT_ROOT", tmp_path)
    carpeta = tmp_path / "data" / "afecto"
    carpeta.mkdir(parents=True)

    for nombre in ("animo.jsonl", "estado.json"):
        (carpeta / nombre).write_text('{"emocion": "ansioso"}\n', encoding="utf-8")

    (tmp_path / "data" / "otro.json").write_text('{"nota": "ansioso no"}\n', encoding="utf-8")
    herramienta = FileTool()
    herramienta.base_dir = tmp_path

    for ruta in ("data/afecto/animo.jsonl", "data/afecto/estado.json", "DATA/Afecto/animo.jsonl::$DATA"):
        assert "ansioso" not in herramienta.read_file(ruta), ruta
        assert "ansioso" not in herramienta.read_file_preview(ruta), ruta

    for carpeta_pedida in (".", "data", "data/afecto"):
        assert '"ansioso"' not in herramienta.search_text("ansioso", carpeta_pedida)
        assert '"ansioso"' not in herramienta.read_folder_context(carpeta_pedida)

    vistos = {p.name for p in iter_files(tmp_path, set())}
    assert "otro.json" in vistos and not vistos & {"animo.jsonl", "estado.json"}

    motor = PermissionEngine(folders=[tmp_path], project_root=tmp_path)

    for ruta in (carpeta / "estado.json", carpeta):
        assert not motor.authorize(Request("archivos", "leer", str(ruta)), None).permitido, ruta
