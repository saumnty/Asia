"""Programados de tipo acción (2.x): el tick los corre solo por el motor y con un «sí» previo. Reloj falso."""
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from core.permissions import PermissionEngine
from core.permissions.rules import Rule
from core.programacion import Programador, manejar
from core.tasks import TaskList
from core.x2.programados_accion import HERRAMIENTA, Aprobadas

AHORA = datetime(2026, 12, 12, 12, 0)
LUEGO = AHORA + timedelta(minutes=11)


def ajustes(x2=True):
    valores = {"asia_2_0": True, "asia_2_x": x2}
    return SimpleNamespace(get=lambda clave, defecto=None: valores.get(clave, defecto))


def si(pregunta, detalle):
    return ("sí", "texto")


@pytest.fixture
def montaje(tmp_path):
    engine = PermissionEngine(folders=[tmp_path])
    aprobadas = Aprobadas(ajustes(), notas=tmp_path / "notas.txt", pendientes=TaskList(tmp_path / "pendientes.json"))
    prog = Programador(engine, ruta=tmp_path / "programados.json", registro=tmp_path / "programacion.jsonl",
                       reloj=lambda: AHORA, aprobadas=aprobadas)
    return SimpleNamespace(engine=engine, prog=prog, aprobadas=aprobadas, tmp=tmp_path)


def programar(montaje, texto="en 10 minutos: !nota comprar pan", ask=si):
    return manejar(f"/programar {texto}", montaje.prog, ajustes(), ask)


def test_con_su_si_corre_solo_al_vencer(montaje):
    assert programar(montaje).startswith("Programado #1")
    assert not (montaje.tmp / "notas.txt").exists()                      # programar no ejecuta

    [aviso] = montaje.prog.tick(LUEGO)

    assert (aviso["estado"], aviso["mensaje"]) == ("ejecutada", "Hecho: anoté «comprar pan».")
    assert (montaje.tmp / "notas.txt").read_text(encoding="utf-8").endswith("comprar pan\n")
    assert montaje.prog.tick(LUEGO + timedelta(hours=1)) == []


def test_sin_si_o_sin_nadie_no_se_guarda(montaje):
    for ask in (None, lambda pregunta, detalle: ("no", "texto")):
        assert "no la programo" in programar(montaje, ask=ask) or "No tengo permiso" in programar(montaje, ask=ask)

    assert montaje.prog.listar() == []


def test_la_pregunta_del_si_dice_que_correra_sola_y_se_pide_cada_vez(montaje):
    preguntas = []

    def ask(pregunta, detalle):
        preguntas.append(detalle or "")
        return ("sí en esta sesión", "texto")

    programar(montaje, ask=ask)
    programar(montaje, "en 20 minutos: !nota otra", ask=ask)
    del_si = [d for d in preguntas if "correrá sola" in d]

    assert len(del_si) == 2 and "comprar pan" in del_si[0] and "otra" in del_si[1]


def test_si_cambia_el_texto_en_el_archivo_no_corre(montaje):
    programar(montaje)
    ruta = montaje.tmp / "programados.json"
    data = json.loads(ruta.read_text(encoding="utf-8"))
    data["programados"][0]["texto"] = "!nota otra cosa"
    ruta.write_text(json.dumps(data), encoding="utf-8")

    [aviso] = montaje.prog.tick(LUEGO)

    assert aviso["estado"] == "necesita_si" and not (montaje.tmp / "notas.txt").exists()


def test_una_regla_prohibido_gana_al_si_previo(montaje):
    programar(montaje)
    montaje.engine.rules.append(Rule("no-notas", "prohibido", herramienta=HERRAMIENTA, objetivo="nota"))

    [aviso] = montaje.prog.tick(LUEGO)

    assert aviso["estado"] == "necesita_si" and not (montaje.tmp / "notas.txt").exists()


def test_el_permiso_del_tick_no_queda_en_el_motor(montaje):
    programar(montaje)
    antes = list(montaje.engine.grants)
    montaje.prog.tick(LUEGO)

    assert montaje.engine.grants == antes and montaje.engine.attended


def test_sin_el_flag_no_corre_y_un_texto_con_signo_es_un_recordatorio(montaje):
    programar(montaje)
    sin_2x = Programador(montaje.engine, ruta=montaje.tmp / "programados.json",
                         registro=montaje.tmp / "programacion.jsonl", reloj=lambda: AHORA)
    [aviso] = sin_2x.tick(LUEGO)

    assert aviso["estado"] == "necesita_si" and not (montaje.tmp / "notas.txt").exists()
    assert Aprobadas(ajustes(x2=False), notas=montaje.tmp / "n").interpretar("!nota x") is None
    manejar("/programar en 10 minutos: !nota x", sin_2x, ajustes(x2=False), si)
    assert sin_2x.listar()[0].tipo == "recordatorio"


@pytest.mark.parametrize("cuerpo", ["!borrar todo", "!nota", "!nota " + "a" * 201])
def test_solo_la_lista_cerrada(montaje, cuerpo):
    assert programar(montaje, f"en 10 minutos: {cuerpo}").split()[0] in ("Acciones", "Falta", "El")
    assert montaje.prog.listar() == []


def test_un_diario_sigue_aprobado_y_pendientes_solo_cuenta(montaje):
    TaskList(montaje.tmp / "pendientes.json").add("secreto mío")
    programar(montaje, "cada dia a las 13:00: !pendientes")

    for dias in (0, 1, 2):
        [aviso] = montaje.prog.tick(AHORA.replace(hour=13, minute=1) + timedelta(days=dias))
        assert aviso["estado"] == "ejecutada" and "1 pendiente(s)" in aviso["mensaje"]
        assert "secreto" not in aviso["mensaje"]
