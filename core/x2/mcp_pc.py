"""P · Control de la PC por MCP, SOLO archivos y terminal (la pantalla no: va con «Control de la laptop»). Solo con asia_2_x.

Un servidor MCP por stdio (JSON-RPC 2.0, un mensaje por línea) sobre las carpetas que TÚ elijas
(settings "mcp_pc": {"carpetas": [...], "binarios": [...], "tiempo_s": 30}; sin carpetas no sirve nada, sin binarios no
ejecuta nada). Todo pasa por el motor de permisos, con las carpetas elegidas como carpetas de trabajo:

- **carpetas, listar, leer**: libres dentro de ellas. Las mismas exclusiones que la biblioteca (.env, claves, .git, memory/,
  logs/, settings.json, binarios, >1 MB), además de data/ de Asia; lo devuelto sale sin secretos.
- **escribir**: pregunta cada vez, con el diff; guarda copia de lo que había.
- **ejecutar**: pregunta cada vez; la orden es una lista (sin shell), el programa va por nombre, tiene que estar en tu
  lista blanca y pasa la auditoría de core/x2/cli_capa.py (nada de shells, intérpretes, git, instaladores ni borrado).
  Corre con entorno mínimo y tope de tiempo. **No es un sandbox**: el programa que apruebes corre como tú.

La pregunta va al DUEÑO, no al cliente MCP: la contesta `ask`. Lanzado por un cliente externo (`python -m core.x2.mcp_pc`)
no hay quien conteste, así que escribir y ejecutar se niegan. En modo confidencial `local` no sirve nada: lo que se lee
iría a un programa que puede estar en la nube. Bitácora en data/mcp_pc/bitacora.jsonl (sin contenido).
"""
import copy
import difflib
import json
import os
import re
import shlex
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path

from core import paths
from core.atomic_write import write_bytes_atomic
from core.mcp import servidor_archivos as sa
from core.mcp.client import MCPError, program_path
from core.permissions import EJECUTAR, ESCRIBIR, LEER, Request
from core.secrets_filter import redact
from core.x2 import cifrado_registro, cli_capa, comun
from tools.sandbox import kill_tree, minimal_env

PROTOCOLO = "2025-06-18"
MAX_BYTES = sa.MAX_BYTES
MAX_SALIDA = 8_000
MAX_DIFF = 6_000
TIEMPO_S, TIEMPO_MAX_S = 30, 300
APAGADO_LOCAL = "Modo confidencial local: el servidor de la PC no entrega ni cambia nada."
SIN_CARPETAS = "No elegiste carpetas (settings mcp_pc.carpetas): no sirvo ningún archivo."
USO = ("Uso: /pc [estado] | listar <carpeta> [ruta] | leer <carpeta> <ruta> | escribir <carpeta> <ruta> <texto> | "
       "correr <carpeta> <programa> [argumentos]")


class Negado(Exception):
    pass


def _confidencial(ruta: Path) -> bool:
    """Lo que cifraste o descifraste con Asia no se entrega a un cliente MCP (como en la biblioteca)."""
    return ruta.name.lower().endswith(".asiacif") or ruta.is_file() and cifrado_registro.es_confidencial(ruta)


def ajustes(settings) -> dict:
    valor = settings.get("mcp_pc") if hasattr(settings, "get") else None
    return valor if isinstance(valor, dict) else {}


def carpetas(settings) -> dict:
    """{nombre: ruta} de las que elegiste y existen. Nunca la raíz de un disco ni una ruta de red."""
    lista = ajustes(settings).get("carpetas")
    salida = {}
    for dada in lista if isinstance(lista, list) else []:
        if not isinstance(dada, str) or dada.startswith(("\\\\", "//")):
            continue
        ruta = Path(dada).expanduser()
        if not ruta.is_absolute() or not ruta.is_dir():
            continue
        ruta = ruta.resolve()
        if ruta == Path(ruta.anchor):
            continue
        nombre, n = ruta.name, 2
        while nombre in salida:
            nombre, n = f"{ruta.name}-{n}", n + 1
        salida[nombre] = ruta
    return salida


def _correr(argv, carpeta: Path, segundos: float) -> str:
    """El runner real: sin shell, entorno mínimo, sin stdin, y al vencer se mata el árbol."""
    entorno = minimal_env(carpeta)
    proceso = subprocess.Popen(argv, cwd=carpeta, env=entorno, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, start_new_session=os.name != "nt")
    try:
        salida, _ = proceso.communicate(timeout=segundos)
    except subprocess.TimeoutExpired:
        kill_tree(proceso)
        proceso.communicate()
        raise Negado(f"pasó de {segundos:g} s: lo detuve") from None
    return f"(código {proceso.returncode})\n{salida.decode('utf-8', 'replace')}"


