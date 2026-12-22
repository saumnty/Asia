"""check_niveles (simulado): la elección de nivel por tipo de tarea y su conexión a Brain. Sin Ollama, sin red, sin claves.
`python test/manual/check_niveles.py` imprime dos tablas (el plan por caso; y cada manejador de Brain, con un Brain falso que
corre `cableado.por_niveles`) y sale con 1 si algo falla. (Un check REAL con Claude: scripts/x2/probar_claude_real.ps1.)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import tempfile  # noqa: E402
from types import SimpleNamespace  # noqa: E402

from core.brain import Brain  # noqa: E402
from core.x2 import cableado, tareas  # noqa: E402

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


class _Claude:
    """El cliente de Claude, falso: anota lo que le llegaría."""
    nombre, local, acepta_etiquetas = "claude-code", False, True

    def __init__(self):
        self.vistos = []

    def __call__(self, texto, etiquetas=None):
        self.vistos.append(texto)
        return "respuesta simulada"


def correr_brain() -> list:
    """Cada manejador de Brain por `cableado.por_niveles` con un manejador que falla (""): quién responde. Solo lo que no toca
    archivos, es de un tipo que puede salir y es sensible y difícil llega a Claude; lo demás se queda en tu modelo local."""
    from core.gastos.libro import LibroGastos
    from core.permissions import PermissionEngine
    from providers.capa import RegistroGastos

    from pathlib import Path

    from core import paths

    filas = []
    # Las bitácoras van a una carpeta temporal: sin esto (corrido a mano) escribía líneas falsas en logs/ reales (12:57 del 17-dic).
    redirigidas = ("EXTERNAL_AUDIT_FILE", "PERMISSIONS_AUDIT_FILE", "SPEND_FILE", "DELEGATE_LOG_FILE", "MCP_AUDIT_FILE")
    originales = {n: getattr(paths, n) for n in redirigidas}

    with tempfile.TemporaryDirectory() as tmp:
        for n in redirigidas:
            setattr(paths, n, Path(tmp) / "logs" / f"{n}.jsonl")

        from core.x2.ejemplos import Ejemplos

        try:
            for accion in sorted(Brain.HANDLERS):
                claude = _Claude()
                engine = PermissionEngine(folders=[Path(tmp)])
                brain = SimpleNamespace(settings={"asia_2_x": True}, sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                                        correr_con_permisos=lambda nombre, fn: fn(lambda p, d: ("sí", "texto")), cliente_nivel3=claude,   # lo sensible y difícil sube solo con tu sí
                                        registro_2x=RegistroGastos(libro=LibroGastos(Path(tmp) / "g.jsonl")),
                                        ejemplos_2x=Ejemplos(base=Path(tmp) / "m"))
                cableado.por_niveles(brain, accion, "es confidencial: haz lo que te pedí", {}, lambda: "")
                sube = bool(claude.vistos)
                esperado = accion == "generate_code"               # el único con tipo que sale, sin archivos
                filas.append((sube == esperado, accion, brain.plan_2x.tipo, brain.plan_2x.niveles, sube))
        finally:
            for n, ruta in originales.items():
                setattr(paths, n, ruta)

    return filas


if __name__ == "__main__":
    filas = correr()

    for ok, origen, tipo, niveles, directo, texto in filas:
        print(f"{'OK  ' if ok else 'FALLA'} {origen:<18} {tipo:<16} niveles={niveles} claude_directo={directo}  «{texto}»")

    print(f"{sum(f[0] for f in filas)}/{len(filas)} casos")
    print("\nManejadores de Brain (el manejador falla; texto sensible):")
    brain_filas = correr_brain()

    for ok, accion, tipo, niveles, sube in brain_filas:
        print(f"{'OK  ' if ok else 'FALLA'} {accion:<28} {tipo:<16} niveles={niveles} llega_a_claude={sube}")

    print(f"{sum(f[0] for f in brain_filas)}/{len(brain_filas)} manejadores")
    sys.exit(0 if all(f[0] for f in filas + brain_filas) else 1)
