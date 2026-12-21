r"""UNA pregunta REAL a OpenRouter con un modelo «:free» (7 por 8). No gasta dinero (tope 0 USD) pero cuenta 1 de los pedidos del día.
La clave sale SOLO de OPENROUTER_API_KEY. Pide tu «sí» escrito; no enciende nada ni toca settings.json.
Sin --modelo, antes de preguntar consulta la lista de OpenRouter y elige un :free que haya ahora (no hay uno fijo en el código).
Uso: scripts\x2\probar_openrouter_real.ps1 [--listar] [--modelo algo:free] [--si]"""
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


def _valor(argv, opcion):
    return argv[argv.index(opcion) + 1] if opcion in argv and argv.index(opcion) + 1 < len(argv) else ""


def main(argv, engine=None, transporte=None, transporte_modelos=None, entorno=None, tope=None, entrada=input) -> int:
    """Los parámetros solo los usa la prueba automática (red grabada, motor real)."""
    entorno = os.environ if entorno is None else entorno

    if not (entorno.get(orr.VARIABLE) or "").strip():
        print(f"Falta {orr.VARIABLE} en el entorno (no en settings). Ej.: $env:{orr.VARIABLE} = '...' y vuelve a correr.")
        return 3

    modelo, libres = _valor(argv, "--modelo"), []

    if not modelo or "--listar" in argv:
        # Nada sale a la red sin tu «sí», ni la lista de modelos (va con tu clave): se pregunta ANTES de pedirla.
        if "--si" not in argv and entrada("Voy a pedir a openrouter.ai la lista de modelos :free (con tu clave; no se envía nada tuyo). "
                                          "Escribe «si»: ").strip().lower() not in ("si", "sí"):
            print("Cancelado: no se pidió la lista ni se envió nada.")
            return 2

        try:
            libres, origen = orr.modelos_gratis(entorno, transporte_modelos)
        except orr.ErrorOpenRouter as error:
            print(f"No pude pedir la lista de modelos: {error}")
            return 1

        print(f"Modelos :free ({origen}): {len(libres)}")

        for m in libres[: (len(libres) if "--listar" in argv else 8)]:
            print(f" - {m}")

        if "--listar" in argv:
            return 0

        if not libres:
            print("No hay ningún modelo :free disponible ahora: no se envía nada. Pasa uno con --modelo.")
            return 1

        t = tope or orr.Tope.desde({})
        modelo = orr.siguiente_libre(libres, t)

        if not modelo:
            print("Todos los :free de la lista esperan por un 429: no se envía nada. Pasa uno con --modelo o espera.")
            return 1

        previo = modelo in t.estado()["buenos"]
        print(f"Elijo {modelo} ({'ya respondió antes' if previo else 'el primero de la lista: el de más contexto'}).")

    if not orr.es_gratis(modelo):
        print(f"«{modelo}» no es :free; esta prueba solo usa modelos :free.")
        return 3

    ajustes = {"asia_2_x": True, "openrouter_2x": {"modelo": modelo}}      # solo en memoria
    print(f"Pregunta (fija e inocua): {PREGUNTA}\nModelo pedido: {modelo}\nNo se envía nada tuyo.")

    if "--si" not in argv and entrada("Escribe «si» para hacerla: ").strip().lower() not in ("si", "sí"):
        print("Cancelado: no se envió nada.")
        return 2

    try:
        r = orr.responder_con_relevo(ajustes, engine or PermissionEngine(), [{"role": "user", "content": PREGUNTA}], ("publica",),
                                     lambda p, d: print(f"\n{p}") or (("sí", "texto") if "--si" in argv or entrada("¿«si»? ").strip().lower() in ("si", "sí")
                                                                    else ("no", "texto")),
                                     entorno=entorno, transporte=transporte, tope=tope, lista=(lambda: libres) if libres else None, modelo=modelo)
    except RuntimeError as error:
        print(f"FALLA: {error}")
        return 1

    if not r.enviado:                  # no se envió (tu «no», un tope, el modo local): no es un simulacro, y se dice por qué
        print(f"No se envió nada: {r.texto}\n{orr.resumen(ajustes, tope)}")
        return 1

    print(f"Respondió el modelo: {r.modelo}\nRespuesta: {r.texto[:200]}\n{orr.resumen(ajustes, tope)}")
    ok = "56" in r.texto
    print("OK: respondió un modelo :free." if ok else "No quedó confirmado: mira el texto.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
