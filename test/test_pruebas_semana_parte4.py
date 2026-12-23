"""La Parte 4 de PRUEBAS_SEMANA.md solo pide pegar cosas que Asia entiende, y sus claves son JSON válido.

Comprueba que cada comando existe (con el subcomando que se escribe), no que su salida sea la del documento.
"""
import json
import re

import pytest

from core import conocimiento, paths
from core.commands import COMMANDS_2_0, resolve
from core.x2 import cableado, cli_anything, comandos, modelos

DOCUMENTO = paths.PROJECT_ROOT / "docs" / "planes" / "archivo" / "PRUEBAS_SEMANA.md"
PARTE_4 = DOCUMENTO.read_text(encoding="utf-8").split("## Parte 4 ")[1]

# Subcomandos que acepta cada comando con subcomandos; "" es el comando solo.
SUBCOMANDOS = {
    "/skills": {"", "auditar", "aprobar", "ver", "correr"},
    "/cli": {"", "aprobar", "correr"},
    "/vigia": {"", "alta", "revisar", "resumen"},
    "/mcp": {"", "politica", "autorizar"},
    "/modelos": {"recomendar"},
    "/modo": {"local", "normal"},
    "/saber": {"buscar"},
}


def comandos_del_documento() -> list:
    return [c for c in re.findall(r"`(/[^`]*)`", PARTE_4)]


def filas() -> list:
    return [[c.strip() for c in linea.strip("|").split("|")]
            for linea in PARTE_4.splitlines() if re.match(r"\| \d", linea)]


def test_hay_comandos_que_comprobar():
    assert len(comandos_del_documento()) >= 25


@pytest.mark.parametrize("texto", sorted(set(comandos_del_documento())))
def test_el_comando_existe_en_asia(texto):
    nombre, _, resto = texto.partition(" ")
    partes = resto.split()
    de_2x = {"/reunion", "/auditar", *cableado.OTROS}
    de_1x = resolve(texto)

    assert nombre in de_2x or nombre in COMMANDS_2_0 or (de_1x is not None and not de_1x.unknown), texto

    if nombre in SUBCOMANDOS:
        assert (partes[0] if partes else "") in SUBCOMANDOS[nombre], texto


def test_los_subcomandos_de_la_lista_estan_en_las_ayudas_del_codigo():
    for sub in SUBCOMANDOS["/skills"] - {""}:
        assert sub in comandos.USO_SKILLS
    for sub in SUBCOMANDOS["/vigia"] - {""}:
        assert sub in comandos.USO_VIGIA
    assert "recomendar" in modelos.USO
    assert all(f"/cli {sub}" in cli_anything.USO for sub in SUBCOMANDOS["/cli"] - {""})
    assert all(f"/saber {sub}" in conocimiento.USO for sub in SUBCOMANDOS["/saber"])
    assert 'sub in ("autorizar", "politica")' in (paths.PROJECT_ROOT / "core" / "comandos2.py").read_text(encoding="utf-8")


def test_cada_fila_tiene_que_pegar_que_debe_salir_y_donde_anotar():
    assert len(filas()) >= 25

    for fila in filas():
        assert len(fila) == 4, fila
        numero, pegar, debe, resultado = fila
        assert "`" in pegar and debe and set(resultado) == {"_"}, numero

    numeros = [int(f[0]) for f in filas()]
    assert numeros == sorted(set(numeros))


def test_las_claves_para_pegar_son_json_valido():
    bloques = re.findall(r"```json\n(.*?)```", PARTE_4, re.DOTALL)
    assert bloques

    for bloque in bloques:
        json.loads("{" + bloque + "}")


def test_las_rutas_del_repo_que_pide_copiar_existen():
    barra = chr(92)
    rutas = re.findall(r"C:.Asia.((?:docs|skills)[^ `\"]+)", PARTE_4)
    assert rutas

    for ruta in rutas:
        assert (paths.PROJECT_ROOT / ruta.replace(barra, "/")).exists(), ruta


def test_la_guia_y_la_ayuda_nombran_la_skill_que_trae_el_repo():
    from core import ayuda_2x

    assert (paths.PROJECT_ROOT / "skills" / "planos" / "scripts" / "crear_plano.py").is_file()
    assert "/skills correr planos crear_plano.py" in PARTE_4
    assert "planos-dxf" not in PARTE_4 and "placa.py" not in PARTE_4
    assert "planos-dxf" not in ayuda_2x.ayuda("/ayuda skills")
