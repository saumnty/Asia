"""El MODO CÓDIGO con Claude Code REAL sobre un repo de juguete (por defecto C:\\juguete\\repo). GASTA tu plan (2 llamadas, 3 con --compact).
La corres tú, delante del teclado: cada «sí» (abrir, enviar a Claude, correr pruebas, aplicar) lo escribes tú viendo lo que se muestra.

Uso:  scripts\\x2\\probar_modo_codigo_real.ps1 -IniciarSesion      (una sola vez: inicia sesión en la casa de código)
      scripts\\x2\\probar_modo_codigo_real.ps1 [-Repo C:\\juguete\\repo] [-Compact]
No enciende ningún flag (va solo en memoria), no toca config\\settings.json ni defaults.json, no hace push ni commit en tu repo.
Deja un resumen SIN texto de Claude en logs\\checks\\probar_modo_codigo_real.txt: los nombres de los campos de uso del JSON,
los tokens medidos, si --resume retomó la sesión y si /compact funciona dentro de -p.
Con --simulado corre de punta a punta SIN Claude real ni tu «sí» (Claude Code y el modelo local falsos, todo en una carpeta temporal):
sirve para ensayar el propio script antes de gastar el plan."""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core import delegar, paths  # noqa: E402
from core.permissions import PermissionEngine  # noqa: E402
from core.permissions.undo import UndoJournal  # noqa: E402
from core.x2 import contador_claude, modo_codigo as mc  # noqa: E402

for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

PEDIDO_LOCAL = "crea saludo.py con una función saludo(nombre) que devuelva «Hola, <nombre>»"      # el que resuelve el modelo local
PEDIDO_1 = "crea despedida.py con una función despedida(nombre) que devuelva «Adiós, <nombre>» y una prueba en tests/test_despedida.py"
PEDIDO_2 = "implementa en saludo.py una función despedida(nombre) que devuelva «Adiós, <nombre>» y agrégale su prueba"


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True).stdout.strip()


def crear_repo(repo: Path):
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("# Juguete\nUn repo de prueba para el modo código de Asia.\n", encoding="utf-8")
    (repo / "tests").mkdir(exist_ok=True)
    (repo / "tests" / "test_vacio.py").write_text("def test_vacio():\n    assert True\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=juguete", "-c", "user.email=j@j", "commit", "-q", "-m", "inicial")


def iniciar_sesion(settings) -> int:
    from tools.sandbox import minimal_env

    try:
        programa = delegar.ejecutable_de("claude-code", settings)
        paths.CODE_SESSION_DIR.mkdir(parents=True, exist_ok=True)
        home = delegar.carpeta_de_sesion(paths.CODE_SESSION_DIR)
        delegar.limpiar_sesion(home)
    except delegar.DelegacionError as error:
        print(error)
        return 2

    (home / "tmp").mkdir(exist_ok=True)
    (home / delegar.CONFIG_SESION).mkdir(exist_ok=True)
    env = {**minimal_env(home / "tmp"), **delegar.entorno_de_sesion(home)}
    print(f"Se abre Claude Code con la casa de código (distinta de la de /delegar):\n  {home}\nEscribe /login, inicia sesión y sal con /exit. "
          "Tu sesión normal no se toca.")
    subprocess.run([programa], cwd=str(home / "tmp"), env=env, check=False)
    hecha = (home / delegar.CONFIG_SESION / delegar.CREDENCIALES).is_file()
    print("OK: la sesión de la casa de código quedó guardada." if hecha else "MAL: no quedó ningún archivo de sesión.")
    return 0 if hecha else 1


def preguntar(pregunta, detalle=""):
    print("\n" + "=" * 70 + f"\n{pregunta}\n" + (f"\n{detalle}\n" if detalle else ""))
    return input("Responde «sí» o «no»: ").strip().lower(), "texto"


def crear_brain(settings_manager=None):
    """Lo mínimo de Brain que usa el modo código: sus settings (los mismos que usa Asia), para el modelo local de los pedidos fáciles."""
    from types import SimpleNamespace

    if settings_manager is None:
        from config.settings_manager import SettingsManager

        settings_manager = SettingsManager()

    return SimpleNamespace(settings=settings_manager)


def crear_modo(settings, motor, ask, diario, brain=None):
    return mc.ModoCodigo(settings, motor, ask, brain if brain is not None else crear_brain(), journal=diario)


