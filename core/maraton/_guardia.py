"""Guardia de las pruebas de M: corre dentro del proceso hijo, antes que el código del constructor.

Se ejecuta como script con el intérprete base (`python -I -S _guardia.py <config.json>`), así que
no importa nada de Asia. Instala un audit hook (PEP 578, no se puede quitar desde Python) que niega:

- red: conectar, enviar o resolver nombres fuera de la propia máquina; en loopback solo se permite
  hablar con un socket que este mismo proceso abrió (socketpair de asyncio);
- procesos: subprocess, os.system, exec/spawn, startfile, matar procesos;
- escapes de Python: ctypes, winreg, enlaces (os.link, os.symlink, uniones);
- escritura fuera del sandbox y de su temporal (y dentro de .git), y leer archivos de claves o rutas
  de dispositivo/UNC.

El proceso además corre en un job object de Windows (lo pone el padre): un solo proceso, memoria
limitada y se mata entero al cerrar. Un audit hook no es un aislamiento del sistema: por eso la
autoprueba (aislamiento.selftest) comprueba cada bloqueo y, si alguno falla, M pregunta.
"""
import json
import os
import socket
import sys
import threading
import weakref

BLOCKED_EXACT = {
    "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.startfile", "os.fork",
    "os.forkpty", "os.kill", "os.killpg", "_winapi.CreateProcess", "_winapi.OpenProcess",
    "_winapi.TerminateProcess", "_winapi.CreateNamedPipe", "_winapi.CreateJunction", "os.link",
    "os.symlink", "signal.pthread_kill", "sqlite3.enable_load_extension", "sqlite3.load_extension",
    "sys.setprofile_all_threads", "webbrowser.open",
    "code.__new__",   # bytecode armado a mano lee y escribe memoria fuera de los objetos
}
BLOCKED_PREFIXES = ("ctypes.", "winreg.", "_winreg.")
# Módulos que permiten leer o escribir memoria del intérprete (y así apagar el hook): no se importan.
BLOCKED_IMPORTS = {"_ctypes", "ctypes", "_testcapi", "_testinternalcapi", "_testbuffer", "_testmultiphase",
                   "_testsinglephase", "_testimportmultiple", "_ctypes_test", "_xxsubinterpreters",
                   "_xxinterpchannels", "_xxtestfuzz", "_testclinic"}
NETWORK_EVENTS = {"socket.connect", "socket.sendto", "socket.sendmsg"}
LOOKUP_EVENTS = {"socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyname_ex",
                 "socket.gethostbyaddr", "socket.getnameinfo"}
LOOPBACK_NAMES = {"127.0.0.1", "::1", "localhost", "", None}
SECRET_NAMES = {".env", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "credentials", "credentials.json",
                ".credentials.json",
                ".netrc", ".pgpass", ".git-credentials", "settings.json"}
SECRET_SUFFIXES = (".key", ".pem", ".pfx", ".p12", ".kdbx")
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
DEVNULL = os.path.normcase(os.devnull)


class Bloqueado(PermissionError):
    pass


class ImportBloqueado(ImportError):
    """ImportError para que el código que tiene respaldo sin el módulo (colorama, pytest) siga."""


def norm(path) -> str:
    if isinstance(path, int):
        return ""
    path = os.fsdecode(path)
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


