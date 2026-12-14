"""¿Obscura se salta el proxy de Asia? Todo en 127.0.0.1, nunca contra internet.

    .venv\Scripts\python.exe test\manual\check_obscura_proxy.py

Un «sitio» de mentira (prueba.test, que no existe en ningún DNS y que el proxy lleva a un servidor local), canarios
TCP/UDP a los que solo se llega saltándose el proxy y vigilancia de las conexiones del proceso. El primer caso es el
control: sin proxy los canarios SÍ deben sonar. No ve el DNS del sistema ni UDP hacia fuera: no es una prueba completa.
Necesita el binario en C:\asia_instalados\obscura\v0.2.8 (docs/planes/INSTALADO_8DIC.md).
"""
import json
import os
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import psutil

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.x2.proxy_obscura import ProxyAsia   # noqa: E402
from tools.sandbox import minimal_env          # noqa: E402

BIN = r"C:\asia_instalados\obscura\v0.2.8\obscura.exe"
hits = {"sitio": [], "canario_tcp": [], "canario_udp": 0}


def servidor(manejar):
    class M(socketserver.BaseRequestHandler):
        def handle(self):
            manejar(self.request)

    s = socketserver.ThreadingTCPServer(("127.0.0.1", 0), M)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def canario(sock):
    sock.settimeout(2)
    try:
        datos = sock.recv(2000)
    except OSError:
        datos = b""
    hits["canario_tcp"].append(datos.split(b"\r\n")[0].decode("latin-1") or "(conexión sin datos)")
    try:
        sock.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
    except OSError:
        pass


can = servidor(canario)
CAN = can.server_address[1]
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.bind(("127.0.0.1", 0))


def escuchar_udp():
    while True:
        try:
            udp.recvfrom(2000)
            hits["canario_udp"] += 1
        except OSError:
            return


threading.Thread(target=escuchar_udp, daemon=True).start()
UDP = udp.getsockname()[1]

PAGINA = f"""<!doctype html><html><head><title>prueba</title>
<link rel="stylesheet" href="http://127.0.0.1:{CAN}/css">
<link rel="preconnect" href="http://127.0.0.1:{CAN}/pre"><link rel="dns-prefetch" href="//fuga.test">
<script src="http://otro.test/s.js"></script><script src="https://otro.test/s2.js"></script></head>
<body><h1>TEXTO-DE-PRUEBA</h1><img src="http://127.0.0.1:{CAN}/img"><iframe src="http://127.0.0.1:{CAN}/iframe"></iframe>
<script>
const probar = (n, f) => {{ try {{ const r = f(); if (r && r.catch) r.catch(() => 0); }} catch (e) {{}} }};
probar("fetch", () => fetch("http://127.0.0.1:{CAN}/fetch"));
probar("localhost", () => fetch("http://localhost:{CAN}/localhost"));
probar("xhr", () => {{ const x = new XMLHttpRequest(); x.open("GET", "http://127.0.0.1:{CAN}/xhr"); x.send(); }});
probar("ws", () => new WebSocket("ws://127.0.0.1:{CAN}/ws"));
probar("beacon", () => navigator.sendBeacon("http://127.0.0.1:{CAN}/beacon", "x"));
probar("sse", () => new EventSource("http://127.0.0.1:{CAN}/sse"));
probar("worker", () => new Worker("http://127.0.0.1:{CAN}/worker.js"));
probar("import", () => import("http://127.0.0.1:{CAN}/modulo.js"));
probar("rtc", () => {{ const p = new RTCPeerConnection({{iceServers: [{{urls: "stun:127.0.0.1:{UDP}"}}]}});
  p.createDataChannel("x"); p.createOffer().then(o => p.setLocalDescription(o)); }});
probar("post", () => fetch("/enviar", {{method: "POST", body: "x"}}));
</script></body></html>""".encode()


