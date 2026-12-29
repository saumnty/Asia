"""CLI-Anything con plantilla de Asia: generar un CLI para una app sin MCP, informe de instalación y ejecución por F2 (solo 2.x).

    /cli generar <spec.json> | informe <app> | registrar <app> | ejecutar <app> <comando> [clave=valor ...]

Nunca `cli-hub` ni ninguna descarga: el CLI es la PLANTILLA de abajo con tu especificación metida como datos (no como
código). La especificación:

    {"app": "mi-app", "programa": "C:\\\\ruta\\\\app.exe", "simulado": true,
     "comandos": [{"nombre": "exportar", "ayuda": "…", "args": ["--salida", "{destino}"]}]}

Con "simulado": true (por defecto) el CLI solo dice qué correría. «registrar» (instalar en Asia) no toca el sistema: audita la carpeta
generada y, con tu «sí», la anota por su hash. «ejecutar» pregunta cada vez y corre por F2 (tools/sandbox.py: venv
desechable, entorno mínimo, tope de tiempo). **F2 no aísla el sistema**: con "simulado": false, el programa corre como tú.
"""
import json
import re
import subprocess
from pathlib import Path

from core import paths
from core.permissions import EJECUTAR, ESCRIBIR, LEER, Request
from core.provenance import HERRAMIENTA, como_dato
from core.secrets_filter import redact
from core.session import Session
from core.x2 import auditoria_cli, cli_capa, comun, skills
from tools.sandbox import SandboxRunner, format_result

ACCIONES = ("generar", "informe", "registrar", "ejecutar")
NOMBRE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
HUECO = re.compile(r"\{([a-z_]{1,20})\}")
MAX_SPEC, MAX_COMANDOS, MAX_ARGS, MAX_VALOR = 20_000, 12, 12, 200
MAX_DETALLE = 6_000                 # lo que se aprueba se ve entero o no se hace
LANZADORES = frozenset({"conhost", "wt", "wsl", "bash", "hh", "pcalua", "scriptrunner", "wsreset"})
TIEMPO_S = 30
USO = "Uso: /cli generar <spec.json> | informe <app> | registrar <app> | ejecutar <app> <comando> [clave=valor ...]"

