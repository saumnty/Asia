"""Cliente MCP por stdio (fase N, sin dependencias): JSON-RPC 2.0, un mensaje JSON por línea.

Solo lo necesario para usar herramientas: initialize → notifications/initialized →
tools/list (con paginación) → tools/call. Lo que el servidor pida al cliente (sampling,
roots, elicitation) se rechaza: un servidor no puede usar el modelo de Asia ni pedir datos.
Sus notificaciones (logging, progress, listas cambiadas) se ignoran.

El proceso arranca con un entorno mínimo (sin claves: tools.sandbox.minimal_env) y en
una carpeta de trabajo propia. La conexión no decide permisos: eso lo hace core.mcp.tools
con el motor de permisos antes de cada llamada.
"""
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

from core import programas

PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "asia", "version": "2.0"}
TIMEOUT_S = 30
MAX_LINE = 4_000_000
MAX_PAGES = 20


class MCPError(Exception):
    pass


def program_path(name: str, avoid=None, first=()) -> str:
    """La ruta completa del programa de un servidor. "python" es el de Asia; una ruta absoluta va tal cual;
    un nombre se busca en `first` (el path_extra del servidor) y en el PATH, nunca dentro de `avoid`. Una ruta
    relativa no vale: dependería de la carpeta desde la que llamaste a Asia."""
    if name in ("python", "python3"):
        return sys.executable
    if os.path.isabs(name):
        return name
    found = programas.buscar(name, evitar=avoid, antes=first)
    if not found:
        raise MCPError(f"no encuentro «{name}» en el PATH (pon un nombre o su ruta completa)")
    return found


class StdioClient:
    def __init__(self, command, cwd=None, env=None, timeout=TIMEOUT_S):
        if not command or not isinstance(command, (list, tuple)):
            raise MCPError("el comando del servidor debe ser una lista (sin shell)")
        self.command, self.cwd, self.env, self.timeout = list(command), cwd, env, timeout
        self.process = None
        self.messages: queue.Queue = queue.Queue()
        self.next_id = 0
        self.server_info, self.capabilities = {}, {}

    # ------------------------------------------------------------ proceso

    def start(self):
        # Nunca un nombre suelto: Windows lo buscaría en la carpeta actual antes que en el PATH.
        command = [program_path(self.command[0]), *self.command[1:]]
        if programas.argumentos_para_cmd(command):
            raise MCPError("el servidor es un .cmd o .bat y sus argumentos llevan caracteres que cmd.exe "
                           "interpretaría: usa su .exe o quítalos")
        if self.cwd:
            Path(self.cwd).mkdir(parents=True, exist_ok=True)
        env = programas.sin_carpeta_actual(os.environ if self.env is None else self.env)
        try:
            self.process = subprocess.Popen(
                command, cwd=self.cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", bufsize=1,
            )
        except OSError as error:
            raise MCPError(f"no se pudo arrancar el servidor: {error}") from error

        threading.Thread(target=self._read, daemon=True).start()
        result = self.request("initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                             "clientInfo": CLIENT_INFO})
        self.server_info = result.get("serverInfo", {})
        self.capabilities = result.get("capabilities", {})
        self.notify("notifications/initialized")
        return self

    def _read(self):
        for line in self.process.stdout:
            if len(line) > MAX_LINE:
                continue
            try:
                self.messages.put(json.loads(line))
            except json.JSONDecodeError:
                continue   # basura en stdout: no es un mensaje
        self.messages.put(None)

    def close(self):
        if self.process and self.process.poll() is None:
            try:
                self.process.stdin.close()
                self.process.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                self.process.kill()
                self.process.wait(timeout=3)

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.close()

    # ------------------------------------------------------------ mensajes

    def _send(self, message: dict):
        if not self.process or self.process.poll() is not None:
            raise MCPError("el servidor no está corriendo")
        try:
            self.process.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
            self.process.stdin.flush()
        except OSError as error:
            raise MCPError(f"no se pudo escribir al servidor: {error}") from error

    def notify(self, method, params=None):
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self._send(message)

    def request(self, method, params=None) -> dict:
        self.next_id += 1
        request_id = self.next_id
        message = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            message["params"] = params
        self._send(message)

        while True:
            try:
                incoming = self.messages.get(timeout=self.timeout)
            except queue.Empty:
                raise MCPError(f"{method}: el servidor no respondió en {self.timeout} s")

            if incoming is None:
                raise MCPError(f"{method}: el servidor se cerró")
            if not isinstance(incoming, dict):
                continue

            if "method" in incoming:   # el servidor pide algo o avisa
                if "id" in incoming:
                    self._send({"jsonrpc": "2.0", "id": incoming["id"],
                                "error": {"code": -32601, "message": "Asia no atiende peticiones del servidor"}})
                continue

            if incoming.get("id") != request_id:
                continue
            if "error" in incoming:
                error = incoming["error"] or {}
                raise MCPError(f"{method}: {str(error.get('message', 'error'))[:300]}")
            return incoming.get("result") or {}

    # ------------------------------------------------------------ herramientas

    def list_tools(self) -> list[dict]:
        tools, cursor = [], None
        for _ in range(MAX_PAGES):
            result = self.request("tools/list", {"cursor": cursor} if cursor else {})
            tools += [t for t in result.get("tools", []) if isinstance(t, dict) and isinstance(t.get("name"), str)]
            cursor = result.get("nextCursor")
            if not cursor:
                break
        return tools

    def call_tool(self, name, arguments=None) -> dict:
        return self.request("tools/call", {"name": name, "arguments": arguments or {}})
