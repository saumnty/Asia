"""UNA consulta REAL a Brave (gasta 1 de las 1000 del mes gratis). Pregunta inocua y fija; pide tu «sí» escrito.
La clave sale SOLO de BRAVE_API_KEY (nunca se imprime). No enciende nada: el flag va solo en memoria.
Uso: scripts\\x2\\probar_brave_real.ps1   (o: .venv\\Scripts\\python.exe test\\manual\\probar_brave_real.py [--si])"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core.permissions import PermissionEngine  # noqa: E402
from core.x2 import brave_real as br  # noqa: E402

for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

CONSULTA = "Charles Hermite matemático francés"


class _Ajustes(dict):
    pass


def main(argv, engine=None, transporte=None, entorno=None, tope=None) -> int:
    """engine/transporte/entorno/tope solo los usa la prueba automática (motor de permisos real, red grabada)."""
    entorno = os.environ if entorno is None else entorno

    if not (entorno.get("BRAVE_API_KEY") or "").strip():
        print("Falta BRAVE_API_KEY en el entorno (no en settings). Ej.: $env:BRAVE_API_KEY = '...' y vuelve a correr.")
        return 3

    tope = tope or br.TopeBrave.desde({})
    print(f"Consulta (fija e inocua): {CONSULTA}")
    print(f"Gasta 1 consulta del tope ({tope.uso()['consultas']}/{tope.consultas_mes} este mes). No se envía nada tuyo.")

    if "--si" not in argv and input("Escribe «si» para hacerla: ").strip().lower() not in ("si", "sí"):
        print("Cancelado: no se hizo ninguna consulta.")
        return 2

    r = br.buscar(_Ajustes({"asia_2_x": True}), engine or PermissionEngine(), CONSULTA, ask=lambda p, d: ("sí", "texto"),
                  transporte=transporte, entorno=entorno, tope=tope, etiquetas=("publica",))
    print(f"simulado={r.simulado} fuentes={len(r.informe.fuentes) if r.informe else 0} confirmado={r.confirmado} uso={r.uso}")

    for x in (r.informe.resultados[:5] if r.informe else []):
        print(f" - {x.titulo[:70]} · {x.url}")

    print("Motivo:", r.motivo or "(ninguno)")
    ok = r.confirmado
    print("OK: búsqueda real con 2 o más fuentes independientes." if ok else "No quedó confirmado: mira el motivo.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