PLANTILLA = '''"""CLI generado por Asia (plantilla fija). No instala ni descarga nada."""
import json
import os
import subprocess
import sys

SPEC = json.loads(@@SPEC@@)
MALOS = set("&|;<>`$%^\\r\\n\\x00")


def armar(argv):
    comandos = {c["nombre"]: c for c in SPEC["comandos"]}
    if not argv or argv[0] not in comandos:
        raise SystemExit("comandos: " + ", ".join(comandos))
    valores = {}
    for par in argv[1:]:
        clave, igual, valor = par.partition("=")
        if not igual or clave in valores or len(valor) > 200 or valor.startswith(("-", "/")) or MALOS & set(valor) \\
                or ".." in valor:
            raise SystemExit("valor no permitido: " + clave)
        valores[clave] = valor
    orden, usados = [SPEC["programa"]], set()
    for arg in comandos[argv[0]]["args"]:
        for clave, valor in valores.items():
            if "{" + clave + "}" in arg:
                usados.add(clave)
        partes = arg.split("{")
        texto = partes[0]
        for parte in partes[1:]:
            clave, cierra, resto = parte.partition("}")
            if not cierra or clave not in valores:
                raise SystemExit("falta " + clave + "=...")
            texto += valores[clave] + resto
        orden.append(texto)
    if usados != set(valores):
        raise SystemExit("sobran valores")
    return orden


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")          # con -I no se lee PYTHONIOENCODING
    orden = armar(argv)
    if SPEC["simulado"] or not os.path.isfile(SPEC["programa"]):
        print("[simulado] correría:", subprocess.list2cmdline(orden))
        return 0
    return subprocess.run(orden, shell=False, stdin=subprocess.DEVNULL, timeout=20).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''


class ErrorSpec(Exception):
    pass


def _linea(texto, tope=200) -> str:
    return "".join(c for c in str(texto) if c.isprintable())[:tope]


def validar(spec) -> dict:
    """La especificación normalizada, o ErrorSpec."""
    if not isinstance(spec, dict) or not NOMBRE.match(str(spec.get("app", ""))):
        raise ErrorSpec("«app» va en minúsculas, números y guiones (hasta 32)")
    programa = spec.get("programa")
    if not isinstance(programa, str) or not programa or len(programa) > 260 or not programa.isprintable() \
            or programa.startswith(("\\\\", "//")) or not Path(programa).is_absolute():
        raise ErrorSpec("«programa» debe ser la ruta completa de un programa local")
    programa = str(Path(programa).resolve())        # se veta y se guarda la ruta real («cmd.exe\\.» es cmd.exe)
    base = cli_capa.nombre_binario(programa)
    if not base or base in LANZADORES or base in cli_capa.VETADOS or cli_capa.PATRON_VETADO.match(base):
        raise ErrorSpec(f"«{base}» instala, descarga, borra o abre otro intérprete: vetado")
    if Path(programa).suffix.lower() != ".exe":
        raise ErrorSpec("el programa tiene que ser un .exe (no un script)")
    comandos = spec.get("comandos")
    if not isinstance(comandos, list) or not 1 <= len(comandos) <= MAX_COMANDOS:
        raise ErrorSpec(f"«comandos» es una lista de 1 a {MAX_COMANDOS}")
    limpios = []
    for c in comandos:
        args = c.get("args") if isinstance(c, dict) else None
        if not isinstance(c, dict) or not NOMBRE.match(str(c.get("nombre", ""))) or not isinstance(args, list) \
                or len(args) > MAX_ARGS or not all(isinstance(a, str) and a.isprintable() and len(a) <= MAX_VALOR
                                                   and not cli_capa.META.search(HUECO.sub("", a)) for a in args):
            raise ErrorSpec("cada comando lleva «nombre» y «args» (lista de textos sin operadores de shell)")
        limpios.append({"nombre": c["nombre"], "ayuda": _linea(c.get("ayuda", "")), "args": list(args)})
    if len({c["nombre"] for c in limpios}) != len(limpios):
        raise ErrorSpec("hay dos comandos con el mismo nombre")
    return {"app": spec["app"], "programa": programa, "simulado": spec.get("simulado", True) is not False,
            "comandos": limpios}


def codigo_de(spec: dict) -> str:
    # repr de un JSON: lo tuyo entra como datos, nunca como código.
    return PLANTILLA.replace("@@SPEC@@", repr(json.dumps(spec, ensure_ascii=True)))


def _raiz(brain) -> Path:
    return Path(getattr(brain, "cli_generados", None) or paths.CLI_GENERATED_DIR)


def _aprobados(brain) -> skills.Aprobadas:
    return skills.Aprobadas(getattr(brain, "cli_aprobados", None) or paths.CLI_APPROVED_FILE)


class _Generado:
    def __init__(self, carpeta: Path):
        self.carpeta, self.nombre = carpeta, "generado:" + carpeta.name
        self.hash = skills.hash_de(carpeta)


def generar(brain, archivo, engine, ask) -> str:
    ruta = Path(archivo).expanduser()
    ruta = ruta if ruta.is_absolute() else Session.get_user_cwd() / ruta
    paso = comun.puerta(brain.settings, engine, Request("cli", "leer", str(ruta), nivel=LEER), ask)
    if not paso:
        return paso.motivo or "Sin permiso para leer esa especificación."
    try:
        if ruta.stat().st_size > MAX_SPEC:
            return "La especificación es demasiado grande."
        spec = validar(json.loads(ruta.read_text(encoding="utf-8-sig")))
    except ErrorSpec as error:
        return f"No generé nada: {error}."
    except (OSError, ValueError, RecursionError) as error:
        return f"No pude leer la especificación ({type(error).__name__})."
    carpeta = _raiz(brain) / spec["app"]
    codigo = codigo_de(spec)
    entera = redact(json.dumps(spec, ensure_ascii=False, indent=1))[0]
    if len(entera) > MAX_DETALLE:
        return f"No generé nada: la especificación no cabe en la pregunta ({len(entera)} caracteres): pártela."
    paso = comun.puerta(brain.settings, engine, Request(
        "x2-cli", "crear", str(carpeta / "cli.py"), nivel=ESCRIBIR, existe=(carpeta / "cli.py").exists(),
        sha256=comun.sha256(codigo), pregunta=f"¿Genero el CLI de «{spec['app']}»?",
        detalle=entera), ask)
    if not paso:
        return paso.motivo or "No generé nada."
    carpeta.mkdir(parents=True, exist_ok=True)
    readme = [f"# {spec['app']} (CLI generado por Asia)", "", f"Programa: {spec['programa']}",
              "Modo: " + ("SIMULADO" if spec["simulado"] else "REAL"), "", "Comandos:",
              *(f"- {c['nombre']}: {c['ayuda']}" for c in spec["comandos"])]
    (carpeta / "cli.py").write_text(codigo, encoding="utf-8")
    (carpeta / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
    (carpeta / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")
    return f"Generado en {carpeta}. Mira /cli informe {spec['app']} antes de /cli registrar {spec['app']}."


def _abrir(brain, app) -> tuple:
    """(carpeta, spec) de un CLI generado, o ErrorSpec. El cli.py tiene que ser EXACTAMENTE el de la plantilla."""
    if not NOMBRE.match(app):
        raise ErrorSpec("nombre no válido")
    carpeta = _raiz(brain) / app
    try:
        if skills.tiene_enlaces(carpeta):
            raise ErrorSpec("la carpeta tiene enlaces")
        spec = validar(json.loads((carpeta / "spec.json").read_text(encoding="utf-8")))
        if (carpeta / "cli.py").read_text(encoding="utf-8") != codigo_de(spec):
            raise ErrorSpec("cli.py no coincide con la plantilla: vuelve a generarlo")
    except (OSError, ValueError, RecursionError):
        raise ErrorSpec("no existe o está roto: genera con /cli generar") from None
    return carpeta, spec


def informe(brain, app, engine, ask) -> str:
    try:
        carpeta, spec = _abrir(brain, app)
    except ErrorSpec as error:
        return f"«{_linea(app, 40)}»: {error}."
    auditoria = auditoria_cli.auditar(carpeta, brain.settings, engine, ask, ya_permitido=True)
    instalado = _aprobados(brain).vigente(_Generado(carpeta))
    return "\n".join([
        f"Informe de instalación de «{spec['app']}»",
        f"- Programa que llama: {spec['programa']} ({'SIMULADO: no se llama' if spec['simulado'] else 'REAL: se llama'})",
        "- Comandos (con sus argumentos):",
        *(f"    {c['nombre']}: {redact(subprocess.list2cmdline(c['args']))[0]}" for c in spec["comandos"]),
        f"- Archivos: {', '.join(sorted(p.name for p in carpeta.iterdir()))} en {carpeta}",
        "- Se instala en el sistema: nada (ni PATH, ni paquetes, ni red)",
        f"- Estado: {'instalado (aprobado con este contenido)' if instalado else 'sin instalar'}",
        "", auditoria_cli.texto_informe(auditoria)])


def instalar(brain, app, engine, ask) -> str:
    try:
        carpeta, spec = _abrir(brain, app)
    except ErrorSpec as error:
        return f"«{_linea(app, 40)}»: {error}."
    generado = _Generado(carpeta)
    detalle = informe(brain, app, engine, ask)
    if len(detalle) > MAX_DETALLE:
        return f"No instalé «{spec['app']}»: el informe no cabe en la pregunta. Haz menos comandos."
    paso = comun.puerta(brain.settings, engine, Request(
        "x2-cli", "aprobar", f"{spec['app']}@{generado.hash[:16]}", nivel=EJECUTAR,
        pregunta=f"¿Instalo (apruebo) el CLI «{spec['app']}» tal como está?",
        detalle=detalle), ask)
    if not paso:
        return f"No instalé «{spec['app']}»."
    if skills.hash_de(carpeta) != generado.hash:
        return "No lo instalé: cambió mientras preguntaba."
    _aprobados(brain).aprobar(generado)
    return f"Instalado «{spec['app']}» (solo anotado por su hash; el sistema no cambió)."


def ejecutar(brain, app, args, engine, ask) -> str:
    try:
        carpeta, spec = _abrir(brain, app)
    except ErrorSpec as error:
        return f"«{_linea(app, 40)}»: {error}."
    aprobados, generado = _aprobados(brain), _Generado(carpeta)
    if not aprobados.vigente(generado):
        return f"No lo corrí: «{spec['app']}» no está instalado con este contenido (/cli registrar {spec['app']})."
    visible = redact(" ".join([spec["app"], *args]))[0]
    if len(visible) > 1000 or not visible.isprintable():
        return "Orden demasiado larga o con caracteres raros."
    codigo = codigo_de(spec)
    lanzador = f"import sys\nsys.argv = {['cli.py', *args]!r}\n"
    plantilla = {"__name__": "cli_generado"}
    exec(codigo, plantilla)                             # la plantilla de Asia; la especificación entra como datos
    try:
        final = redact(subprocess.list2cmdline(plantilla["armar"](list(args))))[0]
    except SystemExit as error:
        return f"No lo corrí: {_linea(error)}."
    if len(final) > MAX_DETALLE:
        return "No lo corrí: la orden final no cabe en la pregunta."
    paso = comun.puerta(brain.settings, engine, Request(
        "x2-cli", "ejecutar", f"{visible} @{comun.sha256(lanzador + codigo)[:12]}", nivel=EJECUTAR,
        pregunta=f"¿Ejecuto «{visible[:150]}»?",
        detalle=f"Orden: {final}\n"
                f"{'Modo simulado.' if spec['simulado'] else 'Llama a ' + spec['programa'] + ' con tus permisos.'} "
                "F2: venv desechable y tope de tiempo; no es un sandbox del sistema."), ask)
    if not paso:
        return paso.motivo or "No lo corrí."
    if not aprobados.vigente(_Generado(carpeta)):
        return "No lo corrí: cambió mientras preguntaba."
    runner = getattr(brain, "runner_f2", None) or SandboxRunner(timeout=TIEMPO_S)
    resultado = runner.run(lanzador + codigo, "cli.py")
    texto = redact(format_result(spec["app"], resultado, TIEMPO_S))[0]
    return como_dato(_linea_multi(texto), HERRAMIENTA, fuente=f"cli:{spec['app']}")


def _linea_multi(texto) -> str:
    return "".join(c for c in str(texto) if c == "\n" or c.isprintable())[:8000]


def comando(brain, partes: list, engine, ask) -> str:
    """`partes` es lo que va tras /cli, ya sin comillas."""
    if not comun.flag_2x.activo(brain.settings):
        return comun.FLAG_APAGADO
    accion, resto = partes[0].lower(), partes[1:]
    if accion == "generar" and len(resto) == 1:
        return generar(brain, resto[0], engine, ask)
    if accion == "informe" and len(resto) == 1:
        return informe(brain, resto[0], engine, ask)
    if accion == "registrar" and len(resto) == 1:
        return instalar(brain, resto[0], engine, ask)
    if accion == "ejecutar" and len(resto) >= 2:
        return ejecutar(brain, resto[0], resto[1:], engine, ask)
    return USO
