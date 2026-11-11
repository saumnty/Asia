"""Servidor MCP de solo lectura de archivos, limitado a una carpeta (decisión 7 del maratón).

    python -I servidor_archivos.py <carpeta>

Herramientas: `listar` (una carpeta, no recursivo) y `leer` (un archivo de texto). No escribe nada.
Rutas relativas a la carpeta raíz; se niega lo que sale de ella (también por enlaces o uniones),
`.git`, `.env`, archivos de claves, binarios y archivos de más de 1 MB (las mismas exclusiones que
la biblioteca). Sin dependencias: JSON-RPC 2.0 por stdio, un mensaje por línea. El cliente de Asia
igual pasa cada ruta por el motor de permisos antes de llamar.
"""
import fnmatch
import json
import os
import re
import sys
from pathlib import Path

PROTOCOL_VERSION = "2025-06-18"
MAX_BYTES = 1_000_000
MAX_ENTRIES = 500
SECRET_PATTERNS = (".env", ".env.*", "*.key", "*.pem", "*.ppk", "*.pfx", "*.p12", "*.kdbx", "id_rsa*", "id_dsa*",
                   "id_ecdsa*", "id_ed25519*", "credentials*", ".netrc", ".pgpass", ".git-credentials", "*.sqlite3",
                   "settings.json", "apps.json", "apps_learned.json", "permisos.json", "*.jsonl")
# Carpetas que nunca se sirven; memory/ y logs/ son de Asia (memoria real y bitácoras), por si la raíz las incluye.
HIDDEN_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", ".hg", ".svn", "memory", "logs"}
WINDOWS_DEVICES = re.compile(r"^(con|prn|aux|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³])(\..*)?$", re.IGNORECASE)

TOOLS = [
    {"name": "listar", "description": "Lista una carpeta dentro de la raíz (no recursivo).",
     "inputSchema": {"type": "object", "properties": {"ruta": {"type": "string"}}}},
    {"name": "leer", "description": "Lee un archivo de texto dentro de la raíz (hasta 1 MB).",
     "inputSchema": {"type": "object", "properties": {"ruta": {"type": "string"}}, "required": ["ruta"]}},
]


class Denied(Exception):
    pass


def secret(name: str) -> bool:
    lower = name.lower().rstrip(". ")
    return any(fnmatch.fnmatch(lower, p) for p in SECRET_PATTERNS)


def resolve(root: Path, relative: str) -> Path:
    text = (relative or ".").strip()
    if text.startswith(("\\\\", "//")) or ":" in text or text.startswith(("/", "\\")):
        raise Denied("solo rutas relativas a la carpeta")
    if any(WINDOWS_DEVICES.match(part.rstrip(". ")) for part in re.split(r"[\\/]", text) if part):
        raise Denied("nombre de dispositivo reservado")
    path = (root / text).resolve()
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        raise Denied("fuera de la carpeta") from None
    if any(p.lower() in HIDDEN_DIRS for p in parts):
        raise Denied("carpeta excluida")
    if any(secret(p) for p in parts):
        raise Denied("archivo de claves o protegido")
    return path


def listar(root: Path, arguments: dict) -> str:
    folder = resolve(root, arguments.get("ruta", "."))
    if not folder.is_dir():
        raise Denied("no es una carpeta")
    lines = []
    for entry in sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:MAX_ENTRIES]:
        if entry.name.lower() in HIDDEN_DIRS or secret(entry.name):
            continue
        lines.append(entry.name + ("/" if entry.is_dir() else f"  ({entry.stat().st_size} B)"))
    return "\n".join(lines) or "(vacía)"


def leer(root: Path, arguments: dict) -> str:
    path = resolve(root, arguments.get("ruta", ""))
    if not path.is_file():
        raise Denied("no es un archivo")
    if path.stat().st_size > MAX_BYTES:
        raise Denied("pasa de 1 MB")
    data = path.read_bytes()
    if b"\x00" in data[:8192]:
        raise Denied("binario")
    return data.decode("utf-8", errors="replace")


HANDLERS = {"listar": listar, "leer": leer}


def handle(root: Path, message: dict):
    method, request_id = message.get("method"), message.get("id")
    if request_id is None:
        return None   # notificación
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}},
                  "serverInfo": {"name": "asia-archivos", "version": "1.0"}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = message.get("params") or {}
        name, arguments = params.get("name"), params.get("arguments") or {}
        if name not in HANDLERS:
            return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32602, "message": "herramienta desconocida"}}
        try:
            result = {"content": [{"type": "text", "text": HANDLERS[name](root, arguments)}]}
        except (Denied, OSError) as error:
            result = {"content": [{"type": "text", "text": f"No: {error}"}], "isError": True}
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "método desconocido"}}
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def main():
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        sys.exit("uso: servidor_archivos.py <carpeta>")
    root = Path(sys.argv[1]).resolve()
    stdin = open(sys.stdin.fileno(), encoding="utf-8", errors="replace", closefd=False)
    for line in stdin:
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        reply = handle(root, message) if isinstance(message, dict) else None
        if reply is not None:
            # ASCII: con -I no se lee PYTHONIOENCODING y la tubería de Windows no es UTF-8.
            sys.stdout.write(json.dumps(reply, ensure_ascii=True) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    os.environ.pop("PYTHONPATH", None)
    main()