class ServidorPC:
    def __init__(self, settings, engine, ask=None, runner=None, bitacora=None):
        self.settings, self.ask = settings, ask
        self.raices = carpetas(settings)
        self.motor = copy.copy(engine)                  # el mismo motor, con TUS carpetas como carpetas de trabajo
        self.motor.folders = list(self.raices.values())
        self.runner = runner or _correr
        self.bitacora = bitacora

    # ------------------------------------------------------------ comunes
    def _anotar(self, herramienta, objetivo, decision):
        ruta = Path(self.bitacora or paths.MCP_PC_LOG_FILE)
        linea = {"hora": datetime.now().isoformat(timespec="seconds"), "herramienta": herramienta,
                 "objetivo": redact(str(objetivo))[0][:200], "decision": decision}
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            with open(ruta, "a", encoding="utf-8") as f:
                f.write(json.dumps(linea, ensure_ascii=False) + "\n")
        except OSError:
            raise Negado("no pude escribir la bitácora: sin bitácora no hago nada") from None

    def _permiso(self, peticion: Request, preguntar=True):
        resultado = self.motor.authorize(peticion, self.ask if preguntar else None)
        if not resultado.permitido:
            raise Negado(resultado.mensaje or "sin permiso")

    def _raiz(self, args) -> tuple:
        nombre = str(args.get("carpeta") or (next(iter(self.raices)) if len(self.raices) == 1 else ""))
        if nombre not in self.raices:
            raise Negado("carpeta no elegida: " + (", ".join(self.raices) or "no hay ninguna"))
        return nombre, self.raices[nombre]

    def _ruta(self, raiz: Path, relativa) -> Path:
        if not isinstance(relativa, str):
            raise Negado("la ruta debe ser texto")
        try:
            ruta = sa.resolve(raiz, relativa)
        except (sa.Denied, OSError, ValueError) as error:
            raise Negado(str(error)) from None
        datos = Path(paths.DATA_DIR).resolve()
        if ruta == datos or datos in ruta.parents:
            raise Negado("data/ de Asia no se sirve")
        if _confidencial(ruta):
            raise Negado("eso está marcado como confidencial (cifrado con Asia)")
        return ruta

    # ------------------------------------------------------------ herramientas
    def carpetas(self, args) -> str:
        return "\n".join(f"{n}  ({r})" for n, r in self.raices.items()) or SIN_CARPETAS

    def listar(self, args) -> str:
        _, raiz = self._raiz(args)
        carpeta = self._ruta(raiz, args.get("ruta") or ".")
        self._permiso(Request("mcp:pc", "leer", str(carpeta), nivel=LEER, origen="mcp-pc"))
        self._anotar("listar", carpeta, "permitido")
        lineas = sa.listar(raiz, {"ruta": args.get("ruta") or "."}).split("\n")
        visibles = [x for x in lineas if x.endswith("/") or not _confidencial(carpeta / x.rsplit("  (", 1)[0])]
        return redact("\n".join(visibles) or "(vacía)")[0]

    def leer(self, args) -> str:
        _, raiz = self._raiz(args)
        ruta = self._ruta(raiz, args.get("ruta") or "")
        self._permiso(Request("mcp:pc", "leer", str(ruta), nivel=LEER, origen="mcp-pc"))
        self._anotar("leer", ruta, "permitido")
        return redact(sa.leer(raiz, {"ruta": args.get("ruta") or ""}))[0]

    def escribir(self, args) -> str:
        _, raiz = self._raiz(args)
        ruta = self._ruta(raiz, args.get("ruta") or "")
        texto = args.get("contenido")
        if not isinstance(texto, str) or len(texto.encode("utf-8", "replace")) > MAX_BYTES or "\x00" in texto:
            raise Negado("el contenido debe ser texto de hasta 1 MB")
        if ruta.is_dir() or ruta == raiz or not ruta.parent.is_dir():
            raise Negado("la ruta debe ser un archivo dentro de una carpeta que ya existe")
        antes = ruta.read_bytes() if ruta.is_file() else None
        if antes is not None and (len(antes) > MAX_BYTES or b"\x00" in antes[:8192]):
            raise Negado("lo que hay es binario o pasa de 1 MB: no lo reemplazo")
        datos = texto.encode("utf-8", "replace")
        viejo = [] if antes is None else antes.decode("utf-8", "replace").splitlines()
        diff = "\n".join(difflib.unified_diff(viejo, texto.splitlines(), "antes", "después", lineterm=""))
        if len(diff) > MAX_DIFF:                        # lo que apruebas se ve entero o no se hace
            raise Negado(f"el cambio no cabe en la pregunta ({len(diff)} caracteres): hazlo en partes")
        try:
            self._permiso(Request("mcp:pc", "escribir", str(ruta), nivel=ESCRIBIR, origen="mcp-pc", existe=antes is not None,
                                  detalle=redact(diff)[0] or "(sin cambios de texto)", sha256=comun.sha256(datos),
                                  pregunta=f"¿Dejo que el cliente MCP escriba {ruta.name}?"))
        except Negado:
            self._anotar("escribir", ruta, "negado")
            raise
        if (ruta.read_bytes() if ruta.is_file() else None) != antes or self._ruta(raiz, args.get("ruta") or "") != ruta:
            raise Negado("cambió mientras preguntaba: no escribí nada")
        if antes is not None:
            respaldos = Path(self.bitacora or paths.MCP_PC_LOG_FILE).parent / "respaldos"
            respaldos.mkdir(parents=True, exist_ok=True)
            (respaldos / f"{uuid.uuid4().hex[:12]}_{ruta.name}").write_bytes(antes)
        self._anotar("escribir", ruta, "permitido")
        write_bytes_atomic(ruta, datos)
        return f"Escrito {ruta.name} ({len(datos)} B)."

    def ejecutar(self, args) -> str:
        _, raiz = self._raiz(args)
        orden = args.get("orden")
        if isinstance(orden, list) and any(isinstance(a, str) and not a.isprintable() for a in orden):
            raise Negado("la orden no puede llevar caracteres de control")
        lista = {"cli_2x": {"binarios": ajustes(self.settings).get("binarios"), "carpeta": str(raiz)}}
        informe = cli_capa.auditar_orden(lista, orden)
        if informe.ok and ("/" in orden[0] or "\\" in orden[0] or ":" in orden[0]):
            informe.ok, informe.motivos = False, ["el programa va por su nombre, sin ruta"]
        visible = redact(subprocess.list2cmdline(orden) if isinstance(orden, list) and all(isinstance(a, str) for a in orden)
                         else str(orden))[0][:500]
        if not informe.ok:
            self._anotar("ejecutar", visible, "vetado")
            raise Negado("; ".join(informe.motivos))
        try:
            programa = program_path(orden[0], avoid=[str(r) for r in self.raices.values()])
        except MCPError as error:
            raise Negado(str(error)) from None
        if os.name == "nt" and not programa.lower().endswith(".exe"):
            raise Negado("solo programas .exe (un .bat o .cmd reinterpreta los argumentos)")
        try:
            # El número al final: un «sí en esta sesión» de una orden no cubre la siguiente.
            self._permiso(Request("mcp:pc", "ejecutar", f"{visible} #{uuid.uuid4().hex[:8]}", nivel=EJECUTAR, origen="mcp-pc",
                                  detalle="\n".join([f"En {raiz}: {visible}", f"Programa: {programa}", *informe.avisos,
                                                     "No es un sandbox: corre con tus permisos."]),
                                  pregunta=f"¿Dejo que el cliente MCP ejecute «{visible[:120]}»?"))
        except Negado:
            self._anotar("ejecutar", visible, "negado")
            raise
        self._anotar("ejecutar", visible, "permitido")
        tiempo = ajustes(self.settings).get("tiempo_s")
        tiempo = min(tiempo, TIEMPO_MAX_S) if isinstance(tiempo, (int, float)) and tiempo > 0 else TIEMPO_S
        return redact(self.runner([programa, *orden[1:]], raiz, tiempo))[0][:MAX_SALIDA]

    # ------------------------------------------------------------ protocolo
    def llamar(self, nombre, args) -> tuple:
        """(texto, fue_error). La única puerta a las herramientas."""
        if not comun.flag_2x.activo(self.settings):
            return comun.FLAG_APAGADO, True
        if comun.modo(self.settings) == "local" or self.motor.mode == "local":
            return APAGADO_LOCAL, True
        if not isinstance(nombre, str) or nombre not in _NOMBRES:
            return "herramienta desconocida", True
        try:
            return getattr(self, nombre)(args if isinstance(args, dict) else {}), False
        except (Negado, sa.Denied) as error:
            return f"No: {error}", True
        except OSError as error:                        # solo el tipo: el mensaje trae rutas
            return f"No: {type(error).__name__}", True
        except Exception as error:                      # un mensaje raro no tumba el servidor
            return f"No: {type(error).__name__}", True

    def handle(self, mensaje: dict):
        metodo, ident = mensaje.get("method"), mensaje.get("id")
        if ident is None:
            return None
        if metodo == "initialize":
            resultado = {"protocolVersion": PROTOCOLO, "capabilities": {"tools": {}},
                         "serverInfo": {"name": "asia-pc", "version": "1.0"}}
        elif metodo == "tools/list":
            resultado = {"tools": HERRAMIENTAS}
        elif metodo == "tools/call":
            params = mensaje.get("params") if isinstance(mensaje.get("params"), dict) else {}
            texto, error = self.llamar(params.get("name"), params.get("arguments") or {})
            resultado = {"content": [{"type": "text", "text": texto}], "isError": error}
        elif metodo == "ping":
            resultado = {}
        else:
            return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": "método desconocido"}}
        return {"jsonrpc": "2.0", "id": ident, "result": resultado}


