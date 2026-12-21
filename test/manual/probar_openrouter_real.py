"""UNA pregunta REAL a OpenRouter con un modelo «:free» (7 por 8). No gasta dinero (tope 0 USD) pero cuenta 1 de los pedidos del día.
La clave sale SOLO de OPENROUTER_API_KEY. Pide tu «sí» escrito; no enciende nada ni toca settings.json.
Uso: scripts\\x2\\probar_openrouter_real.ps1 [--modelo algo:free] [--si]"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core.permissions import PermissionEngine  # noqa: E402
from core.x2 import openrouter_real as orr  # noqa: E402

for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

PREGUNTA = "¿Cuánto es 7 por 8? Responde solo con el número."


def main(argv) -> int:
    if not (os.environ.get(orr.VARIABLE) or "").strip():
        print(f"Falta {orr.VARIABLE} en el entorno (no en settings). Ej.: $env:{orr.VARIABLE} = '...' y vuelve a correr.")
        return 3

    modelo = argv[argv.index("--modelo") + 1] if "--modelo" in argv and argv.index("--modelo") + 1 < len(argv) else orr.MODELO_POR_DEFECTO
    ajustes = {"asia_2_x": True, "openrouter_2x": {"modelo": modelo}}      # solo en memoria

    if not orr.es_gratis(modelo):
        print(f"«{modelo}» no es :free; esta prueba solo usa modelos :free.")
        return 3

    print(f"Pregunta (fija e inocua): {PREGUNTA}\nModelo pedido: {modelo}\nNo se envía nada tuyo.")

    if "--si" not in argv and input("Escribe «si» para hacerla: ").strip().lower() not in ("si", "sí"):
        print("Cancelado: no se envió nada.")
        return 2

    try:
        r = orr.responder(ajustes, PermissionEngine(), [{"role": "user", "content": PREGUNTA}], ("publica",),
                          lambda p, d: ("sí", "texto"))
    except RuntimeError as error:
        print(f"FALLA: {error}")
        return 1

    print(f"Respondió el modelo: {r.modelo or '(ninguno: simulado)'}\nRespuesta: {r.texto[:200]}\n{orr.resumen(ajustes)}")
    ok = (not r.simulado) and "56" in r.texto
    print("OK: respondió un modelo :free." if ok else "No quedó confirmado: mira el texto.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
