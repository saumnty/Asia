"""Salidas reales de cada herramienta (B7), grabadas con ruff 0.17.6, bandit 1.9.4, mypy 2.4.1, gitleaks 8.30.1,
detect-secrets 1.5.0, hadolint 2.15.1 y yamllint 1.38.0 sobre dos proyectos de juguete: uno con fallos y otro sin
ellos. Las rutas del juguete se cambiaron por C:/juguete; las claves eran falsas y no están."""
import json
import sys
from pathlib import Path

import pytest

from core.laboratorio import adaptadores as lab
from core.permissions import LIBRE, PermissionEngine, Rule
from tools.run_command import ejecutar

CARPETA = Path(__file__).parent / "fixtures" / "laboratorio"
HERRAMIENTAS = ("ruff", "bandit", "mypy", "gitleaks", "detect-secrets", "hadolint", "yamllint")
POR_NOMBRE = {a.nombre: a for a in lab.ADAPTADORES}


@pytest.mark.parametrize("estado", ["sucio", "limpio"])
@pytest.mark.parametrize("nombre", HERRAMIENTAS)
def test_la_salida_real_se_entiende(nombre, estado):
    adaptador = POR_NOMBRE[nombre]
    salida = (CARPETA / f"{nombre}-{estado}.salida").read_text(encoding="utf-8")
    grabado = json.loads((CARPETA / f"{nombre}-{estado}.esperado.json").read_text(encoding="utf-8"))

    hallazgos = adaptador.normalizar(salida, Path("C:/juguete"))
    motivo = adaptador._entendida(grabado["codigo"], salida, hallazgos)

    assert motivo == "" and len(hallazgos) == grabado["hallazgos"]
    assert lab.estado_de(hallazgos, motivo) == (lab.EXPUESTO if estado == "sucio" else lab.LIMPIO)
    assert all(h.archivo and h.mensaje for h in hallazgos)


@pytest.mark.parametrize("nombre", ["gitleaks", "detect-secrets"])
def test_de_un_secreto_real_solo_queda_el_tipo_y_el_sitio(nombre):
    salida = (CARPETA / f"{nombre}-sucio.salida").read_text(encoding="utf-8")

    hallado = POR_NOMBRE[nombre].normalizar(salida, Path("C:/juguete"))[0]

    assert hallado.mensaje.startswith("posible secreto (") and hallado.archivo.endswith("ajustes.py")


def test_lo_que_se_lanza_tiene_las_carpetas_de_appdata_vacias(tmp_path):
    """hadolint real se caía sin ellas: pregunta a Windows por AppData en la carpeta personal temporal."""
    codigo = ("import os, pathlib; base = pathlib.Path(os.environ['USERPROFILE']) / 'AppData';"
              "print(sorted(p.name for p in base.iterdir()), list((base / 'Roaming').iterdir()))")
    comando = f'"{Path(sys.executable).as_posix()}" -I -c "{codigo}"'
    engine = PermissionEngine(folders=[tmp_path], project_root=tmp_path / "asia", audit_path=tmp_path / "b.jsonl",
                              config_path=tmp_path / "p.json",
                              rules=[Rule("p", LIBRE, "comando", "ejecutar", comando, exacto=True)])

    resultado = ejecutar(comando, engine, tmp_path, carpeta=tmp_path / "salidas")

    assert resultado.codigo == 0 and "['Local', 'Roaming'] []" in resultado.salida