def _esquema(**campos):
    return {"type": "object", "properties": {k: v for k, v in campos.items()}}


_TEXTO = {"type": "string"}
HERRAMIENTAS = [
    {"name": "carpetas", "description": "Las carpetas elegidas.", "inputSchema": _esquema()},
    {"name": "listar", "description": "Lista una carpeta (no recursivo).", "inputSchema": _esquema(carpeta=_TEXTO, ruta=_TEXTO)},
    {"name": "leer", "description": "Lee un archivo de texto (hasta 1 MB).", "inputSchema": _esquema(carpeta=_TEXTO, ruta=_TEXTO)},
    {"name": "escribir", "description": "Escribe un archivo de texto; el dueño aprueba cada vez.",
     "inputSchema": _esquema(carpeta=_TEXTO, ruta=_TEXTO, contenido=_TEXTO)},
    {"name": "ejecutar", "description": "Corre un programa de la lista blanca; el dueño aprueba cada vez.",
     "inputSchema": _esquema(carpeta=_TEXTO, orden={"type": "array", "items": _TEXTO})},
]
_NOMBRES = frozenset(h["name"] for h in HERRAMIENTAS)


def servir(servidor: ServidorPC, entrada, salida):
    for linea in entrada:
        try:
            mensaje = json.loads(linea)
        except (ValueError, RecursionError):
            continue
        respuesta = servidor.handle(mensaje) if isinstance(mensaje, dict) else None
        if respuesta is not None:
            salida.write(json.dumps(respuesta, ensure_ascii=True) + "\n")
            salida.flush()


