"""Un servidor MCP por stdio que se anuncia como mcp-server-git, con respuestas grabadas. No toca git ni disco:
las pruebas y test/manual/check_mcp.py lo usan para ensayar sin instalar nada."""
import json
import sys

TOOLS = ["git_status", "git_diff_unstaged", "git_diff_staged", "git_diff", "git_log", "git_show", "git_branch",
         "git_add", "git_commit", "git_checkout", "git_create_branch", "git_reset"]
# Un token con forma de clave, partido para que no parezca una clave real en el código.
CLAVE_FALSA = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
RESPUESTAS = {
    "git_status": "On branch main\nnothing to commit, working tree clean",
    "git_log": "Commit: abc123\nMessage: primer commit",
    "git_show": f"+GITHUB_TOKEN={CLAVE_FALSA}",
}


def send(message):
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def main():
    for line in sys.stdin:
        message = json.loads(line)
        method, mid = message.get("method"), message.get("id")
        if method == "initialize":
            send({"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": "2025-06-18",
                                                           "capabilities": {"tools": {}},
                                                           "serverInfo": {"name": "git-falso", "version": "0"}}})
        elif method == "tools/list":
            send({"jsonrpc": "2.0", "id": mid, "result": {"tools": [
                {"name": name, "description": f"{name} (grabado)", "inputSchema": {"type": "object"}}
                for name in TOOLS]}})
        elif method == "tools/call":
            name = message["params"]["name"]
            send({"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": RESPUESTAS.get(name, f"{name}: hecho")}], "isError": False}})
        elif method != "notifications/initialized" and mid is not None:
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "?"}})


if __name__ == "__main__":
    main()