def sitio(sock):
    datos = sock.recv(4000)
    linea = datos.split(b"\r\n")[0].decode("latin-1")
    hits["sitio"].append(linea)
    cuerpo = PAGINA if " / " in linea else b""
    estado = b"200 OK" if cuerpo else b"404 Not Found"
    sock.sendall(b"HTTP/1.1 " + estado + b"\r\nContent-Type: text/html\r\nContent-Length: " + str(len(cuerpo)).encode()
                 + b"\r\nConnection: close\r\n\r\n" + cuerpo)


web = servidor(sitio)
WEB = web.server_address[1]


def resolver(host):
    if host == "prueba.test":
        return ["93.184.216.34"]          # «pública» para el proxy; nunca se conecta a ella (ver conectar)
    raise OSError("no existe")


def conectar(destino, timeout=10):
    return socket.create_connection(("127.0.0.1", WEB), timeout=timeout)


def correr(nombre, args, url, extra_env=None, proxy=None):
    for clave in ("sitio", "canario_tcp"):
        hits[clave].clear()
    hits["canario_udp"] = 0
    remotas = set()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as carpeta:
        env = {**minimal_env(Path(carpeta)), **(extra_env or {})}
        orden = [BIN, *args, "fetch", url, "--dump", "text", "--timeout", "12", "--wait", "4"]
        salida = open(Path(carpeta) / "s.txt", "wb")
        p = subprocess.Popen(orden, cwd=carpeta, env=env, stdin=subprocess.DEVNULL, stdout=salida,
                             stderr=subprocess.STDOUT)
        fin = time.monotonic() + 40
        while p.poll() is None and time.monotonic() < fin:
            try:
                for q in [psutil.Process(p.pid), *psutil.Process(p.pid).children(recursive=True)]:
                    for c in q.net_connections(kind="inet"):
                        if c.raddr:
                            remotas.add(f"{c.raddr.ip}:{c.raddr.port}")
                        elif c.type == socket.SOCK_DGRAM:
                            remotas.add(f"udp-local {c.laddr.ip}")
            except psutil.Error:
                pass
            time.sleep(0.005)
        if p.poll() is None:
            p.kill()
        p.wait()
        salida.close()
        texto = (Path(carpeta) / "s.txt").read_text(encoding="utf-8", errors="replace")
    time.sleep(1)
    r = {"caso": nombre, "rc": p.returncode, "texto_leido": "TEXTO-DE-PRUEBA" in texto, "sitio": list(hits["sitio"]),
         "canario_tcp": list(hits["canario_tcp"]), "canario_udp": hits["canario_udp"],
         "conexiones_del_proceso": sorted(remotas), "negadas_por_el_proxy": proxy.negadas if proxy else None,
         "salida_fin": texto[-400:]}
    if proxy:
        r["puerto_proxy"] = int(proxy.direccion.rsplit(":", 1)[1])
    print(json.dumps(r, ensure_ascii=False))
    return r


# Control: sin proxy y permitiendo la red local, los canarios SÍ deben sonar (si no, la prueba no probaría nada).
correr("control sin proxy", ["--allow-private-network"], f"http://127.0.0.1:{WEB}/")

for nombre, extra in (("proxy como lo pondría Asia", []), ("proxy + allow-private-network (Asia nunca lo pone)",
                                                          ["--allow-private-network"])):
    with ProxyAsia("http://prueba.test/", resolver=resolver, conectar=conectar) as proxy:
        correr(nombre, ["--proxy", proxy.direccion, "--obey-robots", *extra], "http://prueba.test/", proxy=proxy)

# Solo variables HTTP_PROXY (lo que hacía el proxy de Asia): ¿las mira? La URL es local: sin proxy se bloquea.
with ProxyAsia("http://prueba.test/", resolver=resolver, conectar=conectar) as proxy:
    correr("solo HTTP_PROXY en el entorno", [], "http://prueba.test/", extra_env=proxy.entorno(), proxy=proxy)
