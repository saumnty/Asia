"""Las pantallas conectadas: Dispositivos (emparejados, /dispositivos, /pc) y Modelos y gasto (solo lectura)."""
import json

import pytest

from core.gastos.libro import LibroGastos
from core.x2 import panel as pn, panel_real, servidor as sv
from test_x2_confirmar_app import CLAVE, HOST, Armado
from test_x2_escritorio import Brain

MAC = "F4:F5:D8:12:34:56"


def autorizados(tmp):
    (tmp / "autorizados.json").write_text(json.dumps({"version": 1, "dispositivos": [
        {"alias": "tv-sala", "mac": MAC, "instancia": "Chromecast-de-ejemplo"},
        {"alias": "pc-cuarto", "mac": "08:00:27:AA:BB:CC", "instancia": ""}]}), encoding="utf-8")


def leer(a, pantalla):
    return a.servicio.atender(sv.Peticion("GET", f"/panel/{pantalla}", {"Host": HOST, "Authorization": f"Bearer {a.token}"}))


@pytest.fixture
def a(tmp_path):
    autorizados(tmp_path)
    return Armado(tmp_path)


def test_dispositivos_reales_sin_mac_ni_ip_ni_instancia(a):
    r = leer(a, "dispositivos")
    assert r.codigo == 200 and r.datos["ejemplo"] is False
    nombres = [d["nombre"] for d in r.datos["datos"]["dispositivos"]]
    assert nombres == ["Esta computadora", "esta ventana", "teléfono", "tv-sala", "pc-cuarto"]
    texto = json.dumps(r.datos, ensure_ascii=False)
    assert MAC not in texto and "12:34:56" not in texto and "Chromecast" not in texto and a.token not in texto


def test_pc_muestra_nombres_de_carpeta_sin_la_ruta(tmp_path):
    carpeta = tmp_path / "proyectos"
    carpeta.mkdir()
    brain = Brain(tmp_path, {"asia_2_x": True, "mcp_pc": {"carpetas": [str(carpeta)], "binarios": ["git-lfs"]}})
    brain.autorizados_dispositivos = panel_real.dv.Autorizados(tmp_path / "a.json")
    a = Armado(tmp_path)
    pc = panel_real.dispositivos(brain, a.emp).leer("x")["pc"]
    assert pc == {"carpetas": ["proyectos"], "programas": ["git-lfs"]}


def test_leer_no_aparta_un_archivo_roto(a):
    (a.tmp / "autorizados.json").write_text("{roto", encoding="utf-8")
    r = leer(a, "dispositivos")
    assert r.codigo == 200 and r.datos["datos"]["aviso"] and (a.tmp / "autorizados.json").read_text(encoding="utf-8") == "{roto"


def test_olvidar_quita_solo_ese_alias_y_pide_el_si(a):
    r = a.post("red:tv-sala", accion="olvidar")
    assert r.codigo == 202 and MAC not in json.dumps(r.datos) and "tv-sala" in (a.tmp / "autorizados.json").read_text()
    r = a.post("red:tv-sala", accion="olvidar", confirmar=r.datos["confirmar"]["id"])
    assert r.codigo == 200
    lista = json.loads((a.tmp / "autorizados.json").read_text(encoding="utf-8"))["dispositivos"]
    assert [d["alias"] for d in lista] == ["pc-cuarto"]


def test_revocar_esta_ventana_lo_avisa(a):
    r = a.post(f"emp:{a.yo}")
    assert r.codigo == 202 and "ESTA ventana" in r.datos["confirmar"]["detalle"]


def test_agregar_no_pisa_lo_que_la_app_quito(tmp_path):
    autorizados(tmp_path)
    almacen = panel_real.dv.Autorizados(tmp_path / "autorizados.json")
    assert almacen.olvidar("tv-sala", MAC)
    assert almacen.agregar({"alias": "nuevo", "mac": "B8:27:EB:00:00:01", "instancia": ""})
    assert [d["alias"] for d in almacen.cargar()] == ["pc-cuarto", "nuevo"]


def test_modelos_suman_el_libro_y_no_tienen_acciones(tmp_path):
    libro = LibroGastos(tmp_path / "gastos.jsonl", {"usd_mes": 5})
    libro.registrar("cloudflare:debate", 0.25)
    libro.registrar("cloudflare:resumen", 0.25)
    ajustes = {"asia_2_x": True, "ollama_host": "http://localhost:11434", "ollama_model": "modelo-chat",
               "intent_model": "modelo-intencion"}
    brain = Brain(tmp_path, ajustes)
    brain.libro_gastos_2x, brain.contador_claude_2x = libro, tmp_path / "contador.json"
    fuente = panel_real.modelos(brain)
    datos = fuente.leer("x")
    assert datos["gasto"] == [{"nombre": "cloudflare", "usd": 0.5, "llamadas": 2}] and datos["tope"] == 5
    assert [m["nombre"] for m in datos["modelos"]] == ["modelo-chat", "modelo-intencion"] and not fuente.acciones
    panel = pn.Panel({"modelos": fuente})

    for accion, valor in (("usar", None), ("tope", 1)):
        hecho, motivo = panel.accion("modelos", accion, "intent_model", valor, "d1")
        assert not hecho and "todavía no" in motivo

    assert brain.settings == ajustes


def test_fuente_que_falla_da_500_y_no_el_ejemplo(a):
    a.servicio.panel.reales["modelos"] = pn.Fuente(lambda quien: 1 / 0)
    r = leer(a, "modelos")
    assert r.codigo == 500 and "datos" not in r.datos


def test_las_otras_pantallas_siguen_de_ejemplo(a):
    for pantalla in ("agenda", "permisos", "codigo", "memoria", "ajustes"):
        assert leer(a, pantalla).datos["ejemplo"] is True, pantalla


def test_un_fallo_de_lectura_no_aparta_ni_vacia_la_lista(tmp_path, monkeypatch):
    autorizados(tmp_path)
    ruta = tmp_path / "autorizados.json"
    antes, original = ruta.read_bytes(), type(ruta).read_text

    def falla(r, *args, **kw):
        if r == ruta:
            raise PermissionError("ocupado")
        return original(r, *args, **kw)

    monkeypatch.setattr(type(ruta), "read_text", falla)
    almacen = panel_real.dv.Autorizados(ruta)
    assert almacen.cargar() == [] and almacen.error
    assert not almacen.agregar({"alias": "x", "mac": "B8:27:EB:00:00:01", "instancia": ""})
    monkeypatch.undo()
    assert ruta.read_bytes() == antes and list(tmp_path.glob("*.roto*")) == []


def test_una_regla_contra_dispositivos_tambien_frena_la_app(tmp_path):
    autorizados(tmp_path)
    (tmp_path / "permisos.json").write_text(json.dumps({
        "reglas": [{"id": "no", "herramienta": "dispositivos", "efecto": "prohibido"}]}), encoding="utf-8")
    a = Armado(tmp_path)
    assert a.post("red:tv-sala", accion="olvidar").codigo == 400


def test_el_tope_con_externos_es_el_fijo(tmp_path):
    brain = Brain(tmp_path, {"asia_2_x": True, "ollama_host": "localhost:11434", "ollama_model": "m",
                             "proveedores_2x": {"externos": ["gemini"]}})
    brain.libro_gastos_2x = LibroGastos(tmp_path / "g.jsonl")
    brain.contador_claude_2x = tmp_path / "c.json"
    datos = panel_real.modelos(brain).leer("x")
    assert datos["tope"] == 5 and datos["modelos"][0]["donde"] == "en tu computadora"
