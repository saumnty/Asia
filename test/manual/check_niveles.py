"""check_niveles (simulado): la elección de nivel por tipo de tarea. Sin Ollama, sin red, sin claves. `python test/manual/check_niveles.py`
imprime una tabla y sale con 1 si algún caso falla. (Un check REAL con Gemini/Claude necesita tu sí y tu clave: no está aquí.)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core.x2 import tareas  # noqa: E402

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

# (acción, dominio, charla, etiquetas, texto, el local falló, esperado: (niveles, claude_directo))
CASOS = [
    ("remember", None, False, ("usuario",), "recuerda que mi cumple es el 3", False, ((1,), False)),
    ("generate_code", None, False, ("usuario",), "escribe una función que ordene", False, ((1, 2, 3), False)),
    ("review_project", None, False, ("archivo",), "revisa mi proyecto", False, ((1, 3), False)),
    (None, "general", False, ("usuario",), "qué es la entropía", False, ((1, 2), False)),
    (None, None, True, ("usuario",), "hola, cómo estás", False, ((1,), False)),
    (None, "general", False, ("usuario",), "me siento muy triste, qué es la entropía", True, ((1,), False)),
    (None, "general", False, ("usuario",), "es confidencial: dame un consejo de arquitectura", False, ((1,), False)),
    (None, "general", False, ("usuario",), "es confidencial: dame un consejo de arquitectura", True, ((1,), True)),
    ("remember", None, False, ("usuario",), "es confidencial: mi clave", True, ((1,), False)),
    ("accion_inventada", None, False, ("publica",), "lo que sea", True, ((1,), False)),
    (None, "general", False, ("memoria", "usuario"), "cuál es mi diagnóstico", True, ((1,), False)),
]


def correr() -> list:
    filas = []

    for accion, dominio, charla, etiquetas, texto, fallo, (niveles_esperados, directo_esperado) in CASOS:
        plan = tareas.planear(accion, dominio, etiquetas=etiquetas, texto=texto, charla=charla, local_fallo=fallo)
        ok = plan.niveles == niveles_esperados and plan.claude_directo is directo_esperado
        filas.append((ok, accion or dominio or "charla", plan.tipo, plan.niveles, plan.claude_directo, texto[:40]))

    return filas


if __name__ == "__main__":
    filas = correr()

    for ok, origen, tipo, niveles, directo, texto in filas:
        print(f"{'OK  ' if ok else 'FALLA'} {origen:<18} {tipo:<16} niveles={niveles} claude_directo={directo}  «{texto}»")

    print(f"{sum(f[0] for f in filas)}/{len(filas)} casos")
    sys.exit(0 if all(f[0] for f in filas) else 1)
