"""Firmware: escaneo de firmas conocidas (a lo binwalk) y entropía por bloques, solo con Python estándar.

NO extrae nada: ni a una carpeta temporal ni a otra. Solo dice qué firmas hay y en qué desplazamiento, cuáles son débiles
(pueden ser coincidencia) y qué regiones parecen comprimidas o cifradas. Tampoco descomprime para «confirmar»: una firma sola
no prueba que ahí haya un sistema de archivos válido. Claves privadas, certificados y hashes de contraseñas se anotan por tipo
y desplazamiento, nunca se copia su contenido.
"""
import hashlib
import re
from pathlib import Path

from core.x2.lab import comun
from core.x2.lab.comun import ALTA, BAJA, INFO, MEDIA, Analisis

MAX_LECTURA = 128 * 1024 * 1024
MAX_POR_FIRMA = 40                  # apariciones que se listan de cada firma
MAX_BLOQUES = 256
UMBRAL_ALTA = 7.5
UMBRAL_CIFRADO = 7.9

# (nombre, bytes, categoría, fiable). Las no fiables son 2-3 bytes: aparecen por azar en datos comprimidos.
FIRMAS = (
    ("gzip", b"\x1f\x8b\x08", "compresión", True),
    ("bzip2", b"BZh", "compresión", False),
    ("xz", b"\xfd7zXZ\x00", "compresión", True),
    ("lzma (típico)", b"\x5d\x00\x00", "compresión", False),
    ("zlib", b"\x78\x9c", "compresión", False),
    ("zlib (máx.)", b"\x78\xda", "compresión", False),
    ("zip/jar/apk", b"PK\x03\x04", "contenedor", True),
    ("7-zip", b"7z\xbc\xaf\x27\x1c", "contenedor", True),
    ("rar", b"Rar!\x1a\x07", "contenedor", True),
    ("squashfs (LE)", b"hsqs", "sistema de archivos", True),
    ("squashfs (BE)", b"sqsh", "sistema de archivos", True),
    ("cramfs", b"\x45\x3d\xcd\x28", "sistema de archivos", True),
    ("UBI", b"UBI#", "sistema de archivos", True),
    ("UBIFS", b"\x31\x18\x10\x06", "sistema de archivos", True),
    ("JFFS2", b"\x85\x19\x03\x20", "sistema de archivos", False),
    ("cpio (newc)", b"070701", "contenedor", True),
    ("uImage (U-Boot)", b"\x27\x05\x19\x56", "cargador", True),
    ("árbol de dispositivos (DTB)", b"\xd0\x0d\xfe\xed", "cargador", True),
    ("imagen de arranque Android", b"ANDROID!", "cargador", True),
    ("ELF", b"\x7fELF", "ejecutable", True),
    ("SQLite", b"SQLite format 3\x00", "datos", True),
    ("PNG", b"\x89PNG\r\n\x1a\n", "imagen", True),
    ("JPEG", b"\xff\xd8\xff", "imagen", False),
    ("PDF", b"%PDF-", "documento", True),
    ("clave privada PEM", b"-----BEGIN ", "secreto", True),
)
PEM = re.compile(rb"-----BEGIN ([A-Z ]{3,40})-----")
HASH_CLAVE = re.compile(rb"[A-Za-z0-9_.-]{1,32}:(\$(?:1|5|6|y|2[aby])\$[./A-Za-z0-9$]{8,})")
URL_CREDENCIALES = re.compile(rb"[a-z]{3,8}://[^\s:/@]{1,32}:[^\s:/@]{1,32}@[\w.-]{3,60}")
CADENAS_FIRMWARE = (b"U-Boot", b"BusyBox", b"Linux version", b"dropbear", b"telnetd", b"uboot", b"OpenWrt", b"Buildroot")


def _comprobar_firma(nombre, datos, o):
    """Un chequeo barato por firma (sin descomprimir ni seguir estructuras) para quitar coincidencias evidentes."""
    if nombre == "bzip2":
        return datos[o + 3:o + 4] in b"123456789" and datos[o + 4:o + 10] == b"1AY&SY"
    if nombre.startswith("zlib"):
        return True
    if nombre == "JPEG":
        return datos[o + 3:o + 4] in (b"\xe0", b"\xe1", b"\xdb", b"\xee")
    if nombre == "ELF":
        return datos[o + 4:o + 5] in (b"\x01", b"\x02") and datos[o + 5:o + 6] in (b"\x01", b"\x02")
    return True


