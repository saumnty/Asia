"""Los dos casos de Wikipedia: sin internet (solo la copia local, y lo avisa) y con internet (local primero).

    python test/manual/check_wikipedia_local_web.py          copia local real (el .zim) y la web simulada: sin red
    python test/manual/check_wikipedia_local_web.py --real   además, la Wikipedia web de verdad (sale a la red)
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core import pregunta_general, wikipedia_dual
from core.provenance import USUARIO, Fragment
from core.web.busqueda import BuscadorWeb, MotorWikipedia
from core.web.consulta import preparar_consulta
from core.web.transporte import ErrorTransporte, Transporte, TransporteGrabado

IN_LOCAL = "quién es Jeffrey Epstein"
TYPO = "quién es Jeffry Epstein"


class SinRed:
    def get(self, url, **kwargs):
        raise ErrorTransporte("sin red (simulado)")


class Simulada:
    def get(self, url, params=None, **kwargs):
        # El primero es el señuelo: menciona el apellido y «quién», pero no es de quien se pregunta.
        rows = [{"title": "Derecho de propiedad", "snippet": "Epstein dice quién es el dueño (simulado)"},
                {"title": "Jeffrey Epstein", "snippet": "Jeffrey Epstein (simulado)"}]
        return TransporteGrabado._respuesta(json.dumps({"query": {"search": rows}}), url)


def ask(question, transport):
    brain = SimpleNamespace(web_searcher_factory=lambda engine: BuscadorWeb([MotorWikipedia(transport)], engine))
    outgoing = preparar_consulta(question, [Fragment(USUARIO, question)], None, [], motores=["Wikipedia"])
    brain.settings = SimpleNamespace(get=lambda key, default=None: default)
    return pregunta_general.search(brain, outgoing.consulta)


def titles(answer: str) -> list:
    """El título de cada artículo de una respuesta de la web (la primera línea de cada bloque)."""
    return [block.splitlines()[0] for block in answer.split("\n\n")[1:] if block.strip()]


def right_article(answer: str, real: bool) -> bool:
    """Todos los artículos son de la persona preguntada. Con la web de verdad, «No lo sé» también vale."""
    if real and answer.startswith(pregunta_general.DONT_KNOW):
        return True

    found = titles(answer)
    return answer.startswith(pregunta_general.UNVERIFIED) and bool(found) and all("Epstein" in t for t in found)


def main():
    real = "--real" in sys.argv[1:]
    online = Transporte() if real else Simulada()
    cases = [
        ("sin internet, está en la copia", IN_LOCAL, SinRed(), lambda a: a.startswith(wikipedia_dual.FROM_LOCAL)),
        ("sin internet, con errata", TYPO, SinRed(), lambda a: wikipedia_dual.OFFLINE in a),
        ("con internet, está en la copia", IN_LOCAL, online, lambda a: a.startswith(wikipedia_dual.FROM_LOCAL)),
        ("con internet, con errata" + ("" if real else " (web simulada)"), TYPO, online,
         lambda a: right_article(a, real)),
    ]
    failed = 0

    for name, question, transport, good in cases:
        answer = ask(question, transport)
        ok = good(answer)
        failed += not ok
        print(f"{'OK ' if ok else 'MAL'} {name}: {question}\n    {answer[:220]!r}")

    print("Todo bien." if not failed else f"{failed} mal.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
