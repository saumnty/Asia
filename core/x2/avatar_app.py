"""La ventana de la boxer (AsiaAvatar.exe): pywebview, sin navegador. Se empaqueta con scripts/escritorio/empaquetar.ps1.

- Con Asia encendida (/servidor encender): muestra su app (127.0.0.1:8765) en forma bóxer; sigue a la voz y a los estados.
  La primera vez pide el código de /servidor codigo y lo recuerda.
- Sin Asia: la perra sola, con botones para probar las animaciones; cambia sola cuando Asia aparece.

A propósito solo usa la biblioteca estándar y pywebview: el .exe no lleva el resto de Asia, ni tus datos.
"""
import http.client
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ASIA = "http://127.0.0.1:8765"
CADA = 3        # segundos entre una mirada y otra a Asia
FALTAS = 3      # miradas seguidas sin contestar para dejar su app (un equipo cargado por el modelo tarda)
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".glb": "model/gltf-binary"}
SEGURIDAD = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; "
             "connect-src 'self' blob: data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


def carpeta_web() -> Path:
    """Dentro del .exe, lo empaquetado; en el repo, la carpeta de la app."""
    dentro = getattr(sys, "_MEIPASS", None)
    return Path(dentro) / "web" if dentro else Path(__file__).with_name("escritorio_web")


def archivo(ruta: str, web: Path) -> tuple | None:
    """(bytes, tipo) de la ruta pedida, o None. Solo de dentro de la carpeta web y solo los tipos de la app."""
    ruta = ruta.partition("?")[0]
    relativa = "avatar.html" if ruta == "/" else ruta[len("/static/"):] if ruta.startswith("/static/") else ""

    if not relativa or "\\" in relativa or ":" in relativa or relativa.startswith("/") or ".." in relativa.split("/"):
        return None

    destino = (web / relativa).resolve()
    tipo = TIPOS.get(destino.suffix.lower())

    if tipo is None or not destino.is_relative_to(web.resolve()) or not destino.is_file():
        return None

    return destino.read_bytes(), tipo


def servir(web: Path) -> ThreadingHTTPServer:
    """Un servidor de solo lectura en un puerto libre de este equipo, para la página sin Asia."""
    class Archivos(BaseHTTPRequestHandler):
        def do_GET(self):
            puerto = self.server.server_address[1]
            # Otra página web no puede leer por aquí con un nombre suyo apuntando a este equipo.
            hallado = archivo(self.path, web) if self.headers.get("Host") == f"127.0.0.1:{puerto}" else None
            cuerpo, tipo = hallado or (b"", "text/plain")
            self.send_response(200 if hallado else 404)

            for nombre, valor in (("Content-Type", tipo), ("Content-Length", str(len(cuerpo))),
                                  ("Content-Security-Policy", SEGURIDAD), ("X-Content-Type-Options", "nosniff")):
                self.send_header(nombre, valor)

            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, *_):
            pass

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Archivos)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor


def asia_encendida(abrir=None) -> bool | None:
    """True si en el puerto de Asia contesta su app (sin proxy: es este equipo). None: algo contesta con un error
    (Asia bloquea un minuto tras varios códigos malos): ni aparece ni desaparece."""
    abrir = abrir or urllib.request.build_opener(urllib.request.ProxyHandler({})).open

    try:
        with abrir(f"{ASIA}/static/boxer.js", timeout=4) as respuesta:
            return b"class Boxer" in respuesta.read(200_000)
    except urllib.error.HTTPError:
        return None
    except (OSError, ValueError, http.client.HTTPException):
        return False


def vigilar(ventana, cerrada, local: str, encendida=asia_encendida, cada=CADA):
    """Pasa a la app de Asia cuando aparece y vuelve a la perra sola cuando se apaga (FALTAS miradas sin ella)."""
    en_asia, faltas = False, 0

    while not cerrada.wait(cada):
        estado = encendida()

        if estado:
            faltas = 0

            if not en_asia:
                en_asia = True
                ventana.load_url(f"{ASIA}/#forma=boxer")
        elif en_asia and estado is not None:
            faltas += 1

            if faltas >= FALTAS:
                en_asia = False
                ventana.load_url(local)


def main() -> int:
    import webview

    servidor = servir(carpeta_web())
    local = f"http://127.0.0.1:{servidor.server_address[1]}/"
    ventana = webview.create_window("Asia", local, width=1100, height=760, background_color="#17130f")
    cerrada = threading.Event()
    ventana.events.closed += cerrada.set
    datos = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AsiaAvatar"
    # private_mode=False: recuerda el emparejado con Asia entre una vez y otra.
    webview.start(vigilar, (ventana, cerrada, local), private_mode=False, storage_path=str(datos))
    servidor.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