def install(config: dict):
    roots = [norm(p) for p in config["escribir"]]
    git_dirs = [norm(p) for p in config.get("git", [])]
    deny_read = [norm(p) for p in config.get("no_leer", [])]
    bound = weakref.WeakSet()
    local = threading.local()   # por hilo: un hilo dentro del hook no debe abrirle la puerta a otro

    def under(path: str, bases) -> bool:
        return any(path == b or path.startswith(b.rstrip("\\/") + os.sep) for b in bases)

    def deny(why: str):
        raise Bloqueado(f"[guardia de M] {why}")

    def raw(path) -> str:
        return "" if isinstance(path, int) else os.fsdecode(path)

    def is_null(path) -> bool:
        text = raw(path).lower().replace("/", "\\")
        return text in ("nul", "\\\\.\\nul", "\\\\?\\nul", DEVNULL) or os.path.basename(text) == "nul"

    def check_device(path):
        text = raw(path)
        if is_null(path):
            return
        if text.replace("/", "\\").startswith("\\\\"):
            deny(f"ruta de dispositivo o de red: {text}")

    def check_write(path, what="escribir"):
        if isinstance(path, int):
            return
        if is_null(path):
            return
        check_device(path)
        full = norm(path)
        if not under(full, roots) or under(full, git_dirs):
            deny(f"{what} fuera del sandbox: {raw(path)}")
        try:
            if os.lstat(full).st_nlink > 1 and not os.path.isdir(full):
                deny(f"{what} un archivo con enlaces duros: {raw(path)}")
        except OSError:
            pass

    def check_read(path):
        if isinstance(path, int) or is_null(path):
            return
        check_device(path)
        full = norm(path)
        name = os.path.basename(full)
        secret = name in SECRET_NAMES or name.endswith(SECRET_SUFFIXES) or name.startswith(".env.")
        if under(full, deny_read) or (secret and not under(full, roots)):
            deny(f"leer un archivo protegido: {raw(path)}")

    def loopback_peer_ok(address) -> bool:
        host, port = address[0], address[1]
        if host not in LOOPBACK_NAMES:
            return False
        for sock in list(bound):
            try:
                if sock.getsockname()[1] == port:
                    return True
            except OSError:
                continue
        return False

    def hook(event, args):
        if event == "import" and str(args[0]).split(".")[0] in BLOCKED_IMPORTS:
            raise ImportBloqueado(f"[guardia de M] no se permite importar {args[0]}")
        if event in BLOCKED_EXACT or event.startswith(BLOCKED_PREFIXES):
            deny(f"no se permite: {event}")
        if getattr(local, "busy", False):
            return
        local.busy = True
        try:
            if event == "open":
                path, mode, flags = (list(args) + [None, None])[:3]
                writing = bool((flags or 0) & WRITE_FLAGS) or any(c in str(mode or "") for c in "wax+")
                check_write(path) if writing else check_read(path)
            elif event in ("os.remove", "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.truncate",
                           "os.utime", "os.chflags", "os.lchflags", "os.lchmod", "os.setxattr",
                           "os.removexattr", "shutil.rmtree", "shutil.chown"):
                check_write(args[0], "modificar")
            elif event == "os.rename":
                check_write(args[0], "mover")
                check_write(args[1], "mover")
            elif event == "shutil.copyfile" or event == "shutil.copytree" or event == "shutil.move":
                check_write(args[1], "copiar")
            elif event == "sqlite3.connect":
                database = args[0]
                if str(database) != ":memory:":
                    check_write(database, "abrir una base")
            elif event == "socket.bind":
                sock, address = args[0], args[1]
                if not isinstance(address, tuple) or address[0] not in LOOPBACK_NAMES:
                    deny(f"red: abrir un puerto fuera de loopback ({address!r})")
                bound.add(sock)
            elif event in NETWORK_EVENTS:
                address = args[1]
                if not isinstance(address, tuple) or not loopback_peer_ok(address):
                    deny(f"red: {event} a {address!r}")
            elif event in LOOKUP_EVENTS:
                host = args[0]
                if isinstance(host, bytes):
                    host = host.decode(errors="replace")
                if host not in LOOPBACK_NAMES:
                    deny(f"red: resolver {host!r}")
        finally:
            local.busy = False

    sys.addaudithook(hook)


NATIVE_FUNCTIONS = {
    "_winapi": ("CreateFile", "CreateNamedPipe", "ConnectNamedPipe", "CreatePipe", "DuplicateHandle", "OpenProcess",
                "CreateProcess", "CreateJunction", "TerminateProcess", "WriteFile", "ReadFile", "OpenFileMapping",
                "CreateFileMapping", "MapViewOfFile"),
    "msvcrt": ("open_osfhandle", "get_osfhandle"),
    "_overlapped": ("ConnectPipe", "WSAConnect"),   # el bucle de asyncio necesita el resto
}


def sanitize():
    def blocked(name):
        def deny(*args, **kwargs):
            raise Bloqueado(f"[guardia de M] no se permite: {name}")
        return deny

    for module_name, names in NATIVE_FUNCTIONS.items():
        module = sys.modules.get(module_name)
        if module is None:
            continue
        for name in names:
            if hasattr(module, name):
                setattr(module, name, blocked(f"{module_name}.{name}"))


def main():
    with open(sys.argv[1], encoding="utf-8") as handle:
        config = json.load(handle)
    for folder in config.get("site", []):
        import site
        site.addsitedir(folder)
    os.chdir(config["cwd"])
    sys.path.insert(0, config["cwd"])
    socket.setdefaulttimeout(5)
    # ctypes no se precarga: una función de ctypes ya cargada se llama sin evento de auditoría (y
    # ctypes.memmove escribe en la memoria del intérprete). colorama, que pytest importa en Windows,
    # tiene su propio respaldo si ctypes no se importa.
    # asyncio arma sus corrutinas con code.replace (types.coroutine) al importarse: se carga antes. No da
    # acceso a memoria; el resto del bytecode hecho a mano sigue negado.
    import asyncio  # noqa: F401
    # Defensa extra (no garantía): asyncio deja cargados _winapi, _overlapped y msvcrt, cuyas funciones de
    # handles no emiten eventos de auditoría. Se reemplazan por una que niega. Un módulo C nuevo
    # (_imp.create_builtin) las trae de vuelta: por eso la autoprueba no pasa y M pregunta.
    sanitize()
    preloaded = sorted(BLOCKED_IMPORTS & set(sys.modules))
    if preloaded:
        sys.exit(f"[guardia de M] ya estaba cargado antes de la guardia: {', '.join(preloaded)}")
    install(config)
    if config.get("probe"):
        code = compile(config["probe"], "<probe>", "exec")
        exec(code, {"__name__": "__main__"})
        sys.exit(0)
    import pytest
    sys.exit(pytest.main(config["args"]))


if __name__ == "__main__":
    main()
