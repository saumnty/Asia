"""UNA llamada REAL a Claude por tu plan de Claude Code (solo respuesta: sin herramientas, sin repo, carpeta vacía). GASTA tu plan.
Pregunta inocua y fija; pide tu «sí» escrito. No enciende nada (el flag va solo en memoria) ni toca settings.json.
Uso: scripts\\x2\\probar_claude_real.ps1   (o: .venv\\Scripts\\python.exe test\\manual\\probar_claude_real.py [--si])
Necesita la sesión propia del delegado: test\\manual\\check_delegar.py --iniciar-sesion (una vez)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core import paths  # noqa: E402
from core.x2 import claude_delegado as cd  # noqa: E402

for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

PREGUNTA = "¿Cuánto es 7 por 8? Responde solo con el número."
ESPERADO = "56"


def acierta(respuesta: str) -> bool:
    """La respuesta es el número pedido, no un texto que casualmente lo lleve (un aviso con una hora)."""
    return respuesta.strip().strip("*. \n") == ESPERADO


def main(argv) -> int:
    from config.settings_manager import SettingsManager

    ajustes = {"delegar": SettingsManager().get("delegar") or {}, "asia_2_x": True}       # solo para esta llamada

    print(f"Pregunta (fija e inocua): {PREGUNTA}")
    print("Esto GASTA una llamada de tu plan de Claude Code. No se envía nada tuyo.")

    if "--si" not in argv and input("Escribe «si» para hacerla: ").strip().lower() not in ("si", "sí"):
        print("Cancelado: no se envió nada.")
        return 2

    cliente = cd.ClaudeSoloRespuesta(ajustes)           # bitácora real: logs/delegaciones.jsonl, sin contenido

    try:
        respuesta = cliente(PREGUNTA, etiquetas=("publica",))
    except cd.ClaudeNoDisponible as error:
        print(f"FALLA: {error}")
        return 1

    print(f"Respuesta: {respuesta[:200]}")
    print(f"Anotado en {paths.DELEGATE_LOG_FILE} con origen {cd.ORIGEN} (sin contenido).")
    ok = acierta(respuesta)
    print("OK: respondió con tu plan, sin herramientas." if ok else
          f"FALLA: la respuesta no es «{ESPERADO}» (¿un aviso de sesión o de cupo?): mírala.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
