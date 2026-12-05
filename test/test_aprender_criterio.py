"""R5: el criterio de la prueba de humo de B4 va por motor. Wikipedia aprueba con una cita de 1 fuente, sin
darlo por contrastado; Brave necesita ≥ 2 fuentes independientes (no basta con dos páginas del mismo sitio).
Con transporte y modelo grabados: ni red ni Ollama."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from core.aprendizaje.verificacion import verificar
from core.gastos.libro import LibroGastos
from core.web.descarga import Pagina
from core.web.transporte import TransporteGrabado

RAIZ = Path(__file__).resolve().parents[1]
CITA = "Charles Hermite publicó su fórmula de interpolación en 1878."
DATO = "Charles Hermite publicó su fórmula de interpolación en 1878"
PUBLICA = lambda servidor: ["93.184.216.34"]
MODELO = lambda prompt: json.dumps([{"afirmacion": DATO, "cita": CITA}], ensure_ascii=False)


def cargar():
    nombre = "check_aprender"
    if nombre not in sys.modules:
        spec = importlib.util.spec_from_file_location(nombre, RAIZ / "test" / "manual" / f"{nombre}.py")
        modulo = importlib.util.module_from_spec(spec)
        sys.modules[nombre] = modulo
        spec.loader.exec_module(modulo)
    return sys.modules[nombre]


def pagina(url, dominio, texto):
    return Pagina(url, dominio, "t", texto, "", "x")


def test_fuentes_cuenta_sitios_independientes_y_no_urls():
    mismas = [pagina("https://uno.example/a", "uno.example", f"{CITA} Era un matemático francés muy citado."),
              pagina("https://uno.example/b", "uno.example", f"En la biografía se lee que {CITA} y poco más.")]

    (hecho,) = verificar(mismas, "cuándo publicó Hermite su interpolación", MODELO)

    assert len(hecho.apoyan) == 2 and hecho.fuentes == 1


def correr(tmp_path, motor, paginas, respuestas):
    modulo = cargar()
    transporte = TransporteGrabado({**respuestas, **paginas})
    libro = LibroGastos(limites={"usd_dia": 1, "usd_mes": 5, "busquedas_dia": 30})
    return modulo, modulo.correr_real(
        motor, "cuándo publicó Hermite su interpolación", lambda p, d="": ("sí", "texto"), tmp_path, transporte,
        MODELO, {"dominios": {"wikipedia.org": 0.8, "uno.example": 0.9}}, libro, resolver=PUBLICA,
        entorno={"BRAVE_API_KEY": "BSA-FALSA-123456"})


def brave(tmp_path, *urls):
    filas = [{"url": u, "title": "Hermite", "description": "x"} for u in urls]
    paginas = {u: f"<p>{'Relleno distinto número ' + str(i) + ' de esta página. ' * (i + 1)}{CITA}</p>"
               for i, u in enumerate(urls)}
    return correr(tmp_path, "brave", paginas,
                  {"https://api.search.brave.com/res/v1/web/search": {"web": {"results": filas}}})


def test_brave_con_dos_paginas_del_mismo_sitio_no_cumple(tmp_path):
    _, resultado = brave(tmp_path, "https://uno.example/a", "https://uno.example/b")

    assert not resultado["ok"] and resultado["hechos"][0]["fuentes"] == 1
    assert resultado["hechos"][0]["contrastado"] is False


def test_brave_con_dos_sitios_cumple(tmp_path):
    _, resultado = brave(tmp_path, "https://uno.example/a", "https://dos.example/b")

    assert resultado["ok"] and resultado["hechos"][0]["fuentes"] == 2 and resultado["hechos"][0]["contrastado"]


def test_wikipedia_aprueba_con_una_cita_de_una_fuente_sin_darla_por_contrastada(tmp_path):
    api = "https://es.wikipedia.org/w/api.php"
    vacia = {"query": {"search": []}}
    _, resultado = correr(
        tmp_path, "wikipedia", {"https://es.wikipedia.org/wiki/Hermite": f"<p>{CITA}</p>"},
        {api: {"query": {"search": [{"title": "Hermite", "snippet": "x"}]}},
         "https://en.wikipedia.org/w/api.php": vacia})

    assert resultado["ok"], resultado
    (hecho,) = resultado["hechos"]
    assert hecho["fuentes"] == 1 and hecho["contrastado"] is False
    assert "sin contrastar" in resultado["mensaje"]


@pytest.mark.parametrize("motor, hecho, esperado", [
    ("wikipedia", {"cita": "c", "confianza": "media", "fuentes": 1}, True),
    ("wikipedia", {"cita": "", "confianza": "media", "fuentes": 1}, False),
    ("wikipedia", {"cita": "c", "confianza": "en disputa", "fuentes": 1}, False),
    ("brave", {"cita": "c", "confianza": "media", "fuentes": 1}, False),
    ("brave", {"cita": "c", "confianza": "alta", "fuentes": 2}, True),
    ("brave", {"cita": "c", "confianza": "en disputa", "fuentes": 3}, False),
    ("searxng", {"cita": "c", "confianza": "alta", "fuentes": 1}, False),
])
def test_criterio_por_motor(motor, hecho, esperado):
    assert cargar().cumple(motor, hecho) is esperado


def test_el_json_dice_que_paginas_se_leyeron_y_cuales_no(tmp_path):
    """El 4-dic el resultado solo decía "1 página": no se pudo saber cuál ni por qué faltaban las otras."""
    leida, falla = "https://uno.example/a", "https://uno.example/no-existe"
    filas = [{"url": u, "title": "Hermite", "description": "x"} for u in (leida, falla)]
    _, resultado = correr(tmp_path, "brave", {leida: f"<p>{CITA}</p>"},
                          {"https://api.search.brave.com/res/v1/web/search": {"web": {"results": filas}}})

    assert resultado["paginas_urls"] == [leida]
    assert [url for url, _ in resultado["descargas_negadas"]] == [falla]