ESCRIBIR_PC = re.compile(r'\s*escribir\s+("[^"]*"|\S+)\s+("[^"]*"|\S+)\s+(\S.*)', re.I | re.S)


def comando_pc(brain, resto, engine, ask) -> str:
    """/pc: usar desde Asia las mismas herramientas que vería un cliente MCP (con tu «sí» donde toca)."""
    escrito = ESCRIBIR_PC.match(resto)              # sin shlex: el texto va tal cual (apóstrofos, comillas)
    if escrito:
        resto = f"escribir {escrito[1]} {escrito[2]}"
    try:
        partes = [p[1:-1] if len(p) > 1 and p[0] == p[-1] == '"' else p for p in shlex.split(resto, posix=False)]
    except ValueError:
        return USO
    servidor = ServidorPC(brain.settings, engine, ask, runner=getattr(brain, "runner_pc", None),
                          bitacora=getattr(brain, "bitacora_pc", None))
    accion = partes[0].lower() if partes else "estado"
    if accion == "estado":
        binarios = ajustes(brain.settings).get("binarios") or []
        return "\n".join(["Carpetas (lectura libre; escribir y ejecutar preguntan):", servidor.carpetas({}),
                          "Programas permitidos: " + (", ".join(map(str, binarios)) or "ninguno")])
    if accion == "listar" and len(partes) in (2, 3):
        return servidor.llamar("listar", {"carpeta": partes[1], "ruta": partes[2] if len(partes) == 3 else "."})[0]
    if accion == "leer" and len(partes) == 3:
        return servidor.llamar("leer", {"carpeta": partes[1], "ruta": partes[2]})[0]
    if accion == "escribir" and escrito:
        return servidor.llamar("escribir", {"carpeta": partes[1], "ruta": partes[2], "contenido": escrito[3] + "\n"})[0]
    if accion == "correr" and len(partes) >= 3:
        return servidor.llamar("ejecutar", {"carpeta": partes[1], "orden": partes[2:]})[0]
    return USO


def main():
    """Para un cliente MCP externo. Sin nadie que conteste: lo que pregunta se niega."""
    from config.settings_manager import SettingsManager
    from core.permissions import puente

    settings = SettingsManager()
    if not comun.flag_2x.activo(settings):
        sys.exit(comun.FLAG_APAGADO)
    motor = puente.motor(settings)
    motor.attended = False
    entrada = open(sys.stdin.fileno(), encoding="utf-8", errors="replace", closefd=False)
    servir(ServidorPC(settings, motor), entrada, sys.stdout)


if __name__ == "__main__":
    main()
