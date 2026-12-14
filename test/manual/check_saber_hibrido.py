"""BM25 contra híbrido (core/x2/hibrido.py) sobre docs/ de este repo, con tu nomic-embed-text.

    .venv\Scripts\python.exe test\manual\check_saber_hibrido.py

Los índices van a una carpeta temporal: no toca data/. Sin red (solo tu Ollama). Mide en qué posición sale el
documento esperado de cada pregunta (dicha con otras palabras). Sale 1 si el híbrido empeora algo.
"""
import sys
import tempfile
import time
from pathlib import Path

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.conocimiento import BaseConocimiento           # noqa: E402
from core.permissions import PermissionEngine            # noqa: E402
from core.x2 import hibrido                              # noqa: E402

PREGUNTAS = [
    ("cómo instalo la nueva versión del asistente", "INSTALAR_2.0.md"),
    ("cómo se activa la palabra para despertarlo", "J3_INSTALAR.md"),
    ("qué se puede escribir o borrar sin preguntarme", "DISENO_PERMISOS.md"),
    ("cómo aprende cosas de internet sin inventarlas", "DISENO_APRENDIZAJE.md"),
    ("cómo se grabó y entrenó mi propia voz", "VOZ_PROPIA.md"),
    ("colores y logotipo del proyecto", "IDENTIDAD_VISUAL.md"),
    ("qué partes componen el programa y cómo se comunican", "ARQUITECTURA.md"),
    ("guion para enseñarle el asistente a alguien", "DEMO.md"),
    ("exponer mis archivos a otros clientes como servidor", "DISENO_MCP_SERVIDOR.md"),
    ("qué faltaba para dar por terminada la primera versión", "CIERRE_1.0.md"),
    ("modelos de pago en la nube cuando el local falla", "PROVEEDORES_2_0.md"),
    ("lo que tengo que probar yo estos días", "PRUEBAS_SEMANA.md"),
    ("navegador que ejecuta javascript sin saltarse el control de red", "2x_DISENO.md"),
    ("esconder programas durante una videollamada", "Z4_PLAN.md"),
]
LIMITE = 5


def posiciones(base) -> list:
    salida = []

    for pregunta, esperado in PREGUNTAS:
        nombres = [Path(c.archivo).name for c in base.buscar(pregunta, LIMITE)]
        salida.append(nombres.index(esperado) + 1 if esperado in nombres else 0)

    return salida


def cuenta(pos: list) -> tuple:
    return sum(p == 1 for p in pos), sum(p > 0 for p in pos), round(sum(1 / p for p in pos if p) / len(pos), 3)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="check_saber_", ignore_cleanup_errors=True) as tmp:
        engine = PermissionEngine(folders=[ROOT], audit_path=Path(tmp) / "permisos.jsonl")
        base = BaseConocimiento(engine, Path(tmp) / "base.sqlite3")
        print("indexado:", base.agregar(ROOT / "docs").texto().splitlines()[0])
        mixta = hibrido.BaseHibrida(engine, base.ruta)
        inicio = time.monotonic()
        print("vectores:", mixta.actualizar(), f"en {time.monotonic() - inicio:.0f} s")
        antes = posiciones(base)
        inicio = time.monotonic()
        despues = posiciones(mixta)
        print(f"búsqueda híbrida: {(time.monotonic() - inicio) / len(PREGUNTAS):.2f} s por pregunta")

    for (pregunta, esperado), a, d in zip(PREGUNTAS, antes, despues):
        print(f"{a or '-':>2} -> {d or '-':>2}  {esperado:26} {pregunta}")

    a, d = cuenta(antes), cuenta(despues)
    print(f"BM25:    primero {a[0]}/{len(PREGUNTAS)} · en los {LIMITE} {a[1]}/{len(PREGUNTAS)} · MRR {a[2]}")
    print(f"Híbrido: primero {d[0]}/{len(PREGUNTAS)} · en los {LIMITE} {d[1]}/{len(PREGUNTAS)} · MRR {d[2]}")

    if mixta.aviso:
        print(mixta.aviso)
        return 1

    return 1 if any(x < y for x, y in zip(d, a)) else 0


if __name__ == "__main__":
    sys.exit(main())
