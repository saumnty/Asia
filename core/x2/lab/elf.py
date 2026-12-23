"""Lector ELF mínimo (Python estándar): cabecera, segmentos, secciones con entropía y librerías pedidas. Solo estático."""
import hashlib
import struct
from pathlib import Path

from core.x2.lab import comun
from core.x2.lab.comun import ALTA, BAJA, INFO, MEDIA, Analisis

MAX_ARCHIVO = 256 * 1024 * 1024
MAX_SECCIONES = 512
MAX_SEGMENTOS = 128
MAX_DINAMICO = 1024
MAQUINAS = {3: "x86", 8: "MIPS", 20: "PowerPC", 40: "ARM", 62: "x86-64", 183: "ARM64", 243: "RISC-V", 21: "PowerPC64", 2: "SPARC"}
TIPOS = {1: "reubicable (.o)", 2: "ejecutable", 3: "compartido o PIE", 4: "volcado (core)"}


def _cad(datos, o):
    if o < 0 or o >= len(datos):
        return ""
    fin = datos.find(b"\0", o, o + 256)
    return datos[o:fin if fin != -1 else o + 256].decode("ascii", "replace")


def analizar_bytes(datos, ruta="", tamano_real=None) -> Analisis:
    a = Analisis("elf", str(ruta), tamano_real if tamano_real is not None else len(datos), hashlib.sha256(datos).hexdigest())
    d = a.datos
    if len(datos) < 52 or datos[:4] != b"\x7fELF" or datos[4] not in (1, 2) or datos[5] not in (1, 2):
        a.errores.append("no es un ELF válido (magia o clase/endian imposibles)")
        return a
    x64, little = datos[4] == 2, datos[5] == 1
    e = "<" if little else ">"
    try:
        if x64:
            tipo, maq, _, entrada, phoff, shoff, _, _, phentsize, phnum, shentsize, shnum, shstrndx = struct.unpack_from(e + "HHIQQQIHHHHHH", datos, 16)
        else:
            tipo, maq, _, entrada, phoff, shoff, _, _, phentsize, phnum, shentsize, shnum, shstrndx = struct.unpack_from(e + "HHIIIIIHHHHHH", datos, 16)
    except (struct.error, OverflowError):
        a.errores.append("cabecera ELF truncada")
        return a
    d.update(clase="64 bits" if x64 else "32 bits", little=little, tipo_elf=TIPOS.get(tipo, str(tipo)), maquina=MAQUINAS.get(maq, str(maq)),
             entrada=entrada, interprete="", stripped=True, secciones=[], librerias=[])

    # --- segmentos
    for i in range(min(phnum, MAX_SEGMENTOS)):
        o = phoff + i * phentsize
        try:
            if x64:
                pt, fl, off, _, _, filesz = struct.unpack_from(e + "IIQQQQ", datos, o)
            else:
                pt, off, _, _, filesz, _, fl = struct.unpack_from(e + "IIIIIII", datos, o)
        except (struct.error, OverflowError):
            a.no_visto.append("la tabla de segmentos se corta antes de su final")
            break
        if pt == 3:
            d["interprete"] = _cad(datos, off)
        if pt == 1 and fl & 1 and fl & 2:
            a.hallazgo(MEDIA, "un segmento cargable es escribible y ejecutable a la vez")
        if pt == 0x6474e551 and fl & 1:
            a.hallazgo(BAJA, "pila ejecutable (PT_GNU_STACK con X)")
    if phnum > MAX_SEGMENTOS:
        a.no_visto.append(f"{phnum} segmentos declarados: solo leí {MAX_SEGMENTOS}")

    # --- secciones
    crudas = []
    if shoff and shentsize and shnum:
        for i in range(min(shnum, MAX_SECCIONES)):
            o = shoff + i * shentsize
            try:
                if x64:
                    nom, tp, fl, _, off, tam, link = struct.unpack_from(e + "IIQQQQI", datos, o)
                else:
                    nom, tp, fl, _, off, tam, link = struct.unpack_from(e + "IIIIIII", datos, o)
            except (struct.error, OverflowError):
                a.no_visto.append("la tabla de secciones se corta antes de su final")
                break
            crudas.append((nom, tp, fl, off, tam, link))
        if shnum > MAX_SECCIONES:
            a.no_visto.append(f"{shnum} secciones declaradas: solo leí {MAX_SECCIONES}")
    elif phnum:
        a.hallazgo(INFO, "sin tabla de secciones (recortada a propósito o empaquetada): solo se ven los segmentos")
    nombres_base = crudas[shstrndx][3] if shstrndx < len(crudas) else None
    presupuesto = comun.PresupuestoEntropia()
    for nom, tp, fl, off, tam, link in crudas:
        nombre = _cad(datos, nombres_base + nom) if nombres_base is not None else ""
        trozo = datos[off:off + min(tam, 1 << 22)] if tp != 8 and off < len(datos) else b""
        permisos = "R" + ("W" if fl & 1 else "") + ("X" if fl & 4 else "")
        ent = (presupuesto.de(trozo, (off, len(trozo))) if trozo else 0.0)
        d["secciones"].append({"nombre": nombre, "tam": tam, "entropia": ent or 0.0, "permisos": permisos})
        if tp == 2:
            d["stripped"] = False
        if fl & 1 and fl & 4:
            a.hallazgo(MEDIA, f"la sección {nombre!r} es escribible y ejecutable")
        if len(trozo) >= 1024 and (ent or 0) >= 7.2 and fl & 4:
            a.hallazgo(MEDIA, f"la sección de código {nombre!r} tiene entropía {ent:.2f}: puede estar empaquetada")
        if tp == 6 and link < len(crudas):
            base_str = crudas[link][3]
            for k in range(min(tam // (16 if x64 else 8), MAX_DINAMICO)):
                try:
                    tag, val = struct.unpack_from(e + ("qQ" if x64 else "iI"), datos, off + k * (16 if x64 else 8))
                except (struct.error, OverflowError):
                    break
                if tag == 0:
                    break
                if tag == 1:
                    d["librerias"].append(_cad(datos, base_str + val))
    if presupuesto.agotado:
        a.no_visto.append("entropía de algunas secciones: no calculada (secciones que se solapan o suman demasiados datos)")
    if d["stripped"] and crudas:
        a.hallazgo(INFO, "sin tabla de símbolos (stripped): cuesta más entender qué hace cada función")
    if any(n.startswith("UPX") for n in (s["nombre"] for s in d["secciones"])) or b"UPX!" in datos[:4096]:
        a.hallazgo(MEDIA, "marca de UPX: el ejecutable está comprimido")

    textos, total, cortado = comun.cadenas(datos)
    d["cadenas"] = {"total": total, "muestra": textos[:40], "recortado": cortado}
    d["indicadores"] = comun.indicadores(textos)
    if d["indicadores"]["url"] or d["indicadores"]["ip"]:
        a.hallazgo(BAJA, f"cadenas con {len(d['indicadores']['url'])} URL y {len(d['indicadores']['ip'])} IP")
    a.no_visto += ["no se desensambla ni se decompila el código", "símbolos y relocaciones no se recorren"]
    if a.tamano > len(datos):
        a.no_visto.append(f"solo leí {len(datos)} de {a.tamano} bytes")
    return a


def analizar_archivo(ruta) -> Analisis:
    ruta = Path(ruta)
    tam = ruta.stat().st_size
    with open(ruta, "rb") as f:
        datos = f.read(MAX_ARCHIVO)
    return analizar_bytes(datos, ruta, tam)
