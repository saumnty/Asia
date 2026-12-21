"""check_mcp: prueba un servidor MCP real de principio a fin (B5). La corres tú, fuera de pytest.

    .venv\\Scripts\\python.exe test\\manual\\check_mcp.py --config docs\\ejemplos\\mcp_git.json
    .venv\\Scripts\\python.exe test\\manual\\check_mcp.py                 usa mcp_servers de tus ajustes

Pasos: lista las herramientas; hace una lectura (libre: no debe preguntar) y una escritura (debe preguntar:
puedes responder que no); y comprueba que las dos quedaron en logs/mcp.jsonl y la pregunta en la bitácora
de permisos. Asia no instala nada: si el comando del servidor no está, lo dice y termina (código 2). Ojo:
`uvx` y `npx` descargan el paquete la primera vez; instálalo tú antes y fija la versión.

La carpeta de trabajo es la "raiz" del servidor. Por defecto, para mcp-server-git: lee con git_status y
pide crear la rama asia/prueba-mcp.
"""
import argparse
import json
import sys
from pathlib import Path

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from core import paths, programas  # noqa: E402
from core.mcp.client import MCPError, program_path  # noqa: E402
from core.mcp.tools import MCPHub, validate_servers  # noqa: E402
from core.permissions import PermissionEngine, audit  # noqa: E402

LECTURA = "git_status"
ESCRITURA = "git_create_branch"
RAMA = "asia/prueba-mcp"


def preguntar(pregunta, detalle=""):
    if not getattr(sys.stdin, "isatty", lambda: False)():
        return None
    print("\n" + pregunta + ("\n  " + detalle if detalle else ""))
    try:
        return input("sí / no > "), "texto"
    except EOFError:
        return None


def cargar_servidores(config) -> dict:
    if config:
        return json.loads(Path(config).read_text(encoding="utf-8-sig")).get("mcp_servers") or {}

    from config.settings_manager import SettingsManager

    return SettingsManager().get("mcp_servers") or {}


def disponible(server: dict, vetados=()) -> str:
    """"" si el comando se puede arrancar; si no, lo que falta."""
    comando = server["comando"]

    if any("VERSION" in c or "\\ruta\\al\\" in c for c in comando):
        return "el ejemplo todavía tiene VERSION o la ruta de muestra: cámbialas por las tuyas"

    # La misma búsqueda con la que Asia lo arranca: la carpeta actual no cuenta.
    try:
        programa = program_path(comando[0], [*filter(None, [server.get("raiz")]), *vetados],
                                [str(p) for p in server.get("path_extra") or []])
    except MCPError as error:
        return str(error)

    return "" if Path(programa).is_file() else f"no encuentro «{comando[0]}»"


def probar(nombre: str, server: dict, hub: MCPHub, preguntas: list, fuera: bool = False) -> list:
    """[(paso, bien, detalle)]. preguntas: la lista donde ask anota lo que preguntó."""
    pasos = []
    herramientas = {h["nombre"]: h["accion"] for h in hub.list_tools(nombre)}
    pasos.append(("listar", bool(herramientas), f"{len(herramientas)} herramientas: {', '.join(sorted(herramientas))}"))
    argumentos = {"repo_path": server["raiz"]} if server.get("raiz") else {}

    antes = len(preguntas)
    lectura = hub.call(nombre, LECTURA, argumentos)
    libre = len(preguntas) == antes
    # Fuera de tus carpetas, leer tiene que haber preguntado; dentro, no.
    pasos.append(("lectura preguntada" if fuera else "lectura libre",
                  lectura.permitido and not lectura.error and libre != fuera,
                  lectura.mensaje or lectura.texto[:200] or "sin salida"))

    antes = len(preguntas)
    escritura = hub.call(nombre, ESCRITURA, {**argumentos, "branch_name": RAMA})
    pasos.append(("escritura preguntada", len(preguntas) > antes,
                  "dijiste que sí" if escritura.permitido else (escritura.mensaje or "no se hizo")))
    return pasos


def main(argv=None, ask=preguntar) -> int:
    parser = argparse.ArgumentParser(description="Prueba un servidor MCP real.")
    parser.add_argument("--config", help="JSON con mcp_servers (por defecto, tus ajustes)")
    parser.add_argument("--servidor", default="git")
    args = parser.parse_args(argv)

    servidores = cargar_servidores(args.config)
    errores = validate_servers(servidores)

    if errores:
        print("\n".join(errores))
        return 2

    server = servidores.get(args.servidor)

    if server is None:
        print(f"{args.servidor} no está en mcp_servers. Hay: {', '.join(servidores) or 'ninguno'}.")
        return 2

    falta = disponible(server, programas.proyectos_de([Path.cwd()]))

    if falta:
        print(f"No puedo probar {args.servidor}: {falta}. No instalo nada por ti.")
        return 2

    preguntas = []

    def contando(pregunta, detalle=""):
        if "¿Arranco el servidor MCP" not in pregunta:          # arrancar el servidor se pregunta antes de todo: no cuenta como pregunta de la llamada
            preguntas.append(pregunta)

        return ask(pregunta, detalle)

    # Tus carpetas de trabajo son la actual, no la "raiz" del servidor: un repo de fuera pregunta, como en Asia.
    engine = PermissionEngine(folders=[Path.cwd()])
    hub = MCPHub({args.servidor: server}, engine, ask=contando)

    try:
        raiz = Path(server.get("raiz") or Path.cwd()).resolve()
        fuera = not raiz.is_relative_to(Path.cwd().resolve())
        pasos = probar(args.servidor, server, hub, preguntas, fuera)
    except MCPError as error:
        print(f"MCP: {error}")
        return 1
    finally:
        hub.close()

    lineas = Path(paths.MCP_AUDIT_FILE).read_text(encoding="utf-8").splitlines()
    anotadas = {json.loads(linea)["herramienta"] for linea in lineas[-2:]}
    preguntada = any(e["herramienta"] == f"mcp:{args.servidor}" and e["decision"].startswith("preguntar")
                     for e in audit.recent_entries(limit=0))
    pasos.append(("bitácora", anotadas == {LECTURA, ESCRITURA} and preguntada,
                  f"{paths.MCP_AUDIT_FILE.name} y {paths.PERMISSIONS_AUDIT_FILE.name}"))

    for paso, bien, detalle in pasos:
        print(f"{'OK ' if bien else 'MAL'} {paso}: {detalle}")

    return 0 if all(bien for _, bien, _ in pasos) else 1


if __name__ == "__main__":
    sys.exit(main())
