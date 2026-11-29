"""B4: la clave de Brave no sigue una redirección a otro servidor, y la prueba de humo real (check_aprender
--real) comprobada con dobles: ni una conexión, ni Ollama, ni logs/ real."""
import importlib.util
import json
import sys
import urllib.request
from pathlib import Path

import pytest

from core.gastos.libro import LibroGastos
from core.permissions import audit
from core.web.transporte import ErrorTransporte, TransporteGrabado, _Redirecciones

RAIZ = Path(__file__).resolve().parents[1]
CLAVE = "BSA-CLAVE-FALSA-123456"
PUBLICA = lambda servidor: ["93.184.216.34"]


def cargar():
    nombre = "check_aprender"
    if nombre not in sys.modules:
        spec = importlib.util.spec_from_file_location(nombre, RAIZ / "test" / "manual" / f"{nombre}.py")
        modulo = importlib.util.module_from_spec(spec)
        sys.modules[nombre] = modulo
        spec.loader.exec_module(modulo)
    return sys.modules[nombre]


def redirigir(destino, origen="https://api.search.brave.com/res/v1/web/search?q=x"):
    peticion = urllib.request.Request(origen, headers={"X-Subscription-Token": CLAVE, "Accept": "application/json",
                                                       "User-Agent": "Asia", "Authorization": "Bearer " + CLAVE})
    return _Redirecciones(PUBLICA).redirect_request(peticion, None, 302, "Found", {}, destino)


@pytest.mark.parametrize("destino", ["https://otro.example/robo", "https://api.search.brave.com.mal.example/x",
                                     "https://api.search.brave.com:8443/x", "https://sub.search.brave.com/x"])
def test_a_otro_servidor_no_viaja_ninguna_clave(destino):
    nueva = redirigir(destino)

    assert CLAVE not in json.dumps({**nueva.headers, **nueva.unredirected_hdrs})
    assert {n.lower() for n in nueva.headers} == {"accept", "user-agent"}


def test_al_mismo_servidor_la_clave_sigue():
    nueva = redirigir("https://API.search.brave.com/otra")

    assert CLAVE in nueva.headers.values()


def test_a_http_sin_cifrar_se_niega():
    with pytest.raises(ErrorTransporte):
        redirigir("http://api.search.brave.com/x")


def test_fugas_de_clave_nombra_el_archivo_y_no_la_clave(tmp_path):
    modulo = cargar()
    (tmp_path / "a.jsonl").write_text("nada", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.log").write_text(f"error {CLAVE}", encoding="utf-8")

    fugas = modulo.fugas_de_clave(tmp_path, CLAVE)

    assert [Path(f).name for f in fugas] == ["b.log"] and CLAVE not in " ".join(fugas)
    assert modulo.fugas_de_clave(tmp_path, "") == []


def brave_grabado():
    filas = [{"url": f"https://{d}/hermite", "title": "Hermite", "description": "x"} for d in
             ("uno.example", "dos.example")]
    cita = "Charles Hermite publicó su fórmula de interpolación en 1878."
    paginas = {f"https://uno.example/hermite": f"<html><body><p>{cita} Era matemático francés.</p></body></html>",
               f"https://dos.example/hermite": f"<html><body><h1>Historia</h1><p>Se sabe que: {cita}</p></body></html>"}
    transporte = TransporteGrabado({"https://api.search.brave.com/res/v1/web/search": {"web": {"results": filas}},
                                    **paginas})
    modelo = lambda prompt: json.dumps([{"afirmacion": "Charles Hermite publicó su fórmula de interpolación en 1878",
                                         "cita": cita}], ensure_ascii=False)
    return transporte, modelo


def test_la_prueba_de_humo_cumple_con_dos_fuentes_anota_el_gasto_y_no_filtra_la_clave(tmp_path):
    modulo = cargar()
    transporte, modelo = brave_grabado()
    libro = LibroGastos(limites={"usd_dia": 1, "usd_mes": 5, "busquedas_dia": 30})
    preguntas = []

    def ask(pregunta, detalle=""):
        preguntas.append(pregunta)
        return "sí", "texto"

    resultado = modulo.correr_real("brave", "cuándo publicó Hermite su interpolación", ask, tmp_path, transporte,
                                   modelo, {"dominios": {"uno.example": 0.9}}, libro, resolver=PUBLICA,
                                   entorno={"BRAVE_API_KEY": CLAVE})

    assert resultado["ok"], resultado
    assert resultado["hechos"][0]["fuentes"] == 2 and resultado["usados"] == ["brave"]
    assert len(preguntas) >= 2                                   # la consulta (de pago) y las descargas
    assert CLAVE not in json.dumps(resultado, ensure_ascii=False)
    from core import paths
    assert "busqueda:brave" in paths.SPEND_FILE.read_text(encoding="utf-8")      # el gasto queda anotado
    assert modulo.fugas_de_clave(paths.SPEND_FILE.parent, CLAVE) == []
    assert any(e["herramienta"] == "web" for e in audit.recent_entries(limit=0))


def test_si_dices_que_no_no_sale_nada(tmp_path):
    modulo = cargar()
    transporte, modelo = brave_grabado()
    libro = LibroGastos(limites={"usd_dia": 1, "usd_mes": 5, "busquedas_dia": 30})

    resultado = modulo.correr_real("brave", "cuándo publicó Hermite su interpolación", lambda p, d="": ("no", "texto"),
                                   tmp_path, transporte, modelo, {}, libro, resolver=PUBLICA,
                                   entorno={"BRAVE_API_KEY": CLAVE})

    assert not resultado["ok"] and transporte.llamadas == []


def test_sin_clave_brave_no_esta_disponible(tmp_path):
    modulo = cargar()
    transporte, modelo = brave_grabado()

    resultado = modulo.correr_real("brave", "x y z", lambda p, d="": ("sí", "texto"), tmp_path, transporte, modelo,
                                   {}, LibroGastos(limites={}), entorno={})

    assert not resultado["ok"] and "BRAVE_API_KEY" in resultado["motivo"] and transporte.llamadas == []


def test_sin_terminal_real_no_corre(capsys, monkeypatch):
    modulo = cargar()
    monkeypatch.setattr(sys, "stdin", None)

    assert modulo.main(["--real"]) == 2
    assert "necesita que estés delante" in capsys.readouterr().out
