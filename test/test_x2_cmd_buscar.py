"""2.x: /buscar --web con corroboración. Transporte grabado: sin red."""
from types import SimpleNamespace

from core.gastos.libro import LibroGastos
from core.permissions import PermissionEngine
from core.web.busqueda import BRAVE_URL
from core.web.transporte import TransporteGrabado
from core.x2 import cableado

SEARX = "http://127.0.0.1:8888/search"


def si(p, d):
    return "sí", "texto"


def filas(*urls):
    return {"results": [{"url": u, "title": "Hermite", "content": "matemático francés", "engine": "duckduckgo"}
                        for u in urls]}


def cerebro(tmp_path, respuestas, ask=si, **ajustes):
    engine = PermissionEngine(folders=[tmp_path], mode=ajustes.pop("modo", "normal"))
    settings = {"asia_2_x": True, "aprendizaje": {"motores": ["brave", "searxng"], "searxng_url": "http://127.0.0.1:8888"},
                **ajustes}
    libro = LibroGastos(tmp_path / "g.jsonl", {"usd_dia": 1, "usd_mes": 5, "busquedas_dia": 30})
    return SimpleNamespace(settings=settings, transporte_web=TransporteGrabado(respuestas), libro_gastos=libro,
                           sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                           correr_con_permisos=lambda nombre, fn: fn(ask))


def test_dos_dominios_corroboran_y_brave_no_se_pide(tmp_path):
    brain = cerebro(tmp_path, {SEARX: filas("https://a.example.com/x", "https://b.example.org/y")})
    texto = cableado.comando(brain, "/buscar --web quién fue Charles Hermite")
    assert "2 sitios distintos" in texto
    assert not any("api.search.brave.com" in l["url"] for l in brain.transporte_web.llamadas)


def test_un_solo_dominio_no_corrobora(tmp_path):
    brain = cerebro(tmp_path, {SEARX: filas("https://es.example.com/x", "https://en.example.com/y")})
    assert "No corroborado" in cableado.comando(brain, "/buscar --web quién fue Charles Hermite")


def test_en_modo_local_no_sale_nada(tmp_path):
    brain = cerebro(tmp_path, {}, confidential_mode="local")
    assert "local" in cableado.comando(brain, "/buscar --web quién fue Hermite")
    assert not brain.transporte_web.llamadas


def test_lo_personal_no_sale(tmp_path):
    brain = cerebro(tmp_path, {})
    assert "No lo busco" in cableado.comando(brain, "/buscar --web dónde vivo yo")
    assert not brain.transporte_web.llamadas


def test_el_buscar_de_la_biblioteca_no_cambia(tmp_path):
    brain = cerebro(tmp_path, {})
    assert cableado.comando(brain, "/buscar cómo funciona el PID") is None
    assert cableado.comando(brain, "/buscar") is None


# --- Brave, solo en simulado (12-dic) ----------------------------------------------------

def brave(*urls):
    return {"web": {"results": [{"title": "Hermite", "url": u, "description": "matemático francés"} for u in urls]}}


def con_brave(tmp_path, respuestas, ask=si, limites=None, simulado=True):
    brain = cerebro(tmp_path, respuestas, ask=ask,
                    aprendizaje={"motores": ["brave"], "brave_simulado": simulado})

    if limites:
        brain.libro_gastos = LibroGastos(tmp_path / "g.jsonl", limites)

    return brain


def pedidas(brain):
    return [l for l in brain.transporte_web.llamadas if "api.search.brave.com" in l["url"]]


def test_brave_simulado_corrobora_con_dos_dominios_y_apunta_el_gasto(tmp_path, monkeypatch):
    monkeypatch.setenv("BRAVE_API_KEY", "clave-de-verdad-que-no-debe-salir")
    brain = con_brave(tmp_path, {BRAVE_URL: brave("https://a.example.com/x", "https://b.example.org/y")})

    texto = cableado.comando(brain, "/buscar --web quién fue Charles Hermite")

    assert "2 sitios distintos" in texto
    assert [l["headers"]["X-Subscription-Token"] for l in pedidas(brain)] == ["clave-simulada-sin-valor"]
    assert brain.libro_gastos.totales()["usd_dia"] > 0 and "clave" not in (tmp_path / "g.jsonl").read_text("utf-8")


def test_brave_no_pasa_del_tope_de_gasto(tmp_path):
    brain = con_brave(tmp_path, {BRAVE_URL: brave("https://a.test/1")},
                      limites={"usd_dia": 0.001, "usd_mes": 5, "busquedas_dia": 30})

    texto = cableado.comando(brain, "/buscar --web quién fue Charles Hermite")

    assert "presupuesto" in texto and not pedidas(brain)


def test_brave_sin_su_si_no_se_paga(tmp_path):
    brain = con_brave(tmp_path, {BRAVE_URL: brave("https://a.test/1")}, ask=lambda p, d: ("no", "texto"))
    cableado.comando(brain, "/buscar --web quién fue Charles Hermite")

    assert not pedidas(brain) and brain.libro_gastos.totales()["usd_dia"] == 0


def test_brave_con_transporte_real_o_sin_la_opcion_no_entra(tmp_path):
    for n, (simulado, real) in enumerate(((True, True), (False, False))):
        brain = con_brave(tmp_path / str(n), {BRAVE_URL: brave("https://a.test/1")}, simulado=simulado)
        brain.transporte_web.real = real            # un transporte que dice ser real (no abre red: es el grabado)
        cableado.comando(brain, "/buscar --web quién fue Charles Hermite")

        assert not pedidas(brain)