def revisar_primera_llamada(e1, campos_uso, respuesta) -> tuple:
    """(pasos, siguio): revisa sesión, contexto y JSON SOLO si la primera llamada llegó a Claude (`e1.llamadas >= 1`).
    Si no llegó (dijiste «no», falta la sesión, error antes de enviar…) no hay nada que medir: un solo paso explica por qué y los demás
    quedan «omitidos» (bien=None), no MAL: antes salían MAL falsos porque se revisaba antes de que Claude respondiera."""
    if e1.llamadas < 1:
        no_enviada = "No se envió nada" in str(respuesta)
        return [("la primera llamada llegó a Claude", None if no_enviada else False,
                 ("dijiste «no»: no se envió nada" if no_enviada else str(respuesta).strip()[:200]) + " · resto de revisiones omitidas")], False

    return [("campos de uso del JSON (solo nombres)", bool(campos_uso), ", ".join(campos_uso) or "ninguno: se usa el respaldo por tamaño"),
            ("la primera llamada creó la sesión (--session-id)", e1.en_claude, f"id {e1.id[:8]}"),
            ("se midió el contexto", e1.tokens > 0, f"~{e1.tokens} tokens")], True


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--repo", default=r"C:\juguete\repo")
    parser.add_argument("--iniciar-sesion", action="store_true")
    parser.add_argument("--compact", action="store_true", help="prueba además /compact dentro de -p (1 llamada más)")
    parser.add_argument("--simulado", action="store_true", help="ensayo en seco: Claude Code y modelo local falsos, sin red ni «sí» a mano")
    args = parser.parse_args(argv)

    if args.simulado:
        return simulado(args)

    if not getattr(sys.stdin, "isatty", lambda: False)():
        print("Esto sale a Anthropic y pide tu «sí»: necesita que estés delante del teclado.")
        return 2

    from config.settings_manager import SettingsManager

    settings = {"asia_2_x": True, "delegar": SettingsManager().get("delegar") or {}}

    if args.iniciar_sesion:
        return iniciar_sesion(settings)

    repo = Path(args.repo)

    if not (repo / ".git").exists():
        if input(f"{repo} no existe como repo. ¿Lo creo con 2 archivos de juguete? («sí»): ").strip().lower() not in ("si", "sí"):
            return 2

        crear_repo(repo)

    return correr(settings, Path(args.repo), preguntar, args.compact)


def correr(settings, repo: Path, ask, compact=False, estado_dir=None, contador=None, extras=None, salida=None) -> int:
    """El recorrido completo. `estado_dir`, `contador`, `extras` (casa, ejecutor, local, pruebas…) y `salida` solo los usa --simulado."""
    cargar = lambda: mc.cargar(estado_dir)        # noqa: E731
    veces = lambda: contador_claude.conteo(contador)["por_tipo_dia"].get("codigo", 0)      # noqa: E731

    if cargar().activa:
        print("Ya hay una sesión de código abierta (data\\codigo\\sesion.json). Ciérrala con /codigo cerrar y repite.")
        return 2

    resultados = []

    def ok(paso, bien, detalle=""):
        resultados.append((paso, None if bien is None else bool(bien), detalle))
        print(f"{'-- ' if bien is None else 'OK ' if bien else 'MAL'} {paso}: {detalle}")

    with tempfile.TemporaryDirectory(prefix="probar_codigo_") as tmp:
        diario = UndoJournal(folder=Path(tmp) / "undo", session="prueba")
        motor = PermissionEngine(folders=[repo])
        m = mc.ModoCodigo(settings, motor, ask, crear_brain(SimpleNamespace(get=lambda *a, **k: None) if extras is not None else None),
                          journal=diario, estado_dir=estado_dir, contador=contador, **(extras or {}))
        hoy_antes = veces()
        print(m.comando(f'iniciar "{repo}"'))

        if not cargar().activa:
            return 1

        try:
            # 1) un pedido fácil: lo resuelve el modelo local (no gasta Claude). Solo informa; nunca da MAL.
            local = m.pedido(PEDIDO_LOCAL)
            print("\n" + local)
            ok("el pedido fácil lo resolvió el modelo local", True if local.startswith("[Usé: modelo local]") else None,
               "diff con rutas desde la raíz (sin «repo/» delante)" if local.startswith("[Usé: modelo local]") else "no lo resolvió el local")

            if (repo / repo.name).exists():
                ok("el local no creó «" + repo.name + "\\" + repo.name + "»", False, f"existe {repo / repo.name}")

            # 2) los pedidos que SÍ van a Claude (forzados): solo tras el primero tiene sentido revisar sesión, contexto y JSON
            respuesta = m.pedido(PEDIDO_1, forzar="claude")
            print("\n" + respuesta)
            e1 = cargar()
            pasos, siguio = revisar_primera_llamada(e1, m.campos_uso, respuesta)

            for paso in pasos:
                ok(*paso)

            if not siguio:
                return finalizar(resultados, salida)          # el `finally` cierra la sesión

            print("\n" + m.pedido(PEDIDO_2, forzar="claude"))
            e2 = cargar()
            ok("la segunda llamada retomó la misma sesión (--resume)", e2.id == e1.id and e2.llamadas == 2, f"{e2.llamadas} llamadas")
            ok("el contador cuenta las llamadas de código", veces() - hoy_antes == e2.llamadas, f"hoy {veces()}")
            ok("tu proyecto sigue sin commits nuevos de Asia", git(repo, "log", "--oneline").count("\n") == 0, "")

            if compact:
                prep = m._prep(cargar(), sincronizar=False)
                r = m._llamar_claude(cargar(), prep, "/compact", compactar=True)
                ok("/compact funciona dentro de -p", r["codigo"] == 0 and not r["es_error"], f"código {r['codigo']}")

            print("\n" + m.estado())
            print("\nProbando /deshacer sobre lo aplicado:")
            hechos = diario.undo(PermissionEngine(folders=[repo]), 5, ask)
            ok("/deshacer revierte lo que escribió Asia", all(h.hecho for h in hechos) if hechos else True, f"{len(hechos)} archivo(s)")
        finally:
            print(m.comando("cerrar"))

    return finalizar(resultados, salida)


