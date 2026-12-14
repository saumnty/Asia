"""Skill piloto de planos de punta a punta, en una carpeta temporal: auditar, aprobar con tu «sí», correr su script
aislado y leer el DXF de vuelta.

    .venv\Scripts\python.exe test\manual\check_skill_planos.py [--si]

El «runner» de aquí es el aislamiento de las pruebas de M (core/maraton/aislamiento.py: job object y guardia de
Python). NO es un sandbox del sistema y Asia no lo ofrece a las skills (/skills no ejecuta nada): se usa solo con este
script, que es de este repo. Sin red, sin modelo y sin tocar tus skills ni tus aprobaciones. Con --si no pregunta.
"""
import argparse
import shutil
import sys
import tempfile
from pathlib import Path

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.maraton import aislamiento                      # noqa: E402
from core.permissions import PermissionEngine             # noqa: E402
from core.x2 import skills                                # noqa: E402

EJEMPLO = ROOT / "docs" / "ejemplos" / "skills" / "planos-dxf"
AJUSTES = {"asia_2_x": True}


class RunnerDeM:
    """runner(intérprete, script, args) para skills.correr_script: solo Python y solo en `carpeta`."""
    sandbox, red = True, False

    def __init__(self, carpeta):
        self.carpeta = Path(carpeta)

    def __call__(self, interprete, script, args):
        codigo = (f"import sys\nsys.argv = {[str(script), *map(str, args)]!r}\n"
                  f"exec(compile({Path(script).read_text(encoding='utf-8')!r}, 'script', 'exec'), "
                  "{'__name__': '__main__'})\n")
        corrida = aislamiento.run_guarded(self.carpeta, probe=codigo, timeout=120)

        if corrida.error or corrida.returncode != 0:
            raise RuntimeError(corrida.error or corrida.output[-2000:])

        return corrida.output


def correr(carpeta: Path, ask) -> dict:
    """El flujo entero dentro de `carpeta` (temporal). Devuelve lo que pasó en cada paso."""
    copia = carpeta / "skills" / "planos-dxf"
    shutil.copytree(EJEMPLO, copia, ignore=shutil.ignore_patterns("__pycache__"))
    salida = carpeta / "salida"
    salida.mkdir()
    engine = PermissionEngine(folders=[carpeta], audit_path=carpeta / "permisos.jsonl")
    aprobadas = skills.Aprobadas(carpeta / "aprobadas.json")
    skill = skills.leer_skill(copia)
    informe = skills.auditar_skill(skill, AJUSTES, engine, ask)
    aprobacion = skills.instalar(skill, aprobadas, AJUSTES, engine, ask)
    resultado = skills.correr_script(skill, "placa.py", [salida / "placa.dxf", 120, 80, 4, 10], aprobadas, AJUSTES,
                                     engine, ask, runner=RunnerDeM(salida))
    dxf = salida / "placa.dxf"
    leido = {}

    if dxf.is_file():
        import ezdxf

        doc = ezdxf.readfile(dxf)
        entidades = list(doc.modelspace())
        leido = {"version": doc.dxfversion, "bytes": dxf.stat().st_size,
                 "capas": sorted({e.dxf.layer for e in entidades}),
                 "circulos": sum(e.dxftype() == "CIRCLE" for e in entidades),
                 "radios": sorted({e.dxf.radius for e in entidades if e.dxftype() == "CIRCLE"}),
                 "errores_audit": len(doc.audit().errors)}

    return {"estado": informe.estado, "licencia": informe.licencia, "hallazgos": len(informe.hallazgos),
            "aprobacion": aprobacion, "corrida": resultado, "dxf": leido}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--si", action="store_true", help="contesta que sí a las preguntas")
    si = parser.parse_args(argv).si

    def ask(pregunta, detalle=""):
        print(f"\n{pregunta}\n{detalle}")
        return ("sí" if si else input("s/N: "), "texto")

    guardia = aislamiento.selftest()
    print(f"Aislamiento de M: usable={guardia.usable}; escapes conocidos o fallos: {guardia.fallos}")

    if not guardia.usable:
        return 1

    with tempfile.TemporaryDirectory(prefix="asia_planos_") as carpeta:
        hecho = correr(Path(carpeta), ask)

    for clave, valor in hecho.items():
        print(f"{clave}: {valor}")

    return 0 if hecho["dxf"].get("circulos") == 4 else 1


if __name__ == "__main__":
    sys.exit(main())
