"""/laboratorio dinamico <ruta> (S+, detrás de asia_2_x): PREPARA un paquete para analizar con Frida dentro de una VM. No ejecuta nada.

Por qué solo prepara: ejecutar un binario (o una app Android) es el único análisis que toca de verdad el equipo, y un Job Object de
Windows limita RAM y tiempo pero NO aísla archivos, registro ni red. Así que lo dinámico se hace donde tú decidas (una VM o un
emulador sin red), con un script tuyo que revisas antes: `scripts/x2/lab/frida_en_vm.ps1`. Asia solo deja el paquete:

    data/laboratorio/dinamico/<sha8>/muestra/m_<sha16>.bin   copia con nombre neutro (sin extensión ejecutable)
    data/laboratorio/dinamico/<sha8>/manifest.json           sha256, tipo, topes y fecha (lo único que el script cree de Asia)

Reglas:
- Solo objetivos tuyos o con permiso escrito (`reversa.objetivos`), como el resto de S+. Asia empaquetada también va anotada.
- Lectura de la muestra y escritura del paquete pasan por el motor de permisos; en modo `local` no hay diferencia (no sale nada).
- La muestra se lee con UN solo open y un tope de 128 MB; el nombre original nunca llega al paquete ni al script.
- Nada de lo que diga la muestra entra en el manifiesto: solo valores que calcula este código.
"""
import json
import time
from datetime import datetime
from pathlib import Path

from core import paths
from core.permissions import Request
from core.x2 import reversa
from core.x2.comun import puerta
from core.x2.lab import comando, informe

TIPOS = {reversa.EXE: "windows", reversa.ELF: "linux", reversa.APK: "android"}
TIEMPO_S = 120                 # tope de pared de la corrida dentro de la VM
RAM_MB = 2048                  # tope que el script vigila en la VM (el de verdad lo pone la VM)
MAX_MUESTRA = comando.MAX_TAMANO
SCRIPT = "scripts/x2/lab/frida_en_vm.ps1"
USO = ("Uso: /laboratorio dinamico <ruta de un .exe/.dll, ELF o .apk tuyo>. Solo PREPARO el paquete para analizarlo con Frida dentro de "
       "una VM o un emulador sin red; no lo ejecuto ni instalo nada.")


def carpeta_paquetes(brain) -> Path:
    return Path(getattr(brain, "carpeta_dinamico", None) or paths.PROJECT_ROOT / "data" / "laboratorio" / "dinamico")


def leer_muestra(ruta: Path, huella=None):
    """(bytes, motivo): un solo open, con fstat sobre ese mismo manejador (sin hueco entre comprobar y leer)."""
    import os
    import stat as st

    try:
        with open(ruta, "rb") as f:
            info = os.fstat(f.fileno())
            if not st.S_ISREG(info.st_mode):
                return None, "No es un archivo normal."
            if info.st_size == 0 or info.st_size > MAX_MUESTRA:
                return None, "Está vacío o pesa más de 128 MB."
            if huella is not None and huella != (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns):
                return None, "El archivo cambió desde que lo comprobé: no lo preparo."
            datos = f.read(MAX_MUESTRA + 1)
    except OSError as error:
        return None, f"No pude leerlo ({type(error).__name__})."
    if len(datos) > MAX_MUESTRA or len(datos) != info.st_size:
        return None, "El archivo cambió mientras lo leía: no lo preparo."
    return datos, ""


def _manifiesto(tipo, sha, tamano, ahora) -> dict:
    return {"version": 1, "tipo": tipo, "sha256": sha, "tamano": tamano, "muestra": f"muestra/m_{sha[:16]}.bin",
            "tiempo_s": TIEMPO_S, "ram_mb": RAM_MB, "red": False, "creado": f"{ahora:%Y-%m-%d}",
            "aviso": "Para ejecutar solo dentro de una VM o emulador sin red. Asia no ejecutó nada."}


def preparar(brain, argumento, engine, ask, ahora=None) -> str:
    if not argumento:
        return USO
    ruta = comando.resolver(argumento)
    paso = comando.autorizar_lectura(brain, engine, ask, ruta)
    if not paso:
        return paso.motivo or "Sin permiso para leer ese archivo."
    motivo = comando.validar(ruta)
    if motivo:
        return motivo
    huella = comando._huella(ruta)
    datos, motivo = leer_muestra(ruta, huella)
    if motivo:
        return motivo

    import hashlib
    sha = hashlib.sha256(datos).hexdigest()
    cab = datos[:4096]
    if cab[:2] == b"MZ":
        tipo = reversa.EXE
    elif cab[:4] == b"\x7fELF":
        tipo = reversa.ELF
    elif cab[:4] == b"PK\x03\x04" and ruta.suffix.lower() == ".apk":
        tipo = reversa.APK
    else:
        return "Solo preparo .exe/.dll (PE), ELF y .apk: el firmware no se ejecuta aquí."
    info = {"ruta": str(ruta), "tipo": tipo, "subtipo": "", "sha256": sha, "tamano": len(datos)}
    if not reversa.objetivo_autorizado(info, brain.settings):
        return ("No lo preparo: el archivo no está en reversa.objetivos (por ruta o sha256). Solo analizo lo tuyo o lo que tengas con "
                "permiso escrito.")

    ahora = ahora or datetime.now()
    carpeta = carpeta_paquetes(brain) / sha[:8]
    manifiesto = carpeta / "manifest.json"
    existe = manifiesto.exists()
    paso = puerta(brain.settings, engine, Request(
        "archivo", "escribir" if existe else "crear", str(manifiesto), origen="laboratorio", existe=existe,
        detalle=f"Dejo una copia de {informe.seguro(ruta.name, 40)} con nombre neutro y su manifiesto en esa carpeta. "
                f"No la ejecuto: es para analizarla con Frida en una VM sin red."), ask)
    if not paso:
        return paso.motivo or "No dijiste que sí a crear el paquete."
    try:
        destino = carpeta / "muestra" / f"m_{sha[:16]}.bin"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(datos)
        manifiesto.write_text(json.dumps(_manifiesto(TIPOS[tipo], sha, len(datos), ahora), indent=2), encoding="utf-8")
    except OSError as error:
        return f"No pude crear el paquete ({type(error).__name__})."
    return (f"Paquete listo en {carpeta} ({TIPOS[tipo]}, sha256 {sha[:16]}…). NO ejecuté nada.\n"
            f"Para analizarlo: copia esa carpeta a tu VM o emulador SIN RED y, ahí dentro, revisa y corre {SCRIPT} -Paquete <carpeta> "
            f"(instala antes Frida con scripts/x2/lab/instalar_re.ps1; no lo hice yo). El script se niega si hay red o si el hash no coincide.\n"
            f"Lo que salga de la VM es dato: para leerlo aquí, déjalo como informe en docs/laboratorio/.")