def entropia_por_bloques(datos):
    """Lista de (desplazamiento, tamaño_bloque, entropía) sobre hasta MAX_BLOQUES bloques."""
    if not datos:
        return 0, []
    tam = max(1024, -(-len(datos) // MAX_BLOQUES))
    tam = -(-tam // 1024) * 1024
    return tam, [(o, comun.entropia(datos[o:o + tam])) for o in range(0, len(datos), tam)]


def regiones(bloques, tam, minimo=UMBRAL_ALTA):
    """Tramos seguidos de bloques con entropía >= minimo: [(inicio, fin, media)]."""
    salida, actual = [], None
    for o, e in bloques:
        if e >= minimo:
            actual = actual or [o, o + tam, []]
            actual[1] = o + tam
            actual[2].append(e)
        elif actual:
            salida.append((actual[0], actual[1], sum(actual[2]) / len(actual[2])))
            actual = None
    if actual:
        salida.append((actual[0], actual[1], sum(actual[2]) / len(actual[2])))
    return salida


def analizar_bytes(datos, ruta="", tamano_real=None) -> Analisis:
    a = Analisis("firmware", str(ruta), tamano_real if tamano_real is not None else len(datos), hashlib.sha256(datos).hexdigest())
    d = a.datos
    if not datos:
        a.errores.append("archivo vacío")
        return a

    hallazgos = {}
    for nombre, magia, categoria, fiable in FIRMAS:
        inicio, lista = 0, []
        while len(lista) < MAX_POR_FIRMA:
            o = datos.find(magia, inicio)
            if o == -1:
                break
            inicio = o + 1
            if _comprobar_firma(nombre, datos, o):
                lista.append(o)
        if lista:
            hallazgos[nombre] = {"categoria": categoria, "fiable": fiable, "desplazamientos": lista, "recortado": len(lista) >= MAX_POR_FIRMA}
    d["firmas"] = hallazgos
    for nombre, f in hallazgos.items():
        if f["categoria"] == "secreto":
            continue
        pos = ", ".join(hex(x) for x in f["desplazamientos"][:5])
        if not f["fiable"] and len(f["desplazamientos"]) > 3:
            continue                       # firma débil repetida: ruido, no se lista como hallazgo
        a.hallazgo(INFO if f["fiable"] else BAJA,
                   f"firma {nombre} en {pos}{'…' if len(f['desplazamientos']) > 5 else ''}" + ("" if f["fiable"] else " (firma débil: puede ser coincidencia)"))

    # secretos: solo tipo y lugar
    claves = [(m.start(), m.group(1).decode("ascii", "replace")) for m in PEM.finditer(datos)][:20]
    d["pem"] = claves
    for o, tipo in claves:
        privada = "PRIVATE" in tipo
        a.hallazgo(ALTA if privada else INFO, f"bloque PEM «{tipo}» en {hex(o)}" + (" — una CLAVE PRIVADA dentro del firmware" if privada else ""))
    hashes = [m.start() for m in HASH_CLAVE.finditer(datos)][:20] if b":$" in datos else []
    d["hashes_de_clave"] = hashes
    if hashes:
        a.hallazgo(ALTA, f"{len(hashes)} líneas tipo /etc/shadow (usuario:hash) en {', '.join(hex(x) for x in hashes[:3])}: contraseñas de fábrica")
    creds = [m.start() for m in URL_CREDENCIALES.finditer(datos)][:20] if b"://" in datos else []
    d["urls_con_credenciales"] = creds
    if creds:
        a.hallazgo(ALTA, f"{len(creds)} URL con usuario y contraseña incrustados, en {', '.join(hex(x) for x in creds[:3])}")

    d["componentes"] = [c.decode() for c in CADENAS_FIRMWARE if c in datos]
    if d["componentes"]:
        a.hallazgo(INFO, "se nombran: " + ", ".join(d["componentes"]) + " (pista del sistema que lleva)")
    if b"telnetd" in datos:
        a.hallazgo(BAJA, "menciona telnetd: un servicio sin cifrado que suele quedar activo en dispositivos")

    # entropía por bloques
    tam_bloque, bloques = entropia_por_bloques(datos)
    d["bloque"] = tam_bloque
    d["entropia"] = {"media": round(sum(e for _, e in bloques) / len(bloques), 2), "maxima": round(max(e for _, e in bloques), 2),
                     "minima": round(min(e for _, e in bloques), 2)}
    d["bloques"] = [(o, round(e, 2)) for o, e in bloques]
    altas = regiones(bloques, tam_bloque)
    d["regiones_altas"] = [(i, f, round(m, 2)) for i, f, m in altas]
    vacio = sum(1 for _, e in bloques if e < 0.5) / len(bloques)
    d["fraccion_vacia"] = round(vacio, 2)
    # La entropía de una muestra aleatoria de N bytes ronda 8 - 184/N: con bloques chicos nunca llega a 7,9.
    cifrado = [r for r in altas if r[2] >= min(UMBRAL_CIFRADO, 8 - 184 / tam_bloque - 0.1)]
    total_altas = sum(f - i for i, f, _ in altas)
    for i, f, m in altas[:8]:
        a.hallazgo(INFO, f"región de alta entropía {hex(i)}–{hex(f)} (media {m:.2f}): comprimida o cifrada")
    sin_firma_comprimida = not any(h["categoria"] in ("compresión", "sistema de archivos") and h["fiable"] for h in hallazgos.values())
    if cifrado and sum(f - i for i, f, _ in cifrado) >= len(datos) * 0.4 and sin_firma_comprimida:
        a.hallazgo(MEDIA, "más del 40 % del archivo tiene entropía casi máxima y no reconozco ninguna firma de compresión: "
                          "probablemente está CIFRADO; sin la clave no se ve su contenido")
    if vacio > 0.3:
        a.hallazgo(INFO, f"{vacio:.0%} del archivo es relleno (ceros o 0xFF)")
    if total_altas == 0 and not hallazgos:
        a.hallazgo(INFO, "no reconozco ninguna firma ni región comprimida: puede ser un volcado crudo, texto o un formato propio")

    a.no_visto += ["no se extrajo ni se descomprimió nada: una firma no prueba que el sistema de archivos dentro sea válido",
                   "formatos propios del fabricante o cifrados no se reconocen", "no se desensambla el código del procesador"]
    if a.tamano > len(datos):
        a.no_visto.append(f"solo escaneé los primeros {len(datos)} de {a.tamano} bytes")
    return a


def analizar_archivo(ruta) -> Analisis:
    ruta = Path(ruta)
    tam = ruta.stat().st_size
    with open(ruta, "rb") as f:
        datos = f.read(MAX_LECTURA)
    return analizar_bytes(datos, ruta, tam)