def simulado(args) -> int:
    """Ensayo en seco de punta a punta: Claude Code y modelo local FALSOS, «sí» automáticos, todo en una carpeta temporal.
    El repo se llama «repo» (como el real) y el local escribe «repo/saludo.py», justo el caso que daba repo\\repo."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from x2_claude_falso import ClaudeFalso

    def guion(cwd, tarea):
        if "despedida.py" in tarea and "crea" in tarea:
            (cwd / "despedida.py").write_text("def despedida(nombre):\n    return f'Adiós, {nombre}'\n", encoding="utf-8")
            (cwd / "tests").mkdir(exist_ok=True)
            (cwd / "tests" / "test_despedida.py").write_text("def test_d():\n    assert True\n", encoding="utf-8")
        else:
            with open(cwd / "saludo.py", "a", encoding="utf-8") as f:
                f.write("\n\ndef despedida(nombre):\n    return f'Adiós, {nombre}'\n")

        return "Listo (simulado)."

    def local(mensajes):
        return "=== ARCHIVO: repo/saludo.py ===\ndef saludo(nombre):\n    return f'Hola, {nombre}'\n=== FIN ==="

    def si(pregunta, detalle=""):
        print(f"[sí automático] {pregunta}")
        return "sí", "texto"

    with tempfile.TemporaryDirectory(prefix="probar_codigo_simulado_") as base:
        base = Path(base)
        repo = base / "juguete" / "repo"
        crear_repo(repo)
        (base / "casa" / ".claude").mkdir(parents=True)               # la sesión de la casa de código, FALSA (un token de mentira)
        (base / "casa" / ".claude" / ".credentials.json").write_text(
            json.dumps({"claudeAiOauth": {"accessToken": "tok_" + "x" * 40}}), encoding="utf-8")
        extras = dict(casa=base / "casa", ejecutor=ClaudeFalso(guion, tokens=24_000), local=local, bitacora=base / "bitacora.jsonl",
                      pruebas=lambda worktree: "2 passed (simulado)")
        return correr({"asia_2_x": True}, repo, si, args.compact, estado_dir=base / "estado", contador=base / "contador.json", extras=extras,
                      salida=base / "resumen_simulado.txt")


def finalizar(resultados, salida=None) -> int:
    ruta = Path(salida) if salida else Path(paths.CHECKS_DIR) / "probar_modo_codigo_real.txt"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(f"{'-- ' if bien is None else 'OK ' if bien else 'MAL'} {paso}: {detalle}" for paso, bien, detalle in resultados) + "\n",
                    encoding="utf-8")
    print(f"\nResumen (sin texto de Claude) en {ruta}")
    return 0 if all(bien is not False for _, bien, _ in resultados) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
