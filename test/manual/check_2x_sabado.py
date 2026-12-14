"""/imagen, texto en vivo (Z5) y /dispositivos (capa 1) de punta a punta con datos SIMULADOS (maratón del 12-dic).

    .venv\\Scripts\\python.exe test\\manual\\check_2x_sabado.py

Sin red, sin sockets, sin micrófono, sin Whisper, sin modelos: todo va a una carpeta temporal y no toca data/, logs/,
config/ ni memory/. Sale 1 si algo falla.
"""
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np                                                      # noqa: E402
from PIL import Image, ImageDraw                                        # noqa: E402

from core.permissions import PermissionEngine                           # noqa: E402
from core.voice import vivo                                             # noqa: E402
from core.voice.audio import FRAME, SAMPLE_RATE                         # noqa: E402
from core.x2 import dispositivos as dv, imagen                          # noqa: E402

ON = SimpleNamespace(get=lambda clave, defecto=None: True if clave == "asia_2_x" else defecto)
fallos = []


def comprobar(nombre, ok, detalle=""):
    print(("OK    " if ok else "FALLA ") + nombre + (f"  [{detalle}]" if detalle and not ok else ""))

    if not ok:
        fallos.append(nombre)


def imagenes(tmp):
    raiz = tmp / "raiz"
    salida = raiz / "salida"
    raiz.mkdir()
    engine = PermissionEngine(folders=[raiz])
    texto = Image.new("RGB", (500, 360), "white")
    dib = ImageDraw.Draw(texto)

    for y in range(40, 320, 22):
        dib.rectangle([40, y, 460, y + 8], fill="black")

    texto.rotate(4, fillcolor="white").save(raiz / "inclinada.png")
    marco = Image.new("RGB", (200, 150), "white")
    ImageDraw.Draw(marco).rectangle([60, 40, 139, 109], fill="red")
    marco.save(raiz / "marco.png")
    Image.new("RGB", (60, 40), (40, 40, 40)).save(raiz / "oscura.png")
    original = (raiz / "oscura.png").read_bytes()

    for nombre, op in (("oscura.png", "aclarar"), ("oscura.png", "contraste"), ("marco.png", "recortar"),
                       ("inclinada.png", "enderezar"), ("oscura.png", "ampliar")):
        r = imagen.procesar(raiz / nombre, op, 2, engine, None, salida=salida, bitacora=tmp / "imagen.jsonl")
        comprobar(f"/imagen {op}", r.ok, r.mensaje)

    comprobar("/imagen no toca el original", (raiz / "oscura.png").read_bytes() == original)
    lisa = Image.new("RGB", (80, 80), (100, 100, 100))
    lisa.save(raiz / "lisa.png")
    comprobar("/imagen enderezar una imagen lisa no escribe", not imagen.procesar(raiz / "lisa.png", "enderezar", 2, engine, None, salida=salida, bitacora=tmp / "i.jsonl").ok)
    (raiz / "falsa.png").write_bytes(b"MZ" + b"0" * 100)
    comprobar("/imagen rechaza un ejecutable con extensión .png", not imagen.procesar(raiz / "falsa.png", "aclarar", 2, engine, None, salida=salida, bitacora=tmp / "i.jsonl").ok)


def en_vivo():
    F = FRAME / SAMPLE_RATE
    voz = lambda s: [np.full(FRAME, 0.2, dtype=np.float32) * np.sign(np.sin(np.arange(FRAME) * 0.3)) for _ in range(int(s / F))]
    silencio = lambda s: [np.zeros(FRAME, dtype=np.float32) for _ in range(int(s / F))]
    textos = iter(["Buenas tardes a todos.", "Gracias por ver el vídeo.", "Empezamos con el primer punto."])
    salida = []
    ev = vivo.TextoEnVivo(lambda audio: next(textos), salida.append, alucinaciones=("Gracias por ver el vídeo",))
    ev.corre(voz(2) + silencio(1) + voz(1) + silencio(1) + voz(2) + silencio(1) + silencio(5))
    print("      " + " | ".join(p.linea() for p in salida))
    comprobar("texto en vivo: 2 parciales y la alucinación descartada", [p.texto for p in salida] == ["Buenas tardes a todos.", "Empezamos con el primer punto."])
    comprobar("texto en vivo: el silencio no se transcribe", ev.transcripciones == 3)


def dispositivos(tmp):
    fix = ROOT / "test" / "fixtures" / "dispositivos"
    sim = tmp / "simulado"
    sim.mkdir()
    shutil.copy(fix / "arp_es.txt", sim / "arp.txt")
    shutil.copy(fix / "mdns.json", sim / "mdns.json")
    auth = dv.Autorizados(tmp / "fuera" / "autorizados.json")
    engine = PermissionEngine(folders=[tmp])
    corre = lambda resto, ask=None: dv.comando_dispositivos(SimpleNamespace(settings=ON), resto, engine, ask, fuente=dv.FuenteSimulada(sim),
                                                          autorizados=auth, bitacora=tmp / "d.jsonl")
    lista = corre("listar")
    print("      " + lista.replace("\n", "\n      "))
    comprobar("/dispositivos listar: 4 aparatos, sin MAC entera", lista.count("192.168.") == 4 and "11:22:33" not in lista)
    comprobar("/dispositivos autorizar sin sí no guarda", "Autorizado" not in corre("autorizar 192.168.1.40 tv-sala"))
    comprobar("/dispositivos autorizar con sí", "Autorizado como tv-sala" in corre("autorizar 192.168.1.40 tv-sala", lambda p, d: ("sí", "texto")))
    comprobar("/dispositivos: el nombre hostil se omite", dv.OMITIDO in lista)


def main():
    with tempfile.TemporaryDirectory() as carpeta:
        tmp = Path(carpeta)
        (tmp / "a").mkdir(), (tmp / "b").mkdir()
        imagenes(tmp / "a")
        en_vivo()
        dispositivos(tmp / "b")

    print("\nTodo bien." if not fallos else f"\nFallaron {len(fallos)}: {fallos}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
